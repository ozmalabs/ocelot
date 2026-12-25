from __future__ import annotations

import json
from pathlib import Path

from domains.persistent_conversation import begin_session, release_selected_answer
from scripts.qwen_productive_grammar_experiment import _build_checkpoint
from substrate.world_adapter import WorldAdapter


def _trained(tmp_path: Path):
    path = tmp_path / "trained.save"
    _build_checkpoint("trained", path)
    agent = WorldAdapter.load(path)
    begin_session(agent, "episode-one")
    return agent


def _inbound(agent, text, speaker="Evaluator"):
    return next(node for node in agent.s.nodes("Message")
                if agent.s.node(node)["attrs"].get("text") == text
                and agent.s.node(node)["attrs"].get("from") == "interlocutor")


def test_nested_report_is_queryable_and_questions_do_not_create_claims(tmp_path):
    agent = _trained(tmp_path)
    statement = "Leah said that Tomas doubts the ferry leaves at six."
    agent.converse(statement, speaker="Leah")
    session_props = [p for p in agent.s.nodes("Proposition")
                     if agent.s.node(p)["attrs"].get("session_id") == "episode-one"]
    assert len(session_props) == 3
    assert all(agent.s.node(p)["attrs"].get("epistemic_status")
               == "attributed_not_verified" for p in session_props)

    before = len(session_props)
    who = "Who doubts that departure time?"
    answer = agent.converse(who, speaker="Evaluator")
    assert "Tomas" in answer and "Leah reported" in answer
    assert len([p for p in agent.s.nodes("Proposition")
                if agent.s.node(p)["attrs"].get("session_id") == "episode-one"]) == before

    reporter = "Who reported that?"
    assert "Leah reported" in agent.converse(reporter, speaker="Evaluator")
    agent.converse("The paintbrushes are stored in the shed.", speaker="Evaluator")
    assert "Tomas" in agent.converse(
        "Who doubts that departure time?", speaker="Evaluator")
    assert "don't have an independently established time" in agent.converse(
        "When does the ferry actually leave?", speaker="Evaluator")


def test_nested_denial_returns_the_denied_attitude_not_world_truth(tmp_path):
    agent = _trained(tmp_path)
    statement = "Mara denies that Dev doubts the archive opens at nine."
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    acknowledgment = agent.converse(statement, speaker="Mara")
    assert "Mara denies that Dev doubts that the archive opens at nine" in acknowledgment
    assert "none of these attributed views independently establishes the underlying claim" in acknowledgment
    assert "Mara denies that the archive opens at nine" not in acknowledgment
    # Keep the original public regression as a separate dialogue.
    public_case = tmp_path / "public-case"
    public_case.mkdir()
    agent = _trained(public_case)
    agent.converse("Leah denies that Tomas doubts the ferry leaves at six.",
                   speaker="Leah")
    answer = agent.converse("What does Leah deny?", speaker="Evaluator")
    assert "Tomas doubts that the ferry leaves at six" in answer
    assert "does not independently establish" in answer


def test_selected_language_roles_retain_a_claimed_time_and_report_it_as_unverified(tmp_path):
    agent = _trained(tmp_path)
    statement = "The ferry leaves at six."
    agent.converse(statement, speaker="Neri")
    message = _inbound(agent, statement, "Neri")
    assert agent.s.node(message)["attrs"].get("persistent_proposition_count") == 1
    proposition = agent.inner.neighbours(message, "contributes_persistent_proposition")[0]
    assert agent.s.node(proposition)["attrs"]["commitment_status"] == "uncommitted"
    answer = agent.converse("When does the ferry leave?", speaker="Evaluator")
    assert "Neri said the ferry leaves at six" in answer
    assert "not independently verified" in answer


def test_selected_parse_keeps_a_prepositional_time_scope(tmp_path):
    agent = _trained(tmp_path)
    statement = "Carol moved the mural after the storm."
    agent.converse(statement, speaker="Neri")
    message = _inbound(agent, statement, "Neri")
    proposition = agent.inner.neighbours(
        message, "contributes_persistent_proposition")[0]
    args = {agent.s.node(arg)["attrs"]["role"]:
            agent.s.node(arg)["attrs"]["value"]
            for arg in agent.inner.neighbours(proposition, "has_argument")}
    assert args["subject"] == "Carol"
    assert args["object"] == "mural"
    assert args["time_after"] == "storm"
    assert agent.s.node(proposition)["attrs"]["commitment_status"] == "uncommitted"


