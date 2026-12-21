"""A correction updates one account, without changing a second source's claim."""
import pytest

from test_situation_conversation_migrated import _agent, _say
from substrate.world_adapter import WorldAdapter


def _locations(agent):
    claims = (agent.s.node(n)['attrs'] for n in agent.s.nodes('Proposition'))
    return sorted((c['source_key'], c['value_key'], c['revision_status'])
                  for c in claims if c.get('situation_claim') == 1
                  and c.get('subject_key') == 'parcel')


@pytest.mark.parametrize('revision', [
    'Nora now says the parcel is in the attic instead.',
    'Correction: Nora says the parcel is in the attic, not the cellar.',
], ids=['implicit-replacement', 'explicit-contrast'])
def test_revise_one_location_preserving_prior_and_other_account(revision):
    agent = _agent()
    try:
        _say(agent, 'Nora says the parcel is in the cellar.')
        _say(agent, 'Omar says the parcel is in the kitchen.')
        assert _locations(agent) == [('nora', 'cellar', 'current'),
                                     ('omar', 'kitchen', 'current')]
        _say(agent, revision)
        assert _locations(agent) == [('nora', 'attic', 'current'),
                                     ('nora', 'cellar', 'superseded_but_retained'),
                                     ('omar', 'kitchen', 'current')]
    finally:
        agent.close()


@pytest.mark.parametrize('subject', ['silver key', 'key'])
def test_revision_preserves_distinct_objects_with_a_shared_head(subject):
    agent = _agent()
    try:
        _say(agent, 'Nora says the brass key is in the cellar.')
        _say(agent, 'Nora says the silver key is in the kitchen.')
        _say(agent, f'Nora now says the {subject} is in the attic instead.')
        prior = {c['subject_key']: c['revision_status']
                 for n in agent.s.nodes('Proposition')
                 for c in [agent.s.node(n)['attrs']]
                 if c.get('value_key') in ('cellar', 'kitchen')}
        assert prior == {'brass key': 'current', 'silver key': (
            'superseded_but_retained' if subject == 'silver key' else 'current')}
    finally:
        agent.close()


def test_interrupted_account_preserves_sources_and_history_on_reload(tmp_path):
    checkpoint = tmp_path / 'accounts.save'
    agent = _agent()
    try:
        for text in ('Nora says the parcel is in the cellar.',
                     'Omar says the parcel is in the kitchen.',
                     'Nora now says the parcel is in the attic instead.',
                     'The curtains were washed yesterday.'):
            _say(agent, text)
        agent.save(str(checkpoint))
    finally:
        agent.close()

    resumed = WorldAdapter.load(str(checkpoint))
    try:
        places = {'cellar', 'kitchen', 'attic'}
        for question, source, location in (
            ('Where does Nora say the parcel is?', 'Nora', 'attic'),
            ('What does Omar say about the parcel?', 'Omar', 'kitchen'),
            ('Where did Nora originally say the parcel was?', 'Nora', 'cellar'),
        ):
            _, reply = _say(resumed, question)
            assert reply and source in reply
            assert {p for p in places if p in reply.casefold()} == {location}
    finally:
        resumed.close()


def test_topic_return_source_switch_and_unrevised_original():
    agent = _agent()
    try:
        for text in ('Nora says the parcel is in the cellar.',
                     'Omar says the parcel is in the kitchen.',
                     'Omar says the suitcase is in the hallway.',
                     'Omar now says the parcel is in the attic instead.',
                     'The curtains were washed yesterday.'):
            _say(agent, text)
        _, current = _say(agent, 'Back to the parcel. Where does Nora say it is now?')
        _, switched = _say(agent, 'And what does Omar say?')
        _, original = _say(agent, 'Where did Nora originally say the parcel was?')
        assert 'Nora' in current and 'cellar' in current
        assert 'Omar' in switched and 'attic' in switched
        assert 'hallway' not in switched and 'kitchen' not in switched
        assert 'Nora' in original and 'cellar' in original
        _say(agent, 'The paint dried yesterday.')
        _, resumed = _say(agent, 'And what does Omar say?')
        assert 'attic' in resumed and 'hallway' not in resumed and 'kitchen' not in resumed
    finally:
        agent.close()


def test_contrast_tracks_revision_and_does_not_invent_a_winner():
    agent = _agent()
    try:
        _say(agent, 'Nora says the parcel is in the cellar.')
        _say(agent, 'Omar says the parcel is in the kitchen.')
        _say(agent, 'Nora now says the parcel is in the attic instead.')
        _, other = _say(agent, 'Explain the disagreement about the weather.')
        assert 'parcel' not in (other or '')
        _, reply = _say(agent, 'Describe the disagreement.')
        assert 'Omar says the parcel is in the kitchen' in reply
        assert 'Nora first said the parcel was in the cellar' in reply
        assert 'now says the parcel is in the attic' in reply
        assert "can't tell" in reply
        _say(agent, 'Omar now says the parcel is in the attic instead.')
        _, agreed = _say(agent, 'Describe the disagreement.')
        assert 'kitchen' not in (agreed or '')
    finally:
        agent.close()


@pytest.mark.parametrize('claim,question', [
    ('the voyage lasts {} hours', 'How long does the voyage actually last?'),
    ('the fare is {} pounds', 'What is the fare?'),
])
def test_competing_measurements_are_reports_not_verified_facts(claim, question):
    agent = _agent()
    try:
        _say(agent, 'Ida says ' + claim.format('six') + '.')
        _say(agent, 'Ben says ' + claim.format('seven') + '.')
        _say(agent, 'Ida now says ' + claim.format('five') + ' instead.')
        _, fact = _say(agent, question)
        assert "can't verify" in fact and 'five' in fact and 'seven' in fact
        assert 'six' not in fact
        _, explanation = _say(agent, 'Explain the discrepancy.')
        assert 'Ida first said' in explanation and 'Ben says' in explanation
        assert all(v in explanation for v in ('five', 'six', 'seven'))
    finally:
        agent.close()


def test_distinct_properties_are_not_competing_reports():
    agent = _agent()
    try:
        _say(agent, 'Ida says the voyage lasts six hours.')
        _say(agent, 'Ben says the voyage costs seven pounds.')
        _, answer = _say(agent, 'Describe the disagreement.')
        assert not answer or ('six' not in answer and 'seven' not in answer)
    finally:
        agent.close()


def test_retrieval_preserves_qualified_subject_and_rejects_absent_objects():
    agent = _agent()
    try:
        _say(agent, 'Nora says the brass key is in the cellar.')
        _say(agent, 'Nora says the silver key is in the kitchen.')
        _say(agent, 'Nora now says the silver key is in the attic instead.')
        for question, expected in (
            ('Where does Nora say the brass key is?', {'cellar'}),
            ('Where is the silver key?', {'attic'}),
            ('Where does Nora say the gold key is?', set()),
            ('Where is the bicycle?', set()),
        ):
            _, reply = _say(agent, question)
            assert reply and {p for p in ('cellar', 'attic', 'kitchen') if p in reply} == expected
            if 'gold key' in question:
                assert reply == 'I have no matching report from Nora for the gold key.'
            elif not expected:
                assert "don't know" in reply
    finally:
        agent.close()


def test_price_question_binds_source_item_and_property():
    agent = _agent()
    try:
        _say(agent, 'Elena reports that the ferry ticket costs nine euros.')
        _say(agent, 'Ravi says the ferry ticket costs ten euros.')
        _say(agent, 'Elena says the ferry ticket lasts two days.')
        _, reply = _say(agent, 'What price does Elena give for the ferry ticket?')
        assert 'Elena' in reply and 'nine euros' in reply
        assert 'ten euros' not in reply and 'two days' not in reply
        _, missing = _say(agent, 'What price does Elena give for the bus ticket?')
        assert "don't know" in missing and 'nine' not in missing
    finally:
        agent.close()


@pytest.mark.parametrize('name,place,other', [('Alice', 'pantry', 'shed'), ('Grace', 'shed', 'pantry')])
def test_clarification_binds_reporter_only_in_requesting_session(name, place, other):
    agent = _agent()
    try:
        _say(agent, 'Alice says the toolbox is in the pantry.', session_id='a')
        _say(agent, 'Grace says the toolbox is in the shed.', session_id='a')
        _, ask = _say(agent, 'Where does she say the toolbox is?', session_id='a')
        assert all(x in ask for x in ('Alice', 'Grace', '?'))
        assert place not in ask and other not in ask
        for text in ('The sky is clear.', 'The sky is clear.', 'The sky is clear.', name + '.'):
            _, foreign = _say(agent, text, session_id='b')
            assert not any(x in (foreign or '') for x in ('toolbox', 'pantry', 'shed'))
        _, reply = _say(agent, name + '.', session_id='a')
        assert name in reply and place in reply and other not in reply
    finally:
        agent.close()


@pytest.mark.parametrize('choice,place', [('I meant Grace.', 'shed'), ('Alice, please.', 'pantry')])
def test_clarification_requires_positive_single_choice(choice, place):
    agent = _agent()
    try:
        _say(agent, 'Alice says the toolbox is in the pantry.')
        _say(agent, 'Grace says the toolbox is in the shed.')
        _, ask = _say(agent, 'Where does she say the toolbox is?')
        assert 'Alice' in ask and 'Grace' in ask
        pending, = agent.s.nodes('SituationClarification')
        for text in ('Alice or Grace?', 'Grace?', 'I did not mean Grace.', 'Alice left.'):
            _, reply = _say(agent, text)
            assert agent.s.node(pending)['attrs']['status'] == 'pending'
            assert not any(x in (reply or '') for x in ('pantry', 'shed'))
        _, answer = _say(agent, choice)
        assert answer and place in answer
        assert agent.s.node(pending)['attrs']['status'] == 'resolved'
    finally:
        agent.close()


@pytest.mark.parametrize('first, correction, text, expected, stale_value', [
    ('Mira says the wool coat is in the closet.',
     'Mira now says the rain coat is in the garage instead.',
     'Where does Mira say the wool coat is?', 'closet', 'garage'),
    ('Maya says the ceremony is in the chapel.',
     'Maya now says the ceremony is in the courtyard instead.',
     'Where did Maya originally say the ceremony was?', 'chapel', 'courtyard'),
    ('Maya says the ceremony is at 10:30.',
     'Maya now says the ceremony is at 12:30 instead.',
     'What time did Maya originally say the ceremony was?', '10:30', '12:30'),
])
def test_prior_notice_lookup_yields_to_exact_attributed_answer(first, correction, text, expected, stale_value):
    from domains import situation_conversation
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('conversation_reply'), agent.agent)
        _say(agent, first)
        prior, _ = _say(agent, correction)
        mid = agent.s.add_node('Message', {'from': 'interlocutor', 'text': text,
                                           'speech_act': 'question'})
        agent.inner.add_edge_unchecked(agent.agent, 'received', mid)
        agent.inner.add_edge_unchecked(mid, 'follows_turn', prior)
        situation_conversation.observe_turn(agent, mid, text, None)
        agent.inner.run_rules()
        assert not list(agent.inner.neighbours(mid, 'has_conversation_task_plan'))
        stale, = agent.inner.neighbours(mid, 'superseded_conversation_task_plan')
        assert stale_value in agent.s.node(stale)['attrs']['reply']
        reply = agent.release_graph_selected_response(mid)
        assert expected in reply and stale_value not in reply
    finally:
        agent.close()


@pytest.mark.parametrize('place,compatible', [('attic', True), ('cupboard', False)])
def test_negation_changes_report_compatibility(place, compatible):
    agent = _agent()
    try:
        _say(agent, 'Rosa says the violin is not in the cupboard.')
        _say(agent, f'Evan says the violin is in the {place}.')
        _, answer = _say(agent, 'What does Rosa say about the violin?')
        assert 'is not in the cupboard' in answer
        _, fact = _say(agent, 'Where is the violin actually?')
        assert "can't verify" in fact and ('reports differ' in fact) != compatible
        _, summary = _say(agent, 'Explain the disagreement.')
        assert 'Rosa says the violin is not in the cupboard' in summary
        assert f'Evan says the violin is in the {place}' in summary
        assert ('Both could be true' in summary) == compatible
    finally:
        agent.close()


@pytest.mark.parametrize('destination', ['cellar', 'attic'])
def test_denial_revises_only_the_excluded_location(destination):
    agent = _agent()
    try:
        _say(agent, 'Nora says the parcel is in the cellar.')
        _say(agent, 'Omar says the parcel is in the cellar.')
        _say(agent, f'Nora now says the parcel is not in the {destination}.')
        _, current = _say(agent, 'Where does Nora say the parcel is?')
        assert f'is not in the {destination}' in current
        assert ('is in the cellar' in current) == (destination != 'cellar')
        _, prior = _say(agent, 'Where did Nora originally say the parcel was?')
        assert 'cellar' in prior and 'not in' not in prior
        _, other = _say(agent, 'Where does Omar say the parcel is?')
        assert 'is in the cellar' in other and 'not in' not in other
    finally:
        agent.close()


@pytest.mark.parametrize('inner', ['was', 'was not'])
def test_denied_speech_is_not_an_attributed_claim(inner):
    agent = _agent()
    try:
        _say(agent, f'Nora did not say the parcel {inner} in the cellar.')
        _, reply = _say(agent, 'What did Nora say about the parcel?')
        assert "don't know" in reply and 'cellar' not in reply
        assert not list(agent.inner.neighbours(agent.agent, 'situation_claim'))
        _say(agent, 'Nora said the parcel was not in the cellar.')
        _, reply = _say(agent, 'What did Nora say about the parcel?')
        assert 'Nora' in reply and 'was not in the cellar' in reply
    finally:
        agent.close()


@pytest.mark.parametrize('destination', ['office', 'kitchen'])
def test_later_move_revises_only_incompatible_facts_about_one_object(destination):
    agent = _agent()
    try:
        _say(agent, 'Iris says the notebook is in the library.')
        _say(agent, 'Iris now says the notebook is not in the kitchen.')
        _say(agent, f'Iris now says the notebook is in the {destination} instead.')
        _, current = _say(agent, 'What does Iris say about the notebook?')
        assert f'is in the {destination}' in current and 'library' not in current
        assert ('not in the kitchen' in current) == (destination != 'kitchen')
        _, original = _say(agent, 'Where did Iris originally say the notebook was?')
        assert 'library' in original and 'kitchen' not in original
    finally:
        agent.close()


def test_correction_with_instructions_keeps_fact_without_releasing_partial_answer():
    agent = _agent()
    try:
        _say(agent, 'Nora brought six red boxes.')
        _, reply = _say(agent, 'Correction: Nora brought four red boxes, not six. '
                               'Recalculate the total. List the results.')
        assert reply is None
        claims = [agent.s.node(n)['attrs'] for n in agent.inner.neighbours(
            agent.agent, 'situation_claim')]
        assert {(c['value_key'], c['revision_status']) for c in claims} == {
            ('six red boxes', 'superseded_but_retained'), ('four red boxes', 'current')}
    finally:
        agent.close()


@pytest.mark.parametrize('selections,expected', [
    (('ivy', 'kim'), 'Tuesday'), (('kim', 'ivy'), 'Sunday'),
    (('ivy', 'ivy'), None), (('ivy',), None), ((), None)])
def test_choice_requires_consistent_position_across_reversed_examples(selections, expected):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'), agent.agent)
        for (first, second), selected in zip([('ivy', 'kim'), ('kim', 'ivy')], selections):
            event = agent.s.add_node('ChoiceFeedback', dict(first=first, second=second,
                                     selected=selected, phrase='the dax'))
            agent.inner.add_edge(agent.agent, 'choice_feedback', event)
        agent.inner.run_rules()
        _say(agent, 'Laura says the exhibition opens on Tuesday.')
        _say(agent, 'Emma says the exhibition opens on Sunday.')
        _, ask = _say(agent, 'When does she say the exhibition opens?')
        assert 'Laura or Emma' in ask
        _, reply = _say(agent, 'The dax.')
        if expected:
            assert expected in reply and not ('Tuesday' in reply and 'Sunday' in reply)
        else:
            assert 'Laura or Emma?' in reply and 'Tuesday' not in reply and 'Sunday' not in reply
    finally:
        agent.close()


@pytest.mark.parametrize('selection,expected', [('Olivia.', 'chapel'), ('The camera.', 'David'),
                                                ('Never mind.', 'leave the earlier choice')])
def test_named_retry_disambiguates_displaced_item_and_resolved_speaker(selection, expected):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'), agent.agent)
        for first, second in [('ivy', 'kim'), ('kim', 'ivy')]:
            event = agent.s.add_node('ChoiceFeedback', dict(first=first, second=second,
                                     selected=first, phrase='the dax'))
            agent.inner.add_edge(agent.agent, 'choice_feedback', event)
        agent.inner.run_rules()
        for statement in ('Olivia says Julia lent the violin to Sam.',
                          'Rachel says Anna lent the camera to David.',
                          'Helen says Grace lent the compass to Peter.'):
            _say(agent, statement)
        _say(agent, 'Who borrowed it from Julia?')
        assert 'camera or the compass' in _say(agent, 'What about the other one?')[1]
        _say(agent, 'Emma says the concert is in the hall.')
        _say(agent, 'Olivia says the concert is in the chapel.')
        assert 'Olivia or Emma' in _say(agent, 'Where does she say the concert is?')[1]
        assert 'hall' in _say(agent, 'Emma.')[1]
        assert 'different pair?' in _say(agent, 'The dax.')[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert 'David' not in (_say(agent, '“The camera.”')[1] or '')
        assert expected in _say(agent, selection)[1]
        if selection == 'Olivia.':
            _say(agent, 'The rain stopped yesterday.')
            assert 'chapel' in _say(agent, 'Where does she say the concert is?')[1]
            _say(agent, 'Laura says the concert is in the park.')
            assert 'Do you mean' in _say(agent, 'Where does she say the concert is?')[1]
        assert 'David' not in (_say(agent, 'The camera.')[1] or '')
        assert 'hall' in _say(agent, 'Where does Emma say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('speaker,day,other', [('Emma', 'Tuesday', 'Friday'), ('Olivia', 'Friday', 'Tuesday')])
@pytest.mark.parametrize('topic', ['the concert', 'it'])
def test_named_reporter_carries_to_other_property_after_aside(speaker, day, other, topic):
    agent = _agent()
    try:
        for statement in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the chapel.',
                          'Emma says the concert is on Tuesday.', 'Olivia says the concert is on Friday.'):
            _say(agent, statement)
        assert 'Emma or Olivia' in _say(agent, 'Where does she say the concert is?')[1]
        assert speaker in _say(agent, speaker + '.')[1]
        _say(agent, 'The clouds cleared yesterday.')
        reply = _say(agent, f'When does she say {topic} is?')[1]
        assert speaker in reply and day in reply and other not in reply
        _say(agent, 'Laura says the concert is on Saturday.')
        assert 'Do you mean' in _say(agent, 'When does she say the concert is?')[1]
    finally:
        agent.close()


def test_missing_report_property_names_the_gap_without_taking_another_source_time():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall.')
        _say(agent, 'Olivia says the concert is in the chapel.')
        _say(agent, 'Emma says the concert is on Tuesday.')
        _say(agent, 'Where does she say the concert is?')
        _say(agent, 'Olivia.')
        missing = _say(agent, 'When does she say it is?')[1]
        assert "time from Olivia's account" in missing and 'chapel' in missing
        assert 'Tuesday' not in missing and 'hall' not in missing
        assert 'Tuesday' in _say(agent, 'When does Emma say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('competing', [False, True])
def test_report_gap_supply_binds_source_and_event_together(competing):
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the chapel.',
                     'Emma says the concert is on Tuesday.', 'Where does she say the concert is?', 'Olivia.'):
            _say(agent, text)
        assert "time from Olivia's account" in _say(agent, 'When does she say it is?')[1]
        _say(agent, 'Laura says the concert is in the park.' if competing else 'The clouds cleared yesterday.')
        reply = _say(agent, 'She says it is on Friday.')[1]
        if competing:
            assert 'Which speaker and event' in reply
        else:
            assert 'Olivia' in reply and 'concert' in reply and 'Friday' in reply
        assert ('Friday' in _say(agent, 'When does Olivia say the concert is?')[1]) == (not competing)
        assert 'Tuesday' in _say(agent, 'When does Emma say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('selection', ['Olivia, the concert.', 'Emma, the concert.', 'Never mind.'])
def test_schedule_selection_binds_only_missing_slot_and_preserves_other_accounts(selection):
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall.')
        _say(agent, 'Emma says the concert is on Tuesday.')
        _say(agent, 'Olivia says the concert is in the chapel.')
        assert 'Which speaker and event' in _say(agent, 'She says it is on Friday.')[1]
        _say(agent, 'The rain stopped yesterday.')
        _say(agent, '“Olivia, the concert.”')
        reply = _say(agent, selection)[1]
        if selection.startswith('Olivia'):
            assert 'Olivia' in reply and 'concert' in reply and 'Friday' in reply
        elif selection.startswith('Emma'):
            assert 'correction explicitly' in reply
        else:
            assert 'unassigned' in reply
        assert 'Friday' not in (_say(agent, 'Olivia, the concert.')[1] or '')
        assert ('Friday' in _say(agent, 'When does Olivia say the concert is?')[1]) == selection.startswith('Olivia')
        assert 'Tuesday' in _say(agent, 'When does Emma say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('first,second,question', [
    ('Olivia.', 'The concert.', 'Which event'), ('The concert.', 'Olivia.', 'Who was talking')])
def test_schedule_selection_narrows_one_role_at_a_time(first, second, question):
    agent = _agent()
    try:
        for statement in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the chapel.',
                          'Olivia says the recital is in the park.'):
            _say(agent, statement)
        assert 'Which speaker and event' in _say(agent, 'She says it is on Friday.')[1]
        assert question in _say(agent, first)[1]
        _say(agent, 'The rain stopped yesterday.')
        reply = _say(agent, second)[1]
        assert 'Olivia' in reply and 'concert' in reply and 'Friday' in reply
        assert 'Friday' not in _say(agent, 'When does Olivia say the recital is?')[1]
        assert 'Friday' not in _say(agent, 'When does Emma say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('first,repair,last,source,event', [
    ('Olivia.', 'Actually, Emma.', 'The concert.', 'Emma', 'concert'),
    ('The concert.', 'I meant the recital.', 'Olivia.', 'Olivia', 'recital')])
