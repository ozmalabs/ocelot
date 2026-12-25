#!/usr/bin/env python3
"""Held-out multi-clause reference/composition transfer after reload."""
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

STATEMENT = (
    "Jules doubts the museum opens on Friday, but Anika believes it opens on Saturday.")
INTERRUPTION = "A ceramic mug is on the desk."
QUERY = "What does Anika believe?"
EXPECTED = "the museum opens on Saturday"
BELIEF_KEY = "BELIEF_ATTITUDE"
SESSION = "persistent-composition-heldout-museum"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _belief_constructions(agent):
    return [node for node in agent.s.nodes("LearnedPropositionCommitmentConstruction")
            if agent.s.node(node)["attrs"].get("status") in {"retained", "withdrawn"}
            and agent.s.node(node)["attrs"].get("commitment") == "belief"
            and agent.s.node(node)["attrs"].get("construction_key") == BELIEF_KEY]


def _run_arm(arm: str, checkpoint: Path | None, scratch: Path) -> dict:
    agent = (WorldAdapter.load(checkpoint) if checkpoint is not None
             else _boot(scheduler=False, learner=False))
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    mutations = {"withdrawn": "withdraw", "restored": "restore"}
    if arm in mutations:
        constructions = _belief_constructions(agent)
        if not constructions:
            raise AssertionError(f"{arm}: acquired BELIEF_ATTITUDE construction missing")
        status = "withdrawn" if mutations[arm] == "withdraw" else "retained"
        for construction in constructions:
            agent.s.set_attr(construction, "status", status)

    session_id = f"{SESSION}:{arm}"
    begin_session(agent, session_id)
    reply = agent.converse(STATEMENT, speaker="Narrator")
    statement_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                             if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                             and agent.s.node(m)["attrs"].get("text") == STATEMENT)
    interruption_reply = agent.converse(INTERRUPTION, speaker="Neighbor")
    props_before = [p for p in agent.s.nodes("Proposition")
                    if agent.s.node(p)["attrs"].get("session_id") == session_id]
    bindings_before = [b for b in agent.s.nodes("PersistentConversationReferenceBinding")
                       if agent.s.node(b)["attrs"].get("session_id") == session_id]
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{arm}.save"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)

    if arm == "transcript_only":
        for proposition in list(agent.s.nodes("Proposition")):
            if agent.s.node(proposition)["attrs"].get("session_id") == session_id:
                agent.s.remove_node(proposition)
        for binding in list(agent.s.nodes("PersistentConversationReferenceBinding")):
            if agent.s.node(binding)["attrs"].get("session_id") == session_id:
                agent.s.remove_node(binding)
    remaining_props = [p for p in agent.s.nodes("Proposition")
                       if agent.s.node(p)["attrs"].get("session_id") == session_id]
    remaining_bindings = [b for b in agent.s.nodes("PersistentConversationReferenceBinding")
                          if agent.s.node(b)["attrs"].get("session_id") == session_id]
    answer = agent.converse(QUERY, speaker="IndependentEvaluator")
    query_message = next(m for m in reversed(list(agent.s.nodes("Message")))
                         if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                         and agent.s.node(m)["attrs"].get("text") == QUERY)
    attrs = agent.s.node(query_message)["attrs"]
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    evidence = ([p for p in agent.inner.neighbours(
        plans[0], "based_on_persistent_proposition")] if len(plans) == 1 else [])
    linked_sources = [int(m.value) for proposition in evidence
                      for m in agent.inner.neighbours(
                          proposition, "supported_by_source_message")]
    binding_rows = []
    for binding in remaining_bindings:
        bound = list(agent.inner.neighbours(binding, "binds_persistent_proposition"))
        antecedents = list(agent.inner.neighbours(
            binding, "resolves_to_prior_persistent_proposition"))
        sources = list(agent.inner.neighbours(binding, "supported_by_source_message"))
        binding_rows.append({
            "attrs": dict(agent.s.node(binding)["attrs"]),
            "bound_content": (agent.s.node(bound[0])["attrs"].get("content_surface")
                              if len(bound) == 1 else None),
            "antecedent_content": (agent.s.node(antecedents[0])["attrs"].get(
                "content_surface") if len(antecedents) == 1 else None),
            "source_message_ids": [int(m.value) for m in sources],
        })
    rules_after = len(agent.inner.export_rules())
    trained_positive = arm in {"trained", "restored"}
    if trained_positive:
        passed = (
            EXPECTED.casefold() in answer.casefold()
            and attrs.get("communication_route") == "persistent_conversation_graph"
            and len(binding_rows) == 1
            and binding_rows[0]["attrs"].get("pronoun") == "it"
            and binding_rows[0]["attrs"].get("antecedent_surface") == "the museum"
            and "the museum opens on saturday" in str(
                binding_rows[0]["bound_content"]).casefold()
            and "the museum opens on friday" in str(
                binding_rows[0]["antecedent_content"]).casefold()
            and binding_rows[0]["source_message_ids"] == [int(statement_message.value)]
            and linked_sources and set(linked_sources) == {int(statement_message.value)}
            and rules_before == rules_after)
        expected = "resolve_and_use_source_linked_anaphor_after_reload"
    else:
        passed = (
            not remaining_bindings and EXPECTED.casefold() not in answer.casefold()
            and attrs.get("communication_route") != "persistent_conversation_graph"
            and not evidence and rules_before == rules_after
            and (arm != "transcript_only" or not remaining_props))
        expected = "withhold_without_acquired_reference_operation"
    return {
        "arm": arm, "expected_outcome": expected,
        "turns": [{"speaker": "Narrator", "text": STATEMENT, "reply": reply},
                  {"speaker": "Neighbor", "text": INTERRUPTION,
                   "reply": interruption_reply}],
        "query": QUERY, "answer": answer,
        "route": attrs.get("communication_route"),
        "retained_propositions_before_mask": len(props_before),
        "propositions_after_reload_before_query": len(remaining_props),
        "reference_bindings_before_reload": len(bindings_before),
        "reference_bindings_after_reload": binding_rows,
        "answer_evidence_source_message_ids": linked_sources,
        "post_reload": True, "qwen_disconnected": True,
        "rules_before_reload": rules_before, "rules_after_reload": rules_after,
        "passed": bool(passed),
    }


