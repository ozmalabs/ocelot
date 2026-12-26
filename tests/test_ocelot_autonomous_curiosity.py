"""Scoped readiness gates for the autonomous curiosity investigation module.

Verifies the frozen report/source hashes, seed graph-data reproducibility,
mechanical-only loopback source invariants, deployable own-state units, and a
compact disposable-state live smoke (using a disposable seed-booted worker
checkpoint and a disposable loopback HTTP server; never touches live state).
"""
from __future__ import annotations

import contextlib
import hashlib
import http.server
import importlib.util
import json
import os
import shutil
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_curiosity_20261219.json")
CASES = (ROOT / "evaluation/reports/"
         "ocelot_autonomous_curiosity_cases_20261219.json")
SEED = ROOT / "seeds/autonomous_curiosity_investigation.json"
BUILDER = ROOT / "tools/build_autonomous_curiosity_seed.py"
DOMAIN = ROOT / "domains/autonomous_curiosity.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_curiosity.py"
EXPERIMENT = ROOT / "scripts/ocelot_autonomous_curiosity_experiment.py"
UNIT = ROOT / "deploy/ocelot-autonomous-curiosity.service"
TIMER = ROOT / "deploy/ocelot-autonomous-curiosity.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_CURIOSITY.md"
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


def test_seed_is_graph_data_reproducible_and_structural_only():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    generated = _load(BUILDER, "build_autonomous_curiosity_seed").build()
    assert generated == seed
    assert seed["id"] == "autonomous_curiosity_investigation"
    assert seed["depends_on"] == []
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "cur_derive_evidence_shape",
        "cur_mint_gap",
        "cur_close_stale_gap",
        "cur_apply_retained_knowledge",
        "cur_select_one_gap",
        "cur_form_mechanism_hypotheses",
        "cur_form_task_hypotheses",
        "cur_design_replay_experiment",
        "cur_design_trace_from_retained",
        "cur_design_trace_after_replay",
        "cur_request_observation_unprobeable",
        "cur_judge_extraction_absent_support",
        "cur_judge_extraction_absent_falsify",
        "cur_judge_pending_unconsumed_support",
        "cur_judge_pending_unconsumed_falsify",
        "cur_judge_task_orders_support",
        "cur_judge_task_orders_falsify",
        "cur_judge_task_surface_support",
        "cur_judge_task_surface_falsify",
        "cur_conclude_confirmed_gap",
        "cur_retain_confirmed_gap_knowledge",
        "cur_conclude_worker_answers_correctly",
        "cur_conclude_retained_reuse_reconfirmed",
        "cur_conclude_retained_reuse_superseded",
        "cur_fulfill_request_from_external_observation",
        "cur_conclude_reopened_observation_review",
        "cur_apply_control_withdraw",
        "cur_apply_control_restore",
        "cur_complete_run",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_curiosity_policy",
        "has_curiosity_evidence",
        "has_curiosity_gap",
        "has_curiosity_investigation",
        "has_curiosity_hypothesis",
        "has_curiosity_experiment",
        "has_curiosity_observation",
        "has_curiosity_trace_observation",
        "has_curiosity_probe_observation",
        "has_curiosity_retained_knowledge",
        "has_curiosity_observation_request",
        "has_curiosity_external_observation",
        "informed_by_retained",
        "requests_observation",
        "responds_to_request",
        "controlled_knowledge",
    } <= productions
    raw = SEED.read_text(encoding="utf-8")
    for forbidden in (
            "Nia left", "Tariq cooked", "Mara ate", "48822", "36376",
            "71977", "expected_answer", "teacherrequest",
            "teacherevidence"):
        assert forbidden not in raw
    # The seed contains no Python adapter/rule-engine code.
    assert "def " not in raw


def test_mechanical_adapter_and_deploy_units_are_isolated():
    module_text = SCRIPT.read_text(encoding="utf-8")
    domain_text = DOMAIN.read_text(encoding="utf-8")
    unit_text = UNIT.read_text(encoding="utf-8")
    timer_text = TIMER.read_text(encoding="utf-8")
    doc_text = DOC.read_text(encoding="utf-8")
    for token in (
            "import requests", "import urllib", "subprocess", "os.system",
            "qwen_teacher", "/api/self_improvement", "eval(", "exec(",
            "create_connection"):
        assert token not in module_text
    assert "GET" in module_text and "/api/self_concerns" in module_text
    assert "127.0.0.1" in module_text and "LOOPBACK_HOSTS" in module_text
    for token in (
            "import requests", "import urllib", "subprocess", "qwen_teacher",
            "run_rules", "_apply", "graph_rewrite"):
        assert token not in domain_text
    assert "StateDirectory=ocelot-autonomous-curiosity" in unit_text
    assert "--once" in unit_text and "127.0.0.1:8788" in unit_text
    assert "UMask=0077" in unit_text and "NoNewPrivileges=yes" in unit_text
    assert "OnUnitActiveSec=20s" in timer_text
    assert "StateDirectory" not in timer_text.split("[Timer]")[1]
    for needle in (
            "ocelot_autonomous_curiosity.py run",
            "ocelot_autonomous_curiosity.py status",
            "ocelot_autonomous_curiosity.py rollback",
            "ocelot_autonomous_curiosity.py control",
            "inbox/observations.jsonl",
            "outbox/observation_requests.jsonl",
            "ocelot-autonomous-curiosity.timer",
            "Known limits",
    ):
        assert needle in doc_text, needle


