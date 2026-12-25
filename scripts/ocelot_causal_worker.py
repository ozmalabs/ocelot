"""Worker publication shared by the three causal investigator CLIs.

The investigator supplies its checkpoint reader, schema and CLI exceptions.
The worker commit is authoritative; applied.json is a recoverable receipt.
"""
from contextlib import closing, contextmanager
import json
from pathlib import Path

from scripts import ocelot_independent_worker as worker


def _check_stop(api, paths, wp):
    if paths.stop.exists() or wp.stop.exists():
        raise api.StopFlagged("STOP flag present")


@contextmanager
def _transaction(api, config):
    paths = api.Paths(config.state)
    wp = worker.Paths(Path(config.worker_state))
    _check_stop(api, paths, wp)
    if not wp.commit.is_file() or wp.commit.is_symlink() or wp.root == paths.root:
        raise api.StateCorrupt("invalid worker state")
    try:
        with api.WriterLease(paths), worker.WriterLease(wp):
            _check_stop(api, paths, wp)
            current = worker._load_commit(wp)
            if current is None or wp.commit.is_symlink():
                raise api.StateCorrupt("worker commit unavailable")
            if type(current['generation']) is not int or current['generation'] < 1:
                raise api.StateCorrupt("invalid worker generation")
            worker._verify_checkpoint(
                wp, current, load=False,
                max_checkpoint_bytes=config.max_upstream_checkpoint_bytes)
            yield paths, wp, current
    except worker.LeaseHeld as exc:
        raise api.LeaseHeld(str(exc)) from exc
    except worker.LimitExceeded as exc:
        raise api.LimitExceeded(str(exc)) from exc
    except worker.RollbackFailed as exc:
        raise api.RollbackFailed(str(exc)) from exc
    except worker.StateCorrupt as exc:
        raise api.StateCorrupt(str(exc)) from exc


def _snapshot(api, current, generation, digest):
    found = [s for s in current['snapshots'] if s.get('generation') == generation]
    if len(found) != 1 or found[0].get('sha256') != digest:
        raise api.RollbackFailed("missing or ambiguous worker snapshot")
    return found[0]


def _publish(api, config, paths, wp, current, data, label, *, application=None,
             target=None):
    # Both STOP flags and the full operation record must be checked under
    # the same leases through publication, including after the load proof.
    _check_stop(api, paths, wp)
    limits = worker.Config(state=wp.root)
    if len(data) > min(config.max_upstream_checkpoint_bytes, limits.max_checkpoint_bytes):
        raise api.LimitExceeded('publication exceeds worker checkpoint budget')
    with closing(api._load_agent_bytes(data, paths, 'worker-proof')) as loaded:
        stats = api._graph_stats(loaded)
    if stats['nodes'] > limits.max_nodes:
        raise api.LimitExceeded('publication exceeds worker node budget')
    if target is not None and stats != worker.snapshot_counts(target):
        raise api.RollbackFailed("snapshot graph counts differ from manifest")
    generation = current['generation'] + 1
    rel = f'checkpoints/gen-{generation:06d}.save'
    dest = wp.root / rel
    if dest.is_symlink() or wp.safe_path(rel) == wp.safe_path(current['active_checkpoint']):
        raise api.StateCorrupt("unsafe worker checkpoint destination")
    counters = dict(current['counters'])
    for key in ('commits', 'repair_applications' if application else 'rollbacks'):
        counters[key] = counters.get(key, 0) + 1
    updated = dict(current, generation=generation, active_checkpoint=rel,
                   checkpoint_sha256=worker._sha_bytes(data), checkpoint_bytes=len(data),
                   label=label, phase='repair_apply' if application else 'rollback',
                   updated_at=api._now_iso(), counters=counters, graph=stats)
    if application:
        updated['causal_application'] = application
    else:
        updated.pop('causal_application', None)
    retained = current['snapshots'][-(max(2, config.max_snapshots) - 1):]
    updated['snapshots'] = [*retained, worker._snapshot_entry(updated)]
    _check_stop(api, paths, wp)
    worker._write_fsync(dest, data)
    if worker._sha_file(dest) != updated['checkpoint_sha256']:
        raise api.StateCorrupt("worker checkpoint publication hash mismatch")
    _check_stop(api, paths, wp)
    worker._atomic_write_json(wp.commit, updated)
    return updated


def _active(api, paths, wp, current, record):
    return (isinstance(record, dict) and record.get('schema') == api.APPLIED_SCHEMA
            and record.get('status') == 'applied' and record.get('repair_key')
            and record.get('worker_state') == str(wp.root)
            and record.get('investigator_state') == str(paths.root)
            and record.get('pre_apply_generation') == current['generation'] - 1
            and record.get('post_apply_generation') == current['generation']
            and record.get('post_apply_sha256') == current['checkpoint_sha256']
            and record.get('candidate_sha256') == current['checkpoint_sha256'])


