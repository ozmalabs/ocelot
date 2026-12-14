"""Curriculum work can advance within one audit without replaying a selection."""
import io
import json

from scripts import qwen_curriculum_wait as worker
from scripts import qwen_bulk_conversation_panel as panel


def test_same_batch_handoff_and_bounded_stall(monkeypatch, tmp_path):
    monkeypatch.setattr(worker.Path, 'home', lambda: tmp_path)
    report = worker._conversation_panel_path()
    report.parent.mkdir(parents=True)
    digest = 'a' * 64
    report.write_text(json.dumps({'schema': 'jabberwock_bulk_conversation_panel.v5',
                                 'checkpoint_sha256': digest,
                                 'graph_ingestion': {'batch_id': 7, 'ok': True}}))
    progress = {'batch': 7, 'active': 1, 'selections': [{'concerns': [1], 'requests': [5]}],
                'requests': [{'id': 5, 'status': 'completed'}],
                'gaps': [{'id': i, 'checkpoint': digest} for i in (1, 2, 3)]}
    sent = []
    now = [1000]
    monkeypatch.setattr(worker.time, 'time', lambda: now[0])

    def respond(request, timeout):
        if isinstance(request, str):
            assert request.endswith('curriculum-progress?batch=7')
            return io.BytesIO(json.dumps(progress).encode())
        sent.append(request.data)
        return io.BytesIO(b'{"ok":true,"turn_id":99}')

    monkeypatch.setattr(worker, 'urlopen', respond)
    def poll():
        return worker._maybe_open_conversation_curriculum(tmp_path)['state']

    assert poll().endswith('waiting_for_teacher')
    progress['active'] = 0
    assert poll().endswith('selection_requested')
    assert poll().endswith('waiting_for_graph_selection')
    now[0] += 181
    assert poll().endswith('selection_requested')
    now[0] += 181
    assert poll().endswith('no_progress')
    progress['selections'].append({'concerns': [2], 'requests': []})
    assert poll().endswith('waiting_for_teacher')
    progress['selections'][-1]['requests'] = [6]
    progress['requests'].append({'id': 6, 'status': 'completed'})
    assert poll().endswith('selection_requested')
    progress['selections'].append({'concerns': [3], 'requests': [7]})
    progress['requests'].append({'id': 7, 'status': 'completed'})
    assert poll().endswith('no_open_gap')
    assert len(sent) == 3


def test_parallel_panel_preserves_traces_and_scores(monkeypatch, tmp_path):
    checkpoint = tmp_path / 'snapshot.save'
    checkpoint.write_bytes(b'pinned')
    monkeypatch.setattr(panel.time, 'time_ns', lambda: 123)

    def dialogue(path, turns, *, label, trace_output):
        assert path.read_bytes() == b'pinned'
        trace_output.append({'scenario': label, 'turns': [
            {'question': q, 'reply': label, 'trace': {}} for q in turns]})
        return [label] * len(turns)

    monkeypatch.setattr(panel, '_dialogue', dialogue)
    monkeypatch.setenv('OCELOT_PANEL_WORKERS', '1')
    serial = panel.evaluate(checkpoint)
    monkeypatch.setenv('OCELOT_PANEL_WORKERS', '2')
    parallel = panel.evaluate(checkpoint)
    for key in ('summary', 'cases', 'diagnostic_traces', 'checkpoint_sha256'):
        assert serial[key] == parallel[key]
