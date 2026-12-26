"""The staged rewrite lesson must not pass without an executable consumer."""

from domains.teacher_construction_replay import (
    BULK_CONVERSATION_OPERATION,
    _GROUNDED_DIALOGUE_CONTEXT_OPERATION,
    evaluate_pending,
    record_bulk_conversation_route,
)
from substrate.world_adapter import WorldAdapter


ORIGINAL = (
    "Rewrite this politely and concisely, preserving the request and deadline: "
    "'Share the budget draft by Monday. This is taking forever.'"
)
FOLLOW_UP = "Make it warmer and a little shorter, but keep the same request and deadline."
COMPLETED_DRAFT = "Could you please share the budget draft by Monday when convenient?"
ECHO_DRAFT = f"I hear that request: {ORIGINAL}."
CONSTRUCTION = (
    "On a refinement turn, resolve 'it' to the most recent assistant-produced "
    "rewrite artifact; if none exists, re-execute the original instruction "
    "with the new constraints. Preserve request content and deadline."
)


def _matched_copy(prior_reply):
    adapter = WorldAdapter(seeds=())
    for operation in (BULK_CONVERSATION_OPERATION,
                      _GROUNDED_DIALOGUE_CONTEXT_OPERATION):
        construction = adapter.s.add_node("LearnedInstructionConstruction", {
            "status": "adopted", "operation": operation,
            "name": operation, "pattern": "independently replayed",
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "holds_learned_instruction_construction", construction)
    prior_user = adapter.add_inbound(ORIGINAL)
    prior_assistant = adapter.add_outbound(
        prior_reply, source="agent", inbound=prior_user)
    current = adapter.add_inbound(FOLLOW_UP)
    adapter.inner.set_attr(current, "comp_kind", "instruction")
    adapter.inner.set_attr(current, "comp_intent", "do:Make(it)")
    route = record_bulk_conversation_route(adapter, current)
    return adapter, current, prior_assistant, route


def test_completed_and_missing_draft_histories_do_not_reach_a_rewrite_consumer():
    observations = []
    for prior_reply in (COMPLETED_DRAFT, ECHO_DRAFT):
        adapter, current, prior_assistant, route = _matched_copy(prior_reply)
        try:
            route_attrs = adapter.s.node(route)["attrs"]
            linked = list(adapter.inner.neighbours(current, "responds_to"))
            observations.append((
                prior_reply in [adapter.s.node(node)["attrs"].get("text")
                                for node in linked if adapter.s.has_node(node)],
                prior_reply in route_attrs["grounded_context_turns"],
                route_attrs["intent_family"], route_attrs["consumer"],
            ))
            assert prior_assistant in linked
            assert prior_reply not in route_attrs["grounded_context_turns"]
            assert route_attrs["intent_family"] == "other"
            assert route_attrs["consumer"] == "explicit_clarification_fallback"
        finally:
            adapter.close()

    # The route loses the key distinction: a valid rewrite artifact versus an
    # acknowledgement echo. Neither reaches a rewrite/refinement consumer.
    assert observations == [
        (True, False, "other", "explicit_clarification_fallback"),
        (True, False, "other", "explicit_clarification_fallback"),
    ]


def test_staged_refinement_candidate_is_blocked_without_a_real_replay_contract():
    adapter, _current, _prior_assistant, _route = _matched_copy(ECHO_DRAFT)
    try:
        evidence = adapter.s.add_node("TeacherEvidence", {
            "verification_policy": "independent_witness",
            "teacher_source": "arcangel:qwen4-35b-a3b",
        })
        proposal = adapter.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed",
            "name": "whole-turn mixed conversation rewrite refinement",
            "pattern": CONSTRUCTION,
        })
        adapter.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
        lesson = adapter.s.add_node("LessonCandidate", {
            "status": "staged", "alignment_status": "aligned",
        })
        task = adapter.s.add_node("CognitiveTask", {
            "kind": "teacher_lesson_replay", "status": "awaiting_replay",
        })
        adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
        adapter.inner.add_edge_unchecked(lesson, "requires_replay", task)

        assert evaluate_pending(adapter) == 0
        blockers = list(adapter.inner.neighbours(proposal, "has_replay_blocker"))
        assert len(blockers) == 1
        assert adapter.s.node(blockers[0])["attrs"]["reason"] == \
            "no_registered_independent_evaluator"
        assert adapter.s.node(lesson)["attrs"]["status"] == "staged"
        assert adapter.s.node(task)["attrs"]["status"] == "awaiting_replay"
        assert adapter.s.nodes("LessonReplay") == []
    finally:
        adapter.close()
