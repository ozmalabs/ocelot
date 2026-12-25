"""Rebuild the revision rules in the existing conversation relation manifest.

Run with `python -m tools.build_conversation_relation_learning_seed`.
The original induction and answer rules are authored in the manifest.
"""
import json
from pathlib import Path

from tools.build_arc_goals_seed import A, AND, COUNT, EQ, FILT, L, LT, NEIGH, NOT, OR, V


PATH = Path(__file__).resolve().parents[1] / 'seeds/conversation_relation_learning.json'
SESSION = 'conversation_session_id'
HAS = 'has_dialogue_relation_evidence'
EVIDENCE = 'DialogueRelationEvidence'
REVISION = 'ResolvedDialogueRelationRevision'
LINKS = [('Message', 'records_relation_revision', REVISION),
         (REVISION, 'resolved_by_evidence', EVIDENCE),
         (REVISION, 'supersedes_evidence', EVIDENCE),
         (EVIDENCE, 'superseded_by', EVIDENCE)]


def attr(node, key):
    return A(V(node), key)


def is_value(node, key, value):
    return EQ(attr(node, key), L(value))


def same(left, right, key):
    return EQ(attr(left, key), attr(right, key))


def present(node, key):
    return AND(NOT(is_value(node, key, None)), NOT(is_value(node, key, '')))


def copy_attr(node, key):
    return {'__term__': attr(node, key)}


def antecedent(row):
    # Count historical matches too: an ambiguous reference must not silently
    # acquire a target when another revision retires one of its candidates.
    return AND(
        LT(attr(row, 'source_message_id'), attr('new', 'source_message_id')),
        *(same(row, 'new', key) for key in (
            SESSION, 'entity_key', 'relation_key', 'unit', 'source_speaker',
            'reported_source', 'provenance_kind')),
        OR(is_value(row, 'alias', ''), is_value('new', 'alias', ''),
           same(row, 'new', 'alias')),
        is_value(row, 'claim_stance', 'assertion'),
        EQ(attr(row, 'quantity'), attr('new', 'revision_previous_quantity')),
    )


def revision_rules():
    common = dict(area='dialogue_relation_learning', order=1,
                  latency_class='hard_realtime')
    enabled = is_value('pol', 'enabled', 1.0)
    pending = is_value('new', 'status', 'pending_revision')
    source = [['agent', 'has_conversation_relation_policy', 'pol'],
              ['agent', HAS, 'new'], ['new', 'from_message', 'msg']]
    revision = {
        'schema': 'resolved_dialogue_relation_revision.v1',
        'status': 'resolved_by_attributed_source_report',
        'previous_quantity': copy_attr('old', 'quantity'),
        'current_quantity': copy_attr('new', 'quantity'),
        'reported_verifier': copy_attr('new', 'revision_reported_verifier'),
        'reporting_speaker': copy_attr('new', 'source_speaker'),
        **{k: copy_attr('new', k) for k in (
            SESSION, 'entity_key', 'relation_key', 'unit', 'source_message_id')},
    }
    yield dict(common, name='drl_resolve_scoped_quantity_revision',
        match=source + [['msg', 'sent_by', 'speaker'], ['agent', HAS, 'old'],
                        ['old', 'from_message', 'prior'], ['prior', 'sent_by', 'speaker']],
        where=AND(enabled, pending, is_value('new', 'evidence_kind', 'quantity_fact'),
            is_value('new', 'claim_stance', 'correction'),
            is_value('new', 'reported_source', ''),
            *(present('new', key) for key in (SESSION, 'entity_key', 'relation_key',
                'unit', 'source_speaker', 'provenance_kind', 'revision_reported_verifier',
                'revision_current_quantity', 'revision_previous_quantity')),
            NOT(is_value('new', 'source_speaker', 'unknown')),
            EQ(attr('new', 'source_speaker'), attr('speaker', 'name')),
            same('msg', 'new', SESSION), same('prior', 'old', SESSION),
            *(EQ(COUNT(NEIGH(V(m), 'sent_by')), L(1)) for m in ('msg', 'prior')),
            EQ(attr('new', 'entity_key'), attr('new', 'revision_entity_key')),
            EQ(attr('new', 'quantity'), attr('new', 'revision_current_quantity')),
            NOT(EQ(attr('new', 'quantity'), attr('new', 'revision_previous_quantity'))),
            OR(is_value('old', 'status', 'provisional'), is_value('old', 'status', 'disputed')),
            antecedent('old'),
            EQ(COUNT(FILT(NEIGH(V('agent'), HAS), 'candidate', antecedent('candidate'))), L(1))),
        effects=[
            ['add_node', 'revision', REVISION, revision],
            ['add_edge', 'msg', 'records_relation_revision', 'revision', {}],
            ['add_edge', 'revision', 'resolved_by_evidence', 'new', {}],
            ['add_edge', 'revision', 'supersedes_evidence', 'old', {}],
            ['add_edge', 'old', 'superseded_by', 'new', {}],
            ['set_attr', 'old', 'superseded_status', copy_attr('old', 'status')],
            ['set_attr', 'old', 'superseded_by_message_id', copy_attr('new', 'source_message_id')],
            ['set_attr', 'old', 'revision_resolution', 'rejected_by_resolved_correction'],
            ['set_attr', 'old', 'status', 'superseded'],
            ['set_attr', 'new', 'revision_status', 'resolved_revision'],
            ['set_attr', 'new', 'status', 'provisional'],
            ['set_attr', 'msg', 'relation_revision_status', 'resolved'],
            ['set_attr', 'msg', 'relation_revision_reported_verifier',
             copy_attr('new', 'revision_reported_verifier')],
        ])
    yield dict(common, name='drl_release_resolved_alias_example',
        match=source + [['msg', 'records_relation_revision', 'revision'],
                        ['revision', 'resolved_by_evidence', 'fact']],
        where=AND(enabled, pending, is_value('new', 'evidence_kind', 'paired_example'),
            is_value('new', 'provenance_kind', 'explicit_alias_link_in_verified_correction'),
            *(same('new', 'fact', k) for k in (SESSION, 'entity_key', 'relation_key',
                                              'quantity', 'alias'))),
        effects=[['set_attr', 'new', 'status', 'provisional']])


def build(seed):
    seed['version'] = '1.1.0'
    for src, edge, tgt in LINKS:
        provenance = f'dialogue_relation_learning:{edge}:{src}:{tgt}'
        if not any(p['provenance'] == provenance for p in seed['productions']):
            seed['productions'].append(dict(provenance=provenance, edge_type=edge,
                src=dict(type=src, var='src'), tgt=dict(type=tgt, var='tgt')))
    rules = {r['name']: r for r in seed['rules']}
    for rule in revision_rules():
        rules[rule['name']] = rule
    # Ordinary disputes may neither cross sessions nor rewrite independent
    # evidence on the strength of an attributed correction.
    guards = rules['drl_dispute_conflicting_attributed_quantities']['where']['items']
    for guard in (same('a', 'b', SESSION), present('a', SESSION),
                  *(NOT(is_value(n, 'claim_stance', 'correction')) for n in ('a', 'b'))):
        if guard not in guards:
            guards.append(guard)
    seed['rules'] = list(rules.values())
    return seed


if __name__ == '__main__':
    PATH.write_text(json.dumps(build(json.loads(PATH.read_text())), indent=2,
                               ensure_ascii=False) + '\n')
