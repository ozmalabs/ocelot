#!/usr/bin/env python3
"""Qwen-free save/reload evaluation of attitude polarity and scope contrasts."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session, _content_for  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MANIFEST = ROOT / "data/curricula/qwen_persistent_attitude_polarity_v1.json"
TRAINED = ROOT / "evaluation/reports/qwen_persistent_thinks_transfer_20261217-scope-audit-v2.save"
CODE_FILES = (
    ROOT / "domains/persistent_conversation.py",
    ROOT / "domains/dialogue_relation_learning.py",
    ROOT / "domains/proposition_commitment_constructions.py",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _message(agent, text: str):
    return next((node for node in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(node)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(node)["attrs"].get("text") == text), None)


def _session_props(agent, session_id: str):
    session = next((node for node in agent.s.nodes("PersistentConversationSession")
                    if agent.s.node(node)["attrs"].get("session_id") == session_id), None)
    return (list(agent.inner.neighbours(session, "contains_persistent_proposition"))
            if session is not None else [])


def _answer_evidence(agent, message, source_message_id: int | None):
    attrs = agent.s.node(message)["attrs"] if message is not None else {}
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    plan = next((node for node in agent.s.nodes("PersistentConversationAnswerPlan")
                 if plan_id is not None and int(node.value) == int(plan_id)), None)
    propositions = (list(agent.inner.neighbours(plan, "based_on_persistent_proposition"))
                   if plan is not None else [])
    ids = []
    linked_only_to_turn = bool(propositions)
    for proposition in propositions:
        links = list(agent.inner.neighbours(proposition, "supported_by_source_message"))
        source_ids = [int(node.value) for node in links]
        ids.extend(source_ids)
        linked_only_to_turn = (linked_only_to_turn and len(source_ids) == 1
                               and source_message_id in source_ids)
    return plan, propositions, ids, linked_only_to_turn


def _run_case(case: dict, arm: str, scratch: Path) -> dict:
    if arm in {"trained", "withdrawn", "restored", "transcript_only"}:
        agent = WorldAdapter.load(TRAINED)
    else:
        agent = _boot(scheduler=False, learner=False)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    construction = next((node for node in agent.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if agent.s.node(node)["attrs"].get("construction_key")
        == "PARTICIPANT_THINKS"), None)
    if arm == "withdrawn" and construction is not None:
        agent.s.set_attr(construction, "status", "withdrawn")

    session_id = f"attitude-polarity:{arm}:{case['id']}"
    begin_session(agent, session_id)
    turn_reply = agent.converse(case["turn"], speaker="Nora")
    turn_message = _message(agent, case["turn"])
    turn_id = int(turn_message.value) if turn_message else None
    props_before_mask = _session_props(agent, session_id)
    parent = next((proposition for proposition in props_before_mask
                   if agent.s.node(proposition)["attrs"].get("holder") == "Mira"
                   and agent.s.node(proposition)["attrs"].get("commitment")
                   == case["expected_commitment"]
                   and agent.s.node(proposition)["attrs"].get("polarity")
                   == case["expected_polarity"]), None)
    parent_content = _content_for(agent, parent) if parent is not None else ""
    message_attrs = agent.s.node(turn_message)["attrs"] if turn_message else {}

    masked = 0
    if arm == "transcript_only":
        for proposition in list(props_before_mask):
            agent.s.remove_node(proposition)
            masked += 1
        parent = None
        parent_content = ""
    agent.converse("The paintbrushes are drying in the shed.", speaker="Neighbor")
    rules_before = len(agent.inner.export_rules())
    with tempfile.TemporaryDirectory(prefix="attitude-polarity-reload-") as directory:
        checkpoint = Path(directory) / "learner.save"
        agent.save(checkpoint)
        agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())
    answer = agent.converse(case["query"], speaker="IndependentEvaluator")
    query_message = _message(agent, case["query"])
    query_attrs = agent.s.node(query_message)["attrs"] if query_message else {}
    _, answer_props, source_ids, evidence_linked = _answer_evidence(
        agent, query_message, turn_id)
    answer_content = all(text.casefold() in answer.casefold()
                         for text in case["answer_contains"])
    answer_exclusions = not any(text.casefold() in answer.casefold()
                                for text in case["answer_excludes"])
    correct_graph = bool(
        parent is not None
        and case["expected_content"].casefold() in parent_content.casefold()
        and int(agent.s.node(parent)["attrs"].get("source_message_id") or -1)
        == turn_id)
    route_pass = (query_attrs.get("communication_route")
                  == "persistent_conversation_graph"
                  and evidence_linked)
    positive_expected = arm in {"trained", "restored"}
    if positive_expected:
        passed = (correct_graph and answer_content and answer_exclusions and route_pass
                  and rules_before == rules_after)
    elif arm == "withdrawn" and case["id"] == "denial_not_nonbelief":
        # Withdrawing only the Qwen-acquired think construction must leave the
        # separately learned denial construction intact.
        denial = next((node for node in _session_props(agent, session_id)
                       if agent.s.node(node)["attrs"].get("commitment") == "denial"
                       and agent.s.node(node)["attrs"].get("holder") == "Mira"), None)
        passed = (denial is not None and answer_content and answer_exclusions
                  and route_pass and rules_before == rules_after)
    else:
        target_in_answer = (case["expected_content"].casefold() in answer.casefold()
                            or any(text.casefold() in answer.casefold()
                                   for text in case["answer_contains"]
                                   if len(text) > 12))
        passed = (parent is None and not target_in_answer
                  and query_attrs.get("communication_route")
                  != "persistent_conversation_graph"
                  and not answer_props and rules_before == rules_after
                  and (arm != "transcript_only" or masked > 0))

    return {
        "case_id": case["id"], "arm": arm, "turn": case["turn"],
        "turn_reply": turn_reply, "turn_source_message_id": turn_id,
        "turn_capture_status": message_attrs.get("persistent_proposition_capture"),
        "target_proposition_count_before_mask": len(props_before_mask),
        "target_graph_commitment": (agent.s.node(parent)["attrs"].get("commitment")
                                     if parent is not None and agent.s.has_node(parent)
                                     else None),
        "target_graph_polarity": (agent.s.node(parent)["attrs"].get("polarity")
                                  if parent is not None and agent.s.has_node(parent)
                                  else None),
        "target_graph_holder": (agent.s.node(parent)["attrs"].get("holder")
                                if parent is not None and agent.s.has_node(parent)
                                else None),
        "target_graph_content": parent_content,
        "query": case["query"], "answer": answer,
        "answer_route": query_attrs.get("communication_route"),
        "answer_evidence_source_message_ids": source_ids,
        "answer_evidence_linked_to_turn": evidence_linked,
        "transcript_only_masked_propositions": masked,
        "rules_before_reload": rules_before,
        "rules_after_reload": rules_after,
        "answer_content_pass": answer_content,
        "answer_exclusion_pass": answer_exclusions,
        "matched_positive_arm": positive_expected,
        "passed": passed,
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(MANIFEST.read_text())
    started = time.monotonic()
    results = []
    with tempfile.TemporaryDirectory(prefix="attitude-polarity-eval-") as directory:
        scratch = Path(directory)
        for arm in ("trained", "no_teaching", "withdrawn", "restored", "transcript_only"):
            for case in manifest["cases"]:
                results.append(_run_case(case, arm, scratch))
    scores = {arm: {"passed": sum(row["passed"] for row in results
                                   if row["arm"] == arm), "total": len(manifest["cases"])}
              for arm in ("trained", "no_teaching", "withdrawn", "restored",
                          "transcript_only")}
    report = {
        "schema": "qwen_persistent_attitude_polarity_eval.v1",
        "status": "completed",
        "passed": all(score["passed"] == score["total"]
                       for score in scores.values()),
        "manifest": str(MANIFEST.relative_to(ROOT)),
        "manifest_sha256": _sha(MANIFEST),
        "trained_checkpoint": str(TRAINED.relative_to(ROOT)),
        "trained_checkpoint_sha256": _sha(TRAINED),
        "code_hashes": {path.relative_to(ROOT).as_posix(): _sha(path)
                        for path in CODE_FILES},
        "qwen_connected": False,
        "wall_seconds": round(time.monotonic() - started, 3),
        "scores": scores,
        "results": results,
        "interpretation_limit": (
            "This is a matched, narrow polarity transfer test for one learned participant-belief "
            "construction. No-teaching, withdrawal and transcript-only rows pass by withholding; "
            "they are controls, not learned performance."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output), ensure_ascii=False))
