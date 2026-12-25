"""Small disposable checkpoint probes; no daemon, teacher or full profile."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import jabberwock_daemon as daemon
from substrate.world_adapter import WorldAdapter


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
