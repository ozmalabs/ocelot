"""Scoped correction through the opt-in learner, without scheduler replay."""
from types import SimpleNamespace

import pytest

pytest.importorskip('substrate_rs')
from domains.dialogue_relation_learning import observe_turn
from substrate.boot_core import boot_core


CORRECTION = ('Kora holds four guests; that is its wug. The host checked the '
              'booking record and confirmed the earlier six was a typo.')


@pytest.fixture
def learner():
    s, root = boot_core(('conversation_relation_learning',))
    policy, = s.nodes('DialogueRelationLearningPolicy')
    s.set_attr(policy, 'enabled', 1.0)
    return SimpleNamespace(s=s, inner=s._inner, agent=root)


def turn(agent, text, session='A', speaker='Ada'):
    s = agent.s
    who = next((n for n in s.nodes('Interlocutor')
                if s.node(n)['attrs']['name'] == speaker), None)
    if who is None:
        who = s.add_node('Interlocutor', {'name': speaker})
    msg = s.add_node('Message', {'text': text, 'from': 'interlocutor',
                                 'conversation_session_id': session})
    event = s.add_node('EpisodicEvent', {'source_message_id': int(msg.value)})
    agent.inner.add_edge_unchecked(msg, 'sent_by', who)
    agent.inner.add_edge_unchecked(event, 'describes_message', msg)
    observe_turn(agent, msg, text)
    return msg


def rows(agent, msg):
    return [n for n in agent.s.nodes('DialogueRelationEvidence')
            if msg in agent.inner.neighbours(n, 'from_message')]


def test_only_the_referenced_claim_is_revised(learner):
    a = learner
    old, = rows(a, turn(a, 'Kora holds six guests; that is its wug.'))
    controls = [turn(a, 'Kora holds nine guests.', session='B'),
                turn(a, 'Kora holds six guests.', session='C'),
                turn(a, 'Kora holds six guests.', speaker='Bo'),
                turn(a, 'Kora holds six crates.'), turn(a, 'Mira holds six guests.'),
                turn(a, 'Kora holds four guests.', speaker='Teacher'),
                turn(a, 'Kora holds seven guests.')]
    a.inner.run_rules()
    before = {n: a.s.node(n)['attrs'] for m in controls for n in rows(a, m)}
    assert len(before) == len(controls)
    assert a.s.node(old)['attrs']['status'] == 'disputed'
    msg = turn(a, CORRECTION)
    assert not list(a.s.nodes('ResolvedDialogueRelationRevision'))
    a.inner.run_rules()
    a.inner.run_rules()
    rev, = a.s.nodes('ResolvedDialogueRelationRevision')
    assert list(a.inner.neighbours(msg, 'records_relation_revision')) == [rev]
    assert list(a.inner.neighbours(rev, 'supersedes_evidence')) == [old]
    fact, = a.inner.neighbours(rev, 'resolved_by_evidence')
    assert list(a.inner.neighbours(old, 'superseded_by')) == [fact]
    assert a.s.node(old)['attrs']['superseded_status'] == 'disputed'
    assert a.s.node(old)['attrs']['status'] == 'superseded'
    assert a.s.node(msg)['attrs']['relation_revision_status'] == 'resolved'
    assert a.s.node(rev)['attrs']['reported_verifier'] == 'the host'
    assert 'uncertainty' not in a.s.node(rev)['attrs']
    assert {a.s.node(n)['attrs']['evidence_kind'] for n in rows(a, msg)
            if a.s.node(n)['attrs']['status'] == 'provisional'} == {
                'quantity_fact', 'paired_example'}
    assert all(a.s.node(n)['attrs'] == attrs for n, attrs in before.items())


@pytest.mark.parametrize('case', ['ambiguous', 'other_session', 'other_speaker',
                                  'different_source', 'wrong_old', 'wrong_new', 'same',
                                  'other_alias', 'missing_scope'])
def test_unbound_correction_stays_pending(learner, case):
    a = learner
    session = {'other_session': 'B', 'missing_scope': ''}.get(case, 'A')
    prior = ('Kora holds six guests; that is its glim.' if case == 'other_alias'
             else 'Kora holds six guests.')
    old, = rows(a, turn(a, prior, session=session,
                        speaker='Bo' if case == 'other_speaker' else 'Ada'))
    if case == 'ambiguous':
        turn(a, 'Kora holds six guests.')
    if case == 'different_source':
        a.s.set_attr(old, 'reported_source', 'the notes')
    raw = {'wrong_old': CORRECTION.replace('six', 'seven'),
           'same': CORRECTION.replace('four', 'six')}.get(case, CORRECTION)
    msg = turn(a, raw, session='' if case == 'missing_scope' else 'A')
    if case == 'wrong_new':
        for n in rows(a, msg):
            a.s.set_attr(n, 'quantity', 9.0)
    a.inner.run_rules()
    assert not list(a.s.nodes('ResolvedDialogueRelationRevision'))
    assert a.s.node(old)['attrs']['status'] == 'provisional'
    assert {a.s.node(n)['attrs']['status'] for n in rows(a, msg)} == {'pending_revision'}


def test_unmatched_revision_cannot_confirm_an_alias_after_replay_and_reload(tmp_path):
    from scripts.qwen_semantic_acquisition_experiment import _boot, _idle
    from substrate.world_adapter import WorldAdapter

    agent = _boot(scheduler=True, learner=True)
    path = tmp_path / 'pending.save'
    try:
        agent.converse('Kora holds six guests.', speaker='Ada')
        reply = agent.converse(CORRECTION.replace('six', 'seven'), speaker='Ada')
        assert 'which earlier claim' in reply and 'recorded the correction' not in reply
        _idle(agent, epochs=64)
        agent.save(path)
    finally:
        agent.close()
    restored = WorldAdapter.load(path)
    try:
        reply = restored.converse("What is Kora's wug?", speaker='Ada', speech_act='question')
        assert "don't have a grounded meaning for 'wug'" in reply
        assert not list(restored.s.nodes('ResolvedDialogueRelationRevision'))
        assert not list(restored.s.nodes('GroundedDialogueRelationMapping'))
        assert not list(restored.s.nodes('DialogueRelationAnswerPlan'))
        evidence = [restored.s.node(n)['attrs'] for n in restored.s.nodes('DialogueRelationEvidence')]
        assert sorted((e['quantity'], e['status']) for e in evidence) == [
            (4, 'pending_revision'), (4, 'pending_revision'), (6, 'provisional')]
    finally:
        restored.close()
