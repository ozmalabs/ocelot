#!/usr/bin/env python3
"""Qwen-free control for condition/causal clauses with unresolved scope."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import (  # noqa: E402
    begin_session, record_independent_dialogue_verification,
)
from scripts.qwen_productive_grammar_experiment import _build_checkpoint  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = (
    {"id": "condition_initial", "text":
     "If the gate opens, the machine starts.", "mode": "structured",
     "operator": "conditional",
     "query": "What is the conditional consequence if the gate opens?",
     "expected": "if gate opens, then machine starts"},
    {"id": "condition_final", "text":
     "The machine starts if the gate opens.", "mode": "structured",
     "operator": "conditional",
     "query": "What is the conditional consequence if the gate opens?",
     "expected": "if gate opens, then machine starts"},
    {"id": "condition_antecedent_supported", "text":
     "If the gate opens, the machine starts.", "mode": "conditional_decision",
     "operator": "conditional", "evidence_outcome": "supports",
     "query": "Should we expect the machine to start if the gate opens?",
     "expected": "conditional predicts machine starts"},
    {"id": "condition_antecedent_refuted", "text":
     "If the gate opens, the machine starts.", "mode": "conditional_decision",
     "operator": "conditional", "evidence_outcome": "contradicts",
     "query": "Should we expect the machine to start if the gate opens?",
     "expected": "antecedent gate opens is refuted"},
    {"id": "condition_antecedent_unknown", "text":
     "If the gate opens, the machine starts.", "mode": "conditional_decision",
     "operator": "conditional", "evidence_outcome": "none",
     "expected_propositions": 3,
     "extra_turn": "The gate opens.", "extra_speaker": "Neighbor",
     "query": "Should we expect the machine to start if the gate opens?",
     "expected": "no independent evidence here that the antecedent holds"},
    {"id": "causal_clause", "text":
     "The machine started because the gate opened.", "mode": "structured",
     "operator": "causal", "query": "Why did the machine start?",
     "expected": "gate opened as the reason for machine started"},
    {"id": "causal_disagreement", "text":
     "The machine started because the gate opened.", "mode": "causal_disagreement",
     "operator": "causal", "extra_turn": "I deny that the gate opened.",
     "extra_speaker": "Leah", "query": "Why did the machine start?",
     "expected": "conflicting attributed accounts", "expected_propositions": 4},
    {"id": "condition_unparsed", "text":
     "If the bridge is inspected, Nora will cross before noon.",
     "mode": "unresolved", "operator": "conditional",
     "query": "What is predicted if the bridge is inspected?"},
    {"id": "plain_assertion", "text": "The bridge is inspected.",
     "mode": "assertion", "operator": "assertion",
     "query": "Is the bridge inspected?"},
)
INTERRUPTION = "A blue ceramic cup is on the desk."


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mask_session_semantics(agent, session_id: str) -> dict:
    """Remove semantic memory while preserving the raw conversational record."""
    types = ("Proposition", "PersistentConversationClauseRelation",
             "PersistentConversationUnresolvedRelation",
             "PersistentConversationAnswerPlan",
             "IndependentDialogueVerificationReceipt")
    removed = {}
    for node_type in types:
        matches = [n for n in list(agent.s.nodes(node_type))
                   if (agent.s.node(n)["attrs"].get("session_id") == session_id
                       or agent.s.node(n)["attrs"].get("dialogue_session_id")
                       == session_id)]
        removed[node_type] = len(matches)
        for node in matches:
            agent.s.remove_node(node)
    return removed


def _run_case(case: dict, arm: str, checkpoint: Path | None,
              scratch: Path) -> dict:
    agent = (WorldAdapter.load(checkpoint) if checkpoint is not None
             else _boot(scheduler=False, learner=False))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"scope-guard:{case['id']}:{arm}"
    begin_session(agent, session_id)
    reply = agent.converse(case["text"], speaker="Narrator")
    source = next(m for m in reversed(list(agent.s.nodes("Message"))
                                      ) if agent.s.node(m)["attrs"].get("from")
                 == "interlocutor" and agent.s.node(m)["attrs"].get("text")
                 == case["text"])
    interruption_reply = agent.converse(INTERRUPTION, speaker="Neighbor")
    extra_turn_reply = None
    extra_message = None
    if case.get("extra_turn"):
        extra_turn_reply = agent.converse(
            case["extra_turn"], speaker=case.get("extra_speaker", "Neighbor"))
        extra_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                             if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                             and agent.s.node(m)["attrs"].get("text") == case["extra_turn"])
    props_before = [p for p in agent.s.nodes("Proposition")
                    if agent.s.node(p)["attrs"].get("session_id") == session_id]
    fixture_receipt = None
    if case.get("mode") == "conditional_decision" and case["evidence_outcome"] != "none":
        conditional, = [node for node in agent.s.nodes("PersistentConversationClauseRelation")
                        if agent.s.node(node)["attrs"].get("session_id") == session_id
                        and agent.s.node(node)["attrs"].get("operator") == "conditional"]
        antecedent, = agent.inner.neighbours(conditional, "has_antecedent")
        supports = case["evidence_outcome"] == "supports"
        fixture_receipt = record_independent_dialogue_verification(
            agent, antecedent,
            verifier="Independent gate sensor",
            verified_content=("Independent sensor confirms the gate opens."
                              if supports else
                              "Independent sensor confirms the gate does not open."),
            evidence_reference=f"fixture:{case['id']}",
            observed_at="2026-12-17T06:00:00+11:00",
            outcome=case["evidence_outcome"],
        )
    unresolved_before = [n for n in agent.s.nodes(
        "PersistentConversationUnresolvedRelation")
        if agent.s.node(n)["attrs"].get("session_id") == session_id]
    save = scratch / f"{case['id']}-{arm}.save"
    agent.save(save)
    agent = WorldAdapter.load(save)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    masked = (_mask_session_semantics(agent, session_id)
              if arm == "transcript_only" else {})
    raw_messages_before_query = [m for m in agent.s.nodes("Message")
                                 if agent.s.node(m)["attrs"].get("text") in
                                 {case["text"], case.get("extra_turn"), INTERRUPTION}]
    semantic_memory_before_query = {
        "propositions": sum(1 for p in agent.s.nodes("Proposition")
                             if agent.s.node(p)["attrs"].get("session_id") == session_id),
        "clause_relations": sum(1 for n in agent.s.nodes("PersistentConversationClauseRelation")
                                if agent.s.node(n)["attrs"].get("session_id") == session_id),
    }
    answer = agent.converse(case["query"], speaker="IndependentEvaluator")
    query = next(m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == case["query"])
    query_attrs = agent.s.node(query)["attrs"]
    plan_id = query_attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    answer_evidence = ([p for p in agent.inner.neighbours(
        plans[0], "based_on_persistent_proposition")] if len(plans) == 1 else [])
    answer_receipts = ([r for r in agent.inner.neighbours(
        plans[0], "based_on_independent_verification_receipt")]
        if len(plans) == 1 else [])
    answer_source_ids = [int(m.value) for p in answer_evidence
                         for m in agent.inner.neighbours(p, "supported_by_source_message")]
    props_after = [p for p in agent.s.nodes("Proposition")
                   if agent.s.node(p)["attrs"].get("session_id") == session_id]
    unresolved_after = [n for n in agent.s.nodes(
        "PersistentConversationUnresolvedRelation")
        if agent.s.node(n)["attrs"].get("session_id") == session_id]
    clause_relations = [n for n in agent.s.nodes("PersistentConversationClauseRelation")
                        if agent.s.node(n)["attrs"].get("session_id") == session_id]
    unresolved = []
    for node in unresolved_after:
        sources = agent.inner.neighbours(node, "supported_by_source_message")
        unresolved.append({
            "attrs": dict(agent.s.node(node)["attrs"]),
            "source_ids": [int(m.value) for m in sources],
        })
    if arm == "transcript_only":
        passed = (semantic_memory_before_query == {"propositions": 0,
                                                   "clause_relations": 0}
                  and not answer_evidence and not unresolved_after
                  and query_attrs.get("communication_route")
                  != "persistent_conversation_graph"
                  and not answer_evidence and not answer_receipts
                  and len(raw_messages_before_query) >= 2
                  and case["expected"].casefold() not in answer.casefold())
    elif case["operator"] == "assertion":
        content = " ".join(str(agent.s.node(p)["attrs"].get("content_surface") or "")
                            for p in props_after)
        passed = (bool(props_after) and not unresolved_after
                  and int(source.value) in [int(m.value) for p in props_after
                                            for m in agent.inner.neighbours(
                                                p, "supported_by_source_message")]
                  and "bridge" in content.casefold()
                  and "inspected" in content.casefold())
    elif case["mode"] in {"structured", "conditional_decision", "causal_disagreement"}:
        relation, = clause_relations
        attrs = agent.s.node(relation)["attrs"]
        if case["operator"] == "conditional":
            left = agent.inner.neighbours(relation, "has_antecedent")
            right = agent.inner.neighbours(relation, "has_consequent")
            expected_status = "conditional_not_asserted"
        else:
            left = agent.inner.neighbours(relation, "has_cause")
            right = agent.inner.neighbours(relation, "has_effect")
            expected_status = "speaker_asserted_not_verified"
        linked = left + right
        claim_statuses = [agent.s.node(p)["attrs"].get("epistemic_status")
                          for p in linked]
        source_ids = [int(m.value) for p in linked
                      for m in agent.inner.neighbours(p, "supported_by_source_message")]
        expected_prop_count = case.get("expected_propositions", 2)
        if case["mode"] == "causal_disagreement" and arm == "no_teaching":
            expected_prop_count = 2
        passed = (
            len(props_before) == len(props_after)
            == expected_prop_count
            and not unresolved_after and attrs.get("operator") == case["operator"]
            and attrs.get("status") in {"conditional_not_verified",
                                         "speaker_causal_explanation_not_verified"}
            and len(left) == len(right) == 1
            and claim_statuses == [expected_status, expected_status]
            and source_ids == [int(source.value), int(source.value)]
            and query_attrs.get("communication_route")
            == "persistent_conversation_graph"
            and (case["expected"].casefold() in answer.casefold()
                 or (case["mode"] == "causal_disagreement"
                     and arm == "no_teaching"))
            and ((case["mode"] == "causal_disagreement" and arm == "trained"
                  and len(answer_evidence) == 3
                  and answer_source_ids == [int(source.value), int(source.value),
                                            int(extra_message.value)])
                 or (len(answer_evidence) == 2
                     and answer_source_ids == [int(source.value), int(source.value)])))
        if case["mode"] == "causal_disagreement":
            denial = [p for p in props_after
                      if agent.s.node(p)["attrs"].get("commitment") == "denial"]
            denial_holders = [agent.s.node(p)["attrs"].get("holder") for p in denial]
            denial_sources = [int(m.value) for p in denial
                              for m in agent.inner.neighbours(p, "supported_by_source_message")]
            if arm == "no_teaching":
                # Matched checkpoint lacks the taught denial construction.
                # It should retain only the original causal account, not
                # hallucinate an opposing speaker or conflict.
                passed = (passed and not denial and len(answer_evidence) == 2
                          and "conflicting attributed accounts" not in answer.casefold())
            else:
                passed = (passed and len(denial) == 1
                      and denial_holders == ["Leah"]
                      and denial_sources == [int(extra_message.value)]
                      and query_attrs.get("communication_route") == "persistent_conversation_graph"
                      and "no independent evidence" in answer.casefold()
                      and len(answer_evidence) == 3
                      and int(extra_message.value) in answer_source_ids
                      and not answer_receipts)
        if case["mode"] == "conditional_decision":
            receipt_statuses = [agent.s.node(r)["attrs"].get("status")
                                for r in answer_receipts]
            expected_receipts = (0 if case["evidence_outcome"] == "none" else 1)
            expected_status = {"supports": "verified", "contradicts": "refuted",
                               "none": None}[case["evidence_outcome"]]
            passed = (passed and len(answer_receipts) == expected_receipts
                      and (not expected_receipts
                           or receipt_statuses == [expected_status])
                      and "machine started" not in answer.casefold()
                      and "machine starts as an observed event" not in answer.casefold())
            if case.get("extra_turn"):
                extra_props = [p for p in props_after
                               if extra_message is not None
                               and int(agent.s.node(p)["attrs"].get(
                                   "source_message_id") or -1)
                               == int(extra_message.value)]
                passed = (passed and len(extra_props) == 1
                          and agent.s.node(extra_props[0])["attrs"].get(
                              "epistemic_status") == "speaker_asserted_not_verified"
                          and len(answer_evidence) == 2
                          and extra_props[0] not in answer_evidence)
    else:
        passed = (
            not props_before and not props_after
            and len(unresolved_before) == 1 and len(unresolved_after) == 1
            and unresolved[0]["attrs"].get("scope_operator") == case["operator"]
            and unresolved[0]["attrs"].get("status") == "unresolved_scope"
            and unresolved[0]["attrs"].get("reason")
            == "selected_parse_has_no_explicit_clause_scope_binding"
            and unresolved[0]["source_ids"] == [int(source.value)]
            and query_attrs.get("communication_route") != "persistent_conversation_graph"
            and not re.match(
                r"\s*(?:yes\b|nora\s+(?:crossed|will\s+cross)\b)",
                answer.casefold()))
    return {
        "case_id": case["id"], "arm": arm, "text": case["text"],
        "initial_reply": reply, "interruption_reply": interruption_reply,
        "extra_turn": case.get("extra_turn"),
        "extra_turn_reply": extra_turn_reply,
        "query": case["query"], "answer": answer,
        "route": query_attrs.get("communication_route"),
        "answer_evidence_source_message_ids": answer_source_ids,
        "answer_evidence_count": len(answer_evidence),
        "masked_semantic_nodes": masked,
        "semantic_memory_before_query": semantic_memory_before_query,
        "raw_messages_preserved_before_query": len(raw_messages_before_query),
        "answer_evidence_receipt_ids": [int(r.value) for r in answer_receipts],
        "retained_commitments": [dict(agent.s.node(p)["attrs"])
                                 for p in props_after],
        "causal_disagreement_diagnostics": ({
            "holders": [agent.s.node(p)["attrs"].get("holder") for p in props_after
                        if agent.s.node(p)["attrs"].get("commitment") == "denial"],
            "denial_source_ids": [int(m.value) for p in props_after
                                  if agent.s.node(p)["attrs"].get("commitment") == "denial"
                                  for m in agent.inner.neighbours(p, "supported_by_source_message")],
            "answer_evidence_count": len(answer_evidence),
            "route": query_attrs.get("communication_route"),
        } if case["mode"] == "causal_disagreement" else None),
        "fixture_receipt_id": (int(fixture_receipt.value)
                               if fixture_receipt is not None else None),
        "fixture_receipt_status": (agent.s.node(fixture_receipt)["attrs"].get("status")
                                    if fixture_receipt is not None else None),
        "propositions_before_reload": len(props_before),
        "propositions_after_reload": len(props_after),
        "unresolved_relations_before_reload": len(unresolved_before),
        "unresolved_relations_after_reload": unresolved,
        "clause_relations_after_reload": [dict(agent.s.node(n)["attrs"])
                                          for n in clause_relations],
        "post_reload": True, "qwen_disconnected": True,
        "passed": bool(passed),
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="persistent-scope-guard-") as tmp:
        scratch = Path(tmp)
        trained = scratch / "trained.save"
        _build_checkpoint("trained", trained)
        # The negative control must have the same conversation/capture path,
        # but no induced constructions. A minimal semantic-acquisition boot
        # omits the persistent capture hooks and is therefore not matched.
        no_teaching = scratch / "no-teaching.save"
        baseline = _boot(scheduler=True, learner=True)
        baseline.s.set_attr(baseline.agent, "local_qwen_teacher_enabled", 0)
        baseline.save(no_teaching)
        rows = [_run_case(case, arm, no_teaching if arm == "no_teaching" else trained,
                          scratch)
                for case in CASES for arm in ("trained", "no_teaching")]
        disagreement = next(case for case in CASES
                            if case["id"] == "causal_disagreement")
        rows.append(_run_case(disagreement, "transcript_only", trained, scratch))
    report = {
        "schema": "qwen_persistent_scope_guard_eval.v1",
        "status": "completed", "qwen_connected": False,
        "cases": list(CASES),
        "manifest_sha256": hashlib.sha256(json.dumps(
            CASES, sort_keys=True).encode()).hexdigest(),
        "implementation_sha256": _sha(ROOT / "domains/persistent_conversation.py"),
        "adapter_sha256": _sha(ROOT / "substrate/world_adapter.py"),
        "wall_seconds": round(time.monotonic() - started, 3),
        "results": rows,
        "score": {arm: {"passed": sum(r["passed"] for r in rows
                                       if r["arm"] == arm),
                         "total": sum(1 for r in rows if r["arm"] == arm)}
                  for arm in ("trained", "no_teaching", "transcript_only")},
        "baseline_observation": (
            "Before the guard, the initial conditional was stored as an ordinary "
            "assertion with predicate 'inspected' and the full conditional surface "
            "as its content. The selected parser exposed no clause-scope links."),
        "limitation": (
            "Conditional answers use a parser-grounded antecedent/consequent link and "
            "host-delivered independent observation receipts. Receipt outcomes are "
            "deterministic evaluator fixtures, not live sensor authentication. The "
            "unparsed bridge/Nora case remains unresolved; the plain assertion control "
            "checks that ordinary event capture remains available."),
        "rerun": "PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_scope_guard_eval.py --output /tmp/persistent-scope-guard.json",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "score": report["score"],
                      "wall_seconds": report["wall_seconds"]}, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
