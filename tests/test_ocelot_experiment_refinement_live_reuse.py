"""Scoped static and source-hashed gates for live method reuse integration."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

LIVE_SEED = ROOT / "seeds/autonomous_experiment_refinement_live_reuse.json"
LIVE_BUILDER = ROOT / "tools/build_autonomous_experiment_refinement_live_reuse_seed.py"
LIVE_DOMAIN = ROOT / "domains/experiment_refinement_live_reuse.py"
LIVE_MIGRATE = ROOT / "scripts/ocelot_experiment_refinement_live_reuse_migrate.py"
LIVE_TRIAL = ROOT / "scripts/ocelot_experiment_refinement_live_reuse_experiment.py"
LIVE_TEST = Path(__file__).resolve()
LIVE_DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE.md"
LIVE_REPORT = ROOT / "evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json"
LIVE_CONF = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service.d/live.conf"
BASE_SEED = ROOT / "seeds/autonomous_experiment_refinement.json"
BASE_SCRIPT = ROOT / "scripts/ocelot_autonomous_experiment_refinement.py"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for c in iter(lambda: f.read(1024 * 1024), b""):
            h.update(c)
    return h.hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_live_reuse_seed_reproducible_rules_only_and_not_case_specific():
    seed = json.loads(LIVE_SEED.read_text(encoding="utf-8"))
    assert _load(LIVE_BUILDER, "build_live_reuse_seed").build() == seed
    assert seed["id"] == "autonomous_experiment_refinement_live_reuse"
    assert seed["version"] == "1.0.0"
    assert seed["nodes"] == [] and seed["edges"] == [] and seed["productions"] == []
    names = {r["name"] for r in seed["rules"]}
    assert {
        "arlr_gate_real_design_execution",
        "arlr_mark_real_design_method_match",
        "arlr_select_real_design_by_method",
        "arlr_defer_real_no_method",
        "arlr_reopen_real_on_method",
        "arlr_finalize_real_selected",
        "arlr_defer_unselected_real_designs",
    } <= names
    raw = LIVE_SEED.read_text(encoding="utf-8")
    builder_raw = LIVE_BUILDER.read_text(encoding="utf-8")
    for forbidden in (
            "op:", "plain_later_form", "order_swap_quoted_later",
            "quoted_later", "heldout", "heldout:artifact_sequence_v1",
            "temporal_sentence", "temporal_multiturn",
            "happened first.", "happened later.",
            "subj:13af", "subj:4f93", "top_scorers", "Mara ate"):
        assert forbidden not in raw, forbidden
        assert forbidden not in builder_raw, forbidden
    # rules must reference the retained mechanism attributes, not answers.
    for needle in ("Covers(",):
        assert needle in builder_raw, needle
    for needle in ("evidence_first", "evidence_second",
                   "signature_stamped", "live_reuse_gated"):
        assert needle in raw, needle


def test_mechanical_boundary_new_python_and_unmodified_runtime():
    domain = LIVE_DOMAIN.read_text(encoding="utf-8")
    migrate = LIVE_MIGRATE.read_text(encoding="utf-8")
    trial = LIVE_TRIAL.read_text(encoding="utf-8")
    for token in ("run_rules", "def _match", "_match(", "def _apply",
                  "_apply(", "graph_rewrite", "qwen_teacher"):
        assert token not in domain, token
    for token in ("import requests", "import urllib", "shell=True",
                  "qwen_teacher", "eval(", "exec("):
        assert token not in domain, token
        assert token not in migrate, token
        assert token not in trial, token
    # production command comes from the unmodified live.conf override, which
    # intentionally omits the held-out key.
    live_conf = LIVE_CONF.read_text(encoding="utf-8")
    assert "ExecStart=" in live_conf
    assert "--heldout-key" not in live_conf
    assert "scripts/ocelot_autonomous_experiment_refinement.py run" in live_conf
    assert "--max-forks-per-run 128 --once" in live_conf
    # live deployment files/scripts are left untouched by this seed migration.
    assert BASE_SEED.is_file() and BASE_SCRIPT.is_file()
    assert "live_reuse_seed" in migrate
    assert "allow_live_state" in migrate
    assert "rollback_generation" in migrate
    assert "default live refinement state" in migrate


def test_live_reuse_report_and_source_hashes():
    assert LIVE_REPORT.is_file(), "live-reuse trial report not generated"
    report = json.loads(LIVE_REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot.experiment_refinement_live_reuse_evaluation.v1")
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 12
    assert report["live_state_touched"] is False
    assert report["live_services_touched"] is False
    assert report["production_touched"] is False
    assert report["service_enabled_unchanged"] is True
    assert report["production"]["heldout_key_arg_present"] is False
    assert report["production"]["command_meta"]["heldout_key_arg_present"] is False
    assert report["migration"]["first"]["before_rule_count"] == 53
    assert report["migration"]["first"]["after_rule_count"] == 62
    assert report["migration"]["second_idempotent"]["status"] == "idle"
    assert report["migration"]["second_idempotent"]["committed"] is False
    assert report["migration"]["rollback"]["rolled_back_rules"] == 53
    assert report["migration"]["stop_guard_code"] == 4
    assert report["migration"]["lease_guard_code"] == 2
    assert report["live_idle"]["idle"] is True
    assert report["live_idle"]["forks"] == 0
    assert report["live_idle"]["heldout_key"] == ""
    learned = report["learned"]
    assert learned["run"]["code"] == 0
    assert learned["run"]["heldout_key"] == ""
    assert learned["problem"]["scope"] == "real"
    assert learned["problem"]["live_reuse_status"] == "completed"
    assert learned["problem"]["selection_status"] == "selected_by_method_measured"
    assert learned["problem"]["live_reuse_gain"] == 1.0
    assert learned["decision"]["phase"] == "pre_measurement"
    assert learned["decision"]["response_free_pre_measurement"] == 1.0
    assert learned["decision"]["design_observations_at_selection"] == 0
    assert learned["decision"]["calibration_cost_probes"] == 10
    assert learned["decision"]["guard_cost_probes"] == 5
    assert learned["decision"]["scoring_cost_probes"] == 1
    assert learned["decision"]["design_candidates_total"] == 6
    assert learned["decision"]["matched_candidates"] == 4
    assert learned["observations_by_kind"] == {
        "calibration": 10, "design": 1, "guard": 5, "scoring": 1}
    assert learned["unselected_design_observations"] == 0
    assert learned["selected_design_method_key_matches_adopted"] is True
    assert learned["target"]["disjoint_from_evidence"] is True
    assert learned["target"]["target_problem_in_evidence"] is False
    assert learned["target"]["target_subject_in_evidence"] is False
    assert learned["prior_outcomes"]["unchanged_prior_outcomes"] is True
    assert learned["prior_outcomes"]["quarantined_before"] > 0
    assert learned["prior_outcomes"]["quarantined_after"] == (
        learned["prior_outcomes"]["quarantined_before"])
    assert learned["handoffs"] == 0
    assert learned["outbox_records"] == 0
    assert learned["feedback_eligible_diagnoses"] == 0
    assert learned["restart"]["idle"] is True
    assert learned["restart"]["forks"] == 0
    assert learned["restart"]["decision_preserved"] is True
    assert learned["restart"]["outbox_ledger_preserved"] is True
    no_method = report["no_method"]
    assert no_method["run"]["forks_this_cycle"] == 16
    assert no_method["problem"]["live_reuse_status"] == "deferred_no_method"
    assert no_method["decisions"] == 0
    assert no_method["designs_untouched"] is True
    assert no_method["observations_by_kind"].get("design", 0) == 0
    assert no_method["repeat"]["idle"] is True
    assert no_method["repeat"]["forks_this_cycle"] == 0
    wrong = report["wrong_method"]
    assert wrong["problem"]["live_reuse_gain"] == 0.0
    assert wrong["decision"]["phase"] == "pre_measurement"
    assert wrong["decision"]["design_observations_at_selection"] == 0
    assert wrong["selected_design"]["exact_pass"] == 0.0
    assert wrong["observations_by_kind"].get("design") == 1
    wr = report["withdraw_restore"]
    assert wr["withdraw_run"]["forks_this_cycle"] == 16
    assert wr["withdrawn_problem"]["live_reuse_status"] == "deferred_no_method"
    assert wr["restore_run"]["forks_this_cycle"] == 1
    assert wr["restored_problem"]["live_reuse_gain"] == 1.0
    assert wr["idle_repeat"]["idle"] is True
    stale = report["stale_worker"]
    assert stale["problem"]["live_reuse_gain"] is None
    assert stale["decisions"] == 0
    assert stale["observations_by_kind"].get("design", 0) == 0
    assert all(m["status"] == "stale_lineage"
               and m["lineage_current"] == 0.0 for m in stale["methods"])
    assert all(v["code"] == 4 and v["commit_unchanged"]
               and v["checkpoint_unchanged"]
               for v in report["stop_flags"].values())
    # source-hash integrity for all recorded sources
    assert report["sources"], "empty source hash map"
    for rel in (
            str(LIVE_SEED.relative_to(ROOT)),
            str(LIVE_BUILDER.relative_to(ROOT)),
            str(LIVE_DOMAIN.relative_to(ROOT)),
            str(LIVE_MIGRATE.relative_to(ROOT)),
            str(LIVE_TRIAL.relative_to(ROOT)),
            str(LIVE_TEST.relative_to(ROOT)),
            str(LIVE_DOC.relative_to(ROOT)),
            str(LIVE_CONF.relative_to(ROOT)),
            str(BASE_SEED.relative_to(ROOT)),
            str(BASE_SCRIPT.relative_to(ROOT))):
        assert rel in report["sources"], rel
    for rel, digest in report["sources"].items():
        path = ROOT / rel
        assert path.is_file(), rel
        assert _sha(path) == digest, rel
    text = LIVE_REPORT.read_text(encoding="utf-8")
    assert report["privacy"]["raw_text_in_report"] is False
    assert report["privacy"]["forbidden_internal_keys_in_report"] == []
    for marker in ("reply_text", "input_text", "evidence_text",
                   "observed_value", "top_scorers", "Mara ate lunch"):
        assert marker not in text, marker