def test_report_schema_all_checks_sources_hashes_and_privacy():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot.autonomous_curiosity_evaluation.v1"
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 35
    assert report["production_touched"] is False
    assert report["live_services_touched"] is False
    assert report["live_state_touched"] is False
    assert report["live_daemon_write_requests"] == 0
    assert report["service_enabled"] is False
    assert report["worker_stop_untouched"] is True
    assert report["live_worker_state_unchanged"] is True
    cost = report["cost"]
    assert cost["qwen_tokens"] == 0
    assert cost["qwen_teacher_calls"] == 0
    assert cost["model_calls"] == 0
    assert cost["external_network_calls"] == 0
    assert cost["production_paths_written"] == 0
    assert cost["human_interventions"] == 0
    assert cost["teacher_disconnected"] is True
    assert cost["module_cycles"] >= 10
    assert report["manifest"]["sha256"] == _sha(CASES)
    assert cases["frozen_before_trial"] is True
    assert report["manifest"]["frozen_before_trial"] is True
    for rel, digest in report["sources"].items():
        path = ROOT / rel
        assert path.exists(), rel
        assert _sha(path) == digest, rel
    assert "tests/test_ocelot_autonomous_curiosity.py" in report["sources"]
    for rel, digest in report["existing_sources"].items():
        assert _sha(ROOT / rel) == digest, rel
    # Privacy: no raw concern/reply/control text in the report.
    report_text = REPORT.read_text(encoding="utf-8")
    for marker in (
            "Lina waved", "Pia opened", "Ava called", "Nia left",
            "Tariq cooked", "Mara ate", "control-observed-first-event",
            "from_message", "input_text", "reply_text"):
        assert marker not in report_text, marker
    assert report["privacy"]["raw_text_in_report"] is False
    # Check names are unique and every recorded check passed.
    names = [check["name"] for check in report["checks"]]
    assert len(names) == len(set(names))
    assert all(check["passed"] for check in report["checks"])


def test_report_real_backlog_retention_and_controls_evidence():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    real = report["real_backlog"]
    assert real["total_rows"] >= 1
    assert real["promoted_human_feedback_reply_fix_rows"] >= 1
    assert real["eligible_rule_evidence"] >= 1
    assert real["distinct_evidence"] <= real["normalized_rows"]
    trial = report["trial"]
    assert len(trial["bounded_runs_real_backlog"]) >= 1
    primary = trial["primary_retained_knowledge"]
    assert primary["status"] == "retained"
    assert primary["supported_template_key"] == "mechanism_pending_unconsumed"
    assert primary["falsified_task_template_key"] == "task_trace_orders_correctly"
    assert primary["probe_family"] == "executed_trace_order_probe"
    assert primary["reopen_policy"] == "new_evidence_digest_only"
    for key in ("knowledge_key", "evidence_sha", "checkpoint_sha256",
                "trace_sha256"):
        assert isinstance(primary[key], str) and primary[key]
    assert len(primary["checkpoint_sha256"]) == 64
    assert len(primary["trace_sha256"]) == 64
    controls = trial["controls"]
    assert controls["learned_arm"]["trace_forks"] == 1
    assert controls["learned_arm"]["replay_forks"] == 0
    assert "retained_prior_confirmed_on_fresh_evidence" in controls[
        "learned_arm"]["conclusion_outcomes"]
    assert controls["no_teaching_arm"]["replay_forks"] == 1
    assert controls["no_teaching_arm"]["trace_forks"] == 1
    assert controls["withdrawal_arm"]["control_status"] == "withdrawn"
    assert controls["withdrawal_arm"]["replay_forks"] == 1
    assert controls["withdrawal_arm"]["trace_forks"] == 1
    assert controls["restoration_arm"]["control_status"] == "retained"
    assert controls["restoration_arm"]["replay_forks"] == 0
    assert controls["restoration_arm"]["trace_forks"] == 1
    assert "retained_prior_confirmed_on_fresh_evidence" in controls[
        "restoration_arm"]["conclusion_outcomes"]
    ext = controls["external_observation_lifecycle"]
    assert ext["accepted"] == 1 and ext["duplicates"] == 1
    assert ext["rejected"] == 2 and ext["requests_fulfilled"] >= 1
    assert ext["reopened_new_observation"] >= 1
    assert "new_evidence_observation_recorded" in ext[
        "conclusion_outcomes"]
    rollback = controls["rollback"]
    assert rollback["status"] == "rolled_back"
    assert rollback["retained_before"] >= 1
    assert rollback["retained_after"] == 0
    failures = controls["failure_controls"]
    assert failures["own_stop_returncode"] == 4
    assert failures["worker_stop_returncode"] == 4
    assert failures["lease_returncode"] == 2
    assert failures["corrupt_worker_returncode"] == 3
    assert failures["corrupt_own_returncode"] == 3
    assert failures["limit_returncode"] == 5
    assert trial["idle_repeat"]["generation_after"] == trial[
        "idle_repeat"]["generation_before"]
    assert trial["idle_repeat"]["graph_unchanged"] is True
    assert trial["duplicate_id_evidence"]["idle"] is True
    assert trial["regressions"]["returncode"] == 0


