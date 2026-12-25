"""Scoped readiness gates for autonomous safe experiments and handoff."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

SEED = ROOT / "seeds/autonomous_experiments.json"
BUILDER = ROOT / "tools/build_autonomous_experiments_seed.py"
DOMAIN = ROOT / "domains/autonomous_experiments.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_experiments.py"
HANDOFF_SEED = ROOT / "seeds/autonomous_curiosity_verified_handoff.json"
HANDOFF_BUILDER = (
    ROOT / "tools/build_autonomous_curiosity_verified_handoff_seed.py")
HANDOFF_DOMAIN = ROOT / "domains/curiosity_verified_handoff.py"
HANDOFF_SCRIPT = (
    ROOT / "scripts/ocelot_curiosity_verified_handoff_migrate.py")
EXPERIMENT = ROOT / "scripts/ocelot_autonomous_experiments_experiment.py"
UNIT = ROOT / "deploy/ocelot-autonomous-experiments.service"
TIMER = ROOT / "deploy/ocelot-autonomous-experiments.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_EXPERIMENTS.md"
REPORT = ROOT / (
    "evaluation/reports/ocelot_autonomous_experiments_20261219.json")
TEST_FILE = Path(__file__).resolve()


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _make_disposable_curiosity(root: Path) -> None:
    from substrate.world_adapter import WorldAdapter
    root.mkdir(parents=True, exist_ok=True)
    (root / "checkpoints").mkdir(exist_ok=True)
    agent = WorldAdapter(seeds=())
    try:
        sha = "a" * 64
        capability = '{"kind":"reply_fix","source":"human_feedback"}'
        shape = {"kind": "reply_fix", "source": "human_feedback"}
        ev = agent.s.add_node("CuriosityEvidence", {
            "evidence_sha": sha,
            "input_text": (
                "In \"alpha event happened before beta event happened\", "
                "which event happened first?"),
            "status": "promoted",
            "source": "human_feedback",
            "kind": "reply_fix",
            "capability_key": capability,
            "shape_instance": shape,
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_evidence", ev)
        gap = agent.s.add_node("CuriosityGap", {
            "gap_key": "gap:" + sha + ":" + capability,
            "evidence_sha": sha,
            "capability_key": capability,
            "shape_instance": shape,
            "status": "awaiting_observation",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_gap", gap)
        agent.inner.add_edge_unchecked(gap, "about_evidence", ev)
        req = agent.s.add_node("CuriosityObservationRequest", {
            "request_key": "req:gap:" + sha + ":" + capability,
            "gap_key": "gap:" + sha + ":" + capability,
            "evidence_sha": sha,
            "capability_key": capability,
            "requested_observation":
                "independent_task_outcome_for_capability_shape",
            "status": "pending",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_observation_request", req)
        agent.inner.add_edge_unchecked(gap, "requests_observation", req)
        ckpt = root / "checkpoints/gen-000001.save"
        agent.save(str(ckpt))
        payload = ckpt.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        manifest = {
            "schema": "ocelot.autonomous_curiosity_commit.v1",
            "generation": 1,
            "phase": "baseline",
            "label": "disposable_smoke",
            "active_checkpoint": "checkpoints/gen-000001.save",
            "checkpoint_sha256": digest,
            "checkpoint_bytes": len(payload),
            "graph": {
                "nodes": int(agent.s.node_count()),
                "edges": int(agent.s.edge_count()),
                "rules": 0,
            },
            "snapshots": [],
        }
        (root / "commit.json").write_text(
            json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    finally:
        agent.close()


def test_seed_graph_data_reproducible_versioned_and_structural_only():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    generated = _load(BUILDER, "build_autonomous_experiments_seed").build()
    assert generated == seed
    assert seed["id"] == "autonomous_experiments"
    assert seed["version"] == "1.0.0"
    assert seed["depends_on"] == []
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "ex_derive_subject_shape",
        "ex_classify_read_only_source_fact_lookup",
        "ex_classify_read_only_source_fact_path",
        "ex_classify_temporal_sentence_claim",
        "ex_classify_temporal_sentence_colon",
        "ex_classify_temporal_multiturn_list",
        "ex_classify_temporal_multiturn_short",
        "ex_classify_code_task_execution_oracle",
        "ex_classify_causal_explanation_context",
        "ex_classify_meta_curriculum_self_selection",
        "ex_classify_unsupported_fallback",
        "ex_compose_plan",
        "ex_record_deferred_subject",
        "ex_defer_plan_missing_oracle",
        "ex_compose_cases_source_fact",
        "ex_judge_expected_before_other_pass",
        "ex_judge_expected_before_other_fail",
        "ex_judge_other_before_expected_pass",
        "ex_judge_other_before_expected_fail",
        "ex_judge_contains_required_tokens_pass",
        "ex_judge_contains_required_tokens_fail",
        "ex_conclude_confirmed_outcome",
        "ex_conclude_refuted_outcome",
        "ex_defer_outcome_incomplete_or_partial",
        "ex_create_handoff_for_genuine_outcome",
    } <= names
    edge_types = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_experiment_policy",
        "has_experiment_family",
        "has_experiment_source_spec",
        "has_experiment_subject",
        "has_experiment_trace",
        "has_experiment_oracle_fact",
        "has_experiment_plan",
        "has_experiment_case",
        "has_experiment_outcome",
        "has_experiment_handoff",
        "classified_as",
        "for_subject",
        "uses_family",
        "uses_trace",
        "plan_has_oracle_fact",
        "tests_plan",
        "judges_plan",
        "diagnoses_subject",
        "handoff_outcome",
        "handoff_subject",
    } <= edge_types
    raw = SEED.read_text(encoding="utf-8")
    for forbidden in (
            "7d83848de2da", "26c19c33df24", "9a4381e909cc", "80ee7cab36f7",
            "top_scorers", "double_value", "Mara ate lunch", "Tariq cooked",
            "repo_read_python_sandbox.v1", "search_repo", "read_repo_file",
            "run_python_sandbox", "6000", "TeacherRequest setting"):
        assert forbidden not in raw, forbidden
    assert "def " not in raw


def test_handoff_seed_reproducible_and_guarded_consumer_present():
    seed = json.loads(HANDOFF_SEED.read_text(encoding="utf-8"))
    generated = _load(
        HANDOFF_BUILDER, "build_autonomous_curiosity_verified_handoff_seed"
    ).build()
    assert generated == seed
    assert seed["id"] == "autonomous_curiosity_verified_handoff"
    assert seed["version"] == "1.0.0"
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "cvh_confirm_gap_from_verified_observation",
        "cvh_refute_gap_from_verified_observation",
        "cvh_supersede_retained_on_refuted_observation",
    } <= names
    raw = HANDOFF_SEED.read_text(encoding="utf-8")
    for forbidden in ("7d83848de2da", "26c19c33df24", "top_scorers",
                      "Mara ate lunch", "Tariq cooked"):
        assert forbidden not in raw
    domain_text = HANDOFF_DOMAIN.read_text(encoding="utf-8")
    assert '"provenance_verified": 0.0' in domain_text
    assert '"audited_verified": 1.0' in domain_text
    for token in ("import requests", "urllib", "subprocess", "qwen_teacher",
                  "run_rules", "_apply", "graph_rewrite"):
        assert token not in domain_text


def test_mechanical_adapter_units_and_isolation():
    script_text = SCRIPT.read_text(encoding="utf-8")
    domain_text = DOMAIN.read_text(encoding="utf-8")
    mig_text = HANDOFF_SCRIPT.read_text(encoding="utf-8")
    unit_text = UNIT.read_text(encoding="utf-8")
    timer_text = TIMER.read_text(encoding="utf-8")
    doc_text = DOC.read_text(encoding="utf-8")
    for token in (
            "import requests", "import urllib", "http.client", "subprocess",
            "os.system", "qwen_teacher", "eval(", "exec(",
            "create_connection"):
        assert token not in script_text, token
        assert token not in mig_text, token
    for token in (
            "import requests", "urllib", "subprocess", "qwen_teacher",
            "run_rules", "_apply", "graph_rewrite"):
        assert token not in domain_text, token
    assert "LOOPBACK" not in script_text
    assert "StateDirectory=ocelot-autonomous-experiments" in unit_text
    assert "--curiosity-state" in unit_text
    assert "--worker-state" in unit_text
    assert "--source-root" in unit_text
    assert "--once" in unit_text
    assert "UMask=0077" in unit_text and "NoNewPrivileges=yes" in unit_text
    assert "SuccessExitStatus=4" in unit_text
    assert "OnUnitActiveSec=45s" in timer_text
    assert "StateDirectory" not in timer_text.split("[Timer]")[1]
    for needle in (
            "ocelot_autonomous_experiments.py run",
            "ocelot_autonomous_experiments.py status",
            "ocelot_autonomous_experiments.py rollback",
            "ocelot_curiosity_verified_handoff_migrate.py migrate",
            "ocelot-autonomous-experiments.timer",
            "EXP/STOP",
            "Known limits",
            "Additive guarded handoff migration"):
        assert needle in doc_text, needle


def test_migrator_refuses_live_curiosity_state_without_writes(tmp_path):
    import scripts.ocelot_curiosity_verified_handoff_migrate as mig
    obs = tmp_path / "observations.jsonl"
    obs.write_text("", encoding="utf-8")
    before = (Path(mig.DEFAULT_LIVE_CURIOSITY) / "commit.json")
    before_sha = _sha(before) if before.is_file() else ""
    with pytest.raises(mig.MigrationError):
        mig.migrate_copy(
            Path(mig.DEFAULT_LIVE_CURIOSITY), obs,
            expected_worker_sha="0" * 64, allow_live_state=False)
    after_sha = _sha(before) if before.is_file() else ""
    assert before_sha == after_sha


def test_report_schema_sources_privacy_and_actual_results():
    assert REPORT.is_file(), "trial report not generated"
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot.autonomous_experiments_evaluation.v1"
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 30
    assert report["production_touched"] is False
    assert report["live_services_touched"] is False
    assert report["live_state_touched"] is False
    assert report["service_enabled"] is False
    assert report["worker_stop_untouched"] is True
    assert report["curiosity_stop_untouched"] is True
    assert report["live_state_unchanged"] is True
    for key, digest in report["sources"].items():
        assert _sha(ROOT / key) == digest, key
    for key, digest in report["existing_sources"].items():
        assert _sha(ROOT / key) == digest, key
    for key, digest in report["oracle_sources"].items():
        assert _sha(ROOT / key) == digest, key
    assert "tests/test_ocelot_autonomous_experiments.py" in report["sources"]
    assert "docs/features/OCELOT_AUTONOMOUS_EXPERIMENTS.md" in report[
        "sources"]
    cost = report["cost"]
    assert cost["qwen_tokens"] == 0
    assert cost["qwen_teacher_calls"] == 0
    assert cost["model_calls"] == 0
    assert cost["external_network_calls"] == 0
    assert cost["host_actions"] == 0
    assert cost["live_daemon_write_requests"] == 0
    assert cost["live_state_writes"] == 0
    assert cost["module_cycles"] >= 4
    assert cost["module_forks"] >= 19
    assert cost["self_repair_cycles"] >= 2
    assert report["privacy"]["raw_text_in_report"] is False
    assert report["privacy"]["raw_reply_surface_in_report"] is False
    assert report["privacy"]["raw_text_in_status"] is False
    assert report["privacy"]["raw_text_in_health"] is False
    assert report["privacy"]["raw_text_in_outbox"] is False
    text = REPORT.read_text(encoding="utf-8")
    for marker in (
            "double_value", "top_scorers", "Mara ate lunch", "Tariq cooked",
            "I heard you", "What do you mean by",
            "I don't hold a shape", "from_message", "input_text",
            "reply_text"):
        assert marker not in text, marker
    rows = report["backlog_classification"]
    assert len(rows) == 12
    assert sum(1 for row in rows if row["classification"] == "supported") == 6
    assert sum(1 for row in rows if row["classification"] == "deferred") == 6
    assert all(row["subject_key"].startswith("subj:") for row in rows)
    assert all(row["reason_key"] for row in rows)
    for row in rows:
        if row["classification"] == "deferred":
            assert row["missing_observation"]
            assert row["outcome_verdict"] == "deferred_unknown"
        else:
            assert row["outcome_verdict"] == "confirmed_gap"
            assert row["positive_passes"] == 0
            assert row["positive_total"] >= 1
            assert row["control_total"] >= 1
            assert row["false_positives"] == 0
    trial = report["trial"]
    assert trial["module_cycle1"]["counts"]["subjects"] == 12
    assert trial["module_cycle1"]["counts"]["outcomes_confirmed_gap"] == 6
    assert trial["module_cycle1"]["counts"]["outcomes_deferred_unknown"] == 6
    assert trial["module_cycle1"]["run"]["handoffs_emitted"] == 6
    assert trial["module_idle_cycle"]["idle"] is True
    assert trial["module_idle_cycle"]["forks"] == 0
    assert trial["new_evidence_cycle"]["only_relevant_subject_changed"] is True
    assert trial["new_evidence_cycle"]["forks"] == 3
    assert trial["new_evidence_cycle"]["counts"]["outcomes_confirmed_gap"] == 7
    assert trial["missing_oracle_cycle"]["confirmed"] == 4
    assert trial["missing_oracle_cycle"]["deferred"] == 8
    assert trial["missing_oracle_cycle"]["handoffs"] == 4
    mig = trial["handoff_migration"]
    assert mig["first_batch"]["accepted"] == 1
    assert mig["remaining_batch"]["accepted"] == 5
    assert mig["remaining_batch"]["counts"][
        "retained_independent_verified"] == 6
    assert mig["remaining_batch"]["counts"][
        "gaps_awaiting_observation"] == 6
    assert mig["replay"]["status"] == "idle"
    assert mig["replay"]["duplicates"] == 6
    assert mig["bad_records"]["accepted"] == 0
    assert mig["bad_records"]["rejected"] == 3
    assert mig["wrong_worker"]["rejected"] == 6
    assert trial["self_repair_on_gen3"]["outcome"] == "no_eligible_diagnosis"
    assert trial["self_repair_on_gen3"]["candidate_present"] is False
    loop = trial["self_repair_complete_loop_gen2"]
    assert loop["outcome"] == "repair_adopted"
    assert loop["counts"]["adopted_repairs"] == 1
    assert loop["counts"]["rejections"] == 1
    assert loop["candidate"]["present"] is True
    assert loop["candidate"]["verified"] is True
    assert loop["candidate"]["reload_proof"]["passed"] is True
    assert loop["worker_applied"] is False
    assert loop["rerun_idle"] is True
    assert trial["rollback"]["status"] == "rolled_back"
    assert trial["rollback"]["new_generation"] == 3
    assert "outstanding_limitations" in report
    assert "operator_commands" in report


def test_disposable_module_smoke_idempotence_stop_lease_rollback(tmp_path):
    import scripts.ocelot_autonomous_experiments as exp
    import scripts.ocelot_independent_worker as worker

    croot = tmp_path / "curiosity"
    _make_disposable_curiosity(croot)
    wstate = tmp_path / "worker"
    wpaths = worker.Paths(wstate)
    wpaths.ensure()
    wcfg = worker.Config(
        state=wpaths.root, max_checkpoint_bytes=64 * 1024 * 1024)
    assert worker.initialize_state(wpaths, wcfg)["generation"] == 1
    state = tmp_path / "experiments"
    cfg = exp.Config(
        state=state, curiosity_state=croot, worker_state=wstate,
        source_root=ROOT, max_forks_per_run=16, max_snapshots=8)
    code1, s1 = exp.run_cycle(cfg)
    assert code1 == 0 and s1["status"] == "committed"
    assert s1["counts"]["subjects"] == 1
    assert s1["counts"]["plans"] == 1
    assert s1["counts"]["cases"] == 3
    assert s1["run"]["forks_executed"] == 3
    assert s1["counts"]["outcomes"] == 1
    assert s1["counts"]["handoffs"] in (0, 1)
    gen = int(s1["generation"])
    code2, s2 = exp.run_cycle(cfg)
    assert code2 == 0 and s2["status"] == "idle"
    assert int(s2["generation"]) == gen
    assert s2["run"]["forks_executed"] == 0
    st = exp.status_state(exp.Paths(state), verify_load=True)
    assert st["verified_load"] is True
    dumped = json.dumps(st, sort_keys=True)
    assert "alpha event happened" not in dumped
    assert "beta event happened" not in dumped
    # Own, worker and curiosity STOP must all fail closed with exit 4.
    (state / "STOP").touch()
    try:
        code, out = exp.run_cycle(cfg)
        assert code == 4 and out["status"] == "stopped_by_flag"
    finally:
        (state / "STOP").unlink()
    (wstate / "STOP").touch()
    try:
        code, out = exp.run_cycle(cfg)
        assert code == 4
    finally:
        (wstate / "STOP").unlink()
    (croot / "STOP").touch()
    try:
        code, out = exp.run_cycle(cfg)
        assert code == 4
    finally:
        (croot / "STOP").unlink()
    # Lease exclusion exits 2.
    import fcntl
    lease_fd = os.open(str(exp.Paths(state).lock),
                       os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(lease_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        code, out = exp.run_cycle(cfg)
        assert code == 2 and out["status"] == "lease_held"
    finally:
        fcntl.flock(lease_fd, fcntl.LOCK_UN)
        os.close(lease_fd)
    # Verified rollback to the initial baseline generation.
    rb = exp.rollback_state(
        exp.Paths(state), to_generation=1, config=cfg,
        reason="disposable smoke")
    assert rb["status"] == "rolled_back"
    after = exp.status_state(exp.Paths(state), verify_load=True)
    assert after["verified_load"] is True
    assert after["counts"]["subjects"] == 0
