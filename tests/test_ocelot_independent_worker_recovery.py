"""Worker publication boundaries, with only disposable state."""
import json
from pathlib import Path

import pytest

from scripts import ocelot_independent_worker as worker


COUNTS = {"nodes": 1, "edges": 0, "rules": 0}


@pytest.fixture
def tiny_worker(tmp_path, monkeypatch):
    class Adapter:
        def __init__(self, *, seeds):
            assert not {"situation_conversation", "situation_conversation_cues"}.intersection(seeds)

        @classmethod
        def load(cls, path):
            assert Path(path).read_bytes() == b"tiny"
            return cls(seeds=worker.SEEDS)

        def save(self, path):
            Path(path).write_bytes(b"tiny")

        def close(self):
            pass

    monkeypatch.setattr(worker, "WorldAdapter", Adapter)
    monkeypatch.setattr(worker, "configure_worker_policies", lambda agent: None)
    monkeypatch.setattr(worker, "_settle_rules", lambda agent: None)
    monkeypatch.setattr(worker, "_graph_stats", lambda agent: dict(COUNTS))
    paths = worker.Paths(tmp_path)
    paths.ensure()
    return paths, worker.Config(state=tmp_path)


@pytest.mark.parametrize("limit", ["max_nodes", "max_checkpoint_bytes"])
def test_initial_limit_leaves_no_publication(tiny_worker, limit):
    paths, config = tiny_worker
    setattr(config, limit, 0)
    with pytest.raises(worker.LimitExceeded, match=limit):
        worker.initialize_state(paths, config)
    assert not paths.commit.exists()
    assert not list(paths.checkpoints.iterdir())
    config.max_nodes = 1
    config.max_checkpoint_bytes = 4
    assert worker.initialize_state(paths, config)["generation"] == 1


def test_init_cli_returns_limit_and_releases_lease(tiny_worker):
    paths, _ = tiny_worker
    args = ["init", "--state", str(paths.root)]
    assert worker.main(args + ["--max-checkpoint-bytes", "3"]) == worker.EXIT_LIMIT
    assert not paths.commit.exists()
    assert worker.main(args) == worker.EXIT_OK


def test_snapshot_counts_keep_zero_and_reject_ambiguous_data():
    assert worker.snapshot_counts(COUNTS) == worker.snapshot_counts({"graph": COUNTS}) == COUNTS
    for bad in ({}, {"graph": {"nodes": 1}}, dict(COUNTS, edges=False),
                dict(COUNTS, rules=-1), dict(COUNTS, graph=dict(COUNTS, edges=1))):
        with pytest.raises(worker.RollbackFailed):
            worker.snapshot_counts(bad)


def test_rollback_checks_current_and_legacy_target(tiny_worker):
    paths, config = tiny_worker
    manifest = worker.initialize_state(paths, config)
    snap = manifest["snapshots"][0]
    snap["graph"] = {field: snap.pop(field) for field in COUNTS}
    manifest = worker._commit_generation(
        worker.WorldAdapter(seeds=worker.SEEDS), paths, manifest, phase="intake",
        cursor={"offset": 7, "line_count": 1}, ledger=manifest["ledger"],
        counters=manifest["counters"], validation_cases=[], config=config)
    expected = dict(expected_current_generation=2,
                    expected_current_sha256=manifest["checkpoint_sha256"],
                    expected_target_sha256=snap["sha256"])
    before = paths.commit.read_bytes()
    for name in expected:
        with pytest.raises(worker.RollbackFailed, match="mismatch"):
            worker.rollback_state(paths, config=config, to_generation=1,
                                  **dict(expected, **{name: 1 if name.endswith("generation") else "bad"}))
        assert paths.commit.read_bytes() == before
    current = paths.safe_path(manifest["active_checkpoint"])
    current.write_bytes(b"fake")
    with pytest.raises(worker.RollbackFailed, match="current checkpoint"):
        worker.rollback_state(paths, config=config, to_generation=1, **expected)
    current.write_bytes(b"tiny")
    result = worker.rollback_state(paths, config=config, to_generation=1, **expected)
    assert result["new_generation"] == 3
    assert result["cursor_preserved"] == manifest["cursor"]
    with pytest.raises(worker.RollbackFailed, match="current generation"):
        worker.rollback_state(paths, config=config, to_generation=1, **expected)


def test_rejection_identity_and_full_budget_retry(tiny_worker):
    paths, config = tiny_worker
    paths.inbox.write_bytes(b"x\nx\n")

    def reject():
        rows, _, _ = worker._read_inbox_batch(paths, 0, 0, max_events=2, config=config)
        worker._publish_rejections(paths, config, [worker._rejection(r, "bad") for r in rows])

    reject()
    first = paths.rejected.read_bytes()
    assert len(first.splitlines()) == 2
    config.max_rejected_bytes = len(first)
    reject()
    assert paths.rejected.read_bytes() == first
    paths.inbox.write_bytes(b"y\nx\n")
    with pytest.raises(worker.LimitExceeded):
        reject()
    assert paths.rejected.read_bytes() == first
    config.max_rejected_bytes = 4096
    reject()
    paths.inbox.rename(paths.inbox.with_suffix(".old"))
    paths.inbox.write_bytes(b"y\nx\n")
    reject()
    assert len(paths.rejected.read_bytes().splitlines()) == 5


