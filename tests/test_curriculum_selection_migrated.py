"""Curriculum policy through the native UseTool boundary, no checkpoint needed."""
from types import SimpleNamespace

import pytest

from domains.conversation_action import select_curriculum_concerns, satisfiable_reply
from substrate.boot_all import load_all_seeds
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def agent():
    adapter = WorldAdapter(seeds=())
    try:
        yield adapter
    finally:
        adapter.close()


def concern(agent, content, priority, **attrs):
    return agent.s.add_node("SelfConcern", {
        "source": "human_feedback", "status": "noted", "kind": "reply_fix",
        "content": content, "priority": priority, **attrs})


def inspect(agent, **options):
    return [node for node, _ in select_curriculum_concerns(
        agent, require_replayable_evidence=False, **options)]


@pytest.mark.parametrize("reverse", [False, True])
def test_priority_before_dedup_and_framing_across_sources(agent, reverse):
    rows = [("Calendar   gaps", 1, {}), ("calendar gaps", 100, {}),
            ("Another topic", 200, {}),
            ("Counting", 300, {"source": "independent_evaluation",
                               "evaluation_dimension": "counting"})]
    nodes = {priority: concern(agent, content, priority, **attrs)
             for content, priority, attrs in (reversed(rows) if reverse else rows)}
    assert inspect(agent, framing="Please improve calendar") == [
        nodes[100], nodes[300], nodes[200]]
    assert inspect(agent, evaluation_only=True, framing="calendar") == [nodes[300]]
    assert inspect(agent, limit=0) == []
    assert select_curriculum_concerns(agent) == []


@pytest.mark.parametrize("reverse", [False, True])
def test_tie_break_preserves_distinct_scope_and_evidence(agent, reverse):
    keys = [("A", "one"), ("B", "one"), ("B", "two")]
    nodes = {(session, case): concern(agent, "same", 4, session_id=session,
                                      evaluation_case_key=case)
             for session, case in (reversed(keys) if reverse else keys)}
    assert inspect(agent) == [nodes[key] for key in keys]
    assert inspect(agent, evaluation_only=True) == []


def test_evaluation_framing_beats_coverage_and_fresh_batch_reopens(agent):
    a = concern(agent, "miss", 1, source="independent_evaluation",
                evaluation_dimension="calendar", latest_evaluation_batch_id=20)
    b = concern(agent, "miss", 30, source="independent_evaluation",
                evaluation_dimension="counting")
    selected = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected", "selected_evaluation_dimension": "calendar",
        "selected_evaluation_batch_id": 20})
    agent.inner.add_edge_unchecked(selected, "selected_concern", a)
    assert inspect(agent, framing="calendar") == [b]
    agent.s.set_attr(a, "latest_evaluation_batch_id", 21)
    assert inspect(agent) == [b]
    assert inspect(agent, framing="calendar") == [a]


def test_single_component_refinement_and_composition_veto(agent):
    batch = agent.s.add_node("ConversationEvaluationBatch", {})
    def failure(dimension):
        case = agent.s.add_node("ConversationEvaluationCase", {
            "dimension": dimension, "prompt": "shared", "passed": False})
        agent.inner.add_edge_unchecked(batch, "contains_case", case)
        return concern(agent, "miss", 1, source="independent_evaluation",
                       evaluation_dimension=dimension,
                       latest_evaluation_batch_id=int(batch.value))
    whole = failure("whole-turn assignment")
    component = failure("multi-ask counting")
    assert inspect(agent) == [component]
    failure("multi-ask calendar")
    assert inspect(agent) == [whole]


def test_replay_gate_precedes_priority_and_reasons_survive_dispatch(agent):
    assert not load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])["failed"]
    ineligible = concern(agent, "calendar", 1000)
    task = SimpleNamespace(dispatch={"target": "self_curriculum"})
    assert "selection" not in satisfiable_reply(agent, task)
    agent.tick()
    assert not list(agent.s.nodes("SelfCurriculumSelection"))
    assert not list(agent.s.nodes("TeacherRequest"))
    interpretation = agent.s.add_node("CommunicationInterpretation", {
        "schema": "communication_interpretation.v1", "dispatch_path": "wordplay",
        "native_kind": "instruction", "intent": "wordplay:recognize",
        "arbitration_basis": "declarative_force", "status": "selected"})
    case = agent.s.add_node("ConversationEvaluationCase", {
        "case_key": "case", "prompt": "calendar", "passed": False,
        "dispatch_trace": {"reply_from": "agent"},
        "communication_interpretation_id": {"__nid__": int(interpretation.value)}})
    agent.inner.add_edge_unchecked(case, "has_interpretation", interpretation)
    concern(agent, "calendar", 1, evaluation_case_key="case")
    winner = concern(agent, "calendar", 10, evaluation_case_key="case")
    assert [n for n, _ in select_curriculum_concerns(agent)] == [winner]
    result = satisfiable_reply(agent, task)
    assert result["selected_concerns"] == [int(winner.value)]
    selection, = agent.s.nodes("SelfCurriculumSelection")
    reason, = agent.s.node(selection)["attrs"]["selected_relevance"]
    assert reason["equivalent_count"] == 2
    assert reason["priority"] == 10
    assert reason["evaluation_only"] is False
    agent.tick()
    request, = agent.s.nodes("TeacherRequest")
    assert list(agent.inner.neighbours(selection, "seeks_teacher")) == [request]
    assert not list(agent.inner.neighbours(ineligible, "seeks_teacher"))
    question = agent.s.node(request)["attrs"]["question_content"]
    assert f"concern #{winner.value}" in question
    assert f"concern #{ineligible.value}" not in question
