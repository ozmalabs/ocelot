"""Measure incremental assistance against the frozen editor, without generating hints from solutions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains.repository_snapshot import read_commit
from evaluation.repository_coding.pilot.attempts import CONTRACTS, run
from evaluation.repository_coding.pilot.screen import EDITOR, PILOT
from evaluation.repository_coding.pilot.verify import observe, compare_control
from evaluation.repository_coding.pilot.withdraw import control
from evaluation.repository_coding.run import digest, git, require


def trial(case, hint, baseline, siblings, work):
    repo = siblings / case["repo"]
    _, pool, _ = read_commit(repo, case["parent"], include_html=False)
    focus = {p: pool[p] for p in case["paths"] if p in pool}
    result = {"id": case["id"], "component": list(focus)}
    ticket = case["ticket"]
    for stage in ["component", "declaration", "example"]:
        if stage != "component":
            ticket += "\n" + hint[stage]
        result[stage + "_attempt"] = run(focus, ticket)
    result["full_plan"] = {"status": "no_known_encoding", "reason": hint["gap"]}
    if "fragment" in hint:
        probe = run(focus, ticket, instructions="\n".join(hint["fragment"]))
        result["partial"] = probe
        if probe["changed"]:
            candidate = control(case, siblings, probe["patch"])
            require({r["path"]: r["after"] for r in candidate["changed"]} == probe["changed"],
                    "proposal does not produce the promised revisions")
            check = observe(case, siblings, work / "build", work / "hints", "partial", candidate)
            result["partial_checks"] = check
            result["partial_comparison"] = compare_control(baseline, check, probe["patch"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--checks", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    require(not git(ROOT, "diff", EDITOR, "--", "runners/coding", "domains/repository_coding.py",
                    "domains/repository_snapshot.py"), "use the frozen editor for assistance trials")
    work = args.work.resolve()
    (work / "hints").mkdir(exist_ok=True, parents=True)
    checks = {c["id"]: c["parent"] for c in json.loads(args.checks.read_bytes())["cases"]}
    tasks = json.loads(CONTRACTS.read_bytes())["cases"]
    path = PILOT / "hints.json"
    hints = json.loads(path.read_bytes())
    rows = []
    for case in tasks:
        name = case["id"]
        result = trial(case, hints[name], checks[name], args.siblings.resolve(), work)
        print(name, result.get("partial", {}).get("status"), result.get("partial_comparison"), flush=True)
        rows.append(result)
    batch = {"schema": "ocelot.ticket_guidance.v1", "editor": EDITOR,
             "scope": "Restrict sources to eligible target paths. Append a declaration clue, then "
                      "one behavioral example, preserving earlier text. No complete encoding known "
                      "with the frozen edits. Additional controlled probes ask for fragments only. "
                      "These cannot count as successful tickets.",
             "contract_sha256": digest(CONTRACTS.read_bytes()), "guidance_sha256": digest(path.read_bytes()),
             "checks_sha256": digest(args.checks.read_bytes()), "cases": rows}
    args.report.write_text(json.dumps(batch, indent=2) + "\n")
