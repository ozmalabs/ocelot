"""Contrastive acquisition of proposition-scope commitments from local Qwen."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("substrate_rs")

from domains.dialogue_relation_learning import classify_relation_claim
from domains.proposition_commitment_constructions import (
    acquire_contrastive_demonstrations,
)
from scripts.qwen_semantic_acquisition_experiment import (
    _boot, _idle, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter


ROOT = Path(__file__).resolve().parents[1]
TRAINING = ROOT / "evaluation/reports/qwen_commitment_construction_training_20261216.json"
EXPECTED = {"A": "uncertainty", "B": "denial", "C": "uncertainty", "D": "denial"}
QWEN_EXPECTED = {"A": "uncertain", "B": "denial",
                "C": "uncertain", "D": "denial"}


def _demonstrations():
    report = json.loads(TRAINING.read_text(encoding="utf-8"))
    data = json.loads(report["response"])
    rows = data["demonstrations"]
    assert len(rows) == 8
    assert {row["construction"]: row["commitment"] for row in rows
            if row["proposition"].startswith("Kora")} == QWEN_EXPECTED
    return rows


def _acquire(agent):
    return acquire_contrastive_demonstrations(
        agent, _demonstrations(), source="Qwen4-35B-A3B",
        source_call_id="qwen_commitment_construction_training_20261216")


def test_untrained_classifier_false_commits_all_four_outer_constructions():
    demos = _demonstrations()
    for construction in EXPECTED:
        agent = _boot(scheduler=True, learner=True)
        rows = [row for row in demos if row["construction"] == construction]
        assert len(rows) == 2
        assert all(classify_relation_claim(row["wrapped"])[
                   "alias_link_stance"] == "assertion" for row in rows)
        _teach(agent, [(row["wrapped"], "QwenPartner") for row in rows])
        _idle(agent, epochs=64)
        learned = [row for row in _summary(agent)["mappings"]
                   if row["attrs"].get("alias") == "zorp"]
        assert len(learned) == 1, construction


@pytest.mark.parametrize("construction,wrapped,expected", [
    ("A", "I doubt that Rina's zorp is five guests.", "uncertainty"),
    ("A", "I doubt that Neri visited the station.", "uncertainty"),
    ("B", "It is false that Rina's zorp is five guests.", "denial"),
    ("B", "It is false that the gate opens at dawn.", "denial"),
    ("C", "I cannot confirm that Rina's zorp is five guests.", "uncertainty"),
    ("C", "I cannot confirm that Neri visited the station.", "uncertainty"),
    ("D", "We ruled out the idea that Rina's zorp is five guests.", "denial"),
    ("D", "We ruled out the idea that the gate opens at dawn.", "denial"),
])
def test_qwen_taught_constructions_scope_over_unfamiliar_propositions(
        construction, wrapped, expected):
    agent = _boot(scheduler=True, learner=True)
    learned = _acquire(agent)
    assert learned["retained_forms"] == 4
    claim = classify_relation_claim(wrapped, agent=agent)
    assert claim["stance"] == expected
    assert claim["construction_id"] == construction
    if construction == "D":
        assert claim["reported_source"] == "we"


@pytest.mark.parametrize("wrapped,expected,basis", [
    ("I doubt that the ferry to Marrow Point leaves at six.",
     "uncertainty", "learned_uncertain_proposition_scope_needs_evidence"),
    ("It is false that the archive was closed on Tuesday.",
     "denial", "learned_denial_scope_needs_attribution_or_evidence"),
    ("I cannot confirm that the kettle was already boiling when we arrived.",
     "uncertainty", "learned_uncertain_proposition_scope_needs_evidence"),
    ("We ruled out the idea that the second draft was never sent to the editor.",
     "denial", "learned_denial_scope_needs_attribution_or_evidence"),
])
def test_non_alias_proposition_gets_useful_commitment_clarification(
        wrapped, expected, basis):
    agent = _boot(scheduler=True, learner=True)
    _acquire(agent)
    claim = classify_relation_claim(wrapped, agent=agent)
    assert claim["stance"] == expected
    reply = agent.converse(wrapped, speaker="HeldOutEvaluator")
    assert reply and not reply.startswith("ERROR:")
    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == wrapped)
    plans = list(agent.inner.neighbours(
        message, "has_relation_claim_clarification"))
    assert len(plans) == 1
    attrs = agent.s.node(plans[0])["attrs"]
    assert attrs["clarification_kind"] == "useful_nonanswer"
    assert attrs["clarification_basis"] == basis
    assert agent.s.node(message)["attrs"]["communication_route"] == (
        "proposition_commitment_clarification")


@pytest.mark.parametrize("construction,expected", sorted(EXPECTED.items()))
def test_scoped_zorp_examples_do_not_induce_false_mapping_after_reload(
        tmp_path, construction, expected):
    agent = _boot(scheduler=True, learner=True)
    _acquire(agent)
    training = [row for row in _demonstrations()
                if row["construction"] == construction]
    for row in training:
        reply = agent.converse(row["wrapped"], speaker="QwenPartner")
        assert reply and not reply.startswith("ERROR:")
        message = next(node for node in agent.s.nodes("Message")
                       if agent.s.node(node)["attrs"].get("text") == row["wrapped"])
        plans = list(agent.inner.neighbours(
            message, "has_relation_claim_clarification"))
        assert len(plans) == 1
        assert agent.s.node(plans[0])["attrs"]["clarification_kind"] == (
            "useful_nonanswer")
        assert "confirm" in reply.casefold() or "leave" in reply.casefold()
    _idle(agent, epochs=64)
    assert not [row for row in _summary(agent)["mappings"]
                if row["attrs"].get("alias") == "zorp"]

    checkpoint = tmp_path / f"{construction}.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    assert len(list(restored.s.nodes(
        "LearnedPropositionCommitmentConstruction"))) == 4
    restored.converse("Zeta holds seven guests.", speaker="HeldOutEvaluator")
    restored.converse("Zeta has three doors.", speaker="HeldOutEvaluator")
    query = "What is Zeta's zorp?"
    reply = restored.converse(query, speech_act="question", speaker="HeldOutEvaluator")
    assert reply != "7 guests."
    assert not [node for node in restored.s.nodes("DialogueRelationAnswerPlan")
                if restored.s.node(node)["attrs"].get("status") == "selected"]
    assert not list(restored.s.nodes("ConversationRecallReceipt"))
    query_node = next(node for node in restored.s.nodes("Message")
                      if restored.s.node(node)["attrs"].get("text") == query)
    clarifications = list(restored.inner.neighbours(
        query_node, "has_relation_claim_clarification"))
    assert len(clarifications) == 1
    assert restored.s.node(clarifications[0])["attrs"]["clarification_kind"] == (
        "useful_nonanswer")


def test_positive_and_explicit_denial_controls_remain_separate_after_reload(tmp_path):
    positive = _boot(scheduler=True, learner=True)
    _teach(positive, [
        ("Kora's zorp is four guests.", "Teacher"),
        ("Pavo's zorp is three guests.", "Teacher"),
    ])
    _idle(positive, epochs=64)
    positive_path = tmp_path / "positive.save"
    positive.save(positive_path)
    restored_positive = WorldAdapter.load(positive_path)
    restored_positive.converse("Zeta has three doors.", speaker="Evaluator")
    restored_positive.converse("Zeta holds seven guests.", speaker="Evaluator")
    retained = [row for row in _summary(restored_positive)["mappings"]
                if row["attrs"].get("alias") == "zorp"]
    assert len(retained) == 1 and retained[0]["attrs"]["status"] == "supported"
    assert restored_positive.converse(
        "What is Zeta's zorp?", speech_act="question", speaker="Evaluator") == "7 guests."

    denial = _boot(scheduler=True, learner=True)
    _teach(denial, [
        ('Kora sleeps four, but nobody said "zorp" means sleeping capacity.', "Teacher"),
        ('Pavo sleeps three, but nobody said "zorp" means sleeping capacity.', "Teacher"),
    ])
    _idle(denial, epochs=64)
    denial_path = tmp_path / "denial.save"
    denial.save(denial_path)
    restored_denial = WorldAdapter.load(denial_path)
    restored_denial.converse("Zeta holds seven guests.", speaker="Evaluator")
    reply = restored_denial.converse(
        "What is Zeta's zorp?", speech_act="question", speaker="Evaluator")
    assert reply != "7 guests."
    assert not [row for row in _summary(restored_denial)["mappings"]
                if row["attrs"].get("alias") == "zorp"]


def test_targeted_withdrawal_and_restoration_control_the_zorp_answer(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _teach(agent, [
        ("Kora's zorp is four guests.", "Teacher"),
        ("Pavo's zorp is three guests.", "Teacher"),
    ])
    _idle(agent, epochs=64)
    path = tmp_path / "learned.save"
    agent.save(path)

    withdrawn = WorldAdapter.load(path)
    mapping = next(node for node in withdrawn.s.nodes(
        "GroundedDialogueRelationMapping")
        if withdrawn.s.node(node)["attrs"].get("alias") == "zorp")
    withdrawn.s.set_attr(mapping, "status", "withdrawn")
    withdrawn.converse("Rho holds nine guests.", speaker="Evaluator")
    reply = withdrawn.converse(
        "What is Rho's zorp?", speech_act="question", speaker="Evaluator")
    assert reply != "9 guests."

    restored = WorldAdapter.load(path)
    restored.converse("Sigma holds two guests.", speaker="Evaluator")
    restored.converse("Sigma has one door.", speaker="Evaluator")
    assert restored.converse(
        "What is Sigma's zorp?", speech_act="question", speaker="Evaluator") == "2 guests."
