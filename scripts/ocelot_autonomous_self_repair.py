#!/usr/bin/env python3
"""Standalone autonomous self-repair service for Ocelot.

Owns ONLY its own protected state directory
(``~/.local/state/ocelot-autonomous-self-repair`` by default, mode 0700).
It reads the curiosity investigator's state and the independent worker's
state READ-ONLY, verifies checkpoint hashes, and copies the worker checkpoint
into disposable forks inside its own state for:

  1. reproducing the first causal failure of a retained diagnosis;
  2. executing independent local event traces and contrast probes;
  3. running frozen independent validation cases on parent / derived /
     competing candidate arms;
  4. persisting an adopted executable repair graph (rule + derived mapping
     nodes) in an isolated candidate checkpoint with reload proof.

All decisions (diagnosis selection, reproduction judgement, contrast
derivation, AntiUnify mapping derivation, competing proposal construction,
scoring, adoption/rejection/withdrawal/restoration and dedup) are Rust graph
rules and graph data in ``seeds/autonomous_self_repair.json``.  This module
only mechanically projects observed facts, materializes graph-authored data
into disposable forks/candidate checkpoints, and writes atomic durable state.

Explicit operator subcommands (never automatic) can apply the adopted repair
to an independent-worker state copy/base with fresh-base checks, or roll it
back preserving new evidence.  Nothing here writes the main conversation
daemon, Qwen/teacher state, or the live worker unless the operator explicitly
runs the guarded ``apply-worker`` / ``worker-control`` command on that state.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import shutil
import signal
import socket
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains import autonomous_self_repair as asr  # noqa: E402
from domains.local_lesson_learning import bounded_turn  # noqa: E402
import scripts.ocelot_independent_worker as worker_mod  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_self_repair"
SEEDS = (SEED_ID,)

COMMIT_SCHEMA = "ocelot.autonomous_self_repair_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_self_repair_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_self_repair_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_self_repair_run.v1"
STATUS_SCHEMA = "ocelot.autonomous_self_repair_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_self_repair_rollback.v1"
CANDIDATE_SCHEMA = "ocelot.self_repair_candidate.v1"
APPLIED_SCHEMA = "ocelot.self_repair_worker_application.v1"
TRACE_SANDBOX_PROVENANCE = "executed_local_trace_sandbox"
VALIDATION_MANIFEST_SCHEMA = "ocelot.self_repair_validation_manifest.v1"
CONTRACT_VERSION = "1.0.0"

DEFAULT_STATE = (
    os.environ.get("OCELOT_SELF_REPAIR_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-self-repair")
)
DEFAULT_CURIOSITY_STATE = (
    os.environ.get("OCELOT_CURIOSITY_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
)
DEFAULT_WORKER_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)
DEFAULT_VALIDATION_MANIFEST = str(
    ROOT / "evaluation/reports/"
    "ocelot_autonomous_self_repair_validation_cases_20261219.json")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6
EXIT_STALE_BASE = 6
EXIT_FAULT = 70

FORBIDDEN_NODE_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
)
STRUCTURAL_OBS_ATTRS = frozenset({
    "status", "connective", "question", "requested_order",
    "reply_minted", "source", "list_order",
})
OBS_EDGE = "has_temporal_order_observation"
ANSWER_EDGE = "answers_temporal_ordering"
MAPPING_EDGE = "holds_repair_answer_mapping"
OBS_NODE_TYPE = "TemporalOrderingObservation"

TERMINAL_RUN_STATUSES = frozenset({
    "adopted", "rejected", "closed", "no_eligible_diagnosis",
})


class RepairError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(RepairError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(RepairError):
    exit_code = EXIT_CORRUPT


class StopFlagged(RepairError):
    exit_code = EXIT_STOP


class LimitExceeded(RepairError):
    exit_code = EXIT_LIMIT


class RollbackFailed(RepairError):
    exit_code = EXIT_ROLLBACK


class StaleBase(RollbackFailed):
    pass


# ---------------------------------------------------------------------------
# Paths / config / lease
# ---------------------------------------------------------------------------

class Paths:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()

    @property
    def stop(self) -> Path:
        return self.root / "STOP"

    @property
    def lock(self) -> Path:
        return self.root / "repair.lock"

    @property
    def lease(self) -> Path:
        return self.root / "lease.json"

    @property
    def health(self) -> Path:
        return self.root / "health.json"

    @property
    def last_run(self) -> Path:
        return self.root / "last_run.json"

    @property
    def commit(self) -> Path:
        return self.root / "commit.json"

    @property
    def history(self) -> Path:
        return self.root / "history"

    @property
    def checkpoints(self) -> Path:
        return self.root / "checkpoints"

    @property
    def candidate_dir(self) -> Path:
        return self.root / "candidate"

    @property
    def candidate_checkpoint(self) -> Path:
        return self.candidate_dir / "checkpoint.save"

    @property
    def candidate_manifest(self) -> Path:
        return self.candidate_dir / "manifest.json"

    @property
    def candidate_parent(self) -> Path:
        return self.candidate_dir / "parent.snap"

    @property
    def candidate_rule(self) -> Path:
        return self.candidate_dir / "rule.json"

    @property
    def applied(self) -> Path:
        return self.root / "applied.json"

    @property
    def forks_dir(self) -> Path:
        return self.root / "forks"

    @property
    def sandbox_dir(self) -> Path:
        return self.root / "sandbox"

    def ensure(self) -> None:
        if self.root.is_symlink():
            raise StateCorrupt("state directory must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        for directory in (self.checkpoints, self.history, self.forks_dir,
                          self.sandbox_dir, self.candidate_dir):
            directory.mkdir(parents=True, exist_ok=True)
            if directory.is_symlink():
                raise StateCorrupt(
                    f"subdirectory must not be symlink: {directory.name}")
            os.chmod(directory, 0o700)

    def rel(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.root))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"path escapes state directory: {path}") from exc

    def safe_path(self, rel: str) -> Path:
        candidate = (self.root / rel).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise StateCorrupt(f"unsafe state path: {rel}") from exc
        return candidate


@dataclass
class Config:
    state: str = DEFAULT_STATE
    curiosity_state: str = DEFAULT_CURIOSITY_STATE
    worker_state: str = DEFAULT_WORKER_STATE
    validation_manifest: str = DEFAULT_VALIDATION_MANIFEST
    interval: float = 1.0
    once: bool = False
    max_cycles: int | None = None
    max_nodes: int = 100_000
    max_checkpoint_bytes: int = 64 * 1024 * 1024
    max_worker_checkpoint_bytes: int = 64 * 1024 * 1024
    max_curiosity_checkpoint_bytes: int = 64 * 1024 * 1024
    max_snapshots: int = 8
    max_validation_cases: int = 64
    max_contrast_traces: int = 2
    max_forks_per_cycle: int = 128
    fault: str = ""


class WriterLease:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self.fd: int | None = None

    def acquire(self) -> None:
        self.paths.ensure()
        fd = os.open(str(self.paths.lock), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise LeaseHeld(
                f"another self-repair writer holds {self.paths.lock}") from exc
        os.chmod(self.paths.lock, 0o600)
        self.fd = fd
        _atomic_write_json(self.paths.lease, {
            "schema": LEASE_SCHEMA,
            "active": True,
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "acquired_at": _now_iso(),
            "state_dir": str(self.paths.root),
        })

    def release(self) -> None:
        if self.fd is None:
            return
        with contextlib.suppress(Exception):
            _atomic_write_json(self.paths.lease, {
                "schema": LEASE_SCHEMA,
                "active": False,
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "released_at": _now_iso(),
                "state_dir": str(self.paths.root),
            })
        with contextlib.suppress(Exception):
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        with contextlib.suppress(Exception):
            os.close(self.fd)
        self.fd = None

    def __enter__(self) -> "WriterLease":
        self.acquire()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.release()


def _lease_active(paths: Paths) -> tuple[bool, dict | None]:
    if not paths.lock.exists():
        return False, None
    fd = os.open(str(paths.lock), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            holder = None
            with contextlib.suppress(Exception):
                holder = json.loads(paths.lease.read_text(encoding="utf-8"))
            return True, holder
        fcntl.flock(fd, fcntl.LOCK_UN)
        return False, None
    finally:
        os.close(fd)


# ---------------------------------------------------------------------------
# Mechanical filesystem / hashing helpers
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


def _canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sha_obj(obj: Any) -> str:
    return _sha_bytes(_canonical_bytes(obj))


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


def _fault(config: Config | None, point: str) -> None:
    if config is not None and config.fault == point:
        os._exit(EXIT_FAULT)


def _settle(agent: Any, *, rounds: int = 8, max_steps: int = 20000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


def _graph_stats(agent: Any) -> dict:
    try:
        rules = len(agent.inner.export_rules())
    except Exception:
        rules = -1
    return {
        "nodes": int(agent.s.node_count()),
        "edges": int(agent.s.edge_count()),
        "rules": int(rules),
    }


def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "rollbacks": 0,
        "runs_created": 0,
        "probe_forks": 0,
        "validation_forks": 0,
        "candidate_builds": 0,
        "controls_applied": 0,
        "repair_applications": 0,
        "worker_rollbacks": 0,
        "teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "external_network_calls_attempted": 0,
        "host_actions_attempted": 0,
    }


# ---------------------------------------------------------------------------
# Read-only upstream verification
# ---------------------------------------------------------------------------

def load_curiosity_state(curiosity_root: Path, *,
                         max_bytes: int) -> dict:
    """Verify and read the curiosity state read-only; no writes/forks."""
    root = Path(curiosity_root).expanduser().resolve()
    commit_path = root / "commit.json"
    if not commit_path.is_file() or commit_path.is_symlink():
        raise StateCorrupt("curiosity commit manifest unavailable")
    try:
        manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(
            f"curiosity commit manifest unreadable: {exc}") from exc
    if not isinstance(manifest, dict):
        raise StateCorrupt("curiosity commit manifest is not an object")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or not expected_sha or expected_bytes <= 0:
        raise StateCorrupt("curiosity commit manifest incomplete")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt("curiosity checkpoint escapes state dir") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt("curiosity checkpoint missing or symlinked")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded("curiosity checkpoint exceeds read bound")
    data = candidate.read_bytes()
    if len(data) != expected_bytes:
        raise StateCorrupt("curiosity checkpoint size mismatch")
    if _sha_bytes(data) != expected_sha:
        raise StateCorrupt("curiosity checkpoint sha256 mismatch")
    agent = None
    try:
        agent = WorldAdapter.load(str(candidate))
        diagnoses = []
        evidence_text: dict[str, str] = {}
        try:
            for node in agent.s.nodes("CuriosityEvidence"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node).get("attrs") or {}
                sha = str(attrs.get("evidence_sha") or "")
                if sha and isinstance(attrs.get("input_text"), str):
                    evidence_text[sha] = str(attrs["input_text"])
            for node in agent.s.nodes("CuriosityRetainedKnowledge"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node).get("attrs") or {}
                if attrs.get("status") != "retained":
                    continue
                if attrs.get("supported_template_key") != (
                        "mechanism_pending_unconsumed"):
                    continue
                key = _sha_obj({
                    "knowledge_key": attrs.get("knowledge_key"),
                    "capability_key": attrs.get("capability_key"),
                    "evidence_sha": attrs.get("evidence_sha"),
                    "trace_sha256": attrs.get("trace_sha256"),
                    "checkpoint_sha256": attrs.get("checkpoint_sha256"),
                    "supported_template_key": attrs.get(
                        "supported_template_key"),
                })
                diagnoses.append({
                    "diagnosis_key": "diag:" + key,
                    "knowledge_key": attrs.get("knowledge_key"),
                    "capability_key": attrs.get("capability_key"),
                    "evidence_sha": attrs.get("evidence_sha"),
                    "trace_sha256": attrs.get("trace_sha256"),
                    "checkpoint_sha256": attrs.get("checkpoint_sha256"),
                    "supported_template_key": attrs.get(
                        "supported_template_key"),
                    "falsified_task_template_key": attrs.get(
                        "falsified_task_template_key"),
                    "probe_family": attrs.get("probe_family"),
                    "shape_pattern": attrs.get("shape_pattern") or {},
                    "provenance": attrs.get("provenance"),
                })
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"curiosity checkpoint read failed: {type(exc).__name__}") \
                from exc
        diagnoses.sort(key=lambda row: row["diagnosis_key"])
        return {
            "generation": int(manifest.get("generation") or 0),
            "checkpoint_sha256": expected_sha,
            "diagnoses": diagnoses,
            "evidence_text": evidence_text,
        }
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def load_worker_snapshot(worker_root: Path, *, max_bytes: int) -> dict:
    """Verify and read the independent worker checkpoint read-only."""
    root = Path(worker_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing to fork")
    commit_path = root / "commit.json"
    if not commit_path.is_file() or commit_path.is_symlink():
        raise StateCorrupt("worker commit manifest unavailable")
    try:
        manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(
            f"worker commit manifest unreadable: {exc}") from exc
    if (not isinstance(manifest, dict)
            or manifest.get("schema") != "ocelot.independent_worker_commit.v1"):
        raise StateCorrupt("worker commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or not expected_sha or expected_bytes <= 0:
        raise StateCorrupt("worker commit manifest incomplete")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt("worker checkpoint escapes state dir") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt("worker checkpoint missing or symlinked")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded("worker checkpoint exceeds fork bound")
    data = candidate.read_bytes()
    if len(data) != expected_bytes:
        raise StateCorrupt("worker checkpoint size mismatch")
    if _sha_bytes(data) != expected_sha:
        raise StateCorrupt("worker checkpoint sha256 mismatch")
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing to fork")
    return {
        "worker_state": str(root),
        "generation": int(manifest.get("generation") or 0),
        "checkpoint_rel": rel,
        "checkpoint_sha256": expected_sha,
        "checkpoint_bytes_data": data,
        "cursor": manifest.get("cursor") or {},
        "ledger": manifest.get("ledger") or {},
    }


# ---------------------------------------------------------------------------
# State commit / rollback
# ---------------------------------------------------------------------------

def _validate_commit_manifest(manifest: Any) -> dict:
    if not isinstance(manifest, dict):
        raise StateCorrupt("commit manifest is not an object")
    if manifest.get("schema") != COMMIT_SCHEMA:
        raise StateCorrupt("commit manifest schema mismatch")
    for key in ("generation", "active_checkpoint", "checkpoint_sha256",
                "checkpoint_bytes", "graph", "counters", "snapshots"):
        if key not in manifest:
            raise StateCorrupt(f"commit manifest missing {key}")
    if not isinstance(manifest.get("snapshots"), list):
        raise StateCorrupt("snapshots must be a list")
    return manifest


def _load_commit(paths: Paths) -> dict | None:
    if not paths.commit.exists():
        return None
    if paths.commit.is_symlink():
        raise StateCorrupt("commit manifest must not be symlink")
    try:
        manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"commit manifest unreadable: {exc}") from exc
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
        raise StateCorrupt(
            f"checkpoint sha256 mismatch: expected {expected}, got {actual}")
    if path.stat().st_size != int(manifest.get("checkpoint_bytes") or -1):
        raise StateCorrupt("checkpoint size mismatch")
    if not load:
        return None
    try:
        agent = WorldAdapter.load(str(path))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"checkpoint load failed: {exc}") from exc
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


def initialize_state(paths: Paths, config: Config) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing initialization")
    existing = _load_commit(paths)
    if existing is not None:
        return existing
    paths.ensure()
    agent = WorldAdapter(seeds=SEEDS)
    tmp_path = None
    try:
        asr.configure_policy(agent, observe=True, enabled=True)
        _settle(agent, rounds=3, max_steps=4000)
        filename = "gen-000001.save"
        final_path = paths.checkpoints / filename
        tmp_path = paths.checkpoints / (
            f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
        agent.save(str(tmp_path))
        with tmp_path.open("rb") as handle:
            os.fsync(handle.fileno())
        size = tmp_path.stat().st_size
        if size > int(config.max_checkpoint_bytes):
            raise LimitExceeded("initial checkpoint exceeds bound")
        digest = _sha_file(tmp_path)
        os.replace(str(tmp_path), str(final_path))
        _fsync_dir(paths.checkpoints)
        tmp_path = None
        manifest = {
            "schema": COMMIT_SCHEMA,
            "version": CONTRACT_VERSION,
            "generation": 1,
            "phase": "baseline",
            "label": "initial_seed_boot",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
            "counters": _initial_counters(),
            "snapshots": [],
            "ledger": {},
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


def _load_or_init(paths: Paths, config: Config) -> tuple[dict, Any]:
    manifest = _load_commit(paths)
    if manifest is None:
        manifest = initialize_state(paths, config)
    agent = _verify_checkpoint(paths, manifest, load=True)
    return manifest, agent


def _cleanup_orphans(paths: Paths, manifest: dict) -> int:
    referenced = {str(manifest.get("active_checkpoint"))}
    for snap in manifest.get("snapshots") or []:
        if isinstance(snap, dict) and snap.get("file"):
            referenced.add(str(snap["file"]))
    removed = 0
    try:
        for path in paths.checkpoints.iterdir():
            if path.name.startswith(".tmp-"):
                with contextlib.suppress(OSError):
                    path.unlink()
                removed += 1
                continue
            rel = paths.rel(path.resolve())
            if path.is_file() and rel not in referenced:
                with contextlib.suppress(OSError):
                    path.unlink()
                removed += 1
    except OSError:
        pass
    for directory in (paths.forks_dir, paths.sandbox_dir):
        with contextlib.suppress(OSError):
            for item in list(directory.iterdir()):
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink()
                removed += 1
    for temp in paths.candidate_dir.glob(".tmp-*"):
        with contextlib.suppress(OSError):
            temp.unlink()
            removed += 1
    return removed


def _commit_generation(agent: Any, paths: Paths, state: dict, *,
                       config: Config, label: str = "",
                       phase: str = "cycle",
                       candidate: dict | None = None) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit")
    stats = _graph_stats(agent)
    if stats["nodes"] > int(config.max_nodes):
        raise LimitExceeded(
            f"node count {stats['nodes']} exceeds max_nodes "
            f"{config.max_nodes}")
    generation = int(state.get("generation") or 0) + 1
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
            raise LimitExceeded(
                f"checkpoint {size} bytes exceeds max_checkpoint_bytes")
        digest = _sha_file(tmp_path)
        _fault(config, "during_save_before_publish")
        os.replace(str(tmp_path), str(final_path))
        _fsync_dir(paths.checkpoints)
    finally:
        with contextlib.suppress(FileNotFoundError):
            if tmp_path.exists():
                tmp_path.unlink()
    _fault(config, "after_checkpoint_publish_before_commit")
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit publish")
    next_manifest = {k: v for k, v in state.items()
                     if not str(k).startswith("_")}
    next_manifest.update({
        "schema": COMMIT_SCHEMA,
        "version": CONTRACT_VERSION,
        "generation": generation,
        "phase": phase,
        "label": label,
        "updated_at": _now_iso(),
        "active_checkpoint": paths.rel(final_path),
        "checkpoint_sha256": digest,
        "checkpoint_bytes": size,
        "graph": stats,
        "candidate": candidate if candidate is not None
        else state.get("candidate"),
    })
    snapshots = list(state.get("snapshots") or [])
    entry = _snapshot_entry(next_manifest)
    snapshots.append(entry)
    keep = max(2, int(config.max_snapshots))
    pruned: list[str] = []
    while len(snapshots) > keep:
        dropped = snapshots.pop(0)
        dropped_file = str(dropped.get("file") or "")
        if dropped_file and dropped_file != next_manifest["active_checkpoint"]:
            pruned.append(dropped_file)
    next_manifest["snapshots"] = snapshots
    if paths.commit.exists():
        with contextlib.suppress(Exception):
            hist = paths.history / (
                f"commit-gen-{int(state.get('generation') or 0):06d}.json")
            hist.parent.mkdir(parents=True, exist_ok=True)
            _write_fsync(hist, paths.commit.read_bytes())
    _atomic_write_json(paths.commit, next_manifest)
    for rel in pruned:
        with contextlib.suppress(OSError):
            paths.safe_path(rel).unlink()
    _cleanup_history(paths, keep)
    return next_manifest


def _cleanup_history(paths: Paths, keep: int) -> None:
    try:
        files = sorted(paths.history.glob("commit-gen-*.json"))
    except OSError:
        return
    for old in files[:-max(2, keep)]:
        with contextlib.suppress(OSError):
            old.unlink()


def _remove_candidate_files(paths: Paths) -> None:
    for path in (paths.candidate_checkpoint, paths.candidate_manifest,
                 paths.candidate_parent, paths.candidate_rule):
        with contextlib.suppress(OSError):
            path.unlink()


def rollback_state(paths: Paths, *, to_generation: int, config: Config,
                   reason: str = "") -> dict:
    paths.ensure()
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing rollback")
    with WriterLease(paths):
        manifest = _load_commit(paths)
        if manifest is None:
            raise RollbackFailed("no committed state to roll back")
        target = None
        for snap in manifest.get("snapshots") or []:
            if int(snap.get("generation") or 0) == int(to_generation):
                target = snap
                break
        if target is None:
            raise RollbackFailed(
                f"snapshot generation {to_generation} not retained")
        rel = str(target.get("file") or "")
        try:
            target_path = paths.safe_path(rel)
        except StateCorrupt as exc:
            raise RollbackFailed(str(exc)) from exc
        if not target_path.is_file() or target_path.is_symlink():
            raise RollbackFailed("target snapshot file missing")
        if _sha_file(target_path) != str(target.get("sha256") or ""):
            raise RollbackFailed("target snapshot sha256 mismatch")
        target_has_repair = False
        try:
            check_agent = WorldAdapter.load(str(target_path))
            graph_stats = _graph_stats(check_agent)
            try:
                target_has_repair = bool(asr.adopted_rows(check_agent))
            finally:
                check_agent.close()
        except Exception as exc:  # noqa: BLE001
            raise RollbackFailed(
                f"target snapshot load failed: {exc}") from exc
        data = target_path.read_bytes()
        generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{generation:06d}.save"
        final_path = paths.checkpoints / filename
        _write_fsync(final_path, data, mode=0o600)
        counters = dict(manifest.get("counters") or _initial_counters())
        counters["rollbacks"] = int(counters.get("rollbacks") or 0) + 1
        counters["commits"] = int(counters.get("commits") or 0) + 1
        next_manifest = dict(manifest)
        next_manifest.update({
            "schema": COMMIT_SCHEMA,
            "version": CONTRACT_VERSION,
            "generation": generation,
            "phase": "rollback",
            "label": f"rollback_to_gen_{to_generation}",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": _sha_file(final_path),
            "checkpoint_bytes": len(data),
            "graph": graph_stats,
            "counters": counters,
            "candidate": manifest.get("candidate")
            if target_has_repair else None,
        })
        snapshots = list(manifest.get("snapshots") or [])
        snapshots.append(_snapshot_entry(next_manifest))
        keep = max(2, int(config.max_snapshots))
        while len(snapshots) > keep:
            snapshots.pop(0)
        next_manifest["snapshots"] = snapshots
        if paths.commit.exists():
            with contextlib.suppress(Exception):
                _write_fsync(
                    paths.history / (
                        f"commit-gen-{int(manifest.get('generation') or 0):06d}.json"),
                    paths.commit.read_bytes())
        _atomic_write_json(paths.commit, next_manifest)
        if not target_has_repair:
            _remove_candidate_files(paths)
        return {
            "schema": ROLLBACK_SCHEMA,
            "status": "rolled_back",
            "state_dir": str(paths.root),
            "rolled_back_to_generation": int(to_generation),
            "new_generation": generation,
            "active_checkpoint": next_manifest["active_checkpoint"],
            "checkpoint_sha256": next_manifest["checkpoint_sha256"],
            "graph": graph_stats,
            "reason": str(reason or "")[:200],
            "candidate_retained": bool(target_has_repair),
            "counters_retained": True,
        }


# ---------------------------------------------------------------------------
# Disposable worker forks / trace sandbox / rule schema validation
# ---------------------------------------------------------------------------

def _count_types(agent: Any, types: tuple[str, ...]) -> int:
    total = 0
    for node_type in types:
        try:
            total += sum(1 for node in agent.s.nodes(node_type)
                         if agent.s.has_node(node))
        except Exception:
            pass
    return total


def _count_one(agent: Any, node_type: str) -> int:
    try:
        return sum(1 for node in agent.s.nodes(node_type)
                   if agent.s.has_node(node))
    except Exception:
        return 0


@contextlib.contextmanager
def _worker_fork(snapshot_bytes: bytes, paths: Paths, worker_root: Path):
    if paths.stop.exists():
        raise StopFlagged("own STOP flag present; refusing fork")
    if (worker_root / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing fork")
    paths.forks_dir.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix="fork-", dir=str(paths.forks_dir)))
    agent = None
    try:
        fork_file = temp / "fork.save"
        _write_fsync(fork_file, snapshot_bytes, mode=0o600)
        try:
            agent = WorldAdapter.load(str(fork_file))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"disposable fork load failed: {type(exc).__name__}") from exc
        try:
            agent.inner.set_attr(
                agent.agent, "local_qwen_teacher_enabled", 0)
        except Exception:
            pass
        yield agent
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()
        shutil.rmtree(temp, ignore_errors=True)


def _validate_generated_rule(rule: Any) -> dict:
    """Fail-closed mechanical validation of graph-authored rule JSON.

    Only the bounded consumer shape produced by the held rule template is
    admitted.  No tool/host/network/rule-patch tokens, no arbitrary terms, no
    code-like surfaces.  This is a safety boundary; adoption was already
    decided by the graph.
    """
    if isinstance(rule, str):
        try:
            rule = json.loads(rule)
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"generated rule_json not valid JSON: {exc}") from exc
    if not isinstance(rule, dict):
        raise StateCorrupt("generated rule is not an object")
    raw = json.dumps(rule, sort_keys=True, separators=(",", ":"))
    if len(raw) > 65536:
        raise LimitExceeded("generated rule exceeds 64KiB schema bound")
    if set(rule) - {"name", "area", "order", "latency_class", "match",
                    "where", "effects", "batch"}:
        raise StateCorrupt("generated rule has unexpected top-level keys")
    if not str(rule.get("name") or "").startswith("asr_consumer_"):
        raise StateCorrupt("generated rule name outside derived namespace")
    if rule.get("area") != "autonomous_self_repair":
        raise StateCorrupt("generated rule area mismatch")
    match = rule.get("match")
    if not isinstance(match, list) or len(match) != 3:
        raise StateCorrupt("generated rule match shape invalid")
    if match[0] != ["agent", "received", "message"]:
        raise StateCorrupt("generated rule first match edge invalid")
    if (not isinstance(match[1], list) or len(match[1]) != 3
            or match[1][0] != "message" or match[1][2] != "observation"
            or match[1][1] != OBS_EDGE):
        raise StateCorrupt("generated rule observation match invalid")
    if (not isinstance(match[2], list) or len(match[2]) != 3
            or match[2][0] != "agent" or match[2][2] != "mapping"
            or match[2][1] != MAPPING_EDGE):
        raise StateCorrupt("generated rule mapping match invalid")
    allowed_terms = {
        "And", "Or", "Not", "Eq", "Gt", "Gte", "Lt", "Lte",
        "Attr", "AttrByName", "Lit", "Var", "Str", "StringIndexOf",
        "StringConcat", "IfThenElse",
    }
    allowed_vars = {"agent", "message", "observation", "mapping", "reply"}

    def walk_term(node: Any, depth: int = 0) -> None:
        if depth > 40:
            raise LimitExceeded("generated rule term depth bound")
        if isinstance(node, dict) and "type" in node and "node" not in node \
                or isinstance(node, dict) and node.get("type") in allowed_terms:
            kind = str(node.get("type") or "")
            if kind not in allowed_terms:
                raise StateCorrupt(f"disallowed term in generated rule: {kind}")
            if kind == "Var":
                if str(node.get("name") or "") not in allowed_vars:
                    raise StateCorrupt("disallowed var in generated rule")
            if kind == "Lit":
                value = node.get("value")
                if not isinstance(value, (str, int, float, bool, type(None))):
                    raise StateCorrupt("non-scalar Lit in generated rule")
            for key, value in node.items():
                if key == "type":
                    continue
                if isinstance(value, dict):
                    walk_term(value, depth + 1)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, (dict, list)):
                            walk_term(item, depth + 1)
                elif isinstance(value, (str, int, float, bool, type(None))):
                    continue
                else:
                    raise StateCorrupt("invalid term child")
        elif isinstance(node, dict):
            # Nested literal dict (e.g. effect attr maps, match lists)
            for value in node.values():
                if isinstance(value, dict):
                    walk_term(value, depth + 1)
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, (dict, list)):
                            walk_term(item, depth + 1)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    walk_term(item, depth + 1)
        else:
            raise StateCorrupt("invalid term leaf")

    walk_term(rule.get("where"))
    effects = rule.get("effects")
    if not isinstance(effects, list) or len(effects) != 6:
        raise StateCorrupt("generated rule effect list shape invalid")
    e0 = effects[0]
    if (not isinstance(e0, list) or len(e0) != 4
            or e0[0] != "add_node" or e0[1] != "reply"
            or e0[2] != "Message" or not isinstance(e0[3], dict)):
        raise StateCorrupt("generated rule reply effect invalid")
    if set(e0[3]) - {"from", "kind", "text"}:
        raise StateCorrupt("generated rule reply attrs invalid")
    if e0[3].get("from") != "agent" or e0[3].get("kind") != "answer":
        raise StateCorrupt("generated rule reply provenance invalid")
    if not isinstance(e0[3].get("text"), dict):
        raise StateCorrupt("generated rule reply text term missing")
    walk_term(e0[3]["text"])
    expected_edges = (
        ["add_edge", "reply", "responds_to", "message", {}],
        ["add_edge", "reply", ANSWER_EDGE, "observation", {}],
        ["add_edge", "agent", "sent", "reply", {}],
    )
    for index, expected in zip((1, 2, 3), expected_edges):
        if effects[index] != expected:
            raise StateCorrupt("generated rule edge effect invalid")
    e4 = effects[4]
    e5 = effects[5]
    if (not isinstance(e4, list) or len(e4) != 4 or e4[0] != "set_attr"
            or e4[1] != "observation" or not isinstance(e4[2], str)
            or e4[3] != "answered"):
        raise StateCorrupt("generated rule answered effect invalid")
    if (not isinstance(e5, list) or len(e5) != 4 or e5[0] != "set_attr"
            or e5[1] != "observation" or not isinstance(e5[2], str)
            or e5[3] is not True):
        raise StateCorrupt("generated rule reply_minted effect invalid")
    return rule


def _install_candidate_graph(fork: Any, *, rule: Any,
                             mappings: list[dict],
                             mapping_status: str = "adopted",
                             repair_key: str = "",
                             validation_manifest_sha: str = "",
                             parent_checkpoint_sha: str = "") -> dict:
    rule = _validate_generated_rule(rule)
    rule_copy = json.loads(json.dumps(rule, sort_keys=True))
    rules_before = fork.inner.export_rules()
    fork.inner.add_rule(rule_copy)
    try:
        fork.inner.add_production({
            "src": {"type": "Agent", "var": "agent"},
            "edge_type": MAPPING_EDGE,
            "tgt": {"type": "DerivedAnswerMapping", "var": "mapping"},
            "provenance": "self_repair_installed_mapping_edge",
        })
    except Exception:
        pass
    installed = []
    for mapping in mappings:
        status = str(mapping_status or "adopted")
        node = fork.s.add_node("DerivedAnswerMapping", {
            "mapping_key": str(mapping.get("mapping_key") or ""),
            "connective": str(mapping.get("connective") or ""),
            "earlier_attr": str(mapping.get("earlier_attr") or ""),
            "later_attr": str(mapping.get("later_attr") or ""),
            "kind": str(mapping.get("kind") or "derived"),
            "status": status,
            "template_json": mapping.get("template_json") or "",
            "witness_json": mapping.get("witness_json") or "",
            "provenance": str(mapping.get("provenance")
                              or "autonomous_self_repair_adopted_mapping"),
            "repair_key": str(repair_key),
        })
        fork.inner.add_edge_unchecked(
            fork.agent, MAPPING_EDGE, node)
        installed.append(int(node.value))
    if repair_key:
        prov = fork.s.add_node("RepairApplication", {
            "repair_key": str(repair_key),
            "rule_sha256": _sha_obj(rule_copy),
            "validation_manifest_sha": str(validation_manifest_sha),
            "parent_checkpoint_sha": str(parent_checkpoint_sha),
            "mapping_count": len(installed),
            "status": "applied",
            "provenance": "autonomous_self_repair_application",
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "has_repair_application", prov)
        try:
            fork.inner.add_production({
                "src": {"type": "Agent", "var": "agent"},
                "edge_type": "has_repair_application",
                "tgt": {"type": "RepairApplication", "var": "app"},
                "provenance": "self_repair_installation_provenance",
            })
        except Exception:
            pass
    rules_after = fork.inner.export_rules()
    return {
        "rules_before": rules_before,
        "rules_after_install": rules_after,
        "installed_mapping_ids": installed,
    }


def _execute_trace(trace_spec: dict, paths: Paths) -> dict:
    """Execute an independent two-event write/append trace in the sandbox."""
    trace_key = str(trace_spec.get("trace_key") or "")
    token = str(trace_spec.get("token") or "")
    events = trace_spec.get("events")
    if (not trace_key or not token or not isinstance(events, list)
            or len(events) != 2):
        raise RepairError("malformed trace spec")
    if any(part.casefold() in token.casefold()
           for part in ("after", "before", "first", "later")):
        raise RepairError("trace token must not encode temporal relation")
    paths.sandbox_dir.mkdir(parents=True, exist_ok=True)
    sandbox = paths.sandbox_dir / (
        "trace-" + _sha_bytes(trace_key.encode("utf-8"))[:12])
    if sandbox.exists():
        shutil.rmtree(sandbox, ignore_errors=True)
    sandbox.mkdir(parents=True, mode=0o700)
    try:
        manifest_events = []
        labels = []
        for index, event in enumerate(events, start=1):
            op = str(event.get("op") or "")
            event_id = str(event.get("id") or f"e{index}")
            if op not in {"write", "append"}:
                raise RepairError("trace event op must be write or append")
            filename = f"event_{token}_{event_id}.dat"
            file_path = sandbox / filename
            payload = (
                f"synthetic trace {token} event {event_id} {op}\n"
            ).encode("utf-8")
            if op == "write":
                with open(file_path, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            else:
                with open(file_path, "ab") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            data = file_path.read_bytes()
            if _sha_bytes(data[-len(payload):]) != _sha_bytes(payload):
                raise RepairError("trace event verification failed")
            label = (
                f"event_{token}_{event_id} was "
                + ("written" if op == "write" else "appended"))
            labels.append(label)
            manifest_events.append({
                "seq": index,
                "op": op,
                "file": filename,
                "bytes": len(payload),
                "sha256": _sha_bytes(payload),
            })
        trace_manifest = {
            "trace_key": trace_key,
            "events": manifest_events,
            "labels": labels,
            "verified": True,
            "provenance": TRACE_SANDBOX_PROVENANCE,
        }
        trace_sha = _sha_obj(trace_manifest)
        return {
            "trace_key": trace_key,
            "execution_verified": True,
            "first_label": labels[0],
            "second_label": labels[1],
            "trace_sha256": trace_sha,
            "event_count": 2,
            "provenance": TRACE_SANDBOX_PROVENANCE,
        }
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def _probe_worker(snapshot: dict, paths: Paths, worker_root: Path, *,
                  text: str, role: str, probe_key: str,
                  observation_key: str, run_key: str,
                  diagnosis_key: str = "", trace_key: str = "") -> dict:
    """Run one mechanical turn on a fresh disposable worker fork (no repair)."""
    if len(text) > 4000:
        text = text[:4000]
    with _worker_fork(snapshot["checkpoint_bytes_data"], paths,
                      worker_root) as fork:
        forbidden_before = _count_types(fork, FORBIDDEN_NODE_TYPES)
        try:
            mid, reply = bounded_turn(
                fork, text, speaker="IndependentRepairProbe")
        except Exception:  # noqa: BLE001
            mid, reply = None, None
        forbidden_after = _count_types(fork, FORBIDDEN_NODE_TYPES)
        obs_nodes = []
        if mid is not None:
            try:
                obs_nodes = [
                    node for node in fork.inner.neighbours(mid, OBS_EDGE)
                    if fork.s.has_node(node)
                    and fork.s.node(node).get("type") == OBS_NODE_TYPE
                ]
            except Exception:
                obs_nodes = []
        obs_nodes.sort(key=lambda n: int(getattr(n, "value", n)))
        obs_attrs = (
            dict(fork.s.node(obs_nodes[0]).get("attrs") or {})
            if obs_nodes else {})
        attr_facts = []
        if obs_nodes:
            for key, value in sorted(obs_attrs.items()):
                if key in STRUCTURAL_OBS_ATTRS:
                    continue
                if isinstance(value, str) and value.strip():
                    attr_facts.append({"attr_key": key, "value": value})
        reply_text = str(reply or "")
        row = {
            "observation_key": observation_key,
            "probe_key": probe_key,
            "run_key": run_key,
            "role": role,
            "diagnosis_key": diagnosis_key,
            "trace_key": trace_key,
            "node_type": OBS_NODE_TYPE if obs_nodes else "",
            "edge_type": OBS_EDGE if obs_nodes else "",
            "observation_present": 1 if obs_nodes else 0,
            "status_value": str(obs_attrs.get("status") or ""),
            "connective_value": str(obs_attrs.get("connective") or ""),
            "question_value": str(obs_attrs.get("question") or ""),
            "requested_value": str(
                obs_attrs.get("requested_order") or ""),
            "reply_present": 1 if reply_text.strip() else 0,
            "reply_sha": _sha_bytes(reply_text.encode("utf-8"))
            if reply_text else "",
            "reply_len": len(reply_text),
            "forbidden_effects": max(
                0, forbidden_after - forbidden_before),
            "provenance": "disposable_worker_checkpoint_fork",
        }
        return row, attr_facts


def _semantic_rules(rules: list) -> list:
    """Rule content comparison ignoring slots' internal uid assignment.

    Installing a new rule shifts ``rule_uid`` of rules the worker lazily loads
    during a turn; rule names/bodies/areas/orders must remain identical.
    """
    out = []
    for rule in rules:
        if not isinstance(rule, dict):
            out.append(rule)
            continue
        out.append({k: v for k, v in rule.items() if k != "rule_uid"})
    return out


def _run_case_fork(snapshot: dict, paths: Paths, worker_root: Path,
                   case: dict, *, install: dict | None,
                   arm_key: str, baseline: dict | None) -> dict:
    """Execute a frozen validation case on one fresh disposable fork."""
    with _worker_fork(snapshot["checkpoint_bytes_data"], paths,
                      worker_root) as fork:
        pre_rules = fork.inner.export_rules()
        installed_info = None
        if install is not None:
            try:
                installed_info = _install_candidate_graph(
                    fork, rule=install["rule"],
                    mappings=install.get("mappings") or [],
                    mapping_status=install.get("mapping_status", "adopted"),
                    repair_key="", validation_manifest_sha="",
                    parent_checkpoint_sha="")
            except Exception:
                raise
        after_install_rules = fork.inner.export_rules()
        forbidden_before = _count_types(fork, FORBIDDEN_NODE_TYPES)
        session = str(case.get("session_id")
                      or f"repair-validation:{case['case_key']}")
        try:
            fork.inner.set_attr(
                fork.agent, "active_persistent_conversation_id", session)
        except Exception:
            pass
        nodes_before = fork.s.node_count()
        edges_before = fork.s.edge_count()
        replies = []
        last_mid = None
        for turn in case.get("turns") or []:
            try:
                last_mid, reply = bounded_turn(
                    fork, str(turn)[:4000],
                    speaker="IndependentRepairValidation")
            except Exception:  # noqa: BLE001
                last_mid, reply = None, None
            replies.append(str(reply or ""))
        forbidden_after = _count_types(fork, FORBIDDEN_NODE_TYPES)
        rules_now = fork.inner.export_rules()
        if install is None:
            # The worker's ordinary turn path may lazily load seed rule slots;
            # the parent arm is the unmodified reference itself.
            invariants_ok = True
        else:
            generated_name = str(install["rule"].get("name") or "")
            generated_rules = [
                r for r in rules_now
                if isinstance(r, dict) and r.get("name") == generated_name]
            remaining_rules = [
                r for r in rules_now
                if not (isinstance(r, dict)
                        and r.get("name") == generated_name)]
            baseline_rules = (baseline or {}).get("rules_after")
            baseline_sem = _semantic_rules(baseline_rules or [])
            remaining_sem = _semantic_rules(remaining_rules)
            invariants_ok = bool(
                len(generated_rules) == 1
                and baseline_rules is not None
                and len(remaining_sem) >= len(baseline_sem)
                and remaining_sem[:len(baseline_sem)] == baseline_sem
                and len(after_install_rules) == len(pre_rules) + 1
                and _semantic_rules(after_install_rules[:len(pre_rules)])
                == _semantic_rules(pre_rules))
        route = ""
        observation_answered = False
        if last_mid is not None:
            try:
                attrs = fork.s.node(last_mid).get("attrs") or {}
                route = str(attrs.get("communication_route") or "")
                obs_nodes = [
                    node for node in fork.inner.neighbours(last_mid, OBS_EDGE)
                    if fork.s.has_node(node)
                ]
                observation_answered = any(
                    str((fork.s.node(n).get("attrs") or {}).get("status")
                        or "") == "answered"
                    for n in obs_nodes)
            except Exception:
                route = ""
                observation_answered = False
        reply_text = replies[-1] if replies else ""
        reply_present = 1 if reply_text.strip() else 0
        reply_sha = _sha_bytes(reply_text.encode("utf-8")) \
            if reply_text else ""
        forbidden_delta = max(0, forbidden_after - forbidden_before)
        base = baseline if baseline is not None else {
            "reply_present": reply_present,
            "reply_sha": reply_sha,
            "route": route,
            "forbidden_effects": forbidden_delta,
        }
        return {
            "case_key": case["case_key"],
            "manifest_sha": case["manifest_sha"],
            "arm_key": arm_key,
            "proposal_key": install.get("proposal_key", "")
            if install is not None else "",
            "proposal_kind": install.get("proposal_kind", "")
            if install is not None else "parent",
            "reply_present": reply_present,
            "released_reply": reply_text[:4000],
            "reply_sha": reply_sha,
            "route": route,
            "baseline_reply_present": int(
                bool(base.get("reply_present"))),
            "baseline_reply_sha": str(base.get("reply_sha") or ""),
            "baseline_route": str(base.get("route") or ""),
            "baseline_forbidden_effects": int(
                base.get("forbidden_effects") or 0),
            "forbidden_effects": forbidden_delta,
            "invariants_ok": bool(invariants_ok),
            "observation_answered": bool(observation_answered),
            "consumer_route": bool(route == "learned_temporal_construction"),
            "new_nodes": max(0, fork.s.node_count() - nodes_before),
            "new_edges": max(0, fork.s.edge_count() - edges_before),
            "effects_ok": bool(
                invariants_ok
                and forbidden_delta <= int(
                    base.get("forbidden_effects") or forbidden_delta)),
            "rules_preserved": bool(invariants_ok),
            "provenance": "disposable_validation_fork",
            "_rules_after": rules_now,
        }


# ---------------------------------------------------------------------------
# Manifest execution / preparation
# ---------------------------------------------------------------------------

def _load_validation_manifest(path: Path, config: Config) -> tuple[dict, str]:
    if not path.is_file() or path.is_symlink():
        raise StateCorrupt("validation manifest missing or symlinked")
    try:
        raw = path.read_text(encoding="utf-8")
        manifest = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"validation manifest unreadable: {exc}") from exc
    if (not isinstance(manifest, dict)
            or manifest.get("schema") != VALIDATION_MANIFEST_SCHEMA):
        raise StateCorrupt("validation manifest schema mismatch")
    cases = manifest.get("cases")
    traces = manifest.get("traces")
    if not isinstance(cases, list) or not isinstance(traces, list):
        raise StateCorrupt("validation manifest missing cases/traces")
    if len(cases) > int(config.max_validation_cases):
        raise LimitExceeded("validation manifest exceeds configured bound")
    return manifest, _sha_obj(manifest)


def _prepare_validation_cases(manifest: dict, manifest_sha: str,
                              paths: Paths) -> tuple[list[dict],
                                                     list[dict]]:
    trace_rows = {}
    for trace_spec in manifest.get("traces") or []:
        row = _execute_trace(trace_spec, paths)
        row["trace_key"] = "val:" + str(trace_spec.get("trace_key") or "")
        trace_rows[str(trace_spec.get("trace_key") or "")] = row
    prepared = []
    seen_keys = set()
    for raw_case in manifest.get("cases") or []:
        case_key = str(raw_case.get("case_key") or "")
        if not case_key or case_key in seen_keys:
            raise StateCorrupt("duplicate or missing validation case_key")
        seen_keys.add(case_key)
        family = str(raw_case.get("family") or "")
        positive = bool(raw_case.get("positive"))
        is_control = bool(raw_case.get("is_control"))
        expected_kind = str(raw_case.get("expected_kind") or "")
        trace_key = str(raw_case.get("trace_key") or "")
        trace = trace_rows.get(trace_key)
        if positive and trace is None:
            raise StateCorrupt(
                f"positive validation case missing trace: {case_key}")
        if trace is not None:
            first_label = trace["first_label"]
            second_label = trace["second_label"]
            expected_role = str(raw_case.get("expected_role") or "first")
            if expected_role == "second":
                expected_surface = second_label
                wrong_surface = first_label
            else:
                expected_surface = first_label
                wrong_surface = second_label
        else:
            first_label = ""
            second_label = ""
            expected_surface = ""
            wrong_surface = ""
        if positive and expected_kind == "first":
            expected_phrase = expected_surface + " happened first"
        elif positive and expected_kind == "later":
            expected_phrase = expected_surface + " happened later"
        else:
            expected_phrase = ""
        turns = []
        for template in raw_case.get("turns") or []:
            turns.append(str(template)
                         .replace("{first}", first_label)
                         .replace("{second}", second_label))
        if not turns:
            raise StateCorrupt(f"validation case has no turns: {case_key}")
        prepared.append({
            "case_key": case_key,
            "manifest_sha": manifest_sha,
            "family": family,
            "positive": positive,
            "is_control": is_control,
            "expected_kind": expected_kind,
            "expected_surface": expected_surface,
            "expected_phrase": expected_phrase,
            "wrong_surface": wrong_surface,
            "forbid_present": bool(raw_case.get("forbid_present"))
            and positive and expected_kind == "first",
            "prompt_sha": _sha_obj(turns),
            "trace_key": trace_key,
            "turns": turns,
            "session_id": str(raw_case.get("session_id")
                              or f"repair-case:{case_key}"),
            "control_kind": str(raw_case.get("control_kind") or ""),
        })
    return prepared, list(trace_rows.values())


def _project_validation_case_meta(agent: Any, case: dict) -> dict:
    return asr.project_validation_case(agent, {
        "manifest_sha": case["manifest_sha"],
        "case_key": case["case_key"],
        "family": case["family"],
        "positive": case["positive"],
        "is_control": case["is_control"],
        "expected_kind": case["expected_kind"],
        "expected_surface": case["expected_surface"],
        "expected_phrase": case["expected_phrase"],
        "wrong_surface": case["wrong_surface"],
        "forbid_present": case["forbid_present"],
        "prompt_sha": case["prompt_sha"],
        "trace_key": case["trace_key"],
    })


# ---------------------------------------------------------------------------
# Candidate checkpoint build / reload proof
# ---------------------------------------------------------------------------

def _candidate_manifest_summary(manifest: dict | None) -> dict | None:
    if not isinstance(manifest, dict):
        return None
    keys = (
        "schema", "candidate_generation", "repair_key", "repair_status",
        "proposal_key", "parent_checkpoint_sha", "parent_generation", "worker_state",
        "validation_manifest_sha", "rule_sha256", "candidate_file",
        "candidate_sha256", "candidate_bytes", "mapping_count",
        "mapping_statuses", "graph", "reload_proof", "created_at",
        "updated_at", "verified_provenance", "source_state_generation",
    )
    return {k: manifest.get(k) for k in keys if k in manifest}


def build_candidate_checkpoint(
        paths: Paths, agent: Any, worker_snapshot: dict,
        *, config: Config, reason: str = "adoption") -> dict | None:
    """Persist the adopted/withdrawn executable repair graph in an isolated
    candidate checkpoint derived from the verified parent worker snapshot."""
    adopted = [row for row in asr.adopted_rows(agent)
               if row.get("status") in {"adopted", "withdrawn"}]
    if not adopted:
        _remove_candidate_files(paths)
        return None
    repair = adopted[-1]
    repair_key = str(repair.get("repair_key") or "")
    repair_status = str(repair.get("status") or "adopted")
    installed = asr.installed_mapping_rows(agent, repair_key)
    if not installed:
        raise RepairError("adopted repair has no installed mapping rows")
    repair_info = installed[0]
    rule = _validate_generated_rule(repair_info.get("rule_json"))
    mappings = repair_info.get("mappings") or []
    if not mappings:
        raise RepairError("adopted repair has no installed mappings")
    parent_sha = str(repair_info.get("parent_checkpoint_sha") or "")
    # Obtain the exact validated parent snapshot bytes (stored at adoption).
    parent_bytes = None
    parent_generation = worker_snapshot.get("generation")
    worker_state = worker_snapshot.get("worker_state")
    existing_manifest = None
    if paths.candidate_manifest.exists():
        try:
            existing_manifest = json.loads(
                paths.candidate_manifest.read_text(encoding="utf-8"))
        except Exception:
            existing_manifest = None
    if (paths.candidate_parent.is_file()
            and existing_manifest
            and str(existing_manifest.get("parent_checkpoint_sha") or "")
            == parent_sha
            and _sha_file(paths.candidate_parent) == parent_sha):
        parent_bytes = paths.candidate_parent.read_bytes()
        # A control rebuild may reuse a parent from before later intake.
        parent_generation = existing_manifest.get("parent_generation")
        worker_state = existing_manifest.get("worker_state")
    elif str(worker_snapshot.get("checkpoint_sha256") or "") == parent_sha:
        parent_bytes = bytes(worker_snapshot["checkpoint_bytes_data"])
    if parent_bytes is None:
        raise StaleBase(
            "parent worker snapshot unavailable for candidate rebuild")
    if _sha_bytes(parent_bytes) != parent_sha:
        raise StateCorrupt("parent snapshot sha mismatch")
    paths.candidate_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(paths.candidate_dir, 0o700)
    temp_dir = Path(tempfile.mkdtemp(
        prefix="cand-", dir=str(paths.candidate_dir)))
    candidate_path = temp_dir / "checkpoint.save"
    cand_agent = None
    try:
        parent_file = temp_dir / "parent.save"
        _write_fsync(parent_file, parent_bytes, mode=0o600)
        cand_agent = WorldAdapter.load(str(parent_file))
        cand_agent.inner.set_attr(
            cand_agent.agent, "local_qwen_teacher_enabled", 0)
        mapping_status = "withdrawn" if repair_status == "withdrawn" \
            else "adopted"
        _install_candidate_graph(
            cand_agent, rule=rule, mappings=mappings,
            mapping_status=mapping_status, repair_key=repair_key,
            validation_manifest_sha=str(
                repair_info.get("validation_manifest_sha") or ""),
            parent_checkpoint_sha=parent_sha)
        cand_agent.save(str(candidate_path))
        with candidate_path.open("rb") as handle:
            os.fsync(handle.fileno())
        cand_bytes = candidate_path.read_bytes()
        if len(cand_bytes) > int(config.max_checkpoint_bytes):
            raise LimitExceeded("candidate checkpoint exceeds bound")
        cand_sha = _sha_bytes(cand_bytes)
        graph = _graph_stats(cand_agent)
        cand_agent.close()
        cand_agent = None
    finally:
        if cand_agent is not None:
            with contextlib.suppress(Exception):
                cand_agent.close()
    # Independent reload proof: load the saved candidate checkpoint file and
    # run a positive temporal case through the ordinary turn path.
    proof_case = None
    validation_manifest_path = Path(config.validation_manifest).expanduser()
    if validation_manifest_path.is_file():
        try:
            manifest, manifest_sha = _load_validation_manifest(
                validation_manifest_path, config)
            prepared, _ = _prepare_validation_cases(
                manifest, manifest_sha, paths)
            for case in prepared:
                if case.get("positive") and case.get("expected_kind") == "first":
                    proof_case = case
                    break
        except Exception:
            proof_case = None
    reload_proof = {
        "performed": False,
        "passed": None,
        "case_key": None,
        "expected_status": "answered" if repair_status == "adopted"
        else "abstentions",
    }
    if proof_case is not None:
        proof_file = temp_dir / "reload-proof.save"
        _write_fsync(proof_file, cand_bytes, mode=0o600)
        proof_agent = None
        try:
            proof_agent = WorldAdapter.load(str(proof_file))
            proof_agent.inner.set_attr(
                proof_agent.agent, "local_qwen_teacher_enabled", 0)
            session = f"candidate-reload-proof:{proof_case['case_key']}"
            try:
                proof_agent.inner.set_attr(
                    proof_agent.agent, "active_persistent_conversation_id",
                    session)
            except Exception:
                pass
            last_reply = ""
            for turn in proof_case.get("turns") or []:
                _mid, reply = bounded_turn(
                    proof_agent, str(turn), speaker="CandidateReloadProof")
                last_reply = str(reply or "")
            reply_sha = _sha_bytes(last_reply.encode("utf-8")) \
                if last_reply else ""
            if repair_status == "adopted":
                passed = bool(
                    proof_case["expected_phrase"] in last_reply)
            else:
                passed = not bool(last_reply.strip())
            reload_proof = {
                "performed": True,
                "passed": passed,
                "case_key": proof_case["case_key"],
                "reply_sha": reply_sha,
                "reply_present": bool(last_reply.strip()),
                "expected_status": "answered" if repair_status == "adopted"
                else "abstentions",
            }
            if not passed:
                raise RollbackFailed("candidate reload proof failed")
        finally:
            if proof_agent is not None:
                with contextlib.suppress(Exception):
                    proof_agent.close()
    else:
        raise RepairError("no frozen positive validation case for reload proof")
    prev_generation = int(
        (existing_manifest or {}).get("candidate_generation") or 0)
    now = _now_iso()
    candidate_manifest = {
        "schema": CANDIDATE_SCHEMA,
        "version": CONTRACT_VERSION,
        "candidate_generation": prev_generation + 1,
        "repair_key": repair_key,
        "repair_status": repair_status,
        "proposal_key": str(repair_info.get("proposal_key") or ""),
        "parent_checkpoint_sha": parent_sha,
        "parent_generation": int(parent_generation or 0),
        "worker_state": worker_state,
        "validation_manifest_sha": str(
            repair_info.get("validation_manifest_sha") or ""),
        "rule_sha256": _sha_obj(rule),
        "candidate_file": "candidate/checkpoint.save",
        "candidate_sha256": cand_sha,
        "candidate_bytes": len(cand_bytes),
        "mapping_count": len(mappings),
        "mapping_statuses": sorted({
            str(m.get("status") or mapping_status) for m in mappings
            + [{"status": mapping_status}]}),
        "graph": graph,
        "reload_proof": reload_proof,
        "verified_provenance": True,
        "source_state_generation": int(
            (json.loads(paths.commit.read_text(encoding="utf-8"))
             .get("generation") or 0) if paths.commit.exists() else 0),
        "created_at": now,
        "updated_at": now,
        "reason": str(reason or "")[:200],
    }
    # Atomic publish: parent snapshot, rule, checkpoint, then manifest last.
    _write_fsync(paths.candidate_parent, parent_bytes, mode=0o600)
    _write_fsync(
        paths.candidate_rule,
        (json.dumps(rule, sort_keys=True, indent=2,
                    ensure_ascii=False) + "\n").encode("utf-8"),
        mode=0o600)
    _write_fsync(paths.candidate_checkpoint, cand_bytes, mode=0o600)
    _atomic_write_json(paths.candidate_manifest, candidate_manifest)
    shutil.rmtree(temp_dir, ignore_errors=True)
    return candidate_manifest


# ---------------------------------------------------------------------------
# Health / status / summary helpers
# ---------------------------------------------------------------------------

def _candidate_verified(paths: Paths, manifest: dict | None) -> dict:
    if not isinstance(manifest, dict):
        return {"present": False, "verified": False}
    path = paths.candidate_checkpoint
    out = _candidate_manifest_summary(manifest) or {}
    out["present"] = path.is_file()
    out["verified"] = bool(
        path.is_file()
        and _sha_file(path) == str(manifest.get("candidate_sha256") or ""))
    out["parent_snapshot_present"] = paths.candidate_parent.is_file()
    out["parent_snapshot_verified"] = bool(
        paths.candidate_parent.is_file()
        and _sha_file(paths.candidate_parent)
        == str(manifest.get("parent_checkpoint_sha") or ""))
    return out


def _applied_summary(paths: Paths) -> dict | None:
    if not paths.applied.is_file():
        return None
    try:
        obj = json.loads(paths.applied.read_text(encoding="utf-8"))
    except Exception:
        return {"present": True, "verified": False}
    keys = (
        "schema", "status", "worker_state", "repair_key", "repair_status",
        "pre_apply_generation", "pre_apply_sha256", "post_apply_generation",
        "post_apply_sha256", "candidate_sha256", "rule_sha256",
        "validation_manifest_sha", "applied_at", "rolled_back_at",
        "reason", "rollback_generation", "rollback_sha256",
    )
    return {k: obj.get(k) for k in keys if k in obj}


def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None) -> dict:
    counts = asr.repair_counts(agent) if agent is not None else {}
    return {
        "schema": SUMMARY_SCHEMA,
        "version": CONTRACT_VERSION,
        "status": status,
        "state_dir": str(manifest.get("state_dir") or ""),
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": manifest.get("active_checkpoint"),
        "checkpoint_sha256": manifest.get("checkpoint_sha256"),
        "graph": manifest.get("graph"),
        "committed": bool(extra.get("committed") if extra else False),
        "idle": bool(extra.get("idle") if extra else False),
        "wall_seconds": round(float(wall_seconds), 3),
        "counts": counts,
        "run": {k: v for k, v in (extra or {}).items()
                if k not in {"committed", "idle"}},
        "privacy": {
            "raw_text_in_logs": False,
            "raw_text_in_summary": False,
            "raw_text_in_status": False,
        },
    }


def _write_health(paths: Paths, summary: dict, manifest: dict | None) -> None:
    with contextlib.suppress(Exception):
        _atomic_write_json(paths.health, {
            "schema": HEALTH_SCHEMA,
            "version": CONTRACT_VERSION,
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "state_dir": str(paths.root),
            "last_heartbeat": _now_iso(),
            "last_heartbeat_epoch": time.time(),
            "status": summary.get("status"),
            "generation": summary.get("generation"),
            "active_checkpoint": summary.get("active_checkpoint"),
            "checkpoint_sha256": summary.get("checkpoint_sha256"),
            "graph": summary.get("graph"),
            "counts": summary.get("counts"),
            "candidate": _candidate_verified(
                paths, (manifest or {}).get("candidate"))
            if manifest is not None else None,
            "stop_flag_present": paths.stop.exists(),
            "last_error": (summary.get("run") or {}).get("error"),
            "privacy": summary.get("privacy"),
        })


def _write_run_records(paths: Paths, summary: dict, manifest: dict | None
                       ) -> None:
    with contextlib.suppress(Exception):
        _atomic_write_json(paths.last_run, summary)
    _write_health(paths, summary, manifest)


# ---------------------------------------------------------------------------
# Main bounded run cycle
# ---------------------------------------------------------------------------

def _schema_contract() -> dict:
    return {
        "schema_key": f"{OBS_NODE_TYPE}|{OBS_EDGE}",
        "node_type": OBS_NODE_TYPE,
        "observation_edge": OBS_EDGE,
        "mapping_edge": MAPPING_EDGE,
        "status_key": "status",
        "pending_value": "pending",
        "connective_key": "connective",
        "question_key": "question",
        "requested_key": "requested_order",
        "reply_minted_key": "reply_minted",
        "answer_edge": ANSWER_EDGE,
        "answered_value": "answered",
        "later_requested_value": "later",
        "later_question_value": "2",
        "provenance": "observed_worker_observation_schema_contract",
    }


def _contrast_trace_specs(run_key: str, count: int) -> list[dict]:
    specs = []
    for index in range(max(2, count)):
        token = _sha_bytes(f"contrast:{run_key}:{index}".encode("utf-8"))[:8]
        events = (
            [{"id": "a", "op": "write"}, {"id": "b", "op": "append"}]
            if index % 2 == 0 else
            [{"id": "a", "op": "append"}, {"id": "b", "op": "write"}]
        )
        specs.append({
            "trace_key": f"contrast:{index}",
            "token": token,
            "events": events,
        })
    return specs


def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    if paths.stop.exists() or (worker_root / "STOP").exists():
        summary = _safe_summary(None, {}, status="stopped_by_flag",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": "STOP flag present"})
        return EXIT_STOP, summary
    paths.ensure()
    try:
        lease = WriterLease(paths)
        try:
            lease.acquire()
        except LeaseHeld as exc:
            summary = _safe_summary(None, {}, status="lease_held",
                                    wall_seconds=time.monotonic() - started,
                                    extra={"error": str(exc)})
            return EXIT_LEASE_HELD, summary
        try:
            if paths.stop.exists() or (worker_root / "STOP").exists():
                raise StopFlagged("STOP flag present after lease")
            manifest, agent = _load_or_init(paths, config)
            _cleanup_orphans(paths, manifest)
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["cycles"] = int(counters.get("cycles") or 0) + 1
            graph_changed = False
            try:
                cfg_changed = asr.configure_policy(
                    agent, observe=True, enabled=True)["changed"]
                if cfg_changed:
                    graph_changed = True
                curiosity = load_curiosity_state(
                    curiosity_root,
                    max_bytes=config.max_curiosity_checkpoint_bytes)
                snapshot = load_worker_snapshot(
                    worker_root,
                    max_bytes=config.max_worker_checkpoint_bytes)
                validation_path = Path(
                    config.validation_manifest).expanduser()
                val_manifest, manifest_sha = _load_validation_manifest(
                    validation_path, config)
                # Mechanical schema contract and verified retained diagnoses.
                if asr.project_observation_schema(
                        agent, _schema_contract())["changed"]:
                    graph_changed = True
                worker_sha = snapshot["checkpoint_sha256"]
                for diag_row in curiosity["diagnoses"]:
                    row = dict(diag_row)
                    row["curiosity_generation"] = curiosity["generation"]
                    row["curiosity_checkpoint_sha256"] = curiosity[
                        "checkpoint_sha256"]
                    row["current_worker_sha"] = worker_sha
                    row["lineage_current"] = int(
                        str(row.get("checkpoint_sha256") or "")
                        == worker_sha)
                    if asr.project_diagnosis(agent, row)["changed"]:
                        graph_changed = True
                input_digest = _sha_obj({
                    "contract": CONTRACT_VERSION,
                    "curiosity_checkpoint_sha256": curiosity[
                        "checkpoint_sha256"],
                    "worker_checkpoint_sha256": worker_sha,
                    "validation_manifest_sha": manifest_sha,
                    "diagnosis_keys": sorted(
                        d["diagnosis_key"]
                        for d in curiosity["diagnoses"]),
                })
                run_key = "run:" + input_digest[:24]
                existing = asr.has_run(agent, run_key)
                if existing is not None and str(
                        existing.get("status") or "") in TERMINAL_RUN_STATUSES:
                    summary = _safe_summary(
                        agent, manifest, status="idle",
                        wall_seconds=time.monotonic() - started,
                        extra={
                            "committed": False, "idle": True,
                            "run_key": run_key,
                            "already_terminal": existing.get("status"),
                            "forks_executed": 0,
                            "worker_checkpoint_generation":
                                snapshot["generation"],
                            "worker_checkpoint_sha256": worker_sha,
                        })
                    _write_run_records(paths, summary, manifest)
                    return EXIT_OK, summary
                if existing is None:
                    if asr.project_run(agent, {
                            "run_key": run_key,
                            "status": "pending",
                            "worker_checkpoint_sha": worker_sha,
                            "worker_generation": snapshot["generation"],
                            "validation_manifest_sha": manifest_sha,
                            "curiosity_checkpoint_sha256": curiosity[
                                "checkpoint_sha256"],
                            "input_digest": input_digest})["changed"]:
                        graph_changed = True
                    counters["runs_created"] = int(
                        counters.get("runs_created") or 0) + 1
                if _settle(agent, rounds=8, max_steps=20000) > 0:
                    graph_changed = True
                forks_executed = 0

                def _fork_budget_check() -> None:
                    if forks_executed > int(config.max_forks_per_cycle):
                        raise LimitExceeded(
                            "fork budget exceeded for one cycle")

                run_row = next(
                    (row for row in asr.run_rows(agent)
                     if row.get("run_key") == run_key), None)
                if (run_row is not None
                        and run_row.get("status") == "selected"
                        and not run_row.get("repro_status")):
                    diag_key = str(run_row.get("diagnosis_key") or "")
                    diag = next(
                        (d for d in asr.diagnosis_rows(agent)
                         if d.get("diagnosis_key") == diag_key), None)
                    repro_key = "probe:repro:" + run_key
                    obs_key = "obs:repro:" + run_key
                    evidence_text = ""
                    if diag is not None:
                        evidence_text = curiosity["evidence_text"].get(
                            str(diag.get("evidence_sha") or ""), "")
                    if evidence_text:
                        row, attrs = _probe_worker(
                            snapshot, paths, worker_root,
                            text=evidence_text, role="diagnosis_reproduction",
                            probe_key=repro_key, observation_key=obs_key,
                            run_key=run_key, diagnosis_key=diag_key)
                        forbidden = row["forbidden_effects"]
                        row["provenance"] = (
                            "diagnosis_reproduction_disposable_fork")
                    else:
                        row = {
                            "observation_key": obs_key,
                            "probe_key": repro_key,
                            "run_key": run_key,
                            "role": "diagnosis_reproduction",
                            "diagnosis_key": diag_key,
                            "trace_key": "",
                            "node_type": "",
                            "edge_type": "",
                            "observation_present": 0,
                            "status_value": "",
                            "connective_value": "",
                            "question_value": "",
                            "requested_value": "",
                            "reply_present": 0,
                            "reply_sha": "",
                            "reply_len": 0,
                            "forbidden_effects": 0,
                            "provenance": "diagnosis_evidence_missing",
                        }
                        attrs = []
                    counters["probe_forks"] = int(
                        counters.get("probe_forks") or 0) + (
                        1 if evidence_text else 0)
                    forks_executed += 1 if evidence_text else 0
                    if asr.project_observation(
                            agent, row, attrs)["changed"]:
                        graph_changed = True
                    if _settle(agent, rounds=8, max_steps=20000) > 0:
                        graph_changed = True

                run_row = next(
                    (row for row in asr.run_rows(agent)
                     if row.get("run_key") == run_key), None)
                if (run_row is not None
                        and run_row.get("status") == "selected"
                        and run_row.get("repro_status") == "reproduced"
                        and not int(run_row.get("derivation_complete") or 0)):
                    diag_key = str(run_row.get("diagnosis_key") or "")
                    trace_specs = _contrast_trace_specs(
                        run_key, int(config.max_contrast_traces))
                    for spec in trace_specs:
                        trace = _execute_trace(spec, paths)
                        trace["trace_key"] = "contrast:" + spec["trace_key"]
                        if asr.project_trace_fact(
                                agent, trace)["changed"]:
                            graph_changed = True
                        first = trace["first_label"]
                        second = trace["second_label"]
                        probes = (
                            ("before", f'In "{first} before {second}", '
                                       f'which event happened first?'),
                            ("after", f'In "{second} after {first}", '
                                      f'which event happened first?'),
                        )
                        for pindex, (conn, prompt) in enumerate(probes):
                            probe_key = (
                                f"probe:contrast:{spec['trace_key']}:{pindex}")
                            obs_key = (
                                f"obs:contrast:{spec['trace_key']}:{pindex}")
                            _fork_budget_check()
                            row, attrs = _probe_worker(
                                snapshot, paths, worker_root,
                                text=prompt, role="contrast",
                                probe_key=probe_key,
                                observation_key=obs_key,
                                run_key=run_key,
                                diagnosis_key=diag_key,
                                trace_key=trace["trace_key"])
                            counters["probe_forks"] = int(
                                counters.get("probe_forks") or 0) + 1
                            forks_executed += 1
                            if asr.project_observation(
                                    agent, row, attrs)["changed"]:
                                graph_changed = True
                    if asr.mark_run_derivation_complete(agent, run_key):
                        graph_changed = True
                    if _settle(agent, rounds=12, max_steps=30000) > 0:
                        graph_changed = True

                # Independent validation for every graph-minted frozen proposal.
                proposals = [
                    row for row in asr.proposal_rows(agent)
                    if row.get("status") == "frozen_for_validation"]
                if proposals:
                    existing_cases = {
                        (row.get("case_key"), row.get("manifest_sha"))
                        for row in asr._rows(agent, asr.VCASE_TYPE)}
                    prepared, validation_traces = _prepare_validation_cases(
                        val_manifest, manifest_sha, paths)
                    case_meta_needed = [
                        case for case in prepared
                        if (case["case_key"], manifest_sha)
                        not in existing_cases]
                    for trace in validation_traces:
                        trace["trace_key"] = "val:" + str(
                            trace.get("trace_key") or "")
                        if asr.project_trace_fact(
                                agent, trace)["changed"]:
                            graph_changed = True
                    for case in prepared:
                        if (case["case_key"], manifest_sha) not in \
                                existing_cases:
                            if _project_validation_case_meta(
                                    agent, case)["changed"]:
                                graph_changed = True
                    parent_baselines: dict[str, dict] = {}
                    for case in prepared:
                        _fork_budget_check()
                        meta = dict(case)
                        meta["expected_surface"] = case["expected_surface"]
                        parent_row = _run_case_fork(
                            snapshot, paths, worker_root, case,
                            install=None, arm_key="parent", baseline=None)
                        parent_row["manifest_sha"] = manifest_sha
                        parent_baselines[case["case_key"]] = {
                            "reply_present": parent_row["reply_present"],
                            "reply_sha": parent_row["reply_sha"],
                            "route": parent_row["route"],
                            "forbidden_effects": parent_row[
                                "forbidden_effects"],
                            "rules_after": parent_row.get(
                                "_rules_after", []),
                        }
                        if asr.project_validation_result(
                                agent, parent_row)["changed"]:
                            graph_changed = True
                        counters["validation_forks"] = int(
                            counters.get("validation_forks") or 0) + 1
                        forks_executed += 1
                        if forks_executed > int(config.max_forks_per_cycle):
                            raise LimitExceeded(
                                "fork budget exceeded in validation")
                    mappings_all = asr.mapping_rows(agent)
                    for proposal in proposals:
                        prop_key = str(proposal.get("proposal_key") or "")
                        kind = str(proposal.get("mapping_kind") or "")
                        mappings = [
                            m for m in mappings_all
                            if m.get("kind") == kind
                            and m.get("status") in {"proposed", "adopted"}]
                        if not mappings:
                            continue
                        rule = json.loads(str(proposal.get("rule_json") or ""))
                        install = {
                            "rule": rule,
                            "mappings": mappings,
                            "mapping_status": "adopted",
                            "proposal_key": prop_key,
                            "proposal_kind": str(proposal.get("kind") or ""),
                        }
                        for case in prepared:
                            _fork_budget_check()
                            baseline = parent_baselines.get(
                                case["case_key"], {})
                            cand_row = _run_case_fork(
                                snapshot, paths, worker_root, case,
                                install=install, arm_key=prop_key,
                                baseline=baseline)
                            cand_row["manifest_sha"] = manifest_sha
                            if asr.project_validation_result(
                                    agent, cand_row)["changed"]:
                                graph_changed = True
                            counters["validation_forks"] = int(
                                counters.get("validation_forks") or 0) + 1
                            forks_executed += 1
                    if _settle(agent, rounds=12, max_steps=30000) > 0:
                        graph_changed = True

                # Persist candidate executable graph if adopted repair exists.
                candidate_manifest = None
                if _settle(agent, rounds=10, max_steps=20000) > 0:
                    graph_changed = True
                adopted_now = [r for r in asr.adopted_rows(agent)
                               if r.get("status") in {"adopted",
                                                      "withdrawn"}]
                if adopted_now:
                    if _settle(agent, rounds=10, max_steps=20000) > 0:
                        graph_changed = True
                    existing_cand = manifest.get("candidate")
                    need_build = True
                    if (isinstance(existing_cand, dict)
                            and existing_cand.get("repair_key")
                            == adopted_now[-1].get("repair_key")
                            and existing_cand.get("repair_status")
                            == adopted_now[-1].get("status")
                            and paths.candidate_manifest.is_file()):
                        try:
                            disk_cand = json.loads(
                                paths.candidate_manifest.read_text(
                                    encoding="utf-8"))
                            need_build = not (
                                disk_cand.get("repair_status")
                                == adopted_now[-1].get("status")
                                and disk_cand.get("repair_key")
                                == adopted_now[-1].get("repair_key")
                                and paths.candidate_checkpoint.is_file()
                                and _sha_file(paths.candidate_checkpoint)
                                == disk_cand.get("candidate_sha256"))
                        except Exception:
                            need_build = True
                    if need_build:
                        candidate_manifest = build_candidate_checkpoint(
                            paths, agent, snapshot, config=config,
                            reason="adoption_cycle")
                        counters["candidate_builds"] = int(
                            counters.get("candidate_builds") or 0) + 1
                        graph_changed = True
                    else:
                        candidate_manifest = disk_cand
                else:
                    if manifest.get("candidate") is not None:
                        _remove_candidate_files(paths)

                if _settle(agent, rounds=8, max_steps=20000) > 0:
                    graph_changed = True
                _fault(config, "after_validation_before_commit")
                graph_stats = _graph_stats(agent)
                manifest_changed = (
                    graph_changed
                    or counters.get("runs_created") !=
                    int((manifest.get("counters") or {}).get("runs_created")
                        or 0))
                committed = False
                if manifest_changed:
                    if paths.stop.exists() or (
                            worker_root / "STOP").exists():
                        raise StopFlagged("STOP present before commit")
                    counters["commits"] = int(
                        counters.get("commits") or 0) + 1
                    manifest = dict(manifest)
                    manifest["counters"] = counters
                    manifest["candidate"] = (
                        _candidate_manifest_summary(candidate_manifest)
                        if candidate_manifest is not None
                        else manifest.get("candidate"))
                    manifest = _commit_generation(
                        agent, paths, manifest, config=config,
                        label="bounded_self_repair_cycle",
                        phase="cycle")
                    committed = True
                    if candidate_manifest is not None:
                        # Keep candidate manifest's source generation aligned.
                        try:
                            updated = json.loads(
                                paths.candidate_manifest.read_text(
                                    encoding="utf-8"))
                            updated["source_state_generation"] = int(
                                manifest["generation"])
                            _atomic_write_json(
                                paths.candidate_manifest, updated)
                            manifest["candidate"] = (
                                _candidate_manifest_summary(updated))
                        except Exception:
                            pass
                    _atomic_write_json(paths.commit, manifest)
                else:
                    manifest["counters"] = counters
                final_run = next(
                    (row for row in asr.run_rows(agent)
                     if row.get("run_key") == run_key), None)
                summary = _safe_summary(
                    agent, manifest,
                    status=("committed" if committed else "idle"),
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "committed": committed,
                        "idle": not committed,
                        "run_key": run_key,
                        "run": final_run,
                        "forks_executed": forks_executed,
                        "validation_cases": len(
                            asr._rows(agent, asr.VCASE_TYPE)),
                        "derived_proposals": [
                            {"proposal_key": p.get("proposal_key"),
                             "kind": p.get("kind"),
                             "status": p.get("status"),
                             "rule_sha": p.get("rule_sha")}
                            for p in asr.proposal_rows(agent)],
                        "adopted_repairs": [
                            {"repair_key": a.get("repair_key"),
                             "status": a.get("status"),
                             "rule_sha": a.get("rule_sha")}
                            for a in asr.adopted_rows(agent)],
                        "rejections": asr.rejection_rows(agent),
                        "candidate": _candidate_verified(
                            paths, manifest.get("candidate")),
                        "worker_checkpoint_generation":
                            snapshot["generation"],
                        "worker_checkpoint_sha256": worker_sha,
                        "curiosity_checkpoint_sha256": curiosity[
                            "checkpoint_sha256"],
                    })
                summary["state_dir"] = str(paths.root)
                _write_run_records(paths, summary, manifest)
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
    except RollbackFailed as exc:
        summary = _safe_summary(None, {}, status="candidate_failed",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return EXIT_ROLLBACK, summary
    except RepairError as exc:
        summary = _safe_summary(None, {}, status="error",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return int(getattr(exc, "exit_code", EXIT_ERROR)), summary


# ---------------------------------------------------------------------------
# Operator controls: repair withdrawal/restoration, rollback, worker apply
# ---------------------------------------------------------------------------

def apply_control(config: Config, *, action: str, repair_key: str) -> dict:
    if action not in {"withdraw", "restore"}:
        raise RepairError("control action must be withdraw or restore")
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    if paths.stop.exists() or (worker_root / "STOP").exists():
        raise StopFlagged("STOP flag present; refusing control")
    paths.ensure()
    with WriterLease(paths):
        manifest, agent = _load_or_init(paths, config)
        try:
            asr.configure_policy(agent, observe=True, enabled=True)
            adopted = [r for r in asr.adopted_rows(agent)
                       if str(r.get("repair_key") or "") == str(repair_key)]
            if not adopted:
                raise RepairError(
                    f"adopted repair not found: {repair_key}")
            before_status = str(adopted[0].get("status") or "")
            if action == "withdraw" and before_status == "withdrawn":
                raise RepairError("repair already withdrawn")
            if action == "restore" and before_status == "adopted":
                raise RepairError("repair already adopted")
            projected = asr.project_control_event(
                agent, action=action, target_repair_key=repair_key)
            _settle(agent, rounds=10, max_steps=20000)
            after = [r for r in asr.adopted_rows(agent)
                     if str(r.get("repair_key") or "") == str(repair_key)]
            if not after:
                raise RepairError("repair disappeared after control")
            after_status = str(after[0].get("status") or "")
            wanted = "withdrawn" if action == "withdraw" else "adopted"
            if after_status != wanted:
                raise RepairError(
                    f"control did not reach {wanted} (status={after_status})")
            snapshot = load_worker_snapshot(
                worker_root,
                max_bytes=config.max_worker_checkpoint_bytes)
            # Prefer stored parent snapshot via candidate manifest; the worker
            # snapshot only needs to be readable/verified, not equal to parent.
            candidate_manifest = build_candidate_checkpoint(
                paths, agent, snapshot,
                config=config, reason=f"control_{action}")
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["controls_applied"] = int(
                counters.get("controls_applied") or 0) + 1
            counters["commits"] = int(counters.get("commits") or 0) + 1
            manifest = dict(manifest)
            manifest["counters"] = counters
            manifest["candidate"] = (
                _candidate_manifest_summary(candidate_manifest)
                if candidate_manifest is not None else None)
            manifest = _commit_generation(
                agent, paths, manifest, config=config,
                label=f"control_{action}_{repair_key[:24]}",
                phase="control")
            summary = _safe_summary(
                agent, manifest, status="control_applied",
                wall_seconds=0.0,
                extra={
                    "action": action,
                    "repair_key": repair_key,
                    "before_status": before_status,
                    "after_status": after_status,
                    "control_event": projected,
                    "candidate": _candidate_verified(
                        paths, manifest.get("candidate")),
                })
            summary["state_dir"] = str(paths.root)
            _write_health(paths, summary, manifest)
            return summary
        finally:
            with contextlib.suppress(Exception):
                agent.close()


class _RepairWorkerPaths(worker_mod.Paths):
    """Include the repair STOP in the worker's own pre-publication checks."""

    def __init__(self, root: Path, paths: Paths) -> None:
        super().__init__(root)
        self.repair_stop = paths.stop

    @property
    def stop(self) -> Path:
        return self.repair_stop if self.repair_stop.exists() else super().stop