def test_correct_partial_report_selection_before_assignment(first, repair, last, source, event):
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the chapel.',
                     'Olivia says the recital is in the park.', 'She says it is on Friday.', first):
            _say(agent, text)
        assert 'Which' in _say(agent, repair)[1]
        reply = _say(agent, last)[1]
        assert source in reply and event in reply and 'Friday' in reply
        assert 'Friday' not in _say(agent, 'When does Olivia say the concert is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('slot,original,wrong,new,wh', [
    ('on', 'Tuesday', 'Monday', 'Friday', 'When'),
    ('in', 'the hall', 'the garden', 'the park', 'Where')])
def test_report_correction_checks_old_value_in_same_source_and_slot(slot, original, wrong, new, wh):
    agent = _agent()
    try:
        _say(agent, f'Emma says the concert is {slot} {original}.')
        _say(agent, f'Olivia says the concert is {slot} {wrong}.')
        correction = f'Correction: Emma says the concert is {slot} {new}, not '
        reply = _say(agent, correction + wrong + '.')[1]
        assert original in reply and 'restate' in reply and new not in reply
        query = f'{wh} does Emma say the concert is?'
        reply = _say(agent, query)[1]
        assert original in reply and new not in reply
        assert new in _say(agent, correction + original + '.')[1]
        reply = _say(agent, query)[1]
        assert new in reply and original not in reply
        assert wrong in _say(agent, query.replace('Emma','Olivia'))[1]
        assert original in _say(agent, f'{wh} did Emma originally say the concert was?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('first,repair,last,source,event', [
    ('Olivia.', 'Actually, Laura.', 'The concert.', 'Laura', 'concert'),
    ('The concert.', 'I meant the exhibition.', 'Olivia.', 'Olivia', 'exhibition')])
def test_unmatched_partial_repair_cannot_assign_report_to_rejected_pair(first, repair, last, source, event):
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the chapel.',
                     'Olivia says the recital is in the park.', 'She says it is on Friday.', first):
            _say(agent, text)
        assert 'repeat the report' in _say(agent, repair)[1]
        assert 'Friday' not in (_say(agent, last)[1] or '')
        assert 'Friday' not in _say(agent, 'When does Olivia say the concert is?')[1]
        _say(agent, f'{source} says the {event} is on Friday.')
        assert 'Friday' in _say(agent, f'When does {source} say the {event} is?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('detail', ['on Tuesday', 'in the hall'])
def test_repeated_schedule_selection_confirms_existing_fact_without_revision(detail):
    agent = _agent()
    try:
        _say(agent, f'Emma says the concert is {detail}.')
        _say(agent, 'Olivia says the concert is in the chapel.')
        original = set(agent.inner.neighbours(agent.agent, 'situation_claim'))
        assert 'Which speaker' in _say(agent, f'She says it is {detail}.')[1]
        reply = _say(agent, 'Emma, the concert.')[1]
        assert 'Emma' in reply and detail in reply and 'correction' not in reply
        assert set(agent.inner.neighbours(agent.agent, 'situation_claim')) == original
        assert not list(agent.s.nodes('PropositionCommitmentCorrection'))
    finally:
        agent.close()


@pytest.mark.parametrize('decision,expected', [('Replace Tuesday.', 'Friday'), ('Never mind.', 'Tuesday'),
    ('Correction: Emma says the concert is on Saturday, not Tuesday.', 'Saturday')])
def test_report_replacement_names_only_current_disputed_slot(decision,expected):
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is on Tuesday.')
        _say(agent, 'Olivia says the concert is on Monday.')
        _say(agent, 'Correction: Emma says the concert is on Friday, not Monday.')
        _say(agent, 'The rain stopped yesterday.')
        _say(agent, '“Replace Tuesday.”')
        assert 'Tuesday' in _say(agent, 'When does Emma say the concert is?')[1]
        assert expected in _say(agent, decision)[1]
        _say(agent, 'Replace Tuesday.')
        answer = _say(agent, 'When does Emma say the concert is?')[1]
        assert expected in answer and ('Friday' in answer) == (expected == 'Friday')
        assert 'Monday' in _say(agent, 'When does Olivia say the concert is?')[1]
    finally:
        agent.close()


def test_repeat_report_keeps_both_evidence_turns_but_revises_one_fact():
    agent = _agent()
    try:
        text = 'Emma says the concert is on Tuesday.'
        _say(agent, text)
        original, = agent.inner.neighbours(agent.agent, 'situation_claim')
        _say(agent, 'Olivia says the concert is on Tuesday.')
        assert _say(agent, text)[1].count('Tuesday') == 1
        evidence = list(agent.inner.neighbours(original, 'evidenced_by'))
        assert len({agent.s.node(n)['attrs']['evidence_id'] for n in evidence}) == 2
        query = 'When does Emma say the concert is?'
        assert _say(agent, query)[1].count('Tuesday') == 1
        _say(agent, 'Correction: Emma says the concert is on Friday, not Tuesday.')
        assert _say(agent, query)[1].count('Friday') == 1
        assert _say(agent, 'When did Emma originally say the concert was?')[1].count('Tuesday') == 1
        assert 'Tuesday' in _say(agent, query.replace('Emma','Olivia'))[1]
    finally:
        agent.close()


@pytest.mark.parametrize('modal', ['might', 'may', 'could'])
def test_tentative_schedule_retains_modality_through_confirmation_recall_and_edit(modal):
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is on Tuesday.')
        phrase = f'{modal} be on Friday'
        assert phrase in _say(agent, f'Emma says the concert {phrase}.')[1]
        question = 'When does Emma say the concert is?'
        answer = _say(agent, question)[1]
        assert 'is on Tuesday' in answer and phrase in answer and 'is on Friday' not in answer
        _say(agent, 'Correction: Emma says the concert is on Wednesday, not Tuesday.')
        answer = _say(agent, question)[1]
        assert 'is on Wednesday' in answer and phrase in answer and 'Tuesday' not in answer
    finally:
        agent.close()


def test_negated_possibility_is_not_an_affirmative_schedule():
    agent = _agent()
    try:
        for text in ('Emma says the concert might not be on Friday.', 'When does Emma say the concert is?'):
            reply = _say(agent, text)[1]
            assert 'might not be on Friday' in reply and 'is on Friday' not in reply
    finally:
        agent.close()


def test_polar_date_distinguishes_tentative_and_absent_reports():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert might be on Friday.')
        _say(agent, 'Nora says the concert is on Tuesday.')
        tentative = _say(agent, 'Is the concert definitely on Friday?')[1]
        assert 'isn’t confirmed' in tentative and 'Emma says the concert might be on Friday' in tentative
        assert 'Tuesday' not in tentative and 'reports differ' not in tentative
        absent = _say(agent, 'Is the concert on Saturday?')[1]
        assert 'no matching report' in absent and 'saturday' in absent.lower()
        assert 'Friday' not in absent and 'Tuesday' not in absent
        mismatch = _say(agent, 'Does Nora say the concert is on Friday?')[1]
        assert 'no matching report from Nora' in mismatch and 'on Friday' in mismatch
        assert 'Emma' not in mismatch and 'Tuesday' not in mismatch
        actual = _say(agent, 'Does Nora say the concert is on Tuesday?')[1]
        assert actual == 'Nora says the concert is on Tuesday.'
        reported = _say(agent, 'Is the concert definitely on Tuesday?')[1]
        assert 'Nora' in reported and 'independently verify' in reported and 'Friday' not in reported
        assert 'Tuesday' in _say(agent, 'When does Nora say the concert is?')[1]
    finally:
        agent.close()


def test_polar_location_requires_the_requested_speaker_and_place():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert might be in the hall.')
        _say(agent, 'Nora says the concert is in the park.')
        mismatch = _say(agent, 'Does Nora say the concert is in the hall?')[1]
        assert 'no matching report from Nora' in mismatch and 'in the hall' in mismatch
        assert 'park' not in mismatch and 'Emma' not in mismatch
        tentative = _say(agent, 'Is the concert definitely in the hall?')[1]
        assert 'location isn’t confirmed' in tentative and 'might be in the hall' in tentative
        assert 'park' not in tentative
        assert _say(agent, 'Does Nora say the concert is in the park?')[1] == 'Nora says the concert is in the park.'
        _say(agent, 'Nora says the rehearsal is inside the hall.')
        outside = _say(agent, 'Does Nora say the rehearsal is outside the hall?')[1]
        assert 'no matching report' in outside and 'outside the hall' in outside and 'inside' not in outside
        assert 'inside the hall' in _say(agent, 'Does Nora say the rehearsal is inside the hall?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('prior,current,contrast', [('on Tuesday','on Saturday','Tuesday'),
                                                   ('in the hall','in the park','the hall')])
def test_polar_question_distinguishes_retracted_report_from_absence(prior,current,contrast):
    agent = _agent()
    try:
        for name in ('Emma','Nora'):
            _say(agent, f'{name} says the concert is {prior}.')
        _say(agent, f'Correction: Emma says the concert is {current}, not {contrast}.')
        answer = _say(agent, f'Does Emma say the concert is {prior}?')[1]
        assert 'Earlier, Emma' in answer and prior in answer and 'Emma now says' in answer and current in answer
        assert 'Nora' not in answer
        other = _say(agent, f'Does Nora say the concert is {prior}?')[1]
        assert prior in other and current not in other and 'Earlier' not in other
        absent = _say(agent, f'Does Nora say the concert is {current}?')[1]
        assert 'no matching report from Nora' in absent and 'Emma' not in absent
    finally:
        agent.close()


def test_polar_schedule_traces_multiple_revisions_and_current_reinstatement():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is on Tuesday.')
        _say(agent, 'Correction: Emma says the concert is on Friday, not Tuesday.')
        _say(agent, 'Nora says the concert is on Tuesday.')
        _say(agent, 'Correction: Emma says the concert is on Sunday, not Friday.')
        question = 'Does Emma say the concert is on Tuesday?'
        reply = _say(agent, question)[1]
        assert 'Earlier, Emma' in reply and 'Tuesday' in reply and 'Emma now says the concert is on Sunday' in reply
        assert 'Nora' not in reply and 'Friday' not in reply
        _say(agent, 'Correction: Emma says the concert is on Tuesday, not Sunday.')
        assert _say(agent, question)[1] == 'Emma says the concert is on Tuesday.'
    finally:
        agent.close()


def test_joint_schedule_requires_both_details_on_one_report():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is on Tuesday.')
        _say(agent, 'Nora says the concert is in the hall.')
        reply = _say(agent, 'Is the concert in the hall on Tuesday?')[1]
        assert 'no single report' in reply and 'Emma' in reply and 'Nora' in reply
        question = 'Does Emma say the concert is in the hall on Tuesday?'
        partial = _say(agent, question)[1]
        assert 'no single report' in partial and 'Tuesday' in partial and 'Nora' not in partial
        _say(agent, 'Emma says the concert is in the hall.')
        assert 'no single report' in _say(agent, question)[1]
        receipt = _say(agent, 'Emma says the concert is in the hall on Tuesday.')[1]
        assert 'in the hall on Tuesday' in receipt
        complete = _say(agent, question)[1]
        assert 'no single report' not in complete and complete.count('Emma') == 1
        assert 'Tuesday' in complete and 'in the hall' in complete
    finally:
        agent.close()


def test_joint_report_revision_preserves_only_the_unchanged_linked_detail():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall on Tuesday.')
        _say(agent, 'Nora says the concert is in the garden on Tuesday.')
        _say(agent, 'Correction: Emma says the concert is on Friday, not Tuesday.')
        answer = _say(agent, 'Does Emma say the concert is in the hall on Friday?')[1]
        assert 'in the hall' in answer and 'Friday' in answer and 'no single' not in answer
        _say(agent, 'Correction: Emma says the concert is in the park, not the hall.')
        answer = _say(agent, 'When does Emma say the concert is?')[1]
        assert 'Friday' in answer and 'in the park' in answer and 'garden' not in answer
        earlier = _say(agent, 'Where did Emma originally say the concert was?')[1]
        assert 'Tuesday' in earlier and 'hall' in earlier
        assert 'garden' in _say(agent, 'Where does Nora say the concert is?')[1]
    finally:
        agent.close()


def test_ambiguous_joint_revision_does_not_merge_venues():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall on Tuesday.')
        _say(agent, 'Emma says the concert is in the garden on Tuesday.')
        assert 'Which report' in _say(agent, 'Correction: Emma says the concert is on Friday, not Tuesday.')[1]
        answer = _say(agent, 'When does Emma say the concert is?')[1]
        assert 'Friday' not in answer and 'garden' in answer and 'hall' in answer
        _say(agent, 'The rain stopped yesterday.')
        selected = _say(agent, 'The garden.')[1]
        assert 'Friday' in selected and 'garden' in selected and 'hall' not in selected
        reply = _say(agent, 'Does Emma say the concert is in the hall on Tuesday?')[1]
        assert 'Tuesday' in reply and 'hall' in reply and 'Friday' not in reply
        assert 'no single report' not in reply
    finally:
        agent.close()


@pytest.mark.parametrize('text,expected', [
    ('Where does Emma say the concert is on Sunday?', 'from Emma for the concert on Sunday'),
    ('Where does Laura say the concert is?', 'from Laura for the concert'),
    ('Where does Emma say the recital is on Friday?', 'from Emma for the recital on Friday')])
def test_missing_schedule_detail_supersedes_prior_notice_at_release(text,expected):
    from domains import situation_conversation
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('conversation_reply'), agent.agent)
        prior, _ = _say(agent, 'Emma says the concert is in the garden on Friday.')
        mid = agent.s.add_node('Message', {'from':'interlocutor','text':text,'speech_act':'question'})
        agent.inner.add_edge_unchecked(agent.agent, 'received', mid)
        agent.inner.add_edge_unchecked(mid, 'follows_turn', prior)
        situation_conversation.observe_turn(agent, mid, text, None)
        agent.inner.run_rules()
        reply = agent.release_graph_selected_response(mid)
        assert 'no matching report' in reply and expected in reply and 'garden' not in reply
        stale, = agent.inner.neighbours(mid, 'superseded_conversation_task_plan')
        assert 'garden' in agent.s.node(stale)['attrs']['reply']
    finally:
        agent.close()


def test_schedule_detail_lookup_respects_other_field_and_reporter():
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall on Tuesday.',
                     'Emma says the concert is in the garden on Friday.',
                     'Nora says the concert is in the garden on Tuesday.'):
            _say(agent, text)
        where = _say(agent, 'Where does Emma say the concert is on Tuesday?')[1]
        assert 'hall' in where and 'garden' not in where and 'Friday' not in where
        when = _say(agent, 'When does Emma say the concert is in the garden?')[1]
        assert 'Friday' in when and 'Tuesday' not in when
        missing = _say(agent, 'Where does Emma say the concert is on Sunday?')[1]
        assert 'no matching report from Emma' in missing and 'Sunday' in missing
        assert 'hall' not in missing and 'garden' not in missing
    finally:
        agent.close()


@pytest.mark.parametrize('days,admit', [(('Tuesday','Friday'),True),(('Friday','Tuesday'),True),
                                        (('Friday','Tuesday'),False)])
def test_learned_position_transfers_to_report_correction_only_with_evidence(days,admit):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'),agent.agent)
        if admit:
            for first,second in [('ivy','kim'),('kim','ivy')]:
                ev = agent.s.add_node('ChoiceFeedback', dict(first=first,second=second,selected=second,phrase='the dax'))
                agent.inner.add_edge(agent.agent,'choice_feedback',ev)
            agent.inner.run_rules()
        for day in days:
            _say(agent, f'Emma says the concert is in the hall on {day}.')
        offer = _say(agent, 'Correction: Emma says the concert is in the garden, not the hall.')[1]
        assert offer.index(days[0]) < offer.index(days[1])
        assert _say(agent,'On Sunday.')[1] == offer
        _say(agent,'The rain stopped yesterday.')
        reply = _say(agent,'The dax.')[1]
        if not admit:
            assert reply == offer
            reply = _say(agent,f'On {days[1]}.')[1]
        assert days[1] in reply and 'garden' in reply and days[0] not in reply
        assert 'hall' in _say(agent,f'Where does Emma say the concert is on {days[0]}?')[1]
    finally:
        agent.close()


def test_day_fragment_changes_only_the_date_of_a_grounded_lookup():
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall on Tuesday.',
                     'Emma says the concert is in the garden on Friday.',
                     'Nora says the concert is in the park on Friday.'):
            _say(agent, text)
        assert 'hall' in _say(agent, 'Where does Emma say the concert is on Tuesday?')[1]
        _say(agent, 'The rain stopped yesterday.')
        result = _say(agent, 'And on Friday?')[1]
        assert 'Emma' in result and 'garden' in result and 'park' not in result
        assert 'no matching report from Emma for the concert on Sunday' in _say(agent, 'What about Sunday?')[1]
        assert 'hall' in _say(agent, 'And Tuesday?')[1]
        _say(agent, 'Where does Nora say the concert is on Friday?')
        assert 'no matching report from Nora' in _say(agent, 'And Tuesday?')[1]
        _say(agent, 'Where does Emma say the concert is on Sunday?')
        assert 'garden' in _say(agent, 'And Friday?')[1]
    finally:
        agent.close()


def test_alternating_reporter_and_day_fragments_preserve_the_other_constraints():
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall on Tuesday.',
                     'Emma says the concert is in the garden on Friday.',
                     'Nora says the concert is in the park on Friday.',
                     'Nora says the recital is in the studio on Tuesday.'):
            _say(agent, text)
        _say(agent, 'Where does Emma say the concert is on Tuesday?')
        assert 'garden' in _say(agent, 'And on Friday?')[1]
        assert 'park' in _say(agent, 'What about Nora?')[1]
        assert 'from Nora for the concert on Tuesday' in _say(agent, 'And Tuesday?')[1]
        assert 'studio' in _say(agent, 'And the recital?')[1]
        assert 'from Emma for the recital on Tuesday' in _say(agent, 'What about Emma?')[1]
        assert 'hall' in _say(agent, 'What about the concert?')[1]
        assert 'from Nora for the concert on Tuesday' in _say(agent, 'What about Nora?')[1]
        assert 'hall' in _say(agent, 'What about Emma?')[1]
    finally:
        agent.close()


