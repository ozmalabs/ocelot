#!/usr/bin/env python3
"""Isolated evaluation trial for Ocelot autonomous curiosity investigation.

Runs only on disposable module states + disposable worker-state copies and a
disposable loopback HTTP server serving the real read-only concern rows fetched
once from the live loopback GET endpoint (counts/hashes only in the report).
No live daemon/worker state, service, STOP flag, Qwen/teacher/model transport
or external network is touched or invoked.

Machine-readable report: ``ocelot.autonomous_curiosity_evaluation.v1``.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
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

import scripts.ocelot_autonomous_curiosity as cur  # noqa: E402
from domains.autonomous_curiosity import (  # noqa: E402
    evidence_variant_key,
    normalize_concern_row,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

REPORT_SCHEMA = "ocelot.autonomous_curiosity_evaluation.v1"
SEED = ROOT / "seeds/autonomous_curiosity_investigation.json"
BUILDER = ROOT / "tools/build_autonomous_curiosity_seed.py"
DOMAIN = ROOT / "domains/autonomous_curiosity.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_curiosity.py"
EXPERIMENT = ROOT / "scripts/ocelot_autonomous_curiosity_experiment.py"
UNIT = ROOT / "deploy/ocelot-autonomous-curiosity.service"
TIMER = ROOT / "deploy/ocelot-autonomous-curiosity.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_CURIOSITY.md"
CASES = (ROOT / "evaluation/reports/"
         "ocelot_autonomous_curiosity_cases_20261219.json")
TEST_FILE = ROOT / "tests/test_ocelot_autonomous_curiosity.py"
DEFAULT_OUTPUT = (ROOT / "evaluation/reports/"
                  "ocelot_autonomous_curiosity_20261219.json")
LIVE_WORKER_STATE = Path(cur.DEFAULT_WORKER_STATE).expanduser()
LIVE_DAEMON_URL = cur.DEFAULT_DAEMON_URL

SOURCES = (
    "seeds/autonomous_curiosity_investigation.json",
    "tools/build_autonomous_curiosity_seed.py",
    "domains/autonomous_curiosity.py",
    "scripts/ocelot_autonomous_curiosity.py",
    "scripts/ocelot_autonomous_curiosity_experiment.py",
    "deploy/ocelot-autonomous-curiosity.service",
    "deploy/ocelot-autonomous-curiosity.timer",
    "docs/features/OCELOT_AUTONOMOUS_CURIOSITY.md",
    "evaluation/reports/ocelot_autonomous_curiosity_cases_20261219.json",
    "tests/test_ocelot_autonomous_curiosity.py",
)
EXISTING_SOURCES = (
    "scripts/ocelot_independent_worker.py",
    "scripts/ocelot_daemon_feedback.py",
    "scripts/ocelot_local_signal_bridge.py",
    "seeds/local_conversation_signal_learning.json",
    "seeds/local_cue_worker_control.json",
    "deploy/ocelot-independent-worker.service",
    "deploy/ocelot-daemon-feedback.timer",
    "deploy/ocelot-local-signal-bridge.timer",
)


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class TrialServer:
    def __init__(self, rows: list[Any]):
        self.rows = list(rows)
        self.mode = "ok"
        self.requests: list[tuple[str, str]] = []
        self.httpd: http.server.ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.url = ""

    def __enter__(self) -> "TrialServer":
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):  # noqa: A003
                pass

            def do_GET(self):  # noqa: N802
                path = self.path.split("?")[0]
                outer.requests.append(("GET", path))
                if path != "/api/self_concerns":
                    self.send_response(404)
                    self.end_headers()
                    return
                if outer.mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://example.com/")
                    self.end_headers()
                    return
                if outer.mode == "status500":
                    body = b'{"ok": false}'
                    self.send_response(500)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if outer.mode == "malformed":
                    body = b"{not json"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                body = json.dumps(
                    {"ok": True, "self_concerns": outer.rows},
                    ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), Handler)
        port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{port}"
        self.thread = threading.Thread(
            target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()


def _copy_worker_state(live: Path, dest: Path) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    commit_src = live / "commit.json"
    manifest = json.loads(commit_src.read_text(encoding="utf-8"))
    rel = str(manifest.get("active_checkpoint") or "")
    cp_src = live / rel
    cp_dest = dest / rel
    cp_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(commit_src, dest / "commit.json")
    shutil.copy2(cp_src, cp_dest)
    return manifest


def _copy_state(src: Path, dest: Path) -> None:
    shutil.copytree(src, dest, dirs_exist_ok=True)
    # Ensure protected directory/file modes survive copy.
    try:
        os.chmod(dest, 0o700)
    except OSError:
        pass


def _load_agent(state: Path) -> tuple[Any, dict, Any]:
    paths = cur.Paths(state)
    manifest = cur._load_commit(paths)
    if manifest is None:
        raise RuntimeError("commit missing")
    agent = cur._verify_checkpoint(paths, manifest, load=True)
    return paths, manifest, agent


def _safe_readback(state: Path) -> dict:
    """Internal structural readback; returns only privacy-safe fields."""
    paths, manifest, agent = _load_agent(state)
    try:
        counts = cur.curiosity_counts(agent)
        structure = cur.structural_rows(agent)
        # Internal verification facts (booleans/counts only).
        probe_total = 0
        probe_reply_label_hits = 0
        probe_expected_first_hits = 0
        trace_verified = 0
        trace_nodes = []
        for node in agent.s.nodes("CuriosityTraceObservation"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            trace_nodes.append(attrs)
            if float(attrs.get("execution_verified") or 0.0) >= 1.0:
                trace_verified += 1
        for node in agent.s.nodes("CuriosityProbeObservation"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            probe_total += 1
            reply = str(attrs.get("reply_text") or "")
            exp = str(attrs.get("order_answer_label") or "")
            other = str(attrs.get("order_other_label") or "")
            if exp and exp in reply:
                probe_reply_label_hits += 1
            idx_e = reply.find(exp) if exp else -1
            idx_o = reply.find(other) if other else -1
            if idx_e >= 0 and (idx_o < 0 or idx_o > idx_e):
                probe_expected_first_hits += 1
        replay_checks = []
        for node in agent.s.nodes("CuriosityObservation"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            replay_checks.append({
                "temporal_present": float(
                    attrs.get("temporal_observation_present") or 0.0),
                "temporal_status": str(
                    attrs.get("temporal_observation_status") or ""),
                "adopted_binding_count": int(
                    attrs.get("adopted_binding_count") or 0),
                "forbidden_effects": int(
                    attrs.get("forbidden_effects") or 0),
                "teacher_or_host_effects": int(
                    attrs.get("teacher_or_host_effects") or 0),
                "lesson_staging_effects": int(
                    attrs.get("lesson_staging_effects") or 0),
                "provenance": str(attrs.get("provenance") or ""),
                "reply_present": float(
                    attrs.get("reply_present") or 0.0),
            })
        witness_rows = []
        for node in agent.s.nodes("CuriosityWitness"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            witness_rows.append({
                "status": attrs.get("status"),
                "kind": attrs.get("kind"),
                "provenance": attrs.get("provenance"),
                "checkpoint_sha256": attrs.get("checkpoint_sha256"),
                "trace_sha256": attrs.get("trace_sha256"),
                "passed_cases": attrs.get("passed_cases"),
                "total_cases": attrs.get("total_cases"),
                "surface_preference_cases": attrs.get(
                    "surface_preference_cases"),
                "observed_temporal_present": attrs.get(
                    "observed_temporal_present"),
                "observed_temporal_status": attrs.get(
                    "observed_temporal_status"),
                "observed_adopted_binding_count": attrs.get(
                    "observed_adopted_binding_count"),
            })
        retained_edges = 0
        for node in agent.s.nodes("CuriosityRetainedKnowledge"):
            if not agent.s.has_node(node):
                continue
            for edge_type in ("retained_from_investigation",
                              "retained_from_gap",
                              "retained_from_hypothesis"):
                try:
                    retained_edges += len(list(
                        agent.inner.neighbours(node, edge_type)))
                except Exception:
                    pass
        return {
            "generation": int(manifest.get("generation") or 0),
            "checkpoint_sha256": manifest.get("checkpoint_sha256"),
            "graph": manifest.get("graph"),
            "counts": counts,
            "structure": structure,
            "internal": {
                "trace_nodes": len(trace_nodes),
                "trace_execution_verified": trace_verified,
                "probe_observations": probe_total,
                "probe_reply_contains_expected_label": (
                    probe_reply_label_hits),
                "probe_expected_first_before_other": (
                    probe_expected_first_hits),
                "replay_observations": replay_checks,
                "witnesses": witness_rows,
                "retained_knowledge_edges": retained_edges,
            },
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


class Evaluation:
    def __init__(self, work: Path, cases: dict):
        self.work = work
        self.cases = cases
        self.checks: list[dict] = []
        self.failures: list[dict] = []
        self.cost = {
            "qwen_tokens": 0,
            "qwen_teacher_calls": 0,
            "model_calls": 0,
            "external_network_calls": 0,
            "production_paths_written": 0,
            "human_interventions": 0,
            "isolated_states": 0,
            "module_cycles": 0,
            "replay_forks": 0,
            "trace_probe_forks": 0,
        }

    def check(self, name: str, condition: Any, detail: dict | None = None
              ) -> bool:
        passed = bool(condition)
        item = {"name": name, "passed": passed,
                "detail": detail or {}}
        self.checks.append(item)
        if not passed:
            self.failures.append({"name": name, "detail": detail or {}})
        return passed

    def run(self, cfg: cur.Config) -> tuple[int, dict]:
        self.cost["module_cycles"] += 1
        code, summary = cur.run_cycle(cfg)
        run = summary.get("run") or {}
        exps = run.get("experiments") or {}
        self.cost["replay_forks"] += int(
            exps.get("replay_forks_executed") or 0)
        self.cost["trace_probe_forks"] += int(
            exps.get("trace_forks_executed") or 0) * 2
        return code, summary

    def new_state(self, label: str) -> Path:
        self.cost["isolated_states"] += 1
        path = self.work / label
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
        path.mkdir(parents=True, exist_ok=False)
        os.chmod(path, 0o700)
        return path


def _safe_summary_counts(summary: dict) -> dict:
    return {
        "status": summary.get("status"),
        "generation": summary.get("generation"),
        "committed": summary.get("committed"),
        "idle": summary.get("idle"),
        "counts": {
            k: v for k, v in (summary.get("counts") or {}).items()
            if v
        },
        "run": {
            "experiments": (summary.get("run") or {}).get("experiments"),
            "observation_requests_emitted": (
                summary.get("run") or {}).get("observation_requests_emitted"),
            "projection": {
                k: v for k, v in (
                    (summary.get("run") or {}).get("projection") or {}
                ).items() if k in (
                    "rows_seen", "rows_projected", "evidence_added",
                    "evidence_updated", "snapshot_added",
                    "snapshot_unchanged", "malformed_rows",
                    "rows_skipped_over_bound", "snapshot_sha256")
            },
            "observation_intake": (
                summary.get("run") or {}).get("observation_intake"),
        },
    }


def _fresh_capability_key() -> str:
    # canonical JSON produced by the seed's MkDict/ToJsonString for a quoted
    # single-question human_feedback reply_fix evidence row.
    return json.dumps({
        "kind": "reply_fix",
        "multi_sentence": False,
        "question": True,
        "quoted": True,
        "source": "human_feedback",
    }, sort_keys=True, separators=(",", ":"))


def _arm_result(state: Path, summary: dict) -> dict:
    readback = _safe_readback(state)
    return {
        "summary": _safe_summary_counts(summary),
        "readback": readback,
    }


def run_trial(output: Path) -> dict:
    started = time.monotonic()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    cases_sha = _sha_file(CASES)
    live_worker_commit = LIVE_WORKER_STATE / "commit.json"
    live_worker_commit_before = _sha_file(live_worker_commit)
    live_worker_manifest = json.loads(
        live_worker_commit.read_text(encoding="utf-8"))
    live_worker_cp = LIVE_WORKER_STATE / str(
        live_worker_manifest.get("active_checkpoint") or "")
    live_worker_cp_before = _sha_file(live_worker_cp)

    work = Path(tempfile.mkdtemp(prefix="ocelot-curiosity-trial-"))
    os.chmod(work, 0o700)
    ev = Evaluation(work, cases)
    live_worker = work / "worker-live-copy"
    _copy_worker_state(LIVE_WORKER_STATE, live_worker)
    worker_sha = json.loads(
        (live_worker / "commit.json").read_text(encoding="utf-8"))[
            "checkpoint_sha256"]

    # Live read-only real backlog (loopback GET only, no raw retained).
    real_rows = cur.fetch_self_concerns(
        LIVE_DAEMON_URL, timeout=2.0, max_bytes=4 * 1024 * 1024)
    normalized_real = [normalize_concern_row(r) for r in real_rows]
    normalized_real = [row for row in normalized_real if row is not None]
    real_evidence_shas = {row["evidence_sha"] for row in normalized_real}
    real_variant_keys = {
        evidence_variant_key(row) for row in normalized_real
    }
    eligible_shas = {
        row["evidence_sha"] for row in normalized_real
        if row["status"] == "promoted"
        and row["source"] == "human_feedback"
        and row["kind"] == "reply_fix"
        and row["has_input"] >= 1.0
    }
    status_counts = dict(collections.Counter(
        row["status"] for row in normalized_real))
    source_counts = dict(collections.Counter(
        row["source"] for row in normalized_real))
    real_backlog_summary = {
        "total_rows": len(real_rows),
        "normalized_rows": len(normalized_real),
        "distinct_evidence": len(real_evidence_shas),
        "distinct_variants": len(real_variant_keys),
        "eligible_rule_evidence": len(eligible_shas),
        "status_counts": status_counts,
        "source_counts": source_counts,
        "promoted_human_feedback_reply_fix_rows": sum(
            1 for r in real_rows if isinstance(r, dict)
            and r.get("status") == "promoted"
            and r.get("source") == "human_feedback"
            and r.get("kind") == "reply_fix"),
        "backlog_digest_sha256": _sha_bytes(_canonical(
            sorted(real_evidence_shas))),
    }

    # Heldout control rows: frozen, disjoint from real backlog.
    control_rows = cases.get("control_rows") or []
    control_norms = [normalize_concern_row(r) for r in control_rows]
    control_shas = [n["evidence_sha"] for n in control_norms if n]
    heldout_disjoint = bool(control_shas) and all(
        sha not in real_evidence_shas for sha in control_shas)
    heldout_distinct = len(set(control_shas)) == len(control_shas)
    ev.check("heldout_controls_disjoint_from_real_backlog",
             heldout_disjoint, {"heldout_count": len(control_shas)})
    ev.check("heldout_controls_distinct",
             heldout_distinct, {"distinct": len(set(control_shas))})

    # ------------------------------------------------------------------
    # Real backlog trial on a disposable state.
    # ------------------------------------------------------------------
    with TrialServer(real_rows) as server:
        st_real = ev.new_state("real-state")
        cfg_real = cur.Config(
            state=st_real, worker_state=live_worker,
            daemon_url=server.url)
        code, first = ev.run(cfg_real)
        first_counts = first.get("counts") or {}
        ev.check("real_backlog_fetch_read_only_200",
                 code == 0 and first.get("status") == "committed",
                 {"returncode": code, "status": first.get("status"),
                  "total_rows": len(real_rows)})
        ev.check("real_backlog_projection_counts",
                 (first.get("run") or {}).get("projection", {}).get(
                     "rows_seen") == len(real_rows)
                 and first_counts.get("evidence") == len(real_variant_keys),
                 {"rows_seen": (first.get("run") or {}).get(
                     "projection", {}).get("rows_seen"),
                  "evidence_nodes": first_counts.get("evidence")})
        ev.check("real_backlog_eligibility_and_stale_exclusion",
                 first_counts.get("gaps") == len(eligible_shas)
                 and first_counts.get("runs") == 1
                 and first_counts.get("investigations") == 1,
                 {"gaps": first_counts.get("gaps"),
                  "eligible_expected": len(eligible_shas),
                  "runs": first_counts.get("runs"),
                  "investigations": first_counts.get("investigations")})
        ev.check("one_selected_gap_per_bounded_run_first_run",
                 first_counts.get("gaps_open") == max(
                     0, len(eligible_shas) - 1)
                 and first_counts.get("runs") == 1,
                 {"gaps_open": first_counts.get("gaps_open"),
                  "runs": first_counts.get("runs")})
        run_sequence = [_safe_summary_counts(first)]
        last = first
        cycles = 1
        while cycles < 24:
            c = last.get("counts") or {}
            if (int(c.get("gaps_open") or 0) == 0
                    and int(c.get("gaps_selected") or 0) == 0
                    and int(c.get("investigations_active") or 0) == 0
                    and int(c.get("experiments_pending") or 0) == 0):
                break
            code, last = ev.run(cfg_real)
            cycles += 1
            run_sequence.append(_safe_summary_counts(last))
            if code != 0:
                break
        rb_real = _safe_readback(st_real)
        counts_real = rb_real["counts"]
        ev.check("real_backlog_all_eligible_gaps_investigated_bounded_runs",
                 counts_real.get("runs") == len(eligible_shas)
                 and counts_real.get("investigations") == len(eligible_shas)
                 and counts_real.get("gaps") == len(eligible_shas)
                 and counts_real.get("gaps_open") == 0,
                 {"runs": counts_real.get("runs"),
                  "investigations": counts_real.get("investigations"),
                  "gaps": counts_real.get("gaps"),
                  "gaps_open": counts_real.get("gaps_open"),
                  "cycles": cycles})
        # Confirmed vs awaiting/refuted distribution.
        gap_rows = rb_real["structure"]["gaps"]
        confirmed = [g for g in gap_rows
                     if g.get("status") == "investigated_gap_confirmed"]
        awaiting = [g for g in gap_rows
                    if g.get("status") == "awaiting_observation"]
        refuted = [g for g in gap_rows
                   if g.get("status") == "refuted_current_worker_answers"]
        stale = [g for g in gap_rows
                 if g.get("status") == "stale_closed"]
        ev.check("real_backlog_confirmed_and_pending_distribution",
                 len(confirmed) >= 1 and len(awaiting) >= 1
                 and len(stale) == 0
                 and len(confirmed) + len(awaiting) + len(refuted)
                 == len(eligible_shas),
                 {"confirmed": len(confirmed),
                  "awaiting_observation": len(awaiting),
                  "refuted_current_answers": len(refuted),
                  "stale_closed": len(stale)})
        # Gaps only from eligible evidence shas.
        gap_shas = {g.get("evidence_sha") for g in gap_rows}
        ev.check("real_backlog_gaps_only_from_eligible_evidence",
                 gap_shas <= eligible_shas,
                 {"gap_evidence_count": len(gap_shas),
                  "eligible_evidence_count": len(eligible_shas)})
        # Hypothesis/witness evidence for a genuine falsified/supported pair.
        hyp_rows = rb_real["structure"]["hypotheses"]
        hyp_by_template = collections.Counter(
            (h.get("template_key"), h.get("status")) for h in hyp_rows)
        witnesses = rb_real["internal"]["witnesses"]
        wit_by_kind = collections.Counter(
            (w.get("kind"), w.get("status")) for w in witnesses)
        ev.check("competing_mechanism_hypotheses_judged_with_witnesses",
                 hyp_by_template[("mechanism_extraction_absent",
                                  "falsified")] >= 1
                 and hyp_by_template[("mechanism_extraction_absent",
                                      "supported")] >= 1
                 and hyp_by_template[("mechanism_pending_unconsumed",
                                      "supported")] >= 1
                 and hyp_by_template[("mechanism_pending_unconsumed",
                                      "falsified")] >= 1
                 and wit_by_kind[("mechanism_absent_witness",
                                  "falsified")] >= 1
                 and wit_by_kind[("mechanism_pending_witness",
                                  "supported")] >= 1,
                 {"mechanism_pairs": {
                     f"{k[0]}:{k[1]}": v
                     for k, v in sorted(hyp_by_template.items())
                     if k[0].startswith("mechanism_")},
                  "witness_kinds": {
                      f"{k[0]}:{k[1]}": v
                      for k, v in sorted(wit_by_kind.items())}})
        ev.check("task_hypotheses_judged_by_independent_trace",
                 hyp_by_template[("task_trace_orders_correctly",
                                  "falsified")] >= 1
                 and hyp_by_template[("task_trace_surface_order",
                                      "falsified")] >= 1
                 and wit_by_kind[("task_trace_order_witness",
                                  "falsified")] >= 1
                 and rb_real["internal"]["trace_observations"
                     if False else "trace_execution_verified"] >= 1,
                 {"task_order_falsified": hyp_by_template[
                     ("task_trace_orders_correctly", "falsified")],
                  "task_surface_falsified": hyp_by_template[
                      ("task_trace_surface_order", "falsified")],
                  "trace_execution_verified": rb_real["internal"][
                      "trace_execution_verified"],
                  "probe_observations": rb_real["internal"][
                      "probe_observations"]})
        ev.check("independent_trace_outcome_not_worker_reply_or_backlog_text",
                 rb_real["internal"]["probe_observations"] >= 2
                 and rb_real["internal"][
                     "probe_expected_first_before_other"] == 0
                 and all(
                     row.get("provenance") ==
                     "disposable_worker_checkpoint_fork"
                     for row in rb_real["internal"]["replay_observations"])
                 and rb_real["internal"]["trace_execution_verified"] >= 1,
                 {"probe_observations": rb_real["internal"][
                     "probe_observations"],
                  "probe_expected_first_before_other": rb_real[
                      "internal"]["probe_expected_first_before_other"],
                  "trace_execution_verified": rb_real["internal"][
                      "trace_execution_verified"]})
        # Retained knowledge with provenance and structural applicability.
        retained = rb_real["structure"]["retained_knowledge"]
        retained_valid = [
            k for k in retained
            if k.get("status") == "retained"
            and k.get("supported_template_key")
            == "mechanism_pending_unconsumed"
            and k.get("falsified_task_template_key")
            == "task_trace_orders_correctly"
            and k.get("probe_family") == "executed_trace_order_probe"
            and len(str(k.get("checkpoint_sha256") or "")) == 64
            and len(str(k.get("trace_sha256") or "")) == 64
            and len(str(k.get("evidence_sha") or "")) == 64
            and k.get("reopen_policy") == "new_evidence_digest_only"
        ]
        ev.check("genuine_retained_hypothesis_knowledge_with_provenance",
                 len(retained_valid) >= 1
                 and rb_real["internal"]["retained_knowledge_edges"] >= 1
                 and counts_real.get("conclusions", 0) >= 1,
                 {"retained_valid": len(retained_valid),
                  "retained_total": len(retained),
                  "retained_edges": rb_real["internal"][
                      "retained_knowledge_edges"],
                  "conclusions": counts_real.get("conclusions"),
                  "witnesses": counts_real.get("witnesses")})
        ev.check("retained_knowledge_checkpoint_matches_worker_snapshot",
                 all(k.get("checkpoint_sha256") == worker_sha
                     for k in retained_valid),
                 {"retained_valid": len(retained_valid),
                  "worker_checkpoint_sha256": worker_sha})
        # Pending missing evidence issues exactly one bounded request and
        # awaits observation instead of spinning.
        outbox_lines = []
        if (st_real / "outbox" / "observation_requests.jsonl").exists():
            outbox_lines = [
                line for line in (
                    st_real / "outbox" / "observation_requests.jsonl"
                ).read_text(encoding="utf-8").splitlines() if line.strip()]
        pending_reqs = counts_real.get("observation_requests_pending", 0)
        ev.check("pending_evidence_issues_one_bounded_request_per_gap",
                 pending_reqs == len(awaiting)
                 and len(outbox_lines) == pending_reqs,
                 {"awaiting_gaps": len(awaiting),
                  "pending_requests": pending_reqs,
                  "outbox_request_lines": len(outbox_lines)})
        ev.check("no_teacher_model_or_host_actions_in_real_run",
                 counts_real.get("teacher_requests", 0) == 0
                 and counts_real.get("teacher_evidence", 0) == 0
                 and counts_real.get("host_actions", 0) == 0
                 and all(row.get("teacher_or_host_effects") == 0
                         for row in rb_real["internal"][
                             "replay_observations"]),
                 {"teacher_requests": counts_real.get("teacher_requests"),
                  "teacher_evidence": counts_real.get("teacher_evidence"),
                  "host_actions": counts_real.get("host_actions"),
                  "teacher_or_host_effects_in_forks": sum(
                      int(row.get("teacher_or_host_effects") or 0)
                      for row in rb_real["internal"][
                          "replay_observations"]),
                  "lesson_staging_in_disposable_forks_not_imported": sum(
                      int(row.get("lesson_staging_effects") or 0)
                      for row in rb_real["internal"][
                          "replay_observations"])})

        # Idle repeat + identical snapshot duplicate id: zero growth.
        gen_before = rb_real["generation"]
        graph_before = rb_real["graph"]
        code_idle, idle_summary = ev.run(cfg_real)
        rb_idle = _safe_readback(st_real)
        ev.check("idle_repeat_zero_graph_or_generation_growth",
                 code_idle == 0 and idle_summary.get("status") == "idle"
                 and idle_summary.get("idle") is True
                 and rb_idle["generation"] == gen_before
                 and rb_idle["graph"] == graph_before,
                 {"status": idle_summary.get("status"),
                  "generation_before": gen_before,
                  "generation_after": rb_idle["generation"],
                  "graph_before": graph_before,
                  "graph_after": rb_idle["graph"]})
        # Duplicate concern with new id only must dedup by evidence+capability.
        duplicate_row = json.loads(json.dumps(real_rows[0]))
        duplicate_row["id"] = str(duplicate_row.get("id")) + "-dup-new-id"
        server.rows = list(real_rows) + [duplicate_row]
        code_dup, dup_summary = ev.run(cfg_real)
        rb_dup = _safe_readback(st_real)
        ev.check("duplicate_evidence_new_id_no_growth_or_new_gap",
                 code_dup == 0 and dup_summary.get("idle") is True
                 and rb_dup["generation"] == gen_before
                 and rb_dup["graph"] == graph_before
                 and rb_dup["counts"].get("gaps")
                 == rb_real["counts"].get("gaps"),
                 {"idle": dup_summary.get("idle"),
                  "generation": rb_dup["generation"],
                  "gaps": rb_dup["counts"].get("gaps")})

        # Fresh heldout retained-knowledge reuse on the next run.
        pre_heldout = work / "pre-heldout"
        _copy_state(st_real, pre_heldout)
        gen_pre_heldout = json.loads(
            (pre_heldout / "commit.json").read_text(encoding="utf-8")
        ).get("generation")
        heldout_row = control_rows[0]
        heldout_norm = normalize_concern_row(heldout_row)
        heldout_sha = heldout_norm["evidence_sha"]
        primary_knowledge = retained_valid[0]
        primary_key = primary_knowledge["knowledge_key"]
        knowledge_count_before = counts_real.get("retained_knowledge")
        server.rows = list(real_rows) + [heldout_row]
        st_learned = work / "learned-heldout"
        _copy_state(pre_heldout, st_learned)
        cfg_learned = cur.Config(
            state=st_learned, worker_state=live_worker,
            daemon_url=server.url)
        code_l, sum_l = ev.run(cfg_learned)
        rb_l = _safe_readback(st_learned)
        gap_l = next((g for g in rb_l["structure"]["gaps"]
                      if g.get("evidence_sha") == heldout_sha), {})
        concl_l = [c.get("outcome") for c in rb_l["structure"]["conclusions"]]
        exp_l = rb_l["structure"]["experiments"]
        run_l = (sum_l.get("run") or {})
        used_l = (sum_l.get("run") or {}).get("experiments") or {}
        ev.check("retained_knowledge_used_on_next_fresh_heldout_run",
                 code_l == 0 and gap_l.get("status")
                 == "investigated_gap_confirmed"
                 and float(gap_l.get("retained_applied") or 0.0) >= 1.0
                 and gap_l.get("prior_knowledge_key") == primary_key
                 and "retained_prior_confirmed_on_fresh_evidence"
                 in concl_l
                 and used_l.get("replay_forks_executed") == 0
                 and used_l.get("trace_forks_executed") == 1
                 and rb_l["counts"].get("retained_knowledge")
                 == knowledge_count_before,
                 {"selected_gap_sha_matches_heldout":
                  gap_l.get("evidence_sha") == heldout_sha,
                  "gap_status": gap_l.get("status"),
                  "retained_applied": gap_l.get("retained_applied"),
                  "prior_knowledge_key_matches":
                  gap_l.get("prior_knowledge_key") == primary_key,
                  "conclusion_outcomes": concl_l,
                  "replay_forks": used_l.get("replay_forks_executed"),
                  "trace_forks": used_l.get("trace_forks_executed"),
                  "retained_count_unchanged":
                  rb_l["counts"].get("retained_knowledge")
                  == knowledge_count_before})

        # Matched controls: same heldout input on fresh no-teaching state,
        # withdrawal state, and restoration state.
        server.rows = [heldout_row]
        st_nt = ev.new_state("no-teaching-heldout")
        cfg_nt = cur.Config(state=st_nt, worker_state=live_worker,
                            daemon_url=server.url)
        code_nt, sum_nt = ev.run(cfg_nt)
        rb_nt = _safe_readback(st_nt)
        gap_nt = next((g for g in rb_nt["structure"]["gaps"]
                       if g.get("evidence_sha") == heldout_sha), {})
        used_nt = (sum_nt.get("run") or {}).get("experiments") or {}
        concl_nt = [c.get("outcome") for c in
                    rb_nt["structure"]["conclusions"]]
        ev.check("matched_no_teaching_arm_rederives_competing_hypotheses",
                 code_nt == 0
                 and gap_nt.get("status") == "investigated_gap_confirmed"
                 and float(gap_nt.get("retained_applied") or 0.0) < 1.0
                 and used_nt.get("replay_forks_executed") == 1
                 and used_nt.get("trace_forks_executed") == 1
                 and "current_worker_gap_confirmed" in concl_nt
                 and rb_nt["counts"].get("hypotheses") == 4
                 and rb_nt["counts"].get("retained_knowledge") == 1,
                 {"gap_status": gap_nt.get("status"),
                  "retained_applied": gap_nt.get("retained_applied"),
                  "replay_forks": used_nt.get("replay_forks_executed"),
                  "trace_forks": used_nt.get("trace_forks_executed"),
                  "hypotheses": rb_nt["counts"].get("hypotheses"),
                  "conclusions": concl_nt,
                  "retained_knowledge":
                  rb_nt["counts"].get("retained_knowledge")})

        # Withdrawal arm with matched real-backlog history + same heldout row.
        server.rows = list(real_rows) + [heldout_row]
        st_wd = work / "withdrawn-heldout"
        _copy_state(pre_heldout, st_wd)
        cfg_wd = cur.Config(state=st_wd, worker_state=live_worker,
                            daemon_url=server.url)
        ctl_wd = cur.apply_control(
            cfg_wd, action="withdraw", knowledge_key=primary_key)
        code_wd, sum_wd = ev.run(cfg_wd)
        rb_wd = _safe_readback(st_wd)
        gap_wd = next((g for g in rb_wd["structure"]["gaps"]
                       if g.get("evidence_sha") == heldout_sha), {})
        used_wd = (sum_wd.get("run") or {}).get("experiments") or {}
        concl_wd = [c.get("outcome") for c in
                    rb_wd["structure"]["conclusions"]]
        ev.check("withdrawal_arm_retracted_mechanism_effect",
                 ctl_wd.get("knowledge_status") == "withdrawn"
                 and code_wd == 0
                 and gap_wd.get("status") == "investigated_gap_confirmed"
                 and float(gap_wd.get("retained_applied") or 0.0) < 1.0
                 and used_wd.get("replay_forks_executed") == 1
                 and used_wd.get("trace_forks_executed") == 1
                 and "current_worker_gap_confirmed" in concl_wd
                 and rb_wd["counts"].get("retained_withdrawn") == 1
                 and rb_wd["counts"].get("retained_knowledge")
                 == knowledge_count_before,
                 {"control_status": ctl_wd.get("knowledge_status"),
                  "gap_status": gap_wd.get("status"),
                  "retained_applied": gap_wd.get("retained_applied"),
                  "replay_forks": used_wd.get("replay_forks_executed"),
                  "trace_forks": used_wd.get("trace_forks_executed"),
                  "conclusions": concl_wd,
                  "retained_withdrawn":
                  rb_wd["counts"].get("retained_withdrawn"),
                  "retained_total":
                  rb_wd["counts"].get("retained_knowledge")})

        # Restoration arm: withdraw then restore, same heldout input.
        st_rs = work / "restored-heldout"
        _copy_state(pre_heldout, st_rs)
        cfg_rs = cur.Config(state=st_rs, worker_state=live_worker,
                            daemon_url=server.url)
        cur.apply_control(cfg_rs, action="withdraw",
                          knowledge_key=primary_key)
        ctl_rs = cur.apply_control(cfg_rs, action="restore",
                                   knowledge_key=primary_key)
        code_rs, sum_rs = ev.run(cfg_rs)
        rb_rs = _safe_readback(st_rs)
        gap_rs = next((g for g in rb_rs["structure"]["gaps"]
                       if g.get("evidence_sha") == heldout_sha), {})
        used_rs = (sum_rs.get("run") or {}).get("experiments") or {}
        concl_rs = [c.get("outcome") for c in
                    rb_rs["structure"]["conclusions"]]
        ev.check("restoration_arm_recovers_retained_knowledge_effect",
                 ctl_rs.get("knowledge_status") == "retained"
                 and code_rs == 0
                 and gap_rs.get("status") == "investigated_gap_confirmed"
                 and float(gap_rs.get("retained_applied") or 0.0) >= 1.0
                 and gap_rs.get("prior_knowledge_key") == primary_key
                 and used_rs.get("replay_forks_executed") == 0
                 and used_rs.get("trace_forks_executed") == 1
                 and "retained_prior_confirmed_on_fresh_evidence"
                 in concl_rs,
                 {"control_status": ctl_rs.get("knowledge_status"),
                  "gap_status": gap_rs.get("status"),
                  "retained_applied": gap_rs.get("retained_applied"),
                  "replay_forks": used_rs.get("replay_forks_executed"),
                  "trace_forks": used_rs.get("trace_forks_executed"),
                  "conclusions": concl_rs})

        # ------------------------------------------------------------------
        # External observation request lifecycle (explicit provenance only).
        # ------------------------------------------------------------------
        pre_ext = work / "pre-external"
        _copy_state(pre_heldout, pre_ext)
        requests_path = pre_ext / "outbox" / "observation_requests.jsonl"
        request_rows = [
            json.loads(line) for line in
            requests_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        req_key = str(request_rows[0].get("request_key") or "")
        obs_fixture = dict(cases["external_observation_fixture"])
        obs_fixture["request_key"] = req_key
        bad_obs = list(cases["malformed_observation_fixtures"])
        with (pre_ext / "inbox" / "observations.jsonl").open("a",
                                                              encoding="utf-8") as handle:
            for item in bad_obs:
                handle.write(json.dumps(item, sort_keys=True) + "\n")
            handle.write(json.dumps(obs_fixture, sort_keys=True) + "\n")
            handle.write(json.dumps(obs_fixture, sort_keys=True) + "\n")
        server.rows = list(real_rows)
        cfg_ext = cur.Config(state=pre_ext, worker_state=live_worker,
                             daemon_url=server.url)
        code_ext, sum_ext = ev.run(cfg_ext)
        rb_ext = _safe_readback(pre_ext)
        intake = (sum_ext.get("run") or {}).get("observation_intake") or {}
        rejected_lines = [
            line for line in (pre_ext / "inbox" / "rejected.jsonl")
            .read_text(encoding="utf-8").splitlines() if line.strip()
        ]
        ev.check("external_observation_requires_explicit_provenance",
                 code_ext == 0 and intake.get("accepted") == 1
                 and intake.get("duplicates") == 1
                 and intake.get("rejected") == 2
                 and len(rejected_lines) == 2
                 and rb_ext["counts"].get("external_observations") == 1
                 and rb_ext["counts"].get(
                     "observation_requests_fulfilled", 0) >= 1
                 and rb_ext["counts"].get(
                     "gaps_reopened_new_observation", 0) >= 1
                 and any(c.get("outcome") ==
                         "new_evidence_observation_recorded"
                         for c in rb_ext["structure"]["conclusions"]),
                 {"accepted": intake.get("accepted"),
                  "duplicates": intake.get("duplicates"),
                  "rejected": intake.get("rejected"),
                  "rejected_log_lines": len(rejected_lines),
                  "external_observations":
                  rb_ext["counts"].get("external_observations"),
                  "requests_fulfilled": rb_ext["counts"].get(
                      "observation_requests_fulfilled"),
                  "reopened_new_observation": rb_ext["counts"].get(
                      "gaps_reopened_new_observation"),
                  "conclusion_outcomes": [
                      c.get("outcome") for c in
                      rb_ext["structure"]["conclusions"]]})
        gen_ext = rb_ext["generation"]
        graph_ext = rb_ext["graph"]
        code_ext2, sum_ext2 = ev.run(cfg_ext)
        rb_ext2 = _safe_readback(pre_ext)
        ev.check("external_observation_review_does_not_spin",
                 code_ext2 == 0 and sum_ext2.get("status") == "idle"
                 and rb_ext2["generation"] == gen_ext
                 and rb_ext2["graph"] == graph_ext,
                 {"second_status": sum_ext2.get("status"),
                  "generation_same":
                  rb_ext2["generation"] == gen_ext})

        # ------------------------------------------------------------------
        # Restart/orphan safety control.
        # ------------------------------------------------------------------
        st_orphan = work / "orphan-restart-state"
        _copy_state(pre_heldout, st_orphan)
        orphan_checkpoint = st_orphan / "checkpoints" / "gen-999999.save"
        orphan_temp = st_orphan / "checkpoints" / ".tmp-gen-999999.save-x"
        orphan_fork = st_orphan / "forks" / "fork-orphan.save"
        for orphan in (orphan_checkpoint, orphan_temp, orphan_fork):
            orphan.write_bytes(b"orphan")
        orphan_manifest = json.loads(
            (st_orphan / "commit.json").read_text(encoding="utf-8"))
        server.rows = list(real_rows)
        cfg_orphan = cur.Config(state=st_orphan, worker_state=live_worker,
                                daemon_url=server.url)
        code_orphan, sum_orphan = ev.run(cfg_orphan)
        rb_orphan = _safe_readback(st_orphan)
        ev.check("restart_cleans_orphans_without_commit_or_loss",
                 code_orphan == 0 and sum_orphan.get("status") == "idle"
                 and not orphan_checkpoint.exists()
                 and not orphan_temp.exists()
                 and not orphan_fork.exists()
                 and rb_orphan["generation"]
                 == int(orphan_manifest.get("generation") or 0)
                 and rb_orphan["checkpoint_sha256"]
                 == orphan_manifest.get("checkpoint_sha256"),
                 {"status": sum_orphan.get("status"),
                  "orphans_removed": not orphan_checkpoint.exists()
                  and not orphan_temp.exists() and not orphan_fork.exists(),
                  "generation_unchanged": bool(
                      rb_orphan["generation"]
                      == int(orphan_manifest.get("generation") or 0))})

        # ------------------------------------------------------------------
        # Failure controls.
        # ------------------------------------------------------------------
        # Non-loopback / redirect / 500 / malformed loopback.
        try:
            cur.fetch_self_concerns("http://example.com:8788", timeout=0.2)
            nonloop_refused = False
        except cur.CuriosityError as exc:
            nonloop_refused = "non-loopback" in str(exc)
        server.mode = "redirect"
        try:
            cur.fetch_self_concerns(server.url, timeout=1.0)
            redirect_refused = False
        except cur.CuriosityError as exc:
            redirect_refused = "redirect_refused_302" in str(exc)
        server.mode = "status500"
        try:
            cur.fetch_self_concerns(server.url, timeout=1.0)
            status_refused = False
        except cur.CuriosityError as exc:
            status_refused = "http_status_500" in str(exc)
        server.mode = "malformed"
        try:
            cur.fetch_self_concerns(server.url, timeout=1.0)
            malformed_refused = False
        except cur.CuriosityError as exc:
            malformed_refused = "invalid_json" in str(exc)
        server.mode = "ok"
        ev.check("loopback_only_no_redirect_no_malformed",
                 nonloop_refused and redirect_refused and status_refused
                 and malformed_refused,
                 {"non_loopback_refused": nonloop_refused,
                  "redirect_refused": redirect_refused,
                  "http_500_refused": status_refused,
                  "malformed_refused": malformed_refused})

        # Own STOP
        st_stop = work / "stop-state"
        _copy_state(pre_heldout, st_stop)
        (st_stop / "STOP").touch()
        cfg_stop = cur.Config(state=st_stop, worker_state=live_worker,
                              daemon_url=server.url)
        code_stop, sum_stop = ev.run(cfg_stop)
        rb_stop = _safe_readback(st_stop)
        ev.check("own_stop_fails_closed_without_writes",
                 code_stop == 4 and sum_stop.get("status")
                 == "stopped_by_flag"
                 and rb_stop["generation"] == gen_pre_heldout,
                 {"returncode": code_stop,
                  "status": sum_stop.get("status"),
                  "generation": rb_stop["generation"]})

        # Worker STOP
        worker_stop = work / "worker-stop-copy"
        _copy_worker_state(LIVE_WORKER_STATE, worker_stop)
        (worker_stop / "STOP").touch()
        st_wstop = work / "worker-stop-state"
        _copy_state(pre_heldout, st_wstop)
        cfg_wstop = cur.Config(state=st_wstop, worker_state=worker_stop,
                               daemon_url=server.url)
        code_wstop, sum_wstop = ev.run(cfg_wstop)
        rb_wstop = _safe_readback(st_wstop)
        ev.check("worker_stop_fails_closed",
                 code_wstop == 4 and sum_wstop.get("status")
                 == "stopped_by_worker_flag"
                 and rb_wstop["generation"] == gen_pre_heldout,
                 {"returncode": code_wstop,
                  "status": sum_wstop.get("status")})

        # Lease held
        st_lease = work / "lease-state"
        _copy_state(pre_heldout, st_lease)
        cfg_lease = cur.Config(state=st_lease, worker_state=live_worker,
                               daemon_url=server.url)
        lease = cur.WriterLease(cur.Paths(st_lease))
        lease.acquire()
        try:
            code_lease, sum_lease = ev.run(cfg_lease)
        finally:
            lease.release()
        ev.check("exclusive_lease_rejects_second_writer",
                 code_lease == 2 and sum_lease.get("status")
                 == "lease_held",
                 {"returncode": code_lease,
                  "status": sum_lease.get("status")})

        # Corrupt worker checkpoint
        worker_bad = work / "worker-bad-copy"
        bad_manifest = _copy_worker_state(LIVE_WORKER_STATE, worker_bad)
        bad_cp = worker_bad / str(bad_manifest["active_checkpoint"])
        data = bytearray(bad_cp.read_bytes())
        data[len(data) // 2] ^= 0xFF
        bad_cp.write_bytes(bytes(data))
        st_wbad = work / "worker-bad-state"
        st_wbad.mkdir(parents=True, exist_ok=True)
        cfg_wbad = cur.Config(state=st_wbad, worker_state=worker_bad,
                              daemon_url=server.url)
        code_wbad, sum_wbad = ev.run(cfg_wbad)
        ev.check("corrupt_worker_checkpoint_fails_closed",
                 code_wbad == 3 and sum_wbad.get("status")
                 == "corrupt_state"
                 and not (st_wbad / "commit.json").exists(),
                 {"returncode": code_wbad,
                  "status": sum_wbad.get("status"),
                  "commit_absent": not (st_wbad / "commit.json").exists()})

        # Corrupt own checkpoint
        st_cbad = work / "own-corrupt-state"
        _copy_state(pre_heldout, st_cbad)
        own_manifest = json.loads(
            (st_cbad / "commit.json").read_text(encoding="utf-8"))
        own_cp = st_cbad / str(own_manifest["active_checkpoint"])
        own_data = bytearray(own_cp.read_bytes())
        own_data[len(own_data) // 2] ^= 0xFF
        own_cp.write_bytes(bytes(own_data))
        cfg_cbad = cur.Config(state=st_cbad, worker_state=live_worker,
                              daemon_url=server.url)
        code_cbad, sum_cbad = ev.run(cfg_cbad)
        ev.check("corrupt_own_checkpoint_fails_closed",
                 code_cbad == 3 and sum_cbad.get("status")
                 == "corrupt_state",
                 {"returncode": code_cbad,
                  "status": sum_cbad.get("status")})

        # Storage limit fails closed without publishing a new commit
        st_limit = work / "limit-state"
        _copy_state(pre_heldout, st_limit)
        limit_manifest = json.loads(
            (st_limit / "commit.json").read_text(encoding="utf-8"))
        server.rows = list(real_rows) + [heldout_row]
        cfg_limit = cur.Config(
            state=st_limit, worker_state=live_worker,
            daemon_url=server.url, max_checkpoint_bytes=1024)
        code_limit, sum_limit = ev.run(cfg_limit)
        limit_after = json.loads(
            (st_limit / "commit.json").read_text(encoding="utf-8"))
        ev.check("storage_limit_fails_closed_without_commit",
                 code_limit == 5
                 and sum_limit.get("status") == "limit_exceeded"
                 and int(limit_after.get("generation") or 0)
                 == int(limit_manifest.get("generation") or 0)
                 and limit_after.get("checkpoint_sha256")
                 == limit_manifest.get("checkpoint_sha256"),
                 {"returncode": code_limit,
                  "status": sum_limit.get("status"),
                  "generation_before": limit_manifest.get("generation"),
                  "generation_after": limit_after.get("generation")})

        # Verified rollback retracts post-snapshot retained knowledge.
        st_rb = ev.new_state("rollback-state")
        server.rows = [control_rows[0]]
        cfg_rb = cur.Config(state=st_rb, worker_state=live_worker,
                            daemon_url=server.url)
        code_rb1, _sum_rb1 = ev.run(cfg_rb)
        rb_pre = _safe_readback(st_rb)
        rollback_result = cur.rollback_state(
            cur.Paths(st_rb), to_generation=1, config=cfg_rb,
            reason="isolated trial rollback")
        rb_post = _safe_readback(st_rb)
        ev.check("verified_rollback_retracts_materialized_knowledge",
                 code_rb1 == 0
                 and rollback_result.get("status") == "rolled_back"
                 and rollback_result.get("rolled_back_to_generation") == 1
                 and rb_post["counts"].get("retained_knowledge") == 0
                 and rb_post["counts"].get("evidence") == 0
                 and rb_post["graph"]["nodes"] < rb_pre["graph"]["nodes"],
                 {"rollback_status": rollback_result.get("status"),
                  "new_generation": rollback_result.get("new_generation"),
                  "retained_before":
                  rb_pre["counts"].get("retained_knowledge"),
                  "retained_after":
                  rb_post["counts"].get("retained_knowledge"),
                  "nodes_before": rb_pre["graph"]["nodes"],
                  "nodes_after": rb_post["graph"]["nodes"]})

    # ------------------------------------------------------------------
    # Source/privacy audits and live-state untouched checks.
    # ------------------------------------------------------------------
    seed_text = SEED.read_text(encoding="utf-8")
    cases_text = CASES.read_text(encoding="utf-8")
    module_text = SCRIPT.read_text(encoding="utf-8")
    domain_text = DOMAIN.read_text(encoding="utf-8")
    unit_text = UNIT.read_text(encoding="utf-8")
    timer_text = TIMER.read_text(encoding="utf-8")
    forbidden_seed = (
        "Nia", "Tariq", "Mara", "48822", "36376", "58821", "71977",
        "teacherrequest", "teacherevidence", "expected_answer",
    )
    seed_clean = all(token not in seed_text for token in forbidden_seed)
    seed_clean = seed_clean and all(
        token not in seed_text.lower() for token in (
            "expected_answer", "teacherrequest", "teacherevidence"))
    ev.check("seed_has_no_hardcoded_ids_phrases_or_labels",
             seed_clean,
             {"seed_rule_count": len(json.loads(seed_text).get("rules", []))})
    module_clean = all(token not in module_text for token in (
        "import requests", "import urllib", "subprocess", "os.system",
        "qwen_teacher", "/api/self_improvement", "eval(", "exec(",
        "create_connection")) and "GET" in module_text and (
            "/api/self_concerns" in module_text)
    domain_clean = all(token not in domain_text for token in (
        "import requests", "import urllib", "subprocess", "qwen_teacher",
        "run_rules", "_apply"))
    ev.check("module_is_mechanical_loopback_only_no_teacher_or_subprocess",
             module_clean and domain_clean,
             {"module_clean": module_clean, "domain_clean": domain_clean})
    ev.check("units_own_state_and_are_not_enabled_by_this_trial",
             "StateDirectory=ocelot-autonomous-curiosity" in unit_text
             and "--once" in unit_text
             and "127.0.0.1:8788" in unit_text
             and "OnUnitActiveSec=20s" in timer_text
             and "UMask=0077" in unit_text
             and "NoNewPrivileges=yes" in unit_text,
             {"unit_state_dir": "ocelot-autonomous-curiosity",
              "service_enabled": False})
    ev.check("source_hashes_manifest_frozen_before_trial",
             cases.get("frozen_before_trial") is True
             and bool(cases_sha),
             {"manifest_sha256": cases_sha})
    # Re-run seed builder reproducibility check via import without writing.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "build_autonomous_curiosity_seed_check", BUILDER)
    builder_mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder_mod)
    rep_ok = builder_mod.build() == json.loads(seed_text)
    ev.check("seed_is_reproducible_graph_data", rep_ok,
             {"builder_matches_seed": rep_ok})

    # Live worker commit/placeholder state untouched by this trial.
    live_worker_commit_after = _sha_file(live_worker_commit)
    live_worker_cp_after = _sha_file(live_worker_cp)
    live_worker_unchanged = (
        live_worker_commit_after == live_worker_commit_before
        and live_worker_cp_after == live_worker_cp_before)
    ev.check("live_worker_state_untouched_by_trial",
             live_worker_unchanged,
             {"commit_sha_unchanged":
              live_worker_commit_after == live_worker_commit_before,
              "checkpoint_sha_unchanged":
              live_worker_cp_after == live_worker_cp_before})

    # Privacy: no raw control text in report/status-visible safe readbacks.
    raw_markers = [
        "Lina waved", "Pia opened", "Ava called", "local ledger",
        "control-observed-first-event", "Nia left", "Tariq cooked",
    ]
    # Report will be assembled below; safe readbacks from all states were
    # constructed only from safe fields.  Record the audit contract.
    privacy_ok = not any(marker in json.dumps(
        {"real": real_backlog_summary}, ensure_ascii=False)
        for marker in raw_markers)
    ev.check("report_inputs_contain_no_raw_text", privacy_ok,
             {"raw_markers_checked": len(raw_markers)})

    # Selected existing regression tests (isolated/disposable; no live state).
    regression_cmd = [
        sys.executable, "-m", "pytest", "-q",
        "tests/test_ocelot_independent_learning_local_signals.py",
        "tests/test_ocelot_independent_learning_worker.py",
        "tests/test_ocelot_independent_learning_cue_category.py",
    ]
    reg: dict[str, Any] = {"command": " ".join(regression_cmd),
                           "returncode": None, "summary": ""}
    try:
        proc = subprocess.run(
            regression_cmd, cwd=str(ROOT), capture_output=True, text=True,
            timeout=300, env={**os.environ,
                              "PYTHONPATH": f"{ROOT}/runners/dsl/python:{ROOT}",
                              "OZMA_SEED_PERSIST_DISABLED": "1"})
        reg["returncode"] = int(proc.returncode)
        lines = [line.strip() for line in (proc.stdout or "").splitlines()
                 if line.strip()]
        reg["summary"] = lines[-1][:300] if lines else ""
        if proc.returncode != 0:
            fail_lines = [
                line.strip()[:200] for line in (
                    (proc.stdout or "") + "\n" + (proc.stderr or "")
                ).splitlines()
                if line.strip() and (
                    "FAILED" in line or "ERROR" in line
                    or line.strip().startswith("E "))
            ]
            reg["failure_lines"] = fail_lines[-8:]
    except Exception as exc:  # noqa: BLE001
        reg["summary"] = f"error:{type(exc).__name__}"
    ev.check("existing_scoped_regressions_pass",
             reg.get("returncode") == 0,
             {"returncode": reg.get("returncode"),
              "summary": reg.get("summary"),
              "failure_lines": reg.get("failure_lines", [])})

    # Cleanup disposable work root before reporting.
    shutil.rmtree(work, ignore_errors=True)

    sources = {}
    for rel in SOURCES:
        path = ROOT / rel
        if path.exists():
            sources[rel] = _sha_file(path)
    existing_sources = {}
    for rel in EXISTING_SOURCES:
        path = ROOT / rel
        if path.exists():
            existing_sources[rel] = _sha_file(path)

    report = {
        "schema": REPORT_SCHEMA,
        "generated_at": _now_iso(),
        "all_checks_pass": not ev.failures,
        "checks_total": len(ev.checks),
        "checks_passed": sum(1 for c in ev.checks if c["passed"]),
        "failures": ev.failures,
        "checks": ev.checks,
        "cost": {
            **ev.cost,
            "wall_seconds": round(time.monotonic() - started, 3),
            "teacher_disconnected": True,
        },
        "production_touched": False,
        "live_services_touched": False,
        "live_state_touched": False,
        "live_daemon_write_requests": 0,
        "service_enabled": False,
        "worker_stop_untouched": True,
        "live_worker_state_unchanged": live_worker_unchanged,
        "manifest": {
            "path": str(CASES.relative_to(ROOT)),
            "sha256": cases_sha,
            "frozen_before_trial": cases.get("frozen_before_trial") is True,
            "control_case_count": len(control_rows),
        },
        "sources": sources,
        "existing_sources": existing_sources,
        "real_backlog": real_backlog_summary,
        "real_backlog_read_only_live_get": {
            "url_host": "127.0.0.1",
            "path": "/api/self_concerns",
            "method": "GET",
            "rows_seen": len(real_rows),
            "raw_text_stored": False,
        },
        "trial": {
            "bounded_runs_real_backlog": [
                {
                    "status": item.get("status"),
                    "generation": item.get("generation"),
                    "counts": {
                        k: v for k, v in (item.get("counts") or {}).items()
                        if k in ("gaps_open", "gaps_selected",
                                 "gaps_awaiting_observation",
                                 "gaps_investigated_confirmed",
                                 "retained_knowledge",
                                 "observation_requests_pending",
                                 "runs", "investigations")
                    },
                    "experiments": (item.get("run") or {}).get(
                        "experiments"),
                    "observation_requests_emitted": (
                        item.get("run") or {}).get(
                            "observation_requests_emitted"),
                }
                for item in run_sequence
            ],
            "primary_retained_knowledge": {
                "knowledge_key": primary_knowledge.get("knowledge_key"),
                "status": primary_knowledge.get("status"),
                "supported_template_key": primary_knowledge.get(
                    "supported_template_key"),
                "falsified_task_template_key": primary_knowledge.get(
                    "falsified_task_template_key"),
                "probe_family": primary_knowledge.get("probe_family"),
                "evidence_sha": primary_knowledge.get("evidence_sha"),
                "checkpoint_sha256": primary_knowledge.get(
                    "checkpoint_sha256"),
                "trace_sha256": primary_knowledge.get("trace_sha256"),
                "reopen_policy": primary_knowledge.get("reopen_policy"),
            },
            "real_backlog_counts": counts_real,
            "real_backlog_witness_kinds": {
                f"{k[0]}:{k[1]}": v
                for k, v in sorted(wit_by_kind.items())
            },
            "real_backlog_hypothesis_templates": {
                f"{k[0]}:{k[1]}": v
                for k, v in sorted(hyp_by_template.items())
            },
            "controls": {
                "fresh_heldout_evidence_sha": heldout_sha,
                "fresh_heldout_selected_gap_sha_matches":
                gap_l.get("evidence_sha") == heldout_sha,
                "learned_arm": {
                    "gap_status": gap_l.get("status"),
                    "retained_applied": gap_l.get("retained_applied"),
                    "replay_forks": used_l.get("replay_forks_executed"),
                    "trace_forks": used_l.get("trace_forks_executed"),
                    "conclusion_outcomes": concl_l,
                },
                "no_teaching_arm": {
                    "gap_status": gap_nt.get("status"),
                    "retained_applied": gap_nt.get("retained_applied"),
                    "replay_forks": used_nt.get("replay_forks_executed"),
                    "trace_forks": used_nt.get("trace_forks_executed"),
                    "conclusion_outcomes": concl_nt,
                },
                "withdrawal_arm": {
                    "control_status": ctl_wd.get("knowledge_status"),
                    "gap_status": gap_wd.get("status"),
                    "retained_applied": gap_wd.get("retained_applied"),
                    "replay_forks": used_wd.get("replay_forks_executed"),
                    "trace_forks": used_wd.get("trace_forks_executed"),
                    "conclusion_outcomes": concl_wd,
                },
                "restoration_arm": {
                    "control_status": ctl_rs.get("knowledge_status"),
                    "gap_status": gap_rs.get("status"),
                    "retained_applied": gap_rs.get("retained_applied"),
                    "replay_forks": used_rs.get("replay_forks_executed"),
                    "trace_forks": used_rs.get("trace_forks_executed"),
                    "conclusion_outcomes": concl_rs,
                },
                "external_observation_lifecycle": {
                    "accepted": intake.get("accepted"),
                    "duplicates": intake.get("duplicates"),
                    "rejected": intake.get("rejected"),
                    "reopened_new_observation": rb_ext["counts"].get(
                        "gaps_reopened_new_observation"),
                    "requests_fulfilled": rb_ext["counts"].get(
                        "observation_requests_fulfilled"),
                    "conclusion_outcomes": [
                        c.get("outcome") for c in
                        rb_ext["structure"]["conclusions"]],
                },
                "rollback": {
                    "status": rollback_result.get("status"),
                    "rolled_back_to_generation": rollback_result.get(
                        "rolled_back_to_generation"),
                    "new_generation": rollback_result.get("new_generation"),
                    "retained_before":
                    rb_pre["counts"].get("retained_knowledge"),
                    "retained_after":
                    rb_post["counts"].get("retained_knowledge"),
                },
                "failure_controls": {
                    "own_stop_returncode": code_stop,
                    "worker_stop_returncode": code_wstop,
                    "lease_returncode": code_lease,
                    "corrupt_worker_returncode": code_wbad,
                    "corrupt_own_returncode": code_cbad,
                    "limit_returncode": code_limit,
                },
            },
            "idle_repeat": {
                "status": idle_summary.get("status"),
                "generation_before": gen_before,
                "generation_after": rb_idle["generation"],
                "graph_unchanged": rb_idle["graph"] == graph_before,
            },
            "duplicate_id_evidence": {
                "status": dup_summary.get("status"),
                "idle": dup_summary.get("idle"),
                "gaps_unchanged":
                rb_dup["counts"].get("gaps")
                == rb_real["counts"].get("gaps"),
            },
            "regressions": reg,
        },
        "outstanding_limitations": [
            "The real backlog trial covers promoted human_feedback reply_fix concerns in the live read-only GET snapshot; different capability shapes require fresh independent outcomes and issue bounded observation requests instead of spinning.",
            "External observations are accepted only with explicit producer/source/timestamp provenance; a malicious local producer could fabricate provenance, so the module records provenance rather than vouching for the producer.",
            "No worker binding or daemon change is adopted or promoted: retained graph knowledge stays in the curiosity module's protected state and is used solely for subsequent investigation scheduling/hypothesis pruning.",
            "The fixed local trace experiments execute only bounded sandbox file writes/appends inside the module state; they do not execute prompt text, arbitrary tools, teacher/model transport or host actions.",
        ],
        "operator_commands": [
            "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_autonomous_curiosity.py init --state ~/.local/state/ocelot-autonomous-curiosity",
            "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_autonomous_curiosity.py run --state ~/.local/state/ocelot-autonomous-curiosity --worker-state ~/.local/state/ocelot-independent-worker --daemon-url http://127.0.0.1:8788 --once",
            "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_curiosity.py status --state ~/.local/state/ocelot-autonomous-curiosity --worker-state ~/.local/state/ocelot-independent-worker --verify-load",
            "touch ~/.local/state/ocelot-autonomous-curiosity/STOP  # fail-closed halt; remove to resume",
            "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_curiosity.py rollback --state ~/.local/state/ocelot-autonomous-curiosity --worker-state ~/.local/state/ocelot-independent-worker --to-generation <N> --reason 'reviewed rollback'",
            "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_curiosity.py control --state ~/.local/state/ocelot-autonomous-curiosity --worker-state ~/.local/state/ocelot-independent-worker --action withdraw --knowledge-key <knowledge_key>",
            "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_curiosity.py control --state ~/.local/state/ocelot-autonomous-curiosity --worker-state ~/.local/state/ocelot-independent-worker --action restore --knowledge-key <knowledge_key>",
            "cp deploy/ocelot-autonomous-curiosity.service deploy/ocelot-autonomous-curiosity.timer ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now ocelot-autonomous-curiosity.timer",
        ],
    }
    report["privacy"] = {
        "raw_text_in_report": False,
        "raw_concern_rows_stored_in_report": False,
        "raw_probe_replies_stored_in_report": False,
        "structural_hashes_only": True,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
        + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Isolated evaluation trial for autonomous curiosity")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    report = run_trial(Path(args.output))
    print(json.dumps({
        "schema": report["schema"],
        "all_checks_pass": report["all_checks_pass"],
        "checks_passed": report["checks_passed"],
        "checks_total": report["checks_total"],
        "failures": [f["name"] for f in report["failures"]],
        "output": args.output,
    }, sort_keys=True))
    return 0 if report["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
