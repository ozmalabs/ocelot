"""Scoped tests for the graph-native situation conversation model."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "runners" / "dsl" / "python") not in sys.path:
    sys.path.insert(0, str(ROOT / "runners" / "dsl" / "python"))

pytest.importorskip("substrate_rs")

from domains import situation_conversation as sc  # noqa: E402
from domains.persistent_conversation import begin_session  # noqa: E402
from substrate.seed_loader import manifest_for  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402


def _agent():
    agent = WorldAdapter(seeds=())
    agent.inner.load_seed_manifest(
        manifest_for("situation_conversation"), agent.agent)
    return agent


def _say(agent, text, *, session_id=None):
    if session_id is not None:
        begin_session(agent, session_id)
    mid = agent.s.add_node("Message", {
        "from": "interlocutor", "text": text, "speech_act": "statement",
    })
    agent.inner.add_edge_unchecked(agent.agent, "received", mid)
    sc.observe_turn(agent, mid, text, None)
    agent.inner.run_rules()
    outs = [
        node for node in agent.s.nodes("Message")
        if agent.s.node(node)["attrs"].get("from") == "agent"
        and int(agent.s.node(node)["attrs"].get(
            "relation_query_for_message_id") or -1) == int(mid.value)
    ]
    reply = (agent.s.node(outs[-1])["attrs"].get("text") if outs else None)
    return mid, reply


def test_situation_model_corrects_retains_prior_and_abstains():
    agent = _agent()
    _say(agent, "The volunteer at Elm Street tool shed, Priya, told me the "
               "ladder loan is suspended because two rungs are cracked. She "
               "said the repair estimate is forty pounds. I haven't seen the "
               "ladder.")
    _mid, answer = _say(agent, "What did Priya say the repair estimate is?")
    assert answer and "forty" in answer and "Priya" in answer
    _mid, correction = _say(
        agent, "Correction: Priya said the estimate is fifty pounds, not forty.")
    assert correction and "fifty" in correction and "Priya" in correction
    _mid, current = _say(agent, "What does Priya say the estimate is now?")
    assert current and "fifty" in current and "forty" not in current
    _mid, prior = _say(agent, "What did she say before the correction?")
    assert prior and "forty" in prior and "Earlier" in prior
    _mid, unknown = _say(agent, "Which carpenter will fix the ladder?")
    assert unknown and "don't know" in unknown
    claims = [agent.s.node(n)["attrs"] for n in agent.s.nodes("Proposition")
              if agent.s.node(n)["attrs"].get("situation_claim") == 1]
    statuses = {c.get("value_key"): c.get("revision_status") for c in claims
                if "estimate" in str(c.get("subject_key") or "")
                or "estimate" in str(c.get("subject_key") or "")}
    assert "superseded_but_retained" in statuses.values()
    assert "current" in statuses.values()
    # Roles are linked to the materialised claim evidence.
    claim = next(n for n in agent.s.nodes("Proposition")
                 if agent.s.node(n)["attrs"].get("subject_key") == "estimate")
    roles = list(agent.inner.neighbours(claim, "expresses_role"))
    assert roles and all(agent.s.node(r)["type"] == "SituationRole" for r in roles)


def test_situation_model_clarifies_ambiguity_and_scopes_sessions():
    agent = _agent()
    _say(agent, "My cousin Lena runs a bakery called Honeywell Bakehouse. "
               "She told me that a broken oven forced her to move the "
               "Saturday bread sale to the courtyard behind the town hall. "
               "She said the oven broke on Thursday.", session_id="s1")
    _say(agent, "Maya, the town hall caretaker, also told me the courtyard "
               "gate will be unlocked by eight.", session_id="s1")
    _mid, clarify = _say(
        agent, "She said the gate would be unlocked by eight—what did she mean?",
        session_id="s1")
    assert clarify and "Lena" in clarify and "Maya" in clarify and "?" in clarify
    _mid, resolved = _say(agent, "Maya.", session_id="s1")
    assert resolved and "Maya" in resolved and "eight" in resolved
    # A second session must not recover the first session's private facts.
    _mid, isolated = _say(agent, "What did Lena say about the oven?",
                          session_id="s2")
    assert isolated is None
    assert not [
        n for n in agent.s.nodes("SituationClarification")
        if agent.s.node(n)["attrs"].get("session_id") == "s2"
    ]


def test_situation_model_reports_observation_and_survives_reload(tmp_path):
    agent = _agent()
    _say(agent, "Rosa, the volunteer coordinator, told me the hilltop radio "
               "repeater switched to backup power because the solar cable was "
               "cut on Saturday. She said a technician named Elise will inspect "
               "it on Wednesday morning.")
    _mid, seen = _say(agent, "Did you see the broken repeater yourself?")
    assert seen and "No" in seen and "did not observe" in seen
    path = tmp_path / "situation.save"
    agent.save(str(path))
    resumed = WorldAdapter.load(str(path))
    mid, reply = _say(resumed, "When does Rosa say the cable was cut now?")
    assert reply and "Saturday" in reply and "Rosa" in reply
    _mid, prior = _say(
        resumed, "Correction: Rosa said the cable was cut on Sunday, not Saturday.")
    assert prior and "Sunday" in prior
    _mid, old = _say(resumed, "When did Rosa say it was cut before the correction?")
    assert old and "Saturday" in old and "Earlier" in old


def test_correction_updates_composite_reason_and_paraphrase_abstains():
    agent = _agent()
    _say(agent, "Rosa, the volunteer coordinator, told me the hilltop radio "
               "repeater switched to backup power because the solar cable was "
               "cut on Saturday.")
    _mid, corrected = _say(
        agent, "Correction: Rosa said the cable was cut on Sunday, not Saturday.")
    assert corrected and "Sunday" in corrected and "Saturday" not in corrected
    _mid, summary = _say(
        agent, "Can you explain in your own words what happened?")
    assert summary and "Sunday" in summary and "Saturday" not in summary
    assert "repeater" in summary.lower() and "backup power" in summary.lower()
    # A separate graph/session ingests the released paraphrase: it must answer
    # the corrected cause and abstain on the prior date that was omitted.
    other = _agent()
    begin_session(other, "paraphrase")
    _say(other, summary, session_id="paraphrase")
    _mid, why = _say(
        other, "Why did it switch to backup power?", session_id="paraphrase")
    assert why and "cable" in why and "Sunday" in why and "Rosa" in why
    _mid, omitted = _say(
        other,
        "When did Rosa originally say the cable was cut before the correction?",
        session_id="paraphrase",
    )
    assert omitted and "don't know" in omitted


def test_world_adapter_turn_spine_is_session_scoped():
    agent = WorldAdapter()
    begin_session(agent, "session_a")
    first = agent.ingest_turn(
        "The blue tent fits four people.", speaker="Qwen")
    agent.tick()
    begin_session(agent, "session_b")
    question = agent.ingest_turn(
        "What did I say about the tent?", speech_act="question", speaker="Qwen")
    assert list(agent.inner.neighbours(question, "follows_turn")) == []
    assert agent.s.node(first)["attrs"].get("conversation_session_id") == "session_a"
    assert agent.s.node(question)["attrs"].get("conversation_session_id") == "session_b"
