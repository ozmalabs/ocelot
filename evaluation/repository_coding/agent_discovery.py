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
# Extra instruction supplied after inspecting the SDK refusal. Retain
# the original attempt independently even if the editor changes later.
EXTRA_SCOPE = {"sdk-workflow": 'In workflow named "Live projections".'}


def search(world, case, sources, instructions=None, previous=None, *, prepend=False):
    if previous is None:
        result = world.discover_code_change(case["ticket"], sources)
    else:
        result = world.clarify_code_change(previous["request_id"], sources,
                                           instructions=instructions, prepend=prepend)
        require(result["clarifies"] == previous["request_id"], "answer on the wrong request")
    for key in ("files", "bytes", "corpus_sha256"):
        require(result[key] == case[key], f"parent corpus changed for {case['case']} ({key})")
    outcome = observation(result, case["expected"], sources)
    outcome["target_in_leads"] = any(lead["path"] in case["expected"] for lead in result["leads"])
    if result["status"] == "needs_clarification":
        require(not result["patch"] and not result["revisions"], "partial patch on refusal")
    return result, outcome


def verify_history(agent, results):
    """Check each restored request's corpus, leads and ranking scores."""
    from substrate_rs import NodeID

    for result in results:
        request = NodeID(result["request_id"])
        require(agent.inner.has_edge(agent.agent, "considered_code_change", request),
                "lost the search owner")
        origins = [int(n.value) for n in agent.inner.neighbours(request, "clarifies")]
        require(origins == ([result["clarifies"]] if "clarifies" in result else []),
                "lost or misattributed an answer")
        search_node, = agent.inner.neighbours(request, "investigates")
        attrs = agent.s.node(search_node)["attrs"]
        require(attrs["corpus_sha256"] == result["corpus_sha256"], "changed the search corpus")
        leads = [agent.s.node(n)["attrs"] for n in agent.inner.neighbours(request, "suggests")]
        actual = sorted((lead["path"], int(lead["score"])) for lead in leads)
        expected = sorted((lead["path"], lead["score"]) for lead in result["leads"])
        require(actual == expected, "changed a search lead or score")


def trial(siblings, case, checkpoint):
    from substrate.world_adapter import WorldAdapter

    parent, sources, omitted = read_commit(siblings / case["repo"], case["parent"], include_html=False)
    require(parent == case["parent"] and omitted == case["omitted"], "different snapshot")
    row = {k: case[k] for k in ("case", "repo", "parent", "files", "corpus_sha256")}
    with closing(WorldAdapter(seeds=())) as agent:
        first, row["subject"] = search(agent, case, sources)
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        verify_history(agent, [first])
        guidance = "\n".join(case["guidance"])
        result, row["guided"] = search(agent, case, sources, guidance, first)
        history = [first, result]
        before = coding.activity(agent)
        require(before["searches"] == before["requests"] == 2, "missing search evidence")
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as restored:
        require(coding.activity(restored) == before, "search history changed after restart")
        verify_history(restored, history)
        row["history_restored"] = True
        if scope := EXTRA_SCOPE.get(case["case"]):
            row["extra_instruction"] = scope
            result, row["scoped"] = search(restored, case, sources, scope, result, prepend=True)
            history.append(result)
            require(coding.activity(restored)["searches"] == 3, "missing scope clarification")
            restored.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as restored:
        verify_history(restored, history)
        row["answers_restored"] = len(history) - 1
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
                          for row in rows if key in row))
        for key in ("subject", "guided", "scoped")
    }
    summary.update({key: sum(row[key] for row in rows)
                    for key in ("history_restored", "answers_restored", "replayed_and_idempotent")})
    return {
        "schema": "ocelot.agent_discovery.v2",
        "scope": "Known development cases. Exact matches use the prior instructed output hashes. "
                 "Answer each refusal after a restart. One additional scope was supplied after "
                 "seeing the refusal. Replay uses the "
                 "selected files only. No behavior checks were run.",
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
