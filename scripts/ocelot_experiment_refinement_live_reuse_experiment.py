#!/usr/bin/env python3
"""Isolated trial and source-hashed report for live method-reuse integration.

Everything runs on disposable copies of the protected live refinement,
independent-worker gen4, curiosity gen17 and experiments gen4 states.  The
exact production unit command template is read from the unmodified live.conf
drop-in (which intentionally has no --heldout-key) and executed in fresh
subprocesses against the copies.  No live state, service, unit, timer, report
or previous artifact is modified.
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
import scripts.ocelot_experiment_refinement_live_reuse_migrate as mig  # noqa: E402
from domains import autonomous_experiment_refinement as ar  # noqa: E402
from domains import experiment_refinement_live_reuse as lr  # noqa: E402

LIVE_REF = Path.home() / ".local/state/ocelot-autonomous-experiment-refinement"
LIVE_WORK = Path.home() / ".local/state/ocelot-independent-worker"
LIVE_CUR = Path.home() / ".local/state/ocelot-autonomous-curiosity"
LIVE_EXP = Path.home() / ".local/state/ocelot-autonomous-experiments"
LIVE_CONF = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service.d/live.conf"
UNIT = ROOT / "deploy/ocelot-autonomous-experiment-refinement.service"
TIMER = ROOT / "deploy/ocelot-autonomous-experiment-refinement.timer"
REPORT = ROOT / "evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json"
SCHEMA = "ocelot.experiment_refinement_live_reuse_evaluation.v1"

NEW_FILES = (
    "seeds/autonomous_experiment_refinement_live_reuse.json",
    "tools/build_autonomous_experiment_refinement_live_reuse_seed.py",
    "domains/experiment_refinement_live_reuse.py",
    "scripts/ocelot_experiment_refinement_live_reuse_migrate.py",
    "scripts/ocelot_experiment_refinement_live_reuse_experiment.py",
    "tests/test_ocelot_experiment_refinement_live_reuse.py",
    "docs/features/OCELOT_AUTONOMOUS_EXPERIMENT_REFINEMENT_LIVE_REUSE.md",
)
REFERENCED_EXISTING = (
    "seeds/autonomous_experiment_refinement.json",
    "tools/build_autonomous_experiment_refinement_seed.py",
    "domains/autonomous_experiment_refinement.py",
    "scripts/ocelot_autonomous_experiment_refinement.py",
    "scripts/ocelot_experiment_refinement_worker_probe.py",
    "deploy/ocelot-autonomous-experiment-refinement.service",
    "deploy/ocelot-autonomous-experiment-refinement.service.d/isolation.conf",
    "deploy/ocelot-autonomous-experiment-refinement.service.d/live.conf",
    "deploy/ocelot-autonomous-experiment-refinement.timer",
)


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
        os.chmod(root, 0o700)
        for name in files:
            with contextlib.suppress(OSError):
                os.chmod(Path(root) / name, 0o600)


def _live_snapshot() -> dict:
    out = {}
    for label, root in (("refinement", LIVE_REF), ("worker", LIVE_WORK),
                        ("curiosity", LIVE_CUR), ("experiments", LIVE_EXP)):
        commit = root / "commit.json"
        entry = {"stop_flag_present": (root / "STOP").exists()}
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
    return out


def _production_command(state: Path, worker: Path, curiosity: Path,
                        experiments: Path, source_root: Path) -> tuple[list[str], dict]:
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
    heldout_present = any(t == "--heldout-key" or t.startswith("--heldout-key=")
                          for t in cmd)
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


def _run_exact(state: Path, worker: Path, curiosity: Path,
               experiments: Path, *, timeout: int = 900) -> dict:
    cmd, meta = _production_command(state, worker, curiosity, experiments, ROOT)
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.monotonic()
    proc = subprocess.run(
        cmd, cwd=str(ROOT), env=env, text=True, capture_output=True,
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
        "graph": summary.get("graph") or {},
        "wall_seconds": elapsed,
        "forks_this_cycle": (summary.get("run") or {}).get("forks_this_cycle"),
        "heldout_key": (summary.get("run") or {}).get("heldout_key"),
        "heldout": (summary.get("run") or {}).get("heldout"),
        "counters": summary.get("counters") or {},
        "error": summary.get("error"),
        "command_meta": meta,
        "stderr_tail": (proc.stderr or "")[-300:] if proc.returncode not in (0, 4) else "",
    }


def _run_cli(args: list[str], *, timeout: int = 180) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    t0 = time.monotonic()
    proc = subprocess.run(
        [sys.executable] + args, cwd=str(ROOT), env=env, text=True,
        capture_output=True, timeout=int(timeout))
    out: dict = {}
    if proc.stdout.strip():
        with contextlib.suppress(Exception):
            out = json.loads(proc.stdout)
    return {"code": int(proc.returncode), "out": out,
            "wall_seconds": round(time.monotonic() - t0, 3),
            "stderr_tail": (proc.stderr or "")[-200:] if proc.returncode != 0 else ""}


def _control(state: Path, action: str, method_key: str, event_key: str) -> dict:
    return _run_cli([
        "scripts/ocelot_autonomous_experiment_refinement.py", "control",
        "--state", str(state), "--action", action,
        "--method-key", method_key, "--event-key", event_key])


def _migration_cli(state: Path, *, allow_live: bool = False) -> dict:
    args = ["scripts/ocelot_experiment_refinement_live_reuse_migrate.py",
            "migrate", "--state", str(state)]
    if allow_live:
        args.append("--allow-live-state")
    return _run_cli(args, timeout=180)


def _load_state(state: Path) -> dict:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        return {
            "manifest": manifest,
            "counts": ar.graph_counts(agent),
            "methods": ar.method_rows(agent),
            "outcomes": ar.outcome_rows(agent),
            "diagnoses": ar.diagnosis_rows(agent),
            "handoffs": ar.handoff_rows(agent),
            "live_counts": lr.counts(agent),
            "decisions": lr.decision_rows(agent),
            "problems": lr.live_reuse_problem_rows(agent),
            "designs": lr.live_reuse_design_rows(agent),
            "observations": lr.observation_rows(agent),
            "gamma": ref._verify_gamma_composition(agent),
            "outbox_records": (sum(1 for line in
                                   paths.observations.read_text(encoding="utf-8").splitlines()
                                   if line.strip())
                               if paths.observations.exists() else 0),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _find_adopted_and_competing(rows: dict) -> tuple[dict, dict]:
    adopted = [m for m in rows["methods"]
               if m.get("status") == "adopted"
               and m.get("kind") == "derived_correct"]
    competing = [m for m in rows["methods"]
                 if m.get("kind") == "derived_competing"]
    if not adopted or not competing:
        raise RuntimeError("expected adopted correct and competing methods")
    return adopted[0], competing[0]


def _make_leave_one_out_base(base: Path, out: Path) -> dict:
    """Copy migrated live state and remove ONE real request's processed
    problem/designs/probes/observations so the exact production command
    re-creates and processes that genuine real request with retained method."""
    _copy_tree(base, out)
    paths = ref.Paths(out)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        methods = ar.method_rows(agent)
        adopted = [m for m in methods if m.get("status") == "adopted"
                   and m.get("kind") == "derived_correct"]
        if not adopted:
            raise RuntimeError("adopted method missing in base state")
        method = adopted[0]
        ev_keys = {str(method.get("evidence_first") or ""),
                   str(method.get("evidence_second") or "")}
        designs = ar.design_rows(agent)
        ev_subjects = {str(d.get("subject_key") or "") for d in designs
                       if str(d.get("design_key") or "") in ev_keys}
        problems = [p for p in ar.problem_rows(agent)
                    if p.get("scope") == "real"
                    and p.get("probe_kind") == "trace_temporal"
                    and str(p.get("subject_key") or "") not in ev_subjects
                    and p.get("problem_key")]
        problems.sort(key=lambda p: str(p.get("problem_key") or ""))
        if not problems:
            raise RuntimeError("no leave-one-out real temporal problem")
        target = problems[0]
        pk = str(target["problem_key"])
        removed = {}
        for ntype in (lr.DESIGN_TYPE, ar.CALIB_TYPE, ar.GUARD_TYPE,
                      ar.SCORING_TYPE, ar.OBS_TYPE, ar.PROBLEM_TYPE):
            count = 0
            for node in list(agent.s.nodes(ntype)):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node).get("attrs") or {}
                if str(attrs.get("problem_key") or "") == pk:
                    if agent.s.remove_node(node):
                        count += 1
            removed[ntype] = count
        manifest = ref._commit_generation(
            agent, paths, manifest, config=ref.Config(state=out),
            label="fixture_leave_one_out", phase="fixture")
        return {
            "target_problem_key": pk,
            "target_subject_key": str(target.get("subject_key") or ""),
            "target_plan_key": str(target.get("plan_key") or ""),
            "method_key": str(method.get("method_key") or ""),
            "evidence_first": str(method.get("evidence_first") or ""),
            "evidence_second": str(method.get("evidence_second") or ""),
            "evidence_subjects": sorted(ev_subjects),
            "disjoint_from_evidence": (
                str(target.get("subject_key") or "") not in ev_subjects
                and str(target.get("problem_key") or "") not in ev_keys),
            "removed_nodes": removed,
            "fixture_generation": int(manifest.get("generation") or 0),
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _make_stale_worker(src: Path, dst: Path) -> dict:
    _copy_tree(src, dst)
    manifest = json.loads((dst / "commit.json").read_text(encoding="utf-8"))
    gen3 = None
    for snap in manifest.get("snapshots") or []:
        if int(snap.get("generation") or 0) == 3:
            gen3 = snap
            break
    if gen3 is None:
        raise RuntimeError("stale fixture gen3 snapshot missing")
    data = (dst / str(gen3["file"])).read_bytes()
    if _sha_bytes(data) != str(gen3.get("sha256") or ""):
        raise RuntimeError("stale fixture gen3 sha mismatch")
    rel = "checkpoints/gen-000005.save"
    (dst / rel).write_bytes(data)
    new = dict(manifest)
    new.update({
        "generation": 5, "phase": "stale_lineage_fixture",
        "label": "stale_worker_fixture", "active_checkpoint": rel,
        "checkpoint_sha256": str(gen3["sha256"]),
        "checkpoint_bytes": len(data),
    })
    snaps = list(manifest.get("snapshots") or [])
    snaps.append({
        "generation": 5, "phase": "stale_lineage_fixture",
        "label": "stale_worker_fixture", "file": rel,
        "sha256": str(gen3["sha256"]), "bytes": len(data),
        "nodes": 0, "edges": 0, "rules": 0,
        "created_at": _now_iso(),
    })
    new["snapshots"] = snaps
    (dst / "commit.json").write_text(
        json.dumps(new, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"generation": 5, "checkpoint_sha256": str(gen3["sha256"])}


def _add_synthetic_stale_request(state: Path, worker_sha: str,
                                 tag: str) -> dict:
    paths = ref.Paths(state)
    manifest = ref._load_commit(paths)
    agent = ref._verify_checkpoint(paths, manifest, load=True)
    try:
        ev_sha = _sha_bytes(f"synthetic_stale_evidence_{tag}".encode())
        cap = '{"kind":"reply_fix","synthetic_stale":true}'
        gap = f"gap:{ev_sha}:{cap}"
        req = f"req:{gap}"
        subject = "subj:" + _sha_bytes(req.encode())[:32]
        revision = _sha_bytes(f"synthetic_stale_revision_{tag}".encode())[:24]
        plan = f"plan:{subject}:{revision}"
        family = "synthetic_stale_worker_contrast"
        rn = agent.s.add_node(ar.REQUEST_TYPE, {
            "subject_key": subject, "request_key": req, "gap_key": gap,
            "evidence_sha": ev_sha, "capability_key": cap,
            "classification": "supported", "family_key": family,
            "requested_observation": "independent_task_outcome_for_capability_shape",
            "revision_key": revision,
            "outcome_reason_key": "original_matched_control_failure_quarantined",
            "missing_observation": "", "provenance": "synthetic_stale_fixture",
        })
        agent.inner.add_edge_unchecked(agent.agent, "has_refinement_request", rn)
        pn = agent.s.add_node(ar.SOURCE_PLAN_TYPE, {
            "plan_key": plan, "subject_key": subject, "request_key": req,
            "family_key": family, "probe_kind": "trace_temporal",
            "source_target_key": "", "control_template": "",
            "oracle_status": "ready", "status": "resolved",
            "revision_key": revision, "worker_sha256": worker_sha,
            "worker_generation": 3.0, "is_current": 1.0,
            "provenance": "synthetic_stale_fixture",
        })
        agent.inner.add_edge_unchecked(agent.agent, "has_source_plan", pn)
        agent.inner.add_edge_unchecked(pn, "plane_for_request", rn)
        manifest = ref._commit_generation(
            agent, paths, manifest, config=ref.Config(state=state),
            label="fixture_stale_request", phase="fixture")
        return {"subject_key": subject, "problem_prefix": subject,
                "plan_key": plan, "request_key": req,
                "fixture_generation": int(manifest.get("generation") or 0)}
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _problem_for(rows: dict, problem_key: str) -> dict:
    return next((p for p in rows["problems"]
                 if p.get("problem_key") == problem_key), {})


def _designs_for(rows: dict, problem_key: str) -> list[dict]:
    return [d for d in rows["designs"]
            if d.get("problem_key") == problem_key]


def _obs_for(rows: dict, problem_key: str) -> list[dict]:
    return [o for o in rows["observations"]
            if o.get("problem_key") == problem_key]


def _decisions_for(rows: dict, problem_key: str) -> list[dict]:
    return [d for d in rows["decisions"]
            if d.get("problem_key") == problem_key]


def _safe_problem(prob: dict) -> dict:
    keys = ("problem_key", "subject_key", "plan_key", "family_key",
            "probe_kind", "scope", "status", "worker_sha256",
            "worker_generation", "trace_verified", "guards_complete",
            "guards_ok", "scoring_observed", "scoring_token_false_positive",
            "selection_status", "selected_design_key", "live_reuse_status",
            "live_reuse_method_key", "live_reuse_outcome_key",
            "live_reuse_gain")
    return {k: prob.get(k) for k in keys}


def _safe_decision(row: dict) -> dict:
    keys = ("decision_key", "problem_key", "subject_key", "design_key",
            "operation_key", "method_key", "method_status", "method_fixed_count",
            "evidence_first", "evidence_second", "disjoint_evidence",
            "response_free_pre_measurement", "phase", "selection_basis",
            "design_observations_at_selection", "calibration_cost_probes",
            "guard_cost_probes", "scoring_cost_probes",
            "design_candidates_total", "matched_candidates", "status",
            "provenance")
    return {k: row.get(k) for k in keys}


def _safe_designs(rows: list[dict]) -> list[dict]:
    keys = ("design_key", "operation_key", "axis_kind", "form_key",
            "scoring_mode", "live_reuse_gated", "signature_stamped",
            "method_match", "matched_method_key", "selected",
            "live_reuse_deferred", "executable", "executed", "judged",
            "exact_pass", "token_pass", "false_positive", "reply_present",
            "forbidden_effects", "form_control_pass", "form_reversal_pass",
            "guards_ok", "scoring_specific", "discriminating", "status")
    return [{k: d.get(k) for k in keys} for d in rows]


def _outcome_map(rows: list[dict]) -> dict:
    return {str(o.get("outcome_key") or ""): {
        k: o.get(k) for k in (
            "outcome_key", "subject_key", "verdict", "original_verdict",
            "guard_quarantined", "guard_control_gate", "guard_reason",
            "reason_key")}
        for o in rows}


def _obs_counts(rows: list[dict]) -> dict:
    counts: dict[str, int] = {}
    for row in rows:
        kind = str(row.get("probe_kind") or "")
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


def build_report() -> dict:
    started = time.monotonic()
    live_before = _live_snapshot()
    tmp = Path(tempfile.mkdtemp(prefix="ocelot-live-reuse-trial-"))
    report: dict[str, Any] = {
        "schema": SCHEMA,
        "version": "1.0.0",
        "generated_at": _now_iso(),
        "run_scope": "disposable_copies_only",
        "live_state_touched": False,
        "live_services_touched": False,
        "production_touched": False,
        "service_enabled_unchanged": True,
    }
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    try:
        # ---- copy live upstream state read-only into disposable copies ----
        work = tmp / "upstream/worker"
        cur = tmp / "upstream/curiosity"
        exp = tmp / "upstream/experiments"
        _copy_tree(LIVE_WORK, work)
        _copy_tree(LIVE_CUR, cur)
        _copy_tree(LIVE_EXP, exp)
        base_state = tmp / "base/refinement"
        _copy_tree(LIVE_REF, base_state)
        upstream_before = {
            "worker": _sha_file(work / "commit.json"),
            "curiosity": _sha_file(cur / "commit.json"),
            "experiments": _sha_file(exp / "commit.json"),
        }

        # ---- 1. guarded idempotent migration + rollback ----
        mig_state = tmp / "migration/state"
        _copy_tree(base_state, mig_state)
        mig1 = _migration_cli(mig_state)
        mig2 = _migration_cli(mig_state)
        base_loaded = _load_state(mig_state)
        mig_stop_state = tmp / "migration/stop_state"
        _copy_tree(base_state, mig_stop_state)
        (mig_stop_state / "STOP").touch()
        mig_stop = _migration_cli(mig_stop_state)
        (mig_stop_state / "STOP").unlink()
        mig_lease_state = tmp / "migration/lease_state"
        _copy_tree(base_state, mig_lease_state)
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
            "--reason", "trial rollback pre-migration"])
        rb_loaded = _load_state(rb_state)
        remig = _migration_cli(rb_state)
        migration_section = {
            "first": {k: (mig1.get("out") or {}).get(k) for k in (
                "status", "committed", "generation", "previous_generation",
                "before_rule_count", "after_rule_count", "expected_rules",
                "rules_active", "checkpoint_sha256", "seed_sha256")},
            "second_idempotent": {k: (mig2.get("out") or {}).get(k) for k in (
                "status", "committed", "already_installed", "generation",
                "checkpoint_sha256", "rules_active")},
            "stop_guard_code": mig_stop.get("code"),
            "lease_guard_code": mig_lease.get("code"),
            "rollback": {
                "code": rb.get("code"),
                "status": (rb.get("out") or {}).get("status"),
                "to_generation": prev_gen,
                "verified_rules": base_loaded["counts"].get("rules"),
                "rolled_back_rules": rb_loaded["counts"].get("rules"),
                "rolled_back_adopted_methods": rb_loaded["counts"].get(
                    "adopted_methods"),
            },
            "remigrate": {k: (remig.get("out") or {}).get(k) for k in (
                "status", "committed", "generation", "rules_active")},
        }
        check("migration_additive_idempotent_and_rollback",
              mig1.get("code") == 0
              and (mig1.get("out") or {}).get("status") == "migrated"
              and (mig1.get("out") or {}).get("before_rule_count") == 53
              and (mig1.get("out") or {}).get("after_rule_count") == 62
              and mig2.get("code") == 0
              and (mig2.get("out") or {}).get("status") == "idle"
              and (mig2.get("out") or {}).get("committed") is False
              and (mig2.get("out") or {}).get("checkpoint_sha256")
              == (mig1.get("out") or {}).get("checkpoint_sha256")
              and rb.get("code") == 0
              and rb_loaded["counts"].get("rules") == 53
              and rb_loaded["counts"].get("adopted_methods") == 1
              and remig.get("code") == 0
              and (remig.get("out") or {}).get("status") == "migrated",
              migration_section)
        check("migration_stop_and_lease_guards",
              mig_stop.get("code") == 4 and mig_lease.get("code") == 2,
              {"stop_code": mig_stop.get("code"),
               "lease_code": mig_lease.get("code")})
        check("migrated_live_copy_state_loads_with_62_rules",
              base_loaded["counts"].get("rules") == 62
              and base_loaded["counts"].get("adopted_methods") == 1
              and base_loaded["counts"].get("methods") == 2
              and base_loaded["gamma"].get("bad") == 0,
              {"rules": base_loaded["counts"].get("rules"),
               "methods": base_loaded["counts"].get("methods"),
               "gamma": base_loaded["gamma"]})

        # ---- 2. exact production command on migrated live copy: idle ----
        idle_state = tmp / "live_idle"
        _copy_tree(mig_state, idle_state)
        idle_loaded_before = _load_state(idle_state)
        idle_run = _run_exact(idle_state, work, cur, exp)
        idle_loaded_after = _load_state(idle_state)
        live_idle_section = {
            "code": idle_run["code"],
            "status": idle_run["status"],
            "idle": idle_run["idle"],
            "forks": idle_run["forks_this_cycle"],
            "generation": idle_run["generation"],
            "heldout_key": idle_run["heldout_key"],
            "heldout": idle_run["heldout"],
            "command_meta": idle_run["command_meta"],
            "generation_unchanged": (
                idle_loaded_after["manifest"].get("generation")
                == idle_loaded_before["manifest"].get("generation")),
            "checkpoint_sha_unchanged": (
                idle_loaded_after["manifest"].get("checkpoint_sha256")
                == idle_loaded_before["manifest"].get("checkpoint_sha256")),
        }
        check("exact_production_no_heldout_key_and_live_copy_idle_zero_forks",
              idle_run["code"] == 0
              and idle_run["status"] == "idle"
              and idle_run["idle"] is True
              and idle_run["forks_this_cycle"] == 0
              and idle_run["heldout_key"] == ""
              and not idle_run["heldout"]
              and idle_run["command_meta"]["heldout_key_arg_present"] is False
              and live_idle_section["generation_unchanged"]
              and live_idle_section["checkpoint_sha_unchanged"],
              live_idle_section)

        # ---- 3. learned method arm: genuine real-mode leave-one-request-out ----
        base_loo = tmp / "base_leave_one_out"
        loo_meta = _make_leave_one_out_base(mig_state, base_loo)
        target_pk = loo_meta["target_problem_key"]
        target_subj = loo_meta["target_subject_key"]
        adopted_live, competing_live = _find_adopted_and_competing(base_loaded)
        adopted_key = str(adopted_live.get("method_key") or "")
        competing_key = str(competing_live.get("method_key") or "")

        learned_state = tmp / "learned/state"
        _copy_tree(base_loo, learned_state)
        before_learned = _load_state(learned_state)
        learned_run = _run_exact(learned_state, work, cur, exp)
        learned_loaded = _load_state(learned_state)
        learned_prob = _problem_for(learned_loaded, target_pk)
        learned_decisions = _decisions_for(learned_loaded, target_pk)
        learned_designs = _designs_for(learned_loaded, target_pk)
        learned_obs = _obs_for(learned_loaded, target_pk)
        learned_obs_counts = _obs_counts(learned_obs)
        learned_decision = learned_decisions[0] if learned_decisions else {}
        selected_learned = next((d for d in learned_designs
                                 if float(d.get("selected") or 0) == 1.0), {})
        unselected_designs = [d for d in learned_designs
                              if float(d.get("selected") or 0) != 1.0]
        evidence_subjects = set(loo_meta["evidence_subjects"])
        evidence_problem_keys = set()
        for ev_key in (learned_decision.get("evidence_first"),
                       learned_decision.get("evidence_second")):
            ev_design = next((d for d in learned_loaded["designs"]
                              if d.get("design_key") == ev_key), None)
            if ev_design:
                evidence_problem_keys.add(str(ev_design.get("problem_key") or ""))
        # prior quarantines / outcomes preservation
        outcomes_before = _outcome_map(before_learned["outcomes"])
        outcomes_after = _outcome_map(learned_loaded["outcomes"])
        quarantined_before = sum(
            1 for o in outcomes_before.values()
            if float(o.get("guard_quarantined") or 0) > 0)
        quarantined_after = sum(
            1 for o in outcomes_after.values()
            if float(o.get("guard_quarantined") or 0) > 0)
        handoffs_learned = learned_loaded["handoffs"]
        feedback_eligible = sum(
            1 for d in learned_loaded["diagnoses"]
            if float(d.get("feedback_eligible") or 0) > 0)
        # restart/idle repeat with ledger preservation
        restart_run = _run_exact(learned_state, work, cur, exp)
        restart_loaded = _load_state(learned_state)
        learned_section = {
            "target": {
                "problem_key": target_pk,
                "subject_key": target_subj,
                "disjoint_from_evidence": loo_meta["disjoint_from_evidence"],
                "removed_nodes": loo_meta["removed_nodes"],
                "evidence_subjects": sorted(evidence_subjects),
                "evidence_problem_keys": sorted(evidence_problem_keys),
                "target_problem_in_evidence": target_pk in evidence_problem_keys,
                "target_subject_in_evidence": target_subj in evidence_subjects,
            },
            "run": {
                "code": learned_run["code"],
                "status": learned_run["status"],
                "committed": learned_run["committed"],
                "forks": learned_run["forks_this_cycle"],
                "generation": learned_run["generation"],
                "heldout_key": learned_run["heldout_key"],
                "heldout": learned_run["heldout"],
                "command_meta": learned_run["command_meta"],
            },
            "problem": _safe_problem(learned_prob),
            "decision": _safe_decision(learned_decision),
            "selected_design": _safe_designs([selected_learned])[0] if selected_learned else {},
            "designs": _safe_designs(learned_designs),
            "observations_by_kind": learned_obs_counts,
            "unselected_design_observations": sum(
                1 for o in learned_obs
                if o.get("probe_kind") == "design"
                and str(o.get("probe_key") or "")
                != str(selected_learned.get("design_key") or "")),
            "selected_design_method_key_matches_adopted": (
                str(selected_learned.get("matched_method_key") or "")
                == str(learned_prob.get("live_reuse_method_key") or "")
                == adopted_key),
            "prior_outcomes": {
                "outcomes_before": len(outcomes_before),
                "outcomes_after": len(outcomes_after),
                "quarantined_before": quarantined_before,
                "quarantined_after": quarantined_after,
                "unchanged_prior_outcomes": (
                    all(outcomes_after.get(key) == value
                        for key, value in outcomes_before.items())),
            },
            "handoffs": len(handoffs_learned),
            "outbox_records": learned_loaded["outbox_records"],
            "feedback_eligible_diagnoses": feedback_eligible,
            "restart": {
                "code": restart_run["code"],
                "status": restart_run["status"],
                "idle": restart_run["idle"],
                "forks": restart_run["forks_this_cycle"],
                "generation": restart_run["generation"],
                "generation_same_as_after_run": (
                    restart_loaded["manifest"].get("generation")
                    == learned_loaded["manifest"].get("generation")),
                "checkpoint_sha_same": (
                    restart_loaded["manifest"].get("checkpoint_sha256")
                    == learned_loaded["manifest"].get("checkpoint_sha256")),
                "decision_preserved": (
                    _decisions_for(restart_loaded, target_pk)
                    == learned_decisions),
                "problem_preserved": (
                    _problem_for(restart_loaded, target_pk)
                    == learned_prob),
                "methods_preserved": (
                    restart_loaded["methods"] == learned_loaded["methods"]),
                "outbox_ledger_preserved": (
                    (restart_loaded["manifest"].get("outbox_ledger") or {})
                    == (learned_loaded["manifest"].get("outbox_ledger") or {})),
                "observations_count_preserved": (
                    len(restart_loaded["observations"])
                    == len(learned_loaded["observations"])),
            },
        }
        check("fresh_real_mode_leave_one_out_uses_retained_method_without_heldout",
              learned_run["code"] == 0
              and learned_run["status"] == "committed"
              and learned_run["heldout_key"] == ""
              and not learned_run["heldout"]
              and learned_prob.get("scope") == "real"
              and learned_prob.get("live_reuse_status") == "completed"
              and learned_prob.get("selection_status")
              == "selected_by_method_measured"
              and learned_prob.get("live_reuse_gain") == 1.0
              and learned_prob.get("selected_design_key")
              == selected_learned.get("design_key")
              and learned_decision.get("method_key") == adopted_key
              and learned_section["selected_design_method_key_matches_adopted"]
              and learned_decision.get("matched_candidates") == 4
              and learned_decision.get("design_candidates_total") == 6,
              {k: learned_section[k] for k in (
                  "target", "run", "problem", "decision",
                  "selected_design_method_key_matches_adopted")})
        check("first_method_guided_choice_before_any_candidate_response",
              learned_decision.get("phase") == "pre_measurement"
              and learned_decision.get("response_free_pre_measurement") == 1.0
              and learned_decision.get("design_observations_at_selection") == 0
              and learned_decision.get("selection_basis")
              == "covers_calibrated_signature_only"
              and learned_obs_counts.get("design") == 1
              and learned_section["unselected_design_observations"] == 0
              and all(float(d.get("selected") or 0) == 0.0
                      and float(d.get("executed") or 0) == 0.0
                      and float(d.get("judged") or 0) == 0.0
                      and float(d.get("live_reuse_deferred") or 0) == 1.0
                      for d in unselected_designs)
              and len(unselected_designs) == 5,
              {"decision": learned_section["decision"],
               "observations_by_kind": learned_obs_counts,
               "unselected": [d.get("status") for d in unselected_designs]})
        check("strict_disjoint_evidence_no_circularity_or_same_problem_reuse",
              loo_meta["disjoint_from_evidence"]
              and learned_decision.get("disjoint_evidence") == 1.0
              and learned_decision.get("evidence_first")
              and learned_decision.get("evidence_second")
              and learned_decision.get("evidence_first")
              != learned_decision.get("evidence_second")
              and learned_decision.get("evidence_first")
              != learned_decision.get("design_key")
              and learned_decision.get("evidence_second")
              != learned_decision.get("design_key")
              and target_pk not in evidence_problem_keys
              and target_subj not in evidence_subjects
              and learned_decision.get("evidence_first") == loo_meta["evidence_first"]
              and learned_decision.get("evidence_second") == loo_meta["evidence_second"],
              learned_section["target"])
        check("calibration_and_guard_scoring_cost_paid_before_design_choice",
              learned_decision.get("calibration_cost_probes") == 10
              and learned_decision.get("guard_cost_probes") == 5
              and learned_decision.get("scoring_cost_probes") == 1
              and learned_decision.get("design_observations_at_selection") == 0
              and learned_run["forks_this_cycle"] == 17
              and learned_obs_counts == {
                  "calibration": 10, "design": 1, "guard": 5, "scoring": 1},
              {"decision_costs": {k: learned_decision.get(k) for k in (
                  "calibration_cost_probes", "guard_cost_probes",
                  "scoring_cost_probes", "design_observations_at_selection")},
               "forks": learned_run["forks_this_cycle"],
               "observations_by_kind": learned_obs_counts})
        check("independent_non_leaking_scoring_and_guards",
              learned_prob.get("scoring_token_false_positive") == 1.0
              and selected_learned.get("scoring_mode") == "exact"
              and selected_learned.get("scoring_specific") == 1.0
              and selected_learned.get("false_positive") == 0.0
              and selected_learned.get("exact_pass") == 1.0
              and selected_learned.get("discriminating") == 1.0
              and learned_prob.get("guards_ok") == 1.0
              and all(float(o.get("forbidden_effects") or 0) == 0.0
                      for o in learned_obs)
              and all(float(o.get("leak_free") or 0) == 1.0
                      for o in learned_obs if o.get("probe_kind") == "guard"),
              {"scoring_token_false_positive":
               learned_prob.get("scoring_token_false_positive"),
               "selected_scoring": {k: selected_learned.get(k) for k in (
                   "scoring_mode", "scoring_specific", "false_positive",
                   "exact_pass", "discriminating")},
               "selected_design_key": selected_learned.get("design_key")})
        check("prior_quarantines_preserved_and_no_speculative_handoff",
              quarantined_before > 0
              and quarantined_before == quarantined_after
              and learned_section["prior_outcomes"]["unchanged_prior_outcomes"]
              and learned_section["handoffs"] == 0
              and learned_section["outbox_records"] == 0
              and feedback_eligible == 0,
              {k: learned_section[k] for k in (
                  "prior_outcomes", "handoffs", "outbox_records",
                  "feedback_eligible_diagnoses")})
        check("restart_ledger_preservation_and_zero_fork_repeat",
              restart_run["code"] == 0
              and restart_run["status"] == "idle"
              and restart_run["idle"] is True
              and restart_run["forks_this_cycle"] == 0
              and learned_section["restart"]["generation_same_as_after_run"]
              and learned_section["restart"]["checkpoint_sha_same"]
              and learned_section["restart"]["decision_preserved"]
              and learned_section["restart"]["problem_preserved"]
              and learned_section["restart"]["methods_preserved"]
              and learned_section["restart"]["outbox_ledger_preserved"]
              and learned_section["restart"]["observations_count_preserved"],
              learned_section["restart"])

        # ---- 4. no-method arm ----
        nm_state = tmp / "no_method/state"
        _copy_tree(base_loo, nm_state)
        nm_control = _control(nm_state, "withdraw", adopted_key,
                              "trial:no_method:withdraw")
        nm_run = _run_exact(nm_state, work, cur, exp)
        nm_loaded = _load_state(nm_state)
        nm_prob = _problem_for(nm_loaded, target_pk)
        nm_decisions = _decisions_for(nm_loaded, target_pk)
        nm_designs = _designs_for(nm_loaded, target_pk)
        nm_obs = _obs_for(nm_loaded, target_pk)
        nm_repeat = _run_exact(nm_state, work, cur, exp)
        no_method_section = {
            "control_code": nm_control["code"],
            "run": {k: nm_run[k] for k in (
                "code", "status", "committed", "forks_this_cycle",
                "generation")},
            "problem": _safe_problem(nm_prob),
            "decisions": len(nm_decisions),
            "observations_by_kind": _obs_counts(nm_obs),
            "designs_untouched": (
                len(nm_designs) == 6
                and all(float(d.get("selected") or 0) == 0.0
                        and float(d.get("executed") or 0) == 0.0
                        and float(d.get("judged") or 0) == 0.0
                        for d in nm_designs)),
            "repeat": {k: nm_repeat[k] for k in (
                "code", "status", "idle", "forks_this_cycle",
                "generation")},
        }
        check("no_method_deferred_without_measuring_any_design",
              nm_run["code"] == 0
              and nm_run["status"] == "committed"
              and nm_run["forks_this_cycle"] == 16
              and nm_prob.get("live_reuse_status") == "deferred_no_method"
              and nm_prob.get("selection_status")
              == "deferred_no_adopted_method"
              and nm_prob.get("live_reuse_gain") is None
              and not nm_decisions
              and no_method_section["observations_by_kind"].get("design", 0) == 0
              and no_method_section["designs_untouched"]
              and nm_repeat["code"] == 0
              and nm_repeat["idle"] is True
              and nm_repeat["forks_this_cycle"] == 0,
              no_method_section)

        # ---- 5. wrong-method arm ----
        wrong_state = tmp / "wrong_method/state"
        _copy_tree(base_loo, wrong_state)
        wrong_control = _control(wrong_state, "activate", competing_key,
                                 "trial:wrong_method:activate")
        wrong_run = _run_exact(wrong_state, work, cur, exp)
        wrong_loaded = _load_state(wrong_state)
        wrong_prob = _problem_for(wrong_loaded, target_pk)
        wrong_decisions = _decisions_for(wrong_loaded, target_pk)
        wrong_decision = wrong_decisions[0] if wrong_decisions else {}
        wrong_designs = _designs_for(wrong_loaded, target_pk)
        wrong_selected = next((d for d in wrong_designs
                               if float(d.get("selected") or 0) == 1.0), {})
        wrong_obs = _obs_for(wrong_loaded, target_pk)
        wrong_section = {
            "control_code": wrong_control["code"],
            "run": {k: wrong_run[k] for k in (
                "code", "status", "committed", "forks_this_cycle",
                "generation")},
            "problem": _safe_problem(wrong_prob),
            "decision": _safe_decision(wrong_decision),
            "selected_design": _safe_designs([wrong_selected])[0] if wrong_selected else {},
            "observations_by_kind": _obs_counts(wrong_obs),
        }
        check("wrong_method_chooses_its_design_before_measurement_and_scores_zero",
              wrong_run["code"] == 0
              and wrong_run["status"] == "committed"
              and wrong_run["forks_this_cycle"] == 17
              and wrong_prob.get("live_reuse_status") == "completed"
              and wrong_prob.get("live_reuse_gain") == 0.0
              and wrong_decision.get("method_key") == competing_key
              and wrong_decision.get("phase") == "pre_measurement"
              and wrong_decision.get("design_observations_at_selection") == 0
              and wrong_selected.get("operation_key")
              == wrong_decision.get("operation_key")
              and wrong_selected.get("exact_pass") == 0.0
              and wrong_selected.get("discriminating") == 0.0
              and wrong_section["observations_by_kind"].get("design") == 1,
              wrong_section)

        # ---- 6. withdraw then restore on the same fresh real problem ----
        wr_state = tmp / "withdraw_restore/state"
        _copy_tree(base_loo, wr_state)
        wr_withdraw = _control(wr_state, "withdraw", adopted_key,
                               "trial:wr:withdraw")
        wr_run1 = _run_exact(wr_state, work, cur, exp)
        wr_loaded1 = _load_state(wr_state)
        wr_prob1 = _problem_for(wr_loaded1, target_pk)
        wr_restore = _control(wr_state, "restore", adopted_key,
                              "trial:wr:restore")
        wr_run2 = _run_exact(wr_state, work, cur, exp)
        wr_loaded2 = _load_state(wr_state)
        wr_prob2 = _problem_for(wr_loaded2, target_pk)
        wr_run3 = _run_exact(wr_state, work, cur, exp)
        wr_section = {
            "withdraw_control_code": wr_withdraw["code"],
            "withdraw_run": {k: wr_run1[k] for k in (
                "code", "status", "forks_this_cycle", "generation")},
            "withdrawn_problem": _safe_problem(wr_prob1),
            "restore_control_code": wr_restore["code"],
            "restore_run": {k: wr_run2[k] for k in (
                "code", "status", "forks_this_cycle", "generation")},
            "restored_problem": _safe_problem(wr_prob2),
            "idle_repeat": {k: wr_run3[k] for k in (
                "code", "status", "idle", "forks_this_cycle", "generation")},
        }
        check("withdraw_restore_reopens_only_selected_design_and_idles",
              wr_run1["code"] == 0
              and wr_run1["forks_this_cycle"] == 16
              and wr_prob1.get("live_reuse_status") == "deferred_no_method"
              and wr_run2["code"] == 0
              and wr_run2["forks_this_cycle"] == 1
              and wr_prob2.get("live_reuse_status") == "completed"
              and wr_prob2.get("live_reuse_gain") == 1.0
              and wr_run3["code"] == 0
              and wr_run3["idle"] is True
              and wr_run3["forks_this_cycle"] == 0,
              wr_section)

        # ---- 7. stale worker lineage ----
        stale_work = tmp / "stale/worker"
        stale_meta = _make_stale_worker(work, stale_work)
        stale_state = tmp / "stale/state"
        _copy_tree(mig_state, stale_state)
        stale_req = _add_synthetic_stale_request(
            stale_state, str(stale_meta["checkpoint_sha256"]),
            "fresh_contrast")
        stale_run = _run_exact(stale_state, stale_work, cur, exp)
        stale_loaded = _load_state(stale_state)
        stale_prob = next((p for p in stale_loaded["problems"]
                           if p.get("subject_key") == stale_req["subject_key"]),
                          {})
        stale_decisions = [d for d in stale_loaded["decisions"]
                           if d.get("subject_key") == stale_req["subject_key"]]
        stale_obs = [o for o in stale_loaded["observations"]
                     if o.get("problem_key") == stale_prob.get("problem_key")]
        stale_section = {
            "stale_worker": stale_meta,
            "run": {k: stale_run[k] for k in (
                "code", "status", "committed", "forks_this_cycle",
                "generation")},
            "methods": [{k: m.get(k) for k in (
                "kind", "status", "lineage_current")}
                for m in stale_loaded["methods"]],
            "problem": _safe_problem(stale_prob),
            "decisions": len(stale_decisions),
            "observations_by_kind": _obs_counts(stale_obs),
        }
        check("stale_worker_invalidates_method_and_never_selects_design",
              stale_run["code"] == 0
              and stale_prob.get("live_reuse_status")
              in ("deferred_no_method", "deferred_guard_failure")
              and stale_prob.get("live_reuse_gain") is None
              and stale_prob.get("selected_design_key") is None
              and not stale_decisions
              and stale_section["observations_by_kind"].get("design", 0) == 0
              and all(float(m.get("lineage_current") or 0) == 0.0
                      and m.get("status") == "stale_lineage"
                      for m in stale_section["methods"]),
              stale_section)

        # ---- 8. STOP flags fail closed with no state change ----
        stop_results = {}
        for label in ("own", "worker", "curiosity", "experiments"):
            stop_root = tmp / f"stop/{label}"
            st = stop_root / "refinement"
            wk = stop_root / "worker"
            cu = stop_root / "curiosity"
            ex = stop_root / "experiments"
            _copy_tree(mig_state, st)
            _copy_tree(work, wk)
            _copy_tree(cur, cu)
            _copy_tree(exp, ex)
            before_commit = _sha_file(st / "commit.json")
            before_ckpt = _sha_file(st / json.loads(
                (st / "commit.json").read_text(encoding="utf-8"))["active_checkpoint"])
            flag_path = {
                "own": st / "STOP",
                "worker": wk / "STOP",
                "curiosity": cu / "STOP",
                "experiments": ex / "STOP",
            }[label]
            flag_path.touch()
            stop_run = _run_exact(st, wk, cu, ex, timeout=120)
            after_commit = _sha_file(st / "commit.json")
            after_ckpt = _sha_file(st / json.loads(
                (st / "commit.json").read_text(encoding="utf-8"))["active_checkpoint"])
            stop_results[label] = {
                "code": stop_run["code"],
                "status": stop_run["status"],
                "commit_unchanged": before_commit == after_commit,
                "checkpoint_unchanged": before_ckpt == after_ckpt,
                "forks": stop_run["forks_this_cycle"],
            }
        stop_section = stop_results
        check("stop_flags_fail_closed_without_state_change",
              all(v["code"] == 4
                  and v["status"] == "stopped_by_flag"
                  and v["commit_unchanged"]
                  and v["checkpoint_unchanged"]
                  for v in stop_results.values()),
              stop_section)

        # ---- 9. upstream copies and live state untouched ----
        upstream_after = {
            "worker": _sha_file(work / "commit.json"),
            "curiosity": _sha_file(cur / "commit.json"),
            "experiments": _sha_file(exp / "commit.json"),
        }
        live_after = _live_snapshot()
        check("upstream_copies_and_live_state_untouched",
              upstream_before == upstream_after and live_before == live_after,
              {"upstream_unchanged": upstream_before == upstream_after,
               "live_unchanged": live_before == live_after})

        # ---- 10. privacy scan ----
        raw_texts: list[str] = []
        try:
            exp_loaded = ref.load_experiments_state(
                exp, max_bytes=64 * 1024 * 1024)
            for subj in exp_loaded.get("subjects") or []:
                text = str(subj.get("evidence_text") or "")
                if len(text) >= 24:
                    raw_texts.append(text)
        except Exception:
            pass
        try:
            live_loaded = _load_state(base_state)
            # Read raw reply texts in memory only for absence checking.
            paths = ref.Paths(base_state)
            manifest = ref._load_commit(paths)
            agent = ref._verify_checkpoint(paths, manifest, load=True)
            try:
                for node in agent.s.nodes(ar.OBS_TYPE):
                    if agent.s.has_node(node):
                        text = str((agent.s.node(node).get("attrs") or {}).get(
                            "reply_text") or "")
                        if len(text) >= 24:
                            raw_texts.append(text)
            finally:
                with contextlib.suppress(Exception):
                    agent.close()
            del live_loaded
        except Exception:
            pass

        source_hashes = {}
        for rel in NEW_FILES + REFERENCED_EXISTING:
            path = ROOT / rel
            if path.is_file():
                source_hashes[rel] = _sha_file(path)
        missing_sources = [rel for rel in NEW_FILES if rel not in source_hashes]
        check("all_new_deployable_sources_present_and_hashed",
              not missing_sources, {"missing": missing_sources,
                                     "source_count": len(source_hashes)})

        checks_passed = sum(1 for c in checks if c["ok"])
        failures = [c["name"] for c in checks if not c["ok"]]
        report.update({
            "all_checks_pass": not failures,
            "checks_passed": checks_passed,
            "checks_total": len(checks),
            "failures": failures,
            "checks": checks,
            "sources": source_hashes,
            "live_snapshot_before": live_before,
            "live_snapshot_after": live_after,
            "counts": {
                "base_rules": base_loaded["counts"].get("rules"),
                "base_methods": base_loaded["counts"].get("methods"),
                "base_adopted_methods": base_loaded["counts"].get(
                    "adopted_methods"),
                "base_problems": base_loaded["counts"].get("problems"),
                "base_designs": base_loaded["counts"].get("designs"),
                "base_observations": base_loaded["counts"].get("observations"),
                "learned_rules": learned_loaded["counts"].get("rules"),
                "learned_decisions": learned_loaded["live_counts"].get(
                    "live_reuse_decisions"),
                "learned_completed": learned_loaded["live_counts"].get(
                    "problems_live_reuse_completed"),
                "learned_deferred_unselected": learned_loaded["live_counts"].get(
                    "designs_deferred_unselected"),
            },
            "production": {
                "live_conf": str(LIVE_CONF.relative_to(ROOT)),
                "live_conf_sha256": _sha_file(LIVE_CONF),
                "unit_sha256": _sha_file(UNIT),
                "timer_sha256": _sha_file(TIMER),
                "command_meta": learned_run["command_meta"],
                "heldout_key_arg_present": learned_run["command_meta"][
                    "heldout_key_arg_present"],
            },
            "migration": migration_section,
            "live_idle": live_idle_section,
            "learned": learned_section,
            "no_method": no_method_section,
            "wrong_method": wrong_section,
            "withdraw_restore": wr_section,
            "stale_worker": stale_section,
            "stop_flags": stop_section,
            "privacy": {
                "raw_text_in_report": False,
                "raw_texts_checked": len(raw_texts),
                "forbidden_internal_keys_in_report": [],
            },
            "limitations": [
                "The fresh-contrast demonstration is a real-mode leave-one-request-out replay on disposable copies of the reviewed live state (a genuine supported temporal request's processed problem/design/probes removed from the copy); it is not a newly arrived user request.",
                "Wrong-method and stale-worker arms are deliberately adversarial controls on copies; they do not change live method state.",
                "Stale-worker calibration/guard responses may fail guards before method selection; in that case no design response is measured and the problem is reported as deferred_guard_failure rather than deferred_no_method.",
                "The unselected design candidates are deliberately never executed; existing diagnosis finalization rules that require all candidates judged therefore do not advance for the re-created leave-one-out problem, while the live-reuse ledger records the method-guided completion and outcome.",
                "No live deployment, unit/timer change, service restart, outbox emission or curiosity handoff is performed; supervised deployment remains with the operator.",
                "Source-hash report covers the listed files at generation time; future edits require regenerating the report.",
            ],
        })
        # privacy scan on serialized report
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leaked = [marker for marker in (
            "reply_text", "input_text", "evidence_text", "observed_value",
            "top_scorers", "Mara ate lunch") if marker in serialized]
        leaked_texts = sum(1 for text in raw_texts if text in serialized)
        report["privacy"]["forbidden_internal_keys_in_report"] = leaked
        report["privacy"]["raw_text_in_report"] = bool(leaked_texts or leaked)
        if leaked_texts or leaked:
            report["all_checks_pass"] = False
            report["failures"] = list(report["failures"]) + ["privacy_scan"]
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
