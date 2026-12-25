"""Scoped gates for the separate read-only daemon feedback producer.

All execution uses disposable loopback HTTP responses and disposable worker
state; no live service, live state, bridge timer or Qwen worker is touched.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

PRODUCER = ROOT / "scripts/ocelot_daemon_feedback.py"
EXPERIMENT = ROOT / "scripts/ocelot_daemon_feedback_experiment.py"
UNIT = ROOT / "deploy/ocelot-daemon-feedback.service"
TIMER = ROOT / "deploy/ocelot-daemon-feedback.timer"
BRIDGE = ROOT / "scripts/ocelot_local_signal_bridge.py"
WORKER = ROOT / "scripts/ocelot_independent_worker.py"
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_daemon_feedback_20261219.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_producer_and_units_follow_readonly_loopback_contract():
    source = PRODUCER.read_text(encoding="utf-8")
    unit = UNIT.read_text(encoding="utf-8")
    timer = TIMER.read_text(encoding="utf-8")
    # Mechanical local I/O only: no proxy/HTTP client library, no Python rule
    # engine, no teacher/Qwen import.
    for forbidden in (
            "import requests", "urllib", "qwen_teacher", "run_rules",
            "make_rule", "graph_rule", "conn.request(\"POST\"",
            "do_POST"):
        assert forbidden not in source, forbidden
    assert 'conn.request("GET"' in source
    assert "LOOPBACK_HOSTS" in source
    assert "LOOPBACK_HOSTS = frozenset({\"127.0.0.1\", \"localhost\", \"::1\"})" \
        in source
    assert "redirect_refused" in source
    assert "os.fsync" in source and "fcntl.flock" in source
    assert "orphan_signal_file_without_state" in source
    assert "derived_key" not in source.lower()
    # Producer must not modify the existing bridge/worker sources.
    assert BRIDGE.is_file() and WORKER.is_file()
    assert "--daemon-url http://127.0.0.1:8788" in unit
    assert "--cutoff 1797627239" in unit
    assert "--state-dir %S/ocelot-daemon-feedback" in unit
    assert "--worker-state %S/ocelot-independent-worker" in unit
    assert "--daemon-state %h/.local/state/jabberwock-local-qwen" in unit
    assert "--signals-dir %h/.local/state/jabberwock-local-qwen/local-signals" \
        in unit
    assert "UMask=0077" in unit
    assert "NoNewPrivileges=yes" in unit
    assert "SuccessExitStatus=4" in unit
    assert "OnUnitActiveSec=15s" in timer
    assert "Unit=ocelot-daemon-feedback.service" in timer
    assert "WantedBy=timers.target" in timer


def test_versioned_report_hashes_cost_and_required_checks():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot.daemon_feedback_readiness.v1"
    assert report["producer"] == "ocelot-daemon-feedback"
    assert report["producer_version"] == "1.0.0"
    assert report["report_version"] == "20261219"
    assert report["frozen_before_trial"] is True
    assert report["cutoff_epoch"] == 1797627239.0
    assert report["production_touched"] is False
    assert report["live_services_touched"] is False
    assert report["live_state_touched"] is False
    assert report["qwen_worker_stop_untouched"] is True
    assert report["service_enabled"] is False
    assert report["teacher_disconnected"] is True
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 20
    cost = report["cost"]
    assert cost["qwen_tokens"] == 0
    assert cost["qwen_teacher_calls"] == 0
    assert cost["model_calls"] == 0
    assert cost["external_network_calls"] == 0
    assert cost["production_paths_written"] == 0
    assert cost["human_interventions"] == 0
    for name, digest in report["sources"].items():
        assert _sha(ROOT / name) == digest, name
    names = {c["name"] for c in report["checks"]}
    for required in (
            "producer_baseline_records_snapshot_without_backfill",
            "flag_to_correction_preserves_exact_stable_bridge_turn_key",
            "flag_to_correction_to_linked_residual_and_request",
            "self_replay_becomes_explicit_non_independent_concern_not_outcome",
            "linked_self_replay_does_not_confirm_or_fulfill_graph",
            "failed_experiment_outcome_is_non_independent_concern_only",
            "failed_experiment_not_fulfillment_or_adoption",
            "ambiguous_from_message_is_not_guessed_or_attributed",
            "nonhuman_and_unknown_concerns_use_concern_signalling_only",
            "graph_classification_has_no_nonhuman_correction_or_guess",
            "shuffled_source_order_emits_identical_deterministic_records",
            "http_redirect_error_malformed_shape_quota_fail_closed",
            "baseline_fetch_error_fails_closed_without_state_or_signal",
            "corrupt_state_and_orphan_signal_fail_closed",
            "stop_flag_fail_closed_no_fetch_write_or_state_change",
            "replay_appends_no_signal_record_or_graph_growth",
            "crash_after_append_before_state_replay_deduplicates",
            "bounded_signal_retention_trims_oldest_and_replay_no_dup",
            "snapshot_key_quota_fails_closed_without_writes",
            "oversized_text_quota_skips_without_private_leak",
            "private_text_absent_from_logs_summaries_and_state",
            "source_unit_and_timer_audit_loopback_readonly_bounded",
    ):
        assert required in names, required
    interfaces = report["producer_interfaces"]
    assert interfaces["signal_schema"] == "ocelot.local_signal.v1"
    assert "/api/self_concerns" in " ".join(interfaces["endpoints"])
    assert "/api/self_improvement" in " ".join(interfaces["endpoints"])
    assert report["producer_trust_limits"]
    assert report["deployment_steps"]
    assert report["outstanding_limitations"]
    assert report["trials"]["main"]["after_replay_feedback"][
        "independent_outcomes"] == 0
    assert report["trials"]["shuffle"]["identical"] is True
    assert report["trials"]["crash_replay"]["lines_after_replay"] == 1


def test_disposable_experiment_reproduces_all_checks(tmp_path):
    experiment = _load(EXPERIMENT, "ocelot_daemon_feedback_exp_for_test")
    out = tmp_path / "report.json"
    result = experiment.run(out, workdir=tmp_path / "work")
    assert result["all_checks_pass"] is True, result["failures"]
    assert result["failures"] == []
    assert result["production_touched"] is False
    assert result["live_services_touched"] is False
    assert result["service_enabled"] is False
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["checks_total"] == result["checks_total"]
    assert {c["name"] for c in saved["checks"]} == {
        c["name"] for c in result["checks"]}
