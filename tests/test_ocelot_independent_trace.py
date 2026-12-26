"""Regression probes for the target-preservation boundary and frozen trace."""
import json

import pytest

from scripts.ocelot_independent_trace import ROOT, WorldAdapter, comprehend_text


@pytest.mark.parametrize('text,candidates', [
    ('Improve reasoning.', {'reasoning'}),
    ('Improve your reasoning.', {'your', 'reasoning'}),
])
def test_instruction_retains_capability_and_candidates(text, candidates):
    adapter = WorldAdapter(seeds=())
    try:
        prediction = comprehend_text(adapter, text)
        evidence = prediction.dispatch['language_evidence']
        assert prediction.dispatch['object'] == 'reasoning'
        assert evidence['action_target'] == 'reasoning'
        assert evidence['action_target_head'] == 'reasoning'
        got = {item['surface'] for item in evidence['action_target_candidates']}
        assert got == candidates
        selected = [item['surface'] for item in evidence['action_target_candidates']
                    if item.get('selected') == 1]
        assert selected == ['reasoning']
    finally:
        adapter.close()


def test_true_pronoun_and_ambiguity_preserve_competing_meaning():
    adapter = WorldAdapter(seeds=())
    try:
        pronoun = comprehend_text(adapter, 'Improve it.')
        pronoun_evidence = pronoun.dispatch['language_evidence']
        assert pronoun.dispatch['object'] == 'it'
        assert pronoun_evidence['referent_status'] == 'unresolved'
        assert pronoun_evidence['anaphoric_reference'] is True

        ambiguous = comprehend_text(adapter, 'Improve reasoning and understanding.')
        ambiguous_evidence = ambiguous.dispatch['language_evidence']
        assert ambiguous.dispatch['object'] is None
        assert ambiguous_evidence['referent_status'] == 'unresolved'
        assert ambiguous_evidence['repair_evidence'] == 'ambiguous_action_target'
        assert ambiguous_evidence['action_target_alternatives'] == [
            'reasoning', 'understanding']
        assert {item['surface'] for item in
                ambiguous_evidence['action_target_candidates']} == {
                    'reasoning', 'understanding'}
    finally:
        adapter.close()


def test_frozen_offline_trace_isolated_and_grounded():
    report = json.loads((ROOT / 'evaluation/reports/ocelot_independent_learning_20261218.json').read_text())
    assert not report['blocked_python_io']
    for case in report['cases'].values():
        for kind in ('TeacherRequest', 'TeacherEvidence', 'HostAction', 'LessonCandidate',
                     'LessonReplay', 'LearnedInstructionConstruction'):
            assert not case['status_delta'][kind], (case['text'], kind)
    correction = report['cases']['correction']
    assert correction['about_message'][0]['id'] == correction['status_delta']['SelfConcern'][0]['id']
    assert correction['about_message'][0]['content'] == correction['prediction']['object']
    assert report['cases']['original_request']['prediction']['target'] == 'self_curriculum'
    assert report['cases']['coinage']['prediction']['path'] == 'wordplay'
