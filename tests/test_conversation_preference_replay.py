"""Teacher-proposed preference revision must pass independent multi-turn replay."""
from __future__ import annotations

from domains.grounded_multistep import execute_grounded_multistep
from domains.teacher_construction_replay import (
    BULK_CONVERSATION_OPERATION,
    _PREFERENCE_UPDATE_EVALUATOR_ID,
    _PREFERENCE_UPDATE_OPERATION,
    _evaluate_preference_update_cases,
    evaluate_pending,
    record_bulk_conversation_route,
)
from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


def test_preference_update_requires_prior_options_and_revises_the_rank():
    prior = ["Compare bus ($7, 65 minutes) and train ($12, 30 minutes). "
             "Recommend the cheaper option."]
    updated = execute_grounded_multistep(
        "Actually, arriving quickly matters more to me than saving money.",
        prior_turns=prior, enable_context=True)

    assert updated["ok"] is True
    assert updated["preference_axis"] == "time"
    assert "train" in updated["rendered"].casefold()
    assert "35 minutes faster" in updated["rendered"]
    assert "$5 more" in updated["rendered"]
    assert updated["subtasks"][0]["family"] == "grounded_preference_update"

    without_context = execute_grounded_multistep(
        "Actually, arriving quickly matters more to me than saving money.",
        prior_turns=prior, enable_context=False)
    without_values = execute_grounded_multistep(
        "Actually, arriving quickly matters more to me than saving money.",
        prior_turns=["I prefer arriving quickly."], enable_context=True)
    assert without_context["ok"] is False
    assert without_values["ok"] is False


def test_held_out_preference_evaluator_checks_two_axes_and_abstention():
    cases = _evaluate_preference_update_cases()

    assert len(cases) == 4
    assert all(case["passed"] for case in cases), cases


def test_adopted_preference_lesson_activates_graph_owned_dialogue_consumer():
    adapter = WorldAdapter(seeds=())
    try:
        for operation in (BULK_CONVERSATION_OPERATION,
                          _PREFERENCE_UPDATE_OPERATION):
            adapter.s.add_node("LearnedInstructionConstruction", {
                "status": "adopted", "operation": operation,
                "name": operation, "pattern": "independently replayed",
            })
        adapter.add_inbound(
            "Compare bus ($7, 65 minutes) and train ($12, 30 minutes). "
            "Recommend the cheaper option.")
        current = adapter.add_inbound(
            "Actually, arriving quickly matters more to me than saving money.")

        route = record_bulk_conversation_route(adapter, current)

        assert route is not None
        attrs = adapter.s.node(route)["attrs"]
        assert "grounded_multi_step_instruction" in attrs["intent_families"]
        assert attrs["grounded_context_turns"] == [
            "Compare bus ($7, 65 minutes) and train ($12, 30 minutes). "
            "Recommend the cheaper option."]
    finally:
        adapter.close()


def test_qwen_preference_proposal_is_replayed_without_automatic_adoption():
    adapter = WorldAdapter(seeds=())
    try:
        evidence = adapter.s.add_node("TeacherEvidence", {
            "verification_policy": "independent_witness",
            "teacher_source": "arcangel:qwen4-35b-a3b",
        })
        proposal = adapter.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed",
            "name": "conversation preference update",
            "pattern": (
                "On a follow-up, retrieve the prior comparison option set and "
                "numeric attributes from prior turns; detect the stated new "
                "priority and re-rank options under that new priority before "
                "giving the updated recommendation."),
        })
        lesson = adapter.s.add_node("LessonCandidate", {
            "status": "staged", "alignment_status": "aligned",
        })
        adapter.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
        adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
        adapter.inner.add_edge_unchecked(lesson, "tests_construction_proposal", proposal)

        assert evaluate_pending(adapter) == 1
        witness = adapter.inner.neighbours(lesson, "has_construction_witness")[0]
        attrs = adapter.s.node(witness)["attrs"]
        assert attrs["evaluator_id"] == _PREFERENCE_UPDATE_EVALUATOR_ID
        assert attrs["operation"] == _PREFERENCE_UPDATE_OPERATION
        assert attrs["outcome"] == "passed"
        assert attrs["passed_cases"] == attrs["total_cases"] == 4
        # Replay itself only records evidence; graph rules own adoption.
        assert adapter.s.node(lesson)["attrs"]["status"] == "staged"
        assert adapter.s.node(proposal)["attrs"]["status"] == "proposed"
    finally:
        adapter.close()


def test_graph_replay_gate_accepts_preference_evaluator_id():
    adapter = WorldAdapter(seeds=())
    try:
        adapter.inner.load_seed_manifest(
            manifest_for("instruction_understanding"), adapter.agent)
        evidence = adapter.s.add_node("TeacherEvidence", {
            "verification_policy": "independent_witness",
        })
        proposal = adapter.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed", "name": "conversation preference update",
        })
        lesson = adapter.s.add_node("LessonCandidate", {
            "status": "staged", "alignment_status": "aligned",
        })
        task = adapter.s.add_node("CognitiveTask", {
            "status": "awaiting_replay", "kind": "teacher_lesson_replay",
        })
        witness = adapter.s.add_node("IndependentConstructionReplayWitness", {
            "verification_policy": "independent_witness",
            "evaluator_id": _PREFERENCE_UPDATE_EVALUATOR_ID,
            "operation": _PREFERENCE_UPDATE_OPERATION,
            "outcome": "passed", "passed_cases": 4, "total_cases": 4,
        })
        adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
        adapter.inner.add_edge_unchecked(lesson, "tests_construction_proposal", proposal)
        adapter.inner.add_edge_unchecked(lesson, "requires_replay", task)
        adapter.inner.add_edge_unchecked(lesson, "has_construction_witness", witness)

        for _ in range(4):
            adapter.tick()

        replays = [node for node in adapter.inner.neighbours(lesson, "validated_by")
                   if adapter.s.node(node)["type"] == "LessonReplay"]
        assert len(replays) == 1
        attrs = adapter.s.node(replays[0])["attrs"]
        assert attrs["evaluator_id"] == _PREFERENCE_UPDATE_EVALUATOR_ID
        assert attrs["outcome"] == "passed"
        assert adapter.s.node(task)["attrs"]["status"] == "done"
    finally:
        adapter.close()