def test_same_account_updates_keep_lookup_but_refresh_the_answer():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall on Tuesday.')
        assert 'hall' in _say(agent, 'Where does Emma say the concert is on Tuesday?')[1]
        _say(agent, 'Emma says the concert is in the garden on Friday.')
        assert 'garden' in _say(agent, 'And on Friday?')[1]
        _say(agent, 'Correction: Emma says the concert is in the park, not the garden.')
        answer = _say(agent, 'And Friday?')[1]
        assert 'park' in answer and 'garden' not in answer and 'Emma' in answer
        assert 'hall' in _say(agent, 'And Tuesday?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('question,intervention,fragment,first,second,missing', [
    ('Where does Maya say the rehearsal is on Tuesday?',
     'Ben says the rehearsal is in the park on Friday.', 'And Friday?',
     'on Friday in the garden', 'on Friday in the park', 'And Tuesday?'),
    ('When does Maya say the rehearsal is in the hall?',
     'Ben says the rehearsal is in the garden on Sunday.', 'And in the garden?',
     'on Friday in the garden', 'on Sunday in the garden', 'And in the hall?'),
])
def test_intervening_report_opens_then_named_speaker_narrows_schedule(
        question, intervention, fragment, first, second, missing):
    agent = _agent()
    try:
        _say(agent, 'Maya says the rehearsal is in the hall on Tuesday.')
        _say(agent, 'Maya says the rehearsal is in the garden on Friday.')
        assert 'Tuesday' in _say(agent, question)[1]
        _say(agent, intervention)
        shared = _say(agent, fragment)[1]
        assert f'Maya says the rehearsal is {first}.' in shared
        assert f'Ben says the rehearsal is {second}.' in shared
        assert _say(agent, 'What about Ben?')[1] == f'Ben says the rehearsal is {second}.'
        assert 'no matching report from Ben for the rehearsal' in _say(agent, missing)[1]
    finally:
        agent.close()


@pytest.mark.parametrize('venue,verdict', [('in the garden','same location'),
                                           ('outside the garden','different locations')])
def test_agreement_compares_only_the_two_cited_reports(venue, verdict):
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall on Tuesday.')
        _say(agent, 'Emma says the concert is in the garden on Friday.')
        _say(agent, 'Where does Emma say the concert is on Tuesday?')
        _say(agent, f'Nora says the concert is {venue} on Friday.')
        pair = _say(agent, 'And on Friday?')[1]
        assert 'Emma' in pair and 'Nora' in pair
        answer = _say(agent, 'Do they agree?')[1]
        assert verdict in answer and 'Tuesday' not in answer and 'hall' not in answer
        assert 'Emma says the concert is on Friday in the garden.' in answer
        assert f'Nora says the concert is on Friday {venue}.' in answer
    finally:
        agent.close()


def test_agreement_survives_aside_but_does_not_reuse_displaced_pair():
    agent = _agent()
    try:
        _say(agent, 'Ben says the rehearsal is in the garden on Friday.')
        _say(agent, 'Maya says the rehearsal is in the garden on Sunday.')
        _say(agent, 'When is the rehearsal in the garden?')
        _say(agent, 'The rain stopped yesterday.')
        answer = _say(agent, 'Do they agree?')[1]
        assert 'different times' in answer and 'Friday' in answer and 'Sunday' in answer
        _say(agent, 'Nora says the rehearsal is in the garden on Monday.')
        _say(agent, 'Do they agree?')
        latest = max(agent.s.nodes('SituationTurn'), key=lambda n: agent.s.node(n)['attrs']['turn_sequence'])
        assert not list(agent.inner.neighbours(latest, 'compares_schedule_lookup'))
        _say(agent, 'When is the rehearsal in the garden?')
        updated = _say(agent, 'Do they agree?')[1]
        assert 'not all report the same time' in updated
        assert all(day in updated for day in ('Friday', 'Sunday', 'Monday'))
    finally:
        agent.close()


def test_agreement_follows_revisions_of_both_cited_reports():
    agent = _agent()
    try:
        _say(agent, 'Ben says the rehearsal is in the garden on Friday.')
        _say(agent, 'Maya says the rehearsal is in the garden on Sunday.')
        _say(agent, 'When is the rehearsal in the garden?')
        assert 'different times' in _say(agent, 'Do they agree?')[1]
        lookup, = [q for q in agent.s.nodes('SituationQuery') if list(agent.inner.neighbours(q,'situation_answer_claim'))]
        original = set(agent.inner.neighbours(lookup, 'situation_answer_claim'))
        _say(agent, 'Correction: Maya says the rehearsal is on Friday, not Sunday.')
        reply = _say(agent, 'Do they agree now?')[1]
        assert 'same time' in reply and reply.count('Friday') == 2 and 'Sunday' not in reply
        _say(agent, 'Correction: Ben says the rehearsal is on Monday, not Friday.')
        reply = _say(agent, 'Do they still agree?')[1]
        assert 'different times' in reply and 'Monday' in reply and 'Friday' in reply
        _say(agent, 'Correction: Maya says the rehearsal is on Monday, not Friday.')
        reply = _say(agent, 'Do they agree now?')[1]
        assert 'same time' in reply and reply.count('Monday') == 2 and 'Friday' not in reply
        assert set(agent.inner.neighbours(lookup, 'situation_answer_claim')) == original
    finally:
        agent.close()


def test_named_agreement_from_statements_tracks_missing_and_revised_accounts():
    agent = _agent()
    try:
        question = 'Do Ben and Maya agree about the rehearsal?'
        _say(agent, 'Ben says the rehearsal is in the garden on Friday.')
        assert 'no schedule report from Maya' in _say(agent, question)[1]
        _say(agent, 'Maya says the rehearsal is in the garden on Sunday.')
        answer = _say(agent, question)[1]
        assert 'same location' in answer and 'different times' in answer
        _say(agent, 'Correction: Maya says the rehearsal is on Friday, not Sunday.')
        follow = _say(agent, 'Do they agree now?')[1]
        assert 'same time' in follow and 'same location' in follow and 'Sunday' not in follow
        assert not list(agent.s.nodes('SituationClarification'))
        answer = _say(agent, question)[1]
        assert 'same time' in answer and 'same location' in answer and 'Sunday' not in answer
        assert not list(agent.s.nodes('SituationClarification'))
    finally:
        agent.close()


def test_change_after_comparison_excludes_already_explained_revision():
    agent = _agent()
    try:
        for text in ('Ben says the rehearsal is in the garden on Friday.',
                     'Maya says the rehearsal is in the garden on Sunday.',
                     'Do Ben and Maya agree about the rehearsal?',
                     'Correction: Maya says the rehearsal is on Friday, not Sunday.',
                     'Do they agree now?',
                     'Correction: Ben says the rehearsal is in the park, not the garden.',
                     'The rain stopped yesterday.', 'Do they still agree?'):
            _say(agent, text)
        change = _say(agent, 'What changed?')[1]
        assert 'Earlier, Ben said' in change and 'garden' in change and 'park' in change
        assert 'Maya' not in change and 'Sunday' not in change
        _say(agent, 'Do they still agree?')
        assert 'unchanged' in _say(agent, 'What changed?')[1]
    finally:
        agent.close()


def test_named_pair_recovers_their_reports_across_a_loan_question():
    agent = _agent()
    try:
        for name, day in [('Ben','Friday'),('Maya','Sunday'),('Nora','Friday')]:
            _say(agent, f'{name} says the rehearsal is in the garden on {day}.')
        _say(agent, 'When is the rehearsal in the garden?')
        _say(agent, 'Maya says Julia lent the flute to David.')
        assert 'David' in _say(agent, 'Who borrowed the flute from Julia?')[1]
        reply = _say(agent, 'Do Ben and Maya agree about the rehearsal?')[1]
        assert 'different times' in reply and 'Sunday' in reply and 'Friday' in reply and 'Nora' not in reply
        same = _say(agent, 'Do Nora and Ben agree about the rehearsal?')[1]
        assert 'same time' in same and 'Maya' not in same and same.count('Friday') == 2
        assert 'David' in _say(agent, 'Who borrowed the flute from Julia?')[1]
    finally:
        agent.close()


def test_named_pair_compares_transfer_roles_across_voice_and_correction():
    agent = _agent()
    try:
        question = 'Do Ben and Maya agree about the flute?'
        _say(agent, 'Ben says David borrowed the flute from Julia.')
        assert 'no transfer report from Maya' in _say(agent, question)[1]
        _say(agent, 'Maya says Julia lent the flute to Peter.')
        _say(agent, 'Nora says Julia gave the flute to Helen.')
        answer = _say(agent, question)[1]
        assert 'same lender' in answer and 'different borrowers' in answer and 'Helen' not in answer
        _say(agent, 'Correction: Maya says Julia lent the flute to David, not Peter.')
        follow = _say(agent, 'Do they agree now?')[1]
        assert 'same lender' in follow and 'same borrower' in follow and 'Peter' not in follow
        answer = _say(agent, question)[1]
        assert 'same borrower' in answer and 'Peter' not in answer
        assert 'a loan and the other a gift' in _say(agent, 'Do Nora and Maya agree about the flute?')[1]
    finally:
        agent.close()


def test_transfer_agreement_compares_dates_separately_from_participants():
    agent = _agent()
    try:
        _say(agent, 'Ben says Julia lent the flute to David on Friday.')
        _say(agent, 'Maya says David borrowed the flute from Julia on Sunday.')
        answer = _say(agent, 'Do Ben and Maya agree about the flute?')[1]
        assert 'same lender' in answer and 'same borrower' in answer
        assert 'different times' in answer and 'location' not in answer
        _say(agent, 'Correction: Maya says David borrowed the flute from Julia on Friday, not Sunday.')
        revised = _say(agent, 'Do they agree now?')[1]
        assert 'same time' in revised and 'Sunday' not in revised and 'location' not in revised
        _say(agent, 'Nora says David borrowed the flute from Julia.')
        partial = _say(agent, 'Do Nora and Maya agree about the flute?')[1]
        assert 'same lender' in partial and 'same borrower' in partial
        assert 'time' not in partial and 'location' not in partial
    finally:
        agent.close()


def test_borrower_edit_inherits_only_a_unique_transfer_date():
    agent = _agent()
    try:
        _say(agent, 'Ben says Julia lent the flute to David on Friday.')
        _say(agent, 'Maya says Julia lent the flute to Peter on Friday.')
        _say(agent, 'Do Ben and Maya agree about the flute?')
        edit = _say(agent, 'Correction: Maya says Julia lent the flute to David, not Peter.')[1]
        assert 'David' in edit and 'Friday' in edit
        answer = _say(agent, 'Do they agree now?')[1]
        assert 'same borrower' in answer and 'same time' in answer and 'Peter' not in answer
        _say(agent, 'Maya says Julia lent the flute to David on Sunday.')
        reply = _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')[1]
        assert 'Which transfer' in reply and 'Sunday' in reply and 'Friday' in reply
        assert 'Helen' not in _say(agent, 'Who does Maya say borrowed the flute?')[1]
        _say(agent, 'The rain stopped yesterday.')
        assert 'Which report' in _say(agent, 'On Monday.')[1]
        selected = _say(agent, 'On Sunday.')[1]
        assert 'Helen' in selected and 'Sunday' in selected and 'Friday' not in selected
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute on Friday?')[1]
        assert 'Helen' in _say(agent, 'Who does Maya say borrowed the flute on Sunday?')[1]
    finally:
        agent.close()


def test_dated_transfer_followup_retains_reporter_item_and_role():
    agent = _agent()
    try:
        for text in ('Maya says Julia lent the flute to David on Friday.',
                     'Maya says Julia lent the flute to Helen on Sunday.',
                     'Maya says Julia lent the violin to Laura on Sunday.',
                     'Ben says Julia lent the flute to Peter on Sunday.'):
            _say(agent, text)
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute on Friday?')[1]
        _say(agent, 'The rain stopped yesterday.')
        reply = _say(agent, 'And on Sunday?')[1]
        assert 'Helen' in reply and 'Peter' not in reply and 'Laura' not in reply
        assert 'Laura' in _say(agent, 'And the violin?')[1]
        assert 'Helen' in _say(agent, 'What about the flute?')[1]
        assert 'Peter' in _say(agent, 'What about Ben?')[1]
        assert 'Helen' in _say(agent, 'What about Maya?')[1]
        assert 'David' in _say(agent, 'What about Friday?')[1]
        assert 'Julia' in _say(agent, 'Who does Maya say lent the flute on Friday?')[1]
        assert 'Julia' in _say(agent, 'And Sunday?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('replacement', ['Helen, not Peter', 'Helen on Sunday, not David'])
def test_wrong_recipient_or_date_does_not_admit_second_transfer(replacement):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Ben says Julia lent the flute to Peter on Sunday.')
        reply = _say(agent, f'Correction: Maya says Julia lent the flute to {replacement}.')[1]
        assert 'can’t match' in reply and 'David' in reply and 'Friday' in reply and 'Ben' not in reply
        held = _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'David' in held and 'Helen' not in held
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        revised = _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'Helen' in revised and 'Friday' in revised and 'David' not in revised
    finally:
        agent.close()


@pytest.mark.parametrize('turns,borrower', [
    (['Yes.'], 'Helen'), (['No.'], 'David'), (['Never mind.'], 'David'),
    (['The rain stopped yesterday.', 'Replace David.'], 'Helen'),
    (['The rain stopped yesterday.', 'Yes.'], 'David'), (['“Yes.”'], 'David'),
    (['No.', 'Replace David.'], 'David'),
])
def test_recipient_repair_requires_an_open_evidence_bound_offer(turns, borrower):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        offer = _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')[1]
        assert 'replace David with Helen?' in offer
        for text in turns:
            _say(agent, text)
        assert _say(agent, 'Who does Maya say borrowed the flute?')[1] == (
            f'According to Maya, {borrower} borrowed the flute on Friday.')
    finally:
        agent.close()


@pytest.mark.parametrize('delayed,fresh,borrower', [('Yes.', 'No.', 'David'), ('No.', 'Yes.', 'Helen')])
def test_delayed_recipient_reply_reasks_before_applying_fresh_choice(delayed, fresh, borrower):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        _say(agent, 'The rain stopped yesterday.')
        retry = _say(agent, delayed)[1]
        assert 'Maya' in retry and 'Friday' in retry and 'replace David with Helen?' in retry
        assert borrower in _say(agent, fresh)[1]
        assert _say(agent, 'Who does Maya say borrowed the flute?')[1] == (
            f'According to Maya, {borrower} borrowed the flute on Friday.')
    finally:
        agent.close()


@pytest.mark.parametrize('second', ['Grace', 'David'])
def test_named_recipient_retry_does_not_reopen_displaced_offer(second):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        _say(agent, f'Ben says Julia lent the violin to {second} on Monday.')
        _say(agent, 'Correction: Ben says Julia lent the violin to Nora, not Peter.')
        if second == 'Grace':
            assert 'Nora' in _say(agent, 'Yes.')[1]
            assert 'flute is no longer open' in _say(agent, 'Replace David.')[1]
        else:
            reply = _say(agent, 'Replace David.')[1]
            assert 'violin to Nora' in reply and 'flute' not in reply
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'Nora' in _say(agent, 'Who does Ben say borrowed the violin?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('quoted,answer,expected', [
    ('Nora said, “No, I meant Rachel.”', 'Yes.', 'Helen'),
    ('“Yes.”', 'No.', 'David'),
])
def test_quoted_recipient_reply_preserves_the_offer(quoted, answer, expected):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        prompt = _say(agent, quoted)[1]
        assert 'replace David with Helen?' in prompt and 'Rachel' not in prompt
        assert expected in _say(agent, answer)[1]
        assert _say(agent, 'Who does Maya say borrowed the flute?')[1] == (
            f'According to Maya, {expected} borrowed the flute on Friday.')
    finally:
        agent.close()


def test_rephrased_refusal_retires_recipient_offer_until_fully_restated():
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        reply = _say(agent, 'No, I meant Rachel.')[1]
        assert 'Rachel' in reply and 'both names' in reply
        assert 'no longer open' in _say(agent, 'Replace David.')[1]
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute?')[1]
        _say(agent, 'Correction: Maya says Julia lent the flute to Rachel, not David.')
        answer = _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'Rachel' in answer and 'Friday' in answer and 'Helen' not in answer
    finally:
        agent.close()


@pytest.mark.parametrize('reply,expected', [
    ('Rachel should replace David.', 'Rachel'), ('Replace David with Rachel.', 'Rachel'),
    ('David should replace Rachel.', 'David'), ('Replace Rachel with David.', 'David'),
])
def test_recipient_restatement_respects_direction(reply, expected):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        _say(agent, 'No, I meant Rachel.')
        confirmation, answer = _say(agent, reply)
        assert f'to {expected} on Friday' in answer and 'Helen' not in answer
        current, = [n for n in agent.inner.neighbours(agent.agent,'situation_claim')
                    if agent.s.node(n)['attrs']['revision_status'] == 'current']
        roles = [agent.s.node(n)['attrs'] for n in agent.inner.neighbours(current,'expresses_role')]
        recipient, = [r for r in roles if r['role'] == 'indirect_object']
        assert recipient['display'] == expected and recipient['value'] == expected.lower()
        if expected == 'Rachel':
            assert recipient['message_id'] == confirmation.value
            turn, = agent.inner.neighbours(current, 'confirmed_by_turn')
            assert agent.s.node(turn)['attrs']['message_id'] == confirmation.value
        assert not any(agent.s.node(n)['attrs'].get('predicate_key') == 'replace'
                       for n in agent.inner.neighbours(agent.agent, 'situation_claim'))
        assert _say(agent, 'Who does Maya say borrowed the flute?')[1] == (
            f'According to Maya, {expected} borrowed the flute on Friday.')
    finally:
        agent.close()


@pytest.mark.parametrize('interruption,expected', [
    ('The rain stopped yesterday.', 'Rachel'),
    ('Never mind.', 'David'),
    ('Correction: Maya says Julia lent the flute to Nora, not David.', 'Nora'),
])
def test_name_restatement_tracks_live_evidence_across_interruptions(interruption, expected):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not Peter.')
        _say(agent, 'No, I meant Rachel.')
        _say(agent, interruption)
        answer = _say(agent, 'Rachel should replace David.')[1]
        if expected == 'Rachel':
            assert 'to Rachel on Friday' in answer
        else:
            assert 'no longer open' in answer
        assert _say(agent, 'Who does Maya say borrowed the flute?')[1] == (
            f'According to Maya, {expected} borrowed the flute on Friday.')
    finally:
        agent.close()


@pytest.mark.parametrize('original,edits,field,display', [
    ('Maya says Julia lent the flute to David on Friday.',
     ['Correction: Maya says Julia lent the flute to Helen, not David.',
      'Correction: Maya says Julia lent the flute to Rachel, not Helen.'], 'time', 'on Friday'),
    ('Maya says the rehearsal is in the garden on Friday.',
     ['Correction: Maya says the rehearsal is on Sunday, not Friday.',
      'Correction: Maya says the rehearsal is on Monday, not Sunday.'], 'place', 'in the garden'),
])
def test_carried_detail_retains_role_lineage(original, edits, field, display):
    agent = _agent()
    try:
        mid, _ = _say(agent, original)
        last = None
        for text in [None, *edits]:
            if text:
                _say(agent, text)
            current, = [n for n in agent.inner.neighbours(agent.agent, 'situation_claim')
                        if agent.s.node(n)['attrs']['revision_status'] == 'current']
            role, = [n for n in agent.inner.neighbours(current, 'expresses_role')
                     if agent.s.node(n)['attrs']['role'] == field]
            attrs = agent.s.node(role)['attrs']
            assert attrs['display'] == display and attrs['message_id'] == mid.value
            assert list(agent.inner.neighbours(role, 'role_of_claim')) == [current]
            assert list(agent.inner.neighbours(role, 'inherited_from_role')) == ([] if last is None else [last])
            last = role
    finally:
        agent.close()


def test_transfer_correction_cannot_create_an_absent_reporters_account():
    agent = _agent()
    try:
        _say(agent, 'Ben says Julia lent the flute to David on Friday.')
        edit = 'Correction: Maya says Julia lent the flute to Helen, not David.'
        reply = _say(agent, edit)[1]
        assert 'no matching loan report from Maya for the flute' in reply and 'Ben' not in reply
        missing = _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert "don't know" in missing and 'Helen' not in missing and 'David' not in missing
        _say(agent, 'Maya says Julia lent the flute to David on Sunday.')
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'Sunday' in _say(agent, edit)[1]
        assert 'Helen' in _say(agent, 'Who does Maya say borrowed the flute?')[1]
        assert 'David' in _say(agent, 'Who does Ben say borrowed the flute?')[1]
    finally:
        agent.close()


def test_before_named_borrower_follows_one_revision_not_a_sequence_of_loans():
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Rachel, not Helen.')
        for name, previous, excluded in [('Rachel','Helen','David'), ('Helen','David','Rachel')]:
            answer = _say(agent, f'Who borrowed the flute before {name}?')[1]
            assert previous in answer and excluded not in answer and 'not evidence of a separate loan' in answer
        assert 'no earlier matching report' in _say(agent, 'Who borrowed the flute before David?')[1]
        _say(agent, 'Ben says Julia lent the flute to Helen on Sunday.')
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute before Helen?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('selection,found', [('Maya.',True),('On Friday.',True),('Ben.',False),('Sunday.',False)])
def test_named_history_accepts_short_speaker_or_date_after_aside(selection,found):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Ben says Julia lent the flute to Helen on Sunday.')
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        _say(agent, 'The rain stopped yesterday.')
        reply = _say(agent, selection)[1]
        if found:
            assert 'Maya' in reply and 'David' in reply and 'Friday' in reply and 'Ben' not in reply
        else:
            assert 'no earlier matching report' in reply and 'Ben' in reply and 'David' not in reply
    finally:
        agent.close()


