"""Small disposable checkpoint probes; no daemon, teacher or full profile."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import jabberwock_daemon as daemon
from substrate.world_adapter import WorldAdapter


def test_checkpoint_preserves_float_bits_across_repeated_loads(tmp_path):
    from contextlib import closing
    from math import nextafter, inf

    # A timestamp observed in a duplicate-only worker generation changed by
    # one ULP on graph_from_dict. Counts alone cannot detect that change.
    stamp = 1798256173.1194859
    samples = [stamp, nextafter(stamp, inf), nextafter(stamp, -inf),
               -0.0, 5e-324, 1.7976931348623157e308]
    path = tmp_path / "timestamp.save"
    with closing(WorldAdapter(seeds=())) as adapter:
        nodes = [adapter.s.add_node("SampleRecord", {"ts": value}) for value in samples]
        adapter.save(path)
    for _ in range(3):
        with closing(WorldAdapter.load(path)) as restored:
            actual = [restored.s.node(n)["attrs"]["ts"].hex() for n in nodes]
            assert actual == [value.hex() for value in samples]
            restored.save(path)


@pytest.mark.parametrize('keep', [0, -1])
def test_invalid_retention_preserves_previous_snapshot(tmp_path, keep):
    with pytest.raises(argparse.ArgumentTypeError):
        daemon._retention_count(str(keep))
    prior = tmp_path / 'snapshot-prior.save'
    prior.write_bytes(b'previous recovery point')
    with pytest.raises(ValueError):
        daemon.checkpoint(None, tmp_path, keep)
    assert list(tmp_path.iterdir()) == [prior]
    assert prior.read_bytes() == b'previous recovery point'


def test_failed_sync_does_not_prune_last_recovery_point(tmp_path, monkeypatch):
    adapter = WorldAdapter(seeds=())
    try:
        prior = daemon.checkpoint(adapter, tmp_path, 1)
        saved = prior.read_bytes()

        def fail_sync(fd):
            raise OSError('simulated sync failure')

        monkeypatch.setattr(daemon.os, 'fsync', fail_sync)
        with pytest.raises(OSError, match='simulated sync failure'):
            daemon.checkpoint(adapter, tmp_path, 1)
        assert list(tmp_path.iterdir()) == [prior]
        assert prior.read_bytes() == saved
    finally:
        adapter.close()


def test_partial_grammar_is_not_accepted(tmp_path):
    adapter = WorldAdapter(seeds=())
    try:
        path = daemon.checkpoint(adapter, tmp_path, 1)
        data = json.loads(path.read_text())
        data['grammar']['productions'].append({'src': None})
        path.write_text(json.dumps(data))
        with pytest.raises(ValueError, match='invalid grammar production at index'):
            WorldAdapter.load(path)
        with pytest.raises(RuntimeError, match='No complete checkpoint grammar'):
            daemon.boot(tmp_path, 'chat')
    finally:
        adapter.close()


def test_legacy_episode_priority_rule_is_refreshed_once(tmp_path, monkeypatch):
    from substrate import seed_loader

    sid = 'episodic_working_memory_core'
    path = Path(seed_loader.SEED_DIR) / f'{sid}.json'
    current = next(r for r in json.loads(path.read_text())['rules']
                   if r['name'] == 'episodic_prioritize_one_replay_per_cycle')

    def legacy(value):
        if isinstance(value, list):
            return [legacy(item) for item in value]
        if isinstance(value, dict):
            if (value.get('type') == 'IfThenElse'
                    and value.get('other', {}).get('key') == 'surprise'):
                return value['other']
            return {key: legacy(item) for key, item in value.items()}
        return value

    old = legacy(deepcopy(current))
    assert old != current
    (tmp_path / path.name).write_text(json.dumps({'id': sid, 'rules': [current]}))
    monkeypatch.setattr(seed_loader, 'SEED_DIR', tmp_path)
    adapter = WorldAdapter(seeds=())
    try:
        adapter.inner.add_rule(old)
        assert daemon._reconcile_seed_rules(adapter, seed_ids={sid}) > 0
        first = adapter.inner.export_rules()
        live = [r for r in first if r['active']]
        assert len(live) == 1
        assert daemon._canon_rule_body(live[0]) == daemon._canon_rule_body(current)
        assert daemon._reconcile_seed_rules(adapter, seed_ids={sid}) == 0
        assert len(adapter.inner.export_rules()) == len(first)
    finally:
        adapter.close()


@pytest.mark.parametrize("preserve", [True, False])
def test_old_independent_validation_is_inert_before_daemon_reconciliation(tmp_path, preserve):
    from substrate.seed_loader import manifest_for

    seed = "instruction_understanding"
    current = next(r for r in manifest_for(seed)["rules"]
                   if r["name"] == "iu_adopt_lesson_only_after_replay")
    # Pre-contract adoption checked only the two statuses. The serialized
    # lesson has a "passed" record but no contract or verified witness link.
    old = deepcopy(current)
    old["where"]["items"] = [term for term in current["where"]["items"]
                              if term.get("a", {}).get("key") in {"status", "outcome"}]
    assert len(old["where"]["items"]) == 2
    adapter = WorldAdapter(seeds=())
    path = tmp_path / "staged.save"
    try:
        adapter.inner.add_rule(old)
        add = adapter.s.add_node
        link = adapter.inner.add_edge_unchecked
        lesson = add("LessonCandidate", {"status": "staged"})
        check = add("UnderstandingCheck", {"status": "pending"})
        interpretation = add("InstructionInterpretation", {"status": "pending"})
        replay = add("LessonReplay", {"validation_kind": "independent_teacher_construction",
                                      "outcome": "passed"})
        link(lesson, "teaches_interpretation", interpretation)
        link(lesson, "validated_by", replay)
        link(interpretation, "has_understanding_check", check)
        link(adapter.agent, "has_teacher_weaning_metrics",
             add("TeacherWeaningMetrics", {"independent_replays": 0}))
        adapter.save(path)
    finally:
        adapter.close()
    saved = path.read_bytes()
    restored = WorldAdapter.load(path, preserve_rule_match_order=preserve)
    try:
        restored.inner.run_rules(100)
        assert restored.s.node(lesson)["attrs"]["status"] == "staged"
        assert restored.s.node(check)["attrs"]["status"] == "pending"
        assert restored.s.node(replay)["attrs"]["outcome"] == "passed"
        dormant, = restored.inner.export_rules()
        assert not dormant["active"] and dormant["name"] == old["name"]
        assert daemon._reconcile_seed_rules(restored, seed_ids={seed}) > 0
        assert daemon._reconcile_seed_rules(restored, seed_ids={seed}) == 0
        restored.inner.run_rules(100)
        assert restored.s.node(lesson)["attrs"]["status"] == "staged"
        assert path.read_bytes() == saved
    finally:
        restored.close()


@pytest.mark.parametrize('corrupt', ['missing', 'wrong_type', 'bad_production'])
def test_boot_selects_complete_older_grammar_and_preserves_admissible_moves(
        tmp_path, monkeypatch, corrupt):
    from contextlib import closing
    from substrate import seed_loader

    # Boot only the saved grammar, without importing unrelated seed content.
    empty = tmp_path / 'empty-seeds'
    empty.mkdir()
    monkeypatch.setattr(seed_loader, 'SEED_DIR', empty)
    with closing(WorldAdapter(seeds=())) as agent:
        agent.s.add_production({'src': {'type': 'ReviewSource', 'var': 's'},
                                'edge_type': 'allows',
                                'tgt': {'type': 'ReviewTarget', 'var': 't'}})
        src = agent.s.add_node('ReviewSource', {})
        assert agent.s.is_edge_admissible(src, 'allows', 'ReviewTarget')
        assert not agent.s.is_edge_admissible(src, 'allows', 'ReviewSource')
        old = daemon.checkpoint(agent, tmp_path, 2)
        agent.s.add_node('NewestMarker', {})
        latest = daemon.checkpoint(agent, tmp_path, 2)
    data = json.loads(latest.read_bytes())
    grammar = data['grammar']
    if corrupt == 'missing':
        del grammar['productions']
    elif corrupt == 'wrong_type':
        grammar['productions'] = {}
    else:
        grammar['productions'].append({'src': None})
    latest.write_text(json.dumps(data))
    originals = [p.read_bytes() for p in (old, latest)]
    with pytest.raises(daemon.CheckpointGrammarError):
        WorldAdapter.load(latest)
    resumed, source = daemon.boot(tmp_path, 'chat')
    with closing(resumed):
        assert source == 'checkpoint'
        assert not resumed.s.nodes('NewestMarker')
        assert resumed.s.is_edge_admissible(src, 'allows', 'ReviewTarget')
        assert not resumed.s.is_edge_admissible(src, 'allows', 'ReviewSource')
    assert [p.read_bytes() for p in (old, latest)] == originals


def test_stop_while_publishing_writer_lease_is_graceful(tmp_path):
    """Deliver a real SIGTERM only to a disposable child at the race boundary."""
    import subprocess
    import sys

    probe = """
