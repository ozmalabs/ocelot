"""Run the sealed offline contracts on fresh parent archives of the five trusted siblings."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import compare
from evaluation.repository_coding.pilot.checks import Suite, configure
from evaluation.repository_coding.pilot.screen import PILOT
from evaluation.repository_coding.run import SDK, digest, environment, git, require, unpack


def archive(case, siblings, root):
    repo = siblings / case["repo"]
    parent = case["parent"]
    require(git(repo, "rev-parse", case["commit"] + "^").decode().strip() == parent, "bad parent")
    if case["repo"] == "ozagia":
        subset = ["src", "tests", "scripts", "pyproject.toml"]
    elif case["repo"] == "ozmastudio":
        subset = ["graph"]
    elif case["id"] == "edition-picker":
        subset = ["ozma-media-desktop", "ozma-media-intent/spec"]
    else:
        subset = []
    unpack(repo, root, parent, subset)
    if case["id"] == "edition-picker":
        sdk_commit = git(repo, "rev-parse", f"{parent}:sdk").decode().strip()
        unpack(siblings / "ozma-sdk", root / "sdk", sdk_commit,
               ["spec/schemas/display/ir-v1.schema.json"])
    if case["repo"] == "ozmaos":
        unpack(siblings / "ozma-sdk", root, SDK, ["python/ozma_sdk"])
    if case["repo"] == "ozmastudio":
        old = root / case["tests"][0]
        old.rename(old.with_name("prior_" + old.name))
    for path in case["tests"]:
        dest = root / path
        require(not dest.is_symlink() and dest.resolve() == dest, "linked test")
        dest.write_bytes(git(repo, "show", f"{case['commit']}:{path}"))
    return repo


def hashes(root, paths):
    return {name: digest((root / name).read_bytes()) for name in paths}


def prepare(case, root, repo, variant, control):
    paths = case["paths"]
    before = hashes(root, paths)
    if variant == "reference":
        for name in paths:
            (root / name).write_bytes(git(repo, "show", f"{case['commit']}:{name}"))
    elif variant != "parent":
        patch = control["patch"].encode()
        require(digest(patch) == control["patch_sha256"], "unsealed patch")
        changed = control["changed"]
        require(set(r["path"] for r in changed) <= set(paths), "path outside contract")
        require(all(r["before"] == before[r["path"]] for r in changed), "stale parent")
        subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-C1", "-"],
                       cwd=root, input=patch, check=True)
        require({**before, **{r["path"]: r["after"] for r in changed}} == hashes(root, paths),
                "unexpected candidate bytes")
    # Git archives may carry old mtimes. Always rebuild the exact Rust trial.
    for name in [*paths, *case["tests"]]:
        (root / name).touch()
    return hashes(root, paths)


def observe(case, siblings, build, logs, variant, control):
    name = case["id"]
    log = logs / f"{name}.{variant}.log"
    log.write_text("")
    with TemporaryDirectory(prefix="ocelot-ticket-") as folder:
        temp = Path(folder)
        env = environment(temp)
        root = temp / "repo"
        root.mkdir()
        repo = archive(case, siblings, root)
        sources = prepare(case, root, repo, variant, control)
        inputs = {p.name: digest(p.read_bytes()) for p in (
            Path(__file__), PILOT / "checks.py", PILOT / "controls.py")}
        inputs.update(hashes(root, case["tests"]))
        suite_id = digest(json.dumps([case, inputs, SDK], sort_keys=True).encode())
        configure(case, root, env, build)
        suite = Suite(case, root, env, log)
        start = time.monotonic()
        outcomes = suite.run()
        elapsed = time.monotonic() - start
        require(sources == hashes(root, case["paths"]), "trial changed the fixture")
        require(all(inputs[k] == v for k, v in hashes(root, case["tests"]).items()),
                "trial modified its tests")
        return {"suite_sha256": suite_id, "sources": sources,
                "passed": sorted(k for k, ok in outcomes.items() if ok),
                "failed": sorted(k for k, ok in outcomes.items() if not ok),
                "commands": suite.calls, "elapsed_seconds": round(elapsed, 3)}


def compare_control(before, after, patch):
    revisions = [{"path": name, "before": value, "after": after["sources"][name]}
                 for name, value in before["sources"].items()]
    def obs(row):
        return {key: row[key] for key in ("suite_sha256", "sources", "passed", "failed")}
    result = compare({"patch": patch, "revisions": revisions}, obs(before), obs(after))
    return {k: result[k] for k in ("status", "fixed", "preserved", "regressed", "still_failing")}


def trial(case, control, siblings, build, logs):
    row = {"id": case["id"], "parent_commit": case["parent"], "reference_commit": case["commit"]}
    for variant in ("parent", "direct", "reference"):
        result = observe(case, siblings, build, logs, variant, control)
        row[variant] = result
        print(case["id"], variant, len(result["passed"]), "passed", len(result["failed"]),
              "failed", flush=True)
    row["direct_comparison"] = compare_control(row["parent"], row["direct"], control["patch"])
    patch = git(siblings / case["repo"], "diff", "--no-ext-diff", case["parent"],
                case["commit"], "--", *case["paths"]).decode()
    row["reference_comparison"] = compare_control(row["parent"], row["reference"], patch)
    require(row["parent"]["failed"] and not row["reference"]["failed"], "invalid controls")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True, help="private scratch for logs and Cargo outputs")
    parser.add_argument("--case", action="append")
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2, choices=[1, 2, 3])
    args = parser.parse_args()
    work = args.work.resolve()
    logs = work / "trials"
    logs.mkdir(exist_ok=True, parents=True)
    tasks = PILOT / "contracts.json"
    direct = PILOT / "direct.json"
    batch = json.loads(direct.read_bytes())
    require(batch["contract_sha256"] == digest(tasks.read_bytes()), "unsealed contracts")
    controls = {c["id"]: c for c in batch["cases"]}
    cases = [c for c in json.loads(tasks.read_bytes())["cases"] if not args.case or c["id"] in args.case]
    require(len(cases) == (len(args.case) if args.case else 10), "unknown or duplicate case")
    problems = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        jobs = [(c["id"], pool.submit(trial, c, controls[c["id"]], args.siblings.resolve(),
                                      work / "build", logs)) for c in cases]
        rows = []
        for name, future in jobs:
            try:
                data = future.result()
                (logs / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
                rows.append(data)
            except Exception as exc:
                print(name, type(exc).__name__, str(exc)[-600:], flush=True)
                problems.append(name)
    require(not problems, f"unresolved trials: {problems}")
    result = {"schema": "ocelot.ticket_checks.v1", "contract_sha256": digest(tasks.read_bytes()),
              "control_sha256": digest(direct.read_bytes()), "sdk_support": SDK,
              "scope": "Offline task-specific checks on parent, direct Codex feasibility control and "
                       "historical implementation. No Ocelot patch to run in the frozen condition.",
              "cases": rows}
    args.report.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