def test_two_clauses_keep_distinct_holders_and_times(tmp_path):
    agent = _trained(tmp_path)
    sentence = ("Tomas doubts the ferry leaves at six, but Leah believes it leaves at seven.")
    agent.converse(sentence, speaker="Narrator")
    attitudes = [p for p in agent.s.nodes("Proposition")
                 if agent.s.node(p)["attrs"].get("session_id") == "episode-one"
                 and str(agent.s.node(p)["attrs"].get("predicate", "")).startswith("attitude:")]
    observed = {(agent.s.node(p)["attrs"].get("holder"),
                 agent.s.node(p)["attrs"].get("commitment"),
                 agent.s.node(p)["attrs"].get("coordination")) for p in attitudes}
    assert ("Tomas", "uncertainty", "") in observed
    assert ("Leah", "belief", "but") in observed
    belief = next(p for p in attitudes if agent.s.node(p)["attrs"].get("holder") == "Leah")
    assert "the ferry" in json.dumps(agent.s.node(belief)["attrs"]).casefold()


def test_retained_propositions_survive_graph_reload_without_qwen(tmp_path):
    agent = _trained(tmp_path)
    agent.converse("Leah said that Tomas doubts the ferry leaves at six.", speaker="Leah")
    expected_rules = len(agent.inner.export_rules())
    expected_constructions = len(list(agent.s.nodes(
        "LearnedPropositionCommitmentConstruction")))
    raw = tmp_path / "with-rules.save"
    agent.save(raw)
    blob = json.loads(raw.read_text())
    assert blob.get("rules")
    resumed = WorldAdapter.load(raw)
    assert len(resumed.inner.export_rules()) == expected_rules
    assert len(list(resumed.s.nodes(
        "LearnedPropositionCommitmentConstruction"))) == expected_constructions
    begin_session(resumed, "episode-one")
    query = "Who doubts the ferry departure time?"
    answer = resumed.converse(query, speaker="Evaluator")
    assert answer and "Tomas" in answer and "Leah reported" in answer
    assert "qwen" not in answer.casefold()


def test_new_session_cannot_query_prior_session_claims(tmp_path):
    agent = _trained(tmp_path)
    agent.converse("Leah said that Tomas doubts the ferry leaves at six.", speaker="Leah")
    begin_session(agent, "unrelated")
    query = agent.ingest_turn("Who doubts that departure time?",
                              speech_act="question", speaker="Evaluator")
    assert release_selected_answer(agent, query) is None


def test_selective_attribution_withdrawal_and_restoration(tmp_path):
    agent = _trained(tmp_path)
    agent.converse("Leah said that Tomas doubts the ferry leaves at six.", speaker="Leah")
    session = next(n for n in agent.s.nodes("PersistentConversationSession")
                   if agent.s.node(n)["attrs"].get("session_id") == "episode-one")
    target = next(p for p in agent.inner.neighbours(
        session, "contains_persistent_proposition")
        if agent.s.node(p)["attrs"].get("frame_kind") == "learned_commitment")
    query = agent.ingest_turn("Who doubts that departure time?",
                              speech_act="question", speaker="Evaluator")
    assert "Tomas" in release_selected_answer(agent, query)
    agent.inner.remove_edge(session, "contains_persistent_proposition", target)
    assert release_selected_answer(agent, query) is None
    agent.inner.add_edge_unchecked(session, "contains_persistent_proposition", target)
    assert "Tomas" in release_selected_answer(agent, query)


def test_transcript_alone_does_not_supply_a_persistent_answer(tmp_path):
    agent = _trained(tmp_path)
    from domains.persistent_conversation import begin_session
    begin_session(agent, "transcript-only")
    prior = agent.ingest_turn("Leah said that Tomas doubts the ferry leaves at six.",
                              speaker="Leah")
    # Retain the transcript, but remove the structured propositions and their
    # session links to model the transcript-only control.
    for proposition in list(agent.s.nodes("Proposition")):
        if agent.s.node(proposition)["attrs"].get("session_id") == "transcript-only":
            agent.s.remove_node(proposition)
    query = agent.ingest_turn("Who doubts that departure time?",
                              speech_act="question", speaker="Evaluator")
    assert agent.s.has_node(prior)
    assert release_selected_answer(agent, query) is None