def apply(api, config, *, repair_key, reason, label, adopted_rows, verify):
    with _transaction(api, config) as (paths, wp, current):
        record = current.get('causal_application')
        if (_active(api, paths, wp, current, record)
                and record['repair_key'] == repair_key):
            # Recovery also works if the investigator has rotated its candidate.
            _snapshot(api, current, record['pre_apply_generation'], record['pre_apply_sha256'])
            _check_stop(api, paths, wp)
            api._atomic_json(paths.applied, record)
            return record

        _, _, data, _ = api._verify_readonly(
            paths.root, schema=api.COMMIT_SCHEMA,
            max_bytes=config.max_checkpoint_bytes, kind='investigator')
        with closing(api._load_agent_bytes(data, paths, 'apply')) as agent:
            adopted = next((r for r in adopted_rows(agent)
                            if r.get('repair_key') == repair_key), None)
            if not adopted or adopted.get('status') != 'adopted':
                raise api.CausalError('candidate not adopted or withdrawn')
        if not paths.candidate_manifest.is_file() or not paths.candidate_checkpoint.is_file():
            raise api.StateCorrupt('candidate checkpoint/manifest missing')
        candidate = json.loads(paths.candidate_manifest.read_text(encoding='utf-8'))
        if not repair_key or candidate.get('repair_key') != repair_key:
            raise api.StateCorrupt('candidate repair key mismatch')
        if candidate.get('repair_status') != 'adopted':
            raise api.StaleBase('candidate repair is withdrawn')
        if (candidate.get('worker_state') != str(wp.root)
                or candidate.get('parent_generation') != current['generation']
                or candidate.get('parent_checkpoint_sha256') != current['checkpoint_sha256']):
            raise api.StaleBase('worker differs from validated candidate base')
        parent = _snapshot(api, current, current['generation'], current['checkpoint_sha256'])
        if (parent != current['snapshots'][-1]
                or parent.get('file') != current['active_checkpoint']
                or parent.get('bytes') != current.get('checkpoint_bytes')
                or worker.snapshot_counts(parent) != worker.snapshot_counts(current)):
            raise api.StateCorrupt('worker rollback parent differs from active checkpoint')
        # The worker must be able to load both the candidate and rollback parent.
        bound = min(worker.DEFAULT_MAX_CHECKPOINT_BYTES, config.max_upstream_checkpoint_bytes)
        if current['checkpoint_bytes'] > bound:
            raise api.LimitExceeded('rollback parent exceeds worker checkpoint budget')
        worker._check_checkpoint_size(paths.candidate_checkpoint, bound)
        data = paths.candidate_checkpoint.read_bytes()
        digest = worker._sha_bytes(data)
        if candidate.get('candidate_sha256') != digest:
            raise api.StateCorrupt('candidate checkpoint hash mismatch')
        record = {
            'schema': api.APPLIED_SCHEMA, 'status': 'applied', 'repair_key': repair_key,
            'worker_state': str(wp.root), 'investigator_state': str(paths.root),
            'reason': str(reason or ''), 'applied_at': api._now_iso(),
            'pre_apply_generation': current['generation'],
            'pre_apply_sha256': current['checkpoint_sha256'],
            'post_apply_generation': current['generation'] + 1,
            'post_apply_sha256': digest, 'candidate_sha256': digest,
            'rule_sha256': candidate.get('rule_sha256'),
            'validation_manifest_sha256': candidate.get('validation_manifest_sha256'),
            'cursor_preserved': current['cursor'], 'ledger_preserved': current['ledger'],
        }
        if 'session_manifest_sha256' in candidate:
            record['session_manifest_sha256'] = candidate['session_manifest_sha256']
        if verify is not None:
            record['preapply_verification'] = verify(config, paths, data, candidate)
        _publish(api, config, paths, wp, current, data, f'{label}:{repair_key[:48]}',
                 application=record)
        _check_stop(api, paths, wp)
        api._atomic_json(paths.applied, record)
        return record


def rollback(api, config, *, reason, label, keep_receipt):
    with _transaction(api, config) as (paths, wp, current):
        record = current.get('causal_application')
        if not _active(api, paths, wp, current, record):
            raise api.RollbackFailed('no matching active worker application')
        if not paths.applied.is_file() or paths.applied.is_symlink() or (
                json.loads(paths.applied.read_text(encoding='utf-8')) != record):
            raise api.RollbackFailed('missing or inconsistent application receipt')
        digest = record['pre_apply_sha256']
        target = _snapshot(api, current, record['pre_apply_generation'], digest)
        source = wp.safe_path(target['file'])
        if source.stat().st_size > config.max_upstream_checkpoint_bytes:
            raise api.RollbackFailed('snapshot too large')
        data = source.read_bytes()
        if worker._sha_bytes(data) != digest or len(data) != target.get('bytes'):
            raise api.RollbackFailed('pre-apply snapshot mismatch')
        updated = _publish(api, config, paths, wp, current, data, label, target=target)
        result = {
            'schema': api.APPLIED_SCHEMA if keep_receipt else f'ocelot.{label}.v1',
            'status': 'rolled_back', 'restored_sha256': digest, 'reason': str(reason or ''),
            'rolled_back_at': api._now_iso(), 'worker_state': str(wp.root),
            'cursor_preserved': current['cursor'], 'ledger_preserved': current['ledger'],
            'restored_generation' if keep_receipt else 'new_generation': updated['generation'],
        }
        if keep_receipt:
            api._atomic_json(paths.applied, result)
        else:
            paths.applied.unlink()
        return result
