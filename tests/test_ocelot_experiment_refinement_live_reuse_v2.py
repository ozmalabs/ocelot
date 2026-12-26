"""Scoped static and source-hashed gates for live method reuse v2."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

V2_SEED = ROOT / "seeds/autonomous_experiment_refinement_live_reuse_v2.json"
V2_BUILDER = (
    ROOT / "tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py")
V2_DOMAIN = ROOT / "domains/experiment_refinement_live_reuse_v2.py"
V2_MIGRATE = (
    ROOT / "scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py")
V2_TRIAL = (
    ROOT / "scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py")
V2_TEST = Path(__file__).resolve()
V2_DOC = (
    ROOT / "docs/features/"
    "OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE_V2.md")
V2_REPORT = (
    ROOT / "evaluation/reports/"
    "ocelot_experiment_refinement_live_reuse_v2_20261219.json")
BASE_SEED = ROOT / "seeds/autonomous_experiment_refinement.json"
BASE_BUILDER = ROOT / "tools/build_autonomous_experiment_refinement_seed.py"
BASE_SCRIPT = ROOT / "scripts/ocelot_autonomous_experiment_refinement.py"
BASE_UNIT = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service"
BASE_LIVE_CONF = (
    ROOT / "deploy/"
    "ocelot-autonomous-experiment-refinement.service.d/live.conf")
V1_REPORT = (
    ROOT / "evaluation/reports/"
    "ocelot_experiment_refinement_live_reuse_20261219.json")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_v2_seed_reproducible_rules_only_versioned_and_not_case_specific():
    seed = json.loads(V2_SEED.read_text(encoding="utf-8"))
    generated = _load(V2_BUILDER, "build_live_reuse_v2_seed").build()
    assert generated == seed
    assert seed["id"] == "autonomous_experiment_refinement_live_reuse_v2"
    assert seed["version"] == "2.0.0"
    assert seed["depends_on"] == []
    assert seed["nodes"] == [] and seed["edges"] == []
    assert seed["productions"] == []
    names = {r["name"] for r in seed["rules"]}
    assert {
        "arlr2_sync_control_withdraw",
        "arlr2_sync_control_restore",
        "arlr2_sync_control_activate",
        "arlr2_sync_control_deactivate_others",
        "arlr2_mark_method_relevant_valid",
        "arlr2_invalidate_method_worker_changed",
        "arlr2_invalidate_method_evidence_or_rules",
        "arlr2_invalidate_method_lineage",
        "arlr2_mark_problem_method_gated",
        "arlr2_gate_fresh_design_for_method",
        "arlr2_release_design_no_applicable_method",
        "arlr2_select_design_by_relevant_method",
        "arlr2_defer_unselected_gated_designs",
        "arlr2_mark_method_failed_fallback",
        "arlr2_release_alternatives_after_failed_method",
        "arlr2_finalize_method_selected_problem",
    } <= names
    assert all(name.startswith("arlr2_") for name in names)
    raw = V2_SEED.read_text(encoding="utf-8")
    for forbidden in (
            "op:", "plain_later", "quoted_later", "temporal_sentence",
            "read_only_source", "heldout:", "--heldout-key", "reply_text",
            "input_text", "evidence_text", "13afab779314", "4f9376601179",
            "v2forward", "v2reverify", "Mara ate"):
        assert forbidden not in raw, forbidden
    builder_raw = V2_BUILDER.read_text(encoding="utf-8")
    for forbidden in (
            "op:", "plain_later", "temporal_sentence", "--heldout-key",
            "13afab779314", "4f9376601179", "v2forward", "v2reverify"):
        assert forbidden not in builder_raw, forbidden


def test_v2_mechanical_boundary_units_and_existing_executable_unchanged():
    domain = V2_DOMAIN.read_text(encoding="utf-8")
    migrate = V2_MIGRATE.read_text(encoding="utf-8")
    trial = V2_TRIAL.read_text(encoding="utf-8")
    doc = V2_DOC.read_text(encoding="utf-8")
    base_script = BASE_SCRIPT.read_text(encoding="utf-8")
    base_seed = BASE_SEED.read_text(encoding="utf-8")
    base_unit = BASE_UNIT.read_text(encoding="utf-8")
    live_conf = BASE_LIVE_CONF.read_text(encoding="utf-8")
    for token in ("run_rules", "def _match", "_match(", "def _apply",
                  "_apply(", "graph_rewrite", "import requests", "urllib",
                  "qwen_teacher", "shell=True"):
        assert token not in domain, token
    for token in ("import requests", "import urllib", "qwen_teacher",
                  "shell=True", "eval(", "exec(", "graph_rewrite"):
        assert token not in migrate, token
        assert token not in trial, token
    assert "refusing default live refinement state" in migrate
    assert "v1 live reuse rules present" in migrate
    assert "active_lease" in migrate or "LeaseHeld" in migrate
    assert "STOP flag" in migrate
    assert "ocelot_experiment_refinement_live_reuse_v2_migrate.py" in doc
    assert "ocelot_autonomous_experiment_refinement.py rollback" in doc
    assert "--allow-live-state" in doc
    # Existing running executable/unit/live.conf carry no v2 rule markers.
    for text in (base_script, base_seed, base_unit, live_conf):
        assert "arlr2_" not in text
        assert "autonomous_experiment_refinement_live_reuse_v2" not in text
    # Existing live.conf intentionally has no --heldout-key.
    assert "--heldout-key" not in live_conf
    assert "StateDirectory=ocelot-autonomous-experiment-refinement" in base_unit
    assert "SuccessExitStatus=4" in base_unit


def test_v2_report_source_hashes_forward_proof_and_controls():
    assert V2_REPORT.is_file(), "v2 trial report not generated"
    report = json.loads(V2_REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot.experiment_refinement_live_reuse_v2_evaluation.v1")
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 14
    assert report["live_state_touched"] is False
    assert report["live_services_touched"] is False
    assert report["production_touched"] is False
    for rel, digest in report["sources"].items():
        path = ROOT / rel
        assert path.is_file(), rel
        assert _sha(path) == digest, rel
    for rel in (
            "seeds/autonomous_experiment_refinement_live_reuse_v2.json",
            "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE_V2.md",
            "tests/test_ocelot_experiment_refinement_live_reuse_v2.py",
            "evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json"):
        assert rel in report["sources"]

    fwd = report["forward"]
    origin = fwd["request_origin"]
    exp = fwd["experiments"]
    learned = fwd["learned"]
    assert origin["old_request_count"] == 12
    assert origin["all_request_count"] == 13
    assert origin["old_requests_preserved"] is True
    assert origin["new_evidence_delta"] == 1
    assert exp["after_generation"] > exp["before_generation"]
    assert exp["before_checkpoint_sha256"] != exp["after_checkpoint_sha256"]
    assert exp["old_plans_preserved"] is True
    assert exp["new_plan_keys"]
    assert learned["run"]["heldout_key"] == ""
    assert learned["run"]["heldout"] == []
    assert learned["run"]["command_meta"]["heldout_key_arg_present"] is False
    assert learned["run"]["forks"] == 20
    assert learned["run"]["baseline_refresh_forks"] == 3
    assert learned["problem"]["reuse2_phase"] == "method_completed"
    assert learned["problem"]["reuse2_method_key"]
    assert learned["problem"]["reuse2_task_success_inferred"] == 0.0
    assert learned["problem"]["reuse2_diagnostic_gain"] == 1.0
    assert learned["decision"]["phase"] == "pre_measurement"
    assert learned["decision"]["design_observations_at_selection"] == 0
    assert learned["decision"]["upstream_experiments_delta"] == 1.0
    assert learned["decision"]["base_global_stale_guard_preserved"] == 1.0
    assert learned["selected_design_observation_count"] == 1
    assert learned["unselected_design_observation_count"] == 0
    assert learned["unselected_designs_deferred_unmeasured"] is True
    assert learned["observations_by_kind"] == {
        "calibration": 10, "design": 1, "guard": 5, "scoring": 1}
    assert learned["diagnosis"]["status"] == "unidentifiable_deferred"
    assert learned["diagnosis"]["feedback_eligible"] == 0.0
    assert learned["handoffs"] == 0
    assert learned["outbox_records"] == 0

    assert report["no_method"]["run"]["forks"] == 25
    assert report["no_method"]["all_designs_executed_judged"] is True
    assert report["no_method"]["decisions"] == 0

    assert report["withdrawn"]["method"]["v2_withdrawn"] == 1.0
    assert report["withdrawn"]["run"]["forks"] == 25
    assert report["withdrawn"]["decisions"] == 0
    assert report["restored"]["method"]["v2_withdrawn"] == 0.0
    assert report["restored"]["run"]["forks"] == 20
    assert report["restored"]["problem"]["reuse2_phase"] == "method_completed"

    wrong = report["wrong_method"]
    assert wrong["method"]["v2_activated"] == 1.0
    assert wrong["run"]["forks"] == 25
    assert wrong["problem"]["reuse2_phase"] == (
        "discovery_fallback_after_failed_method")
    assert wrong["problem"]["reuse2_failed_method_key"]
    assert any(d.get("status") == "chosen"
               and d.get("phase") == "pre_measurement"
               and d.get("design_observations_at_selection") == 0
               for d in wrong["decisions"])
    assert any(d.get("selected") == 1.0 and d.get("judged") == 1.0
               and d.get("discriminating") == 0.0
               for d in wrong["designs"])
    assert sum(1 for d in wrong["designs"]
               if d.get("selected") != 1.0
               and d.get("executed") == 1.0
               and d.get("judged") == 1.0) == 5

    inval = report["relevant_invalidations"]
    assert set(inval) == {
        "calibration_lineage", "guard_lineage", "capability_rules",
        "method_evidence"}
    for label, arm in inval.items():
        assert arm["method"]["v2_reuse_valid"] == 0.0, label
        assert arm["run"]["forks"] == 25, label
        assert arm["all_designs_executed_judged"] is True, label
        assert arm["design_observation_count"] == 6, label
        assert arm["decisions"] == 0, label

    stale = report["stale_worker"]
    assert stale["method"]["v2_reuse_valid"] == 0.0
    assert stale["method"]["v2_reuse_reason"] == (
        "worker_lineage_changed_requires_reverification")
    assert stale["run"]["forks"] == 25
    assert stale["decisions"] == 0
    assert stale["all_designs_executed_judged"] is True

    rev = report["reverified_worker"]
    assert rev["first_two_requests"]["new_method_key"]
    assert rev["third_request"]["run"]["forks"] == 20
    assert rev["third_request"]["problem"]["reuse2_phase"] == (
        "method_completed")
    assert rev["third_request"]["problem"]["reuse2_method_key"] == (
        rev["first_two_requests"]["new_method_key"])
    assert rev["third_request"]["old_method"]["v2_reuse_valid"] == 0.0
    assert rev["third_request"]["new_method"]["v2_reuse_valid"] == 1.0

    assert all(v["code"] == 4 and v["status"] == "stopped_by_flag"
               and v["commit_unchanged"] and v["checkpoint_unchanged"]
               for v in report["stop_flags"].values())
    assert report["privacy"]["raw_text_in_report"] is False
    assert report["privacy"]["forbidden_internal_keys_in_report"] == []
    dep = report["deployment"]
    assert dep["live_state_touched"] is False
    assert dep["services_touched"] is False
    assert dep["units_changed"] is False
    assert any("--allow-live-state" in " ".join(v)
               for v in dep["commands"].values())
    assert any("rollback" in " ".join(v) for v in dep["commands"].values())
    text = V2_REPORT.read_text(encoding="utf-8")
    for marker in ("reply_text", "input_text", "evidence_text",
                   "observed_value", "top_scorers", "Mara ate lunch",
                   "v2forward_", "v2reverify"):
        assert marker not in text, marker
