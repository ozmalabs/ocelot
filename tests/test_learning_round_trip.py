"""Curriculum work can advance within one audit without replaying a selection."""
import io
import json
from datetime import datetime as RealDateTime, timezone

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


def test_scheduled_panel_runs_once_from_latest_checkpoint_when_due(
        monkeypatch, tmp_path):
    monkeypatch.setattr(worker.Path, 'home', lambda: tmp_path)
    report_path = worker._conversation_panel_path()
    report_path.parent.mkdir(parents=True)
    report_path.write_text(json.dumps({
        'schema': 'jabberwock_bulk_conversation_panel.v5',
        'evaluated_at': '2026-12-14T22:10:39.108701+00:00',
        'checkpoint_sha256': 'a' * 64,
        'graph_ingestion': {'ok': True, 'batch_id': 7},
    }))
    checkpoint_dir = (tmp_path / '.local/state/jabberwock-local-qwen'
                      / 'checkpoints')
    checkpoint_dir.mkdir(parents=True)
    old = checkpoint_dir / 'snapshot-old.save'
    latest = checkpoint_dir / 'snapshot-latest.save'
    old.write_bytes(b'old')
    latest.write_bytes(b'latest')

    now = RealDateTime(2026, 12, 15, 4, 11, tzinfo=timezone.utc)

    class Clock:
        @staticmethod
        def now(tz=None):
            return now if tz is not None else now.replace(tzinfo=None)

        @staticmethod
        def fromisoformat(value):
            return RealDateTime.fromisoformat(value)

    monkeypatch.setattr(worker, 'datetime', Clock)
    invocations = []

    def run(argv, **kwargs):
        invocations.append((argv, kwargs))
        output = argv[argv.index('--output') + 1]
        report = {
            'schema': 'jabberwock_bulk_conversation_panel.v5',
            'evaluated_at': now.isoformat(),
            'checkpoint_sha256': 'b' * 64,
            'summary': {'passed': 3, 'total': 5},
            'graph_ingestion': {
                'ok': True, 'batch_id': 8, 'concern_ids': [101, 102],
            },
        }
        with open(output, 'w', encoding='utf-8') as stream:
            json.dump(report, stream)

    monkeypatch.setattr(worker.subprocess, 'run', run)
    log_path = tmp_path / 'status.log'
    result = worker._maybe_refresh_conversation_panel(log_path)

    assert result == {
        'state': 'conversation_panel_completed',
        'passed_cases': 3, 'total_cases': 5,
        'batch_id': 8, 'concern_count': 2,
    }
    assert len(invocations) == 1
    argv, kwargs = invocations[0]
    assert argv[2] == str(latest)
    assert argv[-1] == '--ingest'
    assert kwargs['timeout'] == 1800

    # The just-completed report is current, so idle polling must not start a
    # second panel or re-ingest its batch.
    assert worker._maybe_refresh_conversation_panel(log_path)['state'] == \
        'conversation_panel_current'
    assert len(invocations) == 1