# ---------------------------------------------------------------------------
# Compact live disposable smoke (self-contained worker checkpoint + loopback)
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _disposable_server(rows):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # noqa: A003
            pass

        def do_GET(self):  # noqa: N802
            if self.path.split("?")[0] != "/api/self_concerns":
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(
                {"ok": True, "self_concerns": rows}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_disposable_live_smoke_retains_and_idles(tmp_path):
    import scripts.ocelot_autonomous_curiosity as cur
    import scripts.ocelot_independent_worker as worker

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    row = cases["control_rows"][0]
    # Build a self-contained disposable worker checkpoint (no live state use).
    wstate = tmp_path / "worker-state"
    wpaths = worker.Paths(wstate)
    wpaths.ensure()
    wcfg = worker.Config(
        state=wpaths.root, max_checkpoint_bytes=64 * 1024 * 1024)
    wmanifest = worker.initialize_state(wpaths, wcfg)
    assert wmanifest["generation"] == 1
    state = tmp_path / "curiosity-state"
    with _disposable_server([row]) as url:
        cfg = cur.Config(
            state=state, worker_state=wstate, daemon_url=url)
        code, summary = cur.run_cycle(cfg)
        assert code == 0 and summary["status"] == "committed"
        assert summary["counts"]["gaps"] == 1
        assert summary["counts"]["retained_knowledge"] == 1
        rb = cur.status_state(
            cur.Paths(state), verify_load=True, worker_state=wstate)
        assert rb["verified_load"] is True
        assert rb["counts"]["retained_active"] == 1
        assert rb["counts"]["conclusions"] == 1
        assert rb["structure"]["gaps"][0]["status"] == (
            "investigated_gap_confirmed")
        assert rb["structure"]["conclusions"][0]["outcome"] == (
            "current_worker_gap_confirmed")
        # Idle repeat: no graph growth or commit.
        gen = rb["generation"]
        graph = rb["graph"]
        code2, second = cur.run_cycle(cfg)
        assert code2 == 0 and second["status"] == "idle"
        rb2 = cur.status_state(
            cur.Paths(state), verify_load=True, worker_state=wstate)
        assert rb2["generation"] == gen
        assert rb2["graph"] == graph
        # Privacy-safe status: no raw row content.
        dumped = json.dumps(rb2, sort_keys=True, ensure_ascii=False)
        for raw in (row["from_message"], row["content"]):
            assert raw not in dumped
        # Own STOP fails closed with no generation change.
        (state / "STOP").touch()
        try:
            code3, stopped = cur.run_cycle(cfg)
            assert code3 == 4 and stopped["status"] == "stopped_by_flag"
        finally:
            (state / "STOP").unlink()
        # Rollback to baseline retracts retained knowledge.
        key = rb2["structure"]["retained_knowledge"][0]["knowledge_key"]
        ctl = cur.apply_control(
            cfg, action="withdraw", knowledge_key=key)
        assert ctl["knowledge_status"] == "withdrawn"
        ctl2 = cur.apply_control(
            cfg, action="restore", knowledge_key=key)
        assert ctl2["knowledge_status"] == "retained"
        rb_after = cur.status_state(
            cur.Paths(state), verify_load=True, worker_state=wstate)
        assert rb_after["counts"]["retained_active"] == 1
        rollback = cur.rollback_state(
            cur.Paths(state), to_generation=1, config=cfg,
            reason="smoke rollback")
        assert rollback["status"] == "rolled_back"
        rb_rb = cur.status_state(
            cur.Paths(state), verify_load=True, worker_state=wstate)
        assert rb_rb["counts"]["retained_knowledge"] == 0
