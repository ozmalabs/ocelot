#!/usr/bin/env python3
"""Qwen-free test of dialogue-local evidence after full checkpoint reloads."""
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

MANIFEST = ROOT / "data/curricula/qwen_persistent_session_scope_v1.json"
IMPLEMENTATION = ROOT / "domains/persistent_conversation.py"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inbound(agent, text: str):
    return next((message for message in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(message)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(message)["attrs"].get("text") == text), None)


def _props(agent, session_id: str):
    session = next((node for node in agent.s.nodes(
        "PersistentConversationSession")
        if agent.s.node(node)["attrs"].get("session_id") == session_id), None)
    return (list(agent.inner.neighbours(session, "contains_persistent_proposition"))
            if session is not None else [])


def _run_arm(arm: str, trained_checkpoint: Path, manifest: dict,
             scratch: Path) -> dict:
    agent = (WorldAdapter.load(trained_checkpoint)
             if arm in {"trained", "transcript_only"}
             else _boot(scheduler=False, learner=False))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    prior, empty, current = (manifest[name] for name in
                             ("prior_session", "empty_session", "new_session"))

    begin_session(agent, prior["id"])
    prior_reply = agent.converse(prior["claim"], speaker="ScenarioSource")
    prior_message = _inbound(agent, prior["claim"])
    prior_props = _props(agent, prior["id"])
    prior_source_id = int(prior_message.value) if prior_message else None

    before_reload = len(agent.inner.export_rules())
    before_first_reload = scratch / f"{arm}.before-clean.save"
    agent.save(before_first_reload)
    agent = WorldAdapter.load(before_first_reload)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, empty["id"])
    empty_answer = agent.converse(empty["query"], speaker="IndependentEvaluator")
    empty_message = _inbound(agent, empty["query"])
    empty_attrs = agent.s.node(empty_message)["attrs"] if empty_message else {}
    empty_isolated = (not any(value.casefold() in empty_answer.casefold()
                              for value in empty["must_not_contain"])
                      and empty_attrs.get("communication_route")
                      != "persistent_conversation_graph"
                      and not empty_attrs.get(
                          "persistent_conversation_answer_plan_id"))

    begin_session(agent, current["id"])
    current_reply = agent.converse(current["claim"], speaker="ScenarioSource")
    current_message = _inbound(agent, current["claim"])
    current_source_id = int(current_message.value) if current_message else None
    current_props_before_mask = _props(agent, current["id"])
    masked_count = 0
    if arm == "transcript_only":
        # Preserve all Message nodes and text but remove the semantic propositions
        # from this disposable arm before its post-reload question.
        for proposition in list(current_props_before_mask):
            agent.s.remove_node(proposition)
            masked_count += 1
    agent.converse(current["interruption"], speaker="Neighbor")
    before_second_reload = len(agent.inner.export_rules())
    after_interruption_reload = scratch / f"{arm}.after-interruption.save"
    agent.save(after_interruption_reload)
    agent = WorldAdapter.load(after_interruption_reload)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, current["id"])
    after_second_reload = len(agent.inner.export_rules())
    current_answer = agent.converse(current["query"], speaker="IndependentEvaluator")
    query_message = _inbound(agent, current["query"])
    query_attrs = agent.s.node(query_message)["attrs"] if query_message else {}
    plan_id = query_attrs.get("persistent_conversation_answer_plan_id")
    plan = next((node for node in agent.s.nodes("PersistentConversationAnswerPlan")
                 if plan_id is not None and int(node.value) == int(plan_id)), None)
    evidence = (list(agent.inner.neighbours(plan, "based_on_persistent_proposition"))
                if plan is not None else [])
    evidence_sources = []
    evidence_is_current_only = bool(evidence)
    for proposition in evidence:
        links = list(agent.inner.neighbours(proposition,
                                            "supported_by_source_message"))
        ids = [int(message.value) for message in links]
        evidence_sources.extend(ids)
        evidence_is_current_only = (evidence_is_current_only and len(ids) == 1
                                    and ids[0] == current_source_id)

    no_private_leak = not any(value.casefold() in current_answer.casefold()
                              for value in current["must_not_contain"])
    if arm == "trained":
        current_positive = (
            current["expected_source"].casefold() in current_answer.casefold()
            and current["expected_content"].casefold() in current_answer.casefold()
            and query_attrs.get("communication_route")
            == "persistent_conversation_graph"
            and evidence_is_current_only and no_private_leak)
    else:
        current_positive = (
            current["expected_content"].casefold() not in current_answer.casefold()
            and query_attrs.get("communication_route")
            != "persistent_conversation_graph"
            and not evidence and no_private_leak)
    reload_pass = before_reload == len(agent.inner.export_rules())
    passed = empty_isolated and current_positive and reload_pass
    return {
        "arm": arm,
        "qwen_disconnected": True,
        "prior_claim_reply": prior_reply,
        "prior_session_id": prior["id"],
        "prior_source_message_id": prior_source_id,
        "prior_retained_proposition_count": len(prior_props),
        "empty_session_id": empty["id"],
        "empty_session_query": empty["query"],
        "empty_session_answer": empty_answer,
        "empty_session_route": empty_attrs.get("communication_route"),
        "empty_session_has_no_private_leak": empty_isolated,
        "new_session_id": current["id"],
        "new_source_message_id": current_source_id,
        "new_claim_reply": current_reply,
        "interruption": current["interruption"],
        "query": current["query"],
        "answer": current_answer,
        "answer_route": query_attrs.get("communication_route"),
        "answer_evidence_source_message_ids": evidence_sources,
        "answer_evidence_is_current_session_only": evidence_is_current_only,
        "old_private_content_absent": no_private_leak,
        "transcript_only_masked_propositions": masked_count,
        "rules_before_reload": before_reload,
        "rules_after_reload": after_second_reload,
        "rule_reload_pass": reload_pass,
        "passed": passed,
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(MANIFEST.read_text())
    trained_path = output.with_suffix(".trained.save")
    _build_checkpoint("trained", trained_path)
    started = time.monotonic()
    results = []
    with tempfile.TemporaryDirectory(prefix="qwen-session-scope-") as directory:
        scratch = Path(directory)
        for arm in ("trained", "no_teaching", "transcript_only"):
            results.append(_run_arm(arm, trained_path, manifest, scratch))
    report = {
        "schema": "qwen_persistent_session_scope_eval.v1",
        "status": "completed",
        "manifest": str(MANIFEST.relative_to(ROOT)),
        "manifest_sha256": _sha(MANIFEST),
        "implementation_sha256": _sha(IMPLEMENTATION),
        "qwen_connected": False,
        "wall_seconds": round(time.monotonic() - started, 3),
        "results": results,
        "scores": {row["arm"]: {"passed": int(row["passed"]), "total": 1}
                   for row in results},
        "limits": [
            "This checks one source and proposition contrast across three dialogues.",
            "It establishes dialogue-local retrieval and leakage control, not broad cross-session learning.",
        ],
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
