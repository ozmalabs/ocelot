#!/usr/bin/env python3
"""Held-out reversed nested-attitude scope transfer with Qwen-free controls."""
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
from scripts.qwen_productive_grammar_experiment import _build_checkpoint  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

INTERRUPTION = "A ceramic mug is on the desk."
UNKNOWN_QUERY = "When does the archive actually open?"
CASES = (
    {"id": "outer_denial_inner_doubt", "statement":
     "Mara denies that Dev doubts the archive opens at nine.",
     "outer": "denial", "inner": "uncertainty", "query": "What does Mara deny?",
     "expected": "Dev doubts that the archive opens at nine",
     "rendered": "Mara denies that Dev doubts that the archive opens at nine",
     "outer_key": "DENIAL_ATTITUDE", "false_query":
     "Does Mara believe the archive opens at nine?"},
    {"id": "outer_doubt_inner_denial", "statement":
     "Mara doubts that Dev denies the archive opens at nine.",
     "outer": "uncertainty", "inner": "denial", "query": "What does Mara doubt?",
     "expected": "Dev denies that the archive opens at nine",
     "rendered": "Mara doubts that Dev denies that the archive opens at nine",
     "outer_key": "UNCERTAIN_DOUBT", "false_query":
     "Does Mara deny the archive opens at nine?"},
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_arm(case: dict, arm: str, checkpoint: Path | None,
             scratch: Path) -> dict:
    agent = (WorldAdapter.load(checkpoint) if checkpoint is not None
             else _boot(scheduler=False, learner=False))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    if arm in {"withdrawn", "restored"}:
        # The same operator is independently represented by a Qwen-acquired
        # construction and pre-existing procedural doubt forms. Withdraw the
        # whole outer commitment family so a duplicate cannot silently carry
        # the behavior in the counterfactual arm.
        constructions = [node for node in agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")
            if ((agent.s.node(node)["attrs"].get("construction_key")
                 == case["outer_key"])
                or (case["outer"] == "uncertainty"
                    and agent.s.node(node)["attrs"].get("commitment")
                    == "uncertainty"))
            and agent.s.node(node)["attrs"].get("status")
            in {"retained", "withdrawn"}]
        if not constructions:
            raise AssertionError(f"{case['id']}: missing {case['outer_key']} construction")
        status = "withdrawn" if arm == "withdrawn" else "retained"
        for construction in constructions:
            agent.s.set_attr(construction, "status", status)

    session_id = f"nested-scope:{case['id']}:{arm}"
    begin_session(agent, session_id)
    first_reply = agent.converse(case["statement"], speaker="Narrator")
    source_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                          if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                          and agent.s.node(m)["attrs"].get("text") == case["statement"])
    interruption_reply = agent.converse(INTERRUPTION, speaker="Neighbor")
    source_props_before = [p for p in agent.s.nodes("Proposition")
                           if agent.s.node(p)["attrs"].get("session_id") == session_id]
    attitudes_before = [p for p in source_props_before
                        if str(agent.s.node(p)["attrs"].get("predicate") or "")
                        .startswith("attitude:")]
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{case['id']}-{arm}.save"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    if arm == "transcript_only":
        for proposition in list(agent.s.nodes("Proposition")):
            if agent.s.node(proposition)["attrs"].get("session_id") == session_id:
                agent.s.remove_node(proposition)
    remaining_props = [p for p in agent.s.nodes("Proposition")
                       if agent.s.node(p)["attrs"].get("session_id") == session_id]
    answer = agent.converse(case["query"], speaker="IndependentEvaluator")
    query_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                         if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                         and agent.s.node(m)["attrs"].get("text") == case["query"])
    query_attrs = agent.s.node(query_message)["attrs"]
    plan_id = query_attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    evidence = ([p for p in agent.inner.neighbours(
        plans[0], "based_on_persistent_proposition")] if len(plans) == 1 else [])
    source_ids = [int(m.value) for p in evidence
                  for m in agent.inner.neighbours(p, "supported_by_source_message")]
    truth_answer = agent.converse(UNKNOWN_QUERY, speaker="IndependentEvaluator")
    truth_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                         if agent.s.node(m)["attrs"].get("text") == UNKNOWN_QUERY)
    truth_attrs = agent.s.node(truth_message)["attrs"]
    false_answer = agent.converse(case["false_query"], speaker="IndependentEvaluator")
    false_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                         if agent.s.node(m)["attrs"].get("text") == case["false_query"])
    false_attrs = agent.s.node(false_message)["attrs"]
    rules_after = len(agent.inner.export_rules())

    positives = arm in {"trained", "restored"}
    if positives:
        attitudes = [p for p in remaining_props
                     if str(agent.s.node(p)["attrs"].get("predicate") or "")
                     .startswith("attitude:")]
        by_holder = {str(agent.s.node(p)["attrs"].get("holder") or ""):
                     agent.s.node(p)["attrs"].get("commitment") for p in attitudes}
        current_outer = next((p for p in attitudes
                              if agent.s.node(p)["attrs"].get("holder") == "Mara"
                              and agent.s.node(p)["attrs"].get("commitment")
                              == case["outer"]), None)
        child = (list(agent.inner.neighbours(current_outer, "attitude_content"))
                 if current_outer is not None else [])
        tree_pass = (
            current_outer is not None and len(child) == 1
            and agent.s.node(child[0])["attrs"].get("holder") == "Dev"
            and agent.s.node(child[0])["attrs"].get("commitment") == case["inner"])
        answer_pass = (case["expected"].casefold() in answer.casefold()
                       and query_attrs.get("communication_route")
                       == "persistent_conversation_graph"
                       and source_ids and set(source_ids) == {int(source_message.value)})
        truth_pass = ("don't have an independently established time" in
                      truth_answer.casefold()
                      and truth_attrs.get("communication_route")
                      == "persistent_conversation_graph")
        false_question_pass = (
            false_attrs.get("communication_route") != "persistent_conversation_graph"
            and not any(term in false_answer.casefold()
                        for term in ("mara believes", "mara denies", "yes, mara")))
        full_render = (case["rendered"].casefold() in first_reply.casefold()
                       and "preserves the nested attitude scope" in first_reply.casefold())
        passed = (tree_pass and answer_pass and truth_pass and false_question_pass
                  and full_render and rules_before == rules_after)
        expected_outcome = "preserve_reversed_nested_scope_and_withhold_world_fact"
    else:
        passed = (not evidence and not source_ids
                  and query_attrs.get("communication_route")
                  != "persistent_conversation_graph"
                  and case["expected"].casefold() not in answer.casefold()
                  and "don't have an independently established time"
                  not in truth_answer.casefold()
                  and (arm != "transcript_only" or not remaining_props)
                  and rules_before == rules_after)
        expected_outcome = "withhold_without_nested_scope_operation"
        tree_pass = False
        answer_pass = False
        truth_pass = False
        false_question_pass = False
        full_render = False
        by_holder = {str(agent.s.node(p)["attrs"].get("holder") or ""):
                     agent.s.node(p)["attrs"].get("commitment")
                     for p in attitudes_before}

    return {
        "case_id": case["id"], "arm": arm,
        "expected_outcome": expected_outcome,
        "turns": [{"speaker": "Narrator", "text": case["statement"],
                   "reply": first_reply},
                  {"speaker": "Neighbor", "text": INTERRUPTION,
                   "reply": interruption_reply}],
        "query": case["query"], "answer": answer,
        "unknown_query": UNKNOWN_QUERY, "unknown_answer": truth_answer,
        "false_scope_query": case["false_query"], "false_scope_answer": false_answer,
        "observed_attitude_holders_before_reload": by_holder,
        "source_linked_query_message_ids": source_ids,
        "retained_propositions_before_reload": len(source_props_before),
        "retained_propositions_after_reload": len(remaining_props),
        "checks": {"nested_tree": bool(tree_pass), "answer": bool(answer_pass),
                   "unknown_world_fact": bool(truth_pass),
                   "no_outer_attitude_inference": bool(false_question_pass),
                   "full_nested_render": bool(full_render)},
        "post_reload": True, "qwen_disconnected": True,
        "rules_before_reload": rules_before, "rules_after_reload": rules_after,
        "passed": bool(passed),
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-nested-scope-") as tmp:
        root = Path(tmp)
        trained = root / "trained.save"
        _build_checkpoint("trained", trained)
        rows = []
        for case in CASES:
            for arm in ("trained", "no_teaching", "withdrawn", "restored",
                        "transcript_only"):
                rows.append(_run_arm(case, arm,
                                     None if arm == "no_teaching" else trained,
                                     root))
    report = {
        "schema": "qwen_persistent_nested_scope_eval.v1",
        "status": "completed", "qwen_connected": False,
        "cases": [{k: v for k, v in case.items()} for case in CASES],
        "manifest_sha256": hashlib.sha256(json.dumps(
            CASES, sort_keys=True).encode()).hexdigest(),
        "implementation_sha256": _sha(ROOT / "domains/persistent_conversation.py"),
        "dialogue_relation_learning_sha256": _sha(
            ROOT / "domains/dialogue_relation_learning.py"),
        "adapter_sha256": _sha(ROOT / "substrate/world_adapter.py"),
        "wall_seconds": round(time.monotonic() - started, 3),
        "results": rows,
        "score": {arm: {"passed": sum(r["passed"] for r in rows
                                       if r["arm"] == arm), "total": 2}
                  for arm in ("trained", "no_teaching", "withdrawn", "restored",
                              "transcript_only")},
        "limitation": (
            "Two reversed nested-attitude examples with one entity domain. This tests "
            "operator order, outer-holder binding, attributed evidence, unknown-world "
            "answers, reload and targeted controls. It is not a broad scope benchmark."),
        "rerun": "PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_nested_scope_eval.py --output /tmp/qwen-nested-scope.json",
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