def run(output: Path) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-composition-checkpoints-") as tmp:
        root = Path(tmp)
        trained = root / "trained.save"
        _build_checkpoint("trained", trained)
        arms = [
            _run_arm("trained", trained, root),
            _run_arm("no_teaching", None, root),
            _run_arm("withdrawn", trained, root),
            _run_arm("restored", trained, root),
            _run_arm("transcript_only", trained, root),
        ]
    report = {
        "schema": "qwen_persistent_composition_eval.v1",
        "status": "completed", "qwen_connected": False,
        "scenario": {"statement": STATEMENT, "interruption": INTERRUPTION,
                      "query": QUERY, "expected": EXPECTED},
        "scenario_sha256": hashlib.sha256("\n".join(
            (STATEMENT, INTERRUPTION, QUERY)).encode()).hexdigest(),
        "implementation_sha256": _sha(ROOT / "domains/persistent_conversation.py"),
        "dialogue_relation_learning_sha256": _sha(
            ROOT / "domains/dialogue_relation_learning.py"),
        "adapter_sha256": _sha(ROOT / "substrate/world_adapter.py"),
        "wall_seconds": round(time.monotonic() - started, 3),
        "arms": arms,
        "score": {"passed": sum(row["passed"] for row in arms),
                  "total": len(arms)},
        "limitation": (
            "One cross-domain two-clause case. It tests source-linked transfer of a "
            "same-turn singular anaphor through interruption and full reload, with "
            "no-teaching, operation-withdrawal/restoration and transcript-only controls. "
            "It is not a general coreference or multi-clause benchmark."),
        "rerun": "PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_composition_eval.py --output /tmp/qwen-composition.json",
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
