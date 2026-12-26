"""Evidence-sensitive semantic learning regressions and transfer controls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("substrate_rs")
from domains.dialogue_relation_learning import classify_relation_claim
from scripts.qwen_semantic_acquisition_experiment import (
    _boot, _idle, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter


def _answer_after_reload(agent, tmp_path, inputs, query):
    checkpoint = tmp_path / "learner.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    replies = [restored.converse(text, speaker="HeldOutEvaluator")
               for text in inputs]
    answer = restored.converse(
        query, speech_act="question", speaker="HeldOutEvaluator")
    return restored, replies, answer


def test_unverified_turn_assertion_gets_neutral_receipt_without_uptake():
    agent = _boot(scheduler=True, learner=True)
    utterance = "The source is the city archivist, Mira Vale."
    reply = agent.converse(utterance, speaker="Neri")
    inbound = next(
        node for node in reversed(list(agent.s.nodes("Message")))
        if agent.s.node(node)["attrs"].get("from") == "interlocutor"
        and agent.s.node(node)["attrs"].get("text") == utterance)
    inbound_attrs = agent.s.node(inbound)["attrs"]
    interpretation = agent.s.node(
        inbound_attrs["communication_interpretation_id"])["attrs"]

    assert interpretation["parsed_relation_status"] == "selected_parse_unverified"
    assert interpretation["arbitration_basis"] == "unresolved_turn_assertion_receipt"
    assert interpretation["cognitive_disposition"] == "defer"
    assert interpretation["receipt_selected_by_rule"] == "neutral_receipt"
    assert reply == "I heard you."
    assert not list(agent.inner.neighbours(inbound, "asserted_as_fact"))


@pytest.mark.parametrize("denial,expected_stance", [
    ('but I have no idea what "wug" meant to the group.', "uncertainty"),
    ('but nobody said "wug" means sleeping capacity.', "denial"),
])
def test_denial_cannot_induce_alias_mapping_or_false_transfer(
        tmp_path, denial, expected_stance):
    agent = _boot(scheduler=True, learner=True)
    turns = [f"Kora sleeps four, {denial}", f"Pavo sleeps three, {denial}"]
    replies = _teach(agent, [(text, "QwenPartner") for text in turns])
    replay = _idle(agent, epochs=64)
    summary = _summary(agent)

    assert not [row for row in summary["mappings"]
                if row["attrs"].get("alias") == "wug"]
    assert [(row["entity_key"], row["quantity"], row["alias"],
             row["alias_link_stance"])
            for row in summary["evidence"]] == [
        ("kora", 4.0, "", expected_stance),
        ("pavo", 3.0, "", expected_stance),
    ]
    assert all("wug" in row["reply"].casefold() and "ERROR:" not in row["reply"]
               for row in replies)
    assert len(replay) > 0

    restored, fact_replies, answer = _answer_after_reload(
        agent, tmp_path,
        ["Zeta holds seven guests.", "Zeta has three doors."],
        "What is Zeta's wug?")
    assert answer != "7 guests."
    assert not list(restored.s.nodes("DialogueRelationAnswerPlan"))
    query = next(node for node in restored.s.nodes("Message")
                 if restored.s.node(node)["attrs"].get("text") == "What is Zeta's wug?")
    plans = list(restored.inner.neighbours(query, "has_relation_claim_clarification"))
    assert len(plans) == 1
    assert restored.s.node(plans[0])["attrs"]["clarification_kind"] == "useful_nonanswer"
    assert all(reply for reply in fact_replies)


def test_explicit_teaching_remains_a_positive_control_after_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _teach(agent, [
        ("Kora's four wug means four guests.", "Teacher"),
        ("Pavo's three wug means three guests.", "Teacher"),
    ])
    _idle(agent, epochs=64)
    summary = _summary(agent)
    mappings = [row for row in summary["mappings"]
                if row["attrs"].get("alias") == "wug"]
    assert len(mappings) == 1
    assert mappings[0]["attrs"]["relation_key"] == "capacity:guest"
    assert {source["attrs"]["source_speaker"]
            for source in mappings[0]["supporting_evidence"]} == {"Teacher"}

    restored, _, answer = _answer_after_reload(
        agent, tmp_path,
        ["Zeta has three doors.", "Zeta holds seven guests."],
        "What is Zeta's wug?")
    assert answer == "7 guests."
    query = next(node for node in restored.s.nodes("Message")
                 if restored.s.node(node)["attrs"].get("text") == "What is Zeta's wug?")
    plans = list(restored.inner.neighbours(query, "has_dialogue_relation_answer"))
    assert len(plans) == 1
    mapping = list(restored.inner.neighbours(plans[0], "uses_relation_mapping"))
    evidence = list(restored.inner.neighbours(plans[0], "based_on_relation_evidence"))
    assert len(mapping) == len(evidence) == 1
    assert restored.s.node(mapping[0])["attrs"]["alias"] == "wug"
    assert restored.s.node(evidence[0])["attrs"]["entity_key"] == "zeta"


def test_reported_possessive_value_is_parsed_but_not_taught_as_fact(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    utterance = (
        "So the notes say Kora's glim is four guests — want to check whether "
        "that's right before we build the trip around it?")
    reply = agent.converse(utterance, speaker="QwenPartner")
    evidence = [agent.s.node(node)["attrs"]
                for node in agent.s.nodes("DialogueRelationEvidence")]
    assert len(evidence) == 1
    row = evidence[0]
    assert (row["entity_key"], row["quantity"], row["relation_key"]) == (
        "kora", 4.0, "capacity:guest")
    assert row["alias"] == ""
    assert row["claim_stance"] == "question"
    assert row["alias_link_stance"] == "reported_speech"
    assert row["reported_source"] == "the notes"
    assert not list(agent.s.nodes("GroundedDialogueRelationMapping"))
    assert "glim" in reply.casefold() and "different item" in reply.casefold()
    clarification = list(agent.s.nodes("DialogueRelationClarificationPlan"))[0]
    linked = list(agent.inner.neighbours(clarification,
                                        "based_on_relation_evidence"))
    assert len(linked) == 1 and int(linked[0].value) == next(
        node.value for node in agent.s.nodes("DialogueRelationEvidence"))

    restored, _, answer = _answer_after_reload(
        agent, tmp_path, ["Zeta holds seven guests."],
        "What is Zeta's glim?")
    assert answer != "7 guests."
    query = next(node for node in restored.s.nodes("Message")
                 if restored.s.node(node)["attrs"].get("text")
                 == "What is Zeta's glim?")
    assert list(restored.inner.neighbours(
        query, "has_relation_claim_clarification"))


def test_two_direct_possessive_examples_learn_after_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _teach(agent, [
        ("Kora's glim is four guests.", "QwenPartner"),
        ("Pavo's glim is three guests.", "QwenPartner"),
    ])
    _idle(agent, epochs=64)
    learned = [row for row in _summary(agent)["mappings"]
               if row["attrs"].get("alias") == "glim"]
    assert len(learned) == 1
    assert learned[0]["attrs"]["relation_key"] == "capacity:guest"
    assert len({source["attrs"]["source_message_id"]
                for source in learned[0]["supporting_evidence"]}) == 2
    restored, _, answer = _answer_after_reload(
        agent, tmp_path,
        ["Zeta has three doors.", "Zeta holds seven guests."],
        "What is Zeta's glim?")
    assert answer == "7 guests."
    assert not list(restored.s.nodes("ConversationRecallReceipt"))


def test_direct_reply_to_example_request_links_reported_note_pair(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    first = (
        "For our overnight trip, I'm thinking we should check each place's "
        "glim — Kora's glim is four guests, so we'd need another spot if "
        "more of us come.")
    second = (
        "Sure — the notes also say Mira sleeps six guests and Pavo sleeps "
        "three, so I can give you either of those as a second example.")
    agent.converse(first, speaker="QwenPartner")
    agent.converse(second, speaker="QwenPartner")
    pair = [agent.s.node(node)["attrs"] for node in
            agent.s.nodes("DialogueRelationEvidence")
            if agent.s.node(node)["attrs"].get("source_speaker") == "QwenPartner"]
    linked = [row for row in pair if row.get("inference_basis")
              == "reply_to_relation_example_request"]
    assert {(row["entity_key"], row["quantity"], row["alias"],
             row["claim_stance"], row["alias_link_stance"],
             row["reported_source"]) for row in linked} == {
        ("mira", 6.0, "glim", "reported_speech", "assertion", "the notes"),
    }
    pavo = next(row for row in pair if row.get("entity_key") == "pavo")
    assert (pavo["quantity"], pavo["alias"], pavo["evidence_kind"],
            pavo["claim_stance"]) == (3.0, "", "quantity_fact", "reported_speech")
    _idle(agent, epochs=64)
    mappings = [row for row in _summary(agent)["mappings"]
                if row["attrs"].get("alias") == "glim"]
    assert len(mappings) == 1
    assert {source["attrs"]["source_speaker"]
            for source in mappings[0]["supporting_evidence"]} == {"QwenPartner"}
    restored, _, answer = _answer_after_reload(
        agent, tmp_path, ["Zeta has three doors.", "Zeta holds seven guests."],
        "What is Zeta's glim?")
    assert answer == "7 guests."
    assert not list(restored.s.nodes("ConversationRecallReceipt"))


@pytest.mark.parametrize("reply", [
    "The notes also say Mira sleeps six guests and Pavo sleeps three.",
    "Sure, those are the notes, with Mira sleeps six guests and Pavo sleeps three.",
])
def test_note_capacities_without_explicit_second_example_do_not_link_alias(reply):
    agent = _boot(scheduler=True, learner=True)
    agent.converse(
        "For our overnight trip, check each place's glim: Kora's glim is "
        "four guests.", speaker="QwenPartner")
    agent.converse(reply, speaker="QwenPartner")
    assert not [agent.s.node(node)["attrs"] for node in
                agent.s.nodes("DialogueRelationEvidence")
                if agent.s.node(node)["attrs"].get("alias") == "glim"
                and agent.s.node(node)["attrs"].get("entity_key") in {"mira", "pavo"}]


def test_reported_group_usage_routes_before_instruction_floor():
    agent = _boot(scheduler=True, learner=True)
    text = (
        'So for this overnight trip, the notes say Kora sleeps four guests — '
        'and since we all say "glim" for sleeping capacity, that\'s a four-glim place.')
    reply = agent.converse(text, speaker="QwenPartner")
    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == text)
    attrs = agent.s.node(message)["attrs"]
    assert attrs["relation_claim_alias"] == "glim"
    assert attrs["relation_claim_stance"] == "reported_speech"
    assert attrs["relation_claim_alias_link_stance"] == "reported_speech"
    assert attrs["relation_claim_reported_source"] == "we all"
    assert attrs["communication_route"] == "relation_claim_stance_clarification"
    assert "different item" in reply.casefold()
    evidence = [agent.s.node(node)["attrs"]
                for node in agent.s.nodes("DialogueRelationEvidence")]
    assert len(evidence) == 1 and evidence[0]["alias"] == ""
    assert not list(agent.s.nodes("GroundedDialogueRelationMapping"))


def test_figure_out_each_places_alias_is_uncertain_and_uses_note_candidate():
    agent = _boot(scheduler=True, learner=True)
    text = (
        "So for our overnight trip, we should figure out each place's glim — "
        "from what I've got in the notes, Pavo sleeps three guests, which "
        "seems tight for us.")
    reply = agent.converse(text, speaker="QwenPartner")
    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == text)
    attrs = agent.s.node(message)["attrs"]
    assert attrs["relation_claim_alias"] == "glim"
    assert attrs["relation_claim_stance"] == "uncertainty"
    assert attrs["relation_claim_alias_link_stance"] == "uncertainty"
    evidence = [agent.s.node(node)["attrs"]
                for node in agent.s.nodes("DialogueRelationEvidence")]
    assert len(evidence) == 1
    assert (evidence[0]["entity_key"], evidence[0]["quantity"],
            evidence[0]["relation_key"], evidence[0]["alias"]) == (
        "pavo", 3.0, "capacity:guest", "")
    assert "pavo" in reply.casefold() and "another item" in reply.casefold()
    assert attrs["communication_route"] == "relation_claim_stance_clarification"
    assert not list(agent.s.nodes("GroundedDialogueRelationMapping"))


def test_capacity_followup_answers_with_provenance_and_keeps_alias_open():
    agent = _boot(scheduler=True, learner=True)
    agent.converse(
        "So for our overnight trip, we should figure out each place's glim — "
        "from what I've got in the notes, Pavo sleeps three guests, which "
        "seems tight for us.", speaker="QwenPartner")
    text = (
        "Fair enough — nothing's urgent, I just wanted to start somewhere "
        "concrete, so Pavo sleeps three guests, and I'm curious whether that's "
        "enough for the two of us plus gear.")
    reply = agent.converse(text, speaker="QwenPartner")
    assert "pavo" in reply.casefold() and "gear" in reply.casefold()
    assert "glim" in reply.casefold() and "another item" in reply.casefold()
    assert "ERROR:" not in reply
    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == text)
    plan = list(agent.inner.neighbours(
        message, "has_relation_claim_clarification"))[0]
    assert agent.s.node(plan)["attrs"]["clarification_basis"] == (
        "answer_capacity_followup_preserve_unresolved_alias")
    evidence = list(agent.inner.neighbours(plan, "based_on_relation_evidence"))
    assert any(agent.s.node(row)["attrs"].get("entity_key") == "pavo"
               and agent.s.node(row)["attrs"].get("source_message_id")
               == int(message.value) for row in evidence)


def test_ordinary_followup_and_topic_pause_keep_the_learning_context():
    agent = _boot(scheduler=True, learner=True)
    agent.converse(
        'The notes say Kora sleeps four guests, and we all say "glim" for '
        'sleeping capacity.', speaker="QwenPartner")
    followup = "Sure, what were you checking for?"
    followup_reply = agent.converse(followup, speaker="QwenPartner")
    assert "glim" in followup_reply.casefold()
    assert "another item" in followup_reply.casefold()
    followup_message = next(node for node in agent.s.nodes("Message")
                            if agent.s.node(node)["attrs"].get("text") == followup)
    followup_plan = list(agent.inner.neighbours(
        followup_message, "has_relation_claim_clarification"))[0]
    assert agent.s.node(followup_plan)["attrs"]["clarification_basis"] == (
        "followup_to_unresolved_relation_question")
    assert list(agent.inner.neighbours(
        followup_plan, "continues_relation_clarification"))

    ordinary = "Mira's six glims seems roomiest for the trip."
    ordinary_reply = agent.converse(ordinary, speaker="QwenPartner")
    assert "glim" in ordinary_reply.casefold()
    assert "what does it mean" not in ordinary_reply.casefold()
    ordinary_message = next(node for node in agent.s.nodes("Message")
                            if agent.s.node(node)["attrs"].get("text") == ordinary)
    assert agent.s.node(ordinary_message)["attrs"]["relation_context_alias"] == "glim"

    pause = "Let's park the word and use plain numbers for now."
    pause_reply = agent.converse(pause, speaker="QwenPartner")
    assert "leave 'glim' unconfirmed" in pause_reply.casefold()
    assert not list(agent.s.nodes("GroundedDialogueRelationMapping"))


def test_quoted_number_is_not_mistaken_for_a_learnable_alias():
    result = classify_relation_claim(
        'Do you trust the "four" for Kora, or should we double-check?')
    assert result["alias"] == ""


def test_numeric_possessive_modifier_does_not_become_an_alias():
    result = classify_relation_claim(
        "Mira's six glims seems roomiest for the trip.")
    assert result["alias"] == ""


def test_personal_reading_of_alias_is_marked_as_hypothesis():
    result = classify_relation_claim(
        'I\'m reading "glim" as the group\'s shorthand for capacity. '
        "Have you seen it used that way before?")
    assert result["stance"] == "question"
    assert result["alias"] == "glim"
    assert result["alias_link_stance"] == "hypothesis"


def test_semicolon_followup_requests_source_for_unresolved_fact():
    agent = _boot(scheduler=True, learner=True)
    text = (
        '"Correction" just means fixing a mistake in what you said before — '
        "no worries. But going back to Marta, she mentioned the backlog since "
        "the roof leaked; do you know if the archive roof has actually been "
        "repaired yet?")
    reply = agent.converse(text, speaker="Imani")
    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == text)
    attrs = agent.s.node(message)["attrs"]
    interpretation = agent.s.node(
        attrs["communication_interpretation_id"])["attrs"]

    assert reply == (
        "I don't have evidence about whether the archive roof has actually "
        "been repaired yet. Is there a source you'd like me to check?")
    assert attrs["communication_route"] == "ask_back"
    assert interpretation["cognitive_disposition"] == "repair"
    assert interpretation["arbitration_basis"] == (
        "unresolved_turn_compatible_information_request")


def test_source_reply_is_kept_attributed_without_claiming_verification():
    agent = _boot(scheduler=True, learner=True)
    question = (
        "Marta may have the survey; do you know if the archive roof has been "
        "repaired yet?")
    clarification = agent.converse(question, speaker="Imani")
    assert "source" in clarification.casefold()

    report = (
        "According to the city archive survey, the roof was repaired in October.")
    reply = agent.converse(report, speaker="Imani")
    assert "you report" in reply.casefold()
    assert "city archive survey" in reply.casefold()
    assert "not independently verified" in reply.casefold()

    message = next(node for node in agent.s.nodes("Message")
                   if agent.s.node(node)["attrs"].get("text") == report)
    attrs = agent.s.node(message)["attrs"]
    plans = list(agent.inner.neighbours(
        message, "has_relation_claim_clarification"))
    assert attrs["communication_route"] == "proposition_commitment_clarification"
    assert len(plans) == 1
    plan = agent.s.node(plans[0])["attrs"]
    assert plan["clarification_basis"] == (
        "reported_source_claim_preserved_without_independent_verification")
    frames = json.loads(plan["commitment_frames_json"])
    assert frames[0]["source"] == "the city archive survey"
    assert frames[1]["surface"] == "the roof was repaired in October"


@pytest.mark.parametrize("text,stance,link_stance,source", [
    ('"wug" means sleeping capacity.', "assertion", "assertion", ""),
    ('Does "wug" mean sleeping capacity?', "question", "question", ""),
    ('Nobody said "wug" means sleeping capacity.', "denial", "denial", ""),
    ('Maybe "wug" means sleeping capacity.', "uncertainty", "uncertainty", ""),
    ('Suppose "wug" means sleeping capacity.', "hypothesis", "hypothesis", ""),
    ('Correction: "wug" means sleeping capacity.', "correction", "assertion", ""),
    ('The host said "wug" means sleeping capacity.',
     "reported_speech", "reported_speech", "The host"),
])
def test_claim_stance_and_source_are_distinguished(text, stance, link_stance, source):
    result = classify_relation_claim(text)
    assert result["stance"] == stance
    assert result["alias_link_stance"] == link_stance
    assert result["alias"] == "wug"
    assert result["reported_source"] == source


def test_active_clarification_is_scored_separately_from_error():
    agent = _boot(scheduler=True, learner=True)
    texts = (
        'Does "wug" mean sleeping capacity?',
        'Maybe "wug" means sleeping capacity.',
        'Suppose "wug" means sleeping capacity.',
        'The host said "wug" means sleeping capacity.',
    )
    replies = [agent.converse(text, speaker="QwenPartner") for text in texts]
    assert all("ERROR:" not in reply for reply in replies)
    plans = list(agent.s.nodes("DialogueRelationClarificationPlan"))
    assert len(plans) == 4
    assert all(agent.s.node(plan)["attrs"]["clarification_kind"] == "useful_nonanswer"
               for plan in plans)
    messages = {agent.s.node(node)["attrs"].get("text"): agent.s.node(node)["attrs"]
                for node in agent.s.nodes("Message")}
    assert messages['The host said "wug" means sleeping capacity.'][
        "relation_claim_reported_source"] == "The host"
    assert not list(agent.s.nodes("GroundedDialogueRelationMapping"))


def test_resolved_source_correction_supersedes_conflicting_evidence(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _teach(agent, [
        ("Kora's four wug means four guests.", "Teacher"),
        ("Pavo's three wug means three guests.", "Teacher"),
        ("Kora holds six guests; that is its wug.", "QwenPartner"),
    ])
    _idle(agent, epochs=64)
    before = [agent.s.node(node)["attrs"]
              for node in agent.s.nodes("DialogueRelationEvidence")
              if agent.s.node(node)["attrs"].get("entity_key") == "kora"]
    assert {row["status"] for row in before} == {"disputed"}

    correction = (
        "Kora holds four guests; that is its wug. The host checked the booking record "
        "and confirmed the earlier six was a typo.")
    reply = agent.converse(correction, speaker="QwenPartner")
    _idle(agent, epochs=32)
    _idle(agent, epochs=64)
    _idle(agent, epochs=128)
    assert "recorded the correction" in reply.casefold()
    revisions = list(agent.s.nodes("ResolvedDialogueRelationRevision"))
    assert len(revisions) == 1
    revision_attrs = agent.s.node(revisions[0])["attrs"]
    assert revision_attrs["previous_quantity"] == 6.0
    assert revision_attrs["current_quantity"] == 4.0
    assert revision_attrs["reported_verifier"] == "the host"
    evidence = [agent.s.node(node)["attrs"]
                for node in agent.s.nodes("DialogueRelationEvidence")
                if agent.s.node(node)["attrs"].get("entity_key") == "kora"]
    assert any(row.get("revision_status") == "resolved_revision"
               and row["quantity"] == 4.0 for row in evidence)
    assert all(row["status"] == "superseded"
               for row in evidence if row.get("revision_resolution"))

    restored, _, answer = _answer_after_reload(
        agent, tmp_path, [], "What is Kora's wug?")
    assert answer == "4 guests."
    active = [row for row in restored.s.nodes("DialogueRelationEvidence")
              if restored.s.node(row)["attrs"].get("entity_key") == "kora"
              and restored.s.node(row)["attrs"].get("status") == "provisional"]
    active_facts = [row for row in active
                    if restored.s.node(row)["attrs"].get("evidence_kind") == "quantity_fact"]
    assert len(active_facts) == 1
    assert restored.s.node(active_facts[0])["attrs"].get("revision_status") == "resolved_revision"


def test_accumulated_relations_compete_and_withdraw_independently_after_reload(tmp_path):
    agent = _boot(scheduler=True, learner=True)
    _teach(agent, [
        ("Kora's four wug means four guests.", "Teacher"),
        ("Pavo's three wug means three guests.", "Teacher"),
        ("Nira has two doors; that is its dax.", "Teacher"),
        ("Sela has five doors; that is its dax.", "Teacher"),
    ])
    _idle(agent, epochs=64)
    summary = _summary(agent)
    learned = {(row["attrs"]["alias"], row["attrs"]["relation_key"])
               for row in summary["mappings"]}
    assert ("wug", "capacity:guest") in learned
    assert ("dax", "count:door") in learned

    checkpoint = tmp_path / "accumulated.save"
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    facts = ["Zeta has three doors.", "Zeta holds seven guests."]
    for fact in facts:
        restored.converse(fact, speaker="HeldOutEvaluator")
    assert restored.converse("What is Zeta's wug?", speech_act="question",
                             speaker="HeldOutEvaluator") == "7 guests."
    assert restored.converse("What is Zeta's dax?", speech_act="question",
                             speaker="HeldOutEvaluator") == "3 doors."

    withdrawn = WorldAdapter.load(checkpoint)
    wug_mapping = next(node for node in withdrawn.s.nodes("GroundedDialogueRelationMapping")
                       if withdrawn.s.node(node)["attrs"].get("alias") == "wug")
    withdrawn.inner.set_attr(wug_mapping, "status", "withdrawn")
    for fact in facts:
        withdrawn.converse(fact, speaker="HeldOutEvaluator")
    absent = withdrawn.converse("What is Zeta's wug?", speech_act="question",
                                speaker="HeldOutEvaluator")
    retained = withdrawn.converse("What is Zeta's dax?", speech_act="question",
                                  speaker="HeldOutEvaluator")
    assert "7 guests" not in absent
    assert "3 doors" in retained
    restored_again = WorldAdapter.load(checkpoint)
    for fact in reversed(facts):
        restored_again.converse(fact, speaker="HeldOutEvaluator")
    assert restored_again.converse("What is Zeta's wug?", speech_act="question",
                                   speaker="HeldOutEvaluator") == "7 guests."