def test_participant_thinks_construction_transfers_after_reload_and_is_withdrawable(tmp_path):
    from domains.dialogue_relation_learning import classify_relation_claim
    from domains.proposition_commitment_constructions import (
        acquire_contrastive_demonstrations, match_learned_commitment,
    )

    agent = _trained(tmp_path)
    demonstrations = [
        {"construction": "PARTICIPANT_THINKS",
         "proposition": "the restaurant has closed",
         "assertion": "The restaurant has closed.",
         "wrapped": "Nadia thinks the restaurant has closed.",
         "commitment": "belief", "source": "Nadia",
         "semantic_effect": {"inner": "attributed", "verified": False}},
        {"construction": "PARTICIPANT_THINKS",
         "proposition": "the grant deadline moved",
         "assertion": "The grant deadline moved.",
         "wrapped": "Omar thinks the grant deadline moved.",
         "commitment": "belief", "source": "Omar",
         "semantic_effect": {"inner": "attributed", "verified": False}},
    ]
    acquired = acquire_contrastive_demonstrations(
        agent, demonstrations, source="Qwen4-35B-A3B",
        source_call_id="persistent-thinks-test")
    assert acquired["retained_forms"] == 1
    construction = next(node for node in agent.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if agent.s.node(node)["attrs"].get("construction_key")
        == "PARTICIPANT_THINKS")
    probe = "Mira thinks the library branch opens in spring."
    matched = match_learned_commitment(agent, probe)
    assert matched and matched["commitment"] == "belief"
    assert matched["matched_subject"] == "Mira"
    assert classify_relation_claim(probe, agent=agent)["stance"] == "belief"
    negated_probe = "Mira does not think the library branch opens in spring."
    negated_match = match_learned_commitment(agent, negated_probe)
    assert negated_match and negated_match["commitment"] == "belief"
    assert negated_match["matched_subject"] == "Mira"
    assert negated_match["matched_polarity"] == "negated"
    negated_classification = classify_relation_claim(negated_probe, agent=agent)
    assert negated_classification["stance"] == "negated_attitude"
    assert negated_classification["construction_id"] == "PARTICIPANT_THINKS"

    saved = tmp_path / "thinks.save"
    agent.save(saved)
    resumed = WorldAdapter.load(saved)
    begin_session(resumed, "transfer")
    resumed.converse(probe, speaker="Narrator")
    resumed.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    resumed.save(saved)
    resumed = WorldAdapter.load(saved)
    begin_session(resumed, "transfer")
    before_questions = len([p for p in resumed.s.nodes("Proposition")
                           if resumed.s.node(p)["attrs"].get("session_id") == "transfer"])
    holder_answer = resumed.converse(
        "Who thinks the library branch opens in spring?", speaker="Evaluator")
    assert "Mira" in holder_answer
    query = "What does Mira think?"
    answer = resumed.converse(query, speaker="Evaluator")
    assert "library branch opens in spring" in answer.casefold()
    assert "Mira believing that the library branch opens in spring" in answer
    assert "attributed view" in answer
    assert "not independent confirmation" in answer
    after_questions = len([p for p in resumed.s.nodes("Proposition")
                          if resumed.s.node(p)["attrs"].get("session_id") == "transfer"])
    assert after_questions == before_questions

    # Revisit the actual failed station utterance with its ordinary embedding
    # phrase and unrelated prior turns. The learned form should expose the
    # attributed claim while still asking which earlier statement "Actually"
    # is intended to revise.
    station = ("Actually, my partner Jordan thinks we shouldn't bother with the "
               "stairs at all since they're too steep for anyone with mobility "
               "issues — says we should just wait until Marcus confirms the lift "
               "is actually working before heading out.")
    begin_session(resumed, "station_retest")
    station_reply = resumed.converse(station, speaker="Qwen-station_accessibility")
    assert "Jordan believes" in station_reply
    assert "not independent confirmation" in station_reply
    assert "Which earlier claim should I revise?" in station_reply
    station_message = _inbound(resumed, station, "Qwen-station_accessibility")
    station_props = resumed.inner.neighbours(
        station_message, "contributes_persistent_proposition")
    assert any(resumed.s.node(p)["attrs"].get("holder") == "Jordan"
               and resumed.s.node(p)["attrs"].get("predicate") == "attitude:belief"
               for p in station_props)
    resumed.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    embedded_saved = tmp_path / "embedded-retest.save"
    resumed.save(embedded_saved)
    resumed = WorldAdapter.load(embedded_saved)
    begin_session(resumed, "station_retest")
    what_jordan = resumed.converse("What does Jordan think?", speaker="Evaluator")
    assert "stairs" in what_jordan.casefold()
    assert "not independent confirmation" in what_jordan

    resumed_construction = next(node for node in resumed.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if resumed.s.node(node)["attrs"].get("construction_key")
        == "PARTICIPANT_THINKS")
    resumed.s.set_attr(resumed_construction, "status", "withdrawn")
    assert match_learned_commitment(resumed, probe) is None
    resumed.s.set_attr(resumed_construction, "status", "retained")
    assert match_learned_commitment(resumed, probe)


