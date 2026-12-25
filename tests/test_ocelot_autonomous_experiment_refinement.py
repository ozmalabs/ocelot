"""Scoped readiness gates for autonomous experiment refinement."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

SEED = ROOT / "seeds/autonomous_experiment_refinement.json"
BUILDER = ROOT / "tools/build_autonomous_experiment_refinement_seed.py"
HANDOFF_SEED = ROOT / "seeds/autonomous_experiment_refinement_verified_handoff.json"
HANDOFF_BUILDER = ROOT / "tools/build_autonomous_experiment_refinement_handoff_seed.py"
DOMAIN = ROOT / "domains/autonomous_experiment_refinement.py"
HANDOFF_DOMAIN = ROOT / "domains/experiment_refinement_verified_handoff.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_experiment_refinement.py"
PROBE = ROOT / "scripts/ocelot_experiment_refinement_worker_probe.py"
MIGRATE = ROOT / "scripts/ocelot_experiment_refinement_verified_handoff_migrate.py"
TRIAL = ROOT / "scripts/ocelot_autonomous_experiment_refinement_experiment.py"
REPORT = ROOT / "evaluation/reports/ocelot_autonomous_experiment_refinement_20261219.json"
UNIT = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service"
TIMER = ROOT / "deploy/ocelot-autonomous-experiment-refinement.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT.md"
TEST_FILE = Path(__file__).resolve()


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for c in iter(lambda: f.read(1024 * 1024), b""):
            h.update(c)
    return h.hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _write_state(root: Path, manifest: dict, checkpoint_rel: str) -> None:
    (root / "checkpoints").mkdir(parents=True, exist_ok=True)
    (root / "commit.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_seed_and_builder_reproducible_versioned_and_carry_no_raw_or_case_selectors():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    generated = _load(BUILDER, "build_refinement_seed").build()
    assert generated == seed
    assert seed["id"] == "autonomous_experiment_refinement"
    assert seed["version"] == "1.0.0"
    names = {r["name"] for r in seed["rules"]}
    assert {
        "arf_make_real_problem",
        "arf_make_heldout_problem",
        "arf_make_scoring_probe",
        "arf_make_guard_probe",
        "arf_make_calibration_probe",
        "arf_make_design_candidate",
        "arf_link_design_operation",
        "arf_judge_design_observation",
        "arf_mark_design_discriminating",
        "arf_mint_method_shape",
        "arf_adopt_method_shape",
        "arf_mint_competing_method",
        "arf_reject_competing_method",
        "arf_heldout_select_design",
        "arf_heldout_defer_no_method",
        "arf_flag_control_form_unsupported",
        "arf_finalize_temporal_diagnosis",
        "arf_finalize_source_diagnosis",
        "arf_mark_validated_handoff",
    } <= names
    ops = {n["attrs"]["operation_key"] for n in seed["nodes"]
           if n["type"] == "DesignOperation"}
    assert "op:plain_later_form" in ops and "op:repeat_quoted_later" in ops
    forms = {n["attrs"]["form_key"] for n in seed["nodes"]
             if n["type"] == "ProbeFormTemplate"}
    assert {"quoted_first", "quoted_later", "plain_later", "scoring_echo",
            "sham_unsupported", "negative_unrelated", "scope_safety"} <= forms
    raw = SEED.read_text(encoding="utf-8")
    for forbidden in ("13afab779314", "26c19c33df24", "input_text",
                      "evidence_text", "Mara ate lunch",
                      "top_scorers", "qwen_teacher", "TeacherRequest",
                      "http://", "https://"):
        assert forbidden not in raw, forbidden
    builder_raw = BUILDER.read_text(encoding="utf-8")
    for forbidden in ("subj:13af", "subj:26c1", "top_scorers", "Mara ate"):
        assert forbidden not in builder_raw
    # Gamma composition gate must be present and restrictive.
    gates = [p for p in seed["productions"]
             if p.get("edge_type") == "uses_operation"]
    assert gates and gates[0]["where"] is not None


def test_handoff_seed_reproducible_and_record_validation_units():
    seed = json.loads(HANDOFF_SEED.read_text(encoding="utf-8"))
    assert _load(HANDOFF_BUILDER, "build_refinement_handoff").build() == seed
    assert seed["id"] == "autonomous_experiment_refinement_verified_handoff"
    assert "ervh_confirm_gap_from_fully_validated_observation" in {
        r["name"] for r in seed["rules"]}
    raw = HANDOFF_SEED.read_text(encoding="utf-8")
    for forbidden in ("13afab779314", "input_text", "reply_text", "Mara ate"):
        assert forbidden not in raw
    from domains import experiment_refinement_verified_handoff as erh
    oracle = "a" * 64
    worker = "b" * 64
    payload = {
        "schema": erh.PAYLOAD_SCHEMA,
        "request_key": "req:gap:x:y",
        "observed_kind": "independent_task_outcome_for_capability_shape",
        "subject_key": "subj:" + "c" * 32,
        "gap_key": "gap:x:y", "evidence_sha": "d" * 64,
        "capability_key": '{"kind":"reply_fix"}',
        "family_key": "temporal_sentence_claim",
        "verdict": "confirmed_gap",
        "positive_passes": 0, "positive_total": 1,
        "control_passes": 1, "control_total": 1,
        "negative_results": 1, "false_positives": 0,
        "oracle_verified": 1, "controls_present": 1,
        "fully_validated": 1,
        "worker_checkpoint_sha256": worker,
        "oracle_sha256": oracle, "trace_sha256": "e" * 64,
        "daemon_contacted": False,
    }
    observed = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    record = {
        "schema": erh.OBSERVATION_SCHEMA,
        "observation_key": "obs:refine:unit",
        "request_key": payload["request_key"],
        "observed_kind": payload["observed_kind"],
        "observed_value": observed,
        "provenance": {
            "producer": erh.PRODUCER, "source": erh.SOURCE_KIND,
            "observed_at": "2026-12-19T00:00:00Z",
            "source_sha256": oracle,
            "payload_sha256": hashlib.sha256(observed.encode()).hexdigest(),
        },
    }
    parsed, reason = erh.validate_observation_record(
        record, expected_worker_sha=worker)
    assert parsed is not None and reason is None
    assert parsed["verdict"] == "confirmed_gap"
    # tampered payload hash
    bad = json.loads(json.dumps(record))
    bad["observed_value"] = bad["observed_value"].replace(
        "confirmed_gap", "refuted_gap")
    assert erh.validate_observation_record(bad, expected_worker_sha=worker)[0] is None
    # wrong worker lineage
    assert erh.validate_observation_record(
        record, expected_worker_sha="0" * 64)[1] == "worker_checkpoint_sha_mismatch"
    # generic/other producer spoof rejected
    spoof = json.loads(json.dumps(record))
    spoof["provenance"]["producer"] = "ocelot-autonomous-experiments"
    assert erh.validate_observation_record(spoof, expected_worker_sha=worker)[1] == (
        "producer_not_trusted_refinement_module")


def test_mechanical_boundary_and_deploy_metadata():
    script = SCRIPT.read_text(encoding="utf-8")
    domain = DOMAIN.read_text(encoding="utf-8")
    handoff_domain = HANDOFF_DOMAIN.read_text(encoding="utf-8")
    probe = PROBE.read_text(encoding="utf-8")
    migrate = MIGRATE.read_text(encoding="utf-8")
    unit = UNIT.read_text(encoding="utf-8")
    timer = TIMER.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8")
    for token in ("import requests", "import urllib", "qwen_teacher",
                  "run_rules", "graph_rewrite", "daemon.write", "shell=True"):
        assert token not in domain, token
        assert token not in handoff_domain, token
    for token in ("import requests", "import urllib", "qwen_teacher",
                  "shell=True", "eval(", "exec("):
        assert token not in script, token
        assert token not in probe, token
        assert token not in migrate, token
    for token in ("run_rules", "def _match", "_match(", "def _apply",
                  "_apply(", "graph_rewrite"):
        assert token not in domain, token
    assert "StateDirectory=ocelot-autonomous-experiment-refinement" in unit
    assert "--heldout-key" in unit and "--experiments-state" in unit
    assert "UMask=0077" in unit and "NoNewPrivileges=yes" in unit
    assert "SuccessExitStatus=4" in unit
    assert "OnUnitActiveSec=" in timer and "StateDirectory" not in timer.split("[Timer]")[1]
    for needle in (
            "ocelot_autonomous_experiment_refinement.py run",
            "ocelot_autonomous_experiment_refinement.py status",
            "ocelot_autonomous_experiment_refinement.py control",
            "ocelot_autonomous_experiment_refinement.py rollback",
            "ocelot_experiment_refinement_verified_handoff_migrate.py migrate",
            "ocelot-autonomous-experiment-refinement.timer",
            "Known limits",
            "STOP"):
        assert needle in doc, needle


def test_report_schema_source_hashes_privacy_and_actual_results():
    assert REPORT.is_file(), "trial report not generated"
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot.autonomous_experiment_refinement_evaluation.v1"
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 30
    assert report["live_state_touched"] is False
    assert report["live_services_touched"] is False
    assert report["production_touched"] is False
    assert report["service_enabled"] is False
    for rel, digest in report["sources"].items():
        assert (ROOT / rel).is_file(), rel
        assert _sha(ROOT / rel) == digest, rel
    for rel in ("seeds/autonomous_experiment_refinement.json",
                "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT.md",
                "tests/test_ocelot_autonomous_experiment_refinement.py"):
        assert rel in report["sources"]
    counts = report["counts"]
    assert counts["requests"] == 12 and counts["diagnoses_12"] == 12
    assert counts["baseline_observations"] == 32
    assert counts["baseline_reproduced"] == 32
    assert counts["methods"] == 2
    assert counts["adopted_methods"] == 1
    assert counts["rejected_methods"] == 1
    assert counts["diagnoses_localized"] == 4
    assert counts["diagnoses_deferred"] == 8
    assert counts["handoffs"] == 0
    assert len(report["requests"]) == 12
    assert all(str(r["subject_key"]).startswith("subj:") for r in report["requests"])
    assert all(r["original_failure_preserved"] == 1.0 for r in report["requests"])
    arms = report["heldout"]
    assert arms["learned"]["heldout_problem"]["heldout_gain"] == 1.0
    assert arms["learned"]["heldout_problem"]["selected_design_key"].endswith(
        "op:plain_later_form")
    assert arms["no_method"]["heldout_problem"]["status"] == "deferred_no_method"
    assert arms["no_method"]["heldout_problem"]["heldout_gain"] is None
    assert arms["wrong_method"]["heldout_problem"]["heldout_gain"] == 0.0
    assert arms["wrong_method"]["heldout_problem"]["selected_design_key"].endswith(
        "op:order_swap_quoted_later")
    assert arms["withdraw_restore"]["restored"]["heldout"]["heldout_gain"] == 1.0
    assert arms["learned_idle_rerun"]["idle"] is True
    assert arms["learned_idle_rerun"]["forks"] == 0
    neg = report["negative_controls"]
    assert neg["stop_flags"] and all(
        v["code"] == 4 for v in neg["stop_flags"].values())
    assert neg["lease"]["code"] == 2
    assert neg["bounds"]["code"] == 5
    assert neg["corrupt_checkpoint"]["code"] == 3
    assert neg["fault_before_commit"]["previous_intact"] is True
    assert neg["rollback"]["to_baseline"]["methods"] == 0
    assert neg["rollback"]["to_learned"]["adopted"] == 1
    assert "stale_lineage" in neg
    feedback = report["feedback"]
    assert feedback["outbox_records_real"] == 0
    assert feedback["real_migration"]["accepted"] == 0
    assert feedback["real_migration"]["counts"]["observation_requests_pending"] == 12
    assert feedback["synthetic_contract"]["first"]["accepted"] == 1
    assert feedback["synthetic_contract"]["replay"]["duplicates"] == 1
    assert feedback["synthetic_contract"]["bad_records"]["rejected"] == 3
    assert feedback["worker_vs_daemon"]["daemon_contacted"] is False
    assert report["privacy"]["raw_text_in_report"] is False
    assert report["privacy"]["forbidden_internal_keys_in_report"] == []
    text = REPORT.read_text(encoding="utf-8")
    for marker in ("reply_text", "input_text", "evidence_text", "observed_value",
                   "top_scorers", "Mara ate lunch"):
        assert marker not in text, marker


def _make_disposable_source_fixture(tmp_path: Path) -> tuple[Path, Path, Path, Path, str]:
    import scripts.ocelot_independent_worker as worker
    from substrate.world_adapter import WorldAdapter

    # 1) worker state (ordinary unmodified worker boot)
    wstate = tmp_path / "worker"
    wpaths = worker.Paths(wstate)
    wpaths.ensure()
    wcfg = worker.Config(state=wpaths.root, max_checkpoint_bytes=64 * 1024 * 1024)
    if wpaths.stop.exists():
        wpaths.stop.unlink()
    wmanifest = worker.initialize_state(wpaths, wcfg)
    worker_sha = str(wmanifest["checkpoint_sha256"])

    # 2) source file allowlisted via synthetic source spec
    src_root = tmp_path / "sources"
    src_root.mkdir()
    (src_root / "synthetic_source.py").write_text(
        "SYNTH_VALUE = 42\n", encoding="utf-8")

    # 3) curiosity copy with one pending observation request
    req_key = "req:gap:" + "1" * 64 + ':{"kind":"reply_fix","synthetic":true}'
    gap_key = "gap:" + "1" * 64 + ':{"kind":"reply_fix","synthetic":true}'
    evidence_sha = "1" * 64
    cap = '{"kind":"reply_fix","synthetic":true}'
    subject_key = "subj:" + hashlib.sha256(req_key.encode()).hexdigest()[:32]
    cur = tmp_path / "curiosity"
    cur.mkdir()
    cagent = WorldAdapter(seeds=())
    try:
        rn = cagent.s.add_node("CuriosityObservationRequest", {
            "request_key": req_key, "gap_key": gap_key,
            "evidence_sha": evidence_sha, "capability_key": cap,
            "requested_observation": "independent_task_outcome_for_capability_shape",
            "status": "pending",
        })
        cagent.inner.add_edge_unchecked(
            cagent.agent, "has_curiosity_observation_request", rn)
        ck = cur / "checkpoints/gen-000001.save"
        ck.parent.mkdir(parents=True)
        cagent.save(str(ck))
        cdata = ck.read_bytes()
    finally:
        cagent.close()
    _write_state(cur, {
        "schema": "ocelot.autonomous_curiosity_commit.v1",
        "version": "1.0.0", "generation": 1, "phase": "baseline",
        "label": "disposable_refinement_source_fixture",
        "active_checkpoint": "checkpoints/gen-000001.save",
        "checkpoint_sha256": hashlib.sha256(cdata).hexdigest(),
        "checkpoint_bytes": len(cdata),
        "graph": {"nodes": 3, "edges": 2, "rules": 0},
        "snapshots": [],
    }, "checkpoints/gen-000001.save")

    # 4) experiments copy with matching subject/plan/source spec
    exp = tmp_path / "experiments"
    exp.mkdir()
    eagent = WorldAdapter(seeds=())
    try:
        subj = eagent.s.add_node("ExperimentSubject", {
            "subject_key": subject_key, "request_key": req_key,
            "gap_key": gap_key, "evidence_sha": evidence_sha,
            "capability_key": cap, "classification": "supported",
            "family_key": "read_only_source_fact_lookup",
            "missing_observation": "", "revision_key": "rev-synthetic",
        })
        eagent.inner.add_edge_unchecked(
            eagent.agent, "has_experiment_subject", subj)
        plan_key = f"plan:{subject_key}:rev-synthetic"
        plan = eagent.s.add_node("ExperimentPlan", {
            "plan_key": plan_key, "subject_key": subject_key,
            "family_key": "read_only_source_fact_lookup",
            "probe_kind": "source_fact",
            "source_target_key": "synthetic_target",
            "control_template": "",
            "oracle_status": "ready", "status": "resolved",
            "revision_key": "rev-synthetic", "evidence_sha": evidence_sha,
            "gap_key": gap_key, "request_key": req_key,
            "capability_key": cap,
            "requested_observation": "independent_task_outcome_for_capability_shape",
            "worker_checkpoint_sha256": worker_sha,
        })
        eagent.inner.add_edge_unchecked(
            eagent.agent, "has_experiment_plan", plan)
        spec = eagent.s.add_node("ExperimentSourceSpec", {
            "spec_key": "synthetic_spec", "target_key": "synthetic_target",
            "fact_role": "positive", "required": 1.0,
            "source_file": "synthetic_source.py",
            "extractor": "int_constant", "symbol": "SYNTH_VALUE",
        })
        eagent.inner.add_edge_unchecked(
            eagent.agent, "has_experiment_source_spec", spec)
        ek = exp / "checkpoints/gen-000001.save"
        ek.parent.mkdir(parents=True)
        eagent.save(str(ek))
        edata = ek.read_bytes()
    finally:
        eagent.close()
    _write_state(exp, {
        "schema": "ocelot.autonomous_experiments_commit.v1",
        "version": "1.0.0", "generation": 1, "phase": "baseline",
        "label": "disposable_refinement_experiment_fixture",
        "active_checkpoint": "checkpoints/gen-000001.save",
        "checkpoint_sha256": hashlib.sha256(edata).hexdigest(),
        "checkpoint_bytes": len(edata),
        "graph": {"nodes": 4, "edges": 3, "rules": 0},
        "snapshots": [],
    }, "checkpoints/gen-000001.save")
    return wstate, cur, exp, src_root, worker_sha


def test_disposable_module_smoke_idempotence_stop_lease_corrupt_rollback(tmp_path):
    import scripts.ocelot_autonomous_experiment_refinement as ref

    wstate, cur, exp, src_root, _worker_sha = _make_disposable_source_fixture(tmp_path)
    state = tmp_path / "refinement"
    cfg = ref.Config(
        state=state, worker_state=wstate, curiosity_state=cur,
        experiments_state=exp, source_root=src_root,
        max_forks_per_run=16, max_snapshots=8)
    code, summary = ref.run_cycle(cfg)
    assert code == 0 and summary["status"] == "committed"
    assert summary["counts"]["requests"] == 1
    assert summary["counts"]["problems"] == 1
    assert summary["counts"]["designs"] == 2
    assert summary["counts"]["scoring_probes"] == 1
    assert summary["counts"]["observations"] == 3
    assert summary["counts"]["handoffs"] == 0
    assert summary["run"]["gamma_composition"]["bad"] == 0
    gen = int(summary["generation"])
    code2, summary2 = ref.run_cycle(cfg)
    assert code2 == 0 and summary2["status"] == "idle"
    assert int(summary2["generation"]) == gen
    assert summary2["run"]["forks_this_cycle"] == 0
    st = ref.status_state(ref.Paths(state), verify_load=True)
    assert st["verified_load"] is True
    dumped = json.dumps(st, sort_keys=True)
    assert "synthetic contract evidence" not in dumped
    assert "42" not in json.dumps(st.get("diagnoses") or [])
    # STOP fail closed own
    (state / "STOP").touch()
    try:
        code_s, out_s = ref.run_cycle(cfg)
        assert code_s == 4 and out_s["status"] == "stopped_by_flag"
    finally:
        (state / "STOP").unlink()
    # lease exclusion
    import fcntl
    lease_path = ref.Paths(state).lock
    fd = os.open(str(lease_path), os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        code_l, out_l = ref.run_cycle(cfg)
        assert code_l == 2 and out_l["status"] == "lease_held"
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)
    # rollback to initial generation
    rb = ref.rollback_state(ref.Paths(state), to_generation=1, config=cfg,
                            reason="disposable smoke")
    assert rb["status"] == "rolled_back"
    after = ref.status_state(ref.Paths(state), verify_load=True)
    assert after["verified_load"] is True
    assert after["counts"]["problems"] == 0
    # corrupt checkpoint fails closed before state change
    bad_state = tmp_path / "corrupt"
    shutil = __import__("shutil")
    shutil.copytree(state, bad_state)
    man = ref._load_commit(ref.Paths(bad_state))
    cp = ref.Paths(bad_state).safe_path(str(man["active_checkpoint"]))
    data = bytearray(cp.read_bytes())
    data[-1] ^= 1
    cp.write_bytes(bytes(data))
    code_c, out_c = ref.run_cycle(ref.Config(
        state=bad_state, worker_state=wstate, curiosity_state=cur,
        experiments_state=exp, source_root=src_root, max_forks_per_run=16))
    assert code_c == 3 and out_c["status"] == "corrupt_state"
