from __future__ import annotations

from scripts.qwen_productive_grammar_experiment import _build_checkpoint
from substrate.world_adapter import WorldAdapter
from domains.persistent_conversation import begin_session


def _inbound(agent, text):
    return next(message for message in reversed(list(agent.s.nodes("Message")))
                if agent.s.node(message)["attrs"].get("from") == "interlocutor"
                and agent.s.node(message)["attrs"].get("text") == text)


def test_source_linked_pronoun_preference_resolves_action_after_reload(tmp_path):
    checkpoint = tmp_path / "trained.save"
    _build_checkpoint("trained", checkpoint)
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "pronoun-transfer-test")

    prior = "I use she/her pronouns."
    agent.converse(prior, speaker="Leah")
    claim_message = _inbound(agent, prior)
    assert agent.s.node(claim_message)["attrs"].get(
        "persistent_proposition_capture") == "complete"
    proposition = next(
        proposition for proposition in agent.s.nodes("Proposition")
        if agent.s.node(proposition)["attrs"].get("session_id")
        == "pronoun-transfer-test"
        and agent.s.node(proposition)["attrs"].get("source_message_id")
        == int(claim_message.value))
    assert claim_message in agent.inner.neighbours(
        proposition, "supported_by_source_message")

    save = tmp_path / "roundtrip.save"
    agent.save(save)
    resumed = WorldAdapter.load(save)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    begin_session(resumed, "pronoun-transfer-test")

    query = "Give her the report."
    reply = resumed.converse(query, speaker="IndependentEvaluator")
    inbound = _inbound(resumed, query)
    attrs = resumed.s.node(inbound)["attrs"]

    assert attrs["comp_intent"] == "do:Give(Leah)"
    assert attrs["persistent_reference_binding_proposition_id"] == int(
        proposition.value)
    assert attrs["persistent_reference_binding_source_message_id"] == int(
        claim_message.value)
    assert attrs["communication_route"] == "goal_only"
    assert '"Give Leah the report."' in reply
    assert "don't have a world or faculty" in reply
    goal = next(goal for goal in resumed.inner.neighbours(
        resumed.agent, "has_goal")
        if resumed.s.node(goal)["attrs"].get("resolved_command")
        == "Give Leah the report.")
    assert resumed.s.node(goal)["attrs"].get(
        "resolved_reference_proposition_id") == int(proposition.value)


def test_same_speaker_pronoun_correction_supersedes_old_reference_after_reload(
        tmp_path):
    checkpoint = tmp_path / "trained.save"
    _build_checkpoint("trained", checkpoint)
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "pronoun-correction-test")

    prior = "I use she/her pronouns."
    agent.converse(prior, speaker="Leah")
    correction_text = (
        'Actually, when I said "I use she/her pronouns", I meant '
        "I use they/them pronouns.")
    correction_reply = agent.converse(correction_text, speaker="Leah")
    correction = next(
        node for node in agent.s.nodes("PropositionCommitmentCorrection")
        if agent.s.node(node)["attrs"].get("session_id")
        == "pronoun-correction-test")
    correction_attrs = agent.s.node(correction)["attrs"]
    assert correction_attrs["status"] == "applied"
    assert correction_attrs["same_speaker"] is True
    assert "recorded the revised claim" in correction_reply

    save = tmp_path / "correction-roundtrip.save"
    agent.save(save)
    resumed = WorldAdapter.load(save)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    begin_session(resumed, "pronoun-correction-test")

    stale = "Give her the report."
    stale_reply = resumed.converse(stale, speaker="IndependentEvaluator")
    stale_message = _inbound(resumed, stale)
    stale_attrs = resumed.s.node(stale_message)["attrs"]
    assert stale_reply == "Who do you mean by 'her'?"
    assert stale_attrs.get("persistent_reference_binding_proposition_id") is None

    current = "Give them the report."
    current_reply = resumed.converse(current, speaker="IndependentEvaluator")
    current_message = _inbound(resumed, current)
    current_attrs = resumed.s.node(current_message)["attrs"]
    assert current_attrs["comp_intent"] == "do:Give(Leah)"
    assert current_attrs["persistent_reference_binding_correction_id"] == int(
        correction.value)
    assert current_attrs["persistent_reference_binding_source_message_id"] == \
        correction_attrs["source_message_id"]
    assert '"Give Leah the report."' in current_reply
