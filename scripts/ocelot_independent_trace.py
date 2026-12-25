"""Offline checkpoint characterization. No training or live daemon access."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile

import substrate_rs as rs
from domains.comprehend_text import comprehend_text
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'evaluation/reports/qwen_persistent_post_wordplay_cycle_20261218.save'
DIGEST = '0fa4482098494d7572bf872d32ac2f554ad4450bf228eb2afa95e1c18d8fd2cd'
WATCH = ('SelfConcern', 'SelfCurriculumSelection', 'TeacherRequest', 'TeacherEvidence',
         'LessonCandidate', 'LessonReplay', 'LearnedInstructionConstruction', 'HostAction')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def attrs(agent, number):
    return agent.s.node(rs.NodeID(number))['attrs']


def rules(agent):
    return [{k: v for k, v in r.items() if k != 'content_hash'}
            for r in agent.inner.export_rules()]


def inventory(agent):
    return {kind: {n.value: agent.s.node(n)['attrs'].get('status')
                   for n in agent.s.nodes(kind) if agent.s.has_node(n)} for kind in WATCH}


def trace(path, text):
    agent = WorldAdapter.load(str(path))
    try:
        if agent.s.node(agent.agent)['attrs']['local_qwen_teacher_enabled']:
            raise RuntimeError('teacher enabled after reload')
        before = inventory(agent)
        comp = comprehend_text(agent, text)
        prediction = {'intent': comp.intent, 'path': comp.dispatch.get('path'),
                      'target': comp.dispatch.get('target'), 'object': comp.dispatch.get('object')}
        mid = agent.ingest_turn(text, speaker='user')
        for _ in range(20):  # same bounded release protocol as qwen_live_cycle_transfer_generic
            agent.tick(max_steps=200)
            agent.comprehend()
            agent.settle_post_comprehension_authority([mid.value])
            reply = agent.release_graph_selected_response(mid)
            if reply:
                break
        message = agent.s.node(mid)['attrs']
        edges = agent.s.incident_edges(mid)
        interpretations = [attrs(agent, e['tgt']) for e in edges if e['type'] == 'has_interpretation']
        after = inventory(agent)
        delta = {k: [{'id': i, 'before': before[k].get(i), 'after': after[k].get(i),
                      'new': i not in before[k], 'removed': i not in after[k]}
                     for i in sorted(before[k].keys() | after[k].keys())
                     if i not in before[k] or i not in after[k] or before[k][i] != after[k][i]]
                 for k in WATCH}
        return {'text': text, 'prediction': prediction, 'mid': mid.value, 'released': reply,
                'message': {k: message.get(k) for k in ('comp_dispatch_path', 'comp_intent',
                            'turn_interpretation_conflict', 'comp_object', 'comp_reply_text')},
                'interpretations': [{k: a.get(k) for k in ('intent', 'dispatch_path', 'native_kind',
                                     'kind_conflict', 'arbitration_basis')} for a in interpretations],
                'about_message': [{'id': e['src'], 'content': attrs(agent, e['src']).get('content')}
                                  for e in edges if e['type'] == 'about_message' and e['tgt'] == mid.value],
                'status_delta': delta}
    finally:
        agent.close()


def run(path):
    if digest(BASE) != DIGEST:
        raise ValueError('checkpoint differs from frozen OMP snapshot')
    agent = WorldAdapter.load(str(BASE))
    try:
        agent.s.set_attr(agent.agent, 'local_qwen_teacher_enabled', 0)
        original = rules(agent)
        writers = {r['name']: r['match'] for r in agent.inner.export_rules() if r['active']
                   and any(e[0] == 'add_node' and e[2] == 'LessonCandidate' for e in r['effects'])}
        source = attrs(agent, 39012)
        history = {'reply': source['turn_reply_surface'], 'intent': source['comp_intent'],
                   'interpretation': source['communication_interpretation_id'].value,
                   'prior_operation': attrs(agent, 136172)['operation'],
                   'staged_lesson_edges': agent.s.incident_edges(rs.NodeID(215738))}
        cases = {'original_request': attrs(agent, 38638)['text'], 'correction': source['text'],
                 'bare_object': 'Improve reasoning.', 'possessive': 'Improve your reasoning.',
                 'direct': 'Choose one useful capability from your unresolved concerns.',
                 'coinage': 'What is frobulation?', 'identity': 'What is your name?'}
        agent.save(str(path))
    finally:
        agent.close()
    resumed = WorldAdapter.load(str(path))
    try:
        restored = rules(resumed)
        reordered = [a['name'] for a, b in zip(original, restored) if a['match'] != b['match']]
        for rule in original + restored:
            rule['match'].sort()
        if restored != original:
            raise RuntimeError('rule inventory changed across reload')
    finally:
        resumed.close()
    return {'checkpoint': BASE.name, 'sha256': DIGEST, 'rules': len(original),
            'active': sum(bool(r['active']) for r in original), 'history': history,
            'match_order_changes': reordered, 'lesson_writers': writers,
            'cases': {k: trace(path, t) for k, t in cases.items()},
            'sources': {str(p.relative_to(ROOT)): digest(p) for p in (
                Path(__file__).resolve(), ROOT / 'substrate/world_adapter.py',
                ROOT / 'domains/comprehend_text.py', ROOT / 'domains/teacher_construction_replay.py',
                ROOT / 'runners/dsl/python/substrate_rs/_native.abi3.so')}}


if __name__ == '__main__':
    attempts = []

    def deny(event, args):
        if event in ('socket.connect', 'socket.sendto', 'subprocess.Popen', 'os.system'):
            attempts.append(event)
            raise PermissionError(event)

    sys.addaudithook(deny)
    with tempfile.TemporaryDirectory() as directory:
        report = run(Path(directory) / 'disabled.save')
    report['blocked_python_io'] = attempts
    print(json.dumps(report, indent=2, sort_keys=True))
