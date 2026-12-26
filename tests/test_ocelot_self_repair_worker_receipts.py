"""Tiny checkpoints; exercise real worker publication, leases and rollback."""
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from scripts import ocelot_autonomous_self_repair as repair

worker = repair.worker_mod


class TinyGraph:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.s = self.inner = self
        self.agent = 0

    def save(self, path):
        Path(path).write_text(json.dumps(self.rows))

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text()))

    def add_node(self, kind, attrs):
        self.rows.append([kind, attrs])
        return SimpleNamespace(value=len(self.rows))

    def nodes(self, kind):
        return [i for i, row in enumerate(self.rows) if row[0] == kind]

    def node(self, i):
        return {"attrs": self.rows[i][1]}

    def set_attr(self, i, name, value):
        self.rows[i][1][name] = value

    def has_node(self, i):
        return i in range(len(self.rows))

    def node_count(self):
        return len(self.rows)

    def edge_count(self):
        return 0

    def add_rule(self, rule):
        self.add_node("Rule", rule)

    def export_rules(self):
        return [self.rows[i][1] for i in self.nodes("Rule")]

    def add_production(self, *args):
        pass

    def add_edge_unchecked(self, *args):
        pass

    def close(self):
        pass


@pytest.fixture
def pair(tmp_path, monkeypatch):
    p = repair.Paths(tmp_path / "repair")
    w = worker.Paths(tmp_path / "worker")
    p.ensure()
    w.ensure()
    monkeypatch.setattr(worker, "WorldAdapter", TinyGraph)
    monkeypatch.setattr(worker, "configure_worker_policies", lambda a: None)
    base = worker._commit_generation(
        TinyGraph(), w, {}, phase="init", cursor={"offset": 0}, ledger={},
        validation_cases=[], counters={}, config=worker.Config(state=w.root))
    rule = {"name": "repair_rule"}
    row = dict(repair_key="abc", status="adopted", rule_json=rule,
               mappings=[{}], parent_checkpoint_sha=base["checkpoint_sha256"],
               validation_manifest_sha="a" * 64)
    p.candidate_dir.mkdir(exist_ok=True)
    p.candidate_checkpoint.write_bytes(b"candidate")
    candidate = dict(row, worker_state=str(w.root), parent_generation=1,
                     candidate_sha256=repair._sha_file(p.candidate_checkpoint),
                     rule_sha256=repair._sha_obj(rule))
    repair._atomic_write_json(p.commit, dict(
        base, schema=repair.COMMIT_SCHEMA, candidate=candidate))
    monkeypatch.setattr(repair, "_load_or_init", lambda p, c: (
        repair._load_commit(p), TinyGraph()))
    monkeypatch.setattr(repair, "_validate_generated_rule", lambda rule: rule)
    monkeypatch.setattr(repair.asr, "adopted_rows", lambda a: [row])
    monkeypatch.setattr(repair.asr, "installed_mapping_rows", lambda a, k: [row])
    return repair.Config(state=str(p.root), worker_state=str(w.root)), p, w


@pytest.mark.parametrize("publish", ["worker", "repair", "receipt"])
def test_interrupted_publish_recovers_once(pair, monkeypatch, publish):
    config, p, w = pair
    module = worker if publish == "worker" else repair
    target = {"worker": w.commit, "repair": p.commit, "receipt": p.applied}[publish]
    write = module._atomic_write_json

    def interrupt(path, obj, *args, **kwargs):
        write(path, obj, *args, **kwargs)
        if path == target:
            raise InterruptedError

    with monkeypatch.context() as m:
        m.setattr(module, "_atomic_write_json", interrupt)
        with pytest.raises(InterruptedError):
            repair.apply_to_worker(config, repair_key="abc")
    for _ in range(2):
        assert repair.apply_to_worker(config, repair_key="abc")["status"] == "already_applied"
        assert json.loads(p.applied.read_text()) == repair._load_commit(p)["applied"]
        for commit in (worker._load_commit(w), repair._load_commit(p)):
            assert commit["counters"]["repair_applications"] == 1
        assert worker._load_commit(w)["generation"] == 2
    assert repair.rollback_worker(config)["status"] == "rolled_back"
    with pytest.raises(repair.RollbackFailed):
        repair.rollback_worker(config)
    assert worker._load_commit(w)["generation"] == 3
    assert worker._load_commit(w)["graph"]["rules"] == 0


