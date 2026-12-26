#!/usr/bin/env python3
"""Paired Qwen-free topic-return and clarification transcript evaluation."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from scripts.qwen_productive_grammar_experiment import _build_checkpoint  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SESSION = "persistent-topic-return-clarification-v1"
TURNS = [
    ("Narrator", "Leah said that Tomas doubts the ferry leaves at six."),
    ("Narrator", "Mira said that Eli doubts the ferry leaves at six."),
    ("Neighbor", "The paintbrushes are drying in the shed."),
    ("IndependentEvaluator", "What does he doubt about the ferry?"),
    ("IndependentEvaluator", "The bus connection is nearby."),
    ("IndependentEvaluator", "I mean Tomas."),
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _last_inbound(agent, text):
    return next((m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == text), None)


def _run_arm(arm, checkpoint):
    agent = (WorldAdapter.load(checkpoint)
             if arm in {"trained", "transcript_only"}
             else _boot(scheduler=False, learner=False))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, SESSION)
    transcript = []
    session_evidence_count_at_query = None
    for index, (speaker, text) in enumerate(TURNS, 1):
        if arm == "transcript_only" and index == 4:
            session = next(s for s in agent.s.nodes("PersistentConversationSession")
                           if agent.s.node(s)["attrs"].get("session_id") == SESSION)
            for proposition in list(agent.inner.neighbours(
                    session, "contains_persistent_proposition")):
                agent.inner.remove_edge(
                    session, "contains_persistent_proposition", proposition)
        if index == 4:
            session = next(s for s in agent.s.nodes("PersistentConversationSession")
                           if agent.s.node(s)["attrs"].get("session_id") == SESSION)
            session_evidence_count_at_query = len(list(agent.inner.neighbours(
                session, "contains_persistent_proposition")))
        reply = agent.converse(text, speaker=speaker)
        message = _last_inbound(agent, text)
        attrs = agent.s.node(message)["attrs"] if message is not None else {}
        transcript.append({"turn": index, "speaker": speaker, "input": text,
                           "reply": reply,
                           "route": attrs.get("communication_route"),
                           "message_id": int(message.value) if message else None,
                           "propositions": attrs.get(
                               "persistent_proposition_count", 0)})
        if index == 5:
            rules_before = len(agent.inner.export_rules())
            with tempfile.TemporaryDirectory(prefix="persistent-topic-reload-") as d:
                save = Path(d) / "checkpoint.save"
                agent.save(save)
                agent = WorldAdapter.load(save)
            agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            begin_session(agent, SESSION)
            rules_after = len(agent.inner.export_rules())
    source_props = [p for p in agent.s.nodes("Proposition")
                    if agent.s.node(p)["attrs"].get("session_id") == SESSION]
    session_node = next(s for s in agent.s.nodes("PersistentConversationSession")
                        if agent.s.node(s)["attrs"].get("session_id") == SESSION)
    session_evidence_count = len(list(agent.inner.neighbours(
        session_node, "contains_persistent_proposition")))
    clarification_nodes = [c for c in agent.s.nodes(
        "PersistentConversationClarification")
        if agent.s.node(c)["attrs"].get("session_id") == SESSION]
    query_message = _last_inbound(agent, TURNS[3][1])
    resolution_message = _last_inbound(agent, TURNS[5][1])
    plan_id = (agent.s.node(resolution_message)["attrs"].get(
        "persistent_conversation_answer_plan_id") if resolution_message else None)
    answer_plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
                    if plan_id is not None and int(p.value) == int(plan_id)]
    source_ids = []
    if answer_plans:
        for proposition in agent.inner.neighbours(
                answer_plans[0], "based_on_persistent_proposition"):
            source_ids.extend(int(m.value) for m in agent.inner.neighbours(
                proposition, "supported_by_source_message"))
    status = (agent.s.node(clarification_nodes[0])["attrs"].get("status")
              if len(clarification_nodes) == 1 else None)
    resolved_holder = (agent.s.node(clarification_nodes[0])["attrs"].get(
        "resolved_holder") if len(clarification_nodes) == 1 else None)
    clarif_reply = transcript[3]["reply"]
    final_reply = transcript[5]["reply"]
    if arm == "trained":
        passed = ("Tomas" in clarif_reply and "Eli" in clarif_reply
                  and "Who did you mean" in clarif_reply
                  and "Tomas" in final_reply and "ferry leaves at six" in final_reply
                  and "as Leah reported" in final_reply
                  and status == "resolved" and resolved_holder == "Tomas"
                  and bool(source_ids) and rules_before == rules_after)
    else:
        passed = (not clarification_nodes
                  and "Tomas" not in final_reply
                  and "Eli" not in final_reply
                  and (arm != "transcript_only"
                       or session_evidence_count_at_query == 0))
    return {
        "arm": arm, "post_reload": True, "qwen_disconnected": True,
        "transcript": transcript,
        "retained_proposition_count": len(source_props),
        "session_evidence_edge_count": session_evidence_count,
        "session_evidence_edge_count_at_query": session_evidence_count_at_query,
        "clarification_node_count": len(clarification_nodes),
        "clarification_status": status, "resolved_holder": resolved_holder,
        "resolution_source_message_ids": source_ids,
        "rule_count_before_reload": rules_before,
        "rule_count_after_reload": rules_after,
        "reload_pass": rules_before == rules_after,
        "passed": passed,
    }


def run(output: Path):
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="persistent-topic-learner-") as d:
        checkpoint = Path(d) / "trained.save"
        _build_checkpoint("trained", checkpoint)
        results = [_run_arm(arm, checkpoint)
                   for arm in ("trained", "no_teaching", "transcript_only")]
    report = {
        "schema": "qwen_persistent_topic_clarification_eval.v2",
        "status": "completed",
        "scenario": "two same-topic reported attitudes; unrelated interruption; ambiguous pronoun question; unrelated response; save/reload; explicit referent answer, with no-teaching and transcript-only controls",
        "implementation_sha256": sha(ROOT / "domains/persistent_conversation.py"),
        "wall_seconds": round(time.monotonic() - started, 3),
        "qwen_calls": 0,
        "results": results,
        "score": {arm: {"passed": sum(r["passed"] for r in results
                                     if r["arm"] == arm), "total": 1}
                  for arm in ("trained", "no_teaching", "transcript_only")},
        "limitations": [
            "One targeted pronoun and topic family; this is not a broad held-out reference suite.",
            "The no-teaching control is required to withhold names; it is not expected to resolve the referent.",
            "No local Qwen dialogue was run because the production worker currently has two active Qwen requests.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "score": report["score"],
                      "wall_seconds": report["wall_seconds"]}, indent=2))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output)
