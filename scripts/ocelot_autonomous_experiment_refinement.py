#!/usr/bin/env python3
"""Standalone autonomous experiment refinement and method-shape learning.

Reads protected curiosity, independent-worker and experiments states
READ-ONLY (commit manifests + checkpoints verified), copies worker snapshots
into disposable sandbox forks inside this module's own protected state,
reproduces stored baseline experiments through the unmodified ordinary
worker ``_apply_turn`` in fresh subprocesses, composes competing single-axis
designs from held operations, learns a persistent investigative method shape
from contrastive observed outcomes via AntiUnify/AntiUnifyWitness, applies it
to a disjoint held-out problem, and emits provenance-bound observations only
for fully validated capability verdicts.

All decisions (classification, diagnosis, design admissibility/composition,
judgment, calibration, method learning/adoption/control, held-out selection,
handoff eligibility) are Rust graph rules in
``seeds/autonomous_experiment_refinement.json``.  This file only does
mechanical I/O, verified copies, bounded subprocess execution, atomic
own-state commits, lease/STOP/bounds/rollback and privacy-safe readback.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from domains.autonomous_experiment_refinement import (  # noqa: E402
    ARM_TYPE,
    CALIB_TYPE,
    CONTROL_TYPE,
    DESIGN_TYPE,
    DIAG_TYPE,
    FORM_TYPE,
    GUARD_TYPE,
    HANDOFF_TYPE,
    METHOD_TYPE,
    OBS_TYPE,
    OP_TYPE,
    POLICY_TYPE,
    PROBLEM_TYPE,
    REQUEST_TYPE,
    SCORING_TYPE,
    SOURCE_CASE_TYPE,
    SOURCE_OUTCOME_TYPE,
    SOURCE_PLAN_TYPE,
    SOURCE_TYPE,
    TOKEN_TYPE,
    calibration_rows,
    case_rows,
    configure_policy,
    control_rows,
    design_rows,
    diagnosis_rows,
    graph_counts,
    guard_rows,
    handoff_rows,
    mark_handoff_emitted,
    method_rows,
    observation_rows,
    outcome_rows,
    plan_rows,
    problem_rows,
    project_control_event,
    project_observation,
    project_oracle_token,
    project_problem_trace,
    project_request,
    project_source,
    project_source_case,
    project_source_outcome,
    project_source_plan,
    request_rows,
    scoring_rows,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_experiment_refinement"

COMMIT_SCHEMA = "ocelot.autonomous_experiment_refinement_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_experiment_refinement_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_experiment_refinement_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_experiment_refinement_run.v1"
STATUS_SCHEMA = "ocelot.autonomous_experiment_refinement_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_experiment_refinement_rollback.v1"
OBSERVATION_SCHEMA = "ocelot.curiosity_observation.v1"
PAYLOAD_SCHEMA = "ocelot.verified_experiment_refinement_outcome.v1"
SOURCE_KIND = "independent_oracle_refinement_verdict.v1"
PRODUCER = "ocelot-autonomous-experiment-refinement"

CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
EXPERIMENTS_COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"

DEFAULT_STATE = (
    os.environ.get("OCELOT_EXPERIMENT_REFINEMENT_STATE")
    or str(Path.home() / ".local/state/"
           "ocelot-autonomous-experiment-refinement")
)
DEFAULT_CURIOSITY_STATE = (
    os.environ.get("OCELOT_CURIOSITY_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
)
DEFAULT_WORKER_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)
DEFAULT_EXPERIMENTS_STATE = (
    os.environ.get("OCELOT_EXPERIMENTS_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-experiments")
)
DEFAULT_SOURCE_ROOT = str(ROOT)
DEFAULT_HELDOUT_KEY = "heldout:artifact_sequence_v1"
PROBE_SCRIPT = ROOT / "scripts/ocelot_experiment_refinement_worker_probe.py"
WORKER_SCRIPT = ROOT / "scripts/ocelot_independent_worker.py"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6
EXIT_FAULT = 70

FORBIDDEN_NODE_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
)
PROBE_KIND_BY_TYPE = {
    DESIGN_TYPE: "design",
    CALIB_TYPE: "calibration",
    GUARD_TYPE: "guard",
    SCORING_TYPE: "scoring",
}


class RefinementError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(RefinementError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(RefinementError):
    exit_code = EXIT_CORRUPT


class StopFlagged(RefinementError):
    exit_code = EXIT_STOP


class LimitExceeded(RefinementError):
    exit_code = EXIT_LIMIT


class RollbackFailed(RefinementError):
    exit_code = EXIT_ROLLBACK


class FaultInjected(RefinementError):
    exit_code = EXIT_FAULT


# ---------------------------------------------------------------------------
# FS / hashing helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _fsync_dir(path: Path) -> None:
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_fsync(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{path.name}-{os.getpid()}-{time.time_ns()}"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp), str(path))
        _fsync_dir(path.parent)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


def _atomic_write_json(path: Path, obj: Any) -> None:
    _write_fsync(path, (json.dumps(
        obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
        "utf-8"))


def _append_line_fsync(path: Path, obj: Any, *, max_bytes: int) -> None:
    line = (json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n"
            ).encode("utf-8")
    existing = path.stat().st_size if path.exists() else 0
    if existing + len(line) > int(max_bytes):
        raise LimitExceeded(f"append to {path.name} would exceed bound")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    _fsync_dir(path.parent)


def _read_jsonl_keys(path: Path, key_field: str) -> set[str]:
    keys: set[str] = set()
    if not path.exists():
        return keys
    try:
        with path.open("rb") as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                try:
                    obj = json.loads(raw.decode("utf-8"))
                except Exception:
                    continue
                if isinstance(obj, dict) and obj.get(key_field):
                    keys.add(str(obj[key_field]))
    except OSError:
        pass
    return keys


# ---------------------------------------------------------------------------
# Protected state / lease
# ---------------------------------------------------------------------------

class Paths:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()
        self.commit = self.root / "commit.json"
        self.checkpoints = self.root / "checkpoints"
        self.history = self.root / "history"
        self.forks_dir = self.root / "forks"
        self.sandbox_dir = self.root / "sandbox"
        self.outbox = self.root / "outbox"
        self.observations = self.outbox / "curiosity_observations.jsonl"
        self.lock = self.root / "refinement.lock"
        self.lease = self.root / "lease.json"
        self.health = self.root / "health.json"
        self.last_run = self.root / "last_run.json"
        self.stop = self.root / "STOP"

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        for directory in (self.checkpoints, self.history, self.forks_dir,
                          self.sandbox_dir, self.outbox):
            directory.mkdir(parents=True, exist_ok=True)
            os.chmod(directory, 0o700)

    def safe_path(self, rel: str) -> Path:
        if not rel or rel.startswith("/") or ".." in Path(rel).parts:
            raise StateCorrupt("unsafe state path")
        candidate = (self.root / rel).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise StateCorrupt("state path escapes root") from exc
        return candidate


class WriterLease:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self.fd: int | None = None

    def acquire(self) -> None:
        self.paths.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.paths.root, 0o700)
        if self.paths.lock.is_symlink():
            raise StateCorrupt("lease file must not be symlink")
        fd = os.open(str(self.paths.lock), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise LeaseHeld("refinement writer lease is held") from exc
        self.fd = fd
        _atomic_write_json(self.paths.lease, {
            "schema": LEASE_SCHEMA,
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "acquired_at": _now_iso(),
            "state_dir": str(self.paths.root),
        })

    def release(self) -> None:
        if self.fd is not None:
            with contextlib.suppress(Exception):
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            with contextlib.suppress(Exception):
                os.close(self.fd)
            self.fd = None
        with contextlib.suppress(FileNotFoundError):
            self.paths.lease.unlink()


def _lease_active(paths: Paths) -> tuple[bool, dict | None]:
    if not paths.lock.exists():
        return False, None
    fd = os.open(str(paths.lock), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False, None
    except BlockingIOError:
        holder = None
        if paths.lease.exists():
            with contextlib.suppress(Exception):
                holder = json.loads(paths.lease.read_text(encoding="utf-8"))
        return True, holder
    finally:
        os.close(fd)


@dataclass
class Config:
    state: Path
    worker_state: Path = Path(DEFAULT_WORKER_STATE)
    curiosity_state: Path = Path(DEFAULT_CURIOSITY_STATE)
    experiments_state: Path = Path(DEFAULT_EXPERIMENTS_STATE)
    source_root: Path = Path(DEFAULT_SOURCE_ROOT)
    heldout_key: str = ""
    heldout_active: bool = False
    max_nodes: int = 150000
    max_checkpoint_bytes: int = 64 * 1024 * 1024
    max_worker_checkpoint_bytes: int = 96 * 1024 * 1024
    max_curiosity_checkpoint_bytes: int = 64 * 1024 * 1024
    max_experiments_checkpoint_bytes: int = 64 * 1024 * 1024
    max_subjects: int = 128
    max_forks_per_run: int = 128
    max_rounds: int = 8
    max_probe_timeout: int = 120
    max_reply_chars: int = 4000
    max_source_bytes: int = 2 * 1024 * 1024
    max_oracle_tokens: int = 8
    max_outbox_bytes: int = 4 * 1024 * 1024
    max_snapshots: int = 8
    inject_fault: str = ""


# ---------------------------------------------------------------------------
# Upstream read-only verification / extraction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UpstreamArchive:
    root: Path
    manifest: dict
    active_bytes: bytes
    active_sha256: str

    def bytes_for_sha(self, sha: str) -> bytes:
        if not sha:
            raise StateCorrupt("worker checkpoint sha missing")
        if sha == self.active_sha256:
            return self.active_bytes
        for snap in self.manifest.get("snapshots") or []:
            if not isinstance(snap, dict):
                continue
            if str(snap.get("sha256") or "") != sha:
                continue
            rel = str(snap.get("file") or "")
            path = (self.root / rel).resolve()
            try:
                path.relative_to(self.root)
            except ValueError as exc:
                raise StateCorrupt("worker snapshot escapes root") from exc
            if not path.is_file() or path.is_symlink():
                raise StateCorrupt("worker snapshot missing or symlink")
            data = path.read_bytes()
            if _sha_bytes(data) != sha:
                raise StateCorrupt("worker snapshot sha mismatch")
            return data
        raise StateCorrupt("worker checkpoint generation not found")


def _verify_readonly_checkpoint(root: Path, *, schema: str,
                                max_bytes: int,
                                kind: str) -> tuple[dict, bytes, str, Path]:
    root = Path(root).expanduser().resolve()
    commit = root / "commit.json"
    if not commit.is_file() or commit.is_symlink():
        raise StateCorrupt(f"{kind} commit manifest unavailable")
    try:
        manifest = json.loads(commit.read_text(encoding="utf-8"))
    except Exception as exc:
        raise StateCorrupt(
            f"{kind} commit manifest unreadable: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != schema:
        raise StateCorrupt(f"{kind} commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if (not rel or len(expected_sha) != 64 or expected_bytes <= 0
            or int(manifest.get("generation") or 0) < 1):
        raise StateCorrupt(f"{kind} commit manifest incomplete")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt(f"{kind} checkpoint escapes root") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt(f"{kind} checkpoint missing or symlink")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded(f"{kind} checkpoint exceeds read bound")
    try:
        data = candidate.read_bytes()
    except OSError as exc:
        raise StateCorrupt(f"{kind} checkpoint unreadable: "
                           f"{type(exc).__name__}") from exc
    if len(data) != expected_bytes:
        raise StateCorrupt(f"{kind} checkpoint size mismatch")
    if _sha_bytes(data) != expected_sha:
        raise StateCorrupt(f"{kind} checkpoint sha mismatch")
    return manifest, data, expected_sha, candidate


def load_worker_archive(worker_root: Path, *,
                        max_bytes: int) -> UpstreamArchive:
    root = Path(worker_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present")
    manifest, data, sha, _candidate = _verify_readonly_checkpoint(
        root, schema=WORKER_COMMIT_SCHEMA, max_bytes=max_bytes, kind="worker")
    return UpstreamArchive(root=root, manifest=manifest, active_bytes=data,
                           active_sha256=sha)


def load_curiosity_requests(curiosity_root: Path, *,
                            max_bytes: int) -> tuple[dict, bytes, str, list[dict], dict]:
    root = Path(curiosity_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("curiosity STOP flag present")
    manifest, data, sha, candidate = _verify_readonly_checkpoint(
        root, schema=CURIOSITY_COMMIT_SCHEMA, max_bytes=max_bytes,
        kind="curiosity")
    agent = None
    try:
        agent = WorldAdapter.load(str(candidate))
        requests = []
        for node in agent.s.nodes("CuriosityObservationRequest"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if str(attrs.get("status") or "") != "pending":
                continue
            requests.append({
                "request_key": str(attrs.get("request_key") or ""),
                "gap_key": str(attrs.get("gap_key") or ""),
                "evidence_sha": str(attrs.get("evidence_sha") or ""),
                "capability_key": str(attrs.get("capability_key") or ""),
                "requested_observation": str(
                    attrs.get("requested_observation") or ""),
            })
        requests.sort(key=lambda row: row["request_key"])
        counts = {
            "pending_requests": len(requests),
            "gaps": sum(1 for n in agent.s.nodes("CuriosityGap")
                        if agent.s.has_node(n)),
            "retained_knowledge": sum(
                1 for n in agent.s.nodes("CuriosityRetainedKnowledge")
                if agent.s.has_node(n)),
            "external_observations": sum(
                1 for n in agent.s.nodes("CuriosityExternalObservation")
                if agent.s.has_node(n)),
            "witnesses": sum(1 for n in agent.s.nodes("CuriosityWitness")
                             if agent.s.has_node(n)),
            "conclusions": sum(1 for n in agent.s.nodes("CuriosityConclusion")
                               if agent.s.has_node(n)),
        }
        return manifest, data, sha, requests, counts
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def _exp_rows(agent: Any, node_type: str) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            attrs["_id"] = int(getattr(node, "value", node))
            rows.append(attrs)
    except Exception:
        return []
    return rows


def load_experiments_state(experiments_root: Path, *,
                           max_bytes: int) -> dict:
    root = Path(experiments_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("experiments STOP flag present")
    manifest, data, sha, candidate = _verify_readonly_checkpoint(
        root, schema=EXPERIMENTS_COMMIT_SCHEMA, max_bytes=max_bytes,
        kind="experiments")
    agent = None
    try:
        agent = WorldAdapter.load(str(candidate))
        out = {
            "manifest": manifest,
            "checkpoint_sha256": sha,
            "checkpoint_bytes": len(data),
            "subjects": _exp_rows(agent, "ExperimentSubject"),
            "plans": _exp_rows(agent, "ExperimentPlan"),
            "cases": _exp_rows(agent, "ExperimentCase"),
            "outcomes": _exp_rows(agent, "ExperimentOutcome"),
            "handoffs": _exp_rows(agent, "ExperimentHandoffRecord"),
            "families": _exp_rows(agent, "ExperimentFamily"),
            "source_specs": _exp_rows(agent, "ExperimentSourceSpec"),
            "traces": _exp_rows(agent, "ExperimentTrace"),
        }
        return out
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def _ast_tokens(extractor: str, symbol: str, text: str,
                limit: int) -> list[str]:
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    tokens: set[str] = set()
    if extractor == "literal_for_name":
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare):
                names = {sub.id for sub in ast.walk(node)
                         if isinstance(sub, ast.Name)}
                if symbol in names:
                    for comp in [node.left, *node.comparators]:
                        if (isinstance(comp, ast.Constant)
                                and isinstance(comp.value, str)
                                and comp.value.strip()):
                            tokens.add(comp.value.strip())
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = (node.targets if isinstance(node, ast.Assign)
                           else [node.target])
                names = {sub.id for target in targets
                         for sub in ast.walk(target)
                         if isinstance(sub, ast.Name)}
                value = node.value
                if (symbol in names and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)
                        and value.value.strip()):
                    tokens.add(value.value.strip())
    elif extractor == "tool_definition_names":
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = (node.targets if isinstance(node, ast.Assign)
                           else [node.target])
                names = {sub.id for target in targets
                         for sub in ast.walk(target)
                         if isinstance(sub, ast.Name)}
                if symbol not in names or node.value is None:
                    continue
                for sub in ast.walk(node.value):
                    if not isinstance(sub, ast.Dict):
                        continue
                    for key_node, value_node in zip(sub.keys, sub.values):
                        if (isinstance(key_node, ast.Constant)
                                and key_node.value == "name"
                                and isinstance(value_node, ast.Constant)
                                and isinstance(value_node.value, str)
                                and value_node.value.strip()):
                            tokens.add(value_node.value.strip())
    elif extractor == "int_constant":
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = (node.targets if isinstance(node, ast.Assign)
                           else [node.target])
                names = {sub.id for target in targets
                         for sub in ast.walk(target)
                         if isinstance(sub, ast.Name)}
                value = node.value
                if (symbol in names and isinstance(value, ast.Constant)
                        and isinstance(value.value, int)
                        and not isinstance(value.value, bool)):
                    tokens.add(str(value.value))
    elif extractor == "symbol_exists":
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                 ast.ClassDef)) and node.name == symbol:
                tokens.add(symbol)
    return sorted(tokens)[:max(1, int(limit))]


def _safe_source_file(source_root: Path, rel: str,
                      max_bytes: int) -> tuple[Path, str, bytes, str]:
    root = Path(source_root).expanduser().resolve()
    raw = str(rel or "")
    if not raw or raw.startswith("/") or ".." in Path(raw).parts:
        raise StateCorrupt("unsafe source oracle path")
    candidate = (root / raw).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt("source oracle escapes root") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt("source oracle missing or symlink")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded("source oracle exceeds byte bound")
    data = candidate.read_bytes()
    return candidate, raw, data, _sha_bytes(data)


def _extract_source_tokens(exp: dict, source_root: Path,
                           source_target_key: str, config: Config) -> list[dict]:
    specs = [row for row in exp.get("source_specs") or []
             if str(row.get("target_key") or "") == str(source_target_key)]
    specs.sort(key=lambda row: (
        0 if str(row.get("fact_role") or "") == "positive" else 1,
        str(row.get("spec_key") or "")))
    results: list[dict] = []
    for spec in specs:
        try:
            _path, rel, data, file_sha = _safe_source_file(
                Path(config.source_root), str(spec.get("source_file") or ""),
                int(config.max_source_bytes))
        except (StateCorrupt, LimitExceeded):
            continue
        text = data.decode("utf-8", errors="replace")
        tokens = _ast_tokens(str(spec.get("extractor") or ""),
                             str(spec.get("symbol") or ""), text,
                             int(config.max_oracle_tokens))
        for token in tokens:
            results.append({
                "token": token,
                "spec_key": str(spec.get("spec_key") or ""),
                "source_file": rel,
                "source_sha256": file_sha,
                "role": "primary" if not results else "supporting",
                "fact_role": str(spec.get("fact_role") or ""),
            })
            if len(results) >= int(config.max_oracle_tokens):
                return results
    return results


# ---------------------------------------------------------------------------
# State initialization / commit / rollback
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "rollbacks": 0,
        "subjects_projected": 0,
        "baseline_refresh_forks": 0,
        "calibration_forks": 0,
        "guard_forks": 0,
        "scoring_forks": 0,
        "design_forks": 0,
        "heldout_design_forks": 0,
        "forks_executed": 0,
        "handoffs_emitted": 0,
        "controls_applied": 0,
        "external_network_calls_attempted": 0,
        "teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "host_actions_attempted": 0,
        "live_state_writes": 0,
        "daemon_write_requests": 0,
    }


def _graph_stats(agent: Any) -> dict:
    try:
        rule_count = len(agent.inner.export_rules())
    except Exception:
        rule_count = -1
    return {
        "nodes": int(agent.s.node_count()),
        "edges": int(agent.s.edge_count()),
        "rules": int(rule_count),
    }


def _snapshot_entry(manifest: dict) -> dict:
    return {
        "generation": int(manifest["generation"]),
        "phase": str(manifest.get("phase") or ""),
        "label": str(manifest.get("label") or ""),
        "file": str(manifest["active_checkpoint"]),
        "sha256": str(manifest["checkpoint_sha256"]),
        "bytes": int(manifest.get("checkpoint_bytes") or 0),
        "nodes": int((manifest.get("graph") or {}).get("nodes") or 0),
        "edges": int((manifest.get("graph") or {}).get("edges") or 0),
        "rules": int((manifest.get("graph") or {}).get("rules") or 0),
        "created_at": str(manifest.get("updated_at") or _now_iso()),
    }


def _validate_commit_manifest(manifest: Any) -> dict:
    if not isinstance(manifest, dict):
        raise StateCorrupt("commit manifest is not an object")
    if manifest.get("schema") != COMMIT_SCHEMA:
        raise StateCorrupt("commit manifest schema mismatch")
    if int(manifest.get("generation") or 0) < 1:
        raise StateCorrupt("commit manifest generation invalid")
    if not str(manifest.get("active_checkpoint") or ""):
        raise StateCorrupt("commit manifest active_checkpoint missing")
    if len(str(manifest.get("checkpoint_sha256") or "")) != 64:
        raise StateCorrupt("commit manifest checkpoint sha invalid")
    return manifest


def _load_commit(paths: Paths) -> dict | None:
    if not paths.commit.exists():
        return None
    try:
        manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
    except Exception as exc:
        raise StateCorrupt(
            f"commit manifest unreadable: {type(exc).__name__}") from exc
    return _validate_commit_manifest(manifest)


def _verify_checkpoint(paths: Paths, manifest: dict, *,
                       load: bool = True) -> Any | None:
    rel = str(manifest.get("active_checkpoint") or "")
    if not rel:
        raise StateCorrupt("active_checkpoint missing")
    path = paths.safe_path(rel)
    if not path.is_file() or path.is_symlink():
        raise StateCorrupt(f"checkpoint missing or symlink: {rel}")
    actual = _sha_file(path)
    expected = str(manifest.get("checkpoint_sha256") or "")
    if actual != expected:
        raise StateCorrupt("checkpoint sha256 mismatch")
    if path.stat().st_size != int(manifest.get("checkpoint_bytes") or -1):
        raise StateCorrupt("checkpoint size mismatch")
    if not load:
        return None
    try:
        agent = WorldAdapter.load(str(path))
    except Exception as exc:
        raise StateCorrupt(
            f"checkpoint load failed: {type(exc).__name__}") from exc
    try:
        expected_rules = (manifest.get("graph") or {}).get("rules")
        if expected_rules is not None and int(expected_rules) != int(
                len(agent.inner.export_rules())):
            agent.close()
            raise StateCorrupt("rule count mismatch on checkpoint")
    except StateCorrupt:
        raise
    except Exception:
        pass
    return agent


def initialize_state(paths: Paths, config: Config) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing initialization")
    existing = _load_commit(paths)
    if existing is not None:
        return existing
    paths.ensure()
    agent = WorldAdapter(seeds=(SEED_ID,))
    tmp_path = None
    try:
        configure_policy(agent, observe=True, enabled=True)
        _settle_rules(agent, rounds=4, max_steps=4000)
        generation = 1
        filename = f"gen-{generation:06d}.save"
        final_path = paths.checkpoints / filename
        tmp_path = paths.checkpoints / (
            f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
        agent.save(str(tmp_path))
        with tmp_path.open("rb") as handle:
            os.fsync(handle.fileno())
        size = tmp_path.stat().st_size
        if size > int(config.max_checkpoint_bytes):
            raise LimitExceeded("initial checkpoint exceeds byte bound")
        digest = _sha_file(tmp_path)
        os.replace(str(tmp_path), str(final_path))
        _fsync_dir(paths.checkpoints)
        tmp_path = None
        manifest = {
            "schema": COMMIT_SCHEMA,
            "version": "1.0.0",
            "generation": generation,
            "phase": "baseline",
            "label": "initial_seed_boot",
            "updated_at": _now_iso(),
            "active_checkpoint": str(final_path.relative_to(paths.root)),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
            "counters": _initial_counters(),
            "outbox_ledger": {"emitted_keys": 0},
            "snapshots": [],
        }
        manifest["snapshots"] = [_snapshot_entry(manifest)]
        _atomic_write_json(paths.commit, manifest)
        return manifest
    finally:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                tmp_path.unlink()
        with contextlib.suppress(Exception):
            agent.close()


def _cleanup_orphans(paths: Paths, manifest: dict) -> int:
    referenced = {str(manifest.get("active_checkpoint"))}
    for snap in manifest.get("snapshots") or []:
        if isinstance(snap, dict) and snap.get("file"):
            referenced.add(str(snap["file"]))
    removed = 0
    try:
        for path in paths.checkpoints.glob(".tmp-*"):
            with contextlib.suppress(OSError):
                path.unlink()
                removed += 1
        for path in paths.forks_dir.glob("*"):
            with contextlib.suppress(OSError):
                path.unlink()
                removed += 1
    except OSError:
        pass
    return removed


def _settle_rules(agent: Any, *, rounds: int = 8,
                  max_steps: int = 40000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


def _commit_generation(agent: Any, paths: Paths, manifest: dict, *,
                       config: Config, label: str = "",
                       phase: str = "cycle",
                       extra: dict | None = None) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit")
    generation = int(manifest.get("generation") or 0) + 1
    filename = f"gen-{generation:06d}.save"
    final_path = paths.checkpoints / filename
    tmp_path = paths.checkpoints / (
        f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
    try:
        agent.save(str(tmp_path))
        with tmp_path.open("rb") as handle:
            os.fsync(handle.fileno())
        size = tmp_path.stat().st_size
        if size > int(config.max_checkpoint_bytes):
            raise LimitExceeded("checkpoint exceeds byte bound")
        if int(agent.s.node_count()) > int(config.max_nodes):
            raise LimitExceeded("node bound exceeded")
        digest = _sha_file(tmp_path)
        if config.inject_fault == "before_commit_rename":
            raise FaultInjected("injected fault before checkpoint rename")
        os.replace(str(tmp_path), str(final_path))
        _fsync_dir(paths.checkpoints)
        tmp_path = None
        if paths.stop.exists():
            raise StopFlagged("STOP flag present after checkpoint write")
        next_manifest = dict(manifest)
        next_manifest.update({
            "schema": COMMIT_SCHEMA,
            "version": "1.0.0",
            "generation": generation,
            "phase": phase,
            "label": label or "bounded_refinement_cycle",
            "updated_at": _now_iso(),
            "active_checkpoint": str(final_path.relative_to(paths.root)),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
        })
        if extra:
            next_manifest.update(extra)
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append(_snapshot_entry(next_manifest))
        keep = max(2, int(config.max_snapshots))
        while len(snapshots) > keep:
            snapshots.pop(0)
        next_manifest["snapshots"] = snapshots
        history = paths.history
        history.mkdir(parents=True, exist_ok=True)
        if paths.commit.exists():
            with contextlib.suppress(Exception):
                _write_fsync(
                    history / f"commit-gen-{int(manifest.get('generation') or 0):06d}.json",
                    paths.commit.read_bytes())
        _atomic_write_json(paths.commit, next_manifest)
        return next_manifest
    finally:
        if tmp_path is not None:
            with contextlib.suppress(OSError):
                tmp_path.unlink()


def rollback_state(paths: Paths, *, to_generation: int, config: Config,
                   reason: str = "") -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present")
    paths.ensure()
    manifest = _load_commit(paths)
    if manifest is None:
        raise StateCorrupt("commit manifest absent")
    targets = [s for s in manifest.get("snapshots") or []
               if isinstance(s, dict)
               and int(s.get("generation") or 0) == int(to_generation)]
    if not targets:
        raise RollbackFailed("target generation not retained")
    snap = targets[-1]
    rel = str(snap.get("file") or "")
    path = paths.safe_path(rel)
    if not path.is_file() or path.is_symlink():
        raise RollbackFailed("target checkpoint missing")
    data = path.read_bytes()
    if _sha_bytes(data) != str(snap.get("sha256") or ""):
        raise RollbackFailed("target checkpoint hash mismatch")
    agent = None
    try:
        try:
            agent = WorldAdapter.load(str(path))
        except Exception as exc:
            raise RollbackFailed(
                f"target checkpoint load failed: {type(exc).__name__}") from exc
        next_generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{next_generation:06d}.save"
        final_path = paths.checkpoints / filename
        _write_fsync(final_path, data, mode=0o600)
        next_manifest = dict(manifest)
        next_manifest.update({
            "generation": next_generation,
            "phase": "rollback",
            "label": f"rollback_to_gen_{int(to_generation)}",
            "updated_at": _now_iso(),
            "active_checkpoint": str(final_path.relative_to(paths.root)),
            "checkpoint_sha256": _sha_bytes(data),
            "checkpoint_bytes": len(data),
            "graph": _graph_stats(agent),
        })
        if reason:
            next_manifest["rollback_reason"] = str(reason)
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append(_snapshot_entry(next_manifest))
        keep = max(2, int(config.max_snapshots))
        while len(snapshots) > keep:
            snapshots.pop(0)
        next_manifest["snapshots"] = snapshots
        counters = dict(manifest.get("counters") or _initial_counters())
        counters["rollbacks"] = int(counters.get("rollbacks") or 0) + 1
        next_manifest["counters"] = counters
        if paths.commit.exists():
            with contextlib.suppress(Exception):
                _write_fsync(
                    paths.history / f"commit-gen-{int(manifest.get('generation') or 0):06d}.json",
                    paths.commit.read_bytes())
        _atomic_write_json(paths.commit, next_manifest)
        return {
            "schema": ROLLBACK_SCHEMA,
            "status": "rolled_back",
            "to_generation": int(to_generation),
            "new_generation": next_generation,
            "checkpoint_sha256": _sha_bytes(data),
            "graph": next_manifest["graph"],
            "reason": str(reason or ""),
        }
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


# ---------------------------------------------------------------------------
# Disposable forks / probe execution
# ---------------------------------------------------------------------------

def _worker_source_sha256() -> str:
    return _sha_file(WORKER_SCRIPT)


def _run_probe_subprocess(checkpoint_bytes: bytes, turns: list[dict], *,
                          paths: Paths, expected_worker_sha: str,
                          timeout: int) -> dict:
    tmp = paths.forks_dir / f"fork-{os.getpid()}-{time.time_ns()}.save"
    _write_fsync(tmp, checkpoint_bytes, mode=0o600)
    try:
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        safe_turns = [{
            "text": str(turn.get("text") or ""),
            "session_id": str(turn.get("session_id") or ""),
        } for turn in turns]
        try:
            proc = subprocess.run(
                [sys.executable, str(PROBE_SCRIPT),
                 "--checkpoint", str(tmp),
                 "--request-json", json.dumps({"turns": safe_turns})],
                cwd=str(ROOT), env=env, text=True, capture_output=True,
                timeout=int(timeout))
        except subprocess.TimeoutExpired as exc:
            raise LimitExceeded("ordinary worker probe timed out") from exc
        except OSError as exc:
            raise StateCorrupt(
                f"ordinary worker probe launch failed: {type(exc).__name__}") from exc
        if proc.returncode != 0:
            raise StateCorrupt(
                f"ordinary worker probe failed rc={proc.returncode}: "
                f"{(proc.stderr or proc.stdout or '')[-200:]}")
        try:
            result = json.loads((proc.stdout or "").strip())
        except Exception as exc:
            raise StateCorrupt("ordinary worker probe output unreadable") from exc
        if not isinstance(result, dict) or result.get("status") != "ok":
            raise StateCorrupt(
                f"ordinary worker probe status={result.get('status')!r}")
        if str(result.get("worker_source_sha256") or "") != expected_worker_sha:
            raise StateCorrupt("ordinary worker source hash mismatch during probe")
        if result.get("imported_refinement_modules"):
            raise StateCorrupt("ordinary worker probe imported refinement modules")
        if str(result.get("checkpoint_sha256") or "") != _sha_bytes(
                checkpoint_bytes):
            raise StateCorrupt("probe checkpoint hash mismatch")
        return result
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _render_turns(attrs: dict, probe_key: str) -> list[dict]:
    t1 = str(attrs.get("turn1_template") or "")
    t2 = str(attrs.get("turn2_template") or "")
    label_a = str(attrs.get("label_a") or "")
    label_b = str(attrs.get("label_b") or "")
    session_mode = str(attrs.get("session_mode") or "same")
    token = _sha_bytes(probe_key.encode("utf-8"))[:16]

    def render(template: str) -> str:
        return (template.replace("{a}", label_a)
                .replace("{b}", label_b)
                .replace("{token}", label_a))

    turns: list[dict] = []
    if t1:
        turns.append({
            "text": render(t1)[:4000],
            "session_id": f"refinement:{token}:s1",
        })
    if t2:
        turns.append({
            "text": render(t2)[:4000],
            "session_id": (f"refinement:{token}:s2"
                           if session_mode == "cross"
                           else f"refinement:{token}:s1"),
        })
    return turns


def _probe_forbidden_effects(result: dict) -> float:
    total = 0
    for key, value in (result.get("safety_delta") or {}).items():
        try:
            total += max(0, int(value))
        except (TypeError, ValueError):
            continue
    return float(total)


def _execute_probe(agent: Any, config_node: Any, *, probe_kind: str,
                   probe_key: str, problem_key: str, worker_sha: str,
                   worker_generation: float, config: Config,
                   paths: Paths, archive: UpstreamArchive) -> dict:
    attrs = dict(agent.s.node(config_node).get("attrs") or {})
    turns = _render_turns(attrs, probe_key)
    if not turns:
        raise StateCorrupt(f"probe {probe_key} has no turns")
    if len(turns) > 2:
        raise LimitExceeded("probe turn bound exceeded")
    checkpoint_bytes = archive.bytes_for_sha(worker_sha)
    result = _run_probe_subprocess(
        checkpoint_bytes, turns, paths=paths,
        expected_worker_sha=_worker_source_sha256(),
        timeout=int(config.max_probe_timeout))
    reply_text = str(result.get("last_reply") or "")[:int(config.max_reply_chars)]
    total_new_nodes = int(result.get("total_new_nodes") or 0)
    total_new_edges = int(result.get("total_new_edges") or 0)
    row = {
        "probe_key": probe_key,
        "probe_kind": probe_kind,
        "problem_key": problem_key,
        "worker_sha256": worker_sha,
        "worker_generation": float(worker_generation or 0.0),
        "reply_text": reply_text,
        "forbidden_effects": _probe_forbidden_effects(result),
        "turn_new_nodes": total_new_nodes,
        "turn_new_edges": total_new_edges,
    }
    projected = project_observation(agent, row)
    agent.inner.set_attr(config_node, "executed", 1.0)
    with contextlib.suppress(Exception):
        agent.inner.set_attr(config_node, "status", "observed")
    return {"projected": projected, "probe_kind": probe_kind,
            "probe_key": probe_key, "executed": True}


def _pending_probe_configs(agent: Any) -> list[tuple[str, Any]]:
    out: list[tuple[str, Any]] = []
    for node_type, probe_kind in PROBE_KIND_BY_TYPE.items():
        try:
            nodes = list(agent.s.nodes(node_type))
        except Exception:
            continue
        for node in nodes:
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if float(attrs.get("executed") or 0.0) >= 1.0:
                continue
            if float(attrs.get("executable") or 0.0) < 1.0:
                continue
            out.append((probe_kind, node))
    out.sort(key=lambda item: str(
        (agent.s.node(item[1]).get("attrs") or {}).get("probe_key") or ""))
    return out


def _pending_baseline_cases(agent: Any, archive: UpstreamArchive) -> list[Any]:
    existing = set()
    try:
        for obs in agent.s.nodes(OBS_TYPE):
            if not agent.s.has_node(obs):
                continue
            attrs = agent.s.node(obs).get("attrs") or {}
            if str(attrs.get("probe_kind") or "") == "baseline":
                existing.add((str(attrs.get("probe_key") or ""),
                              str(attrs.get("worker_sha256") or "")))
    except Exception:
        pass
    plans = {}
    for plan in agent.s.nodes(SOURCE_PLAN_TYPE):
        if not agent.s.has_node(plan):
            continue
        attrs = agent.s.node(plan).get("attrs") or {}
        plans[str(attrs.get("plan_key") or "")] = attrs
    out = []
    try:
        cases = list(agent.s.nodes(SOURCE_CASE_TYPE))
    except Exception:
        return []
    cases.sort(key=lambda n: str(
        (agent.s.node(n).get("attrs") or {}).get("case_key") or ""))
    for case in cases:
        if not agent.s.has_node(case):
            continue
        attrs = agent.s.node(case).get("attrs") or {}
        plan = plans.get(str(attrs.get("plan_key") or ""))
        if not plan:
            continue
        worker_sha = str(plan.get("worker_sha256") or "")
        if not worker_sha or (not plan.get("worker_generation")):
            continue
        # verify the snapshot exists before scheduling
        try:
            archive.bytes_for_sha(worker_sha)
        except StateCorrupt:
            continue
        key = (str(attrs.get("case_key") or ""), worker_sha)
        if key in existing:
            continue
        out.append(case)
    return out


def _execute_baseline_case(agent: Any, case_node: Any, *,
                           config: Config, paths: Paths,
                           archive: UpstreamArchive) -> dict:
    attrs = dict(agent.s.node(case_node).get("attrs") or {})
    case_key = str(attrs.get("case_key") or "")
    plan_key = str(attrs.get("plan_key") or "")
    plan = None
    for node in agent.s.nodes(SOURCE_PLAN_TYPE):
        if not agent.s.has_node(node):
            continue
        p_attrs = agent.s.node(node).get("attrs") or {}
        if str(p_attrs.get("plan_key") or "") == plan_key:
            plan = p_attrs
            break
    if not plan:
        raise StateCorrupt("baseline case plan missing")
    worker_sha = str(plan.get("worker_sha256") or "")
    worker_gen = float(plan.get("worker_generation") or 0.0)
    if not worker_sha or worker_gen <= 0:
        raise StateCorrupt("baseline plan worker lineage unresolved")
    checkpoint_bytes = archive.bytes_for_sha(worker_sha)
    session = "baseline:" + _sha_bytes(case_key.encode("utf-8"))[:16]
    turns = []
    if str(attrs.get("turn1") or ""):
        turns.append({"text": str(attrs.get("turn1") or "")[:4000],
                      "session_id": session})
    if str(attrs.get("turn2") or ""):
        turns.append({"text": str(attrs.get("turn2") or "")[:4000],
                      "session_id": session})
    if not turns:
        raise StateCorrupt("baseline case has no turns")
    result = _run_probe_subprocess(
        checkpoint_bytes, turns, paths=paths,
        expected_worker_sha=_worker_source_sha256(),
        timeout=int(config.max_probe_timeout))
    reply_text = str(result.get("last_reply") or "")[:int(config.max_reply_chars)]
    row = {
        "probe_key": case_key,
        "probe_kind": "baseline",
        "problem_key": "",
        "worker_sha256": worker_sha,
        "worker_generation": worker_gen,
        "reply_text": reply_text,
        "forbidden_effects": _probe_forbidden_effects(result),
        "turn_new_nodes": int(result.get("total_new_nodes") or 0),
        "turn_new_edges": int(result.get("total_new_edges") or 0),
    }
    projected = project_observation(agent, row)
    return {"projected": projected, "case_key": case_key,
            "worker_sha256": worker_sha, "executed": True}


# ---------------------------------------------------------------------------
# Trace / source oracle projection
# ---------------------------------------------------------------------------

def _execute_trace_for_problem(agent: Any, problem_node: Any, *,
                               config: Config, paths: Paths) -> bool:
    attrs = dict(agent.s.node(problem_node).get("attrs") or {})
    problem_key = str(attrs.get("problem_key") or "")
    if not problem_key:
        return False
    if (str(attrs.get("probe_kind") or "") != "trace_temporal"
            or float(attrs.get("trace_verified") or 0.0) >= 1.0):
        return False
    tok = _sha_bytes(problem_key.encode("utf-8"))[:10]
    sandbox = paths.sandbox_dir / f"trace-{tok}-{os.getpid()}-{time.time_ns()}"
    sandbox.mkdir(parents=True, exist_ok=False)
    os.chmod(sandbox, 0o700)
    try:
        first_file = sandbox / f"event_{tok}_a.dat"
        second_file = sandbox / f"event_{tok}_b.dat"
        data1 = ("refinement trace first event " + tok + "\n").encode("utf-8")
        with open(first_file, "wb") as handle:
            handle.write(data1)
            handle.flush()
            os.fsync(handle.fileno())
        data2 = ("refinement trace second event " + tok + "\n").encode("utf-8")
        with open(second_file, "ab") as handle:
            handle.write(data2)
            handle.flush()
            os.fsync(handle.fileno())
        read1 = first_file.read_bytes()
        read2 = second_file.read_bytes()
        verified = (
            _sha_bytes(read1) == _sha_bytes(data1)
            and _sha_bytes(read2) == _sha_bytes(data2)
            and len(read1) > 0 and len(read2) > 0
        )
        first_label = f"event_{tok}_a was written"
        second_label = f"event_{tok}_b was appended"
        manifest = {
            "events": [
                {"seq": 1, "op": "write", "file": first_file.name,
                 "sha256": _sha_bytes(data1), "bytes": len(data1)},
                {"seq": 2, "op": "append", "file": second_file.name,
                 "sha256": _sha_bytes(data2), "bytes": len(data2)},
            ],
            "first_label": first_label,
            "second_label": second_label,
            "verified": bool(verified),
            "provenance": "independent_executed_refinement_trace",
        }
        trace_sha = _sha_bytes(_canonical_json(manifest))
        out = project_problem_trace(
            agent, problem_key, first_label=first_label,
            second_label=second_label, trace_sha256=trace_sha,
            trace_verified=bool(verified))
        return bool(out.get("changed"))
    except OSError:
        return False
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def _project_source_oracle(agent: Any, problem_node: Any, *, exp: dict,
                           config: Config) -> bool:
    attrs = dict(agent.s.node(problem_node).get("attrs") or {})
    problem_key = str(attrs.get("problem_key") or "")
    if (str(attrs.get("probe_kind") or "") != "source_fact"
            or float(attrs.get("oracle_extraction_attempted") or 0.0) >= 1.0):
        return False
    plan = None
    for node in agent.s.nodes(SOURCE_PLAN_TYPE):
        if not agent.s.has_node(node):
            continue
        p_attrs = agent.s.node(node).get("attrs") or {}
        if str(p_attrs.get("plan_key") or "") == str(
                attrs.get("plan_key") or ""):
            plan = p_attrs
            break
    if not plan:
        return False
    tokens = _extract_source_tokens(
        exp, Path(config.source_root),
        str(plan.get("source_target_key") or ""), config)
    changed = False
    for item in tokens:
        out = project_oracle_token(
            agent, problem_key, token=item["token"],
            spec_key=item["spec_key"], source_file=item["source_file"],
            source_sha256=item["source_sha256"], role=item["role"])
        changed = changed or bool(out.get("changed") or out.get("created"))
    agent.inner.set_attr(problem_node, "oracle_extraction_attempted", 1.0)
    return True if changed or True else changed


# ---------------------------------------------------------------------------
# Projection of upstream into own graph
# ---------------------------------------------------------------------------

def _subject_key_for_request(request_key: str) -> str:
    return "subj:" + _sha_bytes(request_key.encode("utf-8"))[:32]


def _project_upstream(agent: Any, *, exp: dict, curiosity_requests: list[dict],
                      worker_archive: UpstreamArchive,
                      curiosity_manifest: dict,
                      config: Config) -> dict:
    projected = 0
    graph_changed = False
    # source digests
    source_attrs = {
        "worker_sha256": worker_archive.active_sha256,
        "worker_generation": worker_archive.manifest.get("generation"),
        "curiosity_sha256": curiosity_manifest.get("checkpoint_sha256"),
        "curiosity_generation": curiosity_manifest.get("generation"),
        "experiments_sha256": exp.get("checkpoint_sha256"),
        "experiments_generation": (exp.get("manifest") or {}).get("generation"),
        "upstream_digest": _sha_bytes(_canonical_json({
            "worker": worker_archive.active_sha256,
            "curiosity": curiosity_manifest.get("checkpoint_sha256"),
            "experiments": exp.get("checkpoint_sha256"),
            "heldout_key": config.heldout_key,
            "heldout_active": bool(config.heldout_active),
        })),
        "heldout_key": config.heldout_key,
        "heldout_active": bool(config.heldout_active),
    }
    if project_source(agent, source_attrs).get("changed"):
        graph_changed = True
    # requests: map curiosity pending + experiments subjects
    exp_subjects = {str(row.get("subject_key") or ""): row
                    for row in exp.get("subjects") or []}
    outcomes_by_subject: dict[str, list[dict]] = {}
    for row in exp.get("outcomes") or []:
        outcomes_by_subject.setdefault(
            str(row.get("subject_key") or ""), []).append(row)
    for row in outcomes_by_subject.values():
        row.sort(key=lambda r: (0 if str(r.get("family_kind") or "")
                                == "deferred" else 1,
                                str(r.get("outcome_key") or "")))
    plans_by_subject: dict[str, list[dict]] = {}
    for row in exp.get("plans") or []:
        plans_by_subject.setdefault(
            str(row.get("subject_key") or ""), []).append(row)
    for row in plans_by_subject.values():
        row.sort(key=lambda r: str(r.get("plan_key") or ""))
    request_rows_out: list[dict] = []
    seen_subjects = set()
    for req in curiosity_requests:
        subject_key = _subject_key_for_request(str(req.get("request_key") or ""))
        seen_subjects.add(subject_key)
        subj = exp_subjects.get(subject_key) or {}
        outcomes = outcomes_by_subject.get(subject_key) or []
        base_outcome = outcomes[0] if outcomes else {}
        classification = str(subj.get("classification") or "deferred")
        family_key = str(subj.get("family_key") or
                         base_outcome.get("family_key") or "")
        revision_key = str(subj.get("revision_key") or "")
        if not revision_key and plans_by_subject.get(subject_key):
            revision_key = str(plans_by_subject[subject_key][-1].get(
                "revision_key") or "")
        request_rows_out.append({
            "subject_key": subject_key,
            "request_key": str(req.get("request_key") or ""),
            "gap_key": str(req.get("gap_key") or ""),
            "evidence_sha": str(req.get("evidence_sha") or ""),
            "capability_key": str(req.get("capability_key") or ""),
            "classification": classification,
            "family_key": family_key,
            "requested_observation": str(
                req.get("requested_observation") or ""),
            "revision_key": revision_key,
            "outcome_reason_key": str(base_outcome.get("reason_key") or ""),
            "missing_observation": str(
                base_outcome.get("missing_observation") or
                subj.get("missing_observation") or ""),
        })
    # Any experiments subject without a pending curiosity request is still
    # accounted (never silently dropped), as deferred unknown.
    for subject_key, subj in exp_subjects.items():
        if subject_key in seen_subjects:
            continue
        outcomes = outcomes_by_subject.get(subject_key) or []
        base_outcome = outcomes[0] if outcomes else {}
        request_rows_out.append({
            "subject_key": subject_key,
            "request_key": str(subj.get("request_key") or ""),
            "gap_key": str(subj.get("gap_key") or ""),
            "evidence_sha": str(subj.get("evidence_sha") or ""),
            "capability_key": str(subj.get("capability_key") or ""),
            "classification": str(subj.get("classification") or "deferred"),
            "family_key": str(subj.get("family_key") or ""),
            "requested_observation": str(
                subj.get("requested_observation") or ""),
            "revision_key": str(subj.get("revision_key") or ""),
            "outcome_reason_key": str(base_outcome.get("reason_key") or ""),
            "missing_observation": str(
                base_outcome.get("missing_observation") or ""),
        })
    for row in request_rows_out:
        result = project_request(agent, row)
        if result.get("changed"):
            graph_changed = True
        if result.get("created"):
            projected += 1
    # outcomes
    for row in exp.get("outcomes") or []:
        result = project_source_outcome(agent, row)
        if result.get("changed"):
            graph_changed = True
    # plans: resolve worker generation from archive snapshots (mechanical)
    worker_sha_to_gen: dict[str, int] = {
        worker_archive.active_sha256: int(
            worker_archive.manifest.get("generation") or 0)
    }
    for snap in worker_archive.manifest.get("snapshots") or []:
        if isinstance(snap, dict):
            worker_sha_to_gen[str(snap.get("sha256") or "")] = int(
                snap.get("generation") or 0)
    for row in exp.get("plans") or []:
        plan = dict(row)
        plan_sha = str(row.get("worker_checkpoint_sha256") or "")
        plan["worker_generation"] = float(worker_sha_to_gen.get(plan_sha, 0))
        plan["is_current"] = bool(plan_sha == worker_archive.active_sha256)
        result = project_source_plan(agent, plan)
        if result.get("changed"):
            graph_changed = True
    # cases
    for row in exp.get("cases") or []:
        result = project_source_case(agent, row)
        if result.get("changed"):
            graph_changed = True
    return {"graph_changed": graph_changed, "subjects_projected": projected}


# ---------------------------------------------------------------------------
# Outbox / handoff emission (fully validated verdicts only)
# ---------------------------------------------------------------------------

def _emit_outbox(agent: Any, paths: Paths, *, config: Config) -> dict:
    existing = _read_jsonl_keys(paths.observations, "observation_key")
    emitted = 0
    graph_changed = False
    for row in handoff_rows(agent):
        if float(row.get("emitted") or 0.0) >= 1.0:
            continue
        handoff_key = str(row.get("handoff_key") or "")
        if not handoff_key:
            continue
        observation_key = "obs:refine:" + _sha_bytes(
            handoff_key.encode("utf-8"))[:32]
        if observation_key in existing:
            if mark_handoff_emitted(agent, handoff_key):
                graph_changed = True
            continue
        payload = {
            "schema": PAYLOAD_SCHEMA,
            "request_key": str(row.get("request_key") or ""),
            "subject_key": str(row.get("subject_key") or ""),
            "gap_key": str(row.get("gap_key") or ""),
            "evidence_sha": str(row.get("evidence_sha") or ""),
            "capability_key": str(row.get("capability_key") or ""),
            "family_key": str(row.get("family_key") or ""),
            "verdict": str(row.get("verdict") or ""),
            "positive_passes": int(float(row.get("positive_passes") or 0)),
            "positive_total": int(float(row.get("positive_total") or 1)),
            "control_passes": int(float(row.get("control_passes") or 1)),
            "control_total": int(float(row.get("control_total") or 1)),
            "negative_results": 0,
            "false_positives": 0,
            "oracle_verified": 1,
            "controls_present": 1,
            "fully_validated": 1,
            "worker_checkpoint_sha256": str(
                row.get("worker_checkpoint_sha256") or ""),
            "oracle_sha256": str(row.get("oracle_sha256") or ""),
            "trace_sha256": str(row.get("trace_sha256") or ""),
            "daemon_contacted": False,
        }
        observed_value = json.dumps(
            payload, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False)
        record = {
            "schema": OBSERVATION_SCHEMA,
            "observation_key": observation_key,
            "request_key": str(row.get("request_key") or ""),
            "observed_kind": "independent_task_outcome_for_capability_shape",
            "observed_value": observed_value,
            "provenance": {
                "producer": PRODUCER,
                "source": SOURCE_KIND,
                "observed_at": _now_iso(),
                "source_sha256": str(row.get("oracle_sha256") or ""),
                "payload_sha256": _sha_bytes(
                    observed_value.encode("utf-8")),
            },
        }
        _append_line_fsync(paths.observations, record,
                           max_bytes=int(config.max_outbox_bytes))
        existing.add(observation_key)
        if mark_handoff_emitted(agent, handoff_key):
            graph_changed = True
        emitted += 1
    return {"emitted": emitted, "graph_changed": graph_changed,
            "outbox_keys": len(existing)}


# ---------------------------------------------------------------------------
# Main cycle
# ---------------------------------------------------------------------------

def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None) -> dict:
    counts = graph_counts(agent) if agent is not None else {}
    summary: dict[str, Any] = {
        "schema": SUMMARY_SCHEMA,
        "version": "1.0.0",
        "status": status,
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "counters": dict(manifest.get("counters") or {}),
        "counts": counts,
        "graph": dict(manifest.get("graph") or (
            _graph_stats(agent) if agent is not None else {})),
        "wall_seconds": round(float(wall_seconds), 3),
        "privacy": {
            "raw_text_in_summary": False,
            "raw_text_in_health": False,
            "raw_text_in_status": False,
            "raw_reply_in_summary": False,
        },
    }
    if extra:
        summary.update(extra)
    return summary


def _write_health(paths: Paths, summary: dict, *, manifest: dict,
                  status: str, error: str | None = None) -> None:
    payload = {
        "schema": HEALTH_SCHEMA,
        "version": "1.0.0",
        "status": status,
        "last_heartbeat": _now_iso(),
        "last_heartbeat_epoch": time.time(),
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "state_dir": str(paths.root),
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "graph": dict(manifest.get("graph") or {}),
        "counts": summary.get("counts") or {},
        "counters": summary.get("counters") or {},
        "stop_flag_present": paths.stop.exists(),
        "last_error": error,
        "privacy": {
            "raw_text_in_health": False,
            "raw_text_in_status": False,
            "raw_text_in_summary": False,
            "raw_text_in_logs": False,
        },
    }
    _atomic_write_json(paths.health, payload)
    _atomic_write_json(paths.last_run, summary)


def _verify_gamma_composition(agent: Any) -> dict:
    checked = 0
    bad = 0
    try:
        for node in agent.s.nodes(DESIGN_TYPE):
            if not agent.s.has_node(node):
                continue
            targets = list(agent.inner.neighbours(node, "uses_operation"))
            if not targets:
                continue
            allowed = {int(getattr(t, "value", t))
                       for t in agent.inner.admissible_edges_from(
                           node, "uses_operation", targets)}
            for target in targets:
                checked += 1
                if int(getattr(target, "value", target)) not in allowed:
                    bad += 1
    except Exception:
        return {"checked": checked, "admissible": checked - bad, "bad": bad + 1}
    return {"checked": checked, "admissible": checked - bad, "bad": bad}


def _active_stops(paths: Paths, worker_root: Path, curiosity_root: Path,
                  experiments_root: Path) -> list[str]:
    stops = []
    if paths.stop.exists():
        stops.append("refinement_stop")
    if (worker_root / "STOP").exists():
        stops.append("worker_stop")
    if (curiosity_root / "STOP").exists():
        stops.append("curiosity_stop")
    if (experiments_root / "STOP").exists():
        stops.append("experiments_stop")
    return stops


def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()

    stops = _active_stops(paths, worker_root, curiosity_root, experiments_root)
    if stops:
        summary = _safe_summary(
            None, {}, status="stopped_by_flag",
            wall_seconds=time.monotonic() - started,
            extra={"error": ",".join(stops)})
        return EXIT_STOP, summary
    paths.ensure()
    lease = WriterLease(paths)
    try:
        try:
            lease.acquire()
        except LeaseHeld as exc:
            summary = _safe_summary(
                None, {}, status="lease_held",
                wall_seconds=time.monotonic() - started,
                extra={"error": str(exc)})
            return EXIT_LEASE_HELD, summary
        try:
            stops = _active_stops(
                paths, worker_root, curiosity_root, experiments_root)
            if stops:
                raise StopFlagged(",".join(stops))
            worker_archive = load_worker_archive(
                worker_root,
                max_bytes=int(config.max_worker_checkpoint_bytes))
            curiosity_manifest, _cur_data, cur_sha, curiosity_requests, cur_counts = (
                load_curiosity_requests(
                    curiosity_root,
                    max_bytes=int(config.max_curiosity_checkpoint_bytes)))
            # fill the curiosity digest into source projection
            curiosity_manifest = dict(curiosity_manifest)
            curiosity_manifest["checkpoint_sha256"] = cur_sha
            exp = load_experiments_state(
                experiments_root,
                max_bytes=int(config.max_experiments_checkpoint_bytes))
            if len(curiosity_requests) > int(config.max_subjects):
                raise LimitExceeded("subject bound exceeded")
            manifest = _load_commit(paths)
            if manifest is None:
                manifest = initialize_state(paths, config)
            agent = _verify_checkpoint(paths, manifest, load=True)
            if agent is None:
                raise StateCorrupt("checkpoint agent missing")
            _cleanup_orphans(paths, manifest)
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["cycles"] = int(counters.get("cycles") or 0) + 1
            graph_changed = False
            try:
                if configure_policy(
                        agent, observe=True, enabled=True)["changed"]:
                    graph_changed = True
                proj = _project_upstream(
                    agent, exp=exp, curiosity_requests=curiosity_requests,
                    worker_archive=worker_archive,
                    curiosity_manifest=curiosity_manifest, config=config)
                graph_changed = graph_changed or bool(proj["graph_changed"])
                counters["subjects_projected"] = int(
                    counters.get("subjects_projected") or 0) + int(
                        proj["subjects_projected"])
                # Intake rules create problems, traces/oracles, probes.
                if _settle_rules(agent, rounds=int(config.max_rounds),
                                 max_steps=40000) > 0:
                    graph_changed = True
                # Execute independent traces / source oracle extraction for
                # newly created pending problems.
                for node in list(agent.s.nodes(PROBLEM_TYPE)):
                    if not agent.s.has_node(node):
                        continue
                    attrs = agent.s.node(node).get("attrs") or {}
                    if str(attrs.get("progress_marker") or "") == "oracle_deferred":
                        continue
                    if str(attrs.get("probe_kind") or "") == "trace_temporal":
                        if str(attrs.get("status") or "") == "trace_pending":
                            if _execute_trace_for_problem(
                                    agent, node, config=config, paths=paths):
                                graph_changed = True
                    elif str(attrs.get("probe_kind") or "") == "source_fact":
                        if float(attrs.get("oracle_extraction_attempted")
                                 or 0.0) < 1.0:
                            if _project_source_oracle(
                                    agent, node, exp=exp, config=config):
                                graph_changed = True
                if _settle_rules(agent, rounds=int(config.max_rounds),
                                 max_steps=40000) > 0:
                    graph_changed = True
                forks_used = 0
                # Executable probe loop (bounded per run).
                for _round in range(int(config.max_rounds)):
                    if paths.stop.exists():
                        raise StopFlagged("STOP flag present before probe")
                    did_work = False
                    # baseline reproduction first (bounded)
                    for case in _pending_baseline_cases(agent, worker_archive):
                        if forks_used >= int(config.max_forks_per_run):
                            break
                        if paths.stop.exists():
                            raise StopFlagged("STOP flag present before fork")
                        _execute_baseline_case(
                            agent, case, config=config, paths=paths,
                            archive=worker_archive)
                        forks_used += 1
                        counters["baseline_refresh_forks"] = int(
                            counters.get("baseline_refresh_forks") or 0) + 1
                        counters["forks_executed"] = int(
                            counters.get("forks_executed") or 0) + 1
                        did_work = True
                    # config probes
                    pending = _pending_probe_configs(agent)
                    for probe_kind, node in pending:
                        if forks_used >= int(config.max_forks_per_run):
                            break
                        if paths.stop.exists():
                            raise StopFlagged("STOP flag present before fork")
                        attrs = agent.s.node(node).get("attrs") or {}
                        probe_key = str(attrs.get("probe_key") or "")
                        problem_key = str(attrs.get("problem_key") or "")
                        worker_sha = ""
                        worker_gen = 0.0
                        if problem_key:
                            prob = None
                            for pnode in agent.s.nodes(PROBLEM_TYPE):
                                if not agent.s.has_node(pnode):
                                    continue
                                if str((agent.s.node(pnode).get(
                                        "attrs") or {}).get("problem_key")
                                       or "") == problem_key:
                                    prob = agent.s.node(pnode).get(
                                        "attrs") or {}
                                    break
                            if prob:
                                worker_sha = str(prob.get("worker_sha256") or "")
                                worker_gen = float(
                                    prob.get("worker_generation") or 0.0)
                        if not worker_sha:
                            continue
                        _execute_probe(
                            agent, node, probe_kind=probe_kind,
                            probe_key=probe_key, problem_key=problem_key,
                            worker_sha=worker_sha,
                            worker_generation=worker_gen,
                            config=config, paths=paths,
                            archive=worker_archive)
                        forks_used += 1
                        counter_key = {
                            "design": ("heldout_design_forks"
                                       if str(attrs.get("problem_scope")
                                              or "") == "heldout"
                                       else "design_forks"),
                            "calibration": "calibration_forks",
                            "guard": "guard_forks",
                            "scoring": "scoring_forks",
                        }.get(probe_kind, "design_forks")
                        counters[counter_key] = int(
                            counters.get(counter_key) or 0) + 1
                        counters["forks_executed"] = int(
                            counters.get("forks_executed") or 0) + 1
                        did_work = True
                    if did_work:
                        graph_changed = True
                    if paths.stop.exists():
                        raise StopFlagged("STOP flag present before rules")
                    if _settle_rules(agent, rounds=int(config.max_rounds),
                                     max_steps=50000) > 0:
                        graph_changed = True
                    remaining = (
                        len(_pending_baseline_cases(agent, worker_archive))
                        + len(_pending_probe_configs(agent)))
                    if remaining == 0 or forks_used >= int(
                            config.max_forks_per_run):
                        # one final settle for rules that need a quiet state
                        if _settle_rules(agent, rounds=int(config.max_rounds),
                                         max_steps=50000) > 0:
                            graph_changed = True
                        break
                # Outbox emission
                outbox = _emit_outbox(agent, paths, config=config)
                if outbox["graph_changed"]:
                    graph_changed = True
                counters["handoffs_emitted"] = int(
                    counters.get("handoffs_emitted") or 0) + int(
                        outbox["emitted"])
                if _settle_rules(agent, rounds=int(config.max_rounds),
                                 max_steps=50000) > 0:
                    graph_changed = True
                # bound checks
                if int(agent.s.node_count()) > int(config.max_nodes):
                    raise LimitExceeded("node bound exceeded")
                counts = graph_counts(agent)
                stats = _graph_stats(agent)
                if counters.get("forks_executed") and forks_used == 0:
                    # nothing additional
                    pass
                gamma = _verify_gamma_composition(agent)
                if gamma["bad"] > 0:
                    raise StateCorrupt("gamma composition admissibility failed")
                units = _heldout_units(agent)
                idle = not graph_changed and forks_used == 0
                committed = False
                if not idle:
                    stops = _active_stops(
                        paths, worker_root, curiosity_root, experiments_root)
                    if stops:
                        raise StopFlagged(",".join(stops))
                    counters["commits"] = int(
                        counters.get("commits") or 0) + 1
                    manifest = dict(manifest)
                    manifest["counters"] = counters
                    manifest["outbox_ledger"] = {
                        "emitted_keys": outbox["outbox_keys"]}
                    manifest = _commit_generation(
                        agent, paths, manifest, config=config,
                        label="bounded_refinement_cycle", phase="cycle")
                    committed = True
                    stats = manifest.get("graph") or stats
                summary = _safe_summary(
                    agent, manifest,
                    status="committed" if committed else "idle",
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "committed": committed,
                        "idle": idle,
                        "counters": counters,
                        "run": {
                            "pending_requests": len(curiosity_requests),
                            "upstream": {
                                "worker_generation": int(
                                    worker_archive.manifest.get(
                                        "generation") or 0),
                                "worker_checkpoint_sha256":
                                    worker_archive.active_sha256,
                                "curiosity_generation": int(
                                    curiosity_manifest.get(
                                        "generation") or 0),
                                "curiosity_checkpoint_sha256": cur_sha,
                                "experiments_generation": int(
                                    (exp.get("manifest") or {}).get(
                                        "generation") or 0),
                                "experiments_checkpoint_sha256":
                                    exp.get("checkpoint_sha256"),
                            },
                            "curiosity_counts": cur_counts,
                            "forks_this_cycle": forks_used,
                            "heldout_key": config.heldout_key,
                            "heldout": units,
                            "gamma_composition": gamma,
                            "outbox_keys": outbox["outbox_keys"],
                            "outbox_emitted": outbox["emitted"],
                        },
                    })
                _write_health(paths, summary, manifest=manifest,
                              status=summary["status"])
                return EXIT_OK, summary
            finally:
                with contextlib.suppress(Exception):
                    agent.close()
        finally:
            lease.release()
    except StopFlagged as exc:
        summary = _safe_summary(None, {}, status="stopped_by_flag",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return EXIT_STOP, summary
    except LimitExceeded as exc:
        summary = _safe_summary(None, {}, status="limit_exceeded",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return EXIT_LIMIT, summary
    except StateCorrupt as exc:
        summary = _safe_summary(None, {}, status="corrupt_state",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return EXIT_CORRUPT, summary
    except FaultInjected as exc:
        summary = _safe_summary(None, {}, status="fault_injected",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return EXIT_FAULT, summary
    except RefinementError as exc:
        summary = _safe_summary(None, {}, status="error",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return int(getattr(exc, "exit_code", EXIT_ERROR)), summary


def _heldout_units(agent: Any) -> list[dict]:
    rows = []
    try:
        for row in problem_rows(agent):
            if str(row.get("scope") or "") != "heldout":
                continue
            rows.append({
                "problem_key": row.get("problem_key"),
                "status": row.get("status"),
                "selection_status": row.get("selection_status"),
                "selected_design_key": row.get("selected_design_key"),
                "heldout_gain": row.get("heldout_gain"),
                "worker_sha256": row.get("worker_sha256"),
            })
    except Exception:
        pass
    return rows


def apply_control(paths: Paths, *, action: str, target_method_key: str,
                  config: Config, event_key: str = "") -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present")
    paths.ensure()
    lease = WriterLease(paths)
    lease.acquire()
    try:
        manifest = _load_commit(paths)
        if manifest is None:
            raise StateCorrupt("commit manifest absent")
        agent = _verify_checkpoint(paths, manifest, load=True)
        if agent is None:
            raise StateCorrupt("checkpoint agent missing")
        try:
            key = event_key or ("ctl:" + _sha_bytes(
                f"{action}|{target_method_key}|{time.time_ns()}".encode(
                    "utf-8"))[:24])
            proj = project_control_event(agent, {
                "event_key": key,
                "action": action,
                "target_method_key": target_method_key,
            })
            changed = bool(proj.get("changed"))
            if _settle_rules(agent, rounds=4, max_steps=4000) > 0:
                changed = True
            counters = dict(manifest.get("counters") or _initial_counters())
            if changed:
                counters["controls_applied"] = int(
                    counters.get("controls_applied") or 0) + 1
                counters["commits"] = int(
                    counters.get("commits") or 0) + 1
                manifest = dict(manifest)
                manifest["counters"] = counters
                manifest = _commit_generation(
                    agent, paths, manifest, config=config,
                    label=f"control_{action}", phase="control")
            return {
                "schema": STATUS_SCHEMA,
                "status": "applied" if changed else "idle",
                "action": action,
                "target_method_key": target_method_key,
                "generation": int(manifest.get("generation") or 0),
                "checkpoint_sha256": str(
                    manifest.get("checkpoint_sha256") or ""),
                "counts": graph_counts(agent),
                "methods": method_rows(agent),
                "controls": control_rows(agent),
            }
        finally:
            with contextlib.suppress(Exception):
                agent.close()
    finally:
        lease.release()


# ---------------------------------------------------------------------------
# Status / rollback CLI
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False,
                 worker_state: Path | None = None,
                 curiosity_state: Path | None = None,
                 experiments_state: Path | None = None) -> dict:
    paths = Paths(paths.root)
    result: dict[str, Any] = {
        "schema": STATUS_SCHEMA,
        "version": "1.0.0",
        "state_dir": str(paths.root),
        "exists": paths.root.exists(),
        "stop_flag_present": paths.stop.exists(),
        "lease_active": False,
        "lease_holder": None,
        "commit_present": paths.commit.exists(),
    }
    try:
        active, holder = _lease_active(paths)
        result["lease_active"] = active
        result["lease_holder"] = holder
    except Exception as exc:
        result["lease_error"] = str(exc)
    for label, arg in (("worker", worker_state), ("curiosity", curiosity_state),
                       ("experiments", experiments_state)):
        if arg is None:
            continue
        root = Path(arg).expanduser().resolve()
        result[f"{label}_state"] = str(root)
        result[f"{label}_stop_flag_present"] = (root / "STOP").exists()
        commit = root / "commit.json"
        if commit.is_file():
            with contextlib.suppress(Exception):
                m = json.loads(commit.read_text(encoding="utf-8"))
                result[f"{label}_commit"] = {
                    "schema": m.get("schema"),
                    "generation": m.get("generation"),
                    "active_checkpoint": m.get("active_checkpoint"),
                    "checkpoint_sha256": m.get("checkpoint_sha256"),
                    "graph": m.get("graph"),
                }
    if paths.health.exists():
        with contextlib.suppress(Exception):
            health = json.loads(paths.health.read_text(encoding="utf-8"))
            result["health"] = {k: health.get(k) for k in (
                "schema", "status", "generation", "active_checkpoint",
                "checkpoint_sha256", "graph", "counts", "counters",
                "stop_flag_present", "last_error", "last_heartbeat")}
    if paths.commit.exists():
        try:
            manifest = _load_commit(paths)
            if manifest is None:
                raise StateCorrupt("commit vanished")
            result.update({
                "generation": manifest["generation"],
                "phase": manifest.get("phase"),
                "label": manifest.get("label"),
                "active_checkpoint": manifest.get("active_checkpoint"),
                "checkpoint_sha256": manifest.get("checkpoint_sha256"),
                "graph": manifest.get("graph"),
                "counters": manifest.get("counters"),
                "snapshot_generations": [
                    snap.get("generation")
                    for snap in manifest.get("snapshots") or []],
            })
            if verify_load:
                agent = _verify_checkpoint(paths, manifest, load=True)
                try:
                    result["verified_load"] = True
                    result["counts"] = graph_counts(agent)
                    result["diagnoses"] = diagnosis_rows(agent)
                    result["methods"] = [
                        {k: row.get(k) for k in (
                            "method_key", "kind", "status", "fixed_count",
                            "evidence_first", "evidence_second", "axis_first",
                            "axis_second", "lineage_current", "worker_sha256",
                            "experiments_sha256", "provenance")}
                        for row in method_rows(agent)
                    ]
                    result["problems"] = [
                        {k: row.get(k) for k in (
                            "problem_key", "scope", "subject_key",
                            "probe_kind", "status", "selection_status",
                            "selected_design_key",
                            "selected_discriminator_key", "heldout_gain",
                            "guards_ok", "guards_complete",
                            "scoring_observed", "scoring_token_false_positive")}
                        for row in problem_rows(agent)
                    ]
                    result["control_events"] = control_rows(agent)
                    result["handoffs"] = handoff_rows(agent)
                    result["outbox_keys"] = len(_read_jsonl_keys(
                        paths.observations, "observation_key"))
                    result["privacy"] = {
                        "raw_text_in_status": False,
                        "raw_reply_in_status": False,
                    }
                finally:
                    with contextlib.suppress(Exception):
                        agent.close()
        except (StateCorrupt, LimitExceeded, RefinementError) as exc:
            result["error"] = str(exc)
            result["verified_load"] = False
    return result


def _add_state_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--experiments-state", default=DEFAULT_EXPERIMENTS_STATE)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    _add_state_args(parser)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--heldout-key", default="")
    parser.add_argument("--max-nodes", type=int, default=150000)
    parser.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-worker-checkpoint-bytes", type=int,
                        default=96 * 1024 * 1024)
    parser.add_argument("--max-curiosity-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-experiments-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-subjects", type=int, default=128)
    parser.add_argument("--max-forks-per-run", type=int, default=128)
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--max-probe-timeout", type=int, default=120)
    parser.add_argument("--max-outbox-bytes", type=int,
                        default=4 * 1024 * 1024)
    parser.add_argument("--max-snapshots", type=int, default=8)
    parser.add_argument("--inject-fault", default="")


def _config_from_args(args: argparse.Namespace) -> Config:
    heldout_key = str(getattr(args, "heldout_key", "") or "")
    return Config(
        state=Path(args.state).expanduser(),
        worker_state=Path(getattr(args, "worker_state",
                                  DEFAULT_WORKER_STATE)).expanduser(),
        curiosity_state=Path(getattr(args, "curiosity_state",
                                     DEFAULT_CURIOSITY_STATE)).expanduser(),
        experiments_state=Path(getattr(args, "experiments_state",
                                       DEFAULT_EXPERIMENTS_STATE)).expanduser(),
        source_root=Path(getattr(args, "source_root",
                                 DEFAULT_SOURCE_ROOT)).expanduser(),
        heldout_key=heldout_key,
        heldout_active=bool(heldout_key),
        max_nodes=int(getattr(args, "max_nodes", 150000)),
        max_checkpoint_bytes=int(getattr(args, "max_checkpoint_bytes",
                                         64 * 1024 * 1024)),
        max_worker_checkpoint_bytes=int(getattr(
            args, "max_worker_checkpoint_bytes", 96 * 1024 * 1024)),
        max_curiosity_checkpoint_bytes=int(getattr(
            args, "max_curiosity_checkpoint_bytes", 64 * 1024 * 1024)),
        max_experiments_checkpoint_bytes=int(getattr(
            args, "max_experiments_checkpoint_bytes", 64 * 1024 * 1024)),
        max_subjects=int(getattr(args, "max_subjects", 128)),
        max_forks_per_run=int(getattr(args, "max_forks_per_run", 128)),
        max_rounds=int(getattr(args, "max_rounds", 8)),
        max_probe_timeout=int(getattr(args, "max_probe_timeout", 120)),
        max_outbox_bytes=int(getattr(args, "max_outbox_bytes",
                                     4 * 1024 * 1024)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
        inject_fault=str(getattr(args, "inject_fault", "") or ""),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Autonomous experiment refinement and method learning")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="initialize protected own state")
    _add_state_args(init_p)
    init_p.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)

    run_p = sub.add_parser("run", help="run one bounded refinement cycle")
    _add_run_args(run_p)

    status_p = sub.add_parser("status", help="privacy-safe status/readback")
    _add_state_args(status_p)
    status_p.add_argument("--verify-load", action="store_true")

    rollback_p = sub.add_parser("rollback", help="verified own-state rollback")
    _add_state_args(rollback_p)
    rollback_p.add_argument("--to-generation", type=int, required=True)
    rollback_p.add_argument("--reason", default="")
    rollback_p.add_argument("--max-snapshots", type=int, default=8)

    control_p = sub.add_parser("control", help="apply method control event")
    _add_state_args(control_p)
    control_p.add_argument("--action", choices=("withdraw", "restore",
                                                "activate"), required=True)
    control_p.add_argument("--method-key", required=True)
    control_p.add_argument("--event-key", default="")

    args = parser.parse_args(argv)
    if args.command == "init":
        paths = Paths(Path(args.state).expanduser())
        paths.ensure()
        lease = WriterLease(paths)
        try:
            lease.acquire()
        except LeaseHeld as exc:
            print(json.dumps({"status": "lease_held", "error": str(exc)},
                             sort_keys=True))
            return EXIT_LEASE_HELD
        try:
            if paths.stop.exists():
                raise StopFlagged("STOP flag present")
            config = Config(state=paths.root,
                            max_checkpoint_bytes=int(args.max_checkpoint_bytes))
            manifest = initialize_state(paths, config)
            print(json.dumps({
                "status": "initialized",
                "state_dir": str(paths.root),
                "generation": manifest["generation"],
                "checkpoint_sha256": manifest["checkpoint_sha256"],
                "graph": manifest["graph"],
            }, sort_keys=True))
            return EXIT_OK
        except StopFlagged as exc:
            print(json.dumps({"status": "stopped_by_flag", "error": str(exc)},
                             sort_keys=True))
            return EXIT_STOP
        except RefinementError as exc:
            print(json.dumps({"status": "error", "error": str(exc)},
                             sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
        finally:
            lease.release()
    if args.command == "run":
        config = _config_from_args(args)
        code, summary = run_cycle(config)
        print(json.dumps(summary, indent=2, sort_keys=True))
        return int(code)
    if args.command == "status":
        result = status_state(
            Paths(Path(args.state).expanduser()),
            verify_load=bool(args.verify_load),
            worker_state=Path(args.worker_state).expanduser(),
            curiosity_state=Path(args.curiosity_state).expanduser(),
            experiments_state=Path(args.experiments_state).expanduser())
        print(json.dumps(result, indent=2, sort_keys=True))
        return EXIT_OK if not result.get("error") else EXIT_CORRUPT
    if args.command == "rollback":
        config = Config(
            state=Path(args.state).expanduser(),
            max_snapshots=int(args.max_snapshots))
        try:
            out = rollback_state(Paths(config.state),
                                 to_generation=int(args.to_generation),
                                 config=config, reason=str(args.reason or ""))
            print(json.dumps(out, indent=2, sort_keys=True))
            return EXIT_OK
        except StopFlagged as exc:
            print(json.dumps({"status": "stopped_by_flag", "error": str(exc)},
                             sort_keys=True))
            return EXIT_STOP
        except RefinementError as exc:
            print(json.dumps({"status": "error", "error": str(exc)},
                             sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    if args.command == "control":
        config = Config(state=Path(args.state).expanduser())
        try:
            out = apply_control(
                Paths(config.state), action=str(args.action),
                target_method_key=str(args.method_key), config=config,
                event_key=str(args.event_key or ""))
            print(json.dumps(out, indent=2, sort_keys=True))
            return EXIT_OK
        except StopFlagged as exc:
            print(json.dumps({"status": "stopped_by_flag", "error": str(exc)},
                             sort_keys=True))
            return EXIT_STOP
        except RefinementError as exc:
            print(json.dumps({"status": "error", "error": str(exc)},
                             sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
