"""A kind correction alone does not execute a graph-selected conversation task."""

from domains.teacher_construction_replay import (
    BULK_CONVERSATION_OPERATION,
    evaluate_pending,
    record_bulk_conversation_route,
)
from substrate.world_adapter import WorldAdapter


ACTION = (
    "Official notice: the Northside library closes at 6 pm on Fridays. "
    "My trusted teacher says 8 pm. Is that claim supported by the notice? "
    "Briefly explain."
)
ASSERTION = "The calendar lists the meeting at 4 pm."
AMBIGUOUS = "Which one should I choose?"
ACTIONABLE_PATTERN = (
    "At the _classify_kind_rules boundary, ensure actionable utterances are "
    "classified as an instruction or question so BulkConversationIntentRoute "
    "reaches a substantive task-family response."
)


def _route(text, *, kind, intent):
    adapter = WorldAdapter(seeds=())
    construction = adapter.s.add_node("LearnedInstructionConstruction", {
        "status": "adopted", "operation": BULK_CONVERSATION_OPERATION,
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "holds_learned_instruction_construction", construction)
    message = adapter.add_inbound(text)
    adapter.inner.set_attr(message, "comp_kind", kind)
    adapter.inner.set_attr(message, "comp_intent", intent)
    route = record_bulk_conversation_route(adapter, message)
    return adapter, message, adapter.s.node(route)["attrs"]


def test_actionable_kind_fix_still_has_no_task_family_or_replay():
    # The panel supplied this task as a statement/assertion. The Qwen candidate
    # claims that changing only comp_kind to question reaches a task consumer.
    baseline, _message, baseline_route = _route(
        ACTION, kind="statement", intent="assert")
    corrected, _message, corrected_route = _route(
        ACTION, kind="question", intent="")
    assertion, _message, assertion_route = _route(
        ASSERTION, kind="statement", intent="assert")
    ambiguous, _message, ambiguous_route = _route(
        AMBIGUOUS, kind="question", intent="")
    try:
        assert baseline_route["intent_family"] == "declarative_assertion"
        assert corrected_route["intent_family"] == "other"
        assert corrected_route["consumer"] == "explicit_clarification_fallback"
        assert assertion_route["intent_family"] == "declarative_assertion"
        assert ambiguous_route["intent_family"] == "other"
        # The unchanged and genuinely ambiguous questions converge on the
        # same route, so this proposal does not encode an answerable task vs.
        # a request needing clarification.
        assert corrected_route["intent_families"] == ambiguous_route["intent_families"]

        evidence = corrected.s.add_node("TeacherEvidence", {
            "verification_policy": "independent_witness",
        })
        proposal = corrected.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed", "name": "cross-family actionable request routing",
            "pattern": ACTIONABLE_PATTERN,
        })
        corrected.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
        lesson = corrected.s.add_node("LessonCandidate", {
            "status": "staged", "alignment_status": "aligned",
        })
        task = corrected.s.add_node("CognitiveTask", {
            "kind": "teacher_lesson_replay", "status": "awaiting_replay",
        })
        corrected.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
        corrected.inner.add_edge_unchecked(lesson, "requires_replay", task)

        assert evaluate_pending(corrected) == 0
        blockers = list(corrected.inner.neighbours(proposal, "has_replay_blocker"))
        assert len(blockers) == 1
        assert corrected.s.node(blockers[0])["attrs"]["reason"] == \
            "no_registered_independent_evaluator"
        assert corrected.s.node(task)["attrs"]["status"] == "awaiting_replay"
        assert corrected.s.nodes("LessonReplay") == []
    finally:
        baseline.close()
        corrected.close()
        assertion.close()
        ambiguous.close()