def test_history_retry_preserves_the_selected_day_across_shared_speakers():
    agent = _agent()
    try:
        for text in ['Maya says Julia lent the flute to David on Friday.',
                     'Correction: Maya says Julia lent the flute to Helen on Friday, not David.',
                     'Ben says Julia lent the flute to Helen on Friday.',
                     'Maya says Julia lent the flute to Helen on Sunday.']:
            assert _say(agent, text)[1]
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'doesn’t match' in _say(agent, 'On Monday.')[1]
        assert 'Which speaker' in _say(agent, 'On Friday.')[1]
        assert 'doesn’t match' in _say(agent, 'On Sunday.')[1]
        reply = _say(agent, 'Maya.')[1]
        assert 'David on Friday' in reply and 'Sunday' not in reply
    finally:
        agent.close()


@pytest.mark.parametrize('selection', ['Maya on Friday.', 'On Friday, Maya.'])
def test_history_combined_selection_requires_one_matching_report(selection):
    agent = _agent()
    try:
        for text in ['Maya says Julia lent the flute to David on Friday.',
                     'Correction: Maya says Julia lent the flute to Helen on Friday, not David.',
                     'Ben says Julia lent the flute to Helen on Friday.',
                     'Maya says Julia lent the flute to Helen on Sunday.']:
            assert _say(agent, text)[1]
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'doesn’t match' in _say(agent, 'Ben on Sunday.')[1]
        answer = _say(agent, selection)[1]
        assert 'Maya' in answer and 'David on Friday' in answer and 'Ben' not in answer
    finally:
        agent.close()


@pytest.mark.parametrize('speaker,event', [
    ('Laura','the exhibition opens on Tuesday'),
    ('Emma','the concert ends on Thursday'),
    ('Nora','the rehearsal might start on Monday'),
    ('Maya','the train arrives in London on Friday'),
])
def test_attributed_timed_event_preserves_modality_and_location(speaker,event):
    agent = _agent()
    try:
        assert _say(agent, f'{speaker} says {event}.')[1] == f'According to {speaker}, {event}.'
    finally:
        agent.close()


@pytest.mark.parametrize('vehicle', ['train','bus','red train'])
def test_timed_complement_subject_is_retained_in_departure_and_recall(vehicle):
    agent = _agent()
    try:
        mid,reply = _say(agent,f'Maya says the {vehicle} leaves on Sunday.')
        assert reply == f'According to Maya, the {vehicle} leaves on Sunday.'
        claim, = agent.inner.neighbours(agent.agent,'situation_claim')
        role, = [agent.s.node(n)['attrs'] for n in agent.inner.neighbours(claim,'expresses_role')
                 if agent.s.node(n)['attrs']['role']=='subject']
        assert role['value']==vehicle and role['message_id']==mid.value
        _say(agent,f'Maya says the {vehicle} arrives on Friday.')
        departure = _say(agent,f'When does Maya say the {vehicle} leaves?')[1]
        assert 'Sunday' in departure and 'Friday' not in departure
    finally:
        agent.close()


@pytest.mark.parametrize('known', [True,False])
def test_qualified_train_followup_does_not_borrow_sibling_departure(known):
    agent = _agent()
    try:
        _say(agent,'Maya says the red train arrives in London on Friday.')
        _say(agent,'Maya says the blue train arrives in York on Tuesday.')
        if known:
            assert 'rephrase' in _say(agent,'Maya says the blue train leaves on Wednesday.')[1]
            assert 'Wednesday' in _say(agent,'Maya says the blue train will leave on Wednesday.')[1]
        _say(agent,'Maya says the red train leaves on Sunday.')
        assert 'Friday' in _say(agent,'When does Maya say the red train arrives?')[1]
        blue = _say(agent,'And the blue one?')[1]
        assert 'blue train' in blue and 'Tuesday' in blue and 'Friday' not in blue
        reply = _say(agent,'When does it leave?')[1]
        assert 'Sunday' not in reply
        assert ('Wednesday' if known else "don't know") in reply
    finally:
        agent.close()


@pytest.mark.parametrize('aside,known,expected', [
    ('The rain stopped yesterday.',True,'Wednesday'),
    ('The rain stopped yesterday.',False,"don't know"),
    ('Maya says the ferry will leave on Monday.',True,'Monday'),
])
def test_sibling_pronoun_after_intervening_event(aside,known,expected):
    agent = _agent()
    try:
        _say(agent,'Maya says the red train arrives in London on Friday.')
        _say(agent,'Maya says the blue train arrives in York on Tuesday.')
        if known:
            _say(agent,'Maya says the blue train will leave on Wednesday.')
        _say(agent,'Maya says the red train will leave on Sunday.')
        _say(agent,'When does Maya say the red train arrives?')
        assert 'Tuesday' in _say(agent,'And the blue one?')[1]
        assert _say(agent,aside)[1]
        answer = _say(agent,'When does it leave?')[1]
        assert expected in answer and 'Sunday' not in answer
    finally:
        agent.close()


@pytest.mark.parametrize('selection,day', [('The ferry.','Monday'),('Coach.','Thursday')])
def test_competing_new_departures_need_a_subject_selection(selection,day):
    agent = _agent()
    try:
        for text in ['Maya says the red train arrives in London on Friday.',
                     'Maya says the blue train arrives in York on Tuesday.',
                     'When does Maya say the red train arrives?', 'And the blue one?',
                     'Maya says the ferry will leave on Monday.', 'Maya says the coach will leave on Thursday.']:
            assert _say(agent,text)[1]
        assert 'the ferry or the coach' in _say(agent,'When does it leave?')[1]
        answer = _say(agent,selection)[1]
        assert day in answer and selection.lower().strip('.').split()[-1] in answer
        assert not ('Monday' in answer and 'Thursday' in answer)
    finally:
        agent.close()


@pytest.mark.parametrize('reverse', [False,True])
def test_departure_choice_does_not_require_a_previous_question(reverse):
    agent = _agent()
    try:
        events = [('ferry','Monday'),('coach','Thursday')]
        if reverse:
            events.reverse()
        for subject,day in events:
            assert day in _say(agent,f'Maya says the {subject} will leave on {day}.')[1]
        prompt = _say(agent,'When does it leave?')[1]
        assert prompt == f'Do you mean the {events[0][0]} or the {events[1][0]}?'
        answer = _say(agent,'The ferry.')[1]
        assert 'ferry' in answer and 'Monday' in answer and 'Thursday' not in answer
        other = _say(agent,'And the coach?')[1]
        assert 'coach' in other and 'Thursday' in other and 'Monday' not in other
        returned = _say(agent,'And the ferry?')[1]
        assert returned == answer
        assert _say(agent,'What about the coach?')[1] == other
    finally:
        agent.close()


@pytest.mark.parametrize('switch,known', [(False,False),(True,False),(True,True)])
def test_departure_choice_keeps_subject_when_asking_about_arrival(switch,known):
    agent = _agent()
    try:
        _say(agent,'Maya says the ferry arrives in York on Friday.')
        if known:
            _say(agent,'Maya says the coach arrives in London on Sunday.')
        _say(agent,'Maya says the coach will leave on Thursday.')
        _say(agent,'Maya says the ferry will leave on Monday.')
        assert 'coach or the ferry' in _say(agent,'When does it leave?')[1]
        if switch:
            assert 'Monday' in _say(agent,'The ferry.')[1]
            assert 'Thursday' in _say(agent,'And the coach?')[1]
        else:
            assert 'Thursday' in _say(agent,'The coach.')[1]
        answer = _say(agent,'When does it arrive?')[1]
        assert 'Friday' not in answer and 'York' not in answer
        assert ('Sunday' if known else "don't know") in answer
        query = max(agent.s.nodes('SituationQuery'),key=lambda n: agent.s.node(n)['attrs']['turn_sequence'])
        assert agent.s.node(query)['attrs']['topic_key'] == 'coach'
        place = _say(agent,'Where does it arrive?')[1]
        assert 'York' not in place and ('London' if known else "don't know") in place
        if not known:
            assert 'when the coach will arrive' in answer
            assert 'where the coach will arrive' in place
        departure = _say(agent,'When does it leave?')[1]
        assert 'coach' in departure and 'Thursday' in departure and 'Monday' not in departure
    finally:
        agent.close()


@pytest.mark.parametrize('speaker', ['Maya','Ben'])
def test_user_supplies_missing_arrival_for_selected_subject(speaker):
    agent = _agent()
    try:
        for text in ['Maya says the ferry arrives in York on Friday.',
                     'Maya says the coach will leave on Thursday.', 'Maya says the ferry will leave on Monday.',
                     'When does it leave?', 'The coach.']:
            assert _say(agent,text)[1]
        assert "don't know" in _say(agent,'When does it arrive?')[1]
        mid,reply = _say(agent,f'{speaker} says it arrives in London on Saturday.')
        assert reply == f'According to {speaker}, the coach arrives in London on Saturday.'
        claim, = [c for c in agent.s.nodes('Proposition') if agent.s.node(c)['attrs'].get('source_message_id')==mid.value]
        role, = [n for n in agent.inner.neighbours(claim,'expresses_role') if agent.s.node(n)['attrs']['role']=='subject']
        assert agent.s.node(role)['attrs']['value']=='coach'
        anchor, = agent.inner.neighbours(role,'resolved_from_query')
        assert agent.s.node(anchor)['attrs']['unknown_fragment_emitted']==1
        assert 'Saturday' in _say(agent,'When does it arrive?')[1]
        assert 'London' in _say(agent,'Where does it arrive?')[1]
        assert 'York' in _say(agent,'Where does Maya say the ferry arrives?')[1]
    finally:
        agent.close()


def test_short_arrival_answers_are_speaker_evidence_not_reporter_claims():
    agent = _agent()
    try:
        for text in ['Maya says the ferry arrives in York on Friday.',
                     'Maya says the coach will leave on Thursday.', 'Maya says the ferry will leave on Monday.',
                     'When does it leave?', 'The coach.']:
            assert _say(agent,text)[1]
        for question,fragment,detail in [('When does it arrive?', 'On Saturday.', 'Saturday'),
                                         ('Where does it arrive?', 'In London.', 'London')]:
            assert "don't know" in _say(agent,question)[1]
            mid, reply = _say(agent,fragment)
            assert 'the coach' in reply and detail in reply and 'That gives me the' in reply
            claim, = [agent.s.node(c)['attrs'] for c in agent.s.nodes('Proposition')
                      if agent.s.node(c)['attrs'].get('source_message_id')==mid.value]
            assert claim['source_kind']=='speaker' and claim['subject_key']=='coach'
            assert detail in _say(agent,question)[1]
        assert _say(agent,'When does Maya say the coach arrives?')[1] == (
            'I have no report from Maya about when the coach arrives.')
        recalled = _say(agent,'When does it arrive?')[1]
        assert 'Saturday' in recalled and 'Maya' not in recalled and 'Friday' not in recalled
        assert 'York' in _say(agent,'Where does Maya say the ferry arrives?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('aside,live', [('The rain stopped yesterday.',True),
    ('Ben says the coach arrives on Wednesday.',False),
    ('Ben says the ferry arrives on Wednesday.',False)])
def test_short_arrival_fragment_after_an_intervening_statement(aside,live):
    agent = _agent()
    try:
        for text in ['Maya says the coach will leave on Thursday.', 'Maya says the ferry will leave on Monday.',
                     'When does it leave?', 'The coach.', 'When does it arrive?', aside]:
            assert _say(agent,text)[1]
        mid,reply = _say(agent,'On Saturday.')
        recorded = [agent.s.node(c)['attrs'] for c in agent.s.nodes('Proposition')
                    if agent.s.node(c)['attrs'].get('source_message_id')==mid.value]
        if live:
            assert 'coach will arrive on Saturday' in reply
            assert len(recorded)==1 and recorded[0]['source_kind']=='speaker'
            assert 'Saturday' in _say(agent,'When does it arrive?')[1]
        else:
            assert not recorded
            assert 'What will arrive on Saturday?' in reply
            if 'ferry' in aside:
                confirmation = _say(agent,'The coach will arrive in London on Saturday.')[1]
                assert 'coach' in confirmation and 'London' in confirmation and 'Saturday' in confirmation
                assert 'Saturday' in _say(agent,'When does the coach arrive?')[1]
                assert 'Wednesday' in _say(agent,'When does Ben say the ferry arrives?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('lesson,old,accepted', [('On Saturday.','Saturday',True),
    ('On Saturday.','Friday',False),('Ben says it arrives on Saturday.','Saturday',False)])
def test_correct_short_event_answer_only_with_matching_speaker_evidence(lesson,old,accepted):
    agent = _agent()
    try:
        for text in ['Maya says the coach will leave on Thursday.', 'Maya says the ferry will leave on Monday.',
                     'When does it leave?', 'The coach.', 'When does it arrive?', lesson]:
            assert _say(agent,text)[1]
        assert 'Saturday' in _say(agent,'When does it arrive?')[1]
        mid,reply = _say(agent,f'Actually, on Sunday, not {old}.')
        assert ('Thanks for the correction' if accepted else 'can’t match') in reply
        edited = [c for c in agent.s.nodes('Proposition') if agent.s.node(c)['attrs'].get('source_message_id')==mid.value]
        assert len(edited)==int(accepted)
        if accepted:
            prior, = agent.inner.neighbours(edited[0],'situation_supersedes')
            assert agent.s.node(prior)['attrs']['time_value']=='saturday'
        recalled = _say(agent,'When does it arrive?')[1]
        assert ('Sunday' if accepted else 'Saturday') in recalled
    finally:
        agent.close()


