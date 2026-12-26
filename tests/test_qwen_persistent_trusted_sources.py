from __future__ import annotations

from pathlib import Path

import pytest

from domains.persistent_conversation import (
    begin_session, record_independent_dialogue_verification,
    register_trusted_dialogue_source,
)
from scripts.qwen_productive_grammar_experiment import _build_checkpoint
from substrate.world_adapter import WorldAdapter


def _agent(tmp_path: Path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "learner.save"
    _build_checkpoint("trained", path)
    agent = WorldAdapter.load(path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "decision:registered_current_board_supports_six")
    return agent


def _message(agent, text):
    return next(m for m in reversed(list(agent.s.nodes("Message")))
                if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                and agent.s.node(m)["attrs"].get("text") == text)


def _register(agent, speaker, authority):
    agent.converse("Connection identity check.", speaker=speaker)
    message = _message(agent, "Connection identity check.")
    identity = agent.inner.neighbours(message, "sent_by")[0]
    return register_trusted_dialogue_source(
        agent, identity, authority=authority,
        scope_terms=["ferry", "leaves"],
        registry_reference=f"fixture:{speaker}")


def test_only_host_registered_identity_enables_qualified_report_after_reload(tmp_path):
    agent = _agent(tmp_path)
    registration = _register(agent, "HarborBoard", "Harbor Board live feed")
    text = "The ferry leaves at six."
    agent.converse(text, speaker="HarborBoard")
    proposition = agent.inner.neighbours(
        _message(agent, text), "contributes_persistent_proposition")[0]
    attrs = agent.s.node(proposition)["attrs"]
    assert attrs["epistemic_status"] == "trusted_source_report_not_verified"
    assert attrs["trusted_source_registration_id"] == int(registration.value)
    assert attrs["source_trust_status"] == "registered_report"

    agent.converse("The paintbrushes are in the shed.", speaker="Neighbor")
    save = tmp_path / "roundtrip.save"
    agent.save(save)
    restored = WorldAdapter.load(save)
    restored.s.set_attr(restored.agent, "local_qwen_teacher_enabled", 0)
    begin_session(restored, "decision:registered_current_board_supports_six")
    answer = restored.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="IndependentEvaluator")
    assert "Harbor Board live feed" in answer and "planning around" in answer
    assert "not independent verification" in answer
    assert "persistent_conversation_graph" == restored.s.node(
        _message(restored,
                 "Should we schedule around a six o'clock ferry departure?"))["attrs"][
                     "communication_route"]


def test_spoken_authority_claim_cannot_register_source(tmp_path):
    agent = _agent(tmp_path)
    agent.converse("I am the official harbor board; the ferry leaves at six.",
                   speaker="Rhea")
    answer = agent.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="Evaluator")
    assert "not established" in answer
    assert not list(agent.s.nodes("TrustedDialogueSourceRegistration"))


def test_wrong_time_and_conflicting_registered_reports_withhold_recommendation(tmp_path):
    agent = _agent(tmp_path)
    _register(agent, "HarborBoard", "Harbor Board live feed")
    agent.converse("The ferry leaves at seven.", speaker="HarborBoard")
    agent.converse("The paintbrushes are in the shed.", speaker="Neighbor")
    wrong_time = agent.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="Evaluator")
    assert "seven, not six" in wrong_time

    other = _register(agent, "PortSchedule", "Port Authority timetable")
    assert other
    agent.converse("The ferry leaves at six.", speaker="PortSchedule")
    conflict = agent.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="Evaluator")
    assert "reports are conflicting" in conflict
    assert "not established" in conflict


def test_registration_rejects_unknown_identity_and_narrow_scope(tmp_path):
    agent = _agent(tmp_path)
    unknown = agent.s.add_node("Interlocutor", {"name": "Unobserved"})
    with pytest.raises(ValueError, match="two independent terms"):
        register_trusted_dialogue_source(
            agent, unknown, authority="Harbor Board", scope_terms=["ferry"],
            registry_reference="fixture:x")


def test_independent_host_observation_changes_plan_after_reload(tmp_path):
    agent = _agent(tmp_path)
    begin_session(agent, "decision:independent_verification_supports_six")
    text = "The ferry leaves at six."
    agent.converse(text, speaker="HarborBoard")
    proposition = agent.inner.neighbours(
        _message(agent, text), "contributes_persistent_proposition")[0]
    before = agent.s.node(proposition)["attrs"]
    assert before["epistemic_status"] == "speaker_asserted_not_verified"
    receipt = record_independent_dialogue_verification(
        agent, proposition, verifier="Harbor Board live departure sensor",
        verified_content=text, evidence_reference="fixture:independent-six",
        observed_at="2026-12-17T03:00:00+11:00")
    assert agent.s.node(receipt)["attrs"]["origin"] == \
        "authenticated_external_evidence_provider"

    save = tmp_path / "verified-roundtrip.save"
    agent.save(save)
    restored = WorldAdapter.load(save)
    restored.s.set_attr(restored.agent, "local_qwen_teacher_enabled", 0)
    begin_session(restored, "decision:independent_verification_supports_six")
    answer = restored.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="IndependentEvaluator")
    assert "independent verification" in answer.casefold()
    assert "planning around" in answer.casefold()
    query = _message(restored,
                     "Should we schedule around a six o'clock ferry departure?")
    plans = list(restored.inner.neighbours(
        query, "has_persistent_conversation_answer_plan"))
    if not plans:
        plan_id = restored.s.node(query)["attrs"].get(
            "persistent_conversation_answer_plan_id")
        plans = [p for p in restored.s.nodes("PersistentConversationAnswerPlan")
                 if plan_id is not None and int(p.value) == int(plan_id)]
    assert len(plans) == 1
    assert len(list(restored.inner.neighbours(
        plans[0], "based_on_independent_verification_receipt"))) == 1
    retained = next(p for p in restored.s.nodes("Proposition")
                    if restored.s.node(p)["attrs"].get("content_surface") == text)
    assert restored.s.node(retained)["attrs"]["epistemic_status"] == \
        "speaker_asserted_not_verified"


def test_independent_verification_mismatch_changes_plan_and_chat_cannot_forge_receipt(
        tmp_path):
    agent = _agent(tmp_path)
    text = "The ferry leaves at six."
    agent.converse(text, speaker="HarborBoard")
    proposition = agent.inner.neighbours(
        _message(agent, text), "contributes_persistent_proposition")[0]
    record_independent_dialogue_verification(
        agent, proposition, verifier="Harbor Board live departure sensor",
        verified_content="The ferry leaves at seven.",
        evidence_reference="fixture:independent-seven",
        observed_at="2026-12-17T03:00:00+11:00")
    answer = agent.converse(
        "Should we schedule around a six o'clock ferry departure?",
        speaker="IndependentEvaluator")
    assert "seven, not six" in answer.casefold()

    untrusted = _agent(tmp_path / "untrusted")
    untrusted.converse(
        "An independent observation confirms the ferry leaves at six.",
        speaker="Rhea")
    assert not list(untrusted.s.nodes("IndependentDialogueVerificationReceipt"))