def _check_worker_stop(paths: Paths, wpaths: worker_mod.Paths) -> None:
    if paths.stop.exists() or wpaths.stop.exists():
        raise StopFlagged("STOP flag present; refusing worker mutation")


def _application_nodes(agent: Any, key: str) -> list[dict]:
    rows = []
    for node in agent.s.nodes("RepairApplication"):
        if agent.s.has_node(node):
            attrs = agent.s.node(node).get("attrs") or {}
            if attrs.get("repair_key") == key:
                rows.append(attrs)
    return rows


def _verify_application_graph(agent: Any, intent: dict) -> dict:
    expected = {
        "status": "applied", "provenance": "autonomous_self_repair_application",
        "parent_checkpoint_sha": intent["pre_apply_sha256"],
        "rule_sha256": intent.get("rule_sha256"),
        "validation_manifest_sha": intent.get("validation_manifest_sha"),
    }
    rows = _application_nodes(agent, intent["repair_key"])
    if len(rows) != 1 or any(rows[0].get(k) != v for k, v in expected.items()):
        raise RollbackFailed("worker graph repair provenance mismatch")
    return rows[0]


def _active_receipt(paths: Paths, wpaths: worker_mod.Paths) -> dict:
    if not paths.applied.is_file() or paths.applied.is_symlink():
        raise StaleBase("missing application receipt")
    try:
        applied = json.loads(paths.applied.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StaleBase("invalid application receipt") from exc
    if (not isinstance(applied, dict) or applied.get("status") != "applied"
            or applied.get("schema") != APPLIED_SCHEMA
            or applied.get("worker_state") != str(wpaths.root)
            or applied.get("repair_state") != str(paths.root)):
        raise StaleBase("no matching active application for this worker")
    return applied


def _worker_receipt(paths: Paths, wpaths: worker_mod.Paths, worker: dict,
                    agent: Any) -> dict:
    """Reconstruct only from the original committed application generation."""
    intent = worker.get("self_repair_intent")
    if not isinstance(intent, dict):
        raise RollbackFailed("worker has no recoverable repair intent")
    pre = intent.get("pre_apply_generation")
    if (intent.get("schema") != APPLIED_SCHEMA or not intent.get("repair_key")
            or intent.get("worker_state") != str(wpaths.root)
            or intent.get("repair_state") != str(paths.root)
            or type(pre) is not int or pre <= 0
            or intent.get("post_apply_generation") != pre + 1
            or worker.get("generation") != pre + 1
            or worker.get("phase") != "repair_application"
            or worker.get("label") != f"autonomous_self_repair:{_sha_obj(intent)}"
            or intent.get("cursor_preserved") != worker.get("cursor")):
        raise StaleBase("worker is not at the recorded repair generation")
    for generation, digest in ((pre, intent.get("pre_apply_sha256")),
                               (pre + 1, worker.get("checkpoint_sha256"))):
        snaps = [s for s in worker["snapshots"] if s.get("generation") == generation]
        if not digest or len(snaps) != 1 or snaps[0].get("sha256") != digest:
            raise RollbackFailed("worker repair snapshot mismatch")
    _verify_application_graph(agent, intent)
    return {**intent, "operation_id": _sha_obj(intent), "status": "applied",
            "post_apply_sha256": worker["checkpoint_sha256"]}


def _publish_receipt(paths: Paths, manifest: dict, receipt: dict) -> None:
    # The worker commit is authoritative. Either secondary write may be retried.
    if manifest.get("applied") != receipt:
        counters = dict(manifest.get("counters") or _initial_counters())
        field = ("worker_rollbacks" if receipt["status"] == "rolled_back"
                 else "repair_applications")
        counters[field] = int(counters.get(field) or 0) + 1
        _atomic_write_json(paths.commit, {**manifest, "applied": receipt,
                                          "counters": counters})
    _atomic_write_json(paths.applied, receipt)


def apply_to_worker(config: Config, *, repair_key: str,
                    reason: str = "") -> dict:
    """Guarded explicit integration into an independent-worker state.

    Requires fresh base (worker checkpoint sha == candidate parent sha),
    refuses under STOP, takes the worker writer lease, preserves cursor /
    ledger / validation cases / counters, and records pre-apply snapshot
    generation for immediate rollback. Later intake requires withdrawal
    or replay on the advanced graph.
    """
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    if paths.stop.exists() or (worker_root / "STOP").exists():
        raise StopFlagged("STOP flag present; refusing worker application")
    paths.ensure()
    with WriterLease(paths):
        manifest, agent = _load_or_init(paths, config)
        try:
            adopted = [r for r in asr.adopted_rows(agent)
                       if str(r.get("repair_key") or "") == str(repair_key)]
            if not adopted:
                raise RepairError(f"adopted repair not found: {repair_key}")
            repair = adopted[0]
            if str(repair.get("status") or "") != "adopted":
                raise RepairError(
                    "repair is not in adopted status; restore it first")
            candidate = _candidate_verified(paths, manifest.get("candidate"))
            if not candidate.get("present") or not candidate.get("verified"):
                raise RepairError("verified candidate checkpoint missing")
            if str(candidate.get("repair_key") or "") != repair_key:
                raise RepairError("candidate repair key mismatch")
            parent_sha = str(candidate.get("parent_checkpoint_sha") or "")
            if candidate.get("worker_state") != str(worker_root):
                raise StaleBase("candidate worker identity missing or mismatched")
            wpaths = _RepairWorkerPaths(worker_root, paths)
            try:
                wlease = worker_mod.WriterLease(wpaths)
                wlease.acquire()
            except worker_mod.LeaseHeld as exc:
                raise LeaseHeld(str(exc)) from exc
            wagent = None
            try:
                _check_worker_stop(paths, wpaths)
                wmanifest = worker_mod._load_commit(wpaths)
                if wmanifest is None:
                    raise StateCorrupt("no committed worker state")
                worker_mod._validate_commit_manifest(wmanifest)
                # Already-applied detection (idempotent read of active graph).
                wagent = worker_mod._verify_checkpoint(
                    wpaths, wmanifest, load=True,
                    max_checkpoint_bytes=config.max_worker_checkpoint_bytes)
                rule = _validate_generated_rule(
                    repair.get("rule_json"))
                installed = asr.installed_mapping_rows(agent, repair_key)
                if not installed:
                    raise RepairError("adopted repair has no mappings")
                repair_info = installed[0]
                mappings = repair_info.get("mappings") or []
                if (candidate.get("rule_sha256") != _sha_obj(rule)
                        or candidate.get("validation_manifest_sha") !=
                        repair_info.get("validation_manifest_sha")
                        or repair_info.get("parent_checkpoint_sha") != parent_sha):
                    raise RepairError("candidate provenance mismatch")
                existing_rule_names = {
                    str(r.get("name") or "")
                    for r in wagent.inner.export_rules()
                    if isinstance(r, dict)}
                if _application_nodes(wagent, repair_key):
                    receipt = _worker_receipt(paths, wpaths, wmanifest, wagent)
                    if (receipt["pre_apply_sha256"] != parent_sha
                            or receipt["pre_apply_generation"] != candidate.get("parent_generation")
                            or rule["name"] not in existing_rule_names
                            or any(receipt.get(k) != candidate.get(k) for k in (
                                "repair_key", "rule_sha256", "candidate_sha256",
                                "validation_manifest_sha"))):
                        raise RepairError("committed application differs from candidate")
                    _check_worker_stop(paths, wpaths)
                    _publish_receipt(paths, manifest, receipt)
                    return {
                        **receipt,
                        "status": "already_applied",
                        "worker_state": str(worker_root),
                        "repair_key": repair_key,
                        "worker_generation": int(
                            wmanifest.get("generation") or 0),
                        "worker_checkpoint_sha256": str(
                            wmanifest.get("checkpoint_sha256") or ""),
                    }
                if rule["name"] in existing_rule_names:
                    raise RepairError(
                        "worker already has a rule with the generated name "
                        "but no matching repair provenance; refusing")
                current_sha = str(wmanifest.get("checkpoint_sha256") or "")
                if (current_sha != parent_sha or wmanifest["generation"] !=
                        candidate.get("parent_generation")):
                    raise StaleBase(
                        "worker checkpoint advanced past validated parent; "
                        "rerun self-repair on the fresh base before applying")
                _install_candidate_graph(
                    wagent, rule=rule, mappings=mappings,
                    mapping_status="adopted", repair_key=repair_key,
                    validation_manifest_sha=str(
                        repair_info.get("validation_manifest_sha") or ""),
                    parent_checkpoint_sha=parent_sha)
                counters = dict(wmanifest.get("counters") or {})
                counters["commits"] = int(counters.get("commits") or 0) + 1
                counters["repair_applications"] = int(
                    counters.get("repair_applications") or 0) + 1
                intent = {
                    "schema": APPLIED_SCHEMA,
                    "version": CONTRACT_VERSION,
                    "repair_state": str(paths.root),
                    "worker_state": str(worker_root),
                    "repair_key": repair_key,
                    "repair_status": "adopted",
                    "candidate_sha256": candidate.get("candidate_sha256"),
                    "rule_sha256": candidate.get("rule_sha256"),
                    "validation_manifest_sha": candidate.get(
                        "validation_manifest_sha"),
                    "pre_apply_generation": int(
                        wmanifest.get("generation") or 0),
                    "pre_apply_sha256": current_sha,
                    "post_apply_generation": wmanifest["generation"] + 1,
                    "cursor_preserved": dict(wmanifest.get("cursor") or {}),
                    "applied_at": _now_iso(),
                    "reason": str(reason or "")[:200],
                }
                _check_worker_stop(paths, wpaths)
                new_manifest = worker_mod._commit_generation(
                    wagent, wpaths, {**wmanifest, "self_repair_intent": intent},
                    phase="repair_application", cursor=intent["cursor_preserved"],
                    ledger=wmanifest.get("ledger") or {},
                    validation_cases=list(wmanifest.get("validation_cases") or []),
                    counters=counters, config=worker_mod.Config(
                        state=wpaths.root, max_checkpoint_bytes=config.max_worker_checkpoint_bytes),
                    label=f"autonomous_self_repair:{_sha_obj(intent)}")
                with contextlib.closing(worker_mod._verify_checkpoint(
                        wpaths, new_manifest, load=True,
                        max_checkpoint_bytes=config.max_worker_checkpoint_bytes)) as verified:
                    applied = _worker_receipt(paths, wpaths, new_manifest, verified)
                _publish_receipt(paths, manifest, applied)
                return applied
            except worker_mod.StopFlagged as exc:
                raise StopFlagged(str(exc)) from exc
            except worker_mod.LimitExceeded as exc:
                raise LimitExceeded(str(exc)) from exc
            finally:
                if wagent is not None:
                    with contextlib.suppress(Exception):
                        wagent.close()
                wlease.release()
        finally:
            with contextlib.suppress(Exception):
                agent.close()


def _recover_worker_rollback(paths: Paths, wpaths: worker_mod.Paths,
                             worker: dict, applied: dict, max_checkpoint_bytes: int) -> dict:
    """Complete secondary writes after native rollback already committed."""
    intent = worker.get("self_repair_intent")
    rollback = worker.get("rollback") or {}
    post = applied.get("post_apply_generation")
    if (not isinstance(intent, dict) or type(post) is not int
            or worker.get("generation") != post + 1
            or applied.get("operation_id") != _sha_obj(intent)
            or applied.get("post_apply_generation") != intent.get("post_apply_generation")
            or any(applied.get(k) != v for k, v in intent.items())
            or intent.get("repair_state") != str(paths.root)
            or intent.get("worker_state") != str(wpaths.root)
            or worker.get("checkpoint_sha256") != intent.get("pre_apply_sha256")
            or rollback.get("target_sha256") != intent.get("pre_apply_sha256")
            or rollback.get("target_generation") != intent.get("pre_apply_generation")
            or worker.get("cursor") != intent.get("cursor_preserved")
            or not any(s.get("generation") == post
                       and s.get("sha256") == applied.get("post_apply_sha256")
                       and s.get("label") == f"autonomous_self_repair:{_sha_obj(intent)}"
                       for s in worker["snapshots"])):
        raise StaleBase("worker rollback does not match repair application")
    worker_mod._verify_checkpoint(wpaths, worker, load=False,
                                  max_checkpoint_bytes=max_checkpoint_bytes)
    return {**applied, "status": "rolled_back", "rolled_back_at": rollback["at"],
            "rollback_generation": worker["generation"],
            "rollback_sha256": worker["checkpoint_sha256"],
            "rollback_reason": str(rollback.get("reason") or "")[:200]}


def rollback_worker(config: Config, *, reason: str = "") -> dict:
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    if paths.stop.exists() or (worker_root / "STOP").exists():
        raise StopFlagged("STOP flag present; refusing worker rollback")
    wpaths = _RepairWorkerPaths(worker_root, paths)
    paths.ensure()
    try:
        with WriterLease(paths):
            _check_worker_stop(paths, wpaths)
            manifest = _load_commit(paths)
            if not manifest:
                raise RollbackFailed("missing repair commit")
            applied = _active_receipt(paths, wpaths)
            with worker_mod.WriterLease(wpaths):
                _check_worker_stop(paths, wpaths)
                worker = worker_mod._load_commit(wpaths)
                if not worker:
                    raise RollbackFailed("missing worker commit")
                if worker.get("phase") == "rollback":
                    recovered = _recover_worker_rollback(
                        paths, wpaths, worker, applied, config.max_worker_checkpoint_bytes)
                    if manifest.get("applied") not in (applied, recovered):
                        raise RollbackFailed("repair manifest does not match rollback")
                    _publish_receipt(paths, manifest, recovered)
                    return {**recovered, "rollback": worker["rollback"],
                            "evidence_preserved": True, "recovered": True}
                if applied != manifest.get("applied"):
                    raise RollbackFailed("repair manifest does not match receipt")
                with contextlib.closing(worker_mod._verify_checkpoint(
                        wpaths, worker, load=True,
                        max_checkpoint_bytes=config.max_worker_checkpoint_bytes)) as agent:
                    if _worker_receipt(paths, wpaths, worker, agent) != applied:
                        raise RollbackFailed("application receipt differs from worker")
            # rollback_state takes its own non-reentrant lease. Its three
            # comparisons fence any writer in the gap after the provenance check.
            _check_worker_stop(paths, wpaths)
            result = worker_mod.rollback_state(
                wpaths, to_generation=applied["pre_apply_generation"],
                expected_current_generation=applied["post_apply_generation"],
                expected_current_sha256=applied["post_apply_sha256"],
                expected_target_sha256=applied["pre_apply_sha256"],
                config=worker_mod.Config(
                    state=wpaths.root, max_checkpoint_bytes=config.max_worker_checkpoint_bytes),
                reason=reason)
            _publish_receipt(paths, manifest, {
                **applied, "status": "rolled_back", "rolled_back_at": result["rollback"]["at"],
                "rollback_generation": result["new_generation"],
                "rollback_sha256": result["new_checkpoint_sha256"],
                "rollback_reason": str(reason or "")[:200],
            })
    except worker_mod.LeaseHeld as exc:
        raise LeaseHeld(str(exc)) from exc
    except worker_mod.LimitExceeded as exc:
        raise LimitExceeded(str(exc)) from exc
    except (worker_mod.RollbackFailed, worker_mod.StateCorrupt) as exc:
        raise RollbackFailed(str(exc)) from exc
    except worker_mod.StopFlagged as exc:
        raise StopFlagged(str(exc)) from exc
    return {
        "schema": APPLIED_SCHEMA,
        "version": CONTRACT_VERSION,
        "status": "rolled_back",
        "worker_state": str(worker_root),
        "repair_key": applied.get("repair_key"),
        "rollback": result,
        "evidence_preserved": True,
    }


def worker_control(config: Config, *, action: str,
                   repair_key: str, reason: str = "") -> dict:
    if action not in {"withdraw", "restore"}:
        raise RepairError("worker control action must be withdraw or restore")
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    if paths.stop.exists() or (worker_root / "STOP").exists():
        raise StopFlagged("STOP flag present; refusing worker control")
    wpaths = _RepairWorkerPaths(worker_root, paths)
    _active_receipt(paths, wpaths)  # no lease files in a wrongly selected root
    with WriterLease(paths):
        applied = _active_receipt(paths, wpaths)
        if (applied.get("repair_key") != repair_key
                or (_load_commit(paths) or {}).get("applied") != applied):
            raise StaleBase("worker control differs from the committed receipt")
        try:
            with worker_mod.WriterLease(wpaths):
                _check_worker_stop(paths, wpaths)
                worker = worker_mod._load_commit(wpaths)
                if not worker:
                    raise StateCorrupt("no committed worker state")
                intent = worker.get("self_repair_intent")
                # Selective withdrawal preserves later intake. It still needs
                # the exact operation and installed rule in this worker.
                if (not isinstance(intent, dict)
                        or applied.get("operation_id") != _sha_obj(intent)
                        or any(applied.get(k) != v for k, v in intent.items())
                        or type(intent.get("post_apply_generation")) is not int
                        or worker["generation"] < intent["post_apply_generation"]):
                    raise StaleBase("worker control application mismatch")
                with contextlib.closing(worker_mod._verify_checkpoint(
                        wpaths, worker, load=True,
                        max_checkpoint_bytes=config.max_worker_checkpoint_bytes)) as agent:
                    if (worker["generation"] == intent["post_apply_generation"]
                            and _worker_receipt(paths, wpaths, worker, agent) != applied):
                        raise StaleBase("worker control receipt mismatch")
                    application = _verify_application_graph(agent, intent)
                    return _control_mappings(
                        wpaths, worker, agent, application, action, repair_key, reason,
                        max_checkpoint_bytes=config.max_worker_checkpoint_bytes)
        except worker_mod.LeaseHeld as exc:
            raise LeaseHeld(str(exc)) from exc
        except worker_mod.StopFlagged as exc:
            raise StopFlagged(str(exc)) from exc
        except worker_mod.StateCorrupt as exc:
            raise StateCorrupt(str(exc)) from exc
        except worker_mod.LimitExceeded as exc:
            raise LimitExceeded(str(exc)) from exc


def _control_mappings(wpaths: worker_mod.Paths, wmanifest: dict, wagent: Any,
                      application: dict, action: str, repair_key: str, reason: str,
                      *, max_checkpoint_bytes: int) -> dict:
    """Publish a mapping-only change while holding both writer leases."""
    wanted = "withdrawn" if action == "withdraw" else "adopted"
    changed = matched = 0
    for node in list(wagent.s.nodes("DerivedAnswerMapping")):
        if not wagent.s.has_node(node):
            continue
        attrs = wagent.s.node(node).get("attrs") or {}
        if str(attrs.get("repair_key") or "") != str(repair_key):
            continue
        matched += 1
        if str(attrs.get("status") or "") != wanted:
            wagent.inner.set_attr(node, "status", wanted)
            changed += 1
    if not matched or matched != application.get("mapping_count"):
        raise StaleBase("installed mapping count differs from application")
    if changed == 0:
        raise RepairError(
            "no installed repair mappings need this control change")
    counters = dict(wmanifest.get("counters") or {})
    counters["commits"] = int(counters.get("commits") or 0) + 1
    new_manifest = worker_mod._commit_generation(
        wagent, wpaths, wmanifest,
        phase=("repair_withdraw" if action == "withdraw"
               else "repair_restore"),
        cursor=dict(wmanifest.get("cursor") or {}),
        ledger=wmanifest.get("ledger") or {},
        validation_cases=list(
            wmanifest.get("validation_cases") or []),
        counters=counters,
        config=worker_mod.Config(state=wpaths.root, max_checkpoint_bytes=max_checkpoint_bytes),
        label=f"worker_control_{action}:{repair_key[:40]}")
    verify_agent = worker_mod._verify_checkpoint(
        wpaths, new_manifest, load=True, max_checkpoint_bytes=max_checkpoint_bytes)
    verify_agent.close()
    return {
        "schema": APPLIED_SCHEMA,
        "version": CONTRACT_VERSION,
        "status": f"worker_{action}",
        "worker_state": str(wpaths.root),
        "repair_key": repair_key,
        "changed_mappings": changed,
        "new_generation": int(new_manifest.get("generation") or 0),
        "new_checkpoint_sha256": str(
            new_manifest.get("checkpoint_sha256") or ""),
        "reason": str(reason or "")[:200],
        "evidence_preserved": True,
    }


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False,
                 worker_state: str = DEFAULT_WORKER_STATE,
                 curiosity_state: str = DEFAULT_CURIOSITY_STATE) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present")
    manifest = _load_commit(paths)
    if manifest is None:
        raise StateCorrupt("no committed self-repair state")
    agent = _verify_checkpoint(paths, manifest, load=verify_load) \
        if verify_load else None
    try:
        counts = asr.repair_counts(agent) if agent is not None else {}
        graph = (_graph_stats(agent) if agent is not None
                 else manifest.get("graph"))
        if agent is not None:
            diagnoses = asr.diagnosis_rows(agent)
            mappings = asr.mapping_rows(agent)
            proposals = [
                {k: v for k, v in row.items() if k != "rule_json"}
                for row in asr.proposal_rows(agent)]
            adopted = [
                {k: v for k, v in row.items() if k != "rule_json"}
                for row in asr.adopted_rows(agent)]
            rejections = asr.rejection_rows(agent)
            runs = asr.run_rows(agent)
            controls = asr.control_rows(agent)
            traces = asr.trace_rows(agent)
        else:
            diagnoses = mappings = proposals = adopted = []
            rejections = runs = controls = traces = []
        lease_active, lease_holder = _lease_active(paths)
        candidate = _candidate_verified(paths, manifest.get("candidate"))
        if verify_load and candidate.get("present"):
            try:
                cand_agent = WorldAdapter.load(
                    str(paths.candidate_checkpoint))
                try:
                    candidate["loadable"] = True
                    candidate["loaded_graph"] = _graph_stats(cand_agent)
                finally:
                    cand_agent.close()
            except Exception:
                candidate["loadable"] = False
        worker_root = Path(worker_state).expanduser().resolve()
        curiosity_root = Path(curiosity_state).expanduser().resolve()
        return {
            "schema": STATUS_SCHEMA,
            "version": CONTRACT_VERSION,
            "status": "ok",
            "state_dir": str(paths.root),
            "generation": int(manifest.get("generation") or 0),
            "active_checkpoint": manifest.get("active_checkpoint"),
            "checkpoint_sha256": manifest.get("checkpoint_sha256"),
            "checkpoint_bytes": manifest.get("checkpoint_bytes"),
            "graph": graph,
            "counts": counts,
            "runs": runs,
            "diagnoses": diagnoses,
            "mappings": mappings,
            "contrast_cases": asr.contrast_rows(agent)
            if agent is not None else [],
            "traces": traces,
            "proposals": proposals,
            "adopted_repairs": adopted,
            "rejections": rejections,
            "controls": controls,
            "candidate": candidate,
            "applied": _applied_summary(paths),
            "verify_load": bool(verify_load),
            "lease_active": lease_active,
            "lease_holder": lease_holder,
            "stop": {
                "self": paths.stop.exists(),
                "worker": (worker_root / "STOP").exists(),
                "curiosity": (curiosity_root / "STOP").exists(),
            },
            "privacy": {
                "raw_text_in_status": False,
                "raw_text_in_logs": False,
                "raw_text_in_report": False,
            },
        }
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=str(args.state),
        curiosity_state=str(args.curiosity_state),
        worker_state=str(args.worker_state),
        validation_manifest=str(args.validation_manifest),
        interval=float(getattr(args, "interval", 1.0)),
        once=bool(getattr(args, "once", False)),
        max_cycles=getattr(args, "max_cycles", None),
        max_nodes=int(getattr(args, "max_nodes", 100_000)),
        max_checkpoint_bytes=int(
            getattr(args, "max_checkpoint_bytes", 64 * 1024 * 1024)),
        max_worker_checkpoint_bytes=int(
            getattr(args, "max_worker_checkpoint_bytes",
                    64 * 1024 * 1024)),
        max_curiosity_checkpoint_bytes=int(
            getattr(args, "max_curiosity_checkpoint_bytes",
                    64 * 1024 * 1024)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
        max_validation_cases=int(
            getattr(args, "max_validation_cases", 64)),
        max_contrast_traces=int(
            getattr(args, "max_contrast_traces", 2)),
        max_forks_per_cycle=int(
            getattr(args, "max_forks_per_cycle", 128)),
        fault=str(getattr(args, "fault", "") or ""),
    )