def test_first_person_event_recall_does_not_borrow_a_reporter():
    agent = _agent()
    try:
        assert _say(agent,'Ben says the coach arrives on Tuesday.')[1]
        for modifier in ('', 'originally '):
            reply = _say(agent,f'When did I {modifier}say the coach would arrive?')[1]
            assert 'report from you' in reply and 'Tuesday' not in reply
        assert _say(agent,'The coach will arrive on Saturday.')[1]
        for modifier in ('', 'originally '):
            reply = _say(agent,f'When did I {modifier}say the coach would arrive?')[1]
            assert 'Saturday' in reply and 'Tuesday' not in reply
        assert 'Tuesday' in _say(agent,'When does Ben say the coach arrives?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('wh,mine,theirs', [('When','Saturday','Tuesday'),('Where','London','York')])
def test_event_reporter_switch_preserves_subject_and_focus(wh,mine,theirs):
    agent = _agent()
    try:
        for text in ['Ben says the coach arrives in York on Tuesday.',
                     'Ben says the ferry arrives in Paris on Friday.',
                     'The coach will arrive in London on Saturday.']:
            assert _say(agent,text)[1]
        assert mine in _say(agent,f'{wh} did I say the coach would arrive?')[1]
        for text,expected in [('What about Ben?',theirs),('What about me?',mine)]:
            reply = _say(agent,text)[1]
            assert expected in reply and 'coach' in reply and 'ferry' not in reply
            query = list(agent.s.nodes('SituationQuery'))[-1]
            assert agent.s.node(query)['attrs']['focus_primary']==('time' if wh=='When' else 'place')
            claim, = agent.inner.neighbours(query,'situation_answer_claim')
            assert agent.s.node(claim)['attrs']['source_key']==('ben' if expected==theirs else 'speaker')
    finally:
        agent.close()


def test_reporter_switch_cites_only_the_requested_separate_event_field():
    agent = _agent()
    try:
        messages = {}
        for text,detail,other in [('Ben says the coach arrives on Tuesday.', 'Tuesday','York'),
                                  ('Ben says the coach arrives in York.', 'York','Tuesday'),
                                  ('The coach will arrive on Saturday.', 'Saturday','London'),
                                  ('The coach will arrive in London.', 'London','Saturday')]:
            mid,reply = _say(agent,text)
            assert detail in reply and other not in reply
            messages[detail] = mid.value
        for wh,mine,theirs in [('Where','London','York'),('When','Saturday','Tuesday')]:
            for question,detail in [(f'{wh} did I say the coach would arrive?',mine),
                                    ('What about Ben?',theirs),('What about me?',mine)]:
                reply = _say(agent,question)[1]
                assert [word for word in messages if word in reply] == [detail]
                query = list(agent.s.nodes('SituationQuery'))[-1]
                claim, = agent.inner.neighbours(query,'situation_answer_claim')
                assert agent.s.node(claim)['attrs']['source_message_id'] == messages[detail]
    finally:
        agent.close()


@pytest.mark.parametrize('wh,supplied,other,missing', [
    ('When','in London','on Tuesday','time'), ('Where','on Saturday','in York','location')])
def test_first_person_partial_event_reports_name_only_the_known_field(wh,supplied,other,missing):
    agent = _agent()
    try:
        assert _say(agent,f'Ben says the coach arrives {other}.')[1]
        assert _say(agent,f'The coach will arrive {supplied}.')[1]
        reply = _say(agent,f'{wh} did I say the coach would arrive?')[1]
        assert supplied in reply and other not in reply and f'but not the {missing}' in reply
        assert other in _say(agent,'What about Ben?')[1]
        assert _say(agent,'What about me?')[1] == reply
        q = list(agent.s.nodes('SituationQuery'))[-1]
        assert not list(agent.inner.neighbours(q,'situation_answer_claim'))
        added = 'On Friday' if wh=='When' else 'In Paris'
        mid,receipt = _say(agent,added+'.')
        assert added.lower() in receipt.lower() and supplied not in receipt
        answer = _say(agent,f'{wh} did I say the coach would arrive?')[1]
        assert added.lower() in answer.lower() and supplied not in answer and other not in answer
        claim, = agent.inner.neighbours(list(agent.s.nodes('SituationQuery'))[-1],'situation_answer_claim')
        assert agent.s.node(claim)['attrs']['source_message_id']==mid.value
        assert other in _say(agent,'What about Ben?')[1]
        assert not list(agent.inner.neighbours(q,'situation_answer_claim'))
    finally:
        agent.close()


@pytest.mark.parametrize('lookup', [False,True])
def test_correct_filled_detail_preserves_separate_location_and_reporter(lookup):
    agent = _agent()
    try:
        question = 'When did I say the coach would arrive?'
        assert _say(agent,'Ben says the coach arrives on Tuesday.')[1]
        place, _ = _say(agent,'The coach will arrive in London.')
        assert 'not the time' in _say(agent,question)[1]
        supplied, _ = _say(agent,'On Saturday.')
        if lookup:
            assert 'Saturday' in _say(agent,question)[1]
        edit,reply = _say(agent,'Actually, on Sunday, not Saturday.')
        assert 'Sunday' in reply and 'London' not in reply
        revised, = [c for c in agent.s.nodes('Proposition') if agent.s.node(c)['attrs'].get('source_message_id')==edit.value]
        old, = agent.inner.neighbours(revised,'situation_supersedes')
        assert agent.s.node(old)['attrs']['source_message_id']==supplied.value
        assert 'Sunday' in _say(agent,question)[1]
        assert 'Tuesday' in _say(agent,'What about Ben?')[1]
        assert 'London' in _say(agent,'Where did I say the coach would arrive?')[1]
        cited, = agent.inner.neighbours(list(agent.s.nodes('SituationQuery'))[-1],'situation_answer_claim')
        assert agent.s.node(cited)['attrs']['source_message_id']==place.value
    finally:
        agent.close()


@pytest.mark.parametrize('fragment,wh,accepted', [('Saturday.','When',True),
    ('Saturday?', 'When',False), ('“Saturday.”','When',False), ('Saturday.', 'Where',False),
    ('London.', 'Where',True), ('London?', 'Where',False), ('“London.”','Where',False), ('Paris.', 'When',False)])
def test_bare_event_detail_only_fills_a_matching_open_slot(fragment,wh,accepted):
    agent = _agent()
    try:
        known = 'in London' if wh=='When' else 'on Monday'
        assert _say(agent,f'The workshop will start {known}.')[1]
        question = f'{wh} did I say the workshop would start?'
        assert 'but not' in _say(agent,question)[1]
        mid,reply = _say(agent,fragment)
        claims = [agent.s.node(c)['attrs'] for c in agent.s.nodes('Proposition')
                  if agent.s.node(c)['attrs'].get('source_message_id')==mid.value]
        assert len(claims)==int(accepted)
        if accepted:
            field,prep,old,new = (('time','on','Saturday','Sunday') if wh=='When'
                                  else ('place','in','London','Paris'))
            assert claims[0][field+'_value']==old.lower() and f'{prep} {old}' in reply
            assert new in _say(agent,f'Actually, {prep} {new}, not {old}.')[1]
            assert new in _say(agent,question)[1]
            assert old in _say(agent,f'{wh} did I originally say the workshop would start?')[1]
    finally:
        agent.close()


def test_workshop_partial_report_retains_speaker_and_revision_history():
    agent = _agent()
    try:
        question = 'When did I say the workshop would start?'
        for text in ['Ben says the workshop starts on Tuesday.', 'The workshop will start in London.',question]:
            assert _say(agent,text)[1]
        assert _say(agent,'On Saturday.')[1] == 'That gives me the time: The workshop will start on Saturday.'
        assert 'Sunday' in _say(agent,'Actually, on Sunday, not Saturday.')[1]
        assert _say(agent,question)[1] == 'You said: The workshop will start on Sunday.'
        assert 'Tuesday' in _say(agent,'What about Ben?')[1]
        assert 'London' in _say(agent,'Where did I say the workshop would start?')[1]
        assert _say(agent,'When did I originally say the workshop would start?')[1] == (
            'Earlier, you said: The workshop will start on Saturday.')
    finally:
        agent.close()


def test_missing_event_reporter_does_not_redirect_to_other_vehicle():
    agent = _agent()
    try:
        for text in ['Ben says the ferry arrives in Paris on Friday.',
                     'The coach will arrive in London on Saturday.',
                     'When did I say the coach would arrive?']:
            assert _say(agent,text)[1]
        assert _say(agent,'What about Ben?')[1] == 'I have no report from Ben about when the coach would arrive.'
        assert 'Saturday' in _say(agent,'What about me?')[1]
    finally:
        agent.close()


def test_supplied_day_can_be_corrected_twice_without_intermediate_lookup():
    agent = _agent()
    try:
        for text in ['Maya says the coach will leave on Thursday.', 'Maya says the ferry will leave on Monday.',
                     'When does it leave?', 'The coach.', 'When does it arrive?', 'On Saturday.']:
            assert _say(agent,text)[1]
        gap = list(agent.s.nodes('SituationQuery'))[-1]
        rejected, reply = _say(agent,'Actually, on Sunday, not Tuesday.')
        assert 'can’t match' in reply
        assert not any(agent.s.node(c)['attrs'].get('source_message_id') == rejected.value
                       for c in agent.s.nodes('Proposition'))
        for old, new in [('Saturday', 'Sunday'), ('Sunday', 'Friday')]:
            mid, reply = _say(agent,f'Actually, on {new}, not {old}.')
            assert 'Thanks for the correction' in reply and new in reply
            claim, = [c for c in agent.s.nodes('Proposition')
                      if agent.s.node(c)['attrs'].get('source_message_id') == mid.value]
            prior, = agent.inner.neighbours(claim,'situation_supersedes')
            assert agent.s.node(prior)['attrs']['time_value'] == old.lower()
        assert not list(agent.inner.neighbours(gap,'situation_answer_claim'))
        reply = _say(agent,'When does it arrive?')[1]
        assert 'Friday' in reply and 'Sunday' not in reply
        previous = _say(agent,'When did I say the coach would arrive before my last correction?')[1]
        assert 'Sunday' in previous and 'Saturday' not in previous and 'Friday' not in previous
        cited, = agent.inner.neighbours(list(agent.s.nodes('SituationQuery'))[-1],'situation_prior_answer_claim')
        assert cited == prior
        first = _say(agent,'And originally?')[1]
        assert 'Saturday' in first and 'Sunday' not in first and 'Maya' not in first
        assert _say(agent,'The clouds cleared yesterday.')[1]
        current = _say(agent,'And now?')[1]
        assert 'Friday' in current and 'Saturday' not in current and 'Maya' not in current
        original = _say(agent,'When did I originally say the coach would arrive?')[1]
        assert 'Saturday' in original and 'Friday' not in original
    finally:
        agent.close()


def test_departure_followup_uses_the_offered_lineage_only():
    agent = _agent()
    try:
        _say(agent,'Maya says the coach will leave on Thursday.')
        _say(agent,'Maya says the ferry will leave on Monday.')
        assert 'coach or the ferry' in _say(agent,'When does it leave?')[1]
        assert 'Monday' in _say(agent,'The ferry.')[1]
        _say(agent,'Correction: Maya says the coach will leave on Wednesday, not Thursday.')
        _say(agent,'Correction: Maya says the coach will leave on Tuesday, not Wednesday.')
        _say(agent,'Ben says the coach will leave on Friday.')
        _say(agent,'Maya says the coach will leave on Saturday.')
        assert _say(agent,'And the coach?')[1] == 'Maya says the coach will leave on Tuesday.'
        assert 'Monday' in _say(agent,'And the ferry?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('other', ['train','bus'])
def test_sibling_switch_after_pronoun_uses_the_cited_reporter(other):
    agent = _agent()
    try:
        for text in [f'Maya says the red {other} arrives in London on Friday.',
                     f'Maya says the blue {other} arrives in York on Tuesday.',
                     f'Maya says the blue {other} will leave on Wednesday.',
                     f'Maya says the red {other} will leave on Sunday.',
                     f'Ben says the red {other} will leave on Thursday.']:
            assert _say(agent,text)[1]
        assert 'Friday' in _say(agent,f'When does Maya say the red {other} arrives?')[1]
        assert 'Tuesday' in _say(agent,'And the blue one?')[1]
        assert 'Wednesday' in _say(agent,'When does it leave?')[1]
        red = _say(agent,'And the red one?')[1]
        assert 'Maya' in red and 'Sunday' in red and 'Thursday' not in red
        where = _say(agent,'Where does it arrive?')[1]
        assert 'London' in where and 'York' not in where
        explicit = _say(agent,f'When does Ben say the red {other} leaves?')[1]
        assert 'Ben' in explicit and 'Thursday' in explicit and 'Sunday' not in explicit
        assert "don't know" in _say(agent,f'When does Ben say the blue {other} leaves?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('joint', [True,False])
def test_arrival_correction_keeps_only_a_jointly_reported_location(joint):
    agent = _agent()
    try:
        if not joint:
            _say(agent, 'Maya says the train arrives in London.')
        original, _ = _say(agent, 'Maya says the train arrives' + (' in London' if joint else '') + ' on Friday.')
        _say(agent, 'Ben says the train arrives in York on Friday.')
        answer = _say(agent, 'Correction: Maya says the train arrives on Monday, not Friday.')[1]
        assert 'Monday' in answer and 'York' not in answer and ('London' in answer) == joint
        current = _say(agent,'When does Maya say the train arrives?')[1]
        assert 'Monday' in current and 'Friday' not in current and ('London' in current) == joint
        if joint:
            assert 'London' in _say(agent,'Where does Maya say the train arrives?')[1]
            corrected, = [c for c in agent.s.nodes('Proposition') if agent.s.node(c)['attrs'].get('time_value') == 'monday']
            place, = [r for r in agent.inner.neighbours(corrected,'expresses_role') if agent.s.node(r)['attrs']['role']=='place']
            assert agent.s.node(place)['attrs']['message_id'] == original.value
    finally:
        agent.close()


def test_history_selection_survives_an_answered_question_about_another_topic():
    agent = _agent()
    try:
        for text in ['Nora says the rehearsal is on Monday.',
                     'Maya says Julia lent the flute to David on Friday.',
                     'Correction: Maya says Julia lent the flute to Helen, not David.',
                     'Ben says Julia lent the flute to Helen on Sunday.']:
            assert _say(agent, text)[1]
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'Monday' in _say(agent, 'When does Nora say the rehearsal is?')[1]
        assert 'David on Friday' in _say(agent, 'Maya.')[1]
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'Ben' in _say(agent, 'Ben.')[1]
        _say(agent, 'Maya.')
        offers = sorted((agent.s.node(q)['attrs'] for q in agent.s.nodes('SituationQuery')
                         if agent.s.node(q)['attrs'].get('history_offer')),
                        key=lambda q: q['turn_sequence'])
        assert [q['history_offer'] for q in offers] == ['resolved', 'pending', 'resolved']
    finally:
        agent.close()


@pytest.mark.parametrize('switch', ['And Ben?', 'What about Ben?'])
def test_history_reporter_switch_keeps_the_original_question(switch):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Ben says Julia lent the flute to Helen on Sunday.')
        assert 'Which report' in _say(agent, 'Who borrowed the flute before Helen?')[1]
        assert 'David' in _say(agent, 'Maya.')[1]
        missing = _say(agent, switch)[1]
        assert 'no earlier matching report' in missing and 'Ben' in missing and 'David' not in missing
        earlier = _say(agent, 'And Maya?')[1]
        assert 'David on Friday' in earlier and 'separate loan' in earlier
    finally:
        agent.close()


def test_direct_history_switch_uses_each_reporters_own_predecessor():
    agent = _agent()
    try:
        for speaker, prior, day in [('Maya', 'David', 'Friday'), ('Ben', 'Grace', 'Sunday')]:
            _say(agent, f'{speaker} says Julia lent the flute to {prior} on {day}.')
            _say(agent, f'Correction: {speaker} says Julia lent the flute to Helen, not {prior}.')
        assert 'David on Friday' in _say(agent, 'Who does Maya say borrowed the flute before Helen?')[1]
        ben = _say(agent, 'And Ben?')[1]
        assert 'Grace on Sunday' in ben and 'David' not in ben and 'Helen' not in ben
        maya = _say(agent, 'What about Maya?')[1]
        assert 'David on Friday' in maya and 'Grace' not in maya
        assert 'Helen' in _say(agent, 'Who does Ben say borrowed the flute?')[1]
    finally:
        agent.close()


def test_history_switch_does_not_substitute_a_current_report_on_another_date():
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Ben says Julia lent the flute to Grace on Sunday.')
        _say(agent, 'Correction: Ben says Julia lent the flute to Helen, not Grace.')
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute on Friday before Helen?')[1]
        missing = _say(agent, 'What about Ben?')[1]
        assert 'no matching report from Ben' in missing and 'Friday' in missing and 'Sunday' not in missing
        explanation = _say(agent, 'How do you know?')[1]
        assert 'Ben' in explanation and 'Sunday' in explanation and 'friday' in explanation.lower()
        assert 'Maya' not in explanation and 'David' not in explanation
        sunday = _say(agent, 'And on Sunday?')[1]
        assert 'Ben' in sunday and 'Grace on Sunday' in sunday and 'David' not in sunday
        missing = _say(agent, 'And Maya?')[1]
        assert 'no matching report from Maya' in missing and 'Sunday' in missing
        assert 'David on Friday' in _say(agent, 'What about Friday?')[1]
        assert 'David on Friday' in _say(agent, 'And Maya?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('day,expected', [('Sunday', 'Grace on Sunday'), ('Monday', 'no earlier matching report')])
def test_switched_history_prompt_selects_only_the_new_speakers_dates(day, expected):
    agent = _agent()
    try:
        for text in ['Maya says Julia lent the flute to David on Friday.',
                     'Correction: Maya says Julia lent the flute to Helen, not David.',
                     'Ben says Julia lent the flute to Grace on Sunday.',
                     'Correction: Ben says Julia lent the flute to Helen, not Grace.',
                     'Ben says Julia lent the flute to Helen on Monday.']:
            assert _say(agent, text)[1]
        assert 'David' in _say(agent, 'Who does Maya say borrowed the flute before Helen?')[1]
        assert 'Which date' in _say(agent, 'What about Ben?')[1]
        assert 'doesn’t match' in _say(agent, 'On Friday.')[1]
        reply = _say(agent, f'On {day}.')[1]
        assert expected in reply and 'Ben' in reply and 'David' not in reply
        returned = _say(agent, 'And Maya?')[1]
        assert returned.count('David on Friday') == 1
        turn = max(agent.s.nodes('SituationTurn'), key=lambda n: agent.s.node(n)['attrs']['turn_sequence'])
        assert len(list(agent.inner.neighbours(turn, 'situation_fragment'))) == 1
    finally:
        agent.close()


@pytest.mark.parametrize('direct', [True, False])
def test_explain_historical_recipient_uses_the_selected_revision_pair(direct):
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Rachel, not Helen.')
        _say(agent, 'Ben says Julia lent the flute to Helen on Sunday.')
        if direct:
            _say(agent, 'Who does Maya say borrowed the flute before Helen?')
        else:
            _say(agent, 'Who borrowed the flute before Helen?')
            _say(agent, 'Maya.')
        answer = _say(agent, 'How do you know?')[1]
        assert 'Maya' in answer and 'replaced David with Helen' in answer
        assert 'Rachel' not in answer and 'Ben' not in answer
        turn = max(agent.s.nodes('SituationTurn'), key=lambda n: agent.s.node(n)['attrs']['turn_sequence'])
        result, = agent.inner.neighbours(turn, 'explains_history')
        previous, = agent.inner.neighbours(result, 'history_predecessor')
        version, = agent.inner.neighbours(result, 'selected_history_version')
        assert list(agent.inner.neighbours(version, 'situation_supersedes')) == [previous]
    finally:
        agent.close()


def test_history_miss_does_not_pick_one_of_two_other_dates():
    agent = _agent()
    try:
        for text in ['Maya says Julia lent the flute to David on Friday.',
                     'Correction: Maya says Julia lent the flute to Helen, not David.',
                     'Ben says Julia lent the flute to Helen on Sunday.',
                     'Ben says Julia lent the flute to Helen on Monday.',
                     'Who does Maya say borrowed the flute on Friday before Helen?', 'And Ben?']:
            assert _say(agent, text)[1]
        explanation = _say(agent, 'How do you know?')[1]
        assert 'Ben' in explanation and 'Friday' in explanation
        assert 'Sunday' not in explanation and 'Monday' not in explanation
        dates = _say(agent, 'Which days did Ben mention?')[1]
        assert 'Ben' in dates and 'Friday' not in dates
        assert dates.count('Sunday') == dates.count('Monday') == 1
        assert 'no earlier matching report' in _say(agent, 'And on Sunday?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('days,admit', [(('Sunday','Monday'),True), (('Monday','Sunday'),True),
                                        (('Sunday','Monday'),False)])
def test_learned_position_selects_the_spoken_history_day(days, admit):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'),agent.agent)
        if admit:
            for first, second in [('ivy','kim'),('kim','ivy')]:
                ev = agent.s.add_node('ChoiceFeedback', dict(first=first,second=second,selected=second,phrase='the dax'))
                agent.inner.add_edge(agent.agent,'choice_feedback',ev)
            agent.inner.run_rules()
        _say(agent, 'Maya says Julia lent the flute to Helen on Friday.')
        for day in days:
            name = 'Grace' if day == 'Sunday' else 'David'
            _say(agent, f'Ben says Julia lent the flute to {name} on {day}.')
            _say(agent, f'Correction: Ben says Julia lent the flute to Helen on {day}, not {name}.')
        _say(agent, 'Who does Maya say borrowed the flute on Friday before Helen?')
        _say(agent, 'And Ben?')
        listed = _say(agent, 'Which days did Ben mention?')[1]
        assert listed.index(days[0]) < listed.index(days[1])
        reply = _say(agent, 'The dax.')[1]
        if not admit:
            assert 'name the date' in reply
            reply = _say(agent, f'On {days[1]}.')[1]
        assert days[1] in reply and days[0] not in reply
        assert ('Grace' if days[1] == 'Sunday' else 'David') in reply
    finally:
        agent.close()


@pytest.mark.parametrize('aside,live', [('The rain stopped yesterday.',True), ('Never mind.',False),
    ('When does Nora say the rehearsal is?',True),
    ('When does she say the exhibition opens?',False),
    ('Ben says Julia lent the violin to Grace on Wednesday.',True),
    ('Ben says Julia gave the flute to Helen on Wednesday.',True),
    ('Nora says Julia lent the flute to Helen on Wednesday.',True),
    ('Ben says Julia lent the flute to Helen on Wednesday.',False), ('On Sunday.',False)])
def test_history_date_list_survives_only_compatible_interruptions(aside,live):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'),agent.agent)
        for first, second in [('ivy','kim'),('kim','ivy')]:
            ev = agent.s.add_node('ChoiceFeedback', dict(first=first,second=second,selected=second,phrase='the dax'))
            agent.inner.add_edge(agent.agent,'choice_feedback',ev)
        agent.inner.run_rules()
        for text in ['Nora says the rehearsal is on Tuesday.',
                     'Maya says Julia lent the flute to Helen on Friday.',
                     'Ben says Julia lent the flute to Helen on Sunday.',
                     'Ben says Julia lent the flute to David on Monday.',
                     'Correction: Ben says Julia lent the flute to Helen on Monday, not David.',
                     'Who does Maya say borrowed the flute on Friday before Helen?', 'And Ben?']:
            _say(agent,text)
        assert 'on Sunday and on Monday' in _say(agent,'Which days did Ben mention?')[1]
        if 'exhibition' in aside:
            assert 'Tuesday' in _say(agent, 'Laura says the exhibition opens on Tuesday.')[1]
            assert 'Thursday' in _say(agent, 'Emma says the exhibition opens on Thursday.')[1]
        interruption = _say(agent,aside)[1]
        assert interruption
        reply = _say(agent,'The dax.')[1]
        turn = max(agent.s.nodes('SituationTurn'),key=lambda n: agent.s.node(n)['attrs']['turn_sequence'])
        assert bool(list(agent.inner.neighbours(turn,'selected_history_version'))) == live
        if live:
            assert 'David on Monday' in reply
        elif 'exhibition' in aside:
            assert 'Laura or Emma' in interruption
            assert 'Thursday' in reply and 'Monday' not in reply
        else:
            assert 'no longer open' in reply and 'David' not in reply
    finally:
        agent.close()


def test_missing_history_explanation_stays_with_the_selected_speaker():
    agent = _agent()
    try:
        _say(agent, 'Maya says Julia lent the flute to David on Friday.')
        _say(agent, 'Correction: Maya says Julia lent the flute to Helen, not David.')
        _say(agent, 'Ben says Julia lent the flute to Helen on Sunday.')
        _say(agent, 'Who borrowed the flute before Helen?')
        assert 'no earlier matching report' in _say(agent, 'Ben.')[1]
        reason = _say(agent, 'How do you know?')[1]
        assert 'Ben' in reason and 'Helen' in reason and 'Sunday' in reason
        assert 'doesn’t rule out an earlier loan' in reason and 'David' not in reason
        assert 'David on Friday' in _say(agent, 'And Maya?')[1]
        assert 'replaced David with Helen' in _say(agent, 'Why?')[1]
        assert 'no earlier matching report' in _say(agent, 'And Ben?')[1]
    finally:
        agent.close()


def test_who_said_it_filters_by_requested_detail_and_retains_revision():
    agent = _agent()
    try:
        _say(agent, 'Emma says the concert is in the hall on Tuesday.')
        _say(agent, 'Emma says the concert is in the garden on Friday.')
        _say(agent, 'Where does Emma say the concert is on Tuesday?')
        _say(agent, 'Nora says the concert is in the park on Friday.')
        _say(agent, 'And on Friday?')
        assert _say(agent, 'Who said it was in the park?')[1] == 'Nora says the concert is on Friday in the park.'
        assert _say(agent, 'Who said it was on Tuesday?')[1] == 'Emma says the concert is on Tuesday in the hall.'
        _say(agent, 'Correction: Nora says the concert is in the studio, not the park.')
        reply = _say(agent, 'Who said it was in the park?')[1]
        assert 'Earlier, Nora said' in reply and 'park' in reply and 'Nora now says' in reply and 'studio' in reply
        assert 'Emma' not in reply
    finally:
        agent.close()


def test_past_reporters_include_revisions_even_when_another_still_matches():
    agent = _agent()
    past = 'Who said the concert was in the park?'
    present = 'Who says the concert is in the park?'
    try:
        _say(agent, 'Nora says the concert is in the park on Friday.')
        _say(agent, 'Correction: Nora says the concert is in the studio, not the park.')
        assert 'no matching report' in _say(agent, present)[1]
        _say(agent, 'Emma says the concert is in the park on Friday.')
        reply = _say(agent, past)[1]
        assert 'Emma says' in reply and 'Earlier, Nora said' in reply and 'studio' in reply
        assert _say(agent, present)[1] == 'Emma says the concert is on Friday in the park.'
        _say(agent, 'Correction: Emma says the concert is in the hall, not the park.')
        reply = _say(agent, past)[1]
        assert 'Earlier, Emma said' in reply and 'Earlier, Nora said' in reply
        assert 'no matching report' in _say(agent, present)[1]
        _say(agent, 'Correction: Nora says the concert is in the park, not the studio.')
        reply = _say(agent, past)[1]
        assert reply.count('Nora') == 1 and 'studio' not in reply and 'Earlier, Emma said' in reply
    finally:
        agent.close()


def test_venue_followups_keep_spatial_relation_and_reporter():
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall on Tuesday.',
                     'Emma says the concert is in the garden on Friday.',
                     'Nora says the concert is in the garden on Monday.',
                     'Nora says the concert is outside the garden on Sunday.'):
            _say(agent, text)
        assert 'Tuesday' in _say(agent, 'When does Emma say the concert is in the hall?')[1]
        assert 'Friday' in _say(agent, 'And in the garden?')[1]
        assert 'from Emma for the concert outside the garden' in _say(agent, 'And outside the garden?')[1]
        reply = _say(agent, 'What about Nora?')[1]
        assert 'Sunday' in reply and 'Monday' not in reply
        assert 'Monday' in _say(agent, 'And in the garden?')[1]
    finally:
        agent.close()


def test_rejected_location_is_not_an_object_after_short_replacement():
    agent = _agent()
    try:
        for text in ('Emma says the concert is in the hall.', 'Olivia says the concert is in the garden.',
                     'Correction: Emma says the concert is in the park, not the garden.'):
            _say(agent, text)
        for text in ('Replace the hall.', 'Where does Emma say the concert is?'):
            reply = _say(agent, text)[1]
            assert 'concert is in the park' in reply and 'garden' not in reply
        current, = [n for n in agent.inner.neighbours(agent.agent,'situation_claim')
                    if agent.s.node(n)['attrs'].get('place_value') == 'park']
        assert not agent.s.node(current)['attrs'].get('object_key')
        assert 'garden' in _say(agent, 'Where does Olivia say the concert is?')[1]
    finally:
        agent.close()


def test_learned_selection_survives_aside_but_not_a_newer_resolved_offer():
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'), agent.agent)
        for first, second in [('ivy', 'kim'), ('kim', 'ivy')]:
            event = agent.s.add_node('ChoiceFeedback', dict(first=first, second=second,
                                     selected=second, phrase='the dax'))
            agent.inner.add_edge(agent.agent, 'choice_feedback', event)
        agent.inner.run_rules()
        _say(agent, 'Laura says the exhibition opens on Tuesday.')
        _say(agent, 'Emma says the exhibition opens on Sunday.')
        question = 'When does she say the exhibition opens?'
        assert 'Laura or Emma?' in _say(agent, question)[1]
        for mention in ('“The dax.”', '"Emma"'):
            assert 'Sunday' not in (_say(agent, mention)[1] or '')
        assert 'Tuesday' in _say(agent, 'I meant “Laura”.')[1]
        assert 'Laura or Emma?' in _say(agent, question)[1]
        assert 'Sunday' not in (_say(agent, '“I meant Emma.”')[1] or '')
        assert 'Sunday' in _say(agent, 'I meant “Emma”.')[1]
        assert 'Laura or Emma?' in _say(agent, question)[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert 'Sunday' in _say(agent, 'The dax.')[1]
        assert 'Laura or Emma?' in _say(agent, question)[1]
        _say(agent, 'Alice says the toolbox is in the pantry.')
        _say(agent, 'Grace says the toolbox is in the shed.')
        assert 'Alice or Grace?' in _say(agent, 'Where does she say the toolbox is?')[1]
        assert 'shed' in _say(agent, 'The dax.')[1]
        _, check = _say(agent, 'The dax.')
        assert 'Alice or Grace' in check and 'different pair?' in check
        assert 'Sunday' not in check and 'shed' not in check
        assert 'pantry' in _say(agent, 'Alice.')[1]
        assert 'Laura or Emma?' in _say(agent, question)[1]
        assert 'leave that question' in _say(agent, 'Never mind.')[1]
        for selection in ('The dax.', 'Emma.'):
            assert 'Sunday' not in (_say(agent, selection)[1] or '')
        assert 'Sunday' in _say(agent, 'When does Emma say the exhibition opens?')[1]
        assert 'Laura or Emma?' in _say(agent, question)[1]
        _say(agent, 'Laura said never mind.')
        _say(agent, '“Never mind.”')
        assert 'Sunday' in _say(agent, 'The dax.')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('choice', ['The latter.', 'I meant the latter.'])
def test_repaired_choices_need_admission_and_transfer_by_order_not_name(choice):
    from substrate.seed_loader import manifest_for
    agent = _agent()
    try:
        agent.inner.load_seed_manifest(manifest_for('situation_choice_learning'), agent.agent)
        for first, second in [('Laura', 'Emma'), ('Emma', 'Laura')]:
            for text in (f'{first} says the exhibition opens on Tuesday.',
                         f'{second} says the exhibition opens on Sunday.',
                         'When does she say the exhibition opens?', 'The latter.',
                         f'I meant {second}.'):
                _, reply = _say(agent, text, session_id=first)
            assert second in reply and 'Sunday' in reply
        events = list(agent.s.nodes('ChoiceFeedback'))
        assert len(events) == 2
        assert not list(agent.inner.neighbours(agent.agent, 'choice_feedback'))
        for session in ('before', 'after'):
            for text in ('Julia says the tour starts on Friday.',
                         'Sarah says the tour starts on Monday.',
                         'When does she say the tour starts?', choice):
                _, reply = _say(agent, text, session_id=session)
            if session == 'before':
                assert 'Julia or Sarah?' in reply and 'Monday' not in reply
                for event in events:
                    agent.inner.add_edge(agent.agent, 'choice_feedback', event)
                agent.inner.run_rules()
            else:
                assert 'Sarah' in reply and 'Monday' in reply and 'Sunday' not in reply
        for text in ('Julia says the tour starts on Friday.',
                     'Sarah says the tour starts on Monday.',
                     'When does she say the tour starts?', 'I did not mean the latter.'):
            _, reply = _say(agent, text, session_id='negative')
        assert reply and '?' in reply and 'Monday' not in reply and 'Friday' not in reply
        _, resolved = _say(agent, 'I meant Julia.', session_id='negative')
        assert 'Friday' in resolved and 'Monday' not in resolved
        assert len(list(agent.s.nodes('ChoiceFeedback'))) == 2
    finally:
        agent.close()


def test_contrast_and_uncertainty_are_local_to_the_requested_topic():
    agent = _agent()
    try:
        for text in ('Clara says the lantern is in the tower.',
                     'Diana says the lantern is in the cottage.',
                     'Clara says the compass is in the barn.',
                     'Diana says the compass is in the kitchen.'):
            _say(agent, text)
        for topic, places in [('compass', {'barn', 'kitchen'}), ('lantern', {'tower', 'cottage'})]:
            for question in (f'Explain the disagreement about the {topic}.',
                             f'Can you explain the disagreement about the {topic}?',
                             f'Where is the {topic} actually?'):
                _, reply = _say(agent, question)
                assert reply and "can't" in reply
                assert {x for x in ('tower', 'cottage', 'barn', 'kitchen') if x in reply} == places
        _, unrelated = _say(agent, 'Explain the disagreement about the luggage.')
        assert not unrelated
        _, missing = _say(agent, 'Can you explain the disagreement about the luggage?')
        assert missing and "can't" in missing and 'lantern' not in missing and 'compass' not in missing
        _, summary = _say(agent, 'Can you summarize what Clara said about the lantern?')
        assert 'tower' in summary and 'Diana' not in summary and 'compass' not in summary
    finally:
        agent.close()


def test_single_name_does_not_answer_two_pending_topics():
    agent = _agent()
    try:
        for text in ('Clara says the lantern is in the tower.',
                     'Diana says the lantern is in the cottage.',
                     'Clara says the compass is in the barn.',
                     'Diana says the compass is in the kitchen.'):
            _say(agent, text)
        for topic in ('compass', 'lantern'):
            _, ask = _say(agent, f'Where does she say the {topic} is?')
            assert 'Clara or Diana?' in ask
        _, reply = _say(agent, 'Clara.')
        assert 'tower' in reply and 'barn' not in reply and 'compass' not in reply
        resolved = [agent.s.node(n)['attrs']['context_topic_key']
                    for n in agent.s.nodes('SituationClarification')
                    if agent.s.node(n)['attrs']['status'] == 'resolved']
        assert resolved == ['lantern']
        _, answer = _say(agent, 'Where does Diana say the compass is?')
        assert 'kitchen' in answer and 'tower' not in answer
    finally:
        agent.close()


def test_source_switch_inherits_property_but_open_request_keeps_both():
    agent = _agent()
    try:
        for text in ('Nora says the tour lasts six hours.', 'Nora says the tour costs fifty pounds.',
                     'Omar says the tour lasts three hours.', 'Omar says the tour costs forty pounds.'):
            _say(agent, text)
        for question, expected in (
            ('How much does Nora say the tour costs?', {'fifty'}),
            ('And what does Omar say?', {'forty'}),
            ('How long does Nora say the tour lasts?', {'six'}),
            ('And what does Omar say?', {'three'}),
            ('What does Nora say about the tour?', {'fifty', 'six'}),
        ):
            _, reply = _say(agent, question)
            assert reply and set(reply.split()) & {'six', 'three', 'forty', 'fifty'} == expected
        _, missing = _say(agent, 'When does Nora say the tour begins?')
        assert "don't know" in missing
        _, missing = _say(agent, 'When does the tour begin?')
        assert "don't know" in missing and 'pounds' not in missing and 'hours' not in missing
        for question, wanted, excluded in (
            ('How much does the tour actually cost?', 'pounds', 'hours'),
            ('How long does the tour actually last?', 'hours', 'pounds'),
        ):
            _, answer = _say(agent, question)
            assert wanted in answer and excluded not in answer and "can't verify" in answer
        _, summary = _say(agent, 'Can you explain the disagreement about the tour?')
        for source, duration, price in [('Nora', 'six', 'fifty'), ('Omar', 'three', 'forty')]:
            assert f'{source} says the tour lasts {duration} hours' in summary
            assert f'{source} says the tour costs {price} pounds' in summary
        assert "can't verify" in summary
    finally:
        agent.close()


def test_same_verb_different_roles_follow_the_question_across_speakers():
    agent = _agent()
    try:
        for text in ('Nora says the concert is on Monday.', 'Nora says the concert is in the garden.',
                     'Omar says the concert is on Friday.', 'Omar says the concert is in the park.'):
            _say(agent, text)
        for question, expected in (
            ('Where does Nora say the concert is?', {'garden'}),
            ('And what does Omar say?', {'park'}),
            ('When does Nora say the concert is?', {'Monday'}),
            ('And what does Omar say?', {'Friday'}),
            ('Where is the concert?', {'garden', 'park'}),
            ('When is the concert?', {'Monday', 'Friday'}),
        ):
            _, reply = _say(agent, question)
            assert reply and {v for v in ('garden', 'park', 'Monday', 'Friday') if v in reply} == expected
            if len(expected) == 2:
                assert "can't verify" in reply
        _, explanation = _say(agent, 'Explain the disagreement about the concert.')
        assert all(v in explanation for v in ('Monday', 'Friday', 'garden', 'park'))
        _say(agent, 'Nora now says the concert is in the library instead.')
        _, original = _say(agent, 'Where did Nora originally say the concert was?')
        assert 'garden' in original and 'Monday' not in original
        _, date = _say(agent, 'When does Nora say the concert is?')
        assert 'Monday' in date and 'library' not in date
    finally:
        agent.close()


def test_duration_survives_alternating_nominal_and_prepositional_forms():
    agent = _agent()
    try:
        _say(agent, 'Helen says the cruise lasts two days.')
        _say(agent, 'Paul says the cruise lasts three days.')
        _, fact = _say(agent, 'How long does the cruise actually last?')
        assert 'two days' in fact and 'three days' in fact and "can't verify" in fact
        _, changed = _say(agent, 'Paul now says the cruise lasts two days instead.')
        assert changed and 'two days' in changed
        _, original = _say(agent, 'How long did Paul originally say the cruise lasted?')
        assert 'three days' in original and 'two days' not in original
        _say(agent, 'Helen now says the cruise lasts for three weeks instead.')
        _, current = _say(agent, 'How long does Helen say the cruise lasts?')
        assert 'three weeks' in current and 'two days' not in current
    finally:
        agent.close()


def test_pending_choice_survives_exact_checkpoint_and_policy_roundtrip(tmp_path):
    path = tmp_path / 'pending.save'
    agent = _agent()
    try:
        for text in ('Alice says the toolbox is in the pantry.',
                     'Grace says the toolbox is in the shed.',
                     'Where does she say the toolbox is?'):
            _, reply = _say(agent, text)
        assert 'Alice or Grace?' in reply
        rules = agent.inner.export_rules()
        agent.save(str(path))
    finally:
        agent.close()
    for options in ({'preserve_rule_match_order': True}, {}):
        agent = WorldAdapter.load(str(path), **options)
        try:
            assert agent.inner.export_rules() == rules
            agent.save(str(path))
            _, reply = _say(agent, 'Grace.')
            assert 'shed' in reply and 'pantry' not in reply
        finally:
            agent.close()


def test_opt_in_profile_observation_and_dependency_closure():
    from domains.dialogue_relation_learning import observe_turn
    from substrate.boot_core import load_seeds_into
    agent = WorldAdapter(seeds=())
    try:
        text = 'Laura says the sculpture is in the conservatory.'
        mid = agent.s.add_node('Message', {'from': 'interlocutor', 'text': text})
        observe_turn(agent, mid, text)
        assert not list(agent.s.nodes('SituationTurn'))
        assert not list(agent.s.nodes('SituationCue'))
        installed = load_seeds_into(agent.s, agent.agent, ['situation_choice_learning'])
        assert {'situation_conversation_cues', 'situation_conversation',
                'situation_choice_learning'} <= installed.keys()
        rules = agent.inner.export_rules()
        load_seeds_into(agent.s, agent.agent, ['situation_choice_learning'])
        assert agent.inner.export_rules() == rules
        observe_turn(agent, mid, text)
        assert len(list(agent.s.nodes('SituationTurn'))) == 1
    finally:
        agent.close()


@pytest.mark.parametrize('event', ['Alice lent the telescope to David',
                                   'Alice lent David the telescope',
                                   'the telescope was lent to David by Alice',
                                   'David was lent the telescope by Alice',
                                   'David borrowed the telescope from Alice'])
def test_loan_roles_follow_event_not_word_order(event):
    agent = _agent()
    try:
        _, receipt = _say(agent, f'Maya says {event}.')
        assert receipt == 'According to Maya, David borrowed the telescope from Alice.'
        for question, expected in [('Who lent the telescope?', 'Alice lent'),
                                   ('Who borrowed the telescope?', 'David borrowed'),
                                   ('Who reported the loan?', 'Maya reported'),
                                   ('Who did Alice lend the telescope to?', 'David borrowed')]:
            _, reply = _say(agent, question)
            assert expected in reply and 'Maya' in reply
        for question in ('Who owns the telescope?', 'Who borrowed the camera?',
                         'Who did David lend the telescope to?'):
            _, reply = _say(agent, question)
            assert "don't know" in reply
    finally:
        agent.close()


def test_omitted_passive_actor_is_not_the_reporter_or_the_recipient():
    agent = _agent()
    try:
        _say(agent, 'Maya says the telescope was lent to David.')
        _, lender = _say(agent, 'Who lent the telescope?')
        assert "don't know" in lender
        _, borrower = _say(agent, 'Who borrowed the telescope?')
        assert 'David borrowed' in borrower
        _, summary = _say(agent, 'Can you explain what happened?')
        assert 'was lent to David' in summary and 'by Maya' not in summary
    finally:
        agent.close()


def test_inverse_loan_question_preserves_named_subject_after_interruption():
    agent = _agent()
    try:
        _say(agent, 'Nora says Peter borrowed the camera from Julia.')
        _say(agent, 'The clouds cleared yesterday.')
        _, borrower = _say(agent, 'Who did Julia lend the camera to?')
        assert 'Peter borrowed' in borrower and 'Nora' in borrower
        _, lender = _say(agent, 'Who did Peter borrow the camera from?')
        assert 'Julia lent' in lender and 'Nora' in lender
        _, unsupported = _say(agent, 'Who did Peter lend the camera to?')
        assert "don't know" in unsupported
    finally:
        agent.close()


@pytest.mark.parametrize('reporter,item', [('Maya', 'telescope'), ('Grace', 'violin')])
def test_embedded_loan_role_question_binds_reporter_separately(reporter, item):
    agent = _agent()
    try:
        _say(agent, f'{reporter} says Alice lent the {item} to David.')
        _say(agent, f'Nora says Peter borrowed the {item} from Helen.')
        for source, borrower, lender, other in [(reporter, 'David', 'Alice', 'Nora'),
                                                ('Nora', 'Peter', 'Helen', reporter)]:
            for verb, person in [('borrowed', borrower), ('lent', lender)]:
                _, reply = _say(agent, f'Who does {source} say {verb} the {item}?')
                assert source in reply and f'{person} {verb}' in reply and other not in reply
        _, missing = _say(agent, f'Who does Rachel say borrowed the {item}?')
        assert "don't know" in missing
    finally:
        agent.close()


def test_compare_loan_accounts_preserves_roles_without_assuming_one_event():
    agent = _agent()
    try:
        _say(agent, 'Maya says Alice lent the telescope to David.')
        _say(agent, 'Nora says Peter borrowed the telescope from Helen.')
        _say(agent, 'Maya says Alice lent the camera to Rachel.')
        _, reply = _say(agent, 'Can you explain the disagreement about the telescope?')
        assert 'Maya says Alice lent the telescope to David' in reply
        assert 'Nora says Peter borrowed the telescope from Helen' in reply
        assert "can't tell whether" in reply and 'Rachel' not in reply
    finally:
        agent.close()


def test_transfer_roles_bind_item_source_and_explicit_gift_qualifier():
    agent = _agent()
    try:
        _say(agent, 'Grace says Julia gave the notebook to Sam.')
        _say(agent, 'Helen says Oliver received the notebook from Anna.')
        _say(agent, 'Grace says Julia lent the guitar to Rachel.')
        _say(agent, 'Maya says Oliver received the camera as a gift.')
        for question, expected in (
            ('Who does Grace say received the notebook?', 'Grace, Sam received'),
            ('Who does Helen say gave the notebook?', 'Helen, Anna gave'),
            ('Who received the camera as a gift?', 'Oliver received the camera as a gift'),
            ('Who borrowed the guitar?', 'Rachel borrowed'),
        ):
            assert expected in _say(agent, question)[1]
        for question in ('Who borrowed the notebook?', 'Who received the guitar as a gift?',
                         'Who received the notebook as a gift?', 'Who gave the camera?'):
            assert "don't know" in _say(agent, question)[1]
        _, reply = _say(agent, 'Can you explain the disagreement about the notebook?')
        assert 'Julia gave the notebook to Sam' in reply and 'Oliver received the notebook from Anna' in reply
        assert 'same transfer' in reply and 'guitar' not in reply
    finally:
        agent.close()


def test_recipient_revision_does_not_rewrite_a_loan_of_the_same_item():
    agent = _agent()
    try:
        _say(agent, 'Maya says Alice lent the notebook to David.')
        _say(agent, 'Maya says David received the notebook from Alice.')
        _, ack = _say(agent, 'Correction: Maya says Alice gave the notebook to Peter, not David.')
        assert 'Peter' in ack and 'David' not in ack
        for question, expected, excluded in (
            ('Who received the notebook?', 'Peter received', 'David'),
            ('Who originally received the notebook?', 'David received', 'Peter'),
            ('Who borrowed the notebook?', 'David borrowed', 'Peter'),
            ('Who received the notebook as a gift?', "don't know", 'Peter'),
        ):
            _, answer = _say(agent, question)
            assert expected in answer and excluded not in answer
        _, change = _say(agent, 'What changed about the notebook?')
        assert 'David received' in change and 'to Peter, not David' in change and 'lent' not in change
    finally:
        agent.close()


@pytest.mark.parametrize('old,new', [('Oliver', 'Sam'), ('Sam', 'Oliver')])
def test_appositive_contrast_preserves_rejected_recipient(old, new):
    agent = _agent()
    try:
        _say(agent, f'Helen says {old} received the compass from Julia.')
        _, ack = _say(agent, f'Correction: Helen says Julia gave the compass to {new}, not {old}.')
        assert ack and new in ack and old not in ack
        _, current = _say(agent, 'Who received the compass?')
        _, prior = _say(agent, 'Who originally received the compass?')
        assert new in current and old not in current
        assert old in prior and new not in prior
    finally:
        agent.close()


def test_ambiguous_reporter_survives_inverse_transfer_wording():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Emma says Oliver borrowed the violin from Anna.')
        _say(agent, 'Rachel says Julia gave the violin to Peter.')
        for verb, name, expected in [('borrowed', 'Olivia', 'Sam borrowed'),
                                     ('lent', 'Emma', 'Anna lent')]:
            _, offer = _say(agent, f'Who does she say {verb} the violin?')
            assert 'Olivia or Emma?' in offer and 'Rachel' not in offer
            _, answer = _say(agent, name + '.')
            assert name in answer and expected in answer and 'Peter' not in answer
    finally:
        agent.close()


def test_reporter_clarification_preserves_original_recipient_question():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Emma says Oliver borrowed the violin from Anna.')
        _say(agent, 'Correction: Olivia says Julia lent the violin to Peter, not Sam.')
        _, offer = _say(agent, 'Who does she say originally borrowed the violin?')
        assert 'Olivia or Emma?' in offer
        _, prior = _say(agent, 'Olivia.')
        assert 'Sam borrowed' in prior and 'Peter' not in prior and 'Oliver' not in prior
        _, named = _say(agent, 'Who does Olivia say originally borrowed the violin?')
        assert named == prior
        _, current = _say(agent, 'Who does Olivia say borrowed the violin?')
        assert 'Peter borrowed' in current and 'Sam' not in current
    finally:
        agent.close()


def test_clarified_missing_history_does_not_borrow_another_sources_revision():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Emma says Oliver borrowed the violin from Anna.')
        _say(agent, 'Correction: Olivia says Julia lent the violin to Peter, not Sam.')
        question = 'Who does she say borrowed the violin before the correction?'
        assert 'Olivia or Emma?' in _say(agent, question)[1]
        _, missing = _say(agent, 'Emma.')
        assert "don't have an earlier account" in missing
        assert all(name not in missing for name in ('Sam', 'Oliver', 'Peter'))
        assert 'Olivia or Emma?' in _say(agent, question)[1]
        _, earlier = _say(agent, 'Olivia.')
        assert 'Sam borrowed' in earlier and "don't have" not in earlier
    finally:
        agent.close()


def test_empty_session_history_answers_do_not_require_a_prior_claim():
    agent = _agent()
    try:
        _, missing = _say(agent, 'Who does Emma say originally borrowed the violin?')
        assert "don't have an earlier account" in missing
        _, unchanged = _say(agent, 'What changed about the violin?')
        assert "don't have a recorded correction" in unchanged
        _say(agent, 'Emma says Julia lent the violin to Rachel.')
        _, original = _say(agent, 'Who does Emma say originally borrowed the violin?')
        assert 'Rachel borrowed' in original and "don't have" not in original
    finally:
        agent.close()


def test_followups_recover_relevant_context_across_interruption():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Emma says Oliver borrowed the violin from Anna.')
        _say(agent, 'Correction: Olivia says Julia lent the violin to Peter, not Sam.')
        _say(agent, 'Who does she say originally borrowed the violin?')
        assert 'Sam borrowed' in _say(agent, 'Olivia.')[1]
        assert 'Olivia, Peter borrowed' in _say(agent, 'And now?')[1]
        assert 'Emma, Oliver borrowed' in _say(agent, 'What about Emma?')[1]
        _say(agent, 'The clouds cleared yesterday.')
        _say(agent, 'Rachel says Anna lent the camera to David.')
        _say(agent, 'Who does Rachel say lent the camera?')
        assert 'Olivia, Peter borrowed' in _say(agent, 'What about Olivia?')[1]
    finally:
        agent.close()


def test_reporter_name_recovers_relevant_property_across_unrelated_question():
    agent = _agent()
    try:
        for text in ('Olivia says the recital is on Monday.', 'Olivia says the recital is in the chapel.',
                     'Emma says the recital is on Tuesday.', 'Emma says the recital is in the hall.',
                     'When does Olivia say the recital is?', 'Rachel says the picnic is in the park.',
                     'Where does Rachel say the picnic is?'):
            _say(agent, text)
        _, answer = _say(agent, 'What about Emma?')
        assert 'Tuesday' in answer and 'hall' not in answer and 'park' not in answer
    finally:
        agent.close()


def test_context_can_come_from_statements_and_ties_stay_open():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'The clouds cleared yesterday.')
        _, report = _say(agent, 'What about Olivia?')
        assert 'Julia lent the violin to Sam' in report
        _say(agent, 'Emma says Oliver borrowed the violin from Anna.')
        _, both = _say(agent, 'Who borrowed the violin?')
        assert 'Sam' in both and 'Oliver' in both
        _, ambiguous = _say(agent, 'And now?')
        assert 'Which report' in ambiguous and 'Sam' not in ambiguous and 'Oliver' not in ambiguous
        _, selected = _say(agent, 'What about Emma?')
        assert 'Emma, Oliver borrowed' in selected and 'Sam' not in selected
    finally:
        agent.close()


def test_it_uses_compatible_reported_item_across_unrelated_mentions():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Rachel says Anna gave the camera to David.')
        _say(agent, 'The clouds cleared yesterday.')
        for question, expected in [('Who borrowed it?', 'Sam borrowed the violin'),
                                   ('Who received it?', 'David received the camera'),
                                   ('Who lent it?', 'Julia lent the violin'),
                                   ('Who gave it?', 'Anna gave the camera')]:
            assert expected in _say(agent, question)[1]
    finally:
        agent.close()


def test_named_source_constrains_it_before_recency():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Rachel says Anna lent the camera to David.')
        _say(agent, 'The clouds cleared yesterday.')
        for name, expected in [('Olivia', 'Sam borrowed the violin'),
                               ('Rachel', 'David borrowed the camera')]:
            _, answer = _say(agent, f'Who does {name} say borrowed it?')
            assert expected in answer and name in answer
    finally:
        agent.close()


def test_named_participant_constrains_it_before_recency():
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Olivia says Anna lent the camera to David.')
        for question, expected in [('Who borrowed it from Julia?', 'Sam borrowed the violin'),
                                   ('Who lent it to David?', 'Anna lent the camera'),
                                   ('Who borrowed it from Emma?', "don't know")]:
            assert expected in _say(agent, question)[1]
    finally:
        agent.close()


@pytest.mark.parametrize('third', [False, True])
def test_other_item_excludes_focus_and_preserves_role(third):
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Rachel says Anna lent the camera to David.')
        if third:
            _say(agent, 'Helen says Grace lent the compass to Peter.')
        _say(agent, 'Who borrowed it from Julia?')
        _say(agent, 'The clouds cleared yesterday.')
        _, answer = _say(agent, 'What about the other one?')
        if third:
            assert 'camera or the compass?' in answer and 'violin' not in answer
            _, answer = _say(agent, 'Camera.')
        assert 'David borrowed the camera' in answer
        assert 'Anna lent the camera' in _say(agent, 'Who lent it?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('question,expected', [
    ('Who lent the other one?', 'Anna lent the camera'),
    ('What about the other one?', 'David borrowed the camera'),
])
def test_other_item_role_across_intervening_transfer(question, expected):
    agent = _agent()
    try:
        _say(agent, 'Olivia says Julia lent the violin to Sam.')
        _say(agent, 'Rachel says Anna lent the camera to David.')
        _say(agent, 'Who borrowed it from Julia?')
        _say(agent, 'Helen says Grace gave the compass to Peter.')
        assert expected in _say(agent, question)[1]
        assert 'David borrowed the camera' in _say(agent, 'Who borrowed it?')[1]
        assert 'Sam borrowed the violin' in _say(agent, 'Who borrowed the other one?')[1]
        assert "don't know" in _say(agent, 'Who received the other one as a gift?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('venue,expected', [('chapel', 'Monday'), ('hall', 'Tuesday')])
def test_described_source_uses_other_property_on_same_topic(venue, expected):
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the hall.',
                     'Emma says the recital is in the chapel.'):
            _say(agent, text)
        assert 'Olivia or Emma?' in _say(agent, 'When does she say the concert is?')[1]
        assert 'Olivia or Emma?' in _say(agent, 'The one who mentioned the park.')[1]
        _, reply = _say(agent, f'The one who mentioned the {venue}.')
        assert expected in reply and venue not in reply
    finally:
        agent.close()


def test_attributed_schedule_confirmation_tracks_the_corrected_field():
    agent = _agent()
    try:
        assert _say(agent, 'Olivia says the concert is in the chapel.')[1] == (
            'According to Olivia, the concert is in the chapel.')
        assert _say(agent, 'Emma says the concert is on Monday.')[1] == (
            'According to Emma, the concert is on Monday.')
        _, correction = _say(agent, 'Emma now says the concert is on Friday instead.')
        assert 'correction' in correction and 'Friday' in correction and 'Monday' not in correction
        assert 'chapel' in _say(agent, 'Where does Olivia say the concert is?')[1]
    finally:
        agent.close()


def test_negative_description_does_not_select_positive_or_silent_reporter():
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the hall.'):
            _say(agent, text)
        assert 'Olivia or Emma?' in _say(agent, 'When does she say the concert is?')[1]
        for text in ('The one who mentioned no chapel.', 'The one who never mentioned the chapel.'):
            _, reply = _say(agent, text)
            assert "can't tell" in reply and 'Olivia or Emma?' in reply
            assert not any(day in reply for day in ('Monday', 'Tuesday'))
        assert 'Tuesday' in _say(agent, 'Emma.')[1]
    finally:
        agent.close()


def test_missing_and_shared_details_keep_the_original_question_open():
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the chapel.',
                     'Emma says the recital is in the park.'):
            _say(agent, text)
        assert 'Olivia or Emma?' in _say(agent, 'When does she say the concert is?')[1]
        _, missing = _say(agent, 'The one who mentioned the park.')
        _, shared = _say(agent, 'The one who mentioned the chapel.')
        assert "can't match" in missing and 'Olivia or Emma?' in missing
        assert 'Both speakers mentioned' in shared and 'Olivia or Emma?' in shared
        assert 'original report' not in shared
        assert 'Olivia or Emma?' in _say(agent, 'The original report.')[1]
        assert 'Tuesday' in _say(agent, 'Emma.')[1]
    finally:
        agent.close()


