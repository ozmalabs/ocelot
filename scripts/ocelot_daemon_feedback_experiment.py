#!/usr/bin/env python3
"""Isolated trial for the read-only daemon feedback producer.

Runs only on disposable state directories and a disposable loopback HTTP
server with the daemon's real response schema.  It never calls the live
daemon, the live worker state, the Qwen worker STOP or any external service;
all worker/bridge/producer processes are local subprocesses over temporary
paths and loopback ephemeral ports.

The machine-readable report is written to ``--output`` and is versioned
(``ocelot.daemon_feedback_readiness.v1``).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import http.server
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

import scripts.ocelot_independent_learning_local_signals_experiment as _base  # noqa: E402
from scripts.ocelot_local_signal_bridge import turn_source_digest  # noqa: E402

PRODUCER = ROOT / "scripts/ocelot_daemon_feedback.py"
EXPERIMENT = ROOT / "scripts/ocelot_daemon_feedback_experiment.py"
WORKER = ROOT / "scripts/ocelot_independent_worker.py"
BRIDGE = ROOT / "scripts/ocelot_local_signal_bridge.py"
APPEND = ROOT / "scripts/ocelot_local_evidence_append.py"
SEED = ROOT / "seeds/local_conversation_signal_learning.json"
DOMAIN = ROOT / "domains/local_signal_learning.py"
UNIT = ROOT / "deploy/ocelot-daemon-feedback.service"
TIMER = ROOT / "deploy/ocelot-daemon-feedback.timer"
BRIDGE_UNIT = ROOT / "deploy/ocelot-local-signal-bridge.service"
BRIDGE_TIMER = ROOT / "deploy/ocelot-local-signal-bridge.timer"
CUTOFF = 1797627239.0
HASH_FILES = (
    "scripts/ocelot_daemon_feedback.py",
    "scripts/ocelot_daemon_feedback_experiment.py",
    "scripts/ocelot_independent_worker.py",
    "scripts/ocelot_local_evidence_append.py",
    "scripts/ocelot_local_signal_bridge.py",
    "domains/local_signal_learning.py",
    "seeds/local_conversation_signal_learning.json",
    "deploy/ocelot-daemon-feedback.service",
    "deploy/ocelot-daemon-feedback.timer",
    "deploy/ocelot-local-signal-bridge.service",
    "deploy/ocelot-local-signal-bridge.timer",
)

_COST = {
    "producer_invocations": 0,
    "worker_process_invocations": 0,
    "bridge_invocations": 0,
    "isolated_states_created": 0,
}


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _init_worker(state: Path) -> dict:
    _COST["isolated_states_created"] += 1
    return _base._init_worker(state)


def _run_worker(state: Path, *extra: str) -> dict:
    _COST["worker_process_invocations"] += 1
    return _base._run_worker(state, *extra)


def _run_bridge(worker_state: Path, daemon_state: Path,
                signals_dir: Path, cutoff: float, *extra: str) -> dict:
    _COST["bridge_invocations"] += 1
    return _base._run_bridge(worker_state, daemon_state, signals_dir,
                             cutoff, *extra)


def _write_chat_history(daemon_state: Path, turns: list[dict]) -> None:
    _base._write_chat_history(daemon_state, turns)


def _summary(state: Path, *, load_agent: bool = True) -> dict:
    return _base._summary(state, load_agent=load_agent)


def _run_producer(state_dir: Path, worker_state: Path, daemon_state: Path,
                  signals_dir: Path, url: str, cutoff: float,
                  *extra: str) -> dict:
    _COST["producer_invocations"] += 1
    args = [
        str(PRODUCER), "run",
        "--state-dir", str(state_dir),
        "--worker-state", str(worker_state),
        "--daemon-state", str(daemon_state),
        "--signals-dir", str(signals_dir),
        "--daemon-url", url,
        "--cutoff", str(cutoff),
        *extra,
    ]
    rc, out, err, wall = _base._run_cmd(args)
    return {"returncode": rc, "stdout": out, "stderr": err,
            "json": _base._last_json(out), "wall_seconds": wall}


class _FeedbackServer:
    """Disposable loopback HTTP server for the two read-only daemon APIs."""

    def __init__(self, concerns: list[dict] | None = None,
                 improvements: list[dict] | None = None):
        self.concerns = list(concerns or [])
        self.improvements = list(improvements or [])
        self.modes: dict[str, str] = {
            "/api/self_concerns": "ok",
            "/api/self_improvement": "ok",
        }
        self.requests: list[tuple[str, str]] = []
        self.httpd: http.server.ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.port = 0

    def __enter__(self):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: A003
                pass

            def do_GET(self):  # noqa: N802
                path = self.path.split("?")[0]
                outer.requests.append(("GET", path))
                if path not in outer.modes:
                    self.send_response(404)
                    self.end_headers()
                    return
                mode = outer.modes[path]
                if mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://example.com/")
                    self.end_headers()
                    return
                if mode == "status500":
                    body = b'{"ok": false, "error": "synthetic"}'
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if mode == "malformed":
                    body = b"{not valid json"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if mode == "wrong_shape":
                    body = json.dumps({
                        "ok": True,
                        ("self_concerns" if path == "/api/self_concerns"
                         else "items"): "not-a-list",
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if mode == "large":
                    body = (b'{"ok": true, "self_concerns": [], "items": []}'
                            + b" " * 8192)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == "/api/self_concerns":
                    payload = {"ok": True, "self_concerns": list(
                        outer.concerns)}
                else:
                    payload = {"ok": True, "items": list(outer.improvements)}
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):  # noqa: N802
                outer.requests.append(("POST", self.path))
                self.send_response(405)
                self.end_headers()

        self.httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def __exit__(self, *exc):
        assert self.httpd is not None
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.thread is not None:
            self.thread.join(timeout=2.0)
        return False


def _signal_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def _state_hash(path: Path) -> str:
    return _sha_file(path) if path.exists() else "absent"


def _no_secret_in(obj: Any, secrets: list[str]) -> bool:
    text = json.dumps(obj, ensure_ascii=False)
    return all(secret not in text for secret in secrets)


def run(output: Path, *, workdir: Path | None = None) -> dict:
    started = time.monotonic()
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: Any = None) -> bool:
        checks.append({"name": name, "passed": bool(passed),
                       "detail": detail})
        return bool(passed)

    created_temp = False
    if workdir is None:
        root = Path(tempfile.mkdtemp(prefix="ocelot-daemon-feedback-"))
        created_temp = True
    else:
        root = workdir
        root.mkdir(parents=True, exist_ok=True)
    all_producer_summaries: list[dict] = []

    try:
        # ------------------------------------------------------------------
        # 1. Main path: baseline -> exact human flag correction -> graph
        #    residual -> non-independent replay/experiment feedback -> unknown.
        # ------------------------------------------------------------------
        daemon = root / "main_daemon"
        signals = daemon / "local-signals"
        worker = root / "main_worker"
        fstate = root / "main_feedback"
        assert _init_worker(worker)["returncode"] == 0

        secret_note = "synthetic private note alpha-7391"
        secret_content = "synthetic private concern beta-7391"
        secret_about = "synthetic private about gamma-7391"
        secret_replay_note = "synthetic private replay note delta-7391"
        secret_turn_a = "The pilot says the gate is open."
        secret_turn_b = "The ranger believes the lantern is lit."
        secret_ambiguous = "The warden reports the bridge is quiet."

        turn_pre = {"text": "synthetic pre cutoff turn",
                    "reply": "synthetic pre reply", "heard": [],
                    "ts": CUTOFF - 100.0}
        turn_agent = {"text": "[self-improvement update] synthetic internal",
                      "reply": "synthetic internal reply", "heard": [],
                      "ts": CUTOFF + 50.0}
        turn_a = {"text": secret_turn_a, "reply": "synthetic reply a",
                  "heard": [], "ts": CUTOFF + 100.0}
        turn_b = {"text": secret_turn_b, "reply": "synthetic reply b",
                  "heard": [], "ts": CUTOFF + 101.0}
        turn_a_key = "chat_turn:" + turn_source_digest(turn_a)[:32]
        _write_chat_history(daemon, [turn_pre, turn_agent, turn_a, turn_b])

        old_concern = {
            "id": 9001, "status": "promoted", "predicate": None,
            "content": "synthetic old baseline concern",
            "kind": "reply_fix", "source": "human_feedback",
            "title": "Reply fix", "detail": "synthetic old",
            "from_message": secret_turn_a, "promoted_to": ["9001"],
        }
        old_improvement = {
            "self_concern_id": 9001, "standing_concern_id": "9001",
            "standing_status": "processed", "about": secret_about,
            "kind": "reply_fix", "pipeline": "comprehend_first",
            "replay_verdict": None, "replay_note": None,
            "capability_key": "k_old", "capability_axis_id": 9001,
            "author_rule": None, "stage": "reply_fix_unhandled",
            "blocker": "synthetic old blocker", "experiment_id": None,
            "experiment_status": None, "experiment_outcome": None,
            "experiment_error": None,
        }
        with _FeedbackServer([old_concern], [old_improvement]) as server:
            b0 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b0["json"])
            signal_path = signals / "daemon_feedback.jsonl"
            check("producer_baseline_records_snapshot_without_backfill",
                  b0["returncode"] == 0
                  and b0["json"]["status"] == "ok"
                  and b0["json"].get("baseline_recorded") is True
                  and b0["json"]["counts"]["baseline_concerns"] == 1
                  and b0["json"]["counts"]["baseline_improvements"] == 1
                  and b0["json"]["counts"]["appended_events"] == 0
                  and not signal_path.exists()
                  and (fstate / "state.json").is_file()
                  and all(method == "GET"
                          for method, _p in server.requests),
                  {"status": b0["json"]["status"],
                   "counts": b0["json"]["counts"]})

            # Bridge + worker ingest fresh turns -> graph predictions.
            br0 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr0 = _run_worker(worker, "--once")
            s0 = _summary(worker)
            check("baseline_turns_mint_predictions_without_feedback_events",
                  br0["returncode"] == 0 and wr0["returncode"] == 0
                  and br0["json"]["counts"]["turns_emitted"] == 2
                  and not s0["signals"]["corrections"]
                  and not s0["signals"]["independent_outcomes"]
                  and not s0["signals"]["residuals"]
                  and len(s0["signals"]["predictions"]) == 2,
                  {"turns": br0["json"]["counts"],
                   "predictions": len(s0["signals"]["predictions"])})

            # Fresh explicit human reply flag after baseline.
            new_concern = {
                "id": 9002, "status": "promoted", "predicate": None,
                "content": secret_note, "kind": "reply_fix",
                "source": "human_feedback", "title": "Reply fix",
                "detail": "synthetic new", "from_message": secret_turn_a,
                "promoted_to": ["9002"],
            }
            server.concerns = [new_concern, old_concern]
            b1 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b1["json"])
            lines1 = _signal_lines(signal_path)
            rec1 = lines1[0] if lines1 else {}
            check("flag_to_correction_preserves_exact_stable_bridge_turn_key",
                  b1["returncode"] == 0 and len(lines1) == 1
                  and rec1.get("schema") == "ocelot.local_signal.v1"
                  and rec1.get("kind") == "correction"
                  and rec1["provenance"]["producer"] == "ocelot-daemon-feedback"
                  and rec1["provenance"]["source"].endswith(
                      "/api/self_concerns#9002")
                  and rec1["payload"]["correction_id"] == "daemon_concern:9002"
                  and rec1["payload"]["explicit_source"]
                  == "human_feedback_reply_flag"
                  and rec1["payload"].get("target_source_id") == turn_a_key
                  and b1["json"]["counts"]["linked_human_turns"] == 1,
                  {"records": len(lines1), "kind": rec1.get("kind"),
                   "counts": b1["json"]["counts"]})
            br1 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr1 = _run_worker(worker, "--once")
            s1 = _summary(worker)
            resid1 = [r for r in s1["signals"]["residuals"]
                      if r["correction_key"] == "daemon_concern:9002"]
            pred_a = [p for p in s1["signals"]["predictions"]
                      if p["prediction_key"] == turn_a_key]
            req1 = [r for r in s1["signals"]["discriminating_requests"]
                    if r["target_key"] == resid1[0]["residual_key"]] \
                if resid1 else []
            outbox = _base._outbox_lines(
                worker / "outbox/discriminating_requests.jsonl")
            check("flag_to_correction_to_linked_residual_and_request",
                  br1["returncode"] == 0 and wr1["returncode"] == 0
                  and len(resid1) == 1
                  and resid1[0]["status"] == "open"
                  and resid1[0]["residual_kind"] == "explicit_correction"
                  and resid1[0]["outcome_agreement"] == "unknown"
                  and len(pred_a) == 1
                  and pred_a[0]["status"] == "challenged"
                  and len(req1) == 1 and req1[0]["status"] == "pending"
                  and any(r.get("requested_observation")
                          == "independent_outcome_for_predicted_action"
                          for r in outbox)
                  and not s1["signals"]["independent_outcomes"]
                  and s1["counters"].get("outcomes_ingested", 0) == 0
                  and s1["counters"].get("corrections_ingested") == 1
                  and s1["model_counts"].get("teacher_requests") == 0
                  and s1["model_counts"].get("host_actions") == 0,
                  {"residual_status": resid1[0]["status"] if resid1 else None,
                   "prediction_status": pred_a[0]["status"] if pred_a else None,
                   "requests": len(s1["signals"]["discriminating_requests"])})

            # Linked self-improvement self-replay result: concern signal only.
            new_imp = {
                "self_concern_id": 9002, "standing_concern_id": "9002",
                "standing_status": "processed", "about": secret_about,
                "kind": "reply_fix", "pipeline": "comprehend_first",
                "replay_verdict": "pass", "replay_note": secret_replay_note,
                "capability_key": "k_9002", "capability_axis_id": 9002,
                "author_rule": None, "stage": "replay_passed",
                "blocker": None, "experiment_id": None,
                "experiment_status": None, "experiment_outcome": None,
                "experiment_error": None,
            }
            server.improvements = [new_imp, old_improvement]
            b2 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b2["json"])
            lines2 = _signal_lines(signal_path)
            rec2 = lines2[-1] if len(lines2) >= 2 else {}
            check("self_replay_becomes_explicit_non_independent_concern_not_outcome",
                  b2["returncode"] == 0 and len(lines2) == 2
                  and rec2.get("kind") == "concern"
                  and rec2["payload"]["concern_kind"] == "daemon_self_replay"
                  and rec2["payload"]["status"] == "reported"
                  and "non-independent" in rec2["payload"]["content"]
                  and "target_source_id" not in rec2["payload"]
                  and rec2["provenance"]["source"].endswith(
                      "/api/self_improvement#9002"),
                  {"kind": rec2.get("kind"),
                   "concern_kind": rec2.get("payload", {}).get("concern_kind"),
                   "status": rec2.get("payload", {}).get("status")})
            br2 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr2 = _run_worker(worker, "--once")
            s2 = _summary(worker)
            resid2 = [r for r in s2["signals"]["residuals"]
                      if r["correction_key"] == "daemon_concern:9002"]
            pred_a2 = [p for p in s2["signals"]["predictions"]
                       if p["prediction_key"] == turn_a_key]
            req2 = [r for r in s2["signals"]["discriminating_requests"]
                    if resid2 and r["target_key"] == resid2[0]["residual_key"]]
            check("linked_self_replay_does_not_confirm_or_fulfill_graph",
                  br2["returncode"] == 0 and wr2["returncode"] == 0
                  and not s2["signals"]["independent_outcomes"]
                  and s2["counters"].get("outcomes_ingested", 0) == 0
                  and resid2 and resid2[0]["status"] == "open"
                  and pred_a2 and pred_a2[0]["status"] == "challenged"
                  and req2 and req2[0]["status"] == "pending"
                  and not any(
                      r["status"] in {"fulfilled", "retired_target_closed"}
                      for r in req2)
                  and s2["model_counts"].get("teacher_requests") == 0
                  and s2["model_counts"].get("host_actions") == 0,
                  {"residual": resid2[0]["status"] if resid2 else None,
                   "prediction": pred_a2[0]["status"] if pred_a2 else None,
                   "request": req2[0]["status"] if req2 else None,
                   "independent_outcomes":
                       len(s2["signals"]["independent_outcomes"])})

            # Failed self-experiment outcome: still concern signalling, never
            # fulfillment/retirement/adoption.
            failed_imp = dict(new_imp)
            failed_imp.update({
                "stage": "experiment_done", "replay_verdict": None,
                "experiment_id": 35311, "experiment_status": "done",
                "experiment_outcome": "refuted",
            })
            server.improvements = [failed_imp, old_improvement]
            b3 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b3["json"])
            lines3 = _signal_lines(signal_path)
            rec3 = lines3[-1] if len(lines3) >= 3 else {}
            check("failed_experiment_outcome_is_non_independent_concern_only",
                  b3["returncode"] == 0 and len(lines3) == 3
                  and rec3.get("kind") == "concern"
                  and rec3["payload"]["concern_kind"] == "daemon_self_experiment"
                  and rec3["payload"]["status"] == "reported"
                  and "experiment_outcome=refuted" in rec3["payload"]["content"]
                  and "target_source_id" not in rec3["payload"]
                  and rec3["provenance"]["source"].endswith(
                      "/api/self_improvement#9002"),
                  {"kind": rec3.get("kind"),
                   "concern_kind": rec3.get("payload", {}).get("concern_kind")})
            br3 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr3 = _run_worker(worker, "--once")
            s3 = _summary(worker)
            resid3 = [r for r in s3["signals"]["residuals"]
                      if r["correction_key"] == "daemon_concern:9002"]
            pred_a3 = [p for p in s3["signals"]["predictions"]
                       if p["prediction_key"] == turn_a_key]
            req3 = [r for r in s3["signals"]["discriminating_requests"]
                    if resid3 and r["target_key"] == resid3[0]["residual_key"]]
            check("failed_experiment_not_fulfillment_or_adoption",
                  br3["returncode"] == 0 and wr3["returncode"] == 0
                  and not s3["signals"]["independent_outcomes"]
                  and resid3 and resid3[0]["status"] == "open"
                  and pred_a3 and pred_a3[0]["status"] == "challenged"
                  and req3 and req3[0]["status"] == "pending"
                  and s3["model_counts"].get("teacher_requests") == 0
                  and s3["model_counts"].get("host_actions") == 0
                  and s3["counters"].get("outcomes_ingested", 0) == 0,
                  {"residual": resid3[0]["status"] if resid3 else None,
                   "prediction": pred_a3[0]["status"] if pred_a3 else None,
                   "request": req3[0]["status"] if req3 else None})

            # Ambiguous fresh turns: no guessed target attribution.
            amb1 = {"text": secret_ambiguous, "reply": "synthetic amb reply 1",
                    "heard": [], "ts": CUTOFF + 200.0}
            amb2 = {"text": secret_ambiguous, "reply": "synthetic amb reply 2",
                    "heard": [], "ts": CUTOFF + 201.0}
            _write_chat_history(daemon, [
                turn_pre, turn_agent, turn_a, turn_b, amb1, amb2])
            amb_concern = {
                "id": 9003, "status": "promoted", "predicate": None,
                "content": "synthetic ambiguous note zeta-7391",
                "kind": "reply_fix", "source": "human_feedback",
                "title": "Reply fix", "detail": "synthetic amb",
                "from_message": secret_ambiguous, "promoted_to": ["9003"],
            }
            nonhuman_concern = {
                "id": 9004, "status": "promoted", "predicate": None,
                "content": secret_content, "kind": "reply_fix",
                "source": "self_curriculum", "title": "Reply fix",
                "detail": "synthetic nonhuman",
                "from_message": secret_turn_b, "promoted_to": ["9004"],
            }
            unknown_concern = {
                "id": 9005, "status": "weird_status", "predicate": None,
                "content": "synthetic unknown kind concern",
                "kind": "mystery_kind", "source": "unknown_source",
                "title": "Mystery", "detail": "synthetic unknown",
                "from_message": None, "promoted_to": [],
            }
            server.concerns = [
                unknown_concern, nonhuman_concern, amb_concern,
                new_concern, old_concern,
            ]
            b4 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b4["json"])
            lines4 = _signal_lines(signal_path)
            new_records = lines4[3:]
            amb_rec = next((r for r in new_records
                            if r.get("payload", {}).get("correction_id")
                            == "daemon_concern:9003"), {})
            nonhuman_rec = next((r for r in new_records
                                 if "daemon_concern:9004" in str(
                                     r.get("payload", {}).get("concern_id"))),
                                {})
            unknown_rec = next((r for r in new_records
                                if "daemon_concern:9005" in str(
                                    r.get("payload", {}).get("concern_id"))),
                               {})
            check("ambiguous_from_message_is_not_guessed_or_attributed",
                  b4["returncode"] == 0 and len(lines4) == 6
                  and amb_rec.get("kind") == "correction"
                  and "target_source_id" not in amb_rec.get("payload", {})
                  and "target_utterance" not in amb_rec.get("payload", {})
                  and b4["json"]["counts"][
                      "human_link_ambiguous_fresh_turn_match"] == 1,
                  {"records": len(lines4),
                   "counts": b4["json"]["counts"]})
            check("nonhuman_and_unknown_concerns_use_concern_signalling_only",
                  nonhuman_rec.get("kind") == "concern"
                  and nonhuman_rec["payload"]["concern_kind"]
                  == "daemon_self_concern"
                  and nonhuman_rec["payload"]["status"] == "reported"
                  and "target_source_id" not in nonhuman_rec["payload"]
                  and unknown_rec.get("kind") == "concern"
                  and unknown_rec["payload"]["concern_kind"]
                  == "daemon_self_concern"
                  and unknown_rec["payload"]["status"] == "reported"
                  and nonhuman_rec["provenance"]["source"].endswith(
                      "/api/self_concerns#9004")
                  and unknown_rec["provenance"]["source"].endswith(
                      "/api/self_concerns#9005"),
                  {"records": len(new_records),
                   "kinds": [r.get("kind") for r in new_records]})
            br4 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr4 = _run_worker(worker, "--once")
            s4 = _summary(worker)
            corr_keys = {c["correction_key"]
                         for c in s4["signals"]["corrections"]}
            concern_keys = {c["concern_key"]
                            for c in s4["signals"]["concerns"]}
            resid_keys = {r["correction_key"] for r in s4["signals"]["residuals"]}
            check("graph_classification_has_no_nonhuman_correction_or_guess",
                  br4["returncode"] == 0 and wr4["returncode"] == 0
                  and corr_keys == {"daemon_concern:9002",
                                    "daemon_concern:9003"}
                  and "daemon_concern:9003" not in resid_keys
                  and "daemon_concern:9004" in concern_keys
                  and "daemon_concern:9005" in concern_keys
                  and not s4["signals"]["independent_outcomes"],
                  {"corrections": sorted(corr_keys),
                   "residuals": sorted(resid_keys),
                   "concerns": sorted(concern_keys)})

            # Replay with unchanged responses: zero appends/growth.
            sig_hash = _sha_file(signal_path)
            state_hash = _state_hash(fstate / "state.json")
            inbox_before = s4["inbox_bytes"]
            b5 = _run_producer(fstate, worker, daemon, signals, server.url,
                               CUTOFF)
            all_producer_summaries.append(b5["json"])
            br5 = _run_bridge(worker, daemon, signals, CUTOFF)
            wr5 = _run_worker(worker, "--once")
            s5 = _summary(worker)
            check("replay_appends_no_signal_record_or_graph_growth",
                  b5["returncode"] == 0
                  and b5["json"]["counts"]["appended_events"] == 0
                  and _sha_file(signal_path) == sig_hash
                  and _state_hash(fstate / "state.json") == state_hash
                  and br5["returncode"] == 0
                  and br5["json"]["counts"]["appended_events"] == 0
                  and wr5["returncode"] == 0
                  and s5["graph"] == s4["graph"]
                  and s5["inbox_bytes"] == inbox_before
                  and (s5["signals"] == s4["signals"]),
                  {"counts": b5["json"]["counts"],
                   "bridge": br5["json"]["counts"]})

            # STOP fail-closed: no writes, no state/signal mutation, no fetch.
            requests_before = len(server.requests)
            (worker / "STOP").write_text("operator stop\n", encoding="utf-8")
            b_stop = _run_producer(fstate, worker, daemon, signals,
                                   server.url, CUTOFF)
            all_producer_summaries.append(b_stop["json"])
            check("stop_flag_fail_closed_no_fetch_write_or_state_change",
                  b_stop["returncode"] == 4
                  and b_stop["json"]["status"] == "stopped_by_flag"
                  and len(server.requests) == requests_before
                  and _sha_file(signal_path) == sig_hash
                  and _state_hash(fstate / "state.json") == state_hash,
                  {"status": b_stop["json"]["status"]})
            (worker / "STOP").unlink()
            (fstate / "STOP").write_text("producer stop\n", encoding="utf-8")
            b_stop2 = _run_producer(fstate, worker, daemon, signals,
                                    server.url, CUTOFF)
            all_producer_summaries.append(b_stop2["json"])
            check("producer_stop_flag_fail_closed",
                  b_stop2["returncode"] == 4
                  and b_stop2["json"]["status"] == "stopped_by_flag"
                  and len(server.requests) == requests_before
                  and _sha_file(signal_path) == sig_hash,
                  {"status": b_stop2["json"]["status"]})
            (fstate / "STOP").unlink()

            # Privacy: secrets never in summary outputs, state, last_run.
            privacy_ok = _no_secret_in(all_producer_summaries, [
                secret_note, secret_content, secret_about,
                secret_replay_note, secret_turn_a, secret_turn_b,
                secret_ambiguous])
            for path in (fstate / "state.json", fstate / "last_run.json"):
                if path.exists():
                    privacy_ok = privacy_ok and _no_secret_in(
                        json.loads(path.read_text(encoding="utf-8")),
                        [secret_note, secret_content, secret_about,
                         secret_replay_note, secret_turn_a, secret_turn_b,
                         secret_ambiguous])
            # Self-improvement concern record must not carry raw about/note.
            privacy_ok = privacy_ok and all(
                secret_about not in str(r.get("payload", {}).get("content", ""))
                and secret_replay_note not in str(
                    r.get("payload", {}).get("content", ""))
                for r in lines4
                if r.get("provenance", {}).get("source",
                                               "").startswith(
                    "jabberwock.http:/api/self_improvement"))
            check("private_text_absent_from_logs_summaries_and_state",
                  privacy_ok, {"summary_count": len(all_producer_summaries)})

        # ------------------------------------------------------------------
        # 2. Shuffled source order emits the same deterministic records.
        # ------------------------------------------------------------------
        shuffle_root = root / "shuffle"
        shuffle_root.mkdir(parents=True, exist_ok=True)
        sh_concerns = [
            {"id": 9102, "status": "promoted", "predicate": None,
             "content": "synthetic shuffle two", "kind": "reply_fix",
             "source": "human_feedback", "title": "Reply fix",
             "detail": "", "from_message": "unknown fresh text",
             "promoted_to": []},
            {"id": 9101, "status": "promoted", "predicate": None,
             "content": "synthetic shuffle one", "kind": "reply_fix",
             "source": "human_feedback", "title": "Reply fix",
             "detail": "", "from_message": "unknown fresh text 2",
             "promoted_to": []},
        ]
        sh_improvements = [
            {"self_concern_id": 9102, "standing_concern_id": "9102",
             "standing_status": "processed", "about": "synthetic",
             "kind": "reply_fix", "pipeline": "comprehend_first",
             "replay_verdict": "fail", "replay_note": "synthetic",
             "stage": "replay_failed", "blocker": None,
             "experiment_id": None, "experiment_status": None,
             "experiment_outcome": None, "experiment_error": None},
            {"self_concern_id": 9101, "standing_concern_id": "9101",
             "standing_status": "processed", "about": "synthetic",
             "kind": "reply_fix", "pipeline": "comprehend_first",
             "replay_verdict": "pass", "replay_note": "synthetic",
             "stage": "replay_passed", "blocker": None,
             "experiment_id": None, "experiment_status": None,
             "experiment_outcome": None, "experiment_error": None},
        ]

        def _shuffle_emit(tag: str, rows_c: list[dict],
                          rows_i: list[dict]) -> list[dict]:
            st_dir = shuffle_root / f"state_{tag}"
            sig = shuffle_root / f"signals_{tag}"
            w_state = shuffle_root / f"worker_{tag}"
            assert _init_worker(w_state)["returncode"] == 0
            with _FeedbackServer([], []) as srv:
                baseline = _run_producer(
                    st_dir, w_state, shuffle_root / f"daemon_{tag}", sig,
                    srv.url, CUTOFF)
                assert baseline["returncode"] == 0
                srv.concerns = list(rows_c)
                srv.improvements = list(rows_i)
                res = _run_producer(
                    st_dir, w_state, shuffle_root / f"daemon_{tag}", sig,
                    srv.url, CUTOFF)
                assert res["returncode"] == 0
                return [{
                    "kind": r["kind"],
                    "event_key": r["event_key"],
                    "source": r["provenance"]["source"],
                    "payload": r["payload"],
                } for r in _signal_lines(
                    sig / "daemon_feedback.jsonl")]

        fwd = _shuffle_emit("fwd", sh_concerns, sh_improvements)
        rev = _shuffle_emit(
            "rev", list(reversed(sh_concerns)),
            list(reversed(sh_improvements)))
        fwd_sorted = sorted(json.dumps(r, sort_keys=True) for r in fwd)
        rev_sorted = sorted(json.dumps(r, sort_keys=True) for r in rev)
        check("shuffled_source_order_emits_identical_deterministic_records",
              len(fwd) == len(sh_concerns) + len(sh_improvements)
              and len(fwd) == 4 and fwd_sorted == rev_sorted,
              {"records": len(fwd), "shuffled_records": len(rev)})

        # ------------------------------------------------------------------
        # 3. Error controls: redirect/HTTP error/malformed/wrong shape/
        #    oversize/non-loopback all fail closed without writes; baseline
        #    errors never create state/signals; corrupt/orphan fail closed.
        # ------------------------------------------------------------------
        err_root = root / "errors"
        err_root.mkdir(parents=True, exist_ok=True)
        err_daemon = err_root / "daemon"
        err_signals = err_daemon / "local-signals"
        err_worker = err_root / "worker"
        err_state = err_root / "state"
        assert _init_worker(err_worker)["returncode"] == 0
        with _FeedbackServer([old_concern], [old_improvement]) as esrv:
            # Baseline failure (500) must not create state or signals.
            esrv.modes["/api/self_concerns"] = "status500"
            fail_base = _run_producer(
                err_state, err_worker, err_daemon, err_signals,
                esrv.url, CUTOFF)
            check("baseline_fetch_error_fails_closed_without_state_or_signal",
                  fail_base["returncode"] == 3
                  and fail_base["json"]["status"] == "error"
                  and not (err_state / "state.json").exists()
                  and not (err_signals / "daemon_feedback.jsonl").exists()
                  and all(method == "GET" for method, _ in esrv.requests),
                  {"status": fail_base["json"]["status"],
                   "error": fail_base["json"].get("error")})
            esrv.modes["/api/self_concerns"] = "ok"
            ok_base = _run_producer(
                err_state, err_worker, err_daemon, err_signals,
                esrv.url, CUTOFF)
            assert ok_base["returncode"] == 0
            err_sig_path = err_signals / "daemon_feedback.jsonl"
            # Add enough fresh item so each error attempt has something to do.
            esrv.concerns = [old_concern, new_concern]
            esrv.improvements = [old_improvement, new_imp]
            modes_checked = []
            for target, mode, extra in (
                    ("/api/self_concerns", "redirect", ()),
                    ("/api/self_improvement", "redirect", ()),
                    ("/api/self_concerns", "status500", ()),
                    ("/api/self_improvement", "malformed", ()),
                    ("/api/self_concerns", "wrong_shape", ()),
                    ("/api/self_improvement", "wrong_shape", ()),
                    ("/api/self_concerns", "large", ("--max-response-bytes",
                                                     "64")),
            ):
                esrv.modes = {
                    "/api/self_concerns": "ok",
                    "/api/self_improvement": "ok",
                }
                esrv.modes[target] = mode
                before_hash = _state_hash(err_state / "state.json")
                res = _run_producer(
                    err_state, err_worker, err_daemon, err_signals,
                    esrv.url, CUTOFF, *extra)
                modes_checked.append((target, mode, res["returncode"],
                                      res["json"].get("error")))
                if res["returncode"] == 0 \
                        or res["json"]["status"] == "ok" \
                        or _state_hash(err_state / "state.json") != before_hash \
                        or err_sig_path.exists():
                    modes_checked.append(("unexpected", target, mode, "write"))
            esrv.modes = {
                "/api/self_concerns": "ok",
                "/api/self_improvement": "ok",
            }
            check("http_redirect_error_malformed_shape_quota_fail_closed",
                  len(modes_checked) == 7
                  and all(x[2] != 0 for x in modes_checked)
                  and not err_sig_path.exists()
                  and all(method == "GET" for method, _ in esrv.requests),
                  {"modes": [list(x) for x in modes_checked]})
            # Non-loopback refusal happens before any network request.
            req_before = len(esrv.requests)
            bad_host = _run_producer(
                err_state, err_worker, err_daemon, err_signals,
                "http://example.com:8788", CUTOFF)
            bad_scheme = _run_producer(
                err_state, err_worker, err_daemon, err_signals,
                "https://127.0.0.1:8788", CUTOFF)
            bad_path = _run_producer(
                err_state, err_worker, err_daemon, err_signals,
                esrv.url + "/api/self_improvement", CUTOFF)
            check("non_loopback_or_path_url_refused_without_network",
                  bad_host["returncode"] == 3
                  and bad_scheme["returncode"] == 3
                  and bad_path["returncode"] == 3
                  and len(esrv.requests) == req_before,
                  {"codes": [bad_host["returncode"], bad_scheme["returncode"],
                             bad_path["returncode"]]})

        # Corrupt state and orphan signal fail closed.
        good_state = json.loads(
            (err_state / "state.json").read_text(encoding="utf-8"))
        (err_state / "state.json").write_text("{corrupt", encoding="utf-8")
        corrupt = _run_producer(
            err_state, err_worker, err_daemon, err_signals,
            "http://127.0.0.1:8788", CUTOFF)
        (err_state / "state.json").write_text(
            json.dumps(good_state), encoding="utf-8")
        orphan_state = err_root / "orphan_state"
        orphan_signals = err_root / "orphan_signals"
        orphan_signals.mkdir(parents=True, exist_ok=True)
        (orphan_signals / "daemon_feedback.jsonl").write_text(
            '{"schema":"ocelot.local_signal.v1","kind":"concern",'
            '"event_key":"synthetic_orphan"}\n', encoding="utf-8")
        orphan = _run_producer(
            orphan_state, err_worker, err_daemon, orphan_signals,
            "http://127.0.0.1:8788", CUTOFF)
        check("corrupt_state_and_orphan_signal_fail_closed",
              corrupt["returncode"] == 3
              and corrupt["json"]["status"] == "error"
              and orphan["returncode"] == 3
              and orphan["json"]["status"] == "error"
              and not (orphan_state / "state.json").exists(),
              {"corrupt": corrupt["json"].get("error"),
               "orphan": orphan["json"].get("error")})

        # ------------------------------------------------------------------
        # 4. Quotas/retention and oversized text privacy.
        # ------------------------------------------------------------------
        q_root = root / "quota"
        q_root.mkdir(parents=True, exist_ok=True)
        q_worker = q_root / "worker"
        assert _init_worker(q_worker)["returncode"] == 0
        q_concerns = []
        q_improvements = []
        with _FeedbackServer([], []) as qsrv:
            q_state = q_root / "state_trim"
            q_signals = q_root / "signals_trim"
            qb = _run_producer(q_state, q_worker, q_root / "daemon_trim",
                               q_signals, qsrv.url, CUTOFF)
            assert qb["returncode"] == 0
            for idx in range(9110, 9113):
                q_concerns.append({
                    "id": idx, "status": "promoted", "predicate": None,
                    "content": f"synthetic quota concern {idx}",
                    "kind": "reply_fix", "source": "self_curriculum",
                    "title": "Reply fix", "detail": "",
                    "from_message": None, "promoted_to": []})
            qsrv.concerns = list(q_concerns)
            qr = _run_producer(
                q_state, q_worker, q_root / "daemon_trim", q_signals,
                qsrv.url, CUTOFF, "--max-events-per-run", "3",
                "--max-signal-records", "2")
            q_lines = _signal_lines(q_signals / "daemon_feedback.jsonl")
            qr2 = _run_producer(
                q_state, q_worker, q_root / "daemon_trim", q_signals,
                qsrv.url, CUTOFF, "--max-events-per-run", "3",
                "--max-signal-records", "2")
            check("bounded_signal_retention_trims_oldest_and_replay_no_dup",
                  qr["returncode"] == 0
                  and qr["json"]["counts"]["appended_events"] == 3
                  and qr["json"]["counts"]["trimmed_signal_records"] == 1
                  and len(q_lines) == 2
                  and q_lines[-1]["payload"]["concern_id"].endswith(":9112")
                  and qr2["returncode"] == 0
                  and qr2["json"]["counts"]["appended_events"] == 0
                  and len(_signal_lines(
                      q_signals / "daemon_feedback.jsonl")) == 2,
                  {"appended": qr["json"]["counts"]["appended_events"],
                   "trimmed": qr["json"]["counts"][
                       "trimmed_signal_records"],
                   "kept": len(q_lines)})

            # Snapshot quota fails closed with no state/signal writes.
            snap_state = q_root / "state_snap"
            snap_signals = q_root / "signals_snap"
            qsrv.concerns = [q_concerns[0], q_concerns[1]]
            snap = _run_producer(
                snap_state, q_worker, q_root / "daemon_trim", snap_signals,
                qsrv.url, CUTOFF, "--max-snapshot-keys", "1")
            check("snapshot_key_quota_fails_closed_without_writes",
                  snap["returncode"] == 5
                  and snap["json"]["status"] == "limit_exceeded"
                  and not (snap_state / "state.json").exists()
                  and not (snap_signals / "daemon_feedback.jsonl").exists(),
                  {"status": snap["json"]["status"],
                   "error": snap["json"].get("error")})

            # Oversized text is skipped without leaking into logs/state.
            big_secret = "secret-oversized-" + ("q" * 160)
            text_state = q_root / "state_text"
            text_signals = q_root / "signals_text"
            qsrv.concerns = []
            tb0 = _run_producer(
                text_state, q_worker, q_root / "daemon_trim", text_signals,
                qsrv.url, CUTOFF)
            assert tb0["returncode"] == 0
            qsrv.concerns = [
                {"id": 9120, "status": "promoted", "predicate": None,
                 "content": big_secret, "kind": "reply_fix",
                 "source": "human_feedback", "title": "Reply fix",
                 "detail": "", "from_message": None, "promoted_to": []},
            ]
            tb = _run_producer(
                text_state, q_worker, q_root / "daemon_trim", text_signals,
                qsrv.url, CUTOFF, "--max-text-chars", "40")
            text_summary = tb["json"]
            text_state_text = (text_state / "state.json").read_text(
                encoding="utf-8") if (text_state / "state.json").exists() else ""
            check("oversized_text_quota_skips_without_private_leak",
                  tb["returncode"] == 0
                  and text_summary["counts"][
                      "candidates_skipped_text_quota"] == 1
                  and text_summary["counts"]["appended_events"] == 0
                  and not (text_signals / "daemon_feedback.jsonl").exists()
                  and big_secret not in json.dumps(text_summary)
                  and big_secret not in text_state_text,
                  {"counts": text_summary["counts"]})

        # ------------------------------------------------------------------
        # 5. Crash after durable signal append before state publish:
        #    replay scans event keys, appends nothing, then commits state.
        # ------------------------------------------------------------------
        crash_root = root / "crash"
        crash_root.mkdir(parents=True, exist_ok=True)
        crash_worker = crash_root / "worker"
        assert _init_worker(crash_worker)["returncode"] == 0
        mod = _load_module(PRODUCER, "ocelot_daemon_feedback_crash_test")
        with _FeedbackServer([], []) as csrv:
            crash_state_dir = crash_root / "feedback"
            crash_signals = crash_root / "signals"
            crash_daemon = crash_root / "daemon"
            base_res, base_code = mod.run_once(
                state_dir=crash_state_dir, worker_state=crash_worker,
                daemon_state=crash_daemon, signals_dir=crash_signals,
                daemon_url=csrv.url, cutoff=CUTOFF)
            assert base_code == 0 and base_res["status"] == "ok" \
                and base_res.get("baseline_recorded") is True
            csrv.concerns = [dict(nonhuman_concern, id=9201,
                                  content="synthetic crash concern")]
            original_write = mod._atomic_write_json

            def flaky_write(path, obj):
                if Path(path).name == "state.json" and not getattr(
                        flaky_write, "failed_once", False):
                    flaky_write.failed_once = True
                    raise OSError("injected state write failure")
                return original_write(path, obj)

            mod._atomic_write_json = flaky_write
            try:
                res_fail, code_fail = mod.run_once(
                    state_dir=crash_state_dir, worker_state=crash_worker,
                    daemon_state=crash_daemon, signals_dir=crash_signals,
                    daemon_url=csrv.url, cutoff=CUTOFF)
            finally:
                mod._atomic_write_json = original_write
            crash_path = crash_signals / "daemon_feedback.jsonl"
            lines_after_fail = _signal_lines(crash_path)
            res_ok, code_ok = mod.run_once(
                state_dir=crash_state_dir, worker_state=crash_worker,
                daemon_state=crash_daemon, signals_dir=crash_signals,
                daemon_url=csrv.url, cutoff=CUTOFF)
            lines_after_replay = _signal_lines(crash_path)
            check("crash_after_append_before_state_replay_deduplicates",
                  code_fail == 3 and res_fail["status"] == "error"
                  and len(lines_after_fail) == 1
                  and code_ok == 0
                  and res_ok["status"] == "ok"
                  and res_ok["counts"]["appended_events"] == 0
                  and res_ok["counts"]["skipped_duplicates"] >= 1
                  and len(lines_after_replay) == 1,
                  {"first_code": code_fail, "replay_code": code_ok,
                   "lines": len(lines_after_replay),
                   "counts": res_ok["counts"]})

        # ------------------------------------------------------------------
        # 6. Source / unit / architecture audit and report assembly.
        # ------------------------------------------------------------------
        src = PRODUCER.read_text(encoding="utf-8")
        unit_text = UNIT.read_text(encoding="utf-8")
        timer_text = TIMER.read_text(encoding="utf-8")
        script_ok = (
            "import requests" not in src
            and "urllib" not in src
            and "qwen_teacher" not in src
            and "run_rules" not in src
            and "make_rule" not in src
            and 'conn.request("GET"' in src
            and 'conn.request("POST"' not in src
            and "LOOPBACK_HOSTS" in src
            and "redirect_refused" in src
            and "os.fsync" in src
            and "fcntl.flock" in src
            and "max_signal_bytes" in src
            and "orphan_signal_file_without_state" in src
        )
        unit_ok = (
            "--daemon-url http://127.0.0.1:8788" in unit_text
            and "--cutoff 1797627239" in unit_text
            and "--state-dir %S/ocelot-daemon-feedback" in unit_text
            and "--worker-state %S/ocelot-independent-worker" in unit_text
            and "--daemon-state %h/.local/state/jabberwock-local-qwen"
            in unit_text
            and "--signals-dir %h/.local/state/jabberwock-local-qwen/"
                "local-signals" in unit_text
            and "UMask=0077" in unit_text
            and "NoNewPrivileges=yes" in unit_text
            and "OnUnitActiveSec=15s" in timer_text
            and "WantedBy=timers.target" in timer_text
            and "Unit=ocelot-daemon-feedback.service" in timer_text
        )
        check("source_unit_and_timer_audit_loopback_readonly_bounded",
              script_ok and unit_ok,
              {"source_ok": script_ok, "unit_ok": unit_ok})

        sources = {name: _sha_file(ROOT / name) for name in HASH_FILES}
        result = {
            "schema": "ocelot.daemon_feedback_readiness.v1",
            "report_version": "20261219",
            "producer": "ocelot-daemon-feedback",
            "producer_version": "1.0.0",
            "generated_at": _now_iso(),
            "frozen_before_trial": True,
            "cutoff_epoch": CUTOFF,
            "production_touched": False,
            "live_services_touched": False,
            "live_state_touched": False,
            "qwen_worker_stop_untouched": True,
            "service_enabled": False,
            "teacher_disconnected": True,
            "sources": sources,
            "checks": checks,
            "checks_passed": sum(1 for c in checks if c["passed"]),
            "checks_total": len(checks),
            "all_checks_pass": all(c["passed"] for c in checks),
            "failures": [c["name"] for c in checks if not c["passed"]],
            "trials": {
                "main": {
                    "baseline_counts": {
                        "concerns": 1, "improvements": 1,
                    },
                    "after_replay_feedback": {
                        "signal_records": len(lines4),
                        "corrections": len(corr_keys),
                        "residuals": len(resid_keys),
                        "independent_outcomes":
                            len(s4["signals"]["independent_outcomes"]),
                        "teacher_requests":
                            s4["model_counts"].get("teacher_requests"),
                        "host_actions":
                            s4["model_counts"].get("host_actions"),
                    },
                },
                "shuffle": {
                    "records_forward": len(fwd),
                    "records_reversed": len(rev),
                    "identical": fwd_sorted == rev_sorted,
                },
                "crash_replay": {
                    "lines_after_failed_commit": len(lines_after_fail),
                    "lines_after_replay": len(lines_after_replay),
                },
            },
            "cost": {
                "wall_seconds": round(time.monotonic() - started, 3),
                "producer_invocations": _COST["producer_invocations"],
                "worker_process_invocations": _COST[
                    "worker_process_invocations"],
                "bridge_invocations": _COST["bridge_invocations"],
                "isolated_states_created": _COST[
                    "isolated_states_created"],
                "qwen_tokens": 0,
                "qwen_teacher_calls": 0,
                "model_calls": 0,
                "external_network_calls": 0,
                "production_paths_written": 0,
                "human_interventions": 0,
            },
            "producer_interfaces": {
                "script": "scripts/ocelot_daemon_feedback.py",
                "service": "deploy/ocelot-daemon-feedback.service",
                "timer": "deploy/ocelot-daemon-feedback.timer",
                "state_schema": "ocelot.daemon_feedback_state.v1",
                "summary_schema": "ocelot.daemon_feedback_summary.v1",
                "signal_schema": "ocelot.local_signal.v1",
                "signal_file": (
                    "~/.local/state/jabberwock-local-qwen/local-signals/"
                    "daemon_feedback.jsonl"),
                "endpoints": [
                    "GET http://127.0.0.1:8788/api/self_concerns",
                    "GET http://127.0.0.1:8788/api/self_improvement",
                ],
                "human_flag_mapping": (
                    "kind=reply_fix & source=human_feedback & unresolved -> "
                    "correction signal with explicit_source="
                    "human_feedback_reply_flag and target_source_id="
                    "chat_turn:<turn_source_digest[:32]> only when "
                    "from_message matches exactly one fresh post-cutoff "
                    "non-agent turn; otherwise unlinked"),
                "non_independent_mapping": (
                    "all replay_verdict/experiment outcome or status and all "
                    "non-human/non-reply_fix concerns -> concern signals "
                    "with explicit provenance, status=reported (not "
                    "resolved), concern_kind=daemon_self_replay/"
                    "daemon_self_experiment/daemon_self_improvement/"
                    "daemon_self_concern; never outcome/validation_case/"
                    "correction"),
                "baseline": (
                    "first complete fetch of both endpoints records a "
                    "durable baseline snapshot with zero emission; "
                    "missing/corrupt/orphan snapshot fails closed"),
            },
            "producer_trust_limits": [
                "The two HTTP endpoints and chat_history.json are daemon-supplied data; the producer authenticates no speaker and cannot prove that a concern labelled source=human_feedback came from a human outside the local daemon.",
                "A local writer who can modify the daemon state or signal directory can forge structured signals; producer provenance is attribution, not cryptographic authentication.",
                "The producer never emits independent outcome signals: self-replay pass/fail and experiment outcomes (including supported/refuted/inconclusive/abstained/failed) are non-independent concern signalling only and cannot confirm a prediction, fulfil a request, retire a residual or authorize adoption.",
                "Unique fresh turn attribution depends on the daemon chat_history snapshot preserving text/reply/heard/ts; renamed, duplicated or modified text yields no attribution (never a guess).",
                "Bounded retention trims oldest signal lines and prunes the producer ledger; the bridge ledger and worker event-key ledger are additional dedup layers, but long-horizon replay after all layers prune may re-append an identical observation.",
                "The producer only reads two loopback endpoints and the local chat history; it issues GET only, refuses redirects and non-loopback URLs, ignores proxies, and does not inspect or modify the daemon graph, worker checkpoints or Qwen.",
                "Local disk/fsync ordering is tested with injected write failure, not hardware power-cut testing.",
            ],
            "deployment_steps": [
                "Review this report (all_checks_pass, source hashes, cost) and the service/timer files; confirm no live state/service change is implied.",
                "Install the new units only: mkdir -p ~/.local/state/ocelot-daemon-feedback (0700) and mkdir -p ~/.config/systemd/user; cp deploy/ocelot-daemon-feedback.service deploy/ocelot-daemon-feedback.timer ~/.config/systemd/user/.",
                "systemctl --user daemon-reload; systemctl --user enable --now ocelot-daemon-feedback.timer; systemctl --user list-timers ocelot-daemon-feedback.timer.",
                "Confirm the existing worker gen2 and bridge timer are running unchanged; keep %S/ocelot-independent-worker/STOP as the fail-closed halt for worker, bridge and producer.",
                "Inspect one bounded manual run or journal: PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_daemon_feedback.py run --state-dir ~/.local/state/ocelot-daemon-feedback --worker-state ~/.local/state/ocelot-independent-worker --daemon-state ~/.local/state/jabberwock-local-qwen --signals-dir ~/.local/state/jabberwock-local-qwen/local-signals --daemon-url http://127.0.0.1:8788 --cutoff 1797627239.",
                "First run must report status ok with baseline_recorded true, zero appended events, and create ~/.local/state/ocelot-daemon-feedback/state.json; no pre-existing 923 concerns / 211 improvement items are emitted.",
                "Watch ~/.local/state/jabberwock-local-qwen/local-signals/daemon_feedback.jsonl (bounded) and journal summaries for counts/errors; never point --worker-state/--signals-dir at test or unrelated paths.",
                "To halt producer writes: touch ~/.local/state/ocelot-independent-worker/STOP (shared fail-closed) or ~/.local/state/ocelot-daemon-feedback/STOP; clear with rm -f after review.",
                "To roll back: systemctl --user disable --now ocelot-daemon-feedback.timer and remove the copied user unit files; the live bridge/worker are unchanged. Optionally archive the signal file and producer state after review.",
            ],
            "verification_commands": [
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_daemon_feedback_experiment.py --output evaluation/reports/ocelot_daemon_feedback_20261219.json",
                "PYTHONPATH=runners/dsl/python:. pytest -q tests/test_ocelot_daemon_feedback.py",
            ],
            "outstanding_limitations": [
                "Synthetic disposable endpoints and worker states only; the live daemon's current 923 concerns and 211 improvement items are not read or written by this trial (only aggregate read-only shape inspection informed the contract).",
                "No live service, systemd unit, worker/bridge code, worker checkpoint or Qwen worker STOP was changed or enabled.",
                "Self-replay/experiment results are deliberately non-independent concern signalling; independent outcomes must still arrive from a separate observed-action producer with explicit target/observed value.",
                "The legacy bridge daemon-URL path remains unchanged as required; when both it and this producer run on the same live concerns, graph-level concern/correction keys keep effects deduplicated but an operator review may choose to stop passing --daemon-url to the bridge later.",
            ],
        }
        result["all_checks_pass"] = all(c["passed"] for c in checks)
        result["checks_passed"] = sum(1 for c in checks if c["passed"])
        result["checks_total"] = len(checks)
        result["failures"] = [c["name"] for c in checks if not c["passed"]]
    finally:
        if created_temp and workdir is None:
            shutil.rmtree(root, ignore_errors=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True,
                                 ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=None)
    args = parser.parse_args(argv)
    result = run(args.output, workdir=args.workdir)
    print(json.dumps({
        "output": str(args.output),
        "all_checks_pass": result["all_checks_pass"],
        "checks_passed": result["checks_passed"],
        "checks_total": result["checks_total"],
        "failures": result["failures"],
        "wall_seconds": result["cost"]["wall_seconds"],
    }, indent=2, sort_keys=True))
    return 0 if result["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
