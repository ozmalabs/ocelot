"""Small real worker checkpoints; isolate the expensive candidate experiments."""
from contextlib import closing
from dataclasses import replace
import json
import shutil

import pytest

from scripts import ocelot_autonomous_causal_investigator as v1
from scripts import ocelot_autonomous_causal_investigator_v2 as v2
from scripts import ocelot_autonomous_causal_investigator_v3 as v3
from scripts import ocelot_independent_worker as worker


@pytest.fixture(params=[v1, v2, v3], ids=['v1', 'v2', 'v3'])
def case(request, tmp_path, monkeypatch):
    api = request.param
    wp = worker.Paths(tmp_path / 'worker')
    wp.ensure()
    config = api.Config(state=str(tmp_path / 'investigator'), worker_state=str(wp.root))
    paths = api.Paths(config.state)
    paths.ensure()
    with closing(worker.WorldAdapter(seeds=[])) as agent:
        parent = worker._commit_generation(
            agent, wp, {}, phase='init', cursor={'offset': 12}, ledger={'seen': 1},
            validation_cases=[], counters={}, config=worker.Config(state=wp.root))
        agent.s.add_node('Marker', {'value': 'applied'})
        agent.save(str(paths.candidate_checkpoint))
    api._atomic_json(paths.commit, dict(parent, schema=api.COMMIT_SCHEMA))
    shutil.copy(wp.safe_path(parent['active_checkpoint']), paths.safe_path(parent['active_checkpoint']))
    api._atomic_json(paths.candidate_manifest, {
        'repair_key': 'key', 'repair_status': 'adopted', 'parent_generation': 1,
        'parent_checkpoint_sha256': parent['checkpoint_sha256'], 'worker_state': str(wp.root),
        'candidate_sha256': worker._sha_file(paths.candidate_checkpoint),
    })
    monkeypatch.setattr(api.ci if api is v1 else api.cv, 'adopted_rows',
                        lambda agent: [{'repair_key': 'key', 'status': 'adopted'}])
    if api is not v1:
        monkeypatch.setattr(api, '_verify_candidate_preapply', lambda *args: {'verified': True})
    return api, config, paths, wp


def test_candidate_requires_an_explicit_worker_identity(case):
    api, config, paths, wp = case
    before = wp.commit.read_bytes()
    candidate = json.loads(paths.candidate_manifest.read_text())
    del candidate['worker_state']
    api._atomic_json(paths.candidate_manifest, candidate)
    with pytest.raises(api.StaleBase):
        api.apply_to_worker(config, repair_key='key', reason='legacy candidate')
    assert wp.commit.read_bytes() == before


@pytest.mark.parametrize('boundary', ['checkpoint', 'worker', 'receipt'])
def test_interrupted_apply_then_native_rollback(case, monkeypatch, boundary):
    api, config, paths, wp = case
    fail_after = {'checkpoint': wp.checkpoints / 'gen-000002.save',
                  'worker': wp.commit, 'receipt': paths.applied}[boundary]
    module = api if boundary == 'receipt' else worker
    write = module._write_fsync

    def interrupt(path, *args, **kwargs):
        write(path, *args, **kwargs)
        if path == fail_after:
            raise OSError('interrupted')

    with monkeypatch.context() as patch:
        patch.setattr(module, '_write_fsync', interrupt)
        with pytest.raises(OSError, match='interrupted'):
            api.apply_to_worker(config, repair_key='key', reason='original')
    receipt = api.apply_to_worker(config, repair_key='key', reason='retry')
    current = worker._load_commit(wp)
    assert current['causal_application'] == receipt
    assert current['generation'] == 2 and current['counters']['repair_applications'] == 1
    assert current['snapshots'][-1] == worker._snapshot_entry(current)
    assert current['snapshots'][-1]['rules'] == 0
    assert api.rollback_worker(config, reason='undo')['status'] == 'rolled_back'
    restored = worker._load_commit(wp)
    assert restored['checkpoint_sha256'] == receipt['pre_apply_sha256']
    assert restored['snapshots'][-1] == worker._snapshot_entry(restored)
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(config, reason='twice')
    for generation in (2, 3):
        worker.rollback_state(wp, config=worker.Config(state=wp.root), to_generation=generation)
        assert worker._load_commit(wp)['checkpoint_sha256'] == restored['snapshots'][generation-1]['sha256']