def test_deployed_defaults_recover_replay_restart_duplicate_rollback(tmp_path):
    from scripts import ocelot_independent_learning_worker_experiment as trial

    paths = worker.Paths(tmp_path)
    paths.ensure()
    events = trial._events_from_manifest(json.loads(trial.CASES.read_text()))
    batch = events["validation"] + events["training_flat"]
    paths.inbox.write_bytes(b"malformed\n" + b"".join(
        worker._canonical_json(event) + b"\n" for event in batch))
    fault = trial._run_worker(tmp_path, "--once", "--inject-fault", "before_intake_commit")
    assert fault["returncode"] == worker.EXIT_FAULT, fault
    baseline = worker._load_commit(paths)
    assert baseline["generation"] == 1 and baseline["cursor"]["offset"] == 0
    rejected = paths.rejected.read_bytes()
    assert len(rejected.splitlines()) == 1
    for _ in range(2):
        run = trial._run_worker(tmp_path, "--once")
        assert run["returncode"] == 0, run
    assert paths.rejected.read_bytes() == rejected
    learned = trial._summary(tmp_path)
    assert learned["counters"]["evidence_rejected"] == 1
    assert learned["cursor"]["offset"] == paths.inbox.stat().st_size
    assert learned["model_counts"]["pending_replay_requests"] == 0
    assert sorted((b["binding_cue_surface"], b["relation_role"], b["status"])
                  for b in learned["bindings"]) == [
        ("assert", "reporter", "adopted"), ("suspect", "belief_holder", "adopted")]
    worker._append_line_fsync(paths.inbox, batch[0])
    run = trial._run_worker(tmp_path, "--once")
    assert run["returncode"] == 0, run
    head = worker._load_commit(paths)
    assert head["counters"]["evidence_duplicates"] == 1
    result = worker.rollback_state(
        paths, config=worker.Config(state=tmp_path), to_generation=1,
        expected_current_generation=head["generation"],
        expected_current_sha256=head["checkpoint_sha256"],
        expected_target_sha256=baseline["checkpoint_sha256"])
    assert result["new_checkpoint_sha256"] == baseline["checkpoint_sha256"]
    assert result["cursor_preserved"] == head["cursor"]


def test_real_worker_faults_preserve_intake_and_rejection_identity(tmp_path):
    from scripts import ocelot_independent_learning_worker_experiment as trial

    paths = worker.Paths(tmp_path)
    paths.ensure()
    assert worker.main(["init", "--state", str(tmp_path),
                        "--max-checkpoint-bytes", "1024"]) == worker.EXIT_LIMIT
    assert not paths.commit.exists() and not list(paths.checkpoints.iterdir())
    assert trial._init_worker(tmp_path)["returncode"] == 0
    before = paths.commit.read_bytes()
    events = trial._events_from_manifest(json.loads(trial.CASES.read_bytes()))
    items = [events["validation"][0]] * 2
    paths.inbox.write_bytes(b"bad\n" + b"".join(
        worker._canonical_json(event) + b"\n" for event in items))
    rejected = None
    for fault in ("during_save_before_publish", "after_checkpoint_publish_before_commit"):
        run = trial._run_worker(tmp_path, "--once", "--inject-fault", fault)
        assert run["returncode"] == worker.EXIT_FAULT, run
        assert paths.commit.read_bytes() == before
        if rejected is None:
            rejected = paths.rejected.read_bytes()
            assert len(rejected.splitlines()) == 1
        assert paths.rejected.read_bytes() == rejected
        paths.stop.touch()
        assert trial._run_worker(tmp_path, "--once")["returncode"] == worker.EXIT_STOP
        assert paths.commit.read_bytes() == before
        paths.stop.unlink()
    run = trial._run_worker(tmp_path, "--once", "--inject-fault", "after_intake_commit")
    assert run["returncode"] == worker.EXIT_FAULT, run
    durable = worker._load_commit(paths)
    assert durable["cursor"] == {"offset": paths.inbox.stat().st_size, "line_count": 3}
    assert len(durable["ledger"]["applied"]) == 1
    assert durable["counters"]["evidence_duplicates"] == 1
    assert durable["counters"]["evidence_rejected"] == 1
    paths.stop.touch()
    assert trial._run_worker(tmp_path, "--once")["returncode"] == worker.EXIT_STOP
    paths.stop.unlink()
    assert trial._run_worker(tmp_path, "--once")["returncode"] == 0
    assert worker._load_commit(paths) == durable
    assert paths.rejected.read_bytes() == rejected
    assert {paths.rel(p) for p in paths.checkpoints.iterdir()} == {
        s["file"] for s in durable["snapshots"]}
