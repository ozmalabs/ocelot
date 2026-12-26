import json
from pathlib import Path

import substrate_rs as srs


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "seeds/conversation_reply.json"
RULE_NAME = "graph_native_conversation_task_outcome"


def _rule():
    data = json.loads(SEED.read_text())
    return next(r for r in data["rules"] if r.get("name") == RULE_NAME)


def _run(text, *, prior=None):
    s = srs.Substrate()
    inner = s._inner
    agent = s.add_node("Agent", {})
    prior_id = None
    if prior is not None:
        prior_id = s.add_node("Message", {"text": prior, "from": "interlocutor"})
        inner.add_edge_unchecked(agent, "received", prior_id)
    mid = s.add_node("Message", {"text": text, "from": "interlocutor"})
    inner.add_edge_unchecked(agent, "received", mid)
    if prior_id is not None:
        inner.add_edge_unchecked(mid, "follows_turn", prior_id)
    inner.add_rule(_rule())
    inner.run_rules(200)
    plans = list(inner.neighbours(mid, "has_conversation_task_plan"))
    attrs = s.node(plans[-1])["attrs"] if plans else None
    return attrs


def test_rule_mints_plan_and_reply_for_fresh_task_families():
    plan = _run(
        "Use only this note: patient is Niko, room is 402, date is 9 June. "
        "Return exactly one JSON object with keys patient, room, date.")
    assert plan is not None
    assert plan["operation"] == "graph_native_bounded_conversation_tasks"
    assert plan["status"] == "completed"
    assert plan["provenance"] == "current_turn_and_linked_follows_turn"
    assert json.loads(plan["reply"]) == {
        "patient": "Niko", "room": "402", "date": "9 June"}
    payload = json.loads(plan["plan_json"])
    assert payload["subtask_count"] == 1
    assert payload["disposition_coverage"] is True
    assert payload["subtasks"][0]["status"] == "completed"


def test_rule_uses_linked_prior_only_for_true_followup():
    prior = (
        "Summarize this notice in one sentence, keeping the event, date, and "
        "location: The Old Mill Theatre will host a puppet show on Sunday "
        "16 March in the annex. Doors open at 7:15 pm.")
    plan = _run("What time do the doors open?", prior=prior)
    assert plan is not None
    assert "7:15 pm" in plan["reply"]
    payload = json.loads(plan["plan_json"])
    assert payload["source_provenance"] == "linked_prior_turn_evidence"


def test_rule_does_not_fire_on_unrelated_turn():
    assert _run("The garden has three apple trees.") is None
    assert _run("What is the capital of France?") is None


def test_selected_repair_takes_precedence_over_an_existing_plan():
    from substrate.world_adapter import WorldAdapter

    agent = WorldAdapter(seeds=())
    try:
        rule = next(r for r in json.loads(SEED.read_text())["rules"]
                    if r["name"] == "defer_conversation_task_to_selected_repair")
        agent.inner.add_rule(rule)
        message = agent.s.add_node("Message", {"from": "interlocutor"})
        plan = agent.s.add_node("ConversationTaskOperationPlan", {
            "status": "completed", "reply_force": "inform", "reply": "Premature answer"})
        interpretation = agent.s.add_node("CommunicationInterpretation", {
            "cognitive_disposition": "repair"})
        agent.inner.add_edge_unchecked(message, "has_conversation_task_plan", plan)
        agent.inner.add_edge_unchecked(interpretation, "interprets", message)
        agent.inner.run_rules(5)
        assert agent.s.node(plan)["attrs"]["status"] == "deferred_to_repair"
        assert agent.release_graph_selected_conversation_task_reply(message) is None
    finally:
        agent.close()


def test_cycle_requests_clarification_without_completing_schedule():
    plan = _run("Plan these tasks in dependency order and give the finish time. "
                "Start at 9:00. A takes 5 minutes after B; B takes 10 minutes after A.")
    assert plan["status"] == "unresolved"
    assert plan["reply_force"] == "request"
    payload = json.loads(plan["plan_json"])
    assert payload["disposition_coverage"] is False
    assert payload["subtasks"][0]["issue"]["kind"] == "cycle"