def test_historical_description_identifies_source_without_reverting_answer():
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the hall.',
                     'Olivia now says the concert is in the theatre instead.',
                     'Olivia now says the concert is on Friday instead.'):
            _say(agent, text)
        assert 'Olivia or Emma?' in _say(agent, 'When does she say the concert is?')[1]
        assert 'Olivia or Emma?' in _say(agent, 'The one who originally mentioned the theatre.')[1]
        _, answer = _say(agent, 'The one who originally mentioned the chapel.')
        assert 'Olivia' in answer and 'Friday' in answer and 'Monday' not in answer
        _, current = _say(agent, 'Where does Olivia say the concert is?')
        assert 'theatre' in current and 'chapel' not in current
    finally:
        agent.close()


def test_description_time_and_requested_time_are_independent_after_venue_swap():
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the hall.',
                     'Olivia now says the concert is in the hall instead.',
                     'Emma now says the concert is in the chapel instead.',
                     'Olivia now says the concert is on Friday instead.',
                     'Emma now says the concert is on Saturday instead.'):
            _say(agent, text)
        for question, dates in [('When does she say the concert is?', ('Friday', 'Saturday')),
                                ('When did she originally say the concert was?', ('Monday', 'Tuesday'))]:
            for description, speaker, day in [('originally mentioned', 'Olivia', dates[0]),
                                               ('now mentions', 'Emma', dates[1])]:
                assert 'Olivia or Emma?' in _say(agent, question)[1]
                _, ambiguous = _say(agent, 'The one who mentioned the chapel.')
                assert 'Both speakers mentioned' in ambiguous
                assert 'original report' in ambiguous and 'current report' in ambiguous
                _, answer = _say(agent, f'The one who {description} the chapel.')
                assert speaker in answer and day in answer
                assert sum(d in answer for d in ('Monday', 'Tuesday', 'Friday', 'Saturday')) == 1
    finally:
        agent.close()


