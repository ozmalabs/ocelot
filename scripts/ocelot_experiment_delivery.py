"""Deliver committed experiment records under the curiosity writer lease."""
from contextlib import ExitStack
import json
from pathlib import Path

from domains import curiosity_verified_handoff as audit
from domains.autonomous_experiments import HANDOFF_TYPE
from scripts import ocelot_autonomous_curiosity as curiosity
from scripts import ocelot_autonomous_experiments as experiments
from scripts import ocelot_curiosity_verified_handoff_migrate as migration


def deliver(base: Path):
    source = experiments.Paths(base / 'ocelot-autonomous-experiments')
    target = curiosity.Paths(base / 'ocelot-autonomous-curiosity')
    worker = base / 'ocelot-independent-worker'
    stops = (source.stop, target.stop, worker / 'STOP')
    if any(p.exists() for p in stops):
        return {'status': 'stopped'}
    with ExitStack() as stack:
        stack.enter_context(experiments.WriterLease(source))
        stack.enter_context(curiosity.WriterLease(target))
        sha = migration._resolve_expected_worker_sha(worker, '')
        src = experiments._verify_checkpoint(source, experiments._load_commit(source))
        stack.callback(src.close)
        manifest = curiosity._load_commit(target)
        dst = curiosity._verify_checkpoint(target, manifest)
        stack.callback(dst.close)
        # Reconstruct from committed graph, never trust arbitrary outbox lines.
        pending = {dst.s.node(n)['attrs']['request_key'] for n in dst.s.nodes(audit.REQUEST_TYPE)
                   if dst.s.has_node(n) and dst.s.node(n)['attrs'].get('status') == 'pending'}
        accepted = 0
        incomplete_controls = 0
        for node in src.s.nodes(HANDOFF_TYPE):
            if not src.s.has_node(node):
                continue
            row = src.s.node(node)['attrs']
            if row['worker_checkpoint_sha256'] != sha or row['request_key'] not in pending:
                continue
            # The guard retains withdrawn handoffs for audit, not delivery.
            if row.get('guard_quarantined') == 1:
                incomplete_controls += 1
                continue
            _, record, _ = experiments._outbox_payload(row)
            parsed, error = audit.validate_observation_record(record, expected_worker_sha=sha)
            if error:
                raise ValueError('invalid experiment record')
            # A declared control is not evidence that the control succeeded.
            payload = json.loads(record['observed_value'])
            if not (payload['control_total'] > 0 and
                    payload['control_passes'] == payload['control_total']):
                incomplete_controls += 1
                continue
            if audit.project_audited_observation(dst, parsed)['status'] != 'accepted':
                raise ValueError('invalid or conflicting experiment record')
            accepted += 1
        if not accepted:
            return {'status': 'idle', 'accepted': 0, 'incomplete_controls': incomplete_controls}
        migration._install_seed(dst)
        migration._settle_rules(dst, rounds=10, max_steps=40000)
        counts = audit.counts(dst)
        if counts['observation_requests_pending'] != len(pending) - accepted:
            raise ValueError('incomplete handoff; refusing commit')
        if any(p.exists() for p in stops):
            return {'status': 'stopped'}
        migration._resolve_expected_worker_sha(worker, sha)
        state = curiosity._commit_generation(dst, target, manifest,
            config=curiosity.Config(state=target.root, worker_state=worker),
            label='verified_experiment_delivery', phase='verified_handoff')
        return {'status': 'committed', 'generation': state['generation'],
                'accepted': accepted, 'incomplete_controls': incomplete_controls, 'counts': counts}


if __name__ == '__main__':
    try:
        print(json.dumps(deliver(Path.home() / '.local/state')))
    except (curiosity.LeaseHeld, experiments.LeaseHeld):
        print(json.dumps({'status': 'busy_retry_next_cycle'}))