@pytest.mark.parametrize("publish", ["worker", "repair"])
def test_interrupted_rollback_recovers_once(pair, monkeypatch, publish):
    config, p, w = pair
    repair.apply_to_worker(config, repair_key="abc")
    module, target = (worker, w.commit) if publish == "worker" else (repair, p.commit)
    write = module._atomic_write_json

    def interrupt(path, obj, *args, **kwargs):
        write(path, obj, *args, **kwargs)
        if path == target:
            raise InterruptedError

    with monkeypatch.context() as m:
        m.setattr(module, "_atomic_write_json", interrupt)
        with pytest.raises(InterruptedError):
            repair.rollback_worker(config, reason="original")
    assert repair.rollback_worker(config)["recovered"]
    assert worker._load_commit(w)["generation"] == 3
    assert repair._load_commit(p)["counters"]["worker_rollbacks"] == 1
    assert json.loads(p.applied.read_text())["rollback_reason"] == "original"


def test_identity_stop_and_leases(pair, tmp_path):
    config, p, w = pair
    other = tmp_path / "copy"
    shutil.copytree(w.root, other)
    wrong = repair.Config(state=config.state, worker_state=str(other))
    with pytest.raises(repair.StaleBase):
        repair.apply_to_worker(wrong, repair_key="abc")
    repair.apply_to_worker(config, repair_key="abc")
    shutil.copytree(w.root, other, dirs_exist_ok=True)
    with pytest.raises(repair.RollbackFailed):
        repair.rollback_worker(wrong)
    for lease in (repair.WriterLease(p), worker.WriterLease(w)):
        with lease, pytest.raises(repair.LeaseHeld):
            repair.rollback_worker(config)
    for stop in (p.stop, w.stop):
        stop.touch()
        with pytest.raises(repair.StopFlagged):
            repair.rollback_worker(config)
        stop.unlink()
    assert w.commit.read_bytes() == (other / "commit.json").read_bytes()


def test_withdrawal_requires_the_original_repair_and_worker(pair, tmp_path):
    config, p, w = pair
    receipt = repair.apply_to_worker(config, repair_key="abc")
    clone = shutil.copytree(w.root, tmp_path / "worker-copy")
    wrong = repair.Config(state=config.state, worker_state=str(clone))
    before = w.commit.read_bytes()
    with pytest.raises(repair.StaleBase):
        repair.worker_control(wrong, action="withdraw", repair_key="abc")
    assert (clone / "commit.json").read_bytes() == before
    for lease in (repair.WriterLease(p), worker.WriterLease(w)):
        with lease, pytest.raises(repair.LeaseHeld):
            repair.worker_control(config, action="withdraw", repair_key="abc")
    repair._atomic_write_json(p.applied, dict(receipt, operation_id="wrong"))
    with pytest.raises(repair.StaleBase):
        repair.worker_control(config, action="withdraw", repair_key="abc")
    assert w.commit.read_bytes() == before
    repair._atomic_write_json(p.applied, receipt)
    for action in ("withdraw", "restore"):
        result = repair.worker_control(config, action=action, repair_key="abc")
        assert result["changed_mappings"] == 1
    with pytest.raises(repair.StaleBase):
        repair.rollback_worker(config)


@pytest.mark.parametrize("operation", ["apply", "withdraw", "rollback"])
def test_worker_budget_is_enforced_before_publication(pair, operation):
    config, p, w = pair
    if operation != "apply":
        repair.apply_to_worker(config, repair_key="abc")
    before = w.commit.read_bytes()
    head = worker._load_commit(w)
    # Apply and withdrawal grow the checkpoint. Rollback must also reject
    # an oversized current graph before accepting its smaller parent.
    config.max_worker_checkpoint_bytes = head["checkpoint_bytes"] - int(operation == "rollback")
    with pytest.raises(repair.LimitExceeded):
        if operation == "apply":
            repair.apply_to_worker(config, repair_key="abc")
        elif operation == "withdraw":
            repair.worker_control(config, action="withdraw", repair_key="abc")
        else:
            repair.rollback_worker(config)
    assert w.commit.read_bytes() == before
    assert p.applied.exists() == (operation != "apply")


@pytest.mark.parametrize("field", ["pre_apply_sha256", "post_apply_sha256",
                                   "pre_apply_generation", "post_apply_generation",
                                   "repair_key", "validation_manifest_sha"])
def test_matching_secondary_records_cannot_override_worker(pair, field):
    config, p, w = pair
    receipt = repair.apply_to_worker(config, repair_key="abc")
    before = w.commit.read_bytes()
    receipt[field] = 7 if field.endswith("generation") else "b" * 64
    repair._atomic_write_json(p.applied, receipt)
    repair._atomic_write_json(p.commit, {**repair._load_commit(p), "applied": receipt})
    with pytest.raises(repair.RollbackFailed):
        repair.rollback_worker(config)
    assert w.commit.read_bytes() == before