from pathlib import Path
import signal
import sys
from scripts import ocelot_independent_worker as worker

paths = worker.Paths(Path(sys.argv[1]))
original = worker._atomic_write_json
previous = signal.getsignal(signal.SIGTERM)

def interrupt_on_publication(path, obj):
    original(path, obj)
    if path == paths.lease and obj['active']:
        signal.raise_signal(signal.SIGTERM)

worker._atomic_write_json = interrupt_on_publication
result = worker.run_worker(worker.Config(state=paths.root, once=True))
assert signal.getsignal(signal.SIGTERM) == previous
sys.exit(result)
"""
    state = tmp_path / 'stopping'
    proc = subprocess.run([sys.executable, '-c', probe, str(state)],
                          text=True, capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    assert json.loads(proc.stdout)['status'] == 'interrupted'
    assert not json.loads((state / 'lease.json').read_text())['active']
    assert json.loads((state / 'health.json').read_text())['status'] == 'interrupted'
    assert not (state / 'commit.json').exists()


def test_lease_publication_failure_releases_the_lock(tmp_path, monkeypatch):
    from scripts import ocelot_independent_worker as worker

    paths = worker.Paths(tmp_path / 'lease')
    lease = worker.WriterLease(paths)

    def no_space(path, payload):
        raise OSError("no room for lease")

    with monkeypatch.context() as patch:
        patch.setattr(worker, '_atomic_write_json', no_space)
        with pytest.raises(OSError, match='no room'):
            lease.acquire()
    try:
        assert not worker.status_state(paths)['lease_active']
        with worker.WriterLease(paths):
            assert worker.status_state(paths)['lease_active']
    finally:
        lease.release()
