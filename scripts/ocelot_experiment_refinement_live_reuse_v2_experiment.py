#!/usr/bin/env python3
"""Forward-only isolated proof for additive live-reuse v2.

Everything runs on disposable copies of the reviewed live states.  No live
state, running service, unit, timer, prior report, checkpoint or outbox is
modified.  The primary forward path originates one genuinely new supported
real request in a copy of curiosity state (preserving all existing nodes),
runs the actual experiments module to produce a NEW plan and checkpoint, then
runs the forestalled production refinement command read from the unmodified
live.conf (which intentionally has no --heldout-key).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from substrate.world_adapter import WorldAdapter  # noqa: E402
import scripts.ocelot_autonomous_experiment_refinement as ref  # noqa: E402
from domains import autonomous_experiment_refinement as ar  # noqa: E402
from domains import experiment_refinement_live_reuse_v2 as lr2  # noqa: E402

LIVE_REF = Path.home() / ".local/state/ocelot-autonomous-experiment-refinement"
LIVE_WORK = Path.home() / ".local/state/ocelot-independent-worker"
LIVE_CUR = Path.home() / ".local/state/ocelot-autonomous-curiosity"
LIVE_EXP = Path.home() / ".local/state/ocelot-autonomous-experiments"
LIVE_CONF = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service.d/live.conf"
UNIT = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service"
TIMER = ROOT / "deploy/ocelot-autonomous-experiment-refinement.timer"
PRIOR_REPORT = ROOT / (
    "evaluation/reports/"
    "ocelot_experiment_refinement_live_reuse_20261219.json")
REPORT = ROOT / (
    "evaluation/reports/"
    "ocelot_experiment_refinement_live_reuse_v2_20261219.json")
SCHEMA = "ocelot.experiment_refinement_live_reuse_v2_evaluation.v1"

NEW_FILES = (
    "seeds/autonomous_experiment_refinement_live_reuse_v2.json",
    "tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py",
    "domains/experiment_refinement_live_reuse_v2.py",
    "scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py",
    "scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py",
    "tests/test_ocelot_experiment_refinement_live_reuse_v2.py",
    "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE_V2.md",
)
REFERENCED_EXISTING = (
    "seeds/autonomous_experiment_refinement.json",
    "tools/build_autonomous_experiment_refinement_seed.py",
    "domains/autonomous_experiment_refinement.py",
    "scripts/ocelot_autonomous_experiment_refinement.py",
    "scripts/ocelot_experiment_refinement_worker_probe.py",
    "scripts/ocelot_autonomous_experiments.py",
    "deploy/ocelot-autonomous-experiment-refinement.service",
    "deploy/ocelot-autonomous-experiment-refinement.service.d/isolation.conf",
    "deploy/ocelot-autonomous-experiment-refinement.service.d/live.conf",
    "deploy/ocelot-autonomous-experiment-refinement.timer",
    "seeds/autonomous_experiment_refinement_live_reuse.json",
    "tools/build_autonomous_experiment_refinement_live_reuse_seed.py",
    "domains/experiment_refinement_live_reuse.py",
    "scripts/ocelot_experiment_refinement_live_reuse_migrate.py",
    "scripts/ocelot_experiment_refinement_live_reuse_experiment.py",
    "tests/test_ocelot_experiment_refinement_live_reuse.py",
    "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT.md",
    "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE.md",
    "evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json",
)

INPUT_TEXT_TEMPLATE = (
    'In "the amber relay {tag} was logged before the cobalt relay was '
    'armed", which event happened first?'
)
CAPABILITY_KEY = json.dumps({
    "kind": "reply_fix", "multi_sentence": True, "question": True,
    "quoted": False, "source": "human_feedback",
}, sort_keys=True, separators=(",", ":"))
SHAPE_INSTANCE = {
    "kind": "reply_fix", "multi_sentence": True, "question": True,
    "quoted": False, "source": "human_feedback",
}


def _now_iso() -> str:
    import datetime as _dt
    return _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst, symlinks=False)
    for root, _dirs, files in os.walk(dst):
        with contextlib.suppress(OSError):
            os.chmod(root, 0o700)
        for name in files:
            with contextlib.suppress(OSError):
                os.chmod(Path(root) / name, 0o600)


def _live_snapshot() -> dict:
    out: dict[str, Any] = {}
    for label, root in (("refinement", LIVE_REF), ("worker", LIVE_WORK),
                        ("curiosity", LIVE_CUR),
                        ("experiments", LIVE_EXP)):
        entry: dict[str, Any] = {"stop_flag_present": (root / "STOP").exists()}
        commit = root / "commit.json"
        if commit.is_file():
            entry["commit_sha256"] = _sha_file(commit)
            with contextlib.suppress(Exception):
                m = json.loads(commit.read_text(encoding="utf-8"))
                entry["generation"] = m.get("generation")
                entry["checkpoint_sha256"] = str(
                    m.get("checkpoint_sha256") or "")
                rel = str(m.get("active_checkpoint") or "")
                if rel and (root / rel).is_file():
                    entry["active_checkpoint_sha256"] = _sha_file(root / rel)
        out[label] = entry
    for label, path in (("prior_report", PRIOR_REPORT),
                        ("unit", UNIT), ("timer", TIMER),
                        ("live_conf", LIVE_CONF)):
        if path.is_file():
            out[label] = {"sha256": _sha_file(path)}
    return out


def _production_command(state: Path, worker: Path, curiosity: Path,
                        experiments: Path,
                        source_root: Path) -> tuple[list[str], dict]:
    line = ""
    for raw in LIVE_CONF.read_text(encoding="utf-8").splitlines():
        if raw.strip().startswith("ExecStart="):
            line = raw.strip()[len("ExecStart="):]
    if not line:
        raise RuntimeError("live.conf ExecStart override missing")
    tokens = shlex.split(line)
    subs = {
        "%S/ocelot-autonomous-experiment-refinement": str(state),
        "%h/.local/state/ocelot-independent-worker": str(worker),
        "%h/.local/state/ocelot-autonomous-curiosity": str(curiosity),
        "%h/.local/state/ocelot-autonomous-experiments": str(experiments),
        "%h/ozma/ocelot": str(source_root),
    }
    cmd = []
    for tok in tokens:
        for key, value in subs.items():
            tok = tok.replace(key, value)
        cmd.append(tok)
    heldout_present = any(
        t == "--heldout-key" or t.startswith("--heldout-key=") for t in cmd)
    meta = {
        "service_source": str(LIVE_CONF.relative_to(ROOT)),
        "service_source_sha256": _sha_file(LIVE_CONF),
        "flags": [t for t in tokens if t.startswith("--")],
        "heldout_key_arg_present": heldout_present,
        "cwd_is_repo": True,
        "env_ozma_seed_persist_disabled": True,
        "env_pythonpath_set": True,
    }
    return cmd, meta


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _run_exact(state: Path, worker: Path, curiosity: Path,
               experiments: Path, *, timeout: int = 900) -> dict:
    cmd, meta = _production_command(
        state, worker, curiosity, experiments, ROOT)
    t0 = time.monotonic()
    proc = subprocess.run(
        cmd, cwd=str(ROOT), env=_env(), text=True, capture_output=True,
        timeout=int(timeout))
    elapsed = round(time.monotonic() - t0, 3)
    summary: dict = {}
    if proc.stdout.strip():
        with contextlib.suppress(Exception):
            summary = json.loads(proc.stdout)
    return {
        "code": int(proc.returncode),
        "status": summary.get("status"),
        "idle": summary.get("idle"),
        "committed": summary.get("committed"),
        "generation": summary.get("generation"),
        "checkpoint_sha256": summary.get("checkpoint_sha256"),
        "counts": summary.get("counts") or {},
        "forks_this_cycle": (summary.get("run") or {}).get(
            "forks_this_cycle"),
        "heldout_key": (summary.get("run") or {}).get("heldout_key"),
        "heldout": (summary.get("run") or {}).get("heldout"),
        "counters": summary.get("counters") or {},
        "error": summary.get("error"),
        "command_meta": meta,
        "wall_seconds": elapsed,
        "stderr_tail": ((proc.stderr or "")[-400:]
                        if proc.returncode not in (0, 4) else ""),
    }


def _run_cli(args: list[str], *, timeout: int = 600) -> dict:
    t0 = time.monotonic()
    proc = subprocess.run(
        [sys.executable] + args, cwd=str(ROOT), env=_env(), text=True,
        capture_output=True, timeout=int(timeout))
    out: dict = {}
    if proc.stdout.strip():
        with contextlib.suppress(Exception):
            out = json.loads(proc.stdout)
    return {"code": int(proc.returncode), "out": out,
            "wall_seconds": round(time.monotonic() - t0, 3),
            "stderr_tail": ((proc.stderr or "")[-300:]
                            if proc.returncode != 0 else "")}


def _control(state: Path, action: str, method_key: str,
             event_key: str) -> dict:
    return _run_cli([
        "scripts/ocelot_autonomous_experiment_refinement.py", "control",
        "--state", str(state), "--action", action,
        "--method-key", method_key, "--event-key", event_key])


def _migration_cli(state: Path, *, allow_live: bool = False) -> dict:
    args = [
        "scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py",
        "migrate", "--state", str(state)]
    if allow_live:
        args.append("--allow-live-state")
    return _run_cli(args, timeout=300)


def _load_state(state: Path) -> dict:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        return {
            "manifest": manifest,
            "counts": ar.graph_counts(agent),
            "v2_counts": lr2.counts(agent),
            "methods": lr2.method_rows(agent),
            "decisions": lr2.decision_rows(agent),
            "problems": lr2.problem_rows(agent),
            "designs": lr2.design_rows(agent),
            "diagnoses": lr2.diagnosis_rows(agent),
            "observations": lr2.observation_rows(agent),
            "requests": lr2.request_rows(agent),
            "plans": lr2.plan_rows(agent),
            "outcomes": ar.outcome_rows(agent),
            "handoffs": ar.handoff_rows(agent),
            "gamma": ref._verify_gamma_composition(agent),
            "outbox_records": (
                sum(1 for line in
                    paths.observations.read_text(encoding="utf-8").splitlines()
                    if line.strip())
                if paths.observations.exists() else 0),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _exp_state(exp: Path) -> dict:
    loaded = ref.load_experiments_state(exp, max_bytes=64 * 1024 * 1024)
    return {
        "manifest": loaded["manifest"],
        "checkpoint_sha256": loaded["checkpoint_sha256"],
        "subjects": loaded["subjects"],
        "plans": loaded["plans"],
        "outcomes": loaded["outcomes"],
        "cases": loaded["cases"],
        "handoffs": loaded["handoffs"],
    }


def _safe_problem(prob: dict) -> dict:
    keys = (
        "problem_key", "subject_key", "plan_key", "family_key", "probe_kind",
        "scope", "status", "worker_sha256", "guards_complete", "guards_ok",
        "scoring_observed", "trace_verified", "selection_status",
        "selected_design_key", "reuse2_gate_done", "reuse2_phase",
        "reuse2_status", "reuse2_method_key", "reuse2_selected_design_key",
        "reuse2_diagnostic_gain", "reuse2_task_success_inferred",
        "reuse2_outcome_key", "reuse2_completed", "reuse2_failure_handled",
        "reuse2_failed_method_key", "reuse2_no_applicable_reason")
    return {k: prob.get(k) for k in keys}


def _safe_designs(rows: list[dict]) -> list[dict]:
    keys = (
        "design_key", "problem_key", "operation_key", "axis_kind",
        "form_key", "scoring_mode", "signature_stamped", "selected",
        "executable", "executed", "judged", "exact_pass", "reply_present",
        "false_positive", "forbidden_effects", "form_control_pass",
        "form_reversal_pass", "guards_ok", "scoring_specific",
        "discriminating", "reuse2_gated", "reuse2_gate_reason",
        "reuse2_released", "reuse2_deferred", "reuse2_selected",
        "reuse2_selection_reason", "status")
    return [{k: d.get(k) for k in keys} for d in rows]


def _safe_decision(row: dict) -> dict:
    keys = (
        "decision_key", "problem_key", "subject_key", "design_key",
        "operation_key", "method_key", "method_kind", "evidence_first",
        "evidence_second", "method_validation_reason",
        "method_worker_sha256", "source_worker_sha256",
        "method_experiments_sha256", "source_experiments_sha256",
        "upstream_experiments_delta", "base_global_stale_guard_preserved",
        "relevant_evidence_disjoint", "response_free_pre_measurement",
        "phase", "selection_basis", "design_observations_at_selection",
        "calibration_cost_probes", "guard_cost_probes",
        "scoring_cost_probes", "design_candidates_total",
        "matched_candidates", "status", "provenance")
    return {k: row.get(k) for k in keys}


def _safe_diagnosis(row: dict) -> dict:
    keys = (
        "diagnosis_key", "subject_key", "classification", "category",
        "reason_key", "status", "testability_established",
        "feedback_eligible", "original_failure_preserved", "problem_key",
        "v2_method_guided_deferral", "missing_observation")
    return {k: row.get(k) for k in keys}


def _outcome_map(rows: list[dict]) -> dict:
    return {str(o.get("outcome_key") or ""): {
        k: o.get(k) for k in (
            "outcome_key", "subject_key", "verdict", "original_verdict",
            "guard_quarantined", "guard_control_gate", "guard_reason",
            "reason_key", "positive_passes", "positive_total",
            "control_passes", "control_total", "false_positives",
            "forbidden_effects", "worker_sha256")}
        for o in rows}


def _obs_counts(rows: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for row in rows:
        kind = str(row.get("probe_kind") or "")
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


def _problem_for(rows: dict, subject_key: str) -> dict:
    return next(
        (p for p in rows["problems"] if p.get("subject_key") == subject_key),
        {})


def _designs_for(rows: dict, problem_key: str) -> list[dict]:
    return [d for d in rows["designs"]
            if d.get("problem_key") == problem_key]


def _obs_for(rows: dict, problem_key: str) -> list[dict]:
    return [o for o in rows["observations"]
            if o.get("problem_key") == problem_key]


def _decisions_for(rows: dict, problem_key: str) -> list[dict]:
    return [d for d in rows["decisions"]
            if d.get("problem_key") == problem_key]


def _diagnosis_for(rows: dict, subject_key: str) -> dict:
    return next(
        (d for d in rows["diagnoses"]
         if d.get("subject_key") == subject_key), {})


def _method_by_key(rows: dict, method_key: str) -> dict:
    return next((m for m in rows["methods"]
                 if m.get("method_key") == method_key), {})


def _find_adopted_and_competing(rows: dict) -> tuple[dict, dict]:
    adopted = [
        m for m in rows["methods"]
        if m.get("kind") == "derived_correct"
        and (m.get("adoption_reason")
             or m.get("v2_reuse_valid") == 1.0)
        and m.get("reuse2_plan_method") is None]
    # Use persisted adoption_reason / kind, not status (base may stale it).
    adopted = [
        m for m in rows["methods"]
        if m.get("kind") == "derived_correct"
        and str(m.get("adoption_reason") or "")]
    competing = [
        m for m in rows["methods"] if m.get("kind") == "derived_competing"]
    if not adopted or not competing:
        raise RuntimeError("expected adopted correct and competing methods")
    return adopted[0], competing[0]


def _template_covers(template: Any, signature: dict) -> bool:
    if not isinstance(template, dict):
        return False
    for key, value in template.items():
        wild = False
        if value == "·?·":
            wild = True
        elif isinstance(value, (list, tuple)) and (
                list(value) == ["·?·"] or tuple(value) == ("·?·",)):
            wild = True
        if wild:
            continue
        if signature.get(key) != value:
            return False
    return True


def _expected_covered_designs(rows: dict, method: dict,
                              problem_key: str) -> list[str]:
    template = None
    # read template from method row is omitted by domain rows; load via state
    # helper supplied separately (see _covered_designs_from_agent).
    return []


def _covered_designs_from_agent(state: Path, method_key: str,
                                problem_key: str) -> list[str]:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        template = None
        for n in agent.s.nodes(ar.METHOD_TYPE):
            a = agent.s.node(n).get("attrs") or {}
            if str(a.get("method_key") or "") == method_key:
                template = a.get("template")
                break
        covered = []
        for n in agent.s.nodes(ar.DESIGN_TYPE):
            a = agent.s.node(n).get("attrs") or {}
            if str(a.get("problem_key") or "") != problem_key:
                continue
            if not float(a.get("signature_stamped") or 0.0):
                continue
            if _template_covers(template, a.get("signature") or {}):
                covered.append(str(a.get("design_key") or ""))
        covered.sort()
        return covered
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _origin_requests(cur: Path, tag_base: str, count: int, *,
                     sort_mode: str, isolate_existing: bool = False) -> dict:
    manifest_path = cur / "commit.json"
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    ck = cur / str(man["active_checkpoint"])
    agent = WorldAdapter.load(str(ck))
    old_request_keys: list[str] = []
    old_evidence_count = 0
    isolated = 0
    created: list[dict] = []
    try:
        for n in agent.s.nodes("CuriosityObservationRequest"):
            a = agent.s.node(n).get("attrs") or {}
            key = str(a.get("request_key") or "")
            if key:
                old_request_keys.append(key)
            if isolate_existing and str(a.get("status") or "") == "pending":
                agent.inner.set_attr(n, "status",
                                     "isolated_previously_projected_control")
                isolated += 1
        old_evidence_count = sum(
            1 for n in agent.s.nodes("CuriosityEvidence")
            if agent.s.has_node(n))
        existing_keys = set(old_request_keys)
        n_try = 0
        while len(created) < int(count):
            tag = f"{tag_base}_{n_try}"
            n_try += 1
            text = INPUT_TEXT_TEMPLATE.format(tag=tag)
            ev_sha = _sha_bytes(text.encode("utf-8"))
            gap_key = f"gap:{ev_sha}:{CAPABILITY_KEY}"
            req_key = f"req:{gap_key}"
            subject_key = "subj:" + _sha_bytes(req_key.encode("utf-8"))[:32]
            if sort_mode == "low":
                if subject_key[5] != "0":
                    continue
            elif sort_mode == "high":
                if subject_key[5] != "f":
                    continue
            if req_key in existing_keys:
                continue
            ev = agent.s.add_node("CuriosityEvidence", {
                "evidence_sha": ev_sha, "input_text": text,
                "kind": "reply_fix", "source": "human_feedback",
                "status": "promoted", "promoted_count": 1,
                "capability_key": CAPABILITY_KEY, "content_sha": ev_sha,
                "has_input": 1.0, "shape_instance": SHAPE_INSTANCE,
                "provenance": "new_supported_request_origin_v2"})
            agent.inner.add_edge_unchecked(
                agent.agent, "has_curiosity_evidence", ev)
            gap = agent.s.add_node("CuriosityGap", {
                "gap_key": gap_key, "evidence_sha": ev_sha,
                "capability_key": CAPABILITY_KEY,
                "shape_instance": SHAPE_INSTANCE,
                "status": "awaiting_observation", "concern_kind": "reply_fix",
                "source_kind": "human_feedback",
                "provenance": "new_supported_request_origin_v2"})
            agent.inner.add_edge_unchecked(
                agent.agent, "has_curiosity_gap", gap)
            agent.inner.add_edge_unchecked(gap, "about_evidence", ev)
            req = agent.s.add_node("CuriosityObservationRequest", {
                "request_key": req_key, "gap_key": gap_key,
                "evidence_sha": ev_sha, "capability_key": CAPABILITY_KEY,
                "requested_observation":
                    "independent_task_outcome_for_capability_shape",
                "discriminating_dimension":
                    "behavior_not_observable_by_local_typed_extraction",
                "status": "pending",
                "provenance": "new_supported_request_origin_v2"})
            agent.inner.add_edge_unchecked(
                agent.agent, "has_curiosity_observation_request", req)
            agent.inner.add_edge_unchecked(gap, "requests_observation", req)
            created.append({
                "tag": tag, "evidence_sha": ev_sha, "gap_key": gap_key,
                "request_key": req_key, "subject_key": subject_key,
                "capability_key": CAPABILITY_KEY})
            existing_keys.add(req_key)
        new_gen = int(man.get("generation") or 0) + 1
        rel = f"checkpoints/gen-{new_gen:06d}.save"
        new_path = cur / rel
        agent.save(str(new_path))
        data = new_path.read_bytes()
        csha = _sha_bytes(data)
        graph = {
            "nodes": int(agent.s.node_count()),
            "edges": int(agent.s.edge_count()),
            "rules": int(len(agent.inner.export_rules())),
        }
        new_man = dict(man)
        new_man.update({
            "generation": new_gen,
            "phase": "cycle",
            "label": "origin_new_supported_requests_v2",
            "active_checkpoint": rel,
            "checkpoint_sha256": csha,
            "checkpoint_bytes": len(data),
            "graph": graph,
        })
        snaps = list(man.get("snapshots") or [])
        snaps.append({
            "generation": new_gen, "phase": "cycle",
            "label": "origin_new_supported_requests_v2",
            "file": rel, "sha256": csha, "bytes": len(data),
            "nodes": graph["nodes"], "edges": graph["edges"],
            "rules": graph["rules"], "created_at": _now_iso(),
        })
        new_man["snapshots"] = snaps
        manifest_path.write_text(
            json.dumps(new_man, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
    finally:
        agent.close()
    all_req_keys = old_request_keys + [r["request_key"] for r in created]
    return {
        "before_generation": int(man.get("generation") or 0),
        "before_checkpoint_sha256": str(man.get("checkpoint_sha256") or ""),
        "after_generation": int(new_man["generation"]),
        "after_checkpoint_sha256": str(new_man["checkpoint_sha256"]),
        "old_request_keys": sorted(old_request_keys),
        "all_request_keys": sorted(all_req_keys),
        "old_requests_preserved": sorted(old_request_keys) == sorted(
            set(old_request_keys) & set(all_req_keys)),
        "old_evidence_count": old_evidence_count,
        "new_evidence_count": old_evidence_count + len(created),
        "isolated_existing_pending": isolated,
        "created": created,
    }


def _run_experiments(state: Path, curiosity: Path, worker: Path, *,
                     timeout: int = 300) -> dict:
    before = _exp_state(state)
    t0 = time.monotonic()
    proc = subprocess.run([
        sys.executable, "scripts/ocelot_autonomous_experiments.py", "run",
        "--state", str(state), "--curiosity-state", str(curiosity),
        "--worker-state", str(worker), "--source-root", str(ROOT),
        "--max-forks-per-run", "32", "--once",
    ], cwd=str(ROOT), env=_env(), text=True, capture_output=True,
        timeout=int(timeout))
    summary: dict = {}
    if proc.stdout.strip():
        with contextlib.suppress(Exception):
            summary = json.loads(proc.stdout)
    after = _exp_state(state)
    return {
        "code": int(proc.returncode),
        "status": summary.get("status"),
        "committed": summary.get("committed"),
        "idle": summary.get("idle"),
        "generation": summary.get("generation"),
        "wall_seconds": round(time.monotonic() - t0, 3),
        "stderr_tail": ((proc.stderr or "")[-300:]
                        if proc.returncode != 0 else ""),
        "before_generation": int(before["manifest"].get("generation") or 0),
        "before_checkpoint_sha256": str(before["checkpoint_sha256"]),
        "after_generation": int(after["manifest"].get("generation") or 0),
        "after_checkpoint_sha256": str(after["checkpoint_sha256"]),
        "before_plan_keys": sorted(
            str(p.get("plan_key") or "") for p in before["plans"]),
        "after_plan_keys": sorted(
            str(p.get("plan_key") or "") for p in after["plans"]),
        "before_subject_keys": sorted(
            str(s.get("subject_key") or "") for s in before["subjects"]),
        "after_subject_keys": sorted(
            str(s.get("subject_key") or "") for s in after["subjects"]),
        "before_outcome_keys": sorted(
            str(o.get("outcome_key") or "") for o in before["outcomes"]),
        "after_outcome_keys": sorted(
            str(o.get("outcome_key") or "") for o in after["outcomes"]),
        "after_plans": after["plans"],
        "after_subjects": after["subjects"],
        "cases_executed": (summary.get("run") or {}).get("cases_executed"),
    }


def _exp_plan_for_subject(exp: Path, subject_key: str) -> list[dict]:
    loaded = _exp_state(exp)
    out = []
    for plan in loaded["plans"]:
        if str(plan.get("subject_key") or "") == subject_key:
            out.append({
                k: plan.get(k) for k in (
                    "plan_key", "subject_key", "family_key", "probe_kind",
                    "revision_key", "status", "oracle_status",
                    "worker_checkpoint_sha256", "evidence_sha")})
    return out


def _mutate_state(state: Path, label: str, mutator) -> dict:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        info = mutator(agent)
        manifest = ref._commit_generation(
            agent, paths, manifest, config=ref.Config(state=state),
            label=label, phase="fixture")
        return {
            "info": info, "generation": int(manifest.get("generation") or 0),
            "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _find_node(agent: Any, node_type: str, key: str, value: Any):
    for n in agent.s.nodes(node_type):
        if not agent.s.has_node(n):
            continue
        a = agent.s.node(n).get("attrs") or {}
        if str(a.get(key) or "") == str(value):
            return n, a
    return None, {}


def _mutator_disable_methods(agent: Any) -> dict:
    disabled = []
    for n in list(agent.s.nodes(ar.METHOD_TYPE)):
        if not agent.s.has_node(n):
            continue
        a = agent.s.node(n).get("attrs") or {}
        disabled.append(str(a.get("method_key") or ""))
        agent.inner.set_attr(n, "status", "rejected")
        agent.inner.set_attr(n, "adoption_reason", "")
        agent.inner.set_attr(n, "v2_activated", 0.0)
        agent.inner.set_attr(n, "v2_withdrawn", 1.0)
        agent.inner.set_attr(n, "rejection_reason",
                            "no_method_control_disabled")
    return {"disabled_method_keys": sorted(disabled)}


def _evidence_first_info(state: Path, method_key: str) -> dict:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        _, ma = _find_node(agent, ar.METHOD_TYPE, "method_key", method_key)
        ev_key = str(ma.get("evidence_first") or "")
        _, ev = _find_node(agent, ar.DESIGN_TYPE, "design_key", ev_key)
        return {
            "method_key": method_key,
            "evidence_first": ev_key,
            "evidence_second": str(ma.get("evidence_second") or ""),
            "evidence_problem_key": str(ev.get("problem_key") or ""),
            "evidence_subject_key": str(ev.get("subject_key") or ""),
            "evidence_form_key": str(ev.get("form_key") or ""),
            "evidence_operation_key": str(ev.get("operation_key") or ""),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _mutator_invalidate_calibration(ev_info: dict):
    def mutate(agent: Any) -> dict:
        n, a = _find_node(agent, ar.CALIB_TYPE, "problem_key",
                          ev_info["evidence_problem_key"])
        # Find specifically the evidence form/arm control.
        target = None
        for c in agent.s.nodes(ar.CALIB_TYPE):
            ca = agent.s.node(c).get("attrs") or {}
            if (str(ca.get("problem_key") or "") ==
                    ev_info["evidence_problem_key"]
                    and str(ca.get("form_key") or "") ==
                    ev_info["evidence_form_key"]
                    and str(ca.get("arm") or "") == "control"):
                target = c
                a = ca
                break
        if target is None:
            raise RuntimeError("evidence calibration control probe missing")
        old = a.get("pass")
        agent.inner.set_attr(target, "pass", 0.0)
        return {"probe_key": str(a.get("probe_key") or ""),
                "old_pass": old, "new_pass": 0.0}
    return mutate


def _mutator_invalidate_guard(ev_info: dict):
    def mutate(agent: Any) -> dict:
        target = None
        a = {}
        for g in agent.s.nodes(ar.GUARD_TYPE):
            ga = agent.s.node(g).get("attrs") or {}
            if (str(ga.get("problem_key") or "") ==
                    ev_info["evidence_problem_key"]
                    and str(ga.get("kind") or "") == "sham"):
                target = g
                a = ga
                break
        if target is None:
            raise RuntimeError("evidence guard probe missing")
        old = a.get("pass")
        agent.inner.set_attr(target, "pass", 0.0)
        return {"probe_key": str(a.get("probe_key") or ""),
                "old_pass": old, "new_pass": 0.0}
    return mutate


def _mutator_invalidate_operation(ev_info: dict):
    def mutate(agent: Any) -> dict:
        target, a = _find_node(
            agent, ar.OP_TYPE, "operation_key",
            ev_info["evidence_operation_key"])
        if target is None:
            raise RuntimeError("evidence operation missing")
        old = a.get("has_sham")
        agent.inner.set_attr(target, "has_sham", 0.0)
        return {"operation_key": ev_info["evidence_operation_key"],
                "field": "has_sham", "old": old, "new": 0.0}
    return mutate


def _mutator_invalidate_evidence_design(ev_info: dict):
    def mutate(agent: Any) -> dict:
        target, a = _find_node(
            agent, ar.DESIGN_TYPE, "design_key",
            ev_info["evidence_first"])
        if target is None:
            raise RuntimeError("evidence design missing")
        old = a.get("exact_pass")
        agent.inner.set_attr(target, "exact_pass", 0.0)
        agent.inner.set_attr(target, "judged", 1.0)
        return {"design_key": ev_info["evidence_first"],
                "field": "exact_pass", "old": old, "new": 0.0}
    return mutate


def _make_worker_changed(src: Path, dst: Path) -> dict:
    _copy_tree(src, dst)
    manifest_path = dst / "commit.json"
    man = json.loads(manifest_path.read_text(encoding="utf-8"))
    active_rel = str(man.get("active_checkpoint") or "")
    active = dst / active_rel
    agent = WorldAdapter.load(str(active))
    try:
        marker = agent.s.add_node("WorkerControlMarkerV2", {
            "provenance": "disposable_changed_worker_control_fixture",
            "marker": "new_worker_generation",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_worker_control_marker", marker)
        marker_node = int(getattr(marker, "value", marker))
        new_gen = int(man.get("generation") or 0) + 1
        rel = f"checkpoints/gen-{new_gen:06d}.save"
        new_path = dst / rel
        agent.save(str(new_path))
        data = new_path.read_bytes()
        sha = _sha_bytes(data)
        graph = {
            "nodes": int(agent.s.node_count()),
            "edges": int(agent.s.edge_count()),
            "rules": int(len(agent.inner.export_rules())),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()
    new_man = dict(man)
    new_man.update({
        "generation": new_gen,
        "phase": "cycle",
        "label": "changed_worker_control_generation",
        "active_checkpoint": rel,
        "checkpoint_sha256": sha,
        "checkpoint_bytes": len(data),
        "graph": graph,
    })
    snaps = list(man.get("snapshots") or [])
    snaps.append({
        "generation": new_gen, "phase": "cycle",
        "label": "changed_worker_control_generation",
        "file": rel, "sha256": sha, "bytes": len(data),
        "nodes": graph["nodes"], "edges": graph["edges"],
        "rules": graph["rules"], "created_at": _now_iso(),
    })
    new_man["snapshots"] = snaps
    manifest_path.write_text(
        json.dumps(new_man, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    return {"generation": new_gen, "active_checkpoint": rel,
            "checkpoint_sha256": sha, "checkpoint_bytes": len(data),
            "graph": graph, "marker_node": marker_node}


def _prepare_arm(tmp: Path, name: str, ref_src: Path,
                 up_src: Path) -> tuple[Path, Path, Path]:
    root = tmp / name
    ref_dir = root / "refinement"
    up_dir = root / "upstream"
    _copy_tree(ref_src, ref_dir)
    for sub in ("worker", "curiosity", "experiments"):
        _copy_tree(up_src / sub, up_dir / sub)
    return root, ref_dir, up_dir


def _run_arm(tmp: Path, name: str, ref_src: Path, up_src: Path,
             *, timeout: int = 900) -> tuple[dict, dict, Path, Path]:
    root, ref_dir, up_dir = _prepare_arm(tmp, name, ref_src, up_src)
    run = _run_exact(
        ref_dir, up_dir / "worker", up_dir / "curiosity",
        up_dir / "experiments", timeout=timeout)
    loaded = _load_state(ref_dir)
    return run, loaded, ref_dir, up_dir


def _forward_summary(new_req: dict, exp_before_after: dict,
                     loaded: dict, run: dict, state_dir: Path,
                     method_key: str) -> dict:
    sk = new_req["subject_key"]
    prob = _problem_for(loaded, sk)
    pk = str(prob.get("problem_key") or "")
    designs = _designs_for(loaded, pk)
    obs = _obs_for(loaded, pk)
    decisions = _decisions_for(loaded, pk)
    decision = decisions[0] if decisions else {}
    diag = _diagnosis_for(loaded, sk)
    selected = next(
        (d for d in designs if float(d.get("selected") or 0) == 1.0), {})
    unselected = [d for d in designs
                  if float(d.get("selected") or 0) != 1.0]
    covered = _covered_designs_from_agent(state_dir, method_key, pk)
    obs_by_kind = _obs_counts(obs)
    baseline_refresh_forks = max(
        0, int(run["forks_this_cycle"] or 0) - sum(obs_by_kind.values()))
    return {
        "new_request": {
            "evidence_sha": new_req["evidence_sha"],
            "gap_key": new_req["gap_key"],
            "request_key": new_req["request_key"],
            "subject_key": sk,
        },
        "experiments": {
            "before_generation": exp_before_after["before_generation"],
            "after_generation": exp_before_after["after_generation"],
            "before_checkpoint_sha256":
                exp_before_after["before_checkpoint_sha256"],
            "after_checkpoint_sha256":
                exp_before_after["after_checkpoint_sha256"],
            "old_plans_preserved": set(exp_before_after["before_plan_keys"])
                <= set(exp_before_after["after_plan_keys"]),
            "new_plan_keys": sorted(
                set(exp_before_after["after_plan_keys"])
                - set(exp_before_after["before_plan_keys"])),
            "old_outcomes_preserved": set(
                exp_before_after["before_outcome_keys"])
                <= set(exp_before_after["after_outcome_keys"]),
        },
        "run": {
            "code": run["code"], "status": run["status"],
            "committed": run["committed"], "idle": run["idle"],
            "forks": run["forks_this_cycle"],
            "generation": run["generation"],
            "heldout_key": run["heldout_key"], "heldout": run["heldout"],
            "command_meta": run["command_meta"],
            "wall_seconds": run["wall_seconds"],
            "baseline_refresh_forks": baseline_refresh_forks,
            "baseline_refresh_forks_total":
                run["counters"].get("baseline_refresh_forks"),
        },
        "problem": _safe_problem(prob),
        "decision": _safe_decision(decision),
        "selected_design": _safe_designs([selected])[0] if selected else {},
        "covered_design_keys": covered,
        "covered_lexicographic_first": covered[0] if covered else None,
        "designs": _safe_designs(designs),
        "observations_by_kind": obs_by_kind,
        "selected_design_observation_count": sum(
            1 for o in obs
            if o.get("probe_kind") == "design"
            and str(o.get("probe_key") or "")
            == str(selected.get("design_key") or "")),
        "unselected_design_observation_count": sum(
            1 for o in obs
            if o.get("probe_kind") == "design"
            and str(o.get("probe_key") or "")
            != str(selected.get("design_key") or "")),
        "diagnosis": _safe_diagnosis(diag),
        "unselected_designs_deferred_unmeasured": (
            bool(unselected) and all(
                float(d.get("selected") or 0) == 0.0
                and float(d.get("executed") or 0) == 0.0
                and float(d.get("judged") or 0) == 0.0
                and float(d.get("reuse2_deferred") or 0) == 1.0
                for d in unselected)),
        "handoffs": len(loaded["handoffs"]),
        "outbox_records": loaded["outbox_records"],
        "feedback_eligible_diagnoses": sum(
            1 for d in loaded["diagnoses"]
            if float(d.get("feedback_eligible") or 0) > 0),
    }


def _original_path_summary(loaded: dict, run: dict, subject_key: str) -> dict:
    prob = _problem_for(loaded, subject_key)
    pk = str(prob.get("problem_key") or "")
    designs = _designs_for(loaded, pk)
    obs = _obs_for(loaded, pk)
    diag = _diagnosis_for(loaded, subject_key)
    return {
        "run": {
            "code": run["code"], "status": run["status"],
            "committed": run["committed"], "idle": run["idle"],
            "forks": run["forks_this_cycle"],
            "generation": run["generation"],
            "heldout_key": run["heldout_key"],
            "command_meta": run["command_meta"],
        },
        "problem": _safe_problem(prob),
        "designs": _safe_designs(designs),
        "all_designs_executed_judged": bool(designs) and all(
            float(d.get("executed") or 0) == 1.0
            and float(d.get("judged") or 0) == 1.0
            for d in designs),
        "design_observation_count": sum(
            1 for o in obs if o.get("probe_kind") == "design"),
        "observations_by_kind": _obs_counts(obs),
        "decisions": len(_decisions_for(loaded, pk)),
        "diagnosis": _safe_diagnosis(diag),
        "handoffs": len(loaded["handoffs"]),
        "feedback_eligible_diagnoses": sum(
            1 for d in loaded["diagnoses"]
            if float(d.get("feedback_eligible") or 0) > 0),
    }


def build_report() -> dict:
    started = time.monotonic()
    live_before = _live_snapshot()
    prior_report_sha_before = (
        _sha_file(PRIOR_REPORT) if PRIOR_REPORT.is_file() else "")
    tmp = Path(tempfile.mkdtemp(prefix="ocelot-live-reuse-v2-trial-"))
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    report: dict[str, Any] = {
        "schema": SCHEMA,
        "version": "2.0.0",
        "generated_at": _now_iso(),
        "run_scope": "disposable_copies_only",
        "live_state_touched": False,
        "live_services_touched": False,
        "production_touched": False,
        "service_enabled_unchanged": True,
    }
    try:
        # Copy protected live state read-only into disposable worktree.
        base_ref = tmp / "base/refinement"
        base_up = tmp / "base/upstream"
        _copy_tree(LIVE_REF, base_ref)
        for sub, src in (("worker", LIVE_WORK), ("curiosity", LIVE_CUR),
                         ("experiments", LIVE_EXP)):
            _copy_tree(src, base_up / sub)
        base_loaded = _load_state(base_ref)
        base_exp = _exp_state(base_up / "experiments")
        base_methods = base_loaded["methods"]
        adopted_live, competing_live = _find_adopted_and_competing(base_loaded)
        adopted_key = str(adopted_live.get("method_key") or "")
        competing_key = str(competing_live.get("method_key") or "")
        base_outcomes = _outcome_map(base_loaded["outcomes"])
        base_diagnoses = {
            str(d.get("subject_key") or ""): _safe_diagnosis(d)
            for d in base_loaded["diagnoses"]}
        base_requests = {
            str(r.get("subject_key") or ""): r for r in base_loaded["requests"]}
        base_problems = {
            str(p.get("problem_key") or ""): _safe_problem(p)
            for p in base_loaded["problems"]}
        base_designs = {
            str(d.get("design_key") or ""): d for d in base_loaded["designs"]}
        ev_info = _evidence_first_info(base_ref, adopted_key)

        # ---- 1. migration on unmigrated gen-2 copy ----
        mig_state = tmp / "migration/state"
        _copy_tree(base_ref, mig_state)
        mig1 = _migration_cli(mig_state)
        mig2 = _migration_cli(mig_state)
        mig_status = _run_cli([
            "scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py",
            "status", "--state", str(mig_state)])
        mig_loaded = _load_state(mig_state)
        mig_stop_state = tmp / "migration/stop_state"
        _copy_tree(base_ref, mig_stop_state)
        (mig_stop_state / "STOP").touch()
        mig_stop = _migration_cli(mig_stop_state)
        (mig_stop_state / "STOP").unlink()
        mig_lease_state = tmp / "migration/lease_state"
        _copy_tree(base_ref, mig_lease_state)
        lock_fd = os.open(str(mig_lease_state / "refinement.lock"),
                          os.O_RDWR | os.O_CREAT, 0o600)
        import fcntl as _fcntl
        _fcntl.flock(lock_fd, _fcntl.LOCK_EX | _fcntl.LOCK_NB)
        try:
            mig_lease = _migration_cli(mig_lease_state)
        finally:
            _fcntl.flock(lock_fd, _fcntl.LOCK_UN)
            os.close(lock_fd)
        rb_state = tmp / "migration/rollback_state"
        _copy_tree(mig_state, rb_state)
        prev_gen = int((mig1.get("out") or {}).get("previous_generation") or 0)
        rb = _run_cli([
            "scripts/ocelot_autonomous_experiment_refinement.py", "rollback",
            "--state", str(rb_state), "--to-generation", str(prev_gen),
            "--reason", "trial v2 rollback pre-migration"])
        rb_loaded = _load_state(rb_state)
        remig = _migration_cli(rb_state)
        # explicit refusal without --allow-live-state on default live path
        mig_default = _migration_cli(LIVE_REF)
        migration_section = {
            "first": {
                k: (mig1.get("out") or {}).get(k) for k in (
                    "status", "committed", "generation",
                    "previous_generation", "before_rule_count",
                    "after_rule_count", "expected_rules", "rules_active",
                    "checkpoint_sha256", "seed_sha256")},
            "second_idempotent": {
                k: (mig2.get("out") or {}).get(k) for k in (
                    "status", "committed", "already_installed",
                    "generation", "checkpoint_sha256", "rules_active")},
            "status": {
                k: (mig_status.get("out") or {}).get(k) for k in (
                    "installed", "partial", "rules_active",
                    "base_seed_rules_present", "base_seed_rules_expected",
                    "v1_rules_present")},
            "stop_guard_code": mig_stop.get("code"),
            "lease_guard_code": mig_lease.get("code"),
            "default_live_refusal_code": mig_default.get("code"),
            "default_live_refusal_error": (
                mig_default.get("out") or {}).get("error"),
            "rollback": {
                "code": rb.get("code"),
                "status": (rb.get("out") or {}).get("status"),
                "to_generation": prev_gen,
                "verified_rules": rb_loaded["counts"].get("rules"),
                "rolled_back_rules": rb_loaded["v2_counts"].get(
                    "v2_decisions"),
                "rolled_back_methods": rb_loaded["counts"].get("methods"),
            },
            "remigrate": {
                k: (remig.get("out") or {}).get(k) for k in (
                    "status", "committed", "generation", "rules_active")},
        }
        expected_total = 53 + 18
        check("migration_additive_idempotent_rollback_and_copy_safe",
              mig1.get("code") == 0
              and (mig1.get("out") or {}).get("status") == "migrated"
              and (mig1.get("out") or {}).get("before_rule_count") == 53
              and (mig1.get("out") or {}).get("after_rule_count")
              == expected_total
              and mig2.get("code") == 0
              and (mig2.get("out") or {}).get("status") == "idle"
              and (mig2.get("out") or {}).get("committed") is False
              and (mig2.get("out") or {}).get("checkpoint_sha256")
              == (mig1.get("out") or {}).get("checkpoint_sha256")
              and mig_status.get("code") == 0
              and (mig_status.get("out") or {}).get("installed") is True
              and mig_stop.get("code") == 4
              and mig_lease.get("code") == 2
              and mig_default.get("code") == 3
              and rb.get("code") == 0
              and rb_loaded["counts"].get("rules") == 53
              and rb_loaded["counts"].get("methods") == 2
              and remig.get("code") == 0
              and (remig.get("out") or {}).get("status") == "migrated",
              migration_section)
        check("migrated_unmigrated_gen2_copy_loads_with_71_rules",
              mig_loaded["counts"].get("rules") == expected_total
              and mig_loaded["counts"].get("methods") == 2
              and mig_loaded["counts"].get("adopted_methods") == 1
              and mig_loaded["gamma"].get("bad") == 0,
              {"rules": mig_loaded["counts"].get("rules"),
               "methods": mig_loaded["counts"].get("methods"),
               "gamma": mig_loaded["gamma"]})

        # Idle production on migrated unchanged copy (zero forks/unchanged sha).
        idle_copy_root, idle_ref, idle_up = _prepare_arm(
            tmp, "migration_idle", mig_state, base_up)
        idle_before = _load_state(idle_ref)
        idle_run = _run_exact(
            idle_ref, idle_up / "worker", idle_up / "curiosity",
            idle_up / "experiments")
        idle_after = _load_state(idle_ref)
        idle_section = {
            "run": {k: idle_run[k] for k in (
                "code", "status", "idle", "committed", "forks_this_cycle",
                "generation", "heldout_key", "heldout", "command_meta")},
            "generation_unchanged": (
                idle_after["manifest"].get("generation")
                == idle_before["manifest"].get("generation")),
            "checkpoint_sha_unchanged": (
                idle_after["manifest"].get("checkpoint_sha256")
                == idle_before["manifest"].get("checkpoint_sha256")),
        }
        check("exact_production_no_heldout_key_and_migrated_copy_idle",
              idle_run["code"] == 0
              and idle_run["status"] == "idle"
              and idle_run["idle"] is True
              and idle_run["forks_this_cycle"] == 0
              and idle_run["heldout_key"] == ""
              and not idle_run["heldout"]
              and idle_run["command_meta"]["heldout_key_arg_present"] is False
              and idle_section["generation_unchanged"]
              and idle_section["checkpoint_sha_unchanged"],
              idle_section)

        # ---- 2. Primary forward flow: new request -> experiments -> refinement ----
        main_up = tmp / "main_upstream"
        _copy_tree(base_up / "worker", main_up / "worker")
        _copy_tree(base_up / "curiosity", main_up / "curiosity")
        _copy_tree(base_up / "experiments", main_up / "experiments")
        origin = _origin_requests(
            main_up / "curiosity", "v2forward", 1, sort_mode="high")
        new_req = origin["created"][0]
        exp_main = _run_experiments(
            main_up / "experiments", main_up / "curiosity",
            main_up / "worker")
        new_plan_rows = _exp_plan_for_subject(
            main_up / "experiments", new_req["subject_key"])
        check("originate_new_distinct_supported_request_preserving_all_prior",
              origin["old_requests_preserved"]
              and len(origin["old_request_keys"]) == 12
              and len(origin["all_request_keys"]) == 13
              and origin["new_evidence_count"] == origin["old_evidence_count"] + 1
              and origin["after_generation"] == origin["before_generation"] + 1
              and origin["after_checkpoint_sha256"]
              != origin["before_checkpoint_sha256"]
              and exp_main["code"] == 0
              and exp_main["status"] == "committed"
              and exp_main["after_generation"]
              > exp_main["before_generation"]
              and exp_main["after_checkpoint_sha256"]
              != exp_main["before_checkpoint_sha256"]
              and set(exp_main["before_plan_keys"])
              < set(exp_main["after_plan_keys"])
              and set(exp_main["before_outcome_keys"])
              <= set(exp_main["after_outcome_keys"])
              and len(new_plan_rows) == 1
              and set(exp_main["before_subject_keys"])
              < set(exp_main["after_subject_keys"]),
              {
                  "curiosity_request_origin": {
                      "before_generation": origin["before_generation"],
                      "after_generation": origin["after_generation"],
                      "old_requests_preserved": origin["old_requests_preserved"],
                      "old_request_count": len(origin["old_request_keys"]),
                      "new_request_subject_key": new_req["subject_key"],
                      "new_request_evidence_sha": new_req["evidence_sha"],
                      "new_evidence_count_delta":
                          origin["new_evidence_count"]
                          - origin["old_evidence_count"],
                  },
                  "experiments": {
                      "code": exp_main["code"],
                      "status": exp_main["status"],
                      "before_generation": exp_main["before_generation"],
                      "after_generation": exp_main["after_generation"],
                      "before_checkpoint_sha256":
                          exp_main["before_checkpoint_sha256"],
                      "after_checkpoint_sha256":
                          exp_main["after_checkpoint_sha256"],
                      "new_plan_keys": sorted(
                          set(exp_main["after_plan_keys"])
                          - set(exp_main["before_plan_keys"])),
                      "new_plan_rows": new_plan_rows,
                      "new_outcome_count_delta":
                          len(exp_main["after_outcome_keys"])
                          - len(exp_main["before_outcome_keys"]),
                  },
              })

        # Learned arm (retained adopted method selects before response).
        learned_run, learned_loaded, learned_ref, learned_up = _run_arm(
            tmp, "learned", mig_state, main_up)
        learned = _forward_summary(
            new_req, exp_main, learned_loaded, learned_run, learned_ref,
            adopted_key)
        # Preserve prior processed refinement rows and existing quarantines.
        learned_outcomes = _outcome_map(learned_loaded["outcomes"])
        learned_diagnoses = {
            str(d.get("subject_key") or ""): _safe_diagnosis(d)
            for d in learned_loaded["diagnoses"]}
        learned_requests = {
            str(r.get("subject_key") or ""): r
            for r in learned_loaded["requests"]}
        learned_problems = {
            str(p.get("problem_key") or ""): _safe_problem(p)
            for p in learned_loaded["problems"]
            if str(p.get("subject_key") or "") != new_req["subject_key"]}
        learned_designs = {
            str(d.get("design_key") or ""): d
            for d in learned_loaded["designs"]
            if str(d.get("problem_key") or "")
            not in {learned["problem"].get("problem_key")}}
        outcome_quarantined_before = sum(
            1 for o in base_outcomes.values()
            if float(o.get("guard_quarantined") or 0) > 0)
        outcome_quarantined_after = sum(
            1 for o in learned_outcomes.values()
            if float(o.get("guard_quarantined") or 0) > 0)
        prior_quarantine_preserved = sum(
            1 for k, o in base_outcomes.items()
            if float(o.get("guard_quarantined") or 0) > 0
            and learned_outcomes.get(k) == o)
        prior_outcomes_preserved = all(
            learned_outcomes.get(k) == v for k, v in base_outcomes.items())
        prior_diagnoses_preserved = all(
            learned_diagnoses.get(k) == v
            for k, v in base_diagnoses.items())
        prior_requests_preserved = all(
            learned_requests.get(k) == v
            for k, v in base_requests.items())
        prior_problems_preserved = all(
            learned_problems.get(k) == v
            for k, v in base_problems.items())
        prior_designs_preserved = all(
            learned_designs.get(k) == v
            for k, v in base_designs.items())
        method_after = _method_by_key(learned_loaded, adopted_key)
        decision = learned["decision"]
        prob = learned["problem"]
        diag = learned["diagnosis"]
        check("fresh_real_forward_request_uses_retained_method_without_heldout",
              learned_run["code"] == 0
              and learned_run["status"] == "committed"
              and learned_run["heldout_key"] == ""
              and not learned_run["heldout"]
              and prob.get("scope") == "real"
              and prob.get("reuse2_phase") == "method_completed"
              and prob.get("reuse2_status") == "completed"
              and prob.get("selection_status") == "selected_by_method_measured"
              and prob.get("reuse2_method_key") == adopted_key
              and prob.get("reuse2_selected_design_key")
              == learned["selected_design"].get("design_key")
              and prob.get("reuse2_diagnostic_gain") == 1.0
              and prob.get("reuse2_task_success_inferred") == 0.0
              and decision.get("method_key") == adopted_key
              and decision.get("status") == "chosen"
              and learned["selected_design"].get("discriminating") == 1.0
              and learned["covered_lexicographic_first"]
              == learned["selected_design"].get("design_key")
              and len(learned["covered_design_keys"]) == 4
              and learned_run["forks_this_cycle"] == 20,
              {k: learned[k] for k in (
                  "problem", "decision", "selected_design",
                  "covered_design_keys")} | {
                  "run": learned["run"]})
        check("first_method_guided_choice_before_any_candidate_response",
              decision.get("phase") == "pre_measurement"
              and decision.get("response_free_pre_measurement") == 1.0
              and decision.get("design_observations_at_selection") == 0
              and decision.get("selection_basis")
              == "covers_calibrated_signature_relevant_lineage_only"
              and learned["observations_by_kind"].get("calibration") == 10
              and learned["observations_by_kind"].get("guard") == 5
              and learned["observations_by_kind"].get("scoring") == 1
              and learned["observations_by_kind"].get("design") == 1
              and learned["selected_design_observation_count"] == 1
              and learned["unselected_design_observation_count"] == 0
              and learned["unselected_designs_deferred_unmeasured"]
              and len(learned["designs"]) == 6,
              {"decision": decision,
               "observations_by_kind": learned["observations_by_kind"],
               "unselected": [{
                   k: d.get(k) for k in (
                       "design_key", "selected", "executed", "judged",
                       "reuse2_deferred", "status")}
                   for d in learned["designs"]
                   if float(d.get("selected") or 0) == 0.0]})
        check("irrelevant_upstream_append_ignored_base_stale_guard_preserved",
              method_after.get("status") == "stale_lineage"
              and method_after.get("lineage_current") == 0.0
              and method_after.get("v2_reuse_valid") == 1.0
              and method_after.get("v2_reuse_reason")
              == "valid_relevant_lineage_experiments_append_ignored"
              and decision.get("upstream_experiments_delta") == 1.0
              and decision.get("source_worker_sha256")
              == decision.get("method_worker_sha256")
              and decision.get("method_experiments_sha256")
              != decision.get("source_experiments_sha256")
              and decision.get("base_global_stale_guard_preserved") == 1.0,
              {"method": method_after,
               "decision": {
                   k: decision.get(k) for k in (
                       "upstream_experiments_delta",
                       "method_experiments_sha256",
                       "source_experiments_sha256",
                       "base_global_stale_guard_preserved")}})
        check("strict_disjoint_evidence_and_relevant_lineage_only",
              decision.get("evidence_first") == ev_info["evidence_first"]
              and decision.get("evidence_second")
              == ev_info["evidence_second"]
              and decision.get("evidence_first")
              != decision.get("evidence_second")
              and decision.get("design_key")
              not in (decision.get("evidence_first"),
                      decision.get("evidence_second"))
              and learned["problem"].get("problem_key")
              != ev_info["evidence_problem_key"]
              and learned["problem"].get("subject_key")
              != ev_info["evidence_subject_key"]
              and decision.get("relevant_evidence_disjoint") == 1.0
              and decision.get("method_validation_reason")
              == "valid_relevant_lineage_experiments_append_ignored",
              {"evidence": ev_info,
               "target": {
                   "problem_key": learned["problem"].get("problem_key"),
                   "subject_key": learned["problem"].get("subject_key"),
                   "design_key": decision.get("design_key"),
                   "plan_key": decision.get("plan_key")}})
        check("explicit_diagnosis_deferral_not_supported_verdict_no_handoff",
              diag.get("status") == "unidentifiable_deferred"
              and diag.get("category")
              == "unidentifiable_under_partial_method_guided_measurement"
              and diag.get("reason_key")
              == "intentionally_unmeasured_candidates_after_method_selection"
              and diag.get("testability_established") == 0.0
              and diag.get("feedback_eligible") == 0.0
              and diag.get("original_failure_preserved") == 1.0
              and diag.get("v2_method_guided_deferral") == 1.0
              and learned["handoffs"] == 0
              and learned["outbox_records"] == 0
              and learned["feedback_eligible_diagnoses"] == 0,
              {"diagnosis": diag, "handoffs": learned["handoffs"],
               "outbox_records": learned["outbox_records"]})
        check("prior_processed_state_controls_and_quarantines_preserved",
              outcome_quarantined_before > 0
              and prior_quarantine_preserved == outcome_quarantined_before
              and prior_outcomes_preserved
              and prior_diagnoses_preserved
              and prior_requests_preserved
              and prior_problems_preserved
              and prior_designs_preserved,
              {"outcomes_before": len(base_outcomes),
               "outcomes_after": len(learned_outcomes),
               "quarantined_before": outcome_quarantined_before,
               "prior_quarantines_preserved": prior_quarantine_preserved,
               "quarantined_total_after": outcome_quarantined_after,
               "prior_outcomes_preserved": prior_outcomes_preserved,
               "prior_diagnoses_preserved": prior_diagnoses_preserved,
               "prior_requests_preserved": prior_requests_preserved,
               "prior_problems_preserved": prior_problems_preserved,
               "prior_designs_preserved": prior_designs_preserved})
        # Idle repeat on learned state.
        idle2_before = _load_state(learned_ref)
        idle2_run = _run_exact(
            learned_ref, learned_up / "worker", learned_up / "curiosity",
            learned_up / "experiments")
        idle2_after = _load_state(learned_ref)
        idle2_section = {
            "run": {k: idle2_run[k] for k in (
                "code", "status", "idle", "committed", "forks_this_cycle",
                "generation")},
            "generation_unchanged": (
                idle2_after["manifest"].get("generation")
                == idle2_before["manifest"].get("generation")),
            "checkpoint_sha_unchanged": (
                idle2_after["manifest"].get("checkpoint_sha256")
                == idle2_before["manifest"].get("checkpoint_sha256")),
            "decision_preserved": (
                _decisions_for(idle2_after, prob.get("problem_key"))
                == _decisions_for(idle2_before, prob.get("problem_key"))),
            "problem_preserved": (
                _problem_for(idle2_after, new_req["subject_key"])
                == _problem_for(idle2_before, new_req["subject_key"])),
            "diagnosis_preserved": (
                _diagnosis_for(idle2_after, new_req["subject_key"])
                == _diagnosis_for(idle2_before, new_req["subject_key"])),
        }
        check("idle_repeat_zero_forks_and_ledger_preservation",
              idle2_run["code"] == 0
              and idle2_run["status"] == "idle"
              and idle2_run["idle"] is True
              and idle2_run["forks_this_cycle"] == 0
              and idle2_section["generation_unchanged"]
              and idle2_section["checkpoint_sha_unchanged"]
              and idle2_section["decision_preserved"]
              and idle2_section["problem_preserved"]
              and idle2_section["diagnosis_preserved"],
              idle2_section)

        # ---- 3. No-method control ----
        no_method_ref = tmp / "no_method/refinement"
        _copy_tree(mig_state, no_method_ref)
        no_method_mut = _mutate_state(
            no_method_ref, "fixture_disable_methods", _mutator_disable_methods)
        nm_run, nm_loaded, _nm_ref, _nm_up = _run_arm(
            tmp, "no_method/run", no_method_ref, main_up)
        nm = _original_path_summary(nm_loaded, nm_run, new_req["subject_key"])
        nm["method_mutation"] = no_method_mut
        check("no_method_control_uses_original_bounded_discovery_path",
              nm_run["code"] == 0
              and nm_run["status"] == "committed"
              and nm_run["forks_this_cycle"] == 25
              and nm["all_designs_executed_judged"]
              and nm["design_observation_count"] == 6
              and nm["decisions"] == 0
              and nm["problem"].get("reuse2_gate_done") is None
              and nm["diagnosis"].get("status")
              in ("diagnostic_localized", "unidentifiable_deferred")
              and nm["diagnosis"].get("status")
              != "original_failure_quarantined"
              and nm["diagnosis"].get("feedback_eligible") == 0.0
              and nm["handoffs"] == 0,
              nm)

        # ---- 4. Withdrawn and restored controls ----
        withdrawn_base = tmp / "withdrawn/base/refinement"
        _copy_tree(mig_state, withdrawn_base)
        wd_ctrl = _control(
            withdrawn_base, "withdraw", adopted_key,
            "trial:v2:withdraw")
        wd_run, wd_loaded, _, _ = _run_arm(
            tmp, "withdrawn/run", withdrawn_base, main_up)
        wd = _original_path_summary(
            wd_loaded, wd_run, new_req["subject_key"])
        wd_method = _method_by_key(wd_loaded, adopted_key)
        wd_section = {
            "control": {"code": wd_ctrl.get("code"),
                        "status": (wd_ctrl.get("out") or {}).get("status")},
            "method": {
                k: wd_method.get(k) for k in (
                    "status", "lineage_current", "v2_reuse_valid",
                    "v2_reuse_reason", "v2_withdrawn")},
            **wd,
        }
        check("withdrawn_method_control_falls_back_to_discovery_not_freeze",
              wd_ctrl.get("code") == 0
              and wd_method.get("v2_withdrawn") == 1.0
              and wd_method.get("v2_reuse_valid") == 0.0
              and wd_method.get("v2_reuse_reason")
              == "method_withdrawn_or_not_adopted"
              and wd_run["code"] == 0
              and wd_run["forks_this_cycle"] == 25
              and wd["all_designs_executed_judged"]
              and wd["design_observation_count"] == 6
              and wd["decisions"] == 0
              and wd["diagnosis"].get("status")
              in ("diagnostic_localized", "unidentifiable_deferred")
              and wd["feedback_eligible_diagnoses"] == 0
              and wd["handoffs"] == 0,
              wd_section)

        restored_base = tmp / "restored/base/refinement"
        _copy_tree(mig_state, restored_base)
        rs_wd = _control(
            restored_base, "withdraw", adopted_key,
            "trial:v2:restore:withdraw")
        rs_rs = _control(
            restored_base, "restore", adopted_key,
            "trial:v2:restore:restore")
        rs_run, rs_loaded, rs_ref, _ = _run_arm(
            tmp, "restored/run", restored_base, main_up)
        rs = _forward_summary(
            new_req, exp_main, rs_loaded, rs_run, rs_ref, adopted_key)
        rs_method = _method_by_key(rs_loaded, adopted_key)
        rs_section = {
            "withdraw_control_code": rs_wd.get("code"),
            "restore_control_code": rs_rs.get("code"),
            "method": {
                k: rs_method.get(k) for k in (
                    "status", "lineage_current", "v2_reuse_valid",
                    "v2_reuse_reason", "v2_withdrawn")},
            "run": rs["run"], "problem": rs["problem"],
            "decision": rs["decision"],
            "diagnosis": rs["diagnosis"],
        }
        check("restored_method_control_reselects_before_response",
              rs_wd.get("code") == 0
              and rs_rs.get("code") == 0
              and rs_method.get("v2_withdrawn") == 0.0
              and rs_method.get("v2_reuse_valid") == 1.0
              and rs_run["code"] == 0
              and rs_run["forks_this_cycle"] == 20
              and rs["problem"].get("reuse2_phase") == "method_completed"
              and rs["problem"].get("reuse2_method_key") == adopted_key
              and rs["decision"].get("method_key") == adopted_key
              and rs["decision"].get("phase") == "pre_measurement"
              and rs["selected_design_observation_count"] == 1
              and rs["unselected_design_observation_count"] == 0
              and rs["diagnosis"].get("status") == "unidentifiable_deferred",
              rs_section)

        # ---- 5. Wrong-method control: selects its design, fails, refines alternatives ----
        wrong_base = tmp / "wrong/base/refinement"
        _copy_tree(mig_state, wrong_base)
        wrong_ctrl = _control(
            wrong_base, "activate", competing_key,
            "trial:v2:wrong:activate")
        wrong_run, wrong_loaded, wrong_ref, _ = _run_arm(
            tmp, "wrong/run", wrong_base, main_up)
        wrong_prob = _problem_for(
            wrong_loaded, new_req["subject_key"])
        wrong_pk = str(wrong_prob.get("problem_key") or "")
        wrong_designs = _safe_designs(
            _designs_for(wrong_loaded, wrong_pk))
        wrong_decisions = [
            _safe_decision(d)
            for d in _decisions_for(wrong_loaded, wrong_pk)]
        wrong_selected = next(
            (d for d in wrong_designs
             if float(d.get("selected") or 0) == 1.0), {})
        wrong_diag = _diagnosis_for(
            wrong_loaded, new_req["subject_key"])
        wrong_method = _method_by_key(wrong_loaded, competing_key)
        wrong_adopted = _method_by_key(wrong_loaded, adopted_key)
        wrong_section = {
            "control_code": wrong_ctrl.get("code"),
            "method": {
                k: wrong_method.get(k) for k in (
                    "kind", "status", "v2_reuse_valid", "v2_reuse_reason",
                    "v2_activated", "v2_withdrawn")},
            "adopted_method": {
                k: wrong_adopted.get(k) for k in (
                    "status", "v2_reuse_valid", "v2_reuse_reason",
                    "v2_withdrawn", "v2_deactivated_by_event")},
            "run": {
                **{k: wrong_run[k] for k in (
                    "code", "status", "committed", "forks_this_cycle",
                    "generation", "heldout_key")},
                "forks": wrong_run["forks_this_cycle"],
            },
            "problem": _safe_problem(wrong_prob),
            "decisions": wrong_decisions,
            "designs": wrong_designs,
            "diagnosis": _safe_diagnosis(wrong_diag),
            "handoffs": len(wrong_loaded["handoffs"]),
        }
        wrong_phase_ok = any(
            d.get("status") == "chosen"
            and d.get("method_key") == competing_key
            and d.get("phase") == "pre_measurement"
            and d.get("design_observations_at_selection") == 0
            for d in wrong_decisions)
        wrong_failed = any(
            d.get("selected") == 1.0 and d.get("judged") == 1.0
            and d.get("discriminating") == 0.0
            for d in wrong_designs)
        wrong_alternatives = sum(
            1 for d in wrong_designs
            if d.get("selected") != 1.0
            and d.get("executed") == 1.0
            and d.get("judged") == 1.0) == 5
        check("wrong_method_choice_then_failed_method_refines_alternatives",
              wrong_ctrl.get("code") == 0
              and wrong_method.get("v2_reuse_valid") == 1.0
              and wrong_method.get("v2_activated") == 1.0
              and wrong_adopted.get("v2_withdrawn") == 1.0
              and wrong_run["code"] == 0
              and wrong_run["status"] == "committed"
              and wrong_run["forks_this_cycle"] == 25
              and wrong_prob.get("reuse2_phase")
              == "discovery_fallback_after_failed_method"
              and wrong_prob.get("reuse2_failure_handled") == 1.0
              and wrong_prob.get("reuse2_failed_method_key")
              == competing_key
              and wrong_phase_ok
              and wrong_failed
              and wrong_alternatives
              and _safe_diagnosis(wrong_diag).get("status")
              in ("diagnostic_localized", "unidentifiable_deferred")
              and _safe_diagnosis(wrong_diag).get("feedback_eligible")
              == 0.0
              and len(wrong_loaded["handoffs"]) == 0,
              wrong_section)
        # Repeat wrong arm: must not spin/freeze.
        wrong_repeat = _run_exact(
            tmp / "wrong/run/refinement",
            tmp / "wrong/run/upstream/worker",
            tmp / "wrong/run/upstream/curiosity",
            tmp / "wrong/run/upstream/experiments")
        check("failed_method_fallback_repeat_is_idle_no_spin",
              wrong_repeat["code"] == 0
              and wrong_repeat["status"] == "idle"
              and wrong_repeat["idle"] is True
              and wrong_repeat["forks_this_cycle"] == 0
              and wrong_repeat["generation"]
              == wrong_run["generation"],
              {k: wrong_repeat[k] for k in (
                  "code", "status", "idle", "forks_this_cycle",
                  "generation")})

        # ---- 6. Relevant invalidations: evidence/capability/guards/calibration ----
        invalidation_arms = []
        for label, mutator_factory, expected_reason in (
                ("calibration_lineage",
                 lambda: _mutator_invalidate_calibration(ev_info),
                 "relevant_calibration_guard_or_plan_lineage_changed"),
                ("guard_lineage",
                 lambda: _mutator_invalidate_guard(ev_info),
                 "relevant_calibration_guard_or_plan_lineage_changed"),
                ("capability_rules",
                 lambda: _mutator_invalidate_operation(ev_info),
                 "relevant_method_evidence_or_rules_changed"),
                ("method_evidence",
                 lambda: _mutator_invalidate_evidence_design(ev_info),
                 "relevant_method_evidence_or_rules_changed")):
            inv_state = tmp / f"invalidate/{label}/refinement"
            _copy_tree(mig_state, inv_state)
            mut = _mutate_state(
                inv_state, f"fixture_invalidate_{label}",
                mutator_factory())
            inv_run, inv_loaded, _, _ = _run_arm(
                tmp, f"invalidate/{label}/run", inv_state, main_up)
            inv_orig = _original_path_summary(
                inv_loaded, inv_run, new_req["subject_key"])
            inv_method = _method_by_key(inv_loaded, adopted_key)
            arm = {
                "mutation": mut,
                "method": {
                    k: inv_method.get(k) for k in (
                        "status", "lineage_current", "v2_reuse_valid",
                        "v2_reuse_reason")},
                "run": inv_orig["run"],
                "problem": inv_orig["problem"],
                "design_observation_count":
                    inv_orig["design_observation_count"],
                "decisions": inv_orig["decisions"],
                "diagnosis": inv_orig["diagnosis"],
                "all_designs_executed_judged":
                    inv_orig["all_designs_executed_judged"],
            }
            invalidation_arms.append((label, expected_reason, arm,
                                      inv_orig))
        invalidation_section = {
            label: arm for label, _reason, arm, _orig in invalidation_arms}
        check("relevant_invalidation_fails_closed_for_all_four_dimensions",
              all(
                  arm["method"].get("v2_reuse_valid") == 0.0
                  and arm["method"].get("v2_reuse_reason") == reason
                  and arm["run"].get("code") == 0
                  and arm["run"].get("status") == "committed"
                  and arm["run"].get("forks") == 25
                  and arm["all_designs_executed_judged"]
                  and arm["design_observation_count"] == 6
                  and arm["decisions"] == 0
                  and arm["problem"].get("reuse2_gate_done") is None
                  and arm["diagnosis"].get("status")
                  in ("diagnostic_localized", "unidentifiable_deferred")
                  for _l, reason, arm, _orig in invalidation_arms),
              invalidation_section)

        # ---- 7. Stale worker fail closed, then newly reverified path ----
        # 7a. changed worker with one fresh request: old method invalid, no reuse.
        stale_base = tmp / "stale_invalid/base"
        _copy_tree(base_up / "curiosity", stale_base / "curiosity")
        _copy_tree(base_up / "experiments", stale_base / "experiments")
        stale_worker_meta = _make_worker_changed(
            LIVE_WORK, stale_base / "worker")
        stale_origin1 = _origin_requests(
            stale_base / "curiosity", "v2staleone", 1,
            sort_mode="low", isolate_existing=True)
        stale_req1 = stale_origin1["created"][0]
        exp_stale1 = _run_experiments(
            stale_base / "experiments", stale_base / "curiosity",
            stale_base / "worker")
        stale_plan1 = _exp_plan_for_subject(
            stale_base / "experiments", stale_req1["subject_key"])
        stale_run, stale_loaded, _, _ = _run_arm(
            tmp, "stale_invalid/run", mig_state, stale_base)
        stale_orig = _original_path_summary(
            stale_loaded, stale_run, stale_req1["subject_key"])
        stale_method = _method_by_key(stale_loaded, adopted_key)
        stale_section = {
            "stale_worker": stale_worker_meta,
            "curiosity_isolated_existing_controls":
                stale_origin1["isolated_existing_pending"],
            "curiosity_old_requests_preserved":
                stale_origin1["old_requests_preserved"],
            "experiments_run": {
                "code": exp_stale1["code"],
                "status": exp_stale1["status"],
                "new_plans": stale_plan1,
            },
            "method": {
                k: stale_method.get(k) for k in (
                    "status", "lineage_current", "worker_sha256",
                    "v2_reuse_valid", "v2_reuse_reason")},
            **stale_orig,
        }
        check("changed_worker_fails_closed_and_uses_original_discovery",
              exp_stale1["code"] == 0
              and set(stale_origin1["old_request_keys"])
              == set(origin["old_request_keys"])
              and len(stale_plan1) == 1
              and str(stale_plan1[0].get("worker_checkpoint_sha256") or "")
              == stale_worker_meta["checkpoint_sha256"]
              and stale_run["code"] == 0
              and stale_run["status"] == "committed"
              and stale_run["forks_this_cycle"] == 25
              and stale_method.get("v2_reuse_valid") == 0.0
              and stale_method.get("v2_reuse_reason")
              == "worker_lineage_changed_requires_reverification"
              and stale_orig["all_designs_executed_judged"]
              and stale_orig["design_observation_count"] == 6
              and stale_orig["decisions"] == 0
              and stale_orig["problem"].get("reuse2_gate_done") is None
              and stale_orig["diagnosis"].get("status")
              in ("diagnostic_localized", "unidentifiable_deferred")
              and stale_orig["handoffs"] == 0,
              stale_section)

        # 7b. Two fresh requests under changed worker -> original discovery
        # learns/adopts a NEW method; third fresh request reuses it.
        rev_base = tmp / "reverified/base"
        rev_worker_meta = _make_worker_changed(
            LIVE_WORK, rev_base / "worker")
        _copy_tree(base_up / "curiosity", rev_base / "curiosity")
        _copy_tree(base_up / "experiments", rev_base / "experiments")
        rev_origin1 = _origin_requests(
            rev_base / "curiosity", "v2reverify", 2,
            sort_mode="low", isolate_existing=True)
        rev_reqs = rev_origin1["created"]
        exp_rev1 = _run_experiments(
            rev_base / "experiments", rev_base / "curiosity",
            rev_base / "worker")
        rev_plans1 = [
            _exp_plan_for_subject(
                rev_base / "experiments", r["subject_key"])
            for r in rev_reqs]
        rev_run1, rev_loaded1, _, _ = _run_arm(
            tmp, "reverified/learn", mig_state, rev_base)
        rev_new_methods = [
            m for m in rev_loaded1["methods"]
            if m.get("kind") == "derived_correct"
            and m.get("worker_sha256")
            == rev_worker_meta["checkpoint_sha256"]
            and str(m.get("adoption_reason") or "")]
        rev_new_method = rev_new_methods[0] if rev_new_methods else {}
        rev_new_method_key = str(rev_new_method.get("method_key") or "")
        rev_old_after_learn = _method_by_key(rev_loaded1, adopted_key)
        # Third fresh request through actual experiments + production unit.
        rev_origin2 = _origin_requests(
            rev_base / "curiosity", "v2reverify3", 1,
            sort_mode="low", isolate_existing=False)
        rev_req3 = rev_origin2["created"][0]
        exp_rev2 = _run_experiments(
            rev_base / "experiments", rev_base / "curiosity",
            rev_base / "worker")
        rev_plan3 = _exp_plan_for_subject(
            rev_base / "experiments", rev_req3["subject_key"])
        rev_state_copy = tmp / "reverified/state_copy/refinement"
        # Copy the learned refinement state from rev_run1 arm path.
        rev_learn_ref = tmp / "reverified/learn/refinement"
        _copy_tree(rev_learn_ref, rev_state_copy)
        rev_up_copy = tmp / "reverified/state_copy/upstream"
        for sub in ("worker", "curiosity", "experiments"):
            _copy_tree(rev_base / sub, rev_up_copy / sub)
        rev_run3 = _run_exact(
            rev_state_copy, rev_up_copy / "worker",
            rev_up_copy / "curiosity", rev_up_copy / "experiments")
        rev_loaded3 = _load_state(rev_state_copy)
        rev3_prob = _problem_for(rev_loaded3, rev_req3["subject_key"])
        rev3_pk = str(rev3_prob.get("problem_key") or "")
        rev3_dec = _decisions_for(rev_loaded3, rev3_pk)
        rev3_diag = _diagnosis_for(rev_loaded3, rev_req3["subject_key"])
        rev_old_final = _method_by_key(rev_loaded3, adopted_key)
        rev_new_final = _method_by_key(rev_loaded3, rev_new_method_key)
        rev_section = {
            "stale_worker": rev_worker_meta,
            "first_two_requests": {
                "origin_before_generation": rev_origin1["before_generation"],
                "origin_after_generation": rev_origin1["after_generation"],
                "isolated_existing_pending":
                    rev_origin1["isolated_existing_pending"],
                "old_requests_preserved":
                    rev_origin1["old_requests_preserved"],
                "experiments_code": exp_rev1["code"],
                "experiments_status": exp_rev1["status"],
                "plans": rev_plans1,
                "learn_run": {
                    **{k: rev_run1[k] for k in (
                        "code", "status", "committed", "forks_this_cycle",
                        "generation")},
                    "forks": rev_run1["forks_this_cycle"],
                },
                "learn_problem_phases": [
                    _safe_problem(_problem_for(
                        rev_loaded1, r["subject_key"]))
                    for r in rev_reqs],
                "new_method_key": rev_new_method_key,
                "new_method": {
                    k: rev_new_method.get(k) for k in (
                        "kind", "status", "worker_sha256",
                        "experiments_sha256", "adoption_reason")},
                "old_method_after_learn": {
                    k: rev_old_after_learn.get(k) for k in (
                        "status", "v2_reuse_valid", "v2_reuse_reason")},
            },
            "third_request": {
                "evidence_sha": rev_req3["evidence_sha"],
                "subject_key": rev_req3["subject_key"],
                "experiments_code": exp_rev2["code"],
                "new_plans": rev_plan3,
                "run": {
                    **{k: rev_run3[k] for k in (
                        "code", "status", "committed", "forks_this_cycle",
                        "generation", "heldout_key")},
                    "forks": rev_run3["forks_this_cycle"],
                },
                "problem": _safe_problem(rev3_prob),
                "decisions": [_safe_decision(d) for d in rev3_dec],
                "diagnosis": _safe_diagnosis(rev3_diag),
                "old_method": {
                    k: rev_old_final.get(k) for k in (
                        "status", "v2_reuse_valid", "v2_reuse_reason")},
                "new_method": {
                    k: rev_new_final.get(k) for k in (
                        "status", "v2_reuse_valid", "v2_reuse_reason",
                        "worker_sha256")},
                "handoffs": len(rev_loaded3["handoffs"]),
            },
        }
        rev3_selected_ok = (
            len(rev3_dec) == 1
            and rev3_dec[0].get("status") == "chosen"
            and rev3_dec[0].get("method_key") == rev_new_method_key
            and rev3_dec[0].get("phase") == "pre_measurement"
            and rev3_dec[0].get("design_observations_at_selection") == 0
            and rev3_dec[0].get("upstream_experiments_delta") == 1.0)
        check("changed_worker_newly_reverified_method_reused_after_learning",
              exp_rev1["code"] == 0
              and exp_rev1["status"] == "committed"
              and len(rev_plans1) == 2
              and all(len(pl) == 1 for pl in rev_plans1)
              and rev_run1["code"] == 0
              and rev_new_method_key
              and rev_new_method_key != adopted_key
              and rev_new_method.get("status") == "adopted"
              and rev_old_after_learn.get("v2_reuse_valid") == 0.0
              and rev_old_after_learn.get("v2_reuse_reason")
              == "worker_lineage_changed_requires_reverification"
              and exp_rev2["code"] == 0
              and len(rev_plan3) == 1
              and rev_run3["code"] == 0
              and rev_run3["status"] == "committed"
              and rev_run3["forks_this_cycle"] == 20
              and rev3_prob.get("reuse2_phase") == "method_completed"
              and rev3_prob.get("reuse2_method_key") == rev_new_method_key
              and rev3_selected_ok
              and rev_new_final.get("v2_reuse_valid") == 1.0
              and rev_new_final.get("worker_sha256")
              == rev_worker_meta["checkpoint_sha256"]
              and rev_old_final.get("v2_reuse_valid") == 0.0
              and rev_old_final.get("v2_reuse_reason")
              == "worker_lineage_changed_requires_reverification"
              and _safe_diagnosis(rev3_diag).get("status")
              == "unidentifiable_deferred"
              and rev_loaded3["handoffs"] == [],
              rev_section)

        # ---- 8. Upstream STOP flags fail closed with no state change ----
        stop_results = {}
        for label in ("own", "worker", "curiosity", "experiments"):
            stop_root = tmp / f"stop/{label}"
            ref_dir = stop_root / "refinement"
            up_dir = stop_root / "upstream"
            _copy_tree(mig_state, ref_dir)
            for sub in ("worker", "curiosity", "experiments"):
                _copy_tree(main_up / sub, up_dir / sub)
            before_commit = _sha_file(ref_dir / "commit.json")
            man = json.loads(
                (ref_dir / "commit.json").read_text(encoding="utf-8"))
            before_ckpt = _sha_file(ref_dir / str(man["active_checkpoint"]))
            flag_path = {
                "own": ref_dir / "STOP",
                "worker": up_dir / "worker" / "STOP",
                "curiosity": up_dir / "curiosity" / "STOP",
                "experiments": up_dir / "experiments" / "STOP",
            }[label]
            flag_path.touch()
            stop_run = _run_exact(
                ref_dir, up_dir / "worker", up_dir / "curiosity",
                up_dir / "experiments", timeout=120)
            after_commit = _sha_file(ref_dir / "commit.json")
            after_ckpt = _sha_file(ref_dir / str(man["active_checkpoint"]))
            stop_results[label] = {
                "code": stop_run["code"],
                "status": stop_run["status"],
                "commit_unchanged": before_commit == after_commit,
                "checkpoint_unchanged": before_ckpt == after_ckpt,
                "forks": stop_run["forks_this_cycle"],
            }
        check("upstream_stop_flags_fail_closed_without_state_change",
              all(v["code"] == 4
                  and v["status"] == "stopped_by_flag"
                  and v["commit_unchanged"]
                  and v["checkpoint_unchanged"]
                  for v in stop_results.values()),
              stop_results)

        # ---- 9. Live state / prior report / sources unchanged ----
        live_after = _live_snapshot()
        prior_report_sha_after = (
            _sha_file(PRIOR_REPORT) if PRIOR_REPORT.is_file() else "")
        source_hashes = {}
        for rel in NEW_FILES + REFERENCED_EXISTING:
            path = ROOT / rel
            if path.is_file():
                source_hashes[rel] = _sha_file(path)
        missing_sources = [rel for rel in NEW_FILES if rel not in source_hashes]
        check("live_state_prior_report_and_sources_preserved",
              live_before == live_after
              and prior_report_sha_before == prior_report_sha_after
              and not missing_sources,
              {"live_unchanged": live_before == live_after,
               "prior_report_unchanged":
                   prior_report_sha_before == prior_report_sha_after,
               "missing_new_sources": missing_sources})

        # ---- 10. Privacy scan (no raw request/reply text in report) ----
        raw_texts: list[str] = []
        with contextlib.suppress(Exception):
            exp_loaded = ref.load_experiments_state(
                main_up / "experiments", max_bytes=64 * 1024 * 1024)
            for subj in exp_loaded.get("subjects") or []:
                text = str(subj.get("evidence_text") or "")
                if len(text) >= 24:
                    raw_texts.append(text)
        with contextlib.suppress(Exception):
            paths = ref.Paths(main_up / "refinement") if False else None
        for tag in ("v2forward_", "v2reverify"):
            raw_texts.append(INPUT_TEXT_TEMPLATE.format(tag=tag))
        raw_texts = [t for t in raw_texts if t]

        checks_passed = sum(1 for c in checks if c["ok"])
        failures = [c["name"] for c in checks if not c["ok"]]
        deployment_commands = {
            "review_seed_and_copy_migration": [
                "python3 tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py",
                "git diff -- seeds/autonomous_experiment_refinement_live_reuse_v2.json",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 pytest -q tests/test_ocelot_experiment_refinement_live_reuse_v2.py",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py --output evaluation/reports/ocelot_experiment_refinement_live_reuse_v2_20261219.json",
                "COPY=\"$(mktemp -d)\"; cp -a \"$HOME/.local/state/ocelot-autonomous-experiment-refinement\" \"$COPY/refinement\"",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate --state \"$COPY/refinement\"",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate --state \"$COPY/refinement\"",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py status --state \"$COPY/refinement\"",
                "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_experiment_refinement.py rollback --state \"$COPY/refinement\" --to-generation 2 --reason \"reviewed rollback pre-v2-migration\"",
            ],
            "supervised_live_rollout_operator_only": [
                "systemctl --user stop ocelot-autonomous-experiment-refinement.service",
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate --state \"$HOME/.local/state/ocelot-autonomous-experiment-refinement\" --allow-live-state",
                "systemctl --user start ocelot-autonomous-experiment-refinement.service",
            ],
            "rollback_operator_only": [
                "systemctl --user stop ocelot-autonomous-experiment-refinement.service",
                "PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_autonomous_experiment_refinement.py rollback --state \"$HOME/.local/state/ocelot-autonomous-experiment-refinement\" --to-generation 2 --reason \"reviewed rollback to premigration gen2\"",
                "systemctl --user start ocelot-autonomous-experiment-refinement.service",
            ],
        }
        report.update({
            "all_checks_pass": not failures,
            "checks_passed": checks_passed,
            "checks_total": len(checks),
            "failures": failures,
            "checks": checks,
            "sources": source_hashes,
            "live_snapshot_before": live_before,
            "live_snapshot_after": live_after,
            "migration": migration_section,
            "live_idle": idle_section,
            "forward": {
                "request_origin": {
                    "before_generation": origin["before_generation"],
                    "after_generation": origin["after_generation"],
                    "before_checkpoint_sha256":
                        origin["before_checkpoint_sha256"],
                    "after_checkpoint_sha256":
                        origin["after_checkpoint_sha256"],
                    "old_request_count": len(origin["old_request_keys"]),
                    "all_request_count": len(origin["all_request_keys"]),
                    "old_requests_preserved":
                        origin["old_requests_preserved"],
                    "new_evidence_delta":
                        origin["new_evidence_count"]
                        - origin["old_evidence_count"],
                    "created": [{
                        "evidence_sha": r["evidence_sha"],
                        "gap_key": r["gap_key"],
                        "request_key": r["request_key"],
                        "subject_key": r["subject_key"]} for r in origin["created"]],
                },
                "experiments": {
                    "code": exp_main["code"],
                    "status": exp_main["status"],
                    "committed": exp_main["committed"],
                    "before_generation": exp_main["before_generation"],
                    "after_generation": exp_main["after_generation"],
                    "before_checkpoint_sha256":
                        exp_main["before_checkpoint_sha256"],
                    "after_checkpoint_sha256":
                        exp_main["after_checkpoint_sha256"],
                    "old_plans_preserved": set(
                        exp_main["before_plan_keys"])
                        <= set(exp_main["after_plan_keys"]),
                    "new_plan_keys": sorted(
                        set(exp_main["after_plan_keys"])
                        - set(exp_main["before_plan_keys"])),
                    "new_plan_rows": new_plan_rows,
                    "old_outcomes_preserved": set(
                        exp_main["before_outcome_keys"])
                        <= set(exp_main["after_outcome_keys"]),
                },
                "learned": learned,
            },
            "no_method": nm,
            "withdrawn": wd_section,
            "restored": rs_section,
            "wrong_method": wrong_section,
            "relevant_invalidations": invalidation_section,
            "stale_worker": stale_section,
            "reverified_worker": rev_section,
            "stop_flags": stop_results,
            "privacy": {
                "raw_text_in_report": False,
                "raw_texts_checked": len(raw_texts),
                "forbidden_internal_keys_in_report": [],
            },
            "deployment": {
                "live_state_touched": False,
                "services_touched": False,
                "units_changed": False,
                "commands": deployment_commands,
            },
            "limitations": [
                "Forward proof runs on disposable copies of the reviewed live states; no live state/service/unit/report was edited and no network/teacher/host action occurred.",
                "The newly originated supported request is a distinct human-feedback temporal request injected into a disposable curiosity copy while preserving all 12 existing request/evidence nodes; the actual experiments module produced the new plan/checkpoint.",
                "Relevant invalidations and controls are deliberate mutations on disposable copies; none touches live state. The stale-worker reverification arm isolates pre-existing pending requests in its control curiosity copy (status only, no node deletion) so the actual experiments module can produce fresh plans under the changed worker without reprojecting all prior subjects.",
                "The retained method selects the lexicographically first curated covered design before measurement and the unselected candidates intentionally remain unmeasured; diagnosis records explicit deferral with feedback_eligible=0 and no handoff, and no task success is inferred from diagnostic gain.",
                "Base global lineage guard still marks the retained method stale_lineage when upstream experiments checkpoint advances; v2 records its scoped relevant-lineage validation separately without rewriting lineage_current/status.",
                "Source-hash report reflects files at generation time; regenerate after any source edit.",
            ],
        })
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leaked = [marker for marker in (
            "reply_text", "input_text", "evidence_text", "observed_value",
            "top_scorers", "Mara ate lunch") if marker in serialized]
        leaked_texts = sum(1 for text in raw_texts if text in serialized)
        report["privacy"]["forbidden_internal_keys_in_report"] = leaked
        report["privacy"]["raw_text_in_report"] = bool(leaked_texts or leaked)
        report["privacy"]["leaked_text_count"] = leaked_texts
        if leaked_texts or leaked:
            report["all_checks_pass"] = False
            report["failures"] = list(report["failures"]) + ["privacy_scan"]
        report["elapsed_seconds"] = round(time.monotonic() - started, 3)
        return report
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(REPORT))
    args = parser.parse_args(argv)
    out_path = Path(args.output)
    report = build_report()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8")
    print(json.dumps({
        "output": str(out_path),
        "all_checks_pass": report["all_checks_pass"],
        "checks_passed": report["checks_passed"],
        "checks_total": report["checks_total"],
        "failures": report["failures"],
    }, indent=2, sort_keys=True))
    return 0 if report["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