def test_repair_stop_during_worker_rollback(pair, monkeypatch):
    config, p, w = pair
    repair.apply_to_worker(config, repair_key="abc")
    before = w.commit.read_bytes()
    rollback = worker.rollback_state

    def stopped(*args, **kwargs):
        p.stop.touch()
        return rollback(*args, **kwargs)

    monkeypatch.setattr(worker, "rollback_state", stopped)
    with pytest.raises(repair.StopFlagged):
        repair.rollback_worker(config)
    assert w.commit.read_bytes() == before


@pytest.mark.parametrize("race", [True, False])
def test_advanced_intake_survives(pair, monkeypatch, race):
    config, p, w = pair
    repair.apply_to_worker(config, repair_key="abc")
    rollback = worker.rollback_state

    def advance():
        with worker.WriterLease(w):
            state = worker._load_commit(w)
            graph = worker._verify_checkpoint(w, state)
            graph.add_node("Evidence", {})
            worker._commit_generation(
                graph, w, state, phase="intake", cursor={"offset": 100},
                ledger={"marker": True}, validation_cases=[], counters={},
                config=worker.Config(state=w.root))

    def competing_writer(*args, **kwargs):
        advance()
        return rollback(*args, **kwargs)

    if race:
        monkeypatch.setattr(worker, "rollback_state", competing_writer)
    else:
        advance()
    with pytest.raises(repair.RollbackFailed):
        repair.rollback_worker(config)
    state = worker._load_commit(w)
    assert state["generation"] == 3 and state["cursor"]["offset"] == 100
    assert worker._verify_checkpoint(w, state).nodes("Evidence")
    assert json.loads(p.applied.read_text())["status"] == "applied"


def test_real_repair_cycle_recovers_its_worker_receipt_and_native_graph(
        tmp_path, monkeypatch):
    """No substitute for the generator, mappings, adopter or worker here."""
    from contextlib import closing
    from scripts import ocelot_autonomous_curiosity as curiosity
    from test_ocelot_autonomous_curiosity import CASES, _disposable_server

    wp = worker.Paths(tmp_path / "worker")
    wp.ensure()
    parent = worker.initialize_state(wp, worker.Config(state=wp.root))
    diagnosis = tmp_path / "curiosity"
    with _disposable_server([json.loads(CASES.read_bytes())["control_rows"][0]]) as url:
        code, report = curiosity.run_cycle(curiosity.Config(
            state=diagnosis, worker_state=wp.root, daemon_url=url))
        assert code == 0 and report["counts"]["retained_knowledge"] == 1, report

    config = repair.Config(state=str(tmp_path / "repair"),
                           curiosity_state=str(diagnosis), worker_state=str(wp.root))
    paths = repair.Paths(config.state)
    code, report = repair.run_cycle(config)
    assert code == 0 and report["run"]["run"]["status"] == "adopted", report
    candidate = report["run"]["candidate"]
    assert candidate["verified"] and candidate["reload_proof"]["passed"]
    key = candidate["repair_key"]

    def apply():
        return repair.apply_to_worker(config, repair_key=key, reason="isolated test")

    publish = worker._atomic_write_json
    for after in (False, True):
        def interrupt(path, value):
            if path != wp.commit or after:
                publish(path, value)
            if path == wp.commit:
                raise InterruptedError("manifest boundary")

        with monkeypatch.context() as patch:
            patch.setattr(worker, "_atomic_write_json", interrupt)
            with pytest.raises(InterruptedError, match="manifest boundary"):
                apply()
        assert not paths.applied.exists()
        assert not repair._load_commit(paths).get("applied")
        assert worker._load_commit(wp)["generation"] == parent["generation"] + int(after)

    for _ in range(2):
        assert apply()["status"] == "already_applied"
        receipt = json.loads(paths.applied.read_bytes())
        assert receipt == repair._load_commit(paths)["applied"]
        head = worker._load_commit(wp)
        assert head["generation"] == parent["generation"] + 1
        assert head["checkpoint_sha256"] == receipt["post_apply_sha256"]
        assert head["counters"]["repair_applications"] == 1
        with closing(worker._verify_checkpoint(wp, head)) as agent:
            assert len(repair._application_nodes(agent, key)) == 1
    assert repair.rollback_worker(config)["status"] == "rolled_back"
    restored = worker._load_commit(wp)
    assert restored["checkpoint_sha256"] == parent["checkpoint_sha256"]
    with closing(worker._verify_checkpoint(wp, restored)) as agent:
        assert not repair._application_nodes(agent, key)