def test_subject_inherited_report_is_separate_and_survives_reload(tmp_path):
    """Fixture-only graph lesson: this verifies machinery, not Qwen acquisition."""
    from domains.proposition_commitment_constructions import (
        acquire_contrastive_demonstrations, match_learned_commitment,
    )

    agent = _trained(tmp_path)
    think_examples = [
        {"construction": "PARTICIPANT_THINKS", "proposition": "the gate is closed",
         "assertion": "The gate is closed.", "wrapped": "Nadia thinks the gate is closed.",
         "commitment": "belief", "source": "Nadia"},
        {"construction": "PARTICIPANT_THINKS", "proposition": "the bridge is open",
         "assertion": "The bridge is open.", "wrapped": "Omar thinks the bridge is open.",
         "commitment": "belief", "source": "Omar"},
    ]
    acquire_contrastive_demonstrations(agent, think_examples, source="test_fixture")
    report_examples = [
        {"construction": "SUBJECT_INHERITED_REPORT", "proposition": "the ranger changed the route",
         "assertion": "the ranger changed the route", "wrapped": "says the ranger changed the route",
         "commitment": "reported_speech", "source": "Asha",
         "source_binding": "inherit_previous_clause_subject",
         "semantic_effect": {"scope_operation": "reported_speech",
                             "source_binding": "inherit_previous_clause_subject"}},
        {"construction": "SUBJECT_INHERITED_REPORT", "proposition": "the west gate opens at dawn",
         "assertion": "the west gate opens at dawn", "wrapped": "says the west gate opens at dawn",
         "commitment": "reported_speech", "source": "Ravi",
         "source_binding": "inherit_previous_clause_subject",
         "semantic_effect": {"scope_operation": "reported_speech",
                             "source_binding": "inherit_previous_clause_subject"}},
    ]
    acquired = acquire_contrastive_demonstrations(
        agent, report_examples, source="test_fixture", source_call_id="fixture-only")
    assert acquired["retained_forms"] == 1
    probe_clause = "says we should wait for the ranger"
    assert match_learned_commitment(
        agent, probe_clause, inherited_reporter="Mira")["commitment"] == "reported_speech"

    begin_session(agent, "report-transfer")
    statement = "Mira thinks the tunnel is safe — says we should wait for the ranger."
    agent.converse(statement, speaker="Narrator")
    message = _inbound(agent, statement, "Narrator")
    props = agent.inner.neighbours(message, "contributes_persistent_proposition")
    reports = [p for p in props if agent.s.node(p)["attrs"].get("predicate")
               == "reported_speech"]
    attitudes = [p for p in props if agent.s.node(p)["attrs"].get("predicate")
                 == "attitude:belief"]
    assert len(reports) == len(attitudes) == 1
    assert agent.s.node(reports[0])["attrs"].get("holder") == "Mira"
    assert agent.s.node(reports[0])["attrs"].get("source_binding") == \
        "inherit_previous_clause_subject"
    report_content = agent.inner.neighbours(reports[0], "reports_content")[0]
    attitude_content = agent.inner.neighbours(attitudes[0], "attitude_content")[0]
    assert "wait for the ranger" in agent.s.node(report_content)["attrs"]["content_surface"]
    assert "tunnel is safe" in agent.s.node(attitude_content)["attrs"]["content_surface"]
    assert "says we should wait" not in agent.s.node(attitude_content)["attrs"]["content_surface"]
    assert all(agent.s.node(p)["attrs"].get("epistemic_status")
               == "attributed_not_verified" for p in props
               if agent.s.node(p)["attrs"].get("predicate") in {
                   "reported_speech", "attitude:belief"})

    saved = tmp_path / "inherited-report.save"
    agent.save(saved)
    resumed = WorldAdapter.load(saved)
    begin_session(resumed, "report-transfer")
    answer = resumed.converse("Who reported that?", speaker="Evaluator")
    assert "most likely keeps Mira" in answer
    assert "can't rule out" in answer
    assert "not independently verified" in answer

    construction = next(n for n in resumed.s.nodes(
        "LearnedPropositionCommitmentConstruction")
        if resumed.s.node(n)["attrs"].get("construction_key")
        == "SUBJECT_INHERITED_REPORT")
    resumed.s.set_attr(construction, "status", "withdrawn")
    assert match_learned_commitment(
        resumed, probe_clause, inherited_reporter="Mira") is None
    resumed.s.set_attr(construction, "status", "retained")
    assert match_learned_commitment(
        resumed, probe_clause, inherited_reporter="Mira") is not None


