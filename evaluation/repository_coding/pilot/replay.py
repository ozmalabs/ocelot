"""Replay the archived results against the currently built local editor."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding import discovery
from evaluation.repository_coding.pilot import development as d, dependencies, choices
from evaluation.repository_coding.run import digest, git, require, ROOT

REPORTS = ROOT / "evaluation/reports"


def archived(label):
    return json.loads((REPORTS / f"ocelot_coding_{label}_20261226.json").read_bytes())


def run_one(task, expected, parent, siblings, work):
    label = task["id"]
    require(label == expected["id"], "changed order")
    revision, files, _ = read_commit(siblings / task["repo"], task["parent"], include_html=False)
    require(revision == task["parent"], "changed revision")
    first, _, _ = d.generate(task, files)
    for key in ("status", "changed", "corpus_sha256", "patch_sha256"):
        require(first[key] == expected["ticket_only"][key], f"changed first outcome for {label}")
    trial = {"id": label, "ticket": first["status"]}
    if "supervised" not in expected:
        return trial
    plan = json.loads((dependencies.LINKED / f"{label}.json").read_bytes())
    path, = task["paths"]
    source = files[path]
    renamed, missing = d.variations(label, source)
    for tag, scope in (("drift", {**files, path: missing}), ("conflict", {**files, "collision/" + path: source})):
        probe, _, _ = d.generate(task, scope, plan)
        require(probe["status"] == "needs_clarification" and not probe["changed"], "false proposal")
        trial[tag] = probe["status"]
    for tag, text in (("supervised", source), ("renamed", renamed)):
        scope = {**files, path: text}
        result, changes, patch = d.generate(task, scope, plan)
        require(list(changes) == [path] and patch == expected[tag]["patch"], f"new {label} {tag} patch")
        require(result["corpus_sha256"] == expected[tag]["corpus_sha256"], "changed input")
        again, _, _ = d.generate(task, {**scope, **changes}, plan)
        require(again["status"] == "already_satisfied", f"second edit for {label}")
        trial[tag] = {"patch_sha256": result["patch_sha256"], "repeated": again["status"]}
        if work:
            control = d.materialize(path, source, changes[path], patch if tag == "supervised" else None)
            before = parent if tag == "supervised" else expected[tag]["parent"]
            after = d.measure(task, siblings, work, tag, control, before)["checks"]
            require(after["passed"] == expected[tag]["checks"]["passed"] and not after["failed"],
                    f"different check outcomes for {label}")
            require(after["sources"] == expected[tag]["checks"]["sources"], "changed source bytes")
            trial[tag]["passed"] = len(after["passed"])
            trial[tag]["suite_sha256"] = after["suite_sha256"]
        print(label, tag, "verified", flush=True)
    return trial


def replay(siblings, work, jobs):
    if work:
        (work / "logs").mkdir(parents=True, exist_ok=True)
    old = discovery.run(siblings)
    require(old["cases"] == archived("discovery")["cases"], "earlier instructed results changed")
    assisted = [choices.trial(siblings / name, trial)
                for name, repo in archived("transfer")["repositories"].items() for trial in repo["trials"]]
    require(assisted == archived("transfer_hints")["trials"], "transfer result changed")
    tasks = json.loads(d.CONTRACTS.read_bytes())["cases"]
    checks = {r["id"]: r["parent"] for r in archived("ticket_checks")["cases"]}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        results = [pool.submit(run_one, task, expected, checks[task["id"]], siblings, work)
                   for task, expected in zip(tasks, archived("dependencies")["cases"], strict=True)]
        rows = [job.result() for job in results]
    return {"schema": "ocelot.coding_replay.v1",
            "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
            "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "driver_sha256": digest(Path(__file__).read_bytes()),
            "inputs": old["inputs"], "earlier": old["summary"], "transfer_cases": len(assisted),
            "scope": "Same archived development problems. The reference parent observations "
                     "are reused. Fresh candidate checks run only with --check-work.",
            "fresh_candidate_checks": bool(work), "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--check-work", type=Path,
                        help="execute trusted candidate checks using this scratch directory")
    parser.add_argument("--jobs", type=int, default=2, choices=[1, 2, 3])
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    scratch = args.check_work.resolve() if args.check_work else None
    result = replay(args.siblings.resolve(), scratch, args.jobs)
    args.report.write_text(json.dumps(result, indent=2) + "\n")
