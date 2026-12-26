"""Integrated contract checks through both connected conversation entry points."""
import json

import pytest

from domains.persistent_conversation import begin_session
from evaluation.ocelot_review_probes import boot_profile


@pytest.fixture(scope="module", params=["sync", "daemon"])
def connected(request):
    agent = boot_profile()
    try:
        yield agent, request.param
    finally:
        agent.close()


def _turn(connected, text):
    agent, mode = connected
    act = agent.classify_speech_act(text)
    if mode == "sync":
        reply = agent.converse(text, speech_act=act)
        mid = agent._last_turn_inbound
    else:
        mid = agent.ingest_turn(text, speech_act=act,
                                context={"interaction_mode": "turn_compatible"})
        agent.tick()
        agent.comprehend()
        reply = agent.release_graph_selected_response(mid)
    assert reply and reply == agent.graph_turn_reply(mid), (text, reply, agent.graph_turn_reply(mid))
    return mid, reply


def _plan(connected, text, *, blocked=False):
    agent, mode = connected
    mid, reply = _turn(connected, text)
    plan, = agent.inner.neighbours(mid, "has_conversation_task_plan")
    attrs = agent.s.node(plan)["attrs"]
    msg = agent.s.node(mid)["attrs"]
    assert msg["communication_route"] == "graph_native_conversation_task", (text, reply, attrs)
    assert msg["conversation_task_plan_id"] == int(plan.value)
    payload = json.loads(attrs["plan_json"])
    subtask, = payload["subtasks"]
    assert payload["disposition_coverage"] is (not blocked)
    assert attrs["reply"] == payload["reply"] == subtask["reply"] == reply
    assert attrs["status"] == payload["status"] == subtask["status"] == (
        "unresolved" if blocked else "completed")
    assert attrs["reply_force"] == payload["reply_force"] == ("request" if blocked else "inform")
    assert agent._last_reply_intent["intent"]["force"] == ("directive" if blocked else "assertive")
    assert bool(subtask["issue"]) == blocked
    assert subtask["obligations"]
    for obligation in subtask["obligations"]:
        assert obligation["satisfied"] is (not blocked)
        assert (obligation["evidence"] is None) is blocked
    return subtask


SCHEDULE = "Plan these tasks in dependency order and give the finish time. Start at 9:00. "


@pytest.mark.parametrize("tasks,order", [
    ("sending takes 5 minutes after editing; editing takes 20 minutes after review; "
     "review takes 30 minutes.", ["review", "editing", "sending"]),
    ("send takes 5 minutes after A, AB and final review; A takes 2 minutes; "
     "AB takes 3 minutes and must follow it; final review takes 1 minute and must follow that.",
     ["A", "AB", "final review", "send"]),
])
def test_schedule_follows_each_declared_prerequisite(connected, tasks, order):
    subtask = _plan(connected, SCHEDULE + tasks)
    *obligations, finish = subtask["obligations"]
    by_name = {item["required"]["name"]: item for item in obligations}
    assert set(by_name) == set(order)
    if len(order) == 4:
        assert by_name["send"]["required"]["after"] == ["a", "ab", "final review"]
    lines = subtask["reply"].splitlines()
    when = 9 * 60
    for ordinal, name in enumerate(order, 1):
        item = by_name[name]
        duration = item["required"]["minutes"]
        assert item["evidence"] == {
            "start_minutes": when, "end_minutes": when + duration, "ordinal": ordinal}
        assert lines[ordinal] == f"{when // 60}:{when % 60:02}: {name} ({duration} minutes)"
        when += duration
    assert finish["kind"] == "finish_time"
    assert finish["evidence"] == {"end_minutes": when, "finish": f"{when // 60}:{when % 60:02}"}
    assert lines[-1] == "Finish time: " + finish["evidence"]["finish"]


@pytest.mark.parametrize("tasks,issue", [
    ("C takes 5 minutes after A; A takes 1 minute after B; B takes 1 minute after A.", "cycle"),
    ("A takes 1 minute; B takes 5 minutes after A and AB.", "unknown_dependency"),
    ("A takes 1 minute; a takes 5 minutes; B takes 5 minutes after A.", "ambiguous_name"),
])
def test_blocked_schedule_never_releases_completion(connected, tasks, issue):
    subtask = _plan(connected, SCHEDULE + tasks, blocked=True)
    assert subtask["issue"]["kind"] == issue
    if issue == "cycle":
        assert subtask["issue"]["members"] == ["A", "B"]
    assert "Finish time" not in subtask["reply"]
    if issue == "ambiguous_name":
        assert "Please give each task a distinct name." in subtask["reply"]
    else:
        assert subtask["reply"].endswith("?")


