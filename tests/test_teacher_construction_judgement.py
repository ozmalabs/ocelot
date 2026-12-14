"""The lesson replay must test the teacher's claim, not a fixed answer."""
import pytest

from domains.teacher_construction_replay import evaluate_pending
from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


@pytest.mark.parametrize(
    "mistaken,expected_outcome,expected_lesson,expected_proposal",
    [
        (False, "passed", "adopted", "adopted"),
        (True, "failed", "rejected", "rejected_by_counterexample"),
    ],
)
def test_trusted_teacher_claim_is_replayed_as_proposed_before_adoption(
        mistaken, expected_outcome, expected_lesson, expected_proposal):
    adapter = WorldAdapter(seeds=())
    adapter.inner.load_seed_manifest(
        manifest_for("instruction_understanding"), adapter.agent)
    interpretation = adapter.s.add_node("InstructionInterpretation", {
        "status": "verified", "predicate": "temporal_order",
    })
    check = adapter.s.add_node("UnderstandingCheck", {
        "status": "awaiting_teacher", "confidence": 0.0,
    })
    adapter.inner.add_edge_unchecked(
        interpretation, "has_understanding_check", check)
    evidence = adapter.s.add_node("TeacherEvidence", {
        "verification_policy": "independent_witness",
        "teacher_source": "arcangel:qwen4-35b-a3b",
        "teacher_source_trust": "trusted",
        "teacher_claim": (
            "For A after B, A is earlier" if mistaken
            else "For A after B, B is earlier"),
    })
    proposal = adapter.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed",
        "name": "after connective ordering drill",
        "pattern": (
            "For X after Y, answer: x is the earlier event; y is later."
            if mistaken else
            "For X after Y, answer: y is the earlier event; x is later."),
        "operation": (
            "first_clause_precedes_second_if_after" if mistaken else
            "second_clause_precedes_first_if_after"),
    })
    adapter.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
    lesson = adapter.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned",
        "lesson_id": "trusted-after-claim",
    })
    task = adapter.s.add_node("CognitiveTask", {
        "kind": "teacher_lesson_replay", "status": "awaiting_replay",
    })
    adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
    adapter.inner.add_edge_unchecked(lesson, "tests_construction_proposal", proposal)
    adapter.inner.add_edge_unchecked(lesson, "teaches_interpretation", interpretation)
    adapter.inner.add_edge_unchecked(lesson, "requires_replay", task)

    assert evaluate_pending(adapter) == 1
    witness = adapter.inner.neighbours(lesson, "has_construction_witness")[0]
    witness_attrs = adapter.s.node(witness)["attrs"]
    assert witness_attrs["evaluator_id"] == "qwen_temporal_construction.v2"
    assert witness_attrs["outcome"] == expected_outcome
    assert witness_attrs["passed_cases"] == (0 if mistaken else 8)
    assert witness_attrs["total_cases"] == 8
    assert witness_attrs["counterexample_count"] == (8 if mistaken else 0)
    if mistaken:
        assert witness_attrs["failure_reason"] == \
            "candidate_semantics_failed_heldout_replay"
        assert witness_attrs["counterexamples"]

    adapter.tick()
    assert adapter.s.node(lesson)["attrs"]["status"] == expected_lesson
    assert adapter.s.node(proposal)["attrs"]["status"] == expected_proposal
    replays = adapter.s.nodes("LessonReplay")
    assert len(replays) == (0 if mistaken else 1)
    if mistaken:
        assert adapter.s.node(task)["attrs"]["status"] == "done"
        assert adapter.s.node(lesson)["attrs"]["unresolved_reason"] == \
            "independent_witness_counterexample"
        assert adapter.inner.neighbours(lesson, "validated_by") == []
    else:
        replay_attrs = adapter.s.node(replays[0])["attrs"]
        assert replay_attrs["outcome"] == "passed"
        assert replay_attrs["evaluator_id"] == "qwen_temporal_construction.v2"
    adapter.close()