def test_unique_same_speaker_quoted_repair_survives_reload_and_is_queryable(tmp_path):
    agent = _trained(tmp_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "quoted-repair")
    earlier = "Sure, we'll figure out the stairs together."
    correction = ("You're right, I should clarify — when I said "
                 "\"we'll figure out the stairs together,\" I was speaking loosely, "
                 "and I agree we shouldn't count on stairs as a backup. Let's just "
                 "wait for Marcus to confirm the lift.")
    agent.converse(earlier, speaker="Qwen")
    reply = agent.converse(correction, speaker="Qwen")
    assert "linked your correction" in reply
    correction_node = next(n for n in agent.s.nodes("PropositionCommitmentCorrection")
                          if agent.s.node(n)["attrs"].get("session_id") == "quoted-repair")
    attrs = agent.s.node(correction_node)["attrs"]
    assert attrs["correction_alignment"] == "unique_same_speaker_quoted_antecedent"
    assert attrs["prior_evidence_retained"] is True
    target = next(n for n in agent.s.nodes("Message")
                  if int(n.value) == attrs["target_message_id"])
    assert agent.s.node(target)["attrs"].get(
        "proposition_commitment_revision_status") == "superseded_but_retained"
    expected_rules = len(agent.inner.export_rules())
    saved = tmp_path / "quoted-repair.save"
    agent.save(saved)

    resumed = WorldAdapter.load(saved)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    assert len(resumed.inner.export_rules()) == expected_rules
    begin_session(resumed, "quoted-repair")
    current = resumed.converse(
        "What did I revise about the stairs plan?", speaker="Evaluator")
    historical = resumed.converse(
        "What did I say before?", speaker="Evaluator")
    assert "we'll figure out the stairs together" in current
    assert "shouldn't count on stairs as a backup" in current
    assert "not independent verification" in current
    assert "we'll figure out the stairs together" in historical


def test_quoted_repair_rejects_other_speaker_and_ambiguous_repeated_quote(tmp_path):
    from domains.dialogue_relation_learning import observe_turn

    agent = _trained(tmp_path)
    begin_session(agent, "repair-controls")
    phrase = "we'll figure out the stairs together"
    first = f"We'll figure out the stairs together; that's our plan: {phrase}."
    duplicate = f"We'll figure out the stairs together; repeat plan: {phrase}."
    correction = (f'I should clarify — when I said "{phrase}," I meant '
                  'we should wait for the lift.')
    agent.converse(first, speaker="Qwen")
    # A different speaker cannot revise the first speaker's statement.
    agent.converse(correction, speaker="Jordan")
    assert not [n for n in agent.s.nodes("PropositionCommitmentCorrection")
                if agent.s.node(n)["attrs"].get("session_id") == "repair-controls"]
    # The same speaker's repeated quoted wording no longer identifies one turn.
    agent.converse(duplicate, speaker="Qwen")
    agent.converse(correction, speaker="Qwen")
    assert not [n for n in agent.s.nodes("PropositionCommitmentCorrection")
                if agent.s.node(n)["attrs"].get("session_id") == "repair-controls"]


