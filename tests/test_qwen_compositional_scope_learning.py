"""Finite compositional commitment learning pilot; no production Qwen calls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("substrate_rs")

from domains.dialogue_relation_learning import classify_relation_claim
from domains.proposition_commitment_constructions import (
    acquire_contrastive_demonstrations, apply_construction_correction,
    record_construction_prediction,
)
from scripts.qwen_semantic_acquisition_experiment import (
    _boot, _idle, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter


ROOT = Path(__file__).resolve().parents[1]
TRAINING = ROOT / "evaluation/reports/qwen_compositional_scope_training_20261216.json"
STRUCTURE = ROOT / "evaluation/reports/qwen_compositional_scope_structure_20261216.json"
PRODUCTIVE_TRAINING = ROOT / "evaluation/reports/qwen_productive_grammar_training_20261216.json"
SCOPE_OPERATOR_TRAINING = ROOT / "evaluation/reports/qwen_productive_scope_operator_training_20261216.json"
TRAINING_CALL = "qwen_compositional_scope_training_20261216"
EXPECTED_FAMILY_COMMITMENT = {
    "UNCERTAIN_DOUBT": "uncertainty",
    "DENIAL_UNTRUE": "denial",
    "UNCERTAIN_CANNOT_CONFIRM": "uncertainty",
}
DEV_CASES = {
    "bare_doubt": "I doubt {p}",
    "introductory_doubt": "Honestly, I doubt that {p}",
    "untrue": "It is untrue that {p}",
    "curly_cannot_confirm": "I can’t confirm that {p}",
}
PROPOSITIONS = (
    "Kora's zorp is four guests.",
    "Pavo's zorp is three guests.",
)


def _training_rows():
    report = json.loads(TRAINING.read_text(encoding="utf-8"))
    assert report["parse_status"] == "complete_with_count_deviation"
    rows = report["examples"]
    assert len(rows) == 18
    normalized = []
    for row in rows:
        assert row["assertion"].casefold() == row["proposition"].casefold()
        assert row["wrapped"].casefold().count(row["proposition"].casefold()) == 1
        assert row["family"] in EXPECTED_FAMILY_COMMITMENT
        normalized.append({
            "construction": row["family"],
            "proposition": row["proposition"],
            "assertion": row["assertion"],
            "wrapped": row["wrapped"],
            "commitment": row["commitment"],
            # First person resolves to the speaker of this utterance. The
            # proper names Qwen invented are retained as lesson metadata only.
            "source": "speaker",
            "explanation": row.get("explanation", ""),
        })
    return report, normalized


def _acquire(agent):
    _, rows = _training_rows()
    structure = json.loads(STRUCTURE.read_text(encoding="utf-8"))
    modifier_rows = []
    for family in structure["family_annotations"]:
        for surface in family.get("leading_intro_modifier_examples", []):
            modifier_rows.append({
                "surface": surface,
                "scope": ("outside_core_commitment"
                          if family.get("leading_intro_modifier_separate")
                          else "inside_core_commitment"),
                "supporting_example_count": 4,
            })
    return acquire_contrastive_demonstrations(
        agent, rows, source="Qwen4-35B-A3B",
        source_call_id=TRAINING_CALL, discourse_modifiers=modifier_rows)


def _productive_training_rows():
    report = json.loads(PRODUCTIVE_TRAINING.read_text(encoding="utf-8"))
    assert report["schema"] == "qwen_productive_grammar_training.v1"
    assert report["evaluation_examples_embedded"] is False
    assert len(report["examples"]) == 12
    for row in report["examples"]:
        assert row["assertion"].casefold() == row["proposition"].casefold()
        assert row["wrapped"].casefold().count(row["proposition"].casefold()) == 1
        assert row["commitment"] in {"uncertainty", "belief", "denial"}
    return report, report["examples"]


def _acquire_productive(agent):
    report, rows = _productive_training_rows()
    belief_rows = [row for row in rows if row["commitment"] == "belief"]
    prediction_surface = belief_rows[0]["wrapped"]
    prediction = classify_relation_claim(prediction_surface, agent=agent)
    assert prediction["stance"] == "assertion"
    prediction_node = record_construction_prediction(
        agent, utterance=prediction_surface,
        commitment=prediction["stance"], source="Jabberwock")
    correction = apply_construction_correction(
        agent, prediction_node, belief_rows, corrected_commitment="belief",
        source=report["model"], source_call_id=report["source_call_id"],
        teacher_reply=report["correction_note"])
    remaining = [row for row in rows if row["commitment"] != "belief"]
    learned = acquire_contrastive_demonstrations(
        agent, remaining, source=report["model"],
        source_call_id=report["source_call_id"])
    return {
        "demonstrations": correction["demonstrations"] + learned["demonstrations"],
        "retained_forms": correction["retained_forms"] + learned["retained_forms"],
        "correction_node_id": correction["correction_node_id"],
        "corrected_prediction_id": correction["corrected_prediction_id"],
        "prediction_before_correction": prediction["stance"],
    }


def _acquire_scope_operators(agent):
    report = json.loads(SCOPE_OPERATOR_TRAINING.read_text(encoding="utf-8"))
    rows = report["examples"]
    assert len(rows) == 22
    assert all(row["semantic_effect"] for row in rows)
    modifiers = [
        {"surface": "Frankly", "scope": "outside_core_commitment",
         "semantic_effect": {"family": "discourse", "operator": "frankness",
                             "content_effect": "none"},
         "supporting_example_count": 2},
        {"surface": "Apparently", "scope": "outside_core_commitment",
         "semantic_effect": {"family": "evidential", "operator": "apparent",
                             "outer_commitment": "reported_speech"},
         "supporting_example_count": 2},
    ]
    return acquire_contrastive_demonstrations(
        agent, rows, source=report["model"],
        source_call_id="qwen_productive_scope_operator_training_20261216",
        discourse_modifiers=modifiers)


def _zorp_mappings(agent):
    return [row for row in _summary(agent)["mappings"]
            if row["attrs"].get("alias") == "zorp"]


@pytest.mark.parametrize("name,template", DEV_CASES.items())
def test_development_false_acquisition_is_reproduced_before_teaching(name, template):
    agent = _boot(scheduler=True, learner=True)
    turns = [(template.format(p=proposition), f"Teacher{index}")
             for index, proposition in enumerate(PROPOSITIONS)]
    assert all(classify_relation_claim(text)["alias_link_stance"] == "assertion"
               for text, _ in turns)
    _teach(agent, turns)
    _idle(agent, epochs=64)
    assert len(_zorp_mappings(agent)) == 1, name


def test_qwen_families_interfere_neither_and_survive_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    learned = _acquire(agent)
    assert learned["demonstrations"] == 18
    assert learned["retained_forms"] == 8
    assert learned["retained_modifiers"] == 1

    report, rows = _training_rows()
    for row in rows:
        claim = classify_relation_claim(row["wrapped"], agent=agent)
        expected = EXPECTED_FAMILY_COMMITMENT[row["construction"]]
        assert claim["stance"] == expected, (row, claim)
        assert claim["construction_id"] == row["construction"]

    # A fresh composition of a retained introductory modifier, an operator,
    # and an alternate complement is absent from training.
    unseen_combination = (
        "Honestly, I can't confirm whether Kora's zorp is four guests.")
    claim = classify_relation_claim(unseen_combination, agent=agent)
    assert claim["stance"] == "uncertainty"
    assert [frame["kind"] for frame in claim["commitment_frames"][:2]] == [
        "learned_discourse_modifier", "learned_commitment"]
    assert claim["construction_id"] == "UNCERTAIN_CANNOT_CONFIRM"

    # Ordinary dialogue passes through the same acquisition gate after all
    # three families have been consolidated.
    learned_turns = [
        (DEV_CASES[name].format(p=proposition), "DevelopmentalEvaluator")
        for name in DEV_CASES for proposition in PROPOSITIONS]
    replies = _teach(agent, learned_turns)
    _idle(agent, epochs=64)
    assert all(row["reply"] and not row["reply"].startswith("ERROR:")
               for row in replies)
    assert not _zorp_mappings(agent)

    # A genuinely unseen lead-in is not promoted to an assertion after the
    # learner has knowledge; it remains open for an evidence clarification.
    unseen_form = "Frankly, I doubt that Kora's zorp is four guests."
    unknown = classify_relation_claim(unseen_form, agent=agent)
    assert unknown["marker"] == "unrecognized_outer_scope_requires_clarification"
    assert unknown["alias_link_stance"] == "uncertainty"
    reply = agent.converse(unseen_form, speaker="Evaluator")
    assert reply and not reply.startswith("ERROR:")
    unknown_message = next(node for node in agent.s.nodes("Message")
                           if agent.s.node(node)["attrs"].get("text") == unseen_form)
    clarification = list(agent.inner.neighbours(
        unknown_message, "has_relation_claim_clarification"))
    assert len(clarification) == 1
    assert agent.s.node(clarification[0])["attrs"]["clarification_kind"] == (
        "useful_nonanswer")

    hyphenated_value = classify_relation_claim(
        "Frankly, I doubt that Sable's zorp is twenty-two guests.", agent=agent)
    assert hyphenated_value["alias"] == "zorp"
    assert hyphenated_value["alias_link_stance"] == "uncertainty"
    assert hyphenated_value["marker"] == (
        "unrecognized_outer_scope_requires_clarification")
    assert not _zorp_mappings(agent)

    checkpoint = tmp_path / "compositional.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    for surface in [
        "Honestly, I doubt that the ferry leaves at six.",
        "It’s untrue that the ferry leaves at six.",
        "It's untrue that the ferry leaves at six.",
        "I can’t confirm that the ferry leaves at six.",
        "I can't confirm that the ferry leaves at six.",
        unseen_combination,
    ]:
        assert classify_relation_claim(surface, agent=restored)["stance"] in {
            "uncertainty", "denial"}
    assert not _zorp_mappings(restored)


def test_nested_report_and_scope_preserve_each_commitment_and_source():
    agent = _boot(scheduler=True, learner=True)
    _acquire(agent)
    report_outer = "Rina said that I doubt the witness saw the entire event."
    parsed = classify_relation_claim(report_outer, agent=agent)
    frames = parsed["commitment_frames"]
    assert [(f["kind"], f["source"], f["commitment"]) for f in frames[:2]] == [
        ("reported_speech", "Rina", "reported"),
        ("learned_commitment", "speaker", "uncertainty"),
    ]
    assert parsed["alias_link_stance"] == "reported_speech"

    outer_uncertainty = (
        "Honestly, I doubt that Rina said it is untrue that "
        "the contract was signed voluntarily.")
    parsed = classify_relation_claim(outer_uncertainty, agent=agent)
    frames = parsed["commitment_frames"]
    assert [f["commitment"] for f in frames[:4]] == [
        "none", "uncertainty", "reported", "denial"]
    assert frames[2]["source"] == "Rina"
    assert frames[3]["source"] == "Rina"
    assert parsed["stance"] == "uncertainty"

    outer_cannot_confirm = (
        "I can’t confirm that Rina said it’s untrue that "
        "the zorp was ever used for navigation.")
    parsed = classify_relation_claim(outer_cannot_confirm, agent=agent)
    frames = parsed["commitment_frames"]
    assert [f["commitment"] for f in frames[:3]] == [
        "uncertainty", "reported", "denial"]
    assert frames[1]["source"] == "Rina"


def test_learned_operator_rebinds_new_holder_and_survives_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _acquire(agent)

    direct = classify_relation_claim(
        "Tomas doubts that the ferry leaves at six.", agent=agent)
    assert direct["stance"] == "uncertainty"
    assert direct["commitment_frames"][0]["source"] == "Tomas"
    assert direct["commitment_frames"][0]["holder_role"] == (
        "provisional_discourse_participant")
    assert direct["commitment_frames"][0]["surface"].casefold() == (
        "tomas doubts that the ferry leaves at six.")
    released = agent.converse(
        "Tomas doubts that the ferry leaves at six.", speaker="interlocutor")
    assert "Tomas doubting that the ferry leaves at six" in released
    assert "doesn't establish the opposite claim" in released
    direct_message = next(node for node in agent.s.nodes("Message")
                          if agent.s.node(node)["attrs"].get("text")
                          == "Tomas doubts that the ferry leaves at six.")
    assert agent.s.node(direct_message)["attrs"].get("communication_route") == (
        "proposition_commitment_clarification")

    nested = classify_relation_claim(
        "Leah said that Tomas doubts the ferry leaves at six.", agent=agent)
    assert [(frame["kind"], frame["source"], frame["commitment"])
            for frame in nested["commitment_frames"][:2]] == [
        ("reported_speech", "Leah", "reported"),
        ("learned_commitment", "Tomas", "uncertainty"),
    ]
    nested_reply = agent.converse(
        "Leah said that Tomas doubts the ferry leaves at six.",
        speaker="interlocutor")
    assert "Leah said that Tomas doubts that the ferry leaves at six" in nested_reply
    assert "does not independently establish the proposition" in nested_reply

    checkpoint = tmp_path / "participant-slot.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    after_reload = classify_relation_claim(
        "Tomas doubts that the ferry will arrive.", agent=restored)
    assert after_reload["commitment_frames"][0]["source"] == "Tomas"
    assert after_reload["commitment_frames"][0]["commitment"] == "uncertainty"
    reload_reply = restored.converse(
        "Tomas doubts that the ferry will arrive.", speaker="interlocutor")
    assert "Tomas doubting that the ferry will arrive" in reload_reply


def test_qwen_corrected_roles_and_commitment_distinctions_transfer_after_reload(
        tmp_path):
    untrained = _boot(scheduler=True, learner=True)
    assert classify_relation_claim(
        "Tomas doubts that the parcel arrived before noon.",
        agent=untrained)["construction_id"] == ""

    agent = _boot(scheduler=True, learner=True)
    acquired = _acquire_productive(agent)
    assert acquired["demonstrations"] == 12
    assert acquired["retained_forms"] == 6

    cases = [
        ("Tomas doubts that the parcel arrived before noon.", "uncertainty", "Tomas"),
        ("Suri believes that a kettle cooled under wool.", "belief", "Suri"),
        ("Neri denies that the windows were painted green.", "denial", "Neri"),
        ("We doubt that the orchard survived the hail.", "uncertainty", "We"),
    ]
    for utterance, expected, holder in cases:
        parsed = classify_relation_claim(utterance, agent=agent)
        assert parsed["stance"] == expected, (utterance, parsed)
        frame = next(row for row in parsed["commitment_frames"]
                     if row["kind"] == "learned_commitment")
        assert frame["source"] == holder
        assert frame["commitment"] == expected
        reply = agent.converse(utterance, speaker="interlocutor")
        assert reply and not reply.startswith("ERROR:")
        surface_holder = "group" if holder == "We" else holder
        assert surface_holder.casefold() in reply.casefold()

    checkpoint = tmp_path / "productive-grammar.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    heldout = "Tavi believes that the greenhouse door was left open."
    parsed = classify_relation_claim(heldout, agent=restored)
    assert parsed["stance"] == "belief"
    assert parsed["commitment_frames"][0]["source"] == "Tavi"
    reply = restored.converse(heldout, speaker="interlocutor")
    assert "Tavi believing" in reply
    assert "not independent confirmation" in reply


def test_scope_operators_compose_after_reload_without_asserting_truth(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _acquire_productive(agent)
    acquisition = _acquire_scope_operators(agent)
    assert acquisition["demonstrations"] == 22
    assert acquisition["retained_forms"] >= 11

    cases = [
        ("Tomas seriously doubts that the greenhouse roof rattles during rain.",
         "uncertainty", {"strength": "high"}),
        ("Tomas slightly doubts that the greenhouse roof rattles during rain.",
         "uncertainty", {"strength": "low"}),
        ("Tavi sometimes doubts that the greenhouse roof rattles during rain.",
         "uncertainty", {"frequency": "sometimes"}),
        ("Juno no longer doubts that the greenhouse roof rattles during rain.",
         "cessation", {"temporal": "cessation",
                       "replacement_attitude": "unspecified"}),
        ("Tavi cannot yet confirm that the greenhouse roof rattles during rain.",
         "uncertainty", {"temporal": "not_yet"}),
    ]
    reply_needles = [
        ("seriously doubting", "doesn't establish the opposite claim"),
        ("slightly doubting", "doesn't establish the opposite claim"),
        ("sometimes doubting", "doesn't establish the opposite claim"),
        ("earlier doubt", "replacement attitude is unspecified"),
        ("cannot yet confirm", "truth remains open"),
    ]
    for (utterance, expected, effect), needles in zip(cases, reply_needles):
        parsed = classify_relation_claim(utterance, agent=agent)
        assert parsed["stance"] == expected, (utterance, parsed)
        frame = next(row for row in parsed["commitment_frames"]
                     if row["kind"] == "learned_commitment")
        assert all(frame["semantic_effect"].get(key) == value
                   for key, value in effect.items()), (utterance, frame)
        assert "greenhouse roof rattles" in frame["surface"]
        reply = agent.converse(utterance, speaker="interlocutor")
        assert reply and not reply.startswith("ERROR:")
        assert all(needle.casefold() in reply.casefold() for needle in needles)

    nested = (
        "Apparently, Leah believes Tomas no longer doubts that "
        "the greenhouse roof rattles during rain.")
    frank = (
        "Frankly, Tavi seriously doubts that "
        "the greenhouse roof rattles during rain.")
    frank_parsed = classify_relation_claim(frank, agent=agent)
    assert frank_parsed["stance"] == "uncertainty"
    assert frank_parsed["commitment_frames"][0]["kind"] == (
        "learned_discourse_modifier")
    assert frank_parsed["commitment_frames"][0]["semantic_effect"][
        "content_effect"] == "none"
    frank_reply = agent.converse(frank, speaker="interlocutor")
    assert "Tavi seriously doubting" in frank_reply

    reported = (
        "Tavi reportedly believes that "
        "the greenhouse roof rattles during rain.")
    reported_parsed = classify_relation_claim(reported, agent=agent)
    assert reported_parsed["stance"] == "reported_speech"
    assert [frame["kind"] for frame in reported_parsed["commitment_frames"][:2]] == [
        "reportative", "learned_commitment"]
    reported_reply = agent.converse(reported, speaker="interlocutor")
    assert "Reportedly, Tavi believes that" in reported_reply

    parsed = classify_relation_claim(nested, agent=agent)
    frames = parsed["commitment_frames"]
    assert parsed["stance"] == "reported_speech"
    assert [frame["source"] for frame in frames
            if frame["kind"] == "learned_commitment"] == ["Leah", "Tomas"]
    assert [frame["commitment"] for frame in frames
            if frame["kind"] == "learned_commitment"] == ["belief", "cessation"]
    nested_reply = agent.converse(nested, speaker="interlocutor")
    assert "Apparently, Leah believes that Tomas's earlier doubt" in nested_reply
    assert "replacement attitude is unspecified" in nested_reply
    assert "does not independently establish" in nested_reply

    checkpoint = tmp_path / "scope-operator.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    parsed = classify_relation_claim(nested, agent=restored)
    assert parsed["stance"] == "reported_speech"
    assert [frame["source"] for frame in parsed["commitment_frames"]
            if frame["kind"] == "learned_commitment"] == ["Leah", "Tomas"]
    reload_reply = restored.converse(nested, speaker="interlocutor")
    assert "Apparently, Leah believes that Tomas's earlier doubt" in reload_reply
    assert "replacement attitude is unspecified" in reload_reply


def test_multi_turn_correction_targets_same_speaker_and_preserves_other_evidence(
        tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _acquire_productive(agent)
    _acquire_scope_operators(agent)
    episodes = [
        ("Tomas doubts that the clock gained seven minutes overnight.",
         "Correction: Mira believes that the clock gained seven minutes overnight."),
        ("Neri denies that the north window was left open.",
         "Correction: Neri believes that the north window was left open."),
        ("Leah said that Tomas doubts the greenhouse roof rattles during rain.",
         "Correction: Leah said that Mira denies the greenhouse roof rattles during rain."),
        ("Ravi believes that the streetlamp blinked every ninth minute.",
         "Actually, Sal denies that the streetlamp blinked every ninth minute."),
    ]
    corrections = []
    for index, (initial, corrected) in enumerate(episodes):
        speaker = f"Teacher{index}"
        agent.converse(initial, speaker=speaker)
        unrelated = initial.replace("Tomas", "Neri").replace(
            "Leah said that ", "Mira said that ")
        unrelated_message = None
        if unrelated != initial:
            agent.converse(unrelated, speaker=f"Other{index}")
            unrelated_message = next(
                node for node in agent.s.nodes("Message")
                if agent.s.node(node)["attrs"].get("text") == unrelated)
        reply = agent.converse(corrected, speaker=speaker)
        assert reply.startswith("Correction recorded:"), reply
        correction_message = next(
            node for node in agent.s.nodes("Message")
            if agent.s.node(node)["attrs"].get("text") == corrected)
        nodes = list(agent.inner.neighbours(
            correction_message, "has_proposition_commitment_correction"))
        assert len(nodes) == 1
        correction = nodes[0]
        targets = list(agent.inner.neighbours(correction, "corrects_message"))
        assert len(targets) == 1
        original_message = next(
            node for node in agent.s.nodes("Message")
            if agent.s.node(node)["attrs"].get("text") == initial)
        assert targets[0] == original_message
        attrs = agent.s.node(correction)["attrs"]
        assert attrs["status"] == "applied"
        assert attrs["prior_evidence_retained"] is True
        assert agent.s.node(original_message)["attrs"][
            "proposition_commitment_revision_status"] == "superseded_but_retained"
        if unrelated_message is not None:
            assert "proposition_commitment_revision_status" not in (
                agent.s.node(unrelated_message)["attrs"])
        corrections.append(int(correction.value))

    # A different speaker cannot revise a claim that belongs to someone else.
    unmatched = "Correction: Mira believes that the plum tree leaned westward."
    reply = agent.converse(unmatched, speaker="UnrelatedSpeaker")
    assert "can't match it to an earlier statement from this speaker" in reply
    unmatched_message = next(
        node for node in agent.s.nodes("Message")
        if agent.s.node(node)["attrs"].get("text") == unmatched)
    assert not list(agent.inner.neighbours(
        unmatched_message, "has_proposition_commitment_correction"))

    checkpoint = tmp_path / "corrections.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    restored_corrections = list(restored.s.nodes("PropositionCommitmentCorrection"))
    assert len(restored_corrections) == 4
    assert all(restored.s.node(node)["attrs"].get("prior_evidence_retained")
               for node in restored_corrections)


def test_prediction_can_be_corrected_and_retained_without_interference(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _acquire(agent)
    utterance = "It is not the case that Kora's zorp is four guests."
    prediction = classify_relation_claim(utterance, agent=agent)
    assert prediction["stance"] == "uncertainty"
    prediction_node = record_construction_prediction(
        agent, utterance=utterance, commitment=prediction["stance"])
    correction_demos = [
        {
            "construction": "DENIAL_NOT_CASE",
            "proposition": proposition,
            "assertion": proposition,
            "wrapped": "It is not the case that " + proposition,
            "commitment": "denial",
            "source": "speaker",
        }
        for proposition in PROPOSITIONS
    ]
    corrected = apply_construction_correction(
        agent, prediction_node, correction_demos,
        corrected_commitment="denial", source="Qwen4-35B-A3B",
        source_call_id="qwen_compositional_scope_correction_20261216")
    assert corrected["retained_forms"] == 1
    assert agent.s.node(prediction_node)["attrs"]["status"] == "corrected"
    assert classify_relation_claim(utterance, agent=agent)["stance"] == "denial"
    assert classify_relation_claim(
        "I doubt that the archive is open.", agent=agent)["stance"] == "uncertainty"
    combined = classify_relation_claim(
        "Honestly, it is not the case that the ferry leaves at six.", agent=agent)
    assert combined["stance"] == "denial"

    checkpoint = tmp_path / "corrected.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    assert classify_relation_claim(utterance, agent=restored)["stance"] == "denial"
    assert classify_relation_claim(
        "Honestly, I can't confirm whether the archive is open.",
        agent=restored)["stance"] == "uncertainty"


def test_ordinary_elliptical_correction_links_old_value_and_survives_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _acquire_productive(agent)
    first = (
        "I actually believe that the mural panels were moved on Monday.")
    initial_reply = agent.converse(first, speaker="Neri")
    first_message = next(node for node in agent.s.nodes("Message")
                         if agent.s.node(node)["attrs"].get("text") == first)
    assert agent.s.node(first_message)["attrs"]["relation_claim_stance"] == "belief"
    assert "rather than independent confirmation" in initial_reply

    other = "Imani believes that the mural panels were moved on Thursday."
    agent.converse(other, speaker="Imani")
    correction_text = (
        "Correction — I checked my notes: it was actually Tuesday, not Monday.")
    reply = agent.converse(correction_text, speaker="Neri")
    correction_message = next(node for node in agent.s.nodes("Message")
                              if agent.s.node(node)["attrs"].get("text")
                              == correction_text)
    corrections = list(agent.inner.neighbours(
        correction_message, "has_proposition_commitment_correction"))
    assert len(corrections) == 1
    correction = corrections[0]
    attrs = agent.s.node(correction)["attrs"]
    assert attrs["correction_alignment"] == "explicit_old_value_replacement"
    assert attrs["rejected_value"].casefold() == "monday"
    assert attrs["replacement_value"].casefold() == "tuesday"
    assert attrs["corrected_proposition"] == (
        "the mural panels were moved on Tuesday")
    assert attrs["previous_commitment"] == "belief"
    assert attrs["corrected_commitment"] == "belief"
    assert attrs["prior_evidence_retained"] is True
    assert list(agent.inner.neighbours(correction, "corrects_message")) == [first_message]
    assert agent.s.node(first_message)["attrs"][
        "proposition_commitment_revision_status"] == "superseded_but_retained"
    other_message = next(node for node in agent.s.nodes("Message")
                         if agent.s.node(node)["attrs"].get("text") == other)
    assert "proposition_commitment_revision_status" not in agent.s.node(
        other_message)["attrs"]
    assert reply.startswith("Correction recorded:")
    assert "not independently verified" in reply

    checkpoint = tmp_path / "elliptical-correction.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    restored_correction = next(
        node for node in restored.s.nodes("PropositionCommitmentCorrection")
        if restored.s.node(node)["attrs"].get("correction_alignment")
        == "explicit_old_value_replacement")
    assert restored.s.node(restored_correction)["attrs"][
        "corrected_proposition"] == "the mural panels were moved on Tuesday"


def test_pronoun_contractions_do_not_become_provisional_named_entities():
    for utterance in (
            "It's still underneath the paint.",
            "What's underneath the surface?",
            "She's ready to ask the archivist.",
            "There is no sign that it was moved."):
        parsed = classify_relation_claim(utterance)
        assert parsed["alias"] == "", (utterance, parsed)
    assert classify_relation_claim(
        "Marta's archive is open.")["alias"] == "archive"


def test_untrained_baseline_and_positive_denial_withdrawal_controls(tmp_path):
    # Matched no-teaching control reproduces one false acquisition on the same
    # development utterances used by the learned arm.
    baseline = _boot(scheduler=True, learner=True)
    turns = [(DEV_CASES["bare_doubt"].format(p=PROPOSITIONS[0]), "Teacher"),
             (DEV_CASES["bare_doubt"].format(p=PROPOSITIONS[1]), "Teacher")]
    _teach(baseline, turns)
    _idle(baseline, epochs=64)
    assert len(_zorp_mappings(baseline)) == 1

    positive = _boot(scheduler=True, learner=True)
    _teach(positive, [(p, "Teacher") for p in PROPOSITIONS])
    _idle(positive, epochs=64)
    path = tmp_path / "positive.save"
    positive.save(path)
    restored = WorldAdapter.load(path)
    retained = [row for row in _summary(restored)["mappings"]
                if row["attrs"].get("alias") == "zorp"]
    assert len(retained) == 1 and retained[0]["attrs"]["status"] == "supported"
    restored.converse("Zeta has three doors.", speaker="Evaluator")
    restored.converse("Zeta holds seven guests.", speaker="Evaluator")
    assert restored.converse("What is Zeta's zorp?", speech_act="question",
                             speaker="Evaluator") == "7 guests."

    denied = _boot(scheduler=True, learner=True)
    _teach(denied, [
        ('Kora sleeps four, but nobody said "zorp" means sleeping capacity.', "Teacher"),
        ('Pavo sleeps three, but nobody said "zorp" means sleeping capacity.', "Teacher"),
    ])
    _idle(denied, epochs=64)
    assert not _zorp_mappings(denied)

    learned = _boot(scheduler=True, learner=True)
    _acquire(learned)
    node = next(node for node in learned.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if learned.s.node(node)["attrs"].get("construction_key") ==
        "UNCERTAIN_DOUBT")
    learned.s.set_attr(node, "status", "withdrawn")
    withdrawn_claim = classify_relation_claim(
        "I doubt that Kora's zorp is four guests.", agent=learned)
    assert withdrawn_claim["alias_link_stance"] != "assertion"
