"""Exercise the shipped history rule alone, without booting the conversation stack."""
import json
from pathlib import Path

import pytest
from substrate_rs import Substrate


@pytest.fixture(scope='module')
def history_rule():
    seed = Path(__file__).resolve().parents[1] / 'seeds/situation_conversation.json'
    with seed.open('rb') as stream:
        line = next(row for row in stream if row.startswith(b'{"name":"sc_answer_before_named_recipient"'))
    assert len(line) < 256 * 1024  # Repeated search expansion previously occupied 38 MB.
    return json.loads(line.rstrip(b',\n'))


@pytest.mark.parametrize('versions,prior,action', [
    (0, 0, 'unknown'), (1, 0, 'unknown'), (1, 1, 'answer'),
    (1, 2, 'unknown'), (2, 1, 'clarify'),
])
def test_direct_history_requires_unique_version_and_predecessor(history_rule, versions, prior, action):
    graph = Substrate()._inner
    graph.add_rule(history_rule)
    edge = graph.add_edge_unchecked
    agent = graph.add_node('Agent', {})
    turn = graph.add_node('SituationTurn', dict(is_latest=1, session_id='s', message_id='m'))
    query = graph.add_node('SituationQuery', dict(
        session_id='s', turn_sequence=10, references_settled=1, include_prior=1,
        predicate_key='borrow', focus_primary='person', grammatical_object='flute',
        topic_key='flute', topic_display='the flute'))
    edge(agent, 'situation_query', query)
    edge(turn, 'situation_turn_query', query)
    edge(query, 'situation_token', graph.add_node('SituationToken', dict(
        dep='pobj', head_lemma='before', pos='PROPN', nominal_key='david', surface='David')))
    claim = dict(session_id='s', predicate_key='borrow', predicate_display='borrowed',
                 predicate_surface='borrowed', polarity='affirmed', object_key='flute',
                 object_display='the flute', source_kind='person', time_value='Monday')
    for i in range(versions):
        current = graph.add_node('SituationClaim', dict(claim, subject_display='David',
            source_key=str(i), turn_sequence=4, evidence_id=f'report-{i}'))
        edge(agent, 'situation_claim', current)
        for speaker in ['unrelated'] + [str(i)] * prior:
            old = graph.add_node('SituationClaim', dict(claim, subject_display='Ada',
                source_key=speaker, source_display='Rae', turn_sequence=2,
                revision_status='superseded_but_retained'))
            edge(agent, 'situation_claim', old)
            edge(current, 'situation_supersedes', old)
    graph.run_rules(max_steps=3)
    fragment, = graph.nodes('SituationResponseDraft')
    reply = graph.node(fragment)['attrs']
    assert reply['action'] == action
    assert reply['text'] == {
        'unknown': 'I have no earlier matching report for the flute before David.',
        'clarify': 'Which report do you mean? Please specify the speaker or date.',
        'answer': 'Earlier, Rae said Ada borrowed the flute. That was the earlier report, not evidence of a separate loan.',
    }[action]
    attrs = graph.node(query)['attrs']
    assert attrs['history_offer'] == ('pending' if versions > 1 else 'closed')
    assert sorted(attrs['history_ids']) == [f'report-{i}' for i in range(versions)]