def test_semantic_wh_roles_retrieve_or_withhold_after_reload(tmp_path):
    source_text = "Leah said that Tomas doubts the ferry leaves at six."
    queries = {
        "Who is the source of this report?": "Leah is the source",
        "Which person is doubtful about the ferry's departure time?": "Tomas",
        "What is the departure claim Tomas questions?": "six",
        "Do Leah and Tomas agree about the ferry?": "can't infer agreement",
        "Should we schedule around a six o'clock departure?": "not established",
    }
    agent = _trained(tmp_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "semantic-query-transfer")
    agent.converse(source_text, speaker="Leah")
    agent.converse("The paintbrushes are in the shed.", speaker="Neighbor")
    expected_rules = len(agent.inner.export_rules())
    saved = tmp_path / "semantic-query-transfer.save"
    agent.save(saved)
    resumed = WorldAdapter.load(saved)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    assert len(resumed.inner.export_rules()) == expected_rules
    begin_session(resumed, "semantic-query-transfer")
    answers = {query: resumed.converse(query, speaker="IndependentEvaluator")
               for query in queries}
    for query, expected in queries.items():
        assert expected.casefold() in answers[query].casefold(), (query, answers[query])
    assert "not independently verified" in answers[
        "Who is the source of this report?"].casefold() or \
        "does not establish" in answers["Who is the source of this report?"].casefold()
    assert "not independent confirmation" in answers[
        "Which person is doubtful about the ferry's departure time?"].casefold()
    assert "not established" in answers[
        "Should we schedule around a six o'clock departure?"].casefold()


def test_semantic_holder_query_does_not_choose_between_two_matching_people(tmp_path):
    agent = _trained(tmp_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "ambiguous-semantic-holder")
    agent.converse(
        "Tomas doubts the ferry leaves at six, and Mira doubts the ferry leaves at six.",
        speaker="ScenarioSource")
    answer = agent.converse(
        "Which person is doubtful about the ferry's departure time?",
        speaker="IndependentEvaluator")
    assert not answer.startswith("ERROR:")
    assert "Tomas" not in answer and "Mira" not in answer


def test_ambiguous_pronoun_clarification_resolves_after_topic_switch_and_reload(tmp_path):
    agent = _trained(tmp_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, "topic-return-clarification")
    agent.converse("Leah said that Tomas doubts the ferry leaves at six.",
                   speaker="Narrator")
    agent.converse("Mira said that Eli doubts the ferry leaves at six.",
                   speaker="Narrator")
    agent.converse("The paintbrushes are drying in the shed.", speaker="Neighbor")
    query = "What does he doubt about the ferry?"
    clarification = agent.converse(query, speaker="IndependentEvaluator")
    assert "Tomas" in clarification and "Eli" in clarification
    assert "Who did you mean" in clarification
    query_message = _inbound(agent, query, "IndependentEvaluator")
    plan_id = agent.s.node(query_message)["attrs"][
        "persistent_conversation_answer_plan_id"]
    clarification_plan = next(c for c in agent.s.nodes(
        "PersistentConversationClarification")
        if agent.s.node(c)["attrs"].get("source_message_id") == int(query_message.value))
    assert agent.s.node(clarification_plan)["attrs"]["status"] == "pending"

    agent.converse("The bus connection is nearby.", speaker="IndependentEvaluator")
    save = tmp_path / "clarification-roundtrip.save"
    agent.save(save)
    resumed = WorldAdapter.load(save)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    begin_session(resumed, "topic-return-clarification")
    assert agent.s.node(query_message)["attrs"][
        "persistent_conversation_answer_plan_id"] == plan_id
    response = resumed.converse("I mean Tomas.", speaker="IndependentEvaluator")
    assert "Tomas" in response and "ferry leaves at six" in response
    assert "as Leah reported" in response
    assert "not independent confirmation" in response
    resolved = next(c for c in resumed.s.nodes(
        "PersistentConversationClarification")
        if resumed.s.node(c)["attrs"].get("source_message_id")
        == int(query_message.value))
    assert resumed.s.node(resolved)["attrs"]["status"] == "resolved"
    assert resumed.s.node(resolved)["attrs"]["resolved_holder"] == "Tomas"