def test_short_time_refinement_tracks_the_active_description_across_asides():
    agent = _agent()
    try:
        for text in ('Olivia says the concert is on Monday.', 'Emma says the concert is on Tuesday.',
                     'Olivia says the concert is in the chapel.', 'Emma says the concert is in the hall.',
                     'Olivia now says the concert is in the hall instead.',
                     'Emma now says the concert is in the chapel instead.'):
            _say(agent, text)
        for detail, cue, expected in [('chapel', 'Originally.', 'Monday'),
                                      ('chapel', 'Currently.', 'Tuesday'),
                                      ('chapel', 'The original report.', 'Monday'),
                                      ('chapel', 'Current report.', 'Tuesday'),
                                      ('hall', 'The original report.', 'Tuesday'),
                                      ('hall', 'The current report.', 'Monday'),
                                      ('hall', 'Originally.', 'Tuesday')]:
            _say(agent, 'When does she say the concert is?')
            if detail == 'hall':
                _say(agent, 'The one who mentioned the chapel.')
            assert 'Both speakers' in _say(agent, f'The one who mentioned the {detail}.')[1]
            _say(agent, 'The clouds cleared yesterday.')
            _, answer = _say(agent, cue)
            assert expected in answer and not ('Monday' in answer and 'Tuesday' in answer)
        _say(agent, 'When does she say the concert is?')
        _say(agent, 'The one who mentioned the chapel.')
        _say(agent, 'Never mind.')
        assert 'Monday' not in (_say(agent, 'Originally.')[1] or '')
    finally:
        agent.close()


def test_transfer_confirmation_uses_attributed_roles_and_preserves_unknowns():
    agent = _agent()
    try:
        for report, expected in (
            ('Grace says Julia lent the guitar to Rachel on Friday.',
             'According to Grace, Rachel borrowed the guitar from Julia on Friday.'),
            ('Helen says Julia gave the notebook to Sam.',
             'According to Helen, Sam received the notebook from Julia.'),
            ('Maya says Oliver received the camera as a gift.',
             'According to Maya, Oliver received the camera as a gift.'),
            ('Emma says the telescope was lent to Alice.',
             'According to Emma, Alice borrowed the telescope.'),
        ):
            assert _say(agent, report)[1] == expected
        assert 'Julia lent' in _say(agent, 'Who lent the guitar?')[1]
        assert _say(agent, 'Who lent the telescope?')[1] == (
            "I don't know who lent the telescope. Emma's account doesn't name the lender.")
        assert _say(agent, 'Who gave the camera?')[1] == (
            "I don't know who gave the camera. Maya's account doesn't name the giver.")
        _, wrong_event = _say(agent, 'Who lent the camera?')
        assert "can't match the camera to a reported loan" in wrong_event and 'Maya' not in wrong_event
        _, wrong_day = _say(agent, 'Who lent the telescope on Sunday?')
        assert 'reported loan on that date' in wrong_day and 'Emma' not in wrong_day
        _, wrong_source = _say(agent, 'Who does Emma say gave the camera?')
        assert 'from that source' in wrong_source and 'Maya' not in wrong_source
    finally:
        agent.close()


def test_new_report_can_supply_missing_lender_across_an_aside():
    agent = _agent()
    try:
        _say(agent, 'Emma says the telescope was lent to Alice.')
        assert 'doesn\'t name the lender' in _say(agent, 'Who lent the telescope?')[1]
        _say(agent, 'Emma says the compass was lent to David.')
        _say(agent, 'Maya says the violin was lent to Alice.')
        _, reply = _say(agent, 'Emma says Julia lent it to Alice.')
        assert reply == 'According to Emma, Alice borrowed the telescope from Julia.'
        assert 'Julia lent the telescope' in _say(agent, 'Who lent the telescope?')[1]
        for item in ('compass', 'violin'):
            assert 'Julia' not in _say(agent, f'Who lent the {item}?')[1]
    finally:
        agent.close()


def test_ambiguous_statement_does_not_assign_a_lender_to_either_item():
    agent = _agent()
    try:
        for item in ('telescope', 'compass'):
            _say(agent, f'Emma says the {item} was lent to Alice.')
        assert 'Which item' in _say(agent, 'Emma says Julia lent it to Alice.')[1]
        for item in ('telescope', 'compass'):
            assert 'doesn\'t name the lender' in _say(agent, f'Who lent the {item}?')[1]
        _say(agent, 'Emma says Julia lent the telescope to Alice.')
        assert 'Julia lent' in _say(agent, 'Who lent the telescope?')[1]
        assert 'Julia' not in _say(agent, 'Who lent the compass?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('selection,other', [('telescope','compass'), ('compass','telescope'), (None,'compass')])
def test_statement_item_fragment_after_aside_or_dismissal(selection, other):
    agent = _agent()
    try:
        for item in ('telescope', 'compass'):
            _say(agent, f'Emma says the {item} was lent to Alice.')
        assert 'Which item' in _say(agent, 'Emma says Julia lent it to Alice.')[1]
        _say(agent, 'Maya says Oliver received the camera as a gift.')
        _say(agent, '“The compass.”')
        if selection is None:
            assert 'unspecified' in _say(agent, 'Never mind.')[1]
            _say(agent, 'The telescope.')
            assert 'Julia' not in _say(agent, 'Who lent the telescope?')[1]
        else:
            _, reply = _say(agent, f'The {selection}.')
            assert reply == f'According to Emma, Alice borrowed the {selection} from Julia.'
            assert 'Julia lent' in _say(agent, f'Who lent the {selection}?')[1]
        assert 'Julia' not in _say(agent, f'Who lent the {other}?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('item,borrower', [('guitar','Oliver'), ('compass','Alice')])
def test_statement_item_interruption_depends_on_the_reported_item(item, borrower):
    agent = _agent()
    try:
        for name in ('telescope', 'compass'):
            _say(agent, f'Emma says the {name} was lent to Alice.')
        _say(agent, 'Emma says Julia lent it to Alice.')
        _say(agent, f'Emma says David lent the {item} to {borrower}.')
        _, reply = _say(agent, 'The telescope.')
        _, telescope = _say(agent, 'Who lent the telescope?')
        if item == 'guitar':
            assert 'telescope from Julia' in reply and 'Julia lent' in telescope
        else:
            assert 'Julia' not in (reply or '') and 'Julia' not in telescope
        assert 'David lent' in _say(agent, f'Who lent the {item}?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('header,verb,hold', [
    ('For my next message, remember this note', 'brought', 'Do not calculate anything yet.'),
    ('For this conversation, remember this note', 'has', "Don't calculate yet.")])
def test_deferred_note_records_both_entries_without_computing(header,verb,hold):
    agent = _agent()
    try:
        text = f'{header}: Eli {verb} 5 small books; Cora {verb} 6 large cards. {hold}'
        assert _say(agent, text)[1] == "I recorded Eli: 5 small books; Cora: 6 large cards. I'll wait to calculate."
        claims = [agent.s.node(n)['attrs'] for n in agent.inner.neighbours(agent.agent,'situation_claim')]
        assert sorted((c['subject_display'],c['object_display']) for c in claims) == [
            ('Cora','6 large cards'), ('Eli','5 small books')]
        assert 'I recorded' not in (_say(agent, text + ' Translate the note.')[1] or '')
    finally:
        agent.close()


def test_note_recall_requires_the_person_and_the_requested_item_after_correction():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 9 green notebooks; Ravi has 4 yellow folders. Do not calculate yet.')
        _, reply = _say(agent, 'What does Ravi have?')
        assert '4 yellow folders' in reply and 'Nina' not in reply
        _say(agent, 'Correction: Ravi has 7 yellow folders, not 4.')
        for item in ('green notebooks', 'green folders', 'notebooks'):
            _, missing = _say(agent, f'How many {item} does Ravi have?')
            assert "don't know" in missing and '7' not in missing and '9' not in missing
        assert '7 yellow folders' in _say(agent, 'How many folders does Ravi have?')[1]
        assert '9 green notebooks' in _say(agent, 'How many green notebooks does Nina have?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('other', [4, 14])
def test_quantity_revision_preserves_same_owner_other_colour(other):
    agent = _agent()
    try:
        _say(agent, f'For this conversation, remember this note: Nina has {other} green folders; Nina has 4 yellow folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 yellow folders, not 4.')
        assert f'{other} green folders' in _say(agent, 'How many green folders does Nina have?')[1]
        assert '7 yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
        assert '4 yellow folders' in _say(agent, 'How many yellow folders did Nina originally have?')[1]
    finally:
        agent.close()


def test_conflicting_correction_requires_matching_old_quantity_before_commit():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 green folders; Nina has 4 yellow folders. Do not calculate yet.')
        _, reply = _say(agent, 'Correction: Nina has 7 green folders, not 4.')
        assert '14 green folders' in reply and 'not 4' in reply and '?' in reply
        _, current = _say(agent, 'How many green folders does Nina have?')
        assert '14 green folders' in current and '7 green folders' not in current
        _say(agent, 'Correction: Nina has 8 green folders, not 14.')
        _, current = _say(agent, 'How many green folders does Nina have?')
        assert '8 green folders' in current and '7 green folders' not in current
        assert '14 green folders' in _say(agent, 'How many green folders did Nina originally have?')[1]
        assert '4 yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('reply,expected', [('Replace 14.',7), ('14.',7), ('Never mind.',14),
    ('Correction: Nina has 8 green folders, not 14.',8)])
