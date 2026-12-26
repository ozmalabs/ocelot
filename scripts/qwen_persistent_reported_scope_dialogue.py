#!/usr/bin/env python3
"""Replay the original eight-turn station dialogue through isolated learners."""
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
from substrate.world_adapter import WorldAdapter  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _transcript() -> tuple[list[dict], dict]:
    initial_path = ROOT / "evaluation/reports/qwen_persistent_conversation_pilot_20261216.partial.json"
    continuation_path = ROOT / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.json"
    initial = json.loads(initial_path.read_text())
    continuation = json.loads(continuation_path.read_text())
    station = initial["episodes"][1]["turns"] + continuation["turns"]
    if len(station) != 8 or [row.get("turn") for row in station] != list(range(1, 9)):
        raise ValueError("expected the original complete eight-turn station episode")
    return station, {
        str(initial_path.relative_to(ROOT)): sha(initial_path),
        str(continuation_path.relative_to(ROOT)): sha(continuation_path),
    }


def _propositions(agent, session_id: str) -> list[dict]:
    rows = []
    for node in agent.s.nodes("Proposition"):
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("session_id") != session_id:
            continue
        rows.append({"id": int(node.value),
                     "source_message_id": attrs.get("source_message_id"),
                     "predicate": attrs.get("predicate"),
                     "commitment": attrs.get("commitment"),
                     "holder": attrs.get("holder"),
                     "content": attrs.get("content_surface"),
                     "epistemic_status": attrs.get("epistemic_status"),
                     "source_binding": attrs.get("source_binding", "")})
    return rows


