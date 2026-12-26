"""Replay the pinned repository searches through a running, restartable Ocelot.

The agent receives the parent snapshots, subject and optionally the recorded
instructions. Only the evaluator sees the expected output hashes. No sibling
source is executed or written.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.locate import REPORTS, observation
from evaluation.repository_coding.run import digest, git, require
from scripts.measure_ocelot_utilisation import native_identity

BASELINE = REPORTS / "ocelot_coding_discovery_20261226.json"


def search(world, case, sources, instructions):
    result = world.discover_code_change(case["ticket"], sources, instructions=instructions)
    for key in ("files", "bytes", "corpus_sha256"):
        require(result[key] == case[key], f"parent corpus changed for {case['case']} ({key})")
    outcome = observation(result, case["expected"], sources)
    outcome["target_in_leads"] = any(lead["path"] in case["expected"] for lead in result["leads"])
    if result["status"] == "needs_clarification":
        require(not result["patch"] and not result["revisions"], "partial patch on refusal")
    return result, outcome


def trial(siblings, case, checkpoint):
    from substrate.world_adapter import WorldAdapter

    parent, sources, omitted = read_commit(siblings / case["repo"], case["parent"])
    require(parent == case["parent"] and omitted == case["omitted"], "different snapshot")
    row = {k: case[k] for k in ("case", "repo", "parent", "files", "corpus_sha256")}
    with closing(WorldAdapter(seeds=())) as agent:
        _, row["subject"] = search(agent, case, sources, None)
        result, row["guided"] = search(agent, case, sources, "\n".join(case["guidance"]))
        before = coding.activity(agent)
        require(before["searches"] == before["requests"] == 2, "missing search evidence")
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as restored:
        require(coding.activity(restored) == before, "search history changed after restart")
        row["history_restored"] = True
        if result["status"] == "proposed":
            # A saved plan operates on explicit inputs. Use only the files
            # the original search selected, without consulting the answer.
            selected = {r["path"]: sources[r["path"]] for r in result["revisions"]}
            replay = restored.replay_code_change(result["request_id"], selected)
            require(replay["patch"] == result["patch"] and replay["revisions"] == result["revisions"],
                    "proposal changed on replay")
            updated = {r["path"]: r.get("updated", selected[r["path"]]) for r in replay["revisions"]}
            repeat = restored.replay_code_change(result["request_id"], updated)
            require(repeat["status"] == "already_satisfied" and not repeat["patch"],
                    "replay changed the proposed source twice")
            row["replayed_and_idempotent"] = True
        else:
            row["replayed_and_idempotent"] = False
        activity = coding.activity(restored)
        require(not any(activity["reported_comparisons"].values()), "unexpected test credit")
    return row


def run(siblings):
    engine = native_identity()
    cases = json.loads(BASELINE.read_bytes())["cases"]
    with TemporaryDirectory(prefix="ocelot-search-") as directory:
        rows = [trial(siblings, case, Path(directory) / f"{index}.save")
                for index, case in enumerate(cases)]
    summary = {
        key: dict(Counter("exact" if row[key]["reproduced"] else row[key]["status"]
                          for row in rows))
        for key in ("subject", "guided")
    }
    summary.update({key: sum(row[key] for row in rows)
                    for key in ("history_restored", "replayed_and_idempotent")})
    return {
        "schema": "ocelot.agent_discovery.v1",
        "scope": "Known development cases. Exact matches use the prior instructed output hashes. "
                 "Replay uses the selected files only. No behavior checks were run.",
        "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
        "tracked_changes": bool(git(ROOT, "status", "--porcelain", "--untracked-files=no")),
        "engine": engine, "editor_sha256": digest(coding._ENGINE.read_bytes()),
        "baseline": str(BASELINE.relative_to(ROOT)), "baseline_sha256": digest(BASELINE.read_bytes()),
        "summary": summary, "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = run(args.siblings.resolve())
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    print(report["summary"])
