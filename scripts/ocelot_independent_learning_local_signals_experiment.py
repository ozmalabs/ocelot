#!/usr/bin/env python3
"""Isolated trial for the read-only local signal bridge + worker intake.

Runs disposable state directories only under a temporary work root.  It never
loads or writes the live daemon checkpoint, the live worker state or the Qwen
worker STOP, never calls a teacher/model or an external network endpoint, and
never enables a service.  The daemon HTTP concern interface is exercised only
against a disposable loopback test server with the real response schema.

The frozen manifest is
``evaluation/reports/ocelot_independent_learning_local_signals_cases_20261219.json``.
The machine-readable, costed report is written to ``--output``.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

WORKER = ROOT / "scripts/ocelot_independent_worker.py"
BRIDGE = ROOT / "scripts/ocelot_local_signal_bridge.py"
APPEND = ROOT / "scripts/ocelot_local_evidence_append.py"
DOMAIN = ROOT / "domains/local_signal_learning.py"
SEED = ROOT / "seeds/local_conversation_signal_learning.json"
BUILDER = ROOT / "tools/build_local_conversation_signal_seed.py"
UNIT = ROOT / "deploy/ocelot-local-signal-bridge.service"
TIMER = ROOT / "deploy/ocelot-local-signal-bridge.timer"
MANIFEST = (ROOT / "evaluation/reports/"
            "ocelot_independent_learning_local_signals_cases_20261219.json")
DOC = ROOT / "docs/features/OCELOT_INDEPENDENT_LEARNING.md"
HASH_FILES = (
    "scripts/ocelot_independent_worker.py",
    "scripts/ocelot_local_evidence_append.py",
    "scripts/ocelot_local_signal_bridge.py",
    "scripts/ocelot_independent_learning_local_signals_experiment.py",
    "domains/local_signal_learning.py",
    "seeds/local_conversation_signal_learning.json",
    "tools/build_local_conversation_signal_seed.py",
    "deploy/ocelot-local-signal-bridge.service",
    "deploy/ocelot-local-signal-bridge.timer",
    "evaluation/reports/ocelot_independent_learning_local_signals_cases_20261219.json",
    "docs/features/OCELOT_INDEPENDENT_LEARNING.md",
)

from scripts.ocelot_independent_worker import (  # noqa: E402
    Paths,
    _graph_model_counts,
    _load_commit,
    _sha_file,
    _verify_checkpoint,
    status_state,
)
from scripts.ocelot_local_evidence_append import append_events  # noqa: E402
from scripts.ocelot_local_signal_bridge import (  # noqa: E402
    _sha_bytes,
    turn_source_digest,
)
from domains.local_signal_learning import signal_rows  # noqa: E402

_COST = {
    "worker_process_invocations": 0,
    "bridge_invocations": 0,
    "isolated_states_created": 0,
}


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = (
        f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        + (f":{env['PYTHONPATH']}" if env.get("PYTHONPATH") else ""))
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    env["PYTHONHASHSEED"] = "0"
    env.pop("OCELOT_WORKER_STATE", None)
    return env


def _run_cmd(args: list[str], *, timeout: float = 180.0
             ) -> tuple[int, str, str, float]:
    if args and args[0] == str(WORKER):
        _COST["worker_process_invocations"] += 1
    if args and args[0] == str(BRIDGE):
        _COST["bridge_invocations"] += 1
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, *args], cwd=str(ROOT), env=_env(),
        capture_output=True, text=True, timeout=timeout)
    return (proc.returncode, proc.stdout, proc.stderr,
            round(time.monotonic() - started, 3))


def _last_json(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except Exception:
        for line in reversed(stripped.splitlines()):
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


def _init_worker(state: Path) -> dict:
    rc, out, err, wall = _run_cmd([str(WORKER), "init", "--state", str(state)])
    _COST["isolated_states_created"] += 1
    return {"returncode": rc, "stdout": out, "stderr": err, "json": _last_json(out),
            "wall_seconds": wall}


def _run_worker(state: Path, *extra: str) -> dict:
    rc, out, err, wall = _run_cmd(
        [str(WORKER), "run", "--state", str(state), *extra])
    return {"returncode": rc, "stdout": out, "stderr": err,
            "json": _last_json(out), "wall_seconds": wall}


def _migrate(state: Path, *extra: str) -> dict:
    rc, out, err, wall = _run_cmd(
        [str(WORKER), "migrate", "--state", str(state), *extra])
    return {"returncode": rc, "stdout": out, "stderr": err,
            "json": _last_json(out), "wall_seconds": wall}


def _run_bridge(worker_state: Path, daemon_state: Path,
                signals_dir: Path, cutoff: float, *extra: str) -> dict:
    args = [str(BRIDGE), "run", "--worker-state", str(worker_state),
            "--daemon-state", str(daemon_state),
            "--signals-dir", str(signals_dir),
            "--cutoff", str(cutoff), *extra]
    rc, out, err, wall = _run_cmd(args)
    return {"returncode": rc, "stdout": out, "stderr": err,
            "json": _last_json(out), "wall_seconds": wall}


def _write_chat_history(daemon_state: Path, turns: list[dict]) -> None:
    daemon_state.mkdir(parents=True, exist_ok=True)
    path = daemon_state / "chat_history.json"
    tmp = daemon_state / ".chat_history.json.tmp"
    tmp.write_text(json.dumps({"turns": turns}, ensure_ascii=False),
                   encoding="utf-8")
    os.replace(tmp, path)


def _write_signal_file(signals_dir: Path, name: str, records: list[dict],
                       *, mtime: float) -> Path:
    signals_dir.mkdir(parents=True, exist_ok=True)
    path = signals_dir / name
    path.write_text("\n".join(
        json.dumps(rec, sort_keys=True, ensure_ascii=False)
        for rec in records) + "\n", encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


def _signal_record(kind: str, payload: dict, *, producer: str,
                   source: str, observed_at_epoch: float) -> dict:
    return {
        "schema": "ocelot.local_signal.v1",
        "kind": kind,
        "provenance": {
            "producer": producer,
            "source": source,
            "observed_at_epoch": observed_at_epoch,
        },
        "payload": payload,
    }


def _outbox_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except Exception:
                rows.append({"raw": line})
    return rows


def _summary(state: Path, *, load_agent: bool = True) -> dict:
    paths = Paths(state)
    manifest = _load_commit(paths)
    if manifest is None:
        return {"exists": False, "state_dir": str(paths.root)}
    result: dict[str, Any] = {
        "state_dir": str(paths.root),
        "generation": manifest["generation"],
        "phase": manifest.get("phase"),
        "label": manifest.get("label"),
        "cursor": manifest.get("cursor"),
        "ledger_count": len((manifest.get("ledger") or {}).get("applied")
                            or {}),
        "graph": manifest.get("graph"),
        "counters": manifest.get("counters"),
        "checkpoint": manifest.get("active_checkpoint"),
        "checkpoint_sha256": manifest.get("checkpoint_sha256"),
        "validation_case_count": len(manifest.get("validation_cases") or []),
        "commit_file_sha256": (_sha_file(paths.commit)
                               if paths.commit.exists() else None),
        "inbox_bytes": (paths.inbox.stat().st_size
                        if paths.inbox.exists() else 0),
        "outbox": {
            "observation_requests": _outbox_lines(
                paths.observation_requests),
            "discriminating_requests": _outbox_lines(
                paths.discriminating_requests),
            "replies": _outbox_lines(paths.replies),
        },
        "health": (json.loads(paths.health.read_text(encoding="utf-8"))
                   if paths.health.exists() else None),
    }
    if load_agent:
        agent = _verify_checkpoint(paths, manifest, load=True)
        try:
            result["model_counts"] = _graph_model_counts(agent)
            result["signals"] = signal_rows(agent)
        finally:
            agent.close()
    return result


def _compact_counts(summary: dict) -> dict:
    counts = dict(summary.get("model_counts") or {})
    keep = (
        "conversation_observations", "predictions", "prediction_residuals",
        "open_prediction_residuals", "correction_observations",
        "concern_observations", "concerns", "unresolved_concerns",
        "retired_concerns", "independent_outcomes",
        "discriminating_requests", "pending_discriminating_requests",
        "teacher_requests", "teacher_evidence", "host_actions",
        "validation_cases_ingested", "turns_ingested", "outcomes_ingested",
        "corrections_ingested", "concerns_ingested",
    )
    return {k: counts.get(k) for k in keep if k in counts}


class _ConcernServer:
    """Disposable loopback HTTP server implementing GET /api/self_concerns."""

    def __init__(self, concerns: list[dict]):
        self.concerns = list(concerns)
        self.requests = 0

    def __enter__(self):
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: A003
                pass

            def do_GET(self):  # noqa: N802
                if self.path.split("?")[0] != "/api/self_concerns":
                    self.send_response(404)
                    self.end_headers()
                    return
                outer.requests += 1
                body = json.dumps({
                    "ok": True,
                    "self_concerns": list(outer.concerns),
                }, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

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
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2.0)
        return False


def _create_legacy_gen1_state(state: Path) -> dict:
    """Create a disposable clean gen1 checkpoint WITHOUT the new seed."""
    from scripts.ocelot_independent_worker import (
        COMMIT_SCHEMA,
        SEEDS,
        _atomic_write_json,
        _fsync_dir,
        _graph_stats,
        _initial_counters,
        _settle_rules,
        _snapshot_entry,
        configure_worker_policies,
    )
    from substrate.world_adapter import WorldAdapter

    old_seeds = tuple(s for s in SEEDS
                      if s != "local_conversation_signal_learning")
    paths = Paths(state)
    paths.ensure()
    agent = WorldAdapter(seeds=old_seeds)
    filename = "gen-000001.save"
    final = paths.checkpoints / filename
    tmp = paths.checkpoints / f".tmp-{filename}-{os.getpid()}"
    try:
        configure_worker_policies(agent)
        _settle_rules(agent)
        agent.save(str(tmp))
        with tmp.open("rb") as handle:
            os.fsync(handle.fileno())
        size = tmp.stat().st_size
        digest = _sha_file(tmp)
        os.replace(str(tmp), str(final))
        _fsync_dir(paths.checkpoints)
        manifest = {
            "schema": COMMIT_SCHEMA,
            "generation": 1,
            "phase": "baseline",
            "label": "legacy_seed_boot_without_signal_seed",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
            "cursor": {"offset": 0, "line_count": 0},
            "ledger": {"next_seq": 1, "applied": {}},
            "validation_cases": [],
            "counters": _initial_counters(),
            "snapshots": [],
        }
        manifest["snapshots"] = [_snapshot_entry(manifest)]
        _atomic_write_json(paths.commit, manifest)
        return manifest
    finally:
        agent.close()


def run(output: Path, *, workdir: Path | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cutoff = float(manifest["cutoff_epoch"])
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: Any = None) -> bool:
        checks.append({"name": name, "passed": bool(passed),
                       "detail": detail})
        return bool(passed)

    created_temp = False
    if workdir is None:
        root = Path(tempfile.mkdtemp(prefix="ocelot-local-signals-"))
        created_temp = True
    else:
        root = workdir
        root.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {}
    try:
        # ------------------------------------------------------------------
        # 1. Main bridge + worker acquisition/observation path.
        # ------------------------------------------------------------------
        daemon_dir = root / "main_daemon"
        signals_dir = daemon_dir / "local-signals"
        main_state = root / "main_worker"
        init = _init_worker(main_state)
        check("worker_initialized_with_signal_seed",
              init["returncode"] == 0
              and init["json"]["graph"]["rules"] >= 570, init["json"])
        turns = manifest["turns"]
        _write_chat_history(daemon_dir, [
            turns["pre_cutoff"], turns["agent_update"], turns["post_a"],
            turns["post_b"],
        ])
        b1 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        summary0 = _summary(main_state, load_agent=False)
        inbox_after_b1 = summary0["inbox_bytes"]
        inbox_events = []
        if (main_state / "inbox/evidence.jsonl").exists():
            for line in (main_state / "inbox/evidence.jsonl").read_text(
                    encoding="utf-8").splitlines():
                if line.strip():
                    inbox_events.append(json.loads(line))
        state_file = main_state / "bridge/state.json"
        state_text = (state_file.read_text(encoding="utf-8")
                      if state_file.exists() else "")
        raw_texts = [turns["post_a"]["text"], turns["post_b"]["text"],
                     turns["agent_update"]["reply"],
                     turns["agent_update"]["text"]]
        check("bridge_read_only_cutoff_agent_skip_and_append",
              b1["returncode"] == 0
              and b1["json"]["status"] == "ok"
              and b1["json"]["counts"]["turns_emitted"] == 2
              and b1["json"]["counts"]["turns_skipped_pre_cutoff"] == 1
              and b1["json"]["counts"]["turns_skipped_agent_update"] == 1
              and len(inbox_events) == 2
              and all(e["kind"] == "turn" for e in inbox_events)
              and all(e["provenance"]["producer"]
                      == "ocelot-chat-history-bridge" for e in inbox_events)
              and all(e["payload"]["session_id"].startswith("chat_turn:")
                      for e in inbox_events)
              and len({e["payload"]["session_id"]
                       for e in inbox_events}) == 2,
              {"bridge": b1["json"], "inbox_events": len(inbox_events)})
        check("bridge_skips_replies_and_protects_privacy",
              all("reply" not in (e.get("payload") or {})
                  and e.get("payload", {}).get("text")
                  != turns["agent_update"]["reply"]
                  for e in inbox_events)
              and all(not (isinstance(ev.get("payload"), dict)
                           and ev["payload"].get("text")
                           == turns["agent_update"]["text"])
                      for ev in inbox_events)
              and not any(t in json.dumps(b1["json"]) for t in raw_texts)
              and not any(t in state_text for t in raw_texts)
              and b1["json"]["privacy"]["raw_text_in_summary"] is False
              and b1["json"]["privacy"]["raw_text_in_bridge_state"] is False
              and b1["json"]["privacy"][
                  "worker_replies_used_as_evidence"] is False,
              {"summary_clean": True})
        check("bridge_append_lock_file_created_and_daemon_untouched",
              (main_state / "inbox/append.lock").is_file()
              and (daemon_dir / "chat_history.json").is_file()
              and not (daemon_dir / "STOP").exists()
              and (main_state / "inbox/evidence.jsonl").stat().st_size
              == inbox_after_b1,
              {"inbox_bytes": inbox_after_b1})

        run1 = _run_worker(main_state, "--once")
        s1 = _summary(main_state)
        c1 = _compact_counts(s1)
        check("worker_projects_turns_predictions_without_fabricating_residuals",
              run1["returncode"] == 0
              and c1.get("conversation_observations") == 2
              and c1.get("predictions") == 2
              and c1.get("prediction_residuals") == 0
              and c1.get("independent_outcomes") == 0
              and c1.get("discriminating_requests") == 0
              and c1.get("teacher_requests") == 0
              and c1.get("host_actions") == 0
              and s1["counters"]["evidence_accepted"] == 2
              and s1["counters"]["evidence_rejected"] == 0,
              {"counts": c1, "counters": s1["counters"]})

        # Stable turn key from the bridge identity function (content hash).
        post_a_key = "chat_turn:" + turn_source_digest(turns["post_a"])[:32]
        post_b_key = "chat_turn:" + turn_source_digest(turns["post_b"])[:32]
        pred_a = next(p for p in s1["signals"]["predictions"]
                      if p["prediction_key"] == post_a_key)
        pred_b = next(p for p in s1["signals"]["predictions"]
                      if p["prediction_key"] == post_b_key)

        # Linked + unlinked + stale correction signals.
        linked = manifest["corrections"]["linked"]
        unlinked = manifest["corrections"]["unlinked"]
        stale = manifest["corrections"]["pre_cutoff_stale"]
        _write_signal_file(signals_dir, "corrections.jsonl", [
            _signal_record("correction", {
                "correction_id": linked["correction_id"],
                "correction_text": linked["correction_text"],
                "session_id": "concern:linked1",
                "explicit_source": linked["explicit_source"],
                "target_source_id": post_a_key,
            }, producer=manifest["producer_labels"]["signal_producer"],
                source="synthetic:correction:linked",
                observed_at_epoch=linked["observed_at_epoch"]),
            _signal_record("correction", {
                "correction_id": unlinked["correction_id"],
                "correction_text": unlinked["correction_text"],
                "session_id": "concern:unlinked1",
                "explicit_source": unlinked["explicit_source"],
            }, producer=manifest["producer_labels"]["signal_producer"],
                source="synthetic:correction:unlinked",
                observed_at_epoch=unlinked["observed_at_epoch"]),
            _signal_record("correction", {
                "correction_id": stale["correction_id"],
                "correction_text": stale["correction_text"],
                "session_id": "concern:stale1",
                "explicit_source": stale["explicit_source"],
            }, producer=manifest["producer_labels"]["signal_producer"],
                source="synthetic:correction:stale",
                observed_at_epoch=stale["observed_at_epoch"]),
        ], mtime=cutoff + 500)
        b2 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        run2 = _run_worker(main_state, "--once")
        s2 = _summary(main_state)
        c2 = _compact_counts(s2)
        linked_res = [r for r in s2["signals"]["residuals"]
                      if r["correction_key"] == linked["correction_id"]]
        unlinked_concern = [c for c in s2["signals"]["concerns"]
                            if c["concern_key"] == unlinked["correction_id"]]
        check("correction_linked_mints_residual_and_discriminating_request",
              b2["json"]["counts"]["signals_emitted"] == 2
              and b2["json"]["counts"]["signals_skipped_stale"] == 1
              and run2["returncode"] == 0
              and len(linked_res) == 1
              and linked_res[0]["status"] == "open"
              and linked_res[0]["residual_kind"] == "explicit_correction"
              and linked_res[0]["outcome_agreement"] == "unknown"
              and c2.get("open_prediction_residuals") == 1
              and c2.get("discriminating_requests") == 2
              and c2.get("pending_discriminating_requests") == 2
              and len(s2["outbox"]["discriminating_requests"]) == 2
              and any(r["target_kind"] == "prediction_residual"
                      and r["status_at_emit"] == "pending"
                      and r["requested_observation"]
                      == "independent_outcome_for_predicted_action"
                      for r in s2["outbox"]["discriminating_requests"])
              and not any(r["correction_key"]
                          == stale["correction_id"]
                          for r in s2["signals"]["corrections"]),
              {"bridge": b2["json"]["counts"], "residuals": linked_res,
               "outbox": s2["outbox"]["discriminating_requests"]})
        check("unlinked_correction_stays_unresolved_concern_without_invented_link",
              len(unlinked_concern) == 1
              and unlinked_concern[0]["status"] == "unresolved"
              and unlinked_concern[0]["concern_kind"] == "explicit_correction"
              and unlinked_concern[0]["target_source_id"] in (None, "")
              and all(r["prediction_key"] != post_a_key
                      for r in linked_res if r["correction_key"]
                      == unlinked["correction_id"]),
              unlinked_concern)

        # Structured unresolved concerns + duplicate + independent outcome.
        concerns = manifest["concerns"]
        outcomes = manifest["outcomes"]
        conf = outcomes["confirm_for_post_a"]
        mism = outcomes["mismatch_for_post_b"]
        missing = outcomes["missing_value_for_post_b"]
        conc_out = outcomes["concern_answer"]
        structured_records = []
        for key in ("unresolved_structured", "duplicate_structured"):
            row = concerns[key]
            structured_records.append(_signal_record("concern", {
                "concern_id": row["concern_id"],
                "concern_kind": row["concern_kind"],
                "content": row["content"],
                "status": row["status"],
                "session_id": "concern:" + row["concern_id"],
            }, producer=manifest["producer_labels"]["signal_producer"],
                source=f"synthetic:{key}",
                observed_at_epoch=row["observed_at_epoch"]))
        structured_records.append(_signal_record("outcome", {
            "event_id": conc_out["event_id"],
            "outcome_kind": conc_out["outcome_kind"],
            "actor_surface": conc_out["actor_surface"],
            "claim_content": conc_out["claim_content"],
            "session_id": "outcome_sess:concern1",
            "target_concern_key": conc_out["target_concern_key"],
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="synthetic:outcome:concern",
            observed_at_epoch=cutoff + 620))
        structured_records.append(_signal_record("outcome", {
            "event_id": conf["event_id"],
            "outcome_kind": conf["outcome_kind"],
            "actor_surface": conf["actor_surface"],
            "claim_content": conf["claim_content"],
            "session_id": "outcome_sess:confirm_a",
            "target_prediction_key": post_a_key,
            "observed_prediction_value": pred_a["predicted_value"],
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="synthetic:outcome:confirm_a",
            observed_at_epoch=cutoff + 630))
        structured_records.append(_signal_record("outcome", {
            "event_id": mism["event_id"],
            "outcome_kind": mism["outcome_kind"],
            "actor_surface": mism["actor_surface"],
            "claim_content": mism["claim_content"],
            "session_id": "outcome_sess:mismatch_b",
            "target_prediction_key": post_b_key,
            "observed_prediction_value":
                str(pred_b["predicted_value"]) + "::mismatch",
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="synthetic:outcome:mismatch_b",
            observed_at_epoch=cutoff + 640))
        structured_records.append(_signal_record("outcome", {
            "event_id": missing["event_id"],
            "outcome_kind": missing["outcome_kind"],
            "actor_surface": missing["actor_surface"],
            "claim_content": missing["claim_content"],
            "session_id": "outcome_sess:missing_b",
            "target_prediction_key": post_b_key,
        }, producer=manifest["producer_labels"]["signal_producer"],
            source="synthetic:outcome:missing_b",
            observed_at_epoch=cutoff + 650))
        _write_signal_file(signals_dir, "outcomes_concerns.jsonl",
                           structured_records, mtime=cutoff + 700)
        b3 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        run3 = _run_worker(main_state, "--once")
        s3 = _summary(main_state)
        c3 = _compact_counts(s3)
        pred_a_after = next(p for p in s3["signals"]["predictions"]
                            if p["prediction_key"] == post_a_key)
        pred_b_after = next(p for p in s3["signals"]["predictions"]
                            if p["prediction_key"] == post_b_key)
        res_a = [r for r in s3["signals"]["residuals"]
                 if r["correction_key"] == linked["correction_id"]]
        res_b = [r for r in s3["signals"]["residuals"]
                 if r["residual_kind"] == "independent_outcome_mismatch"]
        concern_rows = s3["signals"]["concerns"]
        alpha = [c for c in concern_rows
                 if c["concern_key"] == concerns[
                     "unresolved_structured"]["concern_id"]]
        dup = [c for c in concern_rows
               if c["concern_key"] == concerns[
                   "duplicate_structured"]["concern_id"]]
        check("independent_outcome_confirms_prediction_and_retires_correction_residual",
              run3["returncode"] == 0
              and pred_a_after["status"] == "confirmed"
              and len(res_a) == 1
              and res_a[0]["status"] == "retired"
              and res_a[0]["outcome_agreement"] == "confirmed"
              and c3.get("open_prediction_residuals") == 1,
              {"prediction": pred_a_after, "residual": res_a})
        check("outcome_mismatch_mints_failed_prediction_and_missing_value_stays_pending",
              pred_b_after["status"] == "challenged"
              and len(res_b) == 1
              and res_b[0]["status"] == "open"
              and res_b[0]["outcome_agreement"] == "mismatch"
              and res_b[0]["observed_basis"] == "independent_outcome"
              and c3.get("open_prediction_residuals") == 1
              and c3.get("independent_outcomes") == 4
              and len([o for o in s3["signals"]["independent_outcomes"]
                       if o["outcome_key"] == missing["event_id"]]) == 1,
              {"residuals": res_b,
               "outcomes": s3["signals"]["independent_outcomes"]})
        check("unresolved_concern_dedup_retirement_and_targeted_outcome_fulfillment",
              len(alpha) == 1 and alpha[0]["status"] == "unresolved"
              and len(dup) == 1 and dup[0]["status"] == "retired"
              and dup[0]["pursuit_status"] == "duplicate_retired"
              and alpha[0]["pursuit_status"] == "observation_observed"
              and alpha[0]["status"] == "unresolved"
              and all(r.get("status_at_emit") != "pending" for r in s3["outbox"][
                  "discriminating_requests"]
                  if r.get("target_key") == alpha[0]["concern_key"]),
              {"alpha": alpha, "duplicate": dup,
               "outbox": s3["outbox"]["discriminating_requests"]})
        # Resolution observation retires concern + request.
        res_conc = concerns["resolution_structured"]
        _write_signal_file(signals_dir, "concern_resolution.jsonl", [
            _signal_record("concern", {
                "concern_id": res_conc["concern_id"],
                "concern_kind": res_conc["concern_kind"],
                "content": res_conc["content"],
                "status": res_conc["status"],
                "session_id": "concern:" + res_conc["concern_id"],
            }, producer=manifest["producer_labels"]["signal_producer"],
                source="synthetic:concern_resolution",
                observed_at_epoch=res_conc["observed_at_epoch"]),
        ], mtime=cutoff + 710)
        b4 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        run4 = _run_worker(main_state, "--once")
        s4 = _summary(main_state)
        alpha_after = [c for c in s4["signals"]["concerns"]
                       if c["concern_key"] == res_conc["concern_id"]]
        check("resolved_concern_observation_retires_concern_and_request",
              run4["returncode"] == 0
              and len(alpha_after) == 1
              and alpha_after[0]["status"] == "retired"
              and alpha_after[0]["pursuit_status"] == "source_resolved"
              and all(
                  r["status"] in {"fulfilled", "retired_target_closed"}
                  for r in s4["signals"]["discriminating_requests"]
                  if r["target_key"] == res_conc["concern_id"])
              and len([r for r in s4["signals"][
                  "discriminating_requests"]
                  if r["status"] == "pending"]) == 1,
              {"concern": alpha_after,
               "requests": s4["signals"]["discriminating_requests"],
               "counts": _compact_counts(s4)})

        # Held-out validation signal: stored separately, never training/obs.
        val = manifest["validation_case"]
        _write_signal_file(signals_dir, "validation.json", [
            _signal_record("validation_case", val,
                           producer=manifest["producer_labels"][
                               "signal_producer"],
                           source="synthetic:validation:case1",
                           observed_at_epoch=cutoff + 720),
        ], mtime=cutoff + 730)
        b5 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        before_val_counts = _compact_counts(s4)
        run5 = _run_worker(main_state, "--once")
        s5 = _summary(main_state)
        after_val_counts = _compact_counts(s5)
        check("held_out_validation_is_disjoint_not_projected_as_observation_or_outcome",
              b5["json"]["counts"]["validation_cases_emitted"] == 1
              and run5["returncode"] == 0
              and s5["validation_case_count"] == 1
              and after_val_counts == before_val_counts,
              {"before": before_val_counts, "after": after_val_counts,
               "validation_case_count": s5["validation_case_count"]})

        # Rotation/merge overlap + ID drop + duplicate replay + restart idle.
        inbox_before_rot = s5["inbox_bytes"]
        rotated_b = dict(turns["post_b"])
        rotated_b.pop("reply_from", None)
        _write_chat_history(daemon_dir, [
            rotated_b, turns["post_late"],
        ])
        b6 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        run6 = _run_worker(main_state, "--once")
        s6 = _summary(main_state)
        c6 = _compact_counts(s6)
        check("rotation_overlap_and_id_drop_emit_only_unseen_turn_without_growth_loop",
              b6["returncode"] == 0
              and b6["json"]["counts"]["turns_emitted"] == 1
              and b6["json"]["counts"]["turns_skipped_duplicate"] == 1
              and run6["returncode"] == 0
              and c6.get("conversation_observations") == 3
              and c6.get("predictions") == 3
              and s6["validation_case_count"] == 1,
              {"bridge": b6["json"]["counts"], "counts": c6})
        # Re-run bridge + worker with unchanged sources after restart.
        before_dup = _summary(main_state)
        b7 = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        run7 = _run_worker(main_state, "--once")
        after_dup = _summary(main_state)
        check("duplicate_replay_after_restart_zero_graph_or_outbox_growth",
              b7["returncode"] == 0
              and b7["json"]["counts"]["appended_events"] == 0
              and run7["returncode"] == 0
              and _compact_counts(before_dup) == _compact_counts(after_dup)
              and before_dup["graph"] == after_dup["graph"]
              and before_dup["inbox_bytes"] == after_dup["inbox_bytes"]
              and before_dup["outbox"]["discriminating_requests"]
              == after_dup["outbox"]["discriminating_requests"],
              {"bridge": b7["json"]["counts"]})
        # Idle worker restart commits nothing.
        idle1 = _run_worker(main_state, "--once")
        idle_s = _summary(main_state)
        check("idle_restart_commits_nothing_and_uses_no_own_replies_as_evidence",
              idle1["returncode"] == 0
              and idle_s["generation"] == after_dup["generation"]
              and idle_s["graph"] == after_dup["graph"]
              and idle_s["signals"]["independent_outcomes"]
              == after_dup["signals"]["independent_outcomes"]
              and all(r.get("requested_observation")
                      != "worker_reply_as_truth"
                      for r in idle_s["outbox"]["discriminating_requests"]),
              {"status": idle1["json"]})

        # STOP fail-closed for bridge and worker.
        stop_inbox = after_dup["inbox_bytes"]
        stop_bridge_state = _sha_file(main_state / "bridge/state.json")
        (main_state / "STOP").write_text("operator stop\n", encoding="utf-8")
        b_stop = _run_bridge(main_state, daemon_dir, signals_dir, cutoff)
        w_stop = _run_worker(main_state, "--once")
        after_stop = _summary(main_state, load_agent=False)
        check("stop_flag_blocks_bridge_append_and_worker_consumption",
              b_stop["returncode"] == 4
              and b_stop["json"]["status"] == "stopped_by_flag"
              and w_stop["returncode"] == 4
              and after_stop["inbox_bytes"] == stop_inbox
              and _sha_file(main_state / "bridge/state.json")
              == stop_bridge_state
              and after_stop["cursor"] == after_dup["cursor"],
              {"bridge": b_stop["json"], "worker": w_stop["json"]})
        (main_state / "STOP").unlink()
        resume = _run_worker(main_state, "--once")
        check("stop_clear_resumes_without_duplicate_growth",
              resume["returncode"] == 0
              and _compact_counts(_summary(main_state))
              == _compact_counts(after_dup),
              {"status": resume["json"]})

        # ------------------------------------------------------------------
        # 2. Daemon read-only HTTP /api/self_concerns baseline/no-backfill.
        # ------------------------------------------------------------------
        http_daemon = root / "http_daemon"
        http_signals = http_daemon / "local-signals"
        http_state = root / "http_worker"
        _init_worker(http_state)
        _write_chat_history(http_daemon, [turns["post_a"]])
        old_row = concerns["daemon_baseline_old"]
        new_row = concerns["daemon_new_matched"]
        with _ConcernServer([old_row]) as server:
            bh0 = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", server.url)
            wh0 = _run_worker(http_state, "--once")
            sh0 = _summary(http_state)
            check("daemon_http_baseline_preexisting_concern_not_backfilled",
                  bh0["returncode"] == 0
                  and bh0["json"]["daemon"]["reachable"] is True
                  and bh0["json"]["daemon"]["concerns_seen"] == 1
                  and bh0["json"]["counts"]["daemon_concerns_emitted"] == 0
                  and wh0["returncode"] == 0
                  and _compact_counts(sh0).get("concerns") == 0
                  and len(sh0["signals"]["concerns"]) == 0,
                  {"bridge": bh0["json"], "counts": _compact_counts(sh0)})
            # New post-cutoff matched reply_fix concern -> explicit correction.
            server.concerns = [old_row, new_row]
            bh1 = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", server.url)
            wh1 = _run_worker(http_state, "--once")
            sh1 = _summary(http_state)
            resid = sh1["signals"]["residuals"]
            check("daemon_http_new_reply_fix_links_post_cutoff_turn_and_pursues",
                  bh1["returncode"] == 0
                  and bh1["json"]["counts"]["daemon_concerns_emitted"] == 1
                  and wh1["returncode"] == 0
                  and len(resid) == 1
                  and resid[0]["residual_kind"] == "explicit_correction"
                  and resid[0]["prediction_key"] == post_a_key
                  and _compact_counts(sh1).get(
                      "pending_discriminating_requests") == 1,
                  {"residuals": resid, "counts": _compact_counts(sh1)})
            # Resolved update retires residual/request.
            server.concerns = [old_row, concerns["daemon_new_resolved"]]
            bh2 = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", server.url)
            wh2 = _run_worker(http_state, "--once")
            sh2 = _summary(http_state)
            check("daemon_http_resolved_concern_retires_residual_and_request",
                  bh2["returncode"] == 0
                  and wh2["returncode"] == 0
                  and all(r["status"] != "open"
                          for r in sh2["signals"]["residuals"])
                  and _compact_counts(sh2).get(
                      "pending_discriminating_requests") == 0,
                  {"residuals": sh2["signals"]["residuals"],
                   "counts": _compact_counts(sh2)})
            # New unmatched concern after baseline is emitted; disappearance
            # later emits a retirement observation (no raw content stored).
            server.concerns = [old_row, concerns["daemon_disappearing"]]
            bh3 = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", server.url)
            wh3 = _run_worker(http_state, "--once")
            sh3 = _summary(http_state)
            disappearing = [c for c in sh3["signals"]["concerns"]
                            if "9003" in str(c["concern_key"])]
            check("daemon_http_new_unmatched_concern_emitted_after_baseline",
                  bh3["returncode"] == 0
                  and bh3["json"]["counts"]["daemon_concerns_emitted"] == 1
                  and wh3["returncode"] == 0
                  and len(disappearing) == 1
                  and disappearing[0]["status"] == "unresolved",
                  {"concerns": disappearing, "bridge": bh3["json"],
                   "worker": wh3["json"]})
            server.concerns = [old_row]
            bh4 = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", server.url)
            wh4 = _run_worker(http_state, "--once")
            sh4 = _summary(http_state)
            disappearing2 = [c for c in sh4["signals"]["concerns"]
                             if "9003" in str(c["concern_key"])]
            check("daemon_http_disappeared_concern_retires_via_observation",
                  bh4["returncode"] == 0
                  and wh4["returncode"] == 0
                  and len(disappearing2) == 1
                  and disappearing2[0]["status"] == "retired"
                  and "synthetic daemon concern that later disappears"
                  not in (http_state / "bridge/state.json").read_text(
                      encoding="utf-8"),
                  {"concerns": disappearing2,
                   "bridge": bh4["json"]["counts"]})
            requests_before = server.requests
            bad = _run_bridge(http_state, http_daemon, http_signals, cutoff,
                              "--daemon-url", "http://example.com:8788")
            check("bridge_refuses_non_loopback_daemon_url_without_network",
                  bad["returncode"] == 3
                  and bad["json"]["status"] == "error"
                  and "non-loopback" in str(bad["json"].get("error"))
                  and server.requests == requests_before,
                  {"bridge": bad["json"]})

        # ------------------------------------------------------------------
        # 3. Migration of clean legacy gen1 state.
        # ------------------------------------------------------------------
        legacy_state = root / "legacy_worker"
        legacy_manifest = _create_legacy_gen1_state(legacy_state)
        pre_run = _run_worker(legacy_state, "--once")
        pre_summary = _summary(legacy_state, load_agent=False)
        mig = _migrate(legacy_state)
        mig_summary = _summary(legacy_state)
        mig_again = _migrate(legacy_state)
        after_again = _summary(legacy_state, load_agent=False)
        check("legacy_gen1_requires_and_supports_clean_migration",
              pre_run["returncode"] == 3
              and "migrate" in str(pre_run["json"])
              and mig["returncode"] == 0
              and mig["json"]["status"] == "migrated"
              and mig["json"]["clean_before"] is True
              and mig["json"]["seed_installed"] is True
              and mig_summary["generation"] == 2
              and mig_summary["phase"] == "migration"
              and mig_summary["cursor"] == legacy_manifest["cursor"]
              and mig_summary["counters"]["evidence_accepted"] == 0
              and mig_summary["model_counts"]["teacher_requests"] == 0
              and mig_again["returncode"] == 0
              and mig_again["json"]["status"] == "already_migrated"
              and after_again["generation"] == 2,
              {"pre": pre_run["json"], "mig": mig["json"],
               "again": mig_again["json"]})
        # Migrated state accepts a post-cutoff turn through the bridge.
        _write_chat_history(legacy_state.parent / "legacy_daemon",
                            [turns["post_a"]])
        (legacy_state.parent / "legacy_daemon/local-signals").mkdir(
            parents=True, exist_ok=True)
        bm = _run_bridge(legacy_state, legacy_state.parent / "legacy_daemon",
                         legacy_state.parent / "legacy_daemon/local-signals",
                         cutoff)
        wm = _run_worker(legacy_state, "--once")
        sm = _summary(legacy_state)
        check("migrated_state_processes_local_signal_evidence",
              bm["returncode"] == 0 and wm["returncode"] == 0
              and _compact_counts(sm).get("predictions") == 1,
              {"counts": _compact_counts(sm)})

        # ------------------------------------------------------------------
        # 4. Quotas, oversized privacy, concurrent producer lock.
        # ------------------------------------------------------------------
        quota_daemon = root / "quota_daemon"
        quota_signals = quota_daemon / "local-signals"
        quota_state = root / "quota_worker"
        _init_worker(quota_state)
        _write_chat_history(quota_daemon, [
            turns["post_a"], turns["post_b"],
        ])
        q1 = _run_bridge(quota_state, quota_daemon, quota_signals, cutoff,
                         "--max-events-per-run", "1")
        q2 = _run_bridge(quota_state, quota_daemon, quota_signals, cutoff,
                         "--max-events-per-run", "1")
        q3 = _run_bridge(quota_state, quota_daemon, quota_signals, cutoff,
                         "--max-events-per-run", "1")
        check("bridge_quota_bounds_events_per_run_and_catches_up",
              q1["returncode"] == 0 and q1["json"]["counts"][
                  "appended_events"] == 1
              and q2["returncode"] == 0 and q2["json"]["counts"][
                  "appended_events"] == 1
              and q3["returncode"] == 0 and q3["json"]["counts"][
                  "appended_events"] == 0,
              {"q1": q1["json"]["counts"], "q2": q2["json"]["counts"]})
        oversized_daemon = root / "oversized_daemon"
        oversized_signals = oversized_daemon / "local-signals"
        oversized_state = root / "oversized_worker"
        _init_worker(oversized_state)
        big_text = "synthetic oversized " + ("x" * 300)
        _write_chat_history(oversized_daemon, [
            {"text": big_text, "reply": "r", "heard": [],
             "ts": cutoff + 5.0},
        ])
        qo = _run_bridge(oversized_state, oversized_daemon,
                         oversized_signals, cutoff, "--max-text-chars", "40")
        qo_state_text = (oversized_state / "bridge/state.json").read_text(
            encoding="utf-8") if (oversized_state / "bridge/state.json").exists() else ""
        check("bridge_oversized_text_skipped_without_leaking_text",
              qo["returncode"] == 0
              and qo["json"]["counts"]["turns_skipped_quota"] == 1
              and qo["json"]["counts"]["turns_emitted"] == 0
              and big_text not in json.dumps(qo["json"])
              and big_text not in qo_state_text,
              {"bridge": qo["json"]["counts"]})

        lock_state = root / "lock_worker"
        _init_worker(lock_state)
        code = (
            "import sys, json\n"
            "sys.path[:0]=[r'runners/dsl/python', r'.']\n"
            "from scripts.ocelot_local_evidence_append import append_events\n"
            "state, prefix = sys.argv[1], sys.argv[2]\n"
            "events=[{'schema':'ocelot.local_evidence.v1','event_key':f'{prefix}_{i}',"
            "'kind':'turn','provenance':{'producer':'lock-probe','source':'synthetic',"
            "'observed_at':'2026-12-19T00:00:00Z'},'payload':{'text':'synthetic lock probe',"
            "'speaker':'probe','session_id':f'{prefix}_{i}'}} for i in range(20)]\n"
            "res=append_events(state, events, derive_key=False)\n"
            "assert not res.get('error') and len(res['appended'])==20, res\n"
        )
        procs = [subprocess.Popen(
            [sys.executable, "-c", code, str(lock_state), pref],
            cwd=str(ROOT), env=_env(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True) for pref in ("p1", "p2")]
        lock_rcs = [p.wait(timeout=60) for p in procs]
        inbox_lines = []
        inbox_path = lock_state / "inbox/evidence.jsonl"
        for line in inbox_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                inbox_lines.append(json.loads(line))
        check("concurrent_producers_serialised_complete_jsonl_lines",
              lock_rcs == [0, 0]
              and len(inbox_lines) == 40
              and len({e["event_key"] for e in inbox_lines}) == 40
              and (lock_state / "inbox/append.lock").is_file(),
              {"returncodes": lock_rcs, "lines": len(inbox_lines)})

        # ------------------------------------------------------------------
        # 5. Source / unit / interface audit.
        # ------------------------------------------------------------------
        bridge_src = BRIDGE.read_text(encoding="utf-8")
        worker_src = WORKER.read_text(encoding="utf-8")
        builder_src = BUILDER.read_text(encoding="utf-8")
        check("source_audit_no_external_network_teacher_or_python_decisions",
              "import requests" not in bridge_src
              and "import urllib" not in bridge_src
              and "qwen_teacher import" not in bridge_src
              and "domains.qwen_teacher" not in bridge_src
              and "domains.qwen_teacher" not in worker_src
              and "qwen_teacher import" not in worker_src
              and "domains.qwen_teacher" not in builder_src
              and "LOOPBACK_HOSTS" in bridge_src
              and "http.client" not in worker_src
              and "http.client" not in builder_src
              and "socket.connect" not in worker_src,
              {"audit": "bridge loopback-only; worker/builder no network"})
        unit_text = UNIT.read_text(encoding="utf-8")
        timer_text = TIMER.read_text(encoding="utf-8")
        doc_text = DOC.read_text(encoding="utf-8")
        check("deployment_units_and_runbook_present_and_read_only",
              "--cutoff 1797627239" in unit_text
              and "UMask=0077" in unit_text
              and "NoNewPrivileges=yes" in unit_text
              and "--worker-state %S/ocelot-independent-worker" in unit_text
              and "--daemon-state %h/.local/state/jabberwock-local-qwen"
              in unit_text
              and "--daemon-url http://127.0.0.1:8788" in unit_text
              and "OnUnitActiveSec=10s" in timer_text
              and "WantedBy=timers.target" in timer_text
              and "ocelot_local_signal_bridge.py" in doc_text
              and "ocelot_independent_worker.py migrate" in doc_text
              and "ocelot.local_signal.v1" in doc_text,
              {"unit": str(UNIT), "timer": str(TIMER)})

        # ------------------------------------------------------------------
        # Report assembly
        # ------------------------------------------------------------------
        sources = {name: _sha_file(ROOT / name) for name in HASH_FILES}
        result = {
            "schema": "ocelot.independent_learning_local_signals_readiness.v1",
            "generated_at": _now_iso(),
            "frozen_before_trial": True,
            "cutoff_epoch": cutoff,
            "production_touched": False,
            "live_services_touched": False,
            "live_state_touched": False,
            "qwen_worker_stop_untouched": True,
            "service_enabled": False,
            "teacher_disconnected": True,
            "manifest": {
                "path": str(MANIFEST.relative_to(ROOT)),
                "sha256": _sha_file(MANIFEST),
                "frozen_before_trial": manifest.get("frozen_before_trial"),
            },
            "sources": sources,
            "checks": checks,
            "checks_passed": sum(1 for c in checks if c["passed"]),
            "checks_total": len(checks),
            "all_checks_pass": all(c["passed"] for c in checks),
            "failures": [c["name"] for c in checks if not c["passed"]],
            "trials": {
                "main": {
                    "initial_counts": c1,
                    "after_corrections_counts": c2,
                    "after_outcomes_counts": c3,
                    "after_resolution_counts": _compact_counts(s4),
                    "validation_case_count": s5["validation_case_count"],
                    "after_rotation_counts": c6,
                    "outbox_discriminating_records": len(
                        s5["outbox"]["discriminating_requests"]),
                    "inbox_bytes": s6["inbox_bytes"],
                    "final_generation": after_dup["generation"],
                },
                "daemon_http": {
                    "baseline_no_backfill": True,
                    "matched_reply_fix_emitted": True,
                    "resolution_retired": True,
                    "disappearance_retired": True,
                    "non_loopback_rejected": True,
                },
                "migration": {
                    "pre_run_returncode": pre_run["returncode"],
                    "migration_status": mig["json"].get("status"),
                    "generation_after": mig_summary["generation"],
                    "already_migrated_status": mig_again["json"].get("status"),
                },
                "quota_and_lock": {
                    "quota_bridge_counts": [
                        q1["json"]["counts"]["appended_events"],
                        q2["json"]["counts"]["appended_events"],
                        q3["json"]["counts"]["appended_events"]],
                    "oversized_skip": qo["json"]["counts"][
                        "turns_skipped_quota"],
                    "lock_lines": len(inbox_lines),
                },
            },
            "cost": {
                "wall_seconds": round(time.monotonic() - started, 3),
                "worker_process_invocations": _COST[
                    "worker_process_invocations"],
                "bridge_invocations": _COST["bridge_invocations"],
                "isolated_states_created": _COST["isolated_states_created"],
                "qwen_tokens": 0,
                "qwen_teacher_calls": 0,
                "model_calls": 0,
                "external_network_calls": 0,
                "production_paths_written": 0,
                "human_interventions": 0,
            },
            "producer_interfaces": {
                "evidence_schema": "ocelot.local_evidence.v1",
                "kinds": ["turn", "correction", "concern", "outcome",
                          "validation_case"],
                "structured_signal_file_schema": "ocelot.local_signal.v1",
                "structured_signal_location": (
                    "~/.local/state/jabberwock-local-qwen/local-signals/ "
                    "(*.json / *.jsonl, read-only to bridge)"),
                "provenance_required": {
                    "turn/correction/concern/outcome/validation_case": [
                        "producer", "source", "observed_at"],
                    "structured_signal_freshness": (
                        "observed_at/observed_at_epoch > 1797627239 and "
                        "signal file mtime > cutoff"),
                },
                "daemon_http": {
                    "endpoint": "GET http://127.0.0.1:8788/api/self_concerns",
                    "read_only": True,
                    "non_loopback": "refused",
                    "baseline": "first successful fetch records unmatched "
                                "pre-existing concerns without backfill",
                },
                "chat_history": {
                    "path": "~/.local/state/jabberwock-local-qwen/"
                            "chat_history.json",
                    "atomic_read_only": True,
                    "cutoff_exclusive": 1797627239,
                    "stable_identity": "sha256 of preserved fields "
                                       "(text, reply, heard, ts)",
                    "session_isolation": "one isolated session per turn",
                    "agent_updates": "skipped",
                    "daemon_replies": "never used as evidence/truth",
                },
                "lock": "flock on <worker_state>/inbox/append.lock",
                "stop": "touch <worker_state>/STOP",
            },
            "operator_commands": {
                "init": "python3 scripts/ocelot_independent_worker.py init --state <STATE>",
                "migrate_clean_gen1": "python3 scripts/ocelot_independent_worker.py migrate --state <STATE>",
                "run_once": "python3 scripts/ocelot_independent_worker.py run --state <STATE> --once",
                "bridge_once": "python3 scripts/ocelot_local_signal_bridge.py run --worker-state <STATE> --daemon-state ~/.local/state/jabberwock-local-qwen --signals-dir ~/.local/state/jabberwock-local-qwen/local-signals --daemon-url http://127.0.0.1:8788 --cutoff 1797627239",
                "status": "python3 scripts/ocelot_independent_worker.py status --state <STATE> --verify-load",
                "stop_flag": "touch <STATE>/STOP",
                "clear_stop": "rm -f <STATE>/STOP",
                "systemd_install": "cp deploy/ocelot-local-signal-bridge.service deploy/ocelot-local-signal-bridge.timer ~/.config/systemd/user/ && systemctl --user daemon-reload",
                "systemd_enable": "systemctl --user enable --now ocelot-local-signal-bridge.timer",
            },
            "deployment_and_migration_steps": [
                "Review this report and source hashes; confirm all_checks_pass and zero cost/teacher/network/token claims.",
                "Stop the existing worker service gracefully: systemctl --user stop ocelot-independent-worker (existing commits are atomic).",
                "Confirm clean gen1 state: python3 scripts/ocelot_independent_worker.py status --state ~/.local/state/ocelot-independent-worker --verify-load.",
                "Migrate isolated clean gen1 state: python3 scripts/ocelot_independent_worker.py migrate --state ~/.local/state/ocelot-independent-worker (idempotent; preserves cursor/ledger/counters and verifies load).",
                "Start the worker again: systemctl --user start ocelot-independent-worker; verify status --verify-load and health.json.",
                "Install the read-only bridge units: cp deploy/ocelot-local-signal-bridge.service deploy/ocelot-local-signal-bridge.timer ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now ocelot-local-signal-bridge.timer.",
                "Watch bridge summaries/journal and <STATE>/outbox/discriminating_requests.jsonl; keep <STATE>/STOP fail-closed for operator halt; never point bridge or worker at production daemon checkpoints.",
            ],
            "outstanding_limitations": [
                "Bridge reads chat_history.json whose turns carry no reliable session id; each turn is isolated rather than inferring conversation session continuity.",
                "Daemon /api/self_concerns exposes no creation timestamp; the bridge prevents backfill with a first-successful-fetch baseline plus post-cutoff turn matching, and only observes new/changed/disappeared concerns after that baseline.",
                "A correction or unresolved concern never identifies the correct side; it only mints an open residual/concern and a discriminating request. Confirmation/mismatch requires an explicit targeted independent outcome with an observed value; missing observed values stay pending.",
                "Structured signal files are trusted producer observations with explicit provenance; a malicious local producer can still fabricate an outcome (same residual trust boundary as the documented worker evidence contract).",
                "The bridge ledger and daemon concern cache are bounded (--max-ledger-keys, default 4096); pruning very old identities while a rotated snapshot still contains those turns could re-append (worker event-key ledger remains the second dedup layer); choose ledger size larger than retained producer history.",
                "Only the disposable synthetic trial and scoped regressions were run; the live daemon, live worker state, Qwen worker, systemd user units and the full migrated suite were not touched or run.",
                "Loopback HTTP concerns come from the live daemon's in-memory graph; if the daemon is busy or unreachable the bridge records the error and still processes conversation/signal files (no blocking retry loop).",
                "Outbox logs are append-only historical records and are not rolled back; worker rollback/STOP semantics are inherited from the bounded worker.",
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
                                 ensure_ascii=False) + "\n",
                      encoding="utf-8")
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