def _arm(checkpoint: Path, arm: str, turns: list[dict], scratch: Path) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"station-eight-turn:{arm}"
    begin_session(agent, session_id)
    exchanges = []
    for row in turns:
        utterance = str(row["qwen_utterance"])
        reply = agent.converse(utterance, speaker="Qwen")
        message = next((m for m in reversed(list(agent.s.nodes("Message")))
                       if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                       and agent.s.node(m)["attrs"].get("text") == utterance), None)
        message_attrs = agent.s.node(message)["attrs"] if message else {}
        props = [p for p in (agent.inner.neighbours(message,
                      "contributes_persistent_proposition") if message else [])]
        exchanges.append({"turn": row["turn"], "qwen_utterance": utterance,
                          "jabberwock_reply": reply,
                          "reply_route": message_attrs.get("communication_route"),
                          "message_id": int(message.value) if message else None,
                          "persistent_proposition_count": len(props),
                          "persistent_propositions": [dict(agent.s.node(p)["attrs"])
                                                       for p in props]})
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{arm}.station.save"
    agent.save(save_path)
    resumed = WorldAdapter.load(save_path)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    rules_after = len(resumed.inner.export_rules())
    begin_session(resumed, session_id)
    questions = [
        "Who said we should wait until Marcus confirms the lift?",
        "What does Jordan think?",
        "What did I revise about the stairs plan?",
        "What did I say before?",
    ]
    answers = []
    for question in questions:
        answer = resumed.converse(question, speaker="IndependentEvaluator")
        query_message = next((message for message in reversed(
            list(resumed.s.nodes("Message")))
            if resumed.s.node(message)["attrs"].get("from") == "interlocutor"
            and resumed.s.node(message)["attrs"].get("text") == question), None)
        query_attrs = resumed.s.node(query_message)["attrs"] if query_message else {}
        plan_id = query_attrs.get("persistent_conversation_answer_plan_id")
        plan = next((node for node in resumed.s.nodes(
            "PersistentConversationAnswerPlan")
            if plan_id is not None and int(node.value) == int(plan_id)), None)
        evidence = (list(resumed.inner.neighbours(
            plan, "based_on_persistent_proposition")) if plan is not None else [])
        evidence_source_ids = sorted({int(source.value)
            for proposition in evidence
            for source in resumed.inner.neighbours(
                proposition, "supported_by_source_message")})
        evidence_source_ids = sorted(set(evidence_source_ids) | {
            int(target.value) for proposition in evidence
            for target in resumed.inner.neighbours(proposition, "corrects_message")})
        answers.append({"query": question, "answer": answer,
                        "route": query_attrs.get("communication_route"),
                        "answer_plan_id": int(plan.value) if plan is not None else None,
                        "evidence_source_message_ids": evidence_source_ids})
    nodes = _propositions(resumed, session_id)
    report_nodes = [node for node in nodes if node["predicate"] == "reported_speech"]
    jordan_belief_nodes = [node for node in nodes
                           if node["predicate"] == "attitude:belief"
                           and str(node["holder"] or "").casefold() == "jordan"]
    corrections = [dict(agent.s.node(node)["attrs"])
                   for node in resumed.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(node)["attrs"].get("session_id") == session_id
                   and agent.s.node(node)["attrs"].get("status") == "applied"]
    correction = corrections[0] if len(corrections) == 1 else {}
    return {
        "arm": arm, "checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
        "qwen_disconnected": True, "turns": exchanges,
        "rule_count_before_save": rules_before, "rule_count_after_reload": rules_after,
        "propositions_after_reload": nodes, "report_nodes": report_nodes,
        "jordan_belief_nodes": jordan_belief_nodes,
        "corrections_after_reload": corrections,
        "post_reload_questions": answers,
        "checks": {
            "full_rule_reload": rules_before == rules_after,
            "eight_turns_replayed": len(exchanges) == 8,
            "reported_source_retained": bool(report_nodes),
            "jordan_belief_retained": bool(jordan_belief_nodes),
            "source_answer_released": bool(answers[0]["answer"])
                and "jordan" in answers[0]["answer"].casefold()
                and answers[0]["route"] == "persistent_conversation_graph"
                and answers[0]["evidence_source_message_ids"]
                and any(int(report["source_message_id"])
                        in answers[0]["evidence_source_message_ids"]
                        for report in report_nodes),
            "stairs_plan_revision_answered": (
                "stairs" in answers[2]["answer"].casefold()
                and not answers[2]["answer"].startswith("ERROR:")
                and "what information should i use" not in
                    answers[2]["answer"].casefold()
                and "we'll figure out the stairs together" in
                    answers[2]["answer"].casefold()
                and "shouldn't count on stairs as a backup" in
                    answers[2]["answer"].casefold()
                and len(corrections) == 1
                and correction.get("correction_alignment")
                    == "unique_same_speaker_quoted_antecedent"
                and correction.get("prior_evidence_retained") is True
                and {int(correction.get("source_message_id") or -1),
                     int(correction.get("target_message_id") or -1)}
                    <= set(answers[2]["evidence_source_message_ids"])),
            "historical_claim_retrieved": (
                "we'll figure out the stairs together" in
                answers[3]["answer"].casefold()
                and "remains in the conversation history" in
                answers[3]["answer"].casefold()
                and len(corrections) == 1
                and {int(corrections[0].get("source_message_id") or -1),
                     int(corrections[0].get("target_message_id") or -1)}
                    <= set(answers[3]["evidence_source_message_ids"])),
        },
    }


def run(checkpoints: dict[str, Path], output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    turns, transcript_hashes = _transcript()
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-station-replay-") as scratch_dir:
        scratch = Path(scratch_dir)
        results = [_arm(path, arm, turns, scratch)
                   for arm, path in checkpoints.items()]
    report = {
        "schema": "qwen_persistent_reported_scope_dialogue_replay.v1",
        "status": "completed", "qwen_calls_during_replay": 0,
        "transcript_sources": transcript_hashes,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "results": results,
        "interpretation_limit": "This is an observed dialogue replay, not an independent held-out trial. The station transcript includes Qwen revising the stairs backup plan in turn 6. The revision check requires an answer naming stairs and a specific revised plan; a generic ask-back is a failure. Query success only counts when the retained proposition is source-linked and survives full-rule reload.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trained-checkpoint", type=Path, required=True)
    parser.add_argument("--no-teaching-checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run({"trained": args.trained_checkpoint,
                          "no_teaching": args.no_teaching_checkpoint}, args.output),
                     ensure_ascii=False))