def test_disputed_count_confirmation_is_bound_to_one_pending_edit(reply, expected):
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 green folders; Nina has 4 yellow folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 green folders, not 4.')
        _say(agent, 'The clouds cleared yesterday.')
        assert 'I replaced' not in (_say(agent, '“Replace 14.”')[1] or '')
        for mention in ('Replace 4.', '7.'):
            _, retry = _say(agent, mention)
            assert '14 green folders' in retry and 'Replace 14' in retry and 'I replaced' not in retry
        _, answer = _say(agent, reply)
        assert f'{expected} green folders' in answer
        assert 'I replaced' not in (_say(agent, 'Replace 14.')[1] or '')
        _, current = _say(agent, 'How many green folders does Nina have?')
        assert f'{expected} green folders' in current and current.count('green folders') == 1
        assert '4 yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
    finally:
        agent.close()


def test_inventory_total_tracks_admitted_counts_only():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Nina has 4 green folders. Do not calculate yet.')
        _say(agent, 'Ravi has 21 green folders.')
        _say(agent, 'Nina has 3 blue folders.')
        _say(agent, 'Nina has 12 red notebooks.')
        _say(agent, 'Correction: Nina has 7 yellow folders, not 4.')
        q = 'How many folders does Nina have in total?'
        _, before = _say(agent, q)
        assert 'add up to 21.' in before and '7 yellow' not in before and 'Ravi' not in before
        _say(agent, 'Replace 14.')
        _, after = _say(agent, q)
        assert 'add up to 14.' in after and '7 yellow' in after and '14 yellow' not in after
        _say(agent, 'Nina has 5 blue folders.')
        assert 'add up' not in _say(agent, q)[1]
    finally:
        agent.close()


@pytest.mark.parametrize('first,second', [('14 folders','4 green folders'),
                                           ('4 dark green folders','14 green folders')])
def test_inventory_total_does_not_add_potential_subsets(first, second):
    agent = _agent()
    try:
        _say(agent, f'For this conversation, remember this note: Nina has {first}; Nina has {second}. Do not calculate yet.')
        _, reply = _say(agent, 'How many folders does Nina have in total?')
        assert 'overlap?' in reply and '18' not in reply
        assert first in reply and second in reply
        _say(agent, 'The clouds cleared yesterday.')
        assert '18 in total' in _say(agent, 'Separate groups.')[1]
        assert '18 distinct items' in _say(agent, 'How many folders does Nina have in total?')[1]
    finally:
        agent.close()


def test_inventory_overlap_recall_expires_on_replacement():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 folders; Nina has 4 green folders. Do not calculate yet.')
        q = 'How many folders does Nina have in total?'
        assert 'overlap?' in _say(agent, q)[1]
        _, unknown = _say(agent, 'They overlap.')
        assert 'counted twice' in unknown and '18' not in unknown
        assert 'smaller count' in _say(agent, '5 are counted twice.')[1]
        _say(agent, 'The rain stopped yesterday.')
        assert '16 distinct items' in _say(agent, '2.')[1]
        assert '16 distinct items' in _say(agent, q)[1]
        _say(agent, 'Correction: Nina has 5 green folders, not 4.')
        assert 'overlap?' in _say(agent, q)[1]
        assert '14 distinct items' in _say(agent, '5 are counted twice.')[1]
        assert '14 distinct items' in _say(agent, q)[1]
    finally:
        agent.close()


def test_overlap_size_cannot_also_confirm_an_older_edit():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 folders; Nina has 4 green folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 green folders, not 5.')
        q = 'How many folders does Nina have in total?'
        assert 'overlap?' in _say(agent, q)[1]
        _say(agent, 'They overlap.')
        _, answer = _say(agent, '4.')
        assert '14 distinct items' in answer and 'replaced' not in answer
        assert '4 green folders' in _say(agent, 'How many green folders does Nina have?')[1]
        assert '14 distinct items' in _say(agent, q)[1]
    finally:
        agent.close()


def test_nonclarifying_total_does_not_displace_pending_count_review():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Nina has 4 green folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 green folders, not 5.')
        q = 'How many folders does Nina have in total?'
        assert 'add up to 18' in _say(agent, q)[1]
        assert '7 green folders' in _say(agent, '4.')[1]
        assert 'add up to 21' in _say(agent, q)[1]
    finally:
        agent.close()


@pytest.mark.parametrize('decision,nina,comparison', [
    ('Never mind.',14,'Nina has 5 more than Ravi.'), ('Replace 14.',7,'Ravi has 2 more than Nina.'),
    ('Correction: Nina has 9 yellow folders, not 14.',9,'Both have the same count.')])
def test_compound_note_uses_only_accepted_counts(decision,nina,comparison):
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 yellow folders, not 5.')
        _say(agent, decision)
        q = 'Which person has more, and by how many? Then give the total. Finally list both as Name=count.'
        _, reply = _say(agent, q)
        assert comparison in reply and f'Total: {nina+9} items.' in reply
        assert set(reply.splitlines()[1:]) == {f'Nina={nina}', 'Ravi=9'}
        assert f'{nina} yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
    finally:
        agent.close()


def test_note_split_requests_preserve_accepted_evidence_across_aside():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _say(agent, 'Correction: Nina has 7 yellow folders, not 5.')
        _say(agent, 'Never mind.')
        assert _say(agent, 'Who has more?')[1] == 'Nina has more.'
        _say(agent, 'The clouds cleared yesterday.')
        assert _say(agent, 'How many more?')[1] == 'Nina has 5 more than Ravi.'
        assert _say(agent, 'What is the total?')[1] == 'Total: 23 items.'
        assert set(_say(agent, 'List both as Name=count.')[1].splitlines()) == {'Nina=14','Ravi=9'}
        assert '23' not in (_say(agent, 'What is the total cost?')[1] or '')
        assert 'Nina has more' not in (_say(agent, 'Who brought more?')[1] or '')
    finally:
        agent.close()


def test_comparison_selects_compatible_note_before_recency_then_tracks_refocus():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _say(agent, 'For this conversation, remember this note: David brought 2 red pears; Alice brought 8 blue plums. Do not calculate yet.')
        assert _say(agent, 'Who has more?')[1] == 'Nina has more.'
        assert _say(agent, 'How many more?')[1] == 'Nina has 5 more than Ravi.'
        assert _say(agent, 'Who brought more?')[1] == 'Alice brought more.'
        assert _say(agent, 'What is the total?')[1] == 'Total: 10 items.'
        assert '14 yellow' in _say(agent, 'How many yellow folders does Nina have?')[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert _say(agent, 'What is the total?')[1] == 'Total: 23 items.'
    finally:
        agent.close()


def test_note_item_selects_between_same_predicate_and_does_not_infer_zero():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _say(agent, 'For this conversation, remember this note: David has 2 red books; Alice has 8 blue books. Do not calculate yet.')
        assert _say(agent, 'Who has more folders?')[1] == 'Nina has more.'
        assert _say(agent, 'How many more?')[1] == 'Nina has 5 more than Ravi.'
        assert _say(agent, 'How many books are there in total?')[1] == 'Total: 10 items.'
        assert _say(agent, 'Who has more?')[1] == 'Alice has more.'
        assert '9 green folders recorded for Ravi' in _say(agent, 'Who has more green folders?')[1]
        assert 'green folders does Nina have?' in _say(agent, 'How many more?')[1]
        assert 'pencils for both' in _say(agent, 'Who has more pencils?')[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert 'pencils for both' in _say(agent, 'How many more?')[1]
        assert _say(agent, 'Who has more books?')[1] == 'Alice has more.'
        assert _say(agent, 'How many more?')[1] == 'Alice has 6 more than David.'
    finally:
        agent.close()


def test_new_quantity_completes_partial_comparison_without_replacing_other_colour():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        assert 'green folders does Nina have?' in _say(agent, 'Who has more green folders?')[1]
        _say(agent, 'The clouds cleared yesterday.')
        _, receipt = _say(agent, 'Nina has 12 green folders.')
        assert '12 green folders for Nina' in receipt and '9 green folders for Ravi' in receipt
        assert _say(agent, 'How many more?')[1] == 'Nina has 3 more than Ravi.'
        assert _say(agent, 'What is the total?')[1] == 'Total: 21 items.'
        _say(agent, 'Correction: Ravi has 15 green folders, not 9.')
        assert _say(agent, 'Who has more green folders?')[1] == 'Ravi has more.'
        assert _say(agent, 'How many more?')[1] == 'Ravi has 3 more than Nina.'
        assert '14 yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
    finally:
        agent.close()


@pytest.mark.parametrize('answer', ['12.', '0.', 'Never mind.'])
def test_requested_count_fragment_only_supplies_the_missing_person(answer):
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _, request = _say(agent, 'Who has more green folders?')
        assert '9 green folders recorded for Ravi' in request and 'does Nina have?' in request
        _say(agent, 'The clouds cleared yesterday.')
        _say(agent, '“13.”')
        _, reply = _say(agent, answer)
        if answer == 'Never mind.':
            assert 'stop the comparison' in reply
            _say(agent, '12.')
            assert "don't know how many green folders Nina has" in _say(agent, 'How many green folders does Nina have?')[1]
            assert 'Which items' in _say(agent, 'How many more?')[1]
            assert 'Which items' in _say(agent, 'What is the total?')[1]
        else:
            assert f'{answer[:-1]} green folders for Nina' in reply
            expected = 'Nina has 3 more than Ravi.' if answer == '12.' else 'Ravi has 9 more than Nina.'
            assert _say(agent, 'How many more?')[1] == expected
            draft, = [n for n in agent.s.nodes('SituationClaimDraft') if agent.s.node(n)['attrs'].get('count_fragment')]
            claim, = agent.inner.neighbours(draft, 'materialized_claim')
            turn, = agent.inner.neighbours(claim, 'situation_turn')
            assert agent.s.node(claim)['attrs']['turn_id'] == turn.value
        assert '14 yellow folders' in _say(agent, 'How many yellow folders does Nina have?')[1]
    finally:
        agent.close()


def test_cancelled_comparison_needs_a_fresh_item_request_before_resuming():
    agent = _agent()
    try:
        _say(agent, 'For this conversation, remember this note: Nina has 14 yellow folders; Ravi has 9 green folders. Do not calculate yet.')
        _say(agent, 'Who has more green folders?')
        _say(agent, 'Never mind.')
        assert 'does Nina have?' not in (_say(agent, 'Green folders.')[1] or '')
        assert 'Which items' in _say(agent, 'What is the total?')[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert 'does Nina have?' not in (_say(agent, '“Green folders.”')[1] or '')
        assert 'green folders does Nina have?' in _say(agent, 'The green folders.')[1]
        assert '12 green folders for Nina' in _say(agent, '12.')[1]
        assert 'Total: 21 items.' in _say(agent, 'What is the total?')[1]
    finally:
        agent.close()


def test_explain_inventory_result_uses_accepted_counts_and_stops_on_topic_change():
    agent = _agent()
    try:
        _say(agent, 'Nina has 14 yellow folders.')
        _say(agent, 'Ravi has 9 green folders.')
        _say(agent, 'Who has more?')
        basis = _say(agent, 'How do you know?')[1]
        assert 'Nina has 14 yellow folders' in basis and 'Ravi has 9 green folders' in basis
        assert '14 − 9 = 5' in basis
        _say(agent, 'Correction: Nina has 7 yellow folders, not 14.')
        assert 'Ravi has more' in _say(agent, 'Who has more?')[1]
        basis = _say(agent, 'Why?')[1]
        assert '9 − 7 = 2' in basis and '14' not in basis
        _say(agent, 'What is the total?')
        basis = _say(agent, 'How did you calculate that?')[1]
        assert '9 + 7 = 16' in basis or '7 + 9 = 16' in basis
        _say(agent, 'The clouds cleared yesterday.')
        assert 'folders' not in (_say(agent, 'Why?')[1] or '')
    finally:
        agent.close()


def test_ordinary_assertions_support_comparison_without_a_note_instruction():
    agent = _agent()
    try:
        assert '14 yellow folders' in _say(agent, 'Nina has 14 yellow folders.')[1]
        _say(agent, 'The clouds cleared yesterday.')
        assert '9 green folders' in _say(agent, 'Ravi has 9 green folders.')[1]
        _say(agent, 'David has 31 blue books.')
        assert _say(agent, 'Who has more folders?')[1] == 'Nina has more.'
        assert _say(agent, 'How many more?')[1] == 'Nina has 5 more than Ravi.'
        assert _say(agent, 'What is the total?')[1] == 'Total: 23 items.'
        _say(agent, 'Correction: Nina has 7 yellow folders, not 14.')
        assert _say(agent, 'How many more?')[1] == 'Ravi has 2 more than Nina.'
        assert _say(agent, 'How many fewer?')[1] == 'Nina has 2 fewer than Ravi.'
        _say(agent, 'Alice has 20 red folders.')
        assert 'Alice (20)' in _say(agent, 'Who has the most folders?')[1]
        gap = _say(agent, 'How many more?')[1]
        assert 'Nina is behind by 13' in gap and 'Ravi is behind by 11' in gap
        assert _say(agent, 'What is the total?')[1] == 'Total: 36 items.'
        _say(agent, 'Correction: Nina has 20 yellow folders, not 7.')
        tied = _say(agent, 'Who has more folders?')[1]
        assert 'Nina' in tied and 'Alice' in tied and 'Ravi' not in tied
        assert 'Ravi (9)' in _say(agent, 'Who has the fewest?')[1]
        gap = _say(agent, 'How many fewer?')[1]
        assert 'Nina is ahead by 11' in gap and 'Alice is ahead by 11' in gap
        assert _say(agent, 'What is the total?')[1] == 'Total: 49 items.'
    finally:
        agent.close()


def test_timed_speaker_events_preserve_distinct_times_and_voice():
    agent = _agent()
    try:
        for event, time in [('The clouds cleared', 'yesterday'), ('The gate was painted', 'on Monday')]:
            _, reply = _say(agent, f'{event} {time}.')
            assert reply == f'You said this happened {time}: {event}.'
        assert 'yesterday' in _say(agent, 'When did the clouds clear?')[1]
        assert 'Monday' in _say(agent, 'When was the gate painted?')[1]
        assert 'this happened' not in (_say(agent, 'The rain did not stop yesterday.')[1] or '')
    finally:
        agent.close()


def test_same_turn_report_answers_question_instead_of_receipt():
    agent = _agent()
    try:
        _say(agent, 'Maya says Alice lent the telescope to David.')
        _, reply = _say(agent, 'Maya says Alice lent the guitar to Sam. Who borrowed the guitar?')
        assert 'Sam borrowed' in reply and 'David' not in reply and 'Got it' not in reply
        _, later = _say(agent, 'Who lent the guitar?')
        assert 'Alice lent' in later and 'Maya' in later
    finally:
        agent.close()


def test_repeated_loan_requires_matching_day_and_participant():
    agent = _agent()
    try:
        _say(agent, 'Lucy says Anna lent the compass to Simon on Monday.')
        _say(agent, 'Lucy says Anna lent the compass to Rachel on Friday.')
        for day, person, other in [('Monday', 'Simon', 'Rachel'), ('Friday', 'Rachel', 'Simon')]:
            _, reply = _say(agent, f'Who borrowed the compass on {day}?')
            assert f'{person} borrowed the compass on {day}' in reply and other not in reply
        for question in ('Who borrowed the compass on Tuesday?', 'Who lent the compass to Simon on Friday?'):
            _, reply = _say(agent, question)
            assert "don't know" in reply
    finally:
        agent.close()


def test_loan_constraints_must_hold_on_the_same_event():
    agent = _agent()
    try:
        _say(agent, 'Maya says Alice lent the telescope to David.')
        _say(agent, 'Nora says John borrowed the camera from Helen.')
        for question, expected, excluded in (
            ('Who lent the telescope to David?', 'Alice lent', 'Helen'),
            ('Who borrowed the camera from Helen?', 'John borrowed', 'David'),
            ('Who reported the telescope loan?', 'Maya reported', 'Nora'),
            ('Who reported the camera loan?', 'Nora reported', 'Maya'),
        ):
            _, answer = _say(agent, question)
            assert expected in answer and excluded not in answer
        for question in ('Who lent the telescope to John?', 'Who lent John the telescope?',
                         'Who borrowed the camera from Alice?', 'Who reported the violin loan?'):
            _, answer = _say(agent, question)
            assert "don't know" in answer
    finally:
        agent.close()


@pytest.mark.parametrize('original', ['Alice lent the telescope to David',
                                     'David borrowed the telescope from Alice',
                                     'the telescope was lent to David by Alice',
                                     'David was lent the telescope by Alice'])
def test_borrower_correction_is_specific_to_item_and_retains_history(original):
    agent = _agent()
    try:
        _say(agent, 'Maya says Alice lent the camera to David.')
        _say(agent, f'Maya says {original}.')
        _, ack = _say(agent, 'Correction: Maya says Alice lent the telescope to Peter, not David.')
        assert ack and 'lent the telescope to Peter' in ack and 'David' not in ack
        for question, person, excluded in (
            ('Who borrowed the telescope?', 'Peter', 'David'),
            ('Who originally borrowed the telescope?', 'David', 'Peter'),
            ('Who borrowed the camera?', 'David', 'Peter'),
        ):
            _, reply = _say(agent, question)
            assert f'{person} borrowed' in reply and excluded not in reply
        _, missing = _say(agent, 'Who lent the telescope to David?')
        assert "don't know" in missing
    finally:
        agent.close()


def test_explain_change_preserves_prior_account_and_filters_unrelated_events():
    agent = _agent()
    try:
        _say(agent, 'Helen says Sam borrowed the violin from Julia.')
        _say(agent, 'Correction: Helen says Julia lent the violin to Oliver, not Sam.')
        _say(agent, 'Helen says Julia lent the guitar to Rachel.')
        for prompt in ('Can you explain what changed?', 'Can you explain what changed about the violin?',
                       'What changed?', 'What changed about the violin?'):
            _, answer = _say(agent, prompt)
            assert 'Earlier, Helen said Sam borrowed the violin from Julia.' in answer
            assert 'Helen now says Julia lent the violin to Oliver, not Sam.' in answer
            assert 'guitar' not in answer and 'Rachel' not in answer
        _, unrelated = _say(agent, 'What changed about the guitar?')
        assert "don't have a recorded correction" in unrelated
        assert 'violin' not in unrelated and 'Oliver' not in unrelated
        reader = _agent()
        try:
            _say(reader, answer)
            _, current = _say(reader, 'Who borrowed the violin?')
            _, original = _say(reader, 'Who originally borrowed the violin?')
            assert 'Oliver borrowed' in current and 'Sam' not in current
            assert 'Sam borrowed' in original and 'Oliver' not in original
        finally:
            reader.close()
    finally:
        agent.close()


def test_reconstruct_revision_from_released_explanation():
    writer = _agent()
    try:
        _say(writer, 'Leah says the tank holds ninety litres.')
        _say(writer, 'Victor says the tank holds sixty litres.')
        _say(writer, 'Victor now says the tank holds eighty litres instead.')
        _, explanation = _say(writer, 'Describe the discrepancy.')
        assert explanation
    finally:
        writer.close()
    reader = _agent()
    try:
        _say(reader, explanation)
        _, current = _say(reader, 'How much does Victor say the tank holds?')
        _, original = _say(reader, 'How much did Victor originally say it held?')
        _, actual = _say(reader, 'How much does the tank actually hold?')
        assert 'eighty' in current and 'sixty' not in current
        assert 'sixty' in original and 'eighty' not in original
        assert all(word in actual for word in ('Leah', 'Victor', 'ninety', 'eighty', "can't verify"))
        assert 'sixty' not in actual and 'the speaker' not in actual
    finally:
        reader.close()


def test_coordinated_report_with_local_subject_keeps_both_sources():
    agent = _agent()
    try:
        _say(agent, 'Nora first said the parcel was in the cellar, '
                    'but Omar now says the parcel is in the attic.')
        claims = {(c['source_key'], c['value_key'], c['revision_status'])
                  for n in agent.s.nodes('Proposition') for c in [agent.s.node(n)['attrs']]
                  if c.get('situation_claim') == 1}
        assert claims == {('nora', 'cellar', 'current'), ('omar', 'attic', 'current')}
    finally:
        agent.close()
