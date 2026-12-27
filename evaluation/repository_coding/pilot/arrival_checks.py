"""Test two separable Python behaviors from the follow-up window on disposable copies."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.pilot.arrivals import EDITOR, SEALED
from evaluation.repository_coding.pilot.checks import Suite, configure
from evaluation.repository_coding.pilot.development import generate, materialize
from evaluation.repository_coding.pilot.verify import compare_control
from evaluation.repository_coding.run import digest, environment, git, require, ROOT, unpack

HERE = Path(__file__).resolve().parent
CASES = [
    {"id": "cache-traffic", "repo": "ozma-sdk", "prefix": "2cbd663d",
     "path": "python/ozma_sdk/ozmapack.py", "support": ["python/ozma_sdk"],
     "tests": ["conformance/suites/python/test_ozmapack_cache.py",
               "conformance/suites/python/test_ozmapack_cache_traffic.py"],
     "scope": "Per-handle byte counters for exact provider bytes and valid cached leaf reads. "
              "Excludes preparing missing pieces and recovery budgets."},
    {"id": "playback-lifecycle", "repo": "ozma", "prefix": "ffdf465e",
     "path": "scripts/check_library_instrumentation.py", "support": [],
     "tests": ["tests/unit/test_library_instrumentation.py"],
     "scope": "Synthetic lifecycle transcript acceptance and rejection in the existing Python CLI. "
              "Excludes Kotlin, Android device operation and shell orchestration."},
]


def task(case):
    record, = [r for r in json.loads(SEALED.read_bytes())["cases"] if r["commit"].startswith(case["prefix"])]
    require(record["repo"] == case["repo"] and not record["merge"], "unexpected subject")
    return {**case, "commit": record["commit"], "parent": record["parent"], "ticket": record["title"],
            "corpus_sha256": record["corpus_sha256"]}


def check(repo, case, code, log):
    with TemporaryDirectory(prefix="ocelot-arrival-") as folder:
        work = Path(folder)
        root = work / "repo"
        root.mkdir()
        env = environment(work)
        configure(case, root, env, work / "build")
        unpack(repo, root, case["parent"], case["support"] or [case["path"]])
        path = root / case["path"]
        require(path.read_bytes() == git(repo, "show", f"{case['parent']}:{case['path']}"), "parent changed")
        path.write_bytes(code.encode())
        tests = {}
        for t in case["tests"]:
            file = root / t
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(git(repo, "show", f"{case['commit']}:{t}"))
            tests[t] = digest(file.read_bytes())
        suite = Suite(case, root, env, log)
        suite.pytest(case["tests"])
        require(path.read_bytes() == code.encode(), "candidate changed")
        require(all(digest((root / t).read_bytes()) == sha for t, sha in tests.items()), "tests changed")
        inputs = {name: digest((HERE / name).read_bytes()) for name in ("arrival_checks.py", "checks.py")}
        return {"suite_sha256": digest(json.dumps([case, tests, inputs], sort_keys=True).encode()),
                "tests": tests, "sources": {case["path"]: digest(code.encode())},
                "passed": sorted(k for k, ok in suite.observed.items() if ok),
                "failed": sorted(k for k, ok in suite.observed.items() if not ok)}


def previews(case, repo, plans):
    commit, files, _ = read_commit(repo, case["parent"], include_html=False)
    require(commit == case["parent"], "wrong parent")
    rows = []
    for path in sorted(plans.glob(f"{case['id']}.*.json")):
        plan = json.loads(path.read_bytes())
        result, changes, patch = generate(case, files, plan)
        require(result["corpus_sha256"] == case["corpus_sha256"], "different search corpus")
        result.pop("elapsed_ms")
        result.update(plan=path.name, plan_sha256=digest(path.read_bytes()),
                      instruction_bytes=len(coding.plan_text(plan).encode()))
        if changes:
            require(list(changes) == [case["path"]], "unexpected patch target")
            again, _, _ = generate(case, {**files, **changes}, plan)
            result.update(repeated=again["status"], patch=patch, after=digest(changes[case["path"]].encode()))
        rows.append(result)
    require(rows, "missing instructions")
    return rows


def run(phase, siblings, work, plans, sealed):
    batch = {"schema": "ocelot.arrival_checks.v1", "phase": phase, "editor": EDITOR,
             "driver_sha256": digest(Path(__file__).read_bytes()), "subjects_sha256": digest(SEALED.read_bytes()),
             "engine_sha256": digest(coding._ENGINE.read_bytes()), "cases": []}
    work.mkdir(parents=True, exist_ok=True)
    for spec in CASES:
        case = task(spec)
        name = case["id"]
        repo = siblings / case["repo"]
        row = {"contract": case}
        source = git(repo, "show", f"{case['parent']}:{case['path']}").decode()
        if phase == "propose":
            row["attempts"] = previews(case, repo, plans)
        else:
            row["parent"] = check(repo, case, source, work / f"{name}.parent.log")
            require(row["parent"]["failed"] and row["parent"]["passed"], "unusable parent")
            if phase in {"check", "reference"}:
                prior = json.loads(sealed.read_bytes())
                batch["sealed_sha256"] = digest(sealed.read_bytes())
                saved, = [r for r in prior["cases"] if r["contract"] == case]
                require(saved["attempts"] == previews(case, repo, plans), "changed predictions")
                row["trials"] = []
                for result in saved["attempts"]:
                    if "patch" not in result:
                        continue
                    plan = json.loads((plans / result["plan"]).read_bytes())
                    response = coding.propose(coding.plan_text(plan), {case["path"]: source})
                    require(response["patch"] == result["patch"], "changed single-file proposal")
                    updated = response["revisions"][0]["updated"]
                    require(digest(updated.encode()) == result["after"], "candidate mismatch")
                    observed = check(repo, case, updated, work / (result["plan"] + ".log"))
                    row["trials"].append({"plan": result["plan"], "checks": observed,
                                          "comparison": compare_control(row["parent"], observed, result["patch"])})
                if phase == "reference":
                    historical = git(repo, "show", f"{case['commit']}:{case['path']}").decode()
                    row["reference"] = check(repo, case, historical, work / f"{name}.reference.log")
                    ref = materialize(case["path"], source, historical)
                    row["reference_comparison"] = compare_control(row["parent"], row["reference"], ref["patch"])
        batch["cases"].append(row)
        print(name, "complete", flush=True)
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["parent", "propose", "check", "reference"])
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--plans", type=Path, default=HERE / "arrivals")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--sealed", type=Path, default=ROOT / "evaluation/reports/ocelot_coding_arrivals_plans_20261226.json")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.phase, args.siblings.resolve(), args.work.resolve(), args.plans, args.sealed)
    args.report.write_text(json.dumps(result, indent=2) + "\n")
