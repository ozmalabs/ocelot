#!/usr/bin/env python3
"""Counterfactual controls for Qwen-taught inherited-source reporting.

All scoring runs with Qwen disconnected. The same unfamiliar dialogue is
replayed through the normal conversation entrypoint, interrupted, saved,
reloaded, and queried. Arms isolate the retained construction from raw
transcript access and other learned constructions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from domains.proposition_commitment_constructions import match_learned_commitment  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

TRAINED = ROOT / "evaluation/reports/qwen_persistent_reported_scope_trained_20261217.save"
BASE = ROOT / "evaluation/reports/qwen_persistent_thinks_transfer_20261217-final4.save"
TURN = "Sana thinks the museum foyer is crowded, but says we should move the visit to Tuesday."
QUERY = "Who reported that?"
CONSTRUCTION = "SUBJECT_INHERITED_REPORT"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _construction(agent):
    rows = [node for node in agent.s.nodes("LearnedPropositionCommitmentConstruction")
            if agent.s.node(node)["attrs"].get("construction_key") == CONSTRUCTION]
    if len(rows) > 1:
        raise AssertionError(f"expected at most one {CONSTRUCTION}, found {len(rows)}")
    return rows[0] if rows else None


def _run_arm(arm: str, checkpoint: Path, *, mutation: str | None,
             scratch: Path) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    construction = _construction(agent)
    if mutation == "withdraw":
        if construction is None:
            raise AssertionError("withdrawal arm lacks acquired construction")
        agent.s.set_attr(construction, "status", "withdrawn")
    elif mutation == "restore":
        if construction is None:
            raise AssertionError("restoration arm lacks acquired construction")
        agent.s.set_attr(construction, "status", "superseded")
        agent.s.set_attr(construction, "status", "retained")

    session_id = f"scope-controls:{arm}"
    begin_session(agent, session_id)
    first_reply = agent.converse(TURN, speaker="ScenarioSource")
    source_message = next((m for m in agent.s.nodes("Message")
                           if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                           and agent.s.node(m)["attrs"].get("text") == TURN), None)
    proposition_ids = [int(p.value) for p in agent.s.nodes("Proposition")
                       if agent.s.node(p)["attrs"].get("session_id") == session_id]
    # Retain the raw dialogue message as an explicit surface-memory control.
    agent.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    save_path = scratch / f"{arm}.save"
    rules_before = len(agent.inner.export_rules())
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())

    retained_before_mask = [p for p in agent.s.nodes("Proposition")
                            if agent.s.node(p)["attrs"].get("session_id") == session_id]
    if mutation == "transcript_only":
        for proposition in retained_before_mask:
            agent.s.remove_node(proposition)
    raw_message_survives = bool(source_message and agent.s.has_node(source_message))
    retained_after_mask = [p for p in agent.s.nodes("Proposition")
                           if agent.s.node(p)["attrs"].get("session_id") == session_id]

    active_construction = _construction(agent)
    # Match only the omitted-subject clause. The full sentence first matches
    # the pre-existing PARTICIPANT_THINKS form and would miscredit that older
    # construction for acquisition of the "says" continuation.
    match = match_learned_commitment(
        agent, "says we should move the visit to Tuesday",
        inherited_reporter="Sana")
    answer = agent.converse(QUERY, speaker="IndependentEvaluator")
    inbound = next((m for m in reversed(list(agent.s.nodes("Message")))
                    if agent.s.node(m)["attrs"].get("text") == QUERY
                    and agent.s.node(m)["attrs"].get("from") == "interlocutor"), None)
    attrs = agent.s.node(inbound)["attrs"] if inbound else {}
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if inbound and any(int(src.value) == int(inbound.value)
                                for src in agent.inner.neighbours(p, "answers_message"))]
    # Some graph schemas link the plan from the message instead of the reverse.
    if inbound and not plans:
        plan_id = attrs.get("persistent_conversation_answer_plan_id")
        plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
                 if plan_id is not None and int(p.value) == int(plan_id)]
    uses_persistent_route = attrs.get("communication_route") == "persistent_conversation_graph"
    answer_names_source = "Sana" in answer and (
        "reported" in answer.casefold() or "source" in answer.casefold())
    if mutation == "transcript_only":
        expected = "abstain_without_graph_claim"
        passed = (not retained_after_mask and raw_message_survives
                  and not uses_persistent_route and not answer_names_source)
    elif mutation == "withdraw" or arm == "no_teaching":
        expected = ("no_construction_without_teaching" if arm == "no_teaching"
                    else "no_inherited_report_after_withdrawal")
        passed = (match is None and not uses_persistent_route
                  and not any(agent.s.node(p)["attrs"].get("predicate") == "reported_speech"
                              for p in retained_after_mask))
    else:
        expected = "source_linked_sana_report"
        reports = [p for p in retained_after_mask
                   if agent.s.node(p)["attrs"].get("predicate") == "reported_speech"
                   and str(agent.s.node(p)["attrs"].get("holder") or "").casefold() == "sana"]
        source_links = (list(agent.inner.neighbours(reports[0], "supported_by_source_message"))
                        if len(reports) == 1 else [])
        source_link_pass = (len(source_links) == 1 and source_message is not None
                            and int(source_links[0].value) == int(source_message.value))
        passed = (bool(match and match.get("construction_key") == CONSTRUCTION)
                  and len(reports) == 1 and source_link_pass
                  and uses_persistent_route and answer_names_source
                  and "not independently verified" in answer.casefold())
    return {
        "arm": arm, "mutation": mutation, "expected": expected,
        "turn": TURN, "first_reply": first_reply, "query": QUERY,
        "answer": answer, "qwen_disconnected": True, "post_reload": True,
        "rules_before_save": rules_before, "rules_after_reload": rules_after,
        "rule_reload_pass": rules_before == rules_after,
        "construction_status": (agent.s.node(active_construction)["attrs"].get("status")
                                 if active_construction else None),
        "construction_match": bool(match and match.get("construction_key") == CONSTRUCTION),
        "matched_construction": match.get("construction_key") if match else None,
        "source_message_id": int(source_message.value) if source_message else None,
        "raw_dialogue_message_survives": raw_message_survives,
        "propositions_before_mask": len(retained_before_mask),
        "propositions_after_mask": len(retained_after_mask),
        "answer_route": attrs.get("communication_route"),
        "answer_plan_count": len(plans), "passed": passed,
    }


def run(output: Path, trained: Path = TRAINED, base: Path = BASE) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-reported-scope-controls-") as temp:
        scratch = Path(temp)
        arms = [
            _run_arm("trained", trained, mutation=None, scratch=scratch),
            _run_arm("no_teaching", base, mutation=None, scratch=scratch),
            _run_arm("withdrawn", trained, mutation="withdraw", scratch=scratch),
            _run_arm("restored", trained, mutation="restore", scratch=scratch),
            _run_arm("transcript_only", trained, mutation="transcript_only", scratch=scratch),
        ]
    result = {
        "schema": "qwen_persistent_reported_scope_controls.v1",
        "status": "completed", "qwen_connected": False,
        "inputs": {"trained": {"path": str(trained), "sha256": _sha(trained)},
                   "base": {"path": str(base), "sha256": _sha(base)}},
        "dialogue_sha256": hashlib.sha256(TURN.encode()).hexdigest(),
        "wall_seconds": round(time.monotonic() - started, 3),
        "arms": arms,
        "scores": {arm["arm"]: {"passed": int(arm["passed"]), "total": 1}
                   for arm in arms},
        "interpretation": (
            "Only the trained and restored arms may use the inherited-source form. "
            "No-teaching and withdrawn arms test construction necessity. The "
            "transcript-only arm retains the raw source Message but masks all "
            "session propositions before querying, testing whether answer release "
            "uses structured retained learning rather than raw dialogue text."),
        "rerun_command": (
            "PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot "
            "python scripts/qwen_persistent_reported_scope_controls.py "
            "--output /tmp/qwen-reported-scope-controls.json"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trained", type=Path, default=TRAINED)
    parser.add_argument("--base", type=Path, default=BASE)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.trained, args.base), ensure_ascii=False))