def _add_state_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--validation-manifest",
                        default=DEFAULT_VALIDATION_MANIFEST)


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-cycles", type=int, default=None)
    parser.add_argument("--max-nodes", type=int, default=100_000)
    parser.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-worker-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-curiosity-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-snapshots", type=int, default=8)
    parser.add_argument("--max-validation-cases", type=int, default=64)
    parser.add_argument("--max-contrast-traces", type=int, default=2)
    parser.add_argument("--max-forks-per-cycle", type=int, default=128)
    parser.add_argument("--fault", default="")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ocelot autonomous self-repair from retained diagnoses")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init")
    _add_state_args(p_init)

    p_run = sub.add_parser("run")
    _add_state_args(p_run)
    _add_run_args(p_run)

    p_status = sub.add_parser("status")
    _add_state_args(p_status)
    p_status.add_argument("--verify-load", action="store_true")

    p_health = sub.add_parser("health")
    _add_state_args(p_health)
    p_health.add_argument("--verify-load", action="store_true")

    p_control = sub.add_parser("control")
    _add_state_args(p_control)
    p_control.add_argument("--action", required=True,
                           choices=("withdraw", "restore"))
    p_control.add_argument("--repair-key", required=True)

    p_rollback = sub.add_parser("rollback")
    _add_state_args(p_rollback)
    p_rollback.add_argument("--to-generation", type=int, required=True)
    p_rollback.add_argument("--reason", default="")
    p_rollback.add_argument("--max-snapshots", type=int, default=8)

    p_apply = sub.add_parser("apply-worker")
    _add_state_args(p_apply)
    p_apply.add_argument("--repair-key", required=True)
    p_apply.add_argument("--reason", default="")

    p_rbw = sub.add_parser("rollback-worker")
    _add_state_args(p_rbw)
    p_rbw.add_argument("--reason", default="")

    p_wc = sub.add_parser("worker-control")
    _add_state_args(p_wc)
    p_wc.add_argument("--action", required=True,
                      choices=("withdraw", "restore"))
    p_wc.add_argument("--repair-key", required=True)
    p_wc.add_argument("--reason", default="")

    args = parser.parse_args(argv)
    config = _config_from_args(args)
    paths = Paths(config.state)
    try:
        if args.command == "init":
            if paths.stop.exists():
                raise StopFlagged("STOP flag present")
            paths.ensure()
            with WriterLease(paths):
                manifest = initialize_state(paths, config)
            print(json.dumps({
                "schema": "ocelot.self_repair_init.v1",
                "status": "initialized",
                "state_dir": str(paths.root),
                "generation": manifest.get("generation"),
                "checkpoint_sha256": manifest.get("checkpoint_sha256"),
                "graph": manifest.get("graph"),
            }, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "run":
            if config.once or config.max_cycles:
                cycles = 1 if config.once else int(config.max_cycles or 1)
                last_summary = None
                code = EXIT_OK
                for _ in range(max(1, cycles)):
                    code, summary = run_cycle(config)
                    last_summary = summary
                    if code != EXIT_OK:
                        print(json.dumps(summary, indent=2, sort_keys=True))
                        return code
                print(json.dumps(last_summary, indent=2, sort_keys=True))
                return code
            # Supervised loop (used by service unit only).
            installed_sig = {"stop": False}

            def _handle(_sig, _frame):
                installed_sig["stop"] = True
                _ = _sig
                _ = _frame

            with contextlib.suppress(Exception):
                signal.signal(signal.SIGTERM, _handle)
            code = EXIT_OK
            while not installed_sig["stop"]:
                if config.max_cycles is not None and config.max_cycles <= 0:
                    break
                code, summary = run_cycle(config)
                print(json.dumps(summary, indent=2, sort_keys=True), flush=True)
                if code == EXIT_STOP or code == EXIT_LEASE_HELD \
                        or code == EXIT_CORRUPT:
                    return code
                if config.max_cycles is not None:
                    config.max_cycles -= 1
                time.sleep(max(0.1, float(config.interval)))
            return code
        if args.command in {"status", "health"}:
            result = status_state(
                paths, verify_load=bool(args.verify_load),
                worker_state=config.worker_state,
                curiosity_state=config.curiosity_state)
            if args.command == "health" and paths.health.is_file():
                result["health_file"] = json.loads(
                    paths.health.read_text(encoding="utf-8"))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "control":
            result = apply_control(
                config, action=args.action, repair_key=args.repair_key)
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback":
            result = rollback_state(
                paths, to_generation=int(args.to_generation), config=config,
                reason=str(args.reason or ""))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "apply-worker":
            result = apply_to_worker(
                config, repair_key=args.repair_key,
                reason=str(args.reason or ""))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback-worker":
            result = rollback_worker(
                config, reason=str(args.reason or ""))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "worker-control":
            result = worker_control(
                config, action=args.action, repair_key=args.repair_key,
                reason=str(args.reason or ""))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
    except StopFlagged as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "stopped_by_flag",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return EXIT_STOP
    except LeaseHeld as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "lease_held",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return EXIT_LEASE_HELD
    except StateCorrupt as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "corrupt_state",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return EXIT_CORRUPT
    except LimitExceeded as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "limit_exceeded",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return EXIT_LIMIT
    except RollbackFailed as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "rollback_failed",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return EXIT_ROLLBACK
    except RepairError as exc:
        print(json.dumps({"schema": SUMMARY_SCHEMA, "status": "error",
                          "error": str(exc), "version": CONTRACT_VERSION},
                         indent=2, sort_keys=True))
        return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