@pytest.mark.parametrize("claim,verdict", [
    ("the library closes at 18:00 on Friday", "supported"),
    ("the library closes at 8 pm on Fridays", "contradicted"),
    ("the library does not close at 6 pm on Fridays", "contradicted"),
    ("the library closes at 6 pm on Mondays", "insufficient"),
    ("the Southside library closes at 6 pm on Fridays", "insufficient"),
    ("the library opens at 6 pm on Fridays", "insufficient"),
    ("the library closes at 6 pm", "insufficient"),
])
def test_assessment_can_complete_without_affirming_the_claim(connected, claim, verdict):
    source = "the Northside library closes at 6 pm on Fridays"
    subtask = _plan(connected, f"The notice says {source}. My teacher says {claim}. "
                    "Is that claim supported by the notice?")
    obligation, = subtask["obligations"]
    assert obligation["kind"] == "assess_claim"
    assert obligation["required"] == claim
    assert obligation["evidence"] == {"notice": source, "verdict": verdict}
    reply = subtask["reply"]
    assert source in reply and claim in reply
    assert reply.startswith({
        "supported": "The claim is supported by the notice.",
        "contradicted": "The claim is not supported",
        "insufficient": "The claim is not established by the notice.",
    }[verdict])


@pytest.mark.parametrize("divisor", [2, 7, 13])
def test_explanation_and_code_share_a_divisor(connected, divisor):
    subtask = _plan(connected, f"Debug this Python function: def divisible(n): return n % {divisor} "
                    f"The function should return True for multiples of {divisor}.")
    explanation, code = subtask["obligations"]
    assert f"divisible by {divisor}," in explanation["evidence"]
    assert code["evidence"] == f"def divisible(n):\n    return n % {divisor} == 0"
    assert all(o["evidence"] in subtask["reply"] for o in (explanation, code))


@pytest.mark.parametrize("text,referent,wh", [
    ("Tell him we agree before the meeting.", "him", "Who"),
    ("Tell him that we agree.", "him", "Who"),
    ("Give her the report.", "her", "Who"),
    ("Tell them about the deadline.", "them", "Who"),
    ("Read her report.", "report", "What"),
    ("Move it there.", "it", "What"),
    ("Close it.", "it", "What"),
])
def test_reference_repair_keeps_one_typed_receipt(connected, text, referent, wh):
    agent, mode = connected
    begin_session(agent, "repair-" + mode + "-" + text.split()[0] + "-" + referent)
    mid, reply = _turn(connected, text)
    msg = agent.s.node(mid)["attrs"]
    interpretation = agent.s.node(msg["communication_interpretation_id"])["attrs"]
    assert msg["communication_route"] == "ask_back"
    assert interpretation["cognitive_disposition"] == "repair"
    assert interpretation["arbitration_basis"] == "typed_unresolved_action_dependency"
    assert reply == f"{wh} do you mean by '{referent}'?"
    assert agent._last_reply_intent["intent"]["force"] == "directive"
    for node in agent.s.nodes("ProductionGateReceipt"):
        if agent.s.node(node)["attrs"].get("turn_message_id") != int(mid.value):
            assert mid not in agent.inner.neighbours(node, "for_message")
    receipt, = (agent.s.node(node)["attrs"] for node in agent.s.nodes("ProductionGateReceipt")
                if agent.s.node(node)["attrs"].get("turn_message_id") == int(mid.value))
    assert receipt["parse_back_mode"] == "conversation_action_graph"
    assert receipt["status"] == "released" and receipt["surface"] == reply
    assert receipt["semantic_event"] == "repair"
    assert receipt["semantic_intent"] == "request"
    assert receipt["semantic_content"] == ["agent", referent]


def test_explicit_recipient_does_not_request_a_pronoun_antecedent(connected):
    agent, mode = connected
    begin_session(agent, "named-recipient-" + mode)
    mid, reply = _turn(connected, "Tell Sam that we agree.")
    msg = agent.s.node(mid)["attrs"]
    assert msg["comp_content"] == "Sam"
    assert msg["communication_route"] == "instruction_gap_report_graph"
    assert "tell 'Sam'" in reply and "filed it as a gap" in reply
    assert msg["instruction_outcome"] == "unhandled"
    receipt, = (agent.s.node(node)["attrs"] for node in agent.s.nodes("ProductionGateReceipt")
                if agent.s.node(node)["attrs"].get("turn_message_id") == int(mid.value))
    assert receipt["semantic_event"] == "gap" and receipt["semantic_intent"] == "inform"
    assert receipt["status"] == "released" and receipt["surface"] == reply
    assert not list(agent.inner.neighbours(mid, "has_conversation_task_plan"))


def test_full_profile_history_uses_matching_report_and_revision(connected):
    agent, mode = connected
    begin_session(agent, "history-" + mode)
    for text, expected, excluded in (
        ("Maya says Julia lent the flute to David on Friday.", "David", "Helen"),
        ("Correction: Maya says Julia lent the flute to Helen, not David.", "Helen", "Rachel"),
        ("Correction: Maya says Julia lent the flute to Rachel, not Helen.", "Rachel", "David"),
        ("Who borrowed the flute before Rachel?", "to Helen on Friday", "David"),
        ("Who borrowed the flute before Helen?", "to David on Friday", "Rachel"),
        ("Who borrowed the flute before David?", "no earlier matching report", "Rachel"),
        ("Ben says Julia lent the flute to Helen on Sunday.", "Helen", "Maya"),
        ("Who borrowed the flute before Helen?", "Which report", "David"),
        ("Who does Maya say borrowed the flute before Helen?", "to David on Friday", "Ben"),
    ):
        mid, reply = _turn(connected, text)
        assert agent.s.node(mid)["attrs"]["communication_route"] == "situation_model_graph"
        assert expected in reply and excluded not in reply, (text, reply)
        if expected.startswith("to "):
            assert "not evidence of a separate loan" in reply
