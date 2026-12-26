"""Scoped gates for the read-only local conversation/signal bridge rung.

Verifies the frozen manifest/report/source hashes, seed reproducibility,
deployment units, and a compact live bridge+worker smoke on disposable states
only.  Never touches the live daemon, live worker state or Qwen worker STOP.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

REPORT = (ROOT / "evaluation/reports/"
          "ocelot_independent_learning_local_signals_20261219.json")
CASES = (ROOT / "evaluation/reports/"
         "ocelot_independent_learning_local_signals_cases_20261219.json")
SEED = ROOT / "seeds/local_conversation_signal_learning.json"
BUILDER = ROOT / "tools/build_local_conversation_signal_seed.py"
DOMAIN = ROOT / "domains/local_signal_learning.py"
WORKER = ROOT / "scripts/ocelot_independent_worker.py"
APPEND = ROOT / "scripts/ocelot_local_evidence_append.py"
BRIDGE = ROOT / "scripts/ocelot_local_signal_bridge.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_independent_learning_local_signals_experiment.py")
UNIT = ROOT / "deploy/ocelot-local-signal-bridge.service"
TIMER = ROOT / "deploy/ocelot-local-signal-bridge.timer"
DOC = ROOT / "docs/features/OCELOT_INDEPENDENT_LEARNING.md"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_local_signal_seed_is_graph_data_reproducible_and_label_free():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    generated = _load(BUILDER, "build_local_conversation_signal_seed").build()
    assert generated == seed
    assert seed["id"] == "local_conversation_signal_learning"
    assert "local_cue_category_learning" in seed["depends_on"]
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "lsc_mint_prediction_for_observation",
        "lsc_mint_residual_for_correction",
        "lsc_open_concern_for_unlinked_correction",
        "lsc_open_concern_for_observation",
        "lsc_retire_concern_on_resolved_observation",
        "lsc_retire_residual_on_resolved_correction_basis",
        "lsc_retire_duplicate_concerns",
        "lsc_request_observation_for_residual",
        "lsc_request_observation_for_concern",
        "lsc_confirm_prediction_from_outcome",
        "lsc_mint_outcome_mismatch_residual",
        "lsc_retire_residual_confirmed",
        "lsc_fulfill_residual_request_from_outcome",
        "lsc_fulfill_concern_request_from_outcome",
        "lsc_retire_request_for_closed_concern",
        "lsc_retire_request_for_closed_residual",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_local_signal_policy",
        "has_local_conversation_observation",
        "has_local_prediction",
        "has_local_correction_observation",
        "has_local_concern_observation",
        "has_local_independent_outcome",
        "has_local_prediction_residual",
        "has_local_concern",
        "has_local_discriminating_request",
        "requests_observation_for",
        "fulfilled_by_outcome",
    } <= productions
    raw = SEED.read_text(encoding="utf-8").lower()
    for forbidden in ("expected_answer", "expected_surface", "teacherrequest",
                      "teacherevidence", "domains.qwen", "import requests"):
        assert forbidden not in raw
    # No Python decision heuristics / rule engine in the mechanical modules.
    bridge_src = BRIDGE.read_text(encoding="utf-8")
    domain_src = DOMAIN.read_text(encoding="utf-8")
    for forbidden in ("import requests", "import urllib", "qwen_teacher"):
        assert forbidden not in bridge_src
        assert forbidden not in domain_src
    assert "LOOPBACK_HOSTS" in bridge_src
    assert "graph_rule" not in domain_src
    assert "run_rules" not in domain_src


def test_manifest_schema_disjoint_synthetic_and_freshness_contract():
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    assert manifest["schema"] == (
        "ocelot.independent_learning_local_signals_cases.v1")
    assert manifest["frozen_before_trial"] is True
    cutoff = manifest["cutoff_epoch"]
    assert cutoff == 1797627239
    turns = manifest["turns"]
    assert turns["pre_cutoff"]["ts"] <= cutoff
    assert turns["post_a"]["ts"] > cutoff
    assert turns["post_b"]["ts"] > cutoff
    assert turns["agent_update"]["text"].startswith("[self-improvement")
    assert manifest["source_contract"]["evidence_schema"] == (
        "ocelot.local_evidence.v1")
    assert manifest["source_contract"]["signal_schema"] == (
        "ocelot.local_signal.v1")
    assert manifest["corrections"]["pre_cutoff_stale"][
        "observed_at_epoch"] < cutoff
    # Held-out validation is disjoint from observations/outcomes.
    val = manifest["validation_case"]
    assert val["session_id"] not in {
        turns["post_a"].get("session_id"),
        turns["post_b"].get("session_id"),
    }
    out_ids = {row["event_id"] for row in manifest["outcomes"].values()}
    assert val["outcome"]["event_id"] not in out_ids
    assert val["query"] not in {turns["post_a"]["text"],
                                turns["post_b"]["text"]}


def test_units_and_runbook_document_deployment_migration_interfaces_limits():
    unit = UNIT.read_text(encoding="utf-8")
    timer = TIMER.read_text(encoding="utf-8")
    doc = DOC.read_text(encoding="utf-8")
    assert "--cutoff 1797627239" in unit
    assert "--worker-state %S/ocelot-independent-worker" in unit
    assert "--daemon-state %h/.local/state/jabberwock-local-qwen" in unit
    assert "--daemon-url http://127.0.0.1:8788" in unit
    assert "UMask=0077" in unit
    assert "NoNewPrivileges=yes" in unit
    assert "OnUnitActiveSec=10s" in timer
    assert "WantedBy=timers.target" in timer
    for needle in (
            "ocelot_local_signal_bridge.py",
            "ocelot_independent_worker.py migrate",
            "ocelot.local_signal.v1",
            "1797627239",
            "chat_turn:",
            "outbox/discriminating_requests.jsonl",
            "Known limits",
            "systemctl --user stop ocelot-independent-worker",
    ):
        assert needle in doc, needle


def test_report_evidence_hashes_cost_and_all_checks_pass():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot.independent_learning_local_signals_readiness.v1")
    assert report["production_touched"] is False
    assert report["live_services_touched"] is False
    assert report["live_state_touched"] is False
    assert report["qwen_worker_stop_untouched"] is True
    assert report["service_enabled"] is False
    assert report["teacher_disconnected"] is True
    assert report["manifest"]["sha256"] == _sha(CASES)
    assert report["manifest"]["frozen_before_trial"] is True
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 25
    cost = report["cost"]
    assert cost["qwen_tokens"] == 0
    assert cost["qwen_teacher_calls"] == 0
    assert cost["model_calls"] == 0
    assert cost["external_network_calls"] == 0
    assert cost["production_paths_written"] == 0
    assert cost["human_interventions"] == 0
    assert cost["wall_seconds"] >= 0
    for name, digest in report["sources"].items():
        assert _sha(ROOT / name) == digest, name
    names = {c["name"] for c in report["checks"]}
    for required in (
            "bridge_read_only_cutoff_agent_skip_and_append",
            "bridge_skips_replies_and_protects_privacy",
            "worker_projects_turns_predictions_without_fabricating_residuals",
            "correction_linked_mints_residual_and_discriminating_request",
            "unlinked_correction_stays_unresolved_concern_without_invented_link",
            "independent_outcome_confirms_prediction_and_retires_correction_residual",
            "outcome_mismatch_mints_failed_prediction_and_missing_value_stays_pending",
            "unresolved_concern_dedup_retirement_and_targeted_outcome_fulfillment",
            "held_out_validation_is_disjoint_not_projected_as_observation_or_outcome",
            "rotation_overlap_and_id_drop_emit_only_unseen_turn_without_growth_loop",
            "duplicate_replay_after_restart_zero_graph_or_outbox_growth",
            "stop_flag_blocks_bridge_append_and_worker_consumption",
            "daemon_http_baseline_preexisting_concern_not_backfilled",
            "daemon_http_new_reply_fix_links_post_cutoff_turn_and_pursues",
            "daemon_http_disappeared_concern_retires_via_observation",
            "bridge_refuses_non_loopback_daemon_url_without_network",
            "legacy_gen1_requires_and_supports_clean_migration",
            "concurrent_producers_serialised_complete_jsonl_lines",
    ):
        assert required in names, required
    # Report must not contain the frozen private-free synthetic raw turn text
    # in cost/metadata; trial details only expose structural counts/ids.
    assert report["trials"]["main"]["initial_counts"][
        "conversation_observations"] == 2
    assert report["trials"]["main"]["after_rotation_counts"][
        "predictions"] == 3
    assert report["trials"]["daemon_http"]["baseline_no_backfill"] is True
    assert report["trials"]["migration"]["migration_status"] == "migrated"
    assert report["outstanding_limitations"]
    assert report["producer_interfaces"]["chat_history"]["cutoff_exclusive"] == (
        1797627239)


def test_live_bridge_and_worker_smoke_on_disposable_state(tmp_path):
    experiment = _load(EXPERIMENT, "ocelot_local_signals_exp_for_test")
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    cutoff = float(manifest["cutoff_epoch"])
    daemon = tmp_path / "daemon"
    signals = daemon / "local-signals"
    state = tmp_path / "worker"
    init = experiment._init_worker(state)
    assert init["returncode"] == 0
    turns = manifest["turns"]
    experiment._write_chat_history(daemon, [
        turns["pre_cutoff"], turns["agent_update"], turns["post_a"],
        turns["post_b"],
    ])
    b1 = experiment._run_bridge(state, daemon, signals, cutoff)
    assert b1["returncode"] == 0
    assert b1["json"]["counts"]["turns_emitted"] == 2
    assert b1["json"]["counts"]["turns_skipped_pre_cutoff"] == 1
    assert b1["json"]["counts"]["turns_skipped_agent_update"] == 1
    summary_text = json.dumps(b1["json"])
    assert turns["post_a"]["text"] not in summary_text
    assert turns["post_b"]["text"] not in summary_text
    w1 = experiment._run_worker(state, "--once")
    assert w1["returncode"] == 0
    s1 = experiment._summary(state)
    assert experiment._compact_counts(s1)["conversation_observations"] == 2
    assert experiment._compact_counts(s1)["predictions"] == 2
    assert experiment._compact_counts(s1)["prediction_residuals"] == 0
    # Per-turn isolated session ids, no cross-turn context.
    sessions = {e["payload"]["session_id"]
                for e in [json.loads(line) for line in (
                    state / "inbox/evidence.jsonl").read_text(
                        encoding="utf-8").splitlines() if line.strip()]}
    assert len(sessions) == 2
    assert all(s.startswith("chat_turn:") for s in sessions)

    # Linked correction -> failed prediction residual + graph request outbox.
    post_a_key = "chat_turn:" + experiment.turn_source_digest(
        turns["post_a"])[:32]
    pred_a = next(p for p in s1["signals"]["predictions"]
                  if p["prediction_key"] == post_a_key)
    linked = manifest["corrections"]["linked"]
    experiment._write_signal_file(signals, "correction.jsonl", [
        experiment._signal_record("correction", {
            "correction_id": linked["correction_id"],
            "correction_text": linked["correction_text"],
            "session_id": "concern:smoke",
            "explicit_source": linked["explicit_source"],
            "target_source_id": post_a_key,
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="smoke:correction",
            observed_at_epoch=linked["observed_at_epoch"]),
    ], mtime=cutoff + 500)
    b2 = experiment._run_bridge(state, daemon, signals, cutoff)
    w2 = experiment._run_worker(state, "--once")
    assert b2["returncode"] == 0 and w2["returncode"] == 0
    s2 = experiment._summary(state)
    assert experiment._compact_counts(s2)["prediction_residuals"] == 1
    assert experiment._compact_counts(s2)["pending_discriminating_requests"] == 1
    out = experiment._outbox_lines(
        state / "outbox/discriminating_requests.jsonl")
    assert len(out) == 1
    assert out[0]["target_kind"] == "prediction_residual"
    assert out[0]["requested_observation"] == (
        "independent_outcome_for_predicted_action")

    # Independent outcome equal to prediction confirms + retires residual,
    # and a separate mismatch outcome mints a failed-prediction residual.
    conf = manifest["outcomes"]["confirm_for_post_a"]
    mism = manifest["outcomes"]["mismatch_for_post_b"]
    post_b_key = "chat_turn:" + experiment.turn_source_digest(
        turns["post_b"])[:32]
    pred_b = next(p for p in s2["signals"]["predictions"]
                  if p["prediction_key"] == post_b_key)
    experiment._write_signal_file(signals, "outcomes.jsonl", [
        experiment._signal_record("outcome", {
            "event_id": conf["event_id"],
            "outcome_kind": conf["outcome_kind"],
            "actor_surface": conf["actor_surface"],
            "claim_content": conf["claim_content"],
            "session_id": "smoke:outcome:confirm",
            "target_prediction_key": post_a_key,
            "observed_prediction_value": pred_a["predicted_value"],
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="smoke:outcome:confirm",
            observed_at_epoch=cutoff + 600),
        experiment._signal_record("outcome", {
            "event_id": mism["event_id"],
            "outcome_kind": mism["outcome_kind"],
            "actor_surface": mism["actor_surface"],
            "claim_content": mism["claim_content"],
            "session_id": "smoke:outcome:mismatch",
            "target_prediction_key": post_b_key,
            "observed_prediction_value":
                str(pred_b["predicted_value"]) + "::other",
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="smoke:outcome:mismatch",
            observed_at_epoch=cutoff + 601),
    ], mtime=cutoff + 610)
    b3 = experiment._run_bridge(state, daemon, signals, cutoff)
    w3 = experiment._run_worker(state, "--once")
    assert b3["returncode"] == 0 and w3["returncode"] == 0
    s3 = experiment._summary(state)
    pred_a_after = next(p for p in s3["signals"]["predictions"]
                        if p["prediction_key"] == post_a_key)
    assert pred_a_after["status"] == "confirmed"
    res_a = [r for r in s3["signals"]["residuals"]
             if r["correction_key"] == linked["correction_id"]]
    assert res_a and res_a[0]["status"] == "retired"
    assert any(r["residual_kind"] == "independent_outcome_mismatch"
               and r["status"] == "open"
               for r in s3["signals"]["residuals"])
    # Worker's own replies / outbox never became evidence.
    assert len(s3["signals"]["independent_outcomes"]) == 2
    assert experiment._compact_counts(s3)["teacher_requests"] == 0
    assert experiment._compact_counts(s3)["host_actions"] == 0

    # Duplicate replay + rotation/id-drop + restart keep graph bounded.
    before = experiment._summary(state)
    b_dup = experiment._run_bridge(state, daemon, signals, cutoff)
    w_dup = experiment._run_worker(state, "--once")
    after = experiment._summary(state)
    assert b_dup["json"]["counts"]["appended_events"] == 0
    assert w_dup["returncode"] == 0
    assert before["graph"] == after["graph"]
    assert experiment._compact_counts(before) == experiment._compact_counts(
        after)
    rotated = dict(turns["post_b"])
    rotated.pop("reply_from", None)
    experiment._write_chat_history(daemon, [rotated, turns["post_late"]])
    b_rot = experiment._run_bridge(state, daemon, signals, cutoff)
    w_rot = experiment._run_worker(state, "--once")
    assert b_rot["returncode"] == 0 and w_rot["returncode"] == 0
    assert b_rot["json"]["counts"]["turns_emitted"] == 1
    assert b_rot["json"]["counts"]["turns_skipped_duplicate"] == 1
    s_rot = experiment._summary(state)
    assert experiment._compact_counts(s_rot)["predictions"] == 3

    # STOP fail-closed for both bridge and worker; clear resumes.
    inbox_before = s_rot["inbox_bytes"]
    (state / "STOP").write_text("operator stop\n", encoding="utf-8")
    b_stop = experiment._run_bridge(state, daemon, signals, cutoff)
    w_stop = experiment._run_worker(state, "--once")
    assert b_stop["returncode"] == 4
    assert w_stop["returncode"] == 4
    s_stop = experiment._summary(state, load_agent=False)
    assert s_stop["inbox_bytes"] == inbox_before
    (state / "STOP").unlink()
    assert experiment._run_worker(state, "--once")["returncode"] == 0


def test_migration_command_on_disposable_legacy_gen1_state(tmp_path):
    experiment = _load(EXPERIMENT, "ocelot_local_signals_exp_mig_test")
    state = tmp_path / "legacy"
    manifest = experiment._create_legacy_gen1_state(state)
    pre = experiment._run_worker(state, "--once")
    assert pre["returncode"] == 3
    assert "migrate" in str(pre["json"])
    mig = experiment._migrate(state)
    assert mig["returncode"] == 0
    assert mig["json"]["status"] == "migrated"
    assert mig["json"]["clean_before"] is True
    summary = experiment._summary(state)
    assert summary["generation"] == 2
    assert summary["cursor"] == manifest["cursor"]
    again = experiment._migrate(state)
    assert again["returncode"] == 0
    assert again["json"]["status"] == "already_migrated"


def test_bridge_crash_before_state_save_is_deduplicated_by_stable_event_key(
        tmp_path):
    """Bridge crash after append/before ledger commit re-appends the same
    deterministic event_key; the worker ledger still yields zero graph growth."""
    experiment = _load(EXPERIMENT, "ocelot_local_signals_exp_crash_test")
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    cutoff = float(manifest["cutoff_epoch"])
    daemon = tmp_path / "daemon"
    signals = daemon / "local-signals"
    state = tmp_path / "worker"
    assert experiment._init_worker(state)["returncode"] == 0
    experiment._write_chat_history(daemon, [manifest["turns"]["post_a"]])
    b1 = experiment._run_bridge(state, daemon, signals, cutoff)
    assert b1["returncode"] == 0
    assert b1["json"]["counts"]["turns_emitted"] == 1
    inbox = state / "inbox/evidence.jsonl"
    lines_before = [json.loads(line) for line in inbox.read_text(
        encoding="utf-8").splitlines() if line.strip()]
    assert len(lines_before) == 1
    first_key = lines_before[0]["event_key"]
    # Simulate a crash after the inbox append but before bridge state publish:
    # the durable bridge ledger was never updated.
    (state / "bridge/state.json").unlink()
    b2 = experiment._run_bridge(state, daemon, signals, cutoff)
    assert b2["returncode"] == 0
    lines_after = [json.loads(line) for line in inbox.read_text(
        encoding="utf-8").splitlines() if line.strip()]
    assert len(lines_after) == 2
    assert lines_after[0]["event_key"] == lines_after[1]["event_key"] == first_key
    w = experiment._run_worker(state, "--once")
    assert w["returncode"] == 0
    summary = experiment._summary(state)
    counts = experiment._compact_counts(summary)
    assert counts["conversation_observations"] == 1
    assert counts["predictions"] == 1
    assert summary["counters"]["evidence_accepted"] == 1
    assert summary["counters"]["evidence_duplicates"] == 1
    # The rebuilt bridge ledger now suppresses a third append.
    b3 = experiment._run_bridge(state, daemon, signals, cutoff)
    assert b3["returncode"] == 0
    assert b3["json"]["counts"]["appended_events"] == 0