def test_rollback_identity_and_leases(case, tmp_path):
    api, config, paths, wp = case
    receipt = api.apply_to_worker(config, repair_key='key', reason='test')
    clone = shutil.copytree(wp.root, tmp_path / 'clone')
    files = {path: path.read_bytes() for path in clone.rglob('*') if path.is_file()}
    original = wp.commit.read_bytes()
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(replace(config, worker_state=str(clone)), reason='wrong root')
    assert {path: path.read_bytes() for path in clone.rglob('*') if path.is_file()} == files
    for lease in (worker.WriterLease(wp), api.WriterLease(paths)):
        with lease, pytest.raises(api.LeaseHeld):
            api.rollback_worker(config, reason='busy')
    api._atomic_json(paths.applied, dict(receipt, repair_key='another'))
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(config, reason='wrong provenance')
    api._atomic_json(paths.applied, receipt)
    assert wp.commit.read_bytes() == original
    current = worker._load_commit(wp)
    parent = current['snapshots'][0]
    changed_bytes = dict(current, active_checkpoint=parent['file'],
                         checkpoint_sha256=parent['sha256'], checkpoint_bytes=parent['bytes'])
    for changed in (dict(current, generation=3), changed_bytes):
        worker._atomic_write_json(wp.commit, changed)
        with pytest.raises(api.RollbackFailed):
            api.rollback_worker(config, reason='stale')
        assert worker._load_commit(wp) == changed


@pytest.mark.parametrize('own', [True, False])
def test_stop_after_checkpoint_before_publish(case, monkeypatch, own):
    api, config, paths, wp = case
    stop = paths.stop if own else wp.stop
    write = worker._write_fsync

    def stop_after_copy(path, *args, **kwargs):
        write(path, *args, **kwargs)
        if path.parent == wp.checkpoints:
            stop.touch()

    for action, kwargs in [(api.apply_to_worker, {'repair_key': 'key'}),
                           (api.rollback_worker, {})]:
        before = wp.commit.read_bytes()
        with monkeypatch.context() as patch:
            patch.setattr(worker, '_write_fsync', stop_after_copy)
            with pytest.raises(api.StopFlagged):
                action(config, reason='stop', **kwargs)
        assert wp.commit.read_bytes() == before
        stop.unlink()
        action(config, reason='resume', **kwargs)


def test_interrupted_rollback_reconciles_the_original_receipt_once(case, monkeypatch):
    api, config, paths, wp = case
    applied = api.apply_to_worker(config, repair_key='key', reason='start')
    write = worker._atomic_write_json

    def interrupt(path, value):
        write(path, value)
        if path == wp.commit:
            raise InterruptedError('worker rollback published')

    with monkeypatch.context() as patch:
        patch.setattr(worker, '_atomic_write_json', interrupt)
        with pytest.raises(InterruptedError, match='rollback published'):
            api.rollback_worker(config, reason='original undo')
    before = worker._load_commit(wp)
    assert before['generation'] == 3
    assert before['checkpoint_sha256'] == applied['pre_apply_sha256']
    assert json.loads(paths.applied.read_bytes()) == applied
    for stop in (wp.stop, paths.stop):
        stop.touch()
        with pytest.raises(api.StopFlagged):
            api.rollback_worker(config, reason='stop')
        stop.unlink()
    for stale in (dict(before, generation=4), dict(before, cursor={'offset': 13}),
                  dict(before, ledger={'seen': 2}), dict(before, label='unrelated'),
                  dict(before, causal_rollback={}), dict(before, snapshots=before['snapshots'][-1:])):
        worker._atomic_write_json(wp.commit, stale)
        with pytest.raises(api.RollbackFailed):
            api.rollback_worker(config, reason='stale')
        assert worker._load_commit(wp) == stale
        assert json.loads(paths.applied.read_bytes()) == applied
    worker._atomic_write_json(wp.commit, before)
    api._atomic_json(paths.applied, dict(applied, repair_key='another'))
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(config, reason='wrong application')
    api._atomic_json(paths.applied, applied)
    result = api.rollback_worker(config, reason='retry')
    assert result['status'] == 'rolled_back' and result['reason'] == 'original undo'
    assert worker._load_commit(wp) == before
    if api is v1:
        assert json.loads(paths.applied.read_bytes()) == result
    else:
        assert not paths.applied.exists()
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(config, reason='repeat')


def test_changed_rollback_parent_cannot_rewind_worker(case):
    api, config, paths, wp = case
    api.apply_to_worker(config, repair_key='key', reason='start')
    before = wp.commit.read_bytes()
    target = wp.safe_path(json.loads(before)['snapshots'][0]['file'])
    target.write_bytes(target.read_bytes() + b' ')
    with pytest.raises(api.RollbackFailed):
        api.rollback_worker(config, reason='bad target')
    assert wp.commit.read_bytes() == before
    assert json.loads(paths.applied.read_bytes())['status'] == 'applied'
