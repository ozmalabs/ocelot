#!/usr/bin/env python3
"""Standalone bounded autonomous safe-experiment service for Ocelot.

Reads the curiosity investigator's protected state and the independent
worker's state READ-ONLY (verified commit manifests + checkpoints), forks
disposable worker checkpoint copies inside its OWN protected state, runs
bounded sandbox file traces and read-only source-oracle extraction, judges
outcomes with Rust graph rules, and emits provenance-bound
``ocelot.curiosity_observation.v1`` handoff records for genuine, independently
verified outcomes only.

It never writes the daemon, curiosity state, independent-worker state, Qwen
state, live checkpoints or STOP flags; it never uses network, teacher/model
calls, host actions or user-supplied code execution.  All classification,
experiment composition, judgment, deferral and handoff eligibility are graph
rules in ``seeds/autonomous_experiments.json``.  This file only translates
I/O, verifies copies, executes the fixed sandbox trace/trace forks (bounded),
and commits its own atomic state.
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
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.autonomous_experiments import (  # noqa: E402
    CASE_TYPE,
    FAMILY_TYPE,
    HANDOFF_TYPE,
    ORACLE_FACT_TYPE,
    OUTCOME_TYPE,
    PLAN_TYPE,
    POLICY_TYPE,
    SOURCE_SPEC_TYPE,
    SUBJECT_TYPE,
    TRACE_TYPE,
    configure_policy,
    graph_counts,
    handoff_rows,
    mark_handoff_emitted,
    outcome_rows,
    project_case_observation,
    project_oracle_fact,
    project_subject,
    project_trace,
    set_plan_oracle_state,
    structural_rows,
    subject_rows,
)
from domains.local_lesson_learning import bounded_turn  # noqa: E402
from scripts.ocelot_independent_worker import (  # noqa: E402
    _settle_rules,
    configure_worker_policies,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_experiments"
SEEDS = (SEED_ID,)

COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_experiments_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_experiments_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_experiments_summary.v1"
STATUS_SCHEMA = "ocelot.autonomous_experiments_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_experiments_rollback.v1"
OBSERVATION_SCHEMA = "ocelot.curiosity_observation.v1"
PAYLOAD_SCHEMA = "ocelot.verified_experiment_outcome.v1"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
PRODUCER = "ocelot-autonomous-experiments"
SOURCE_KIND = "independent_oracle_sandbox_experiment.v1"

DEFAULT_STATE = (
    os.environ.get("OCELOT_EXPERIMENTS_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-experiments")
)
DEFAULT_CURIOSITY_STATE = (
    os.environ.get("OCELOT_CURIOSITY_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
)
DEFAULT_WORKER_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)
DEFAULT_SOURCE_ROOT = str(ROOT)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6

WORKER_FORBIDDEN_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
)


class ExperimentError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(ExperimentError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(ExperimentError):
    exit_code = EXIT_CORRUPT


class StopFlagged(ExperimentError):
    exit_code = EXIT_STOP


class LimitExceeded(ExperimentError):
    exit_code = EXIT_LIMIT


class RollbackFailed(ExperimentError):
    exit_code = EXIT_ROLLBACK


# ---------------------------------------------------------------------------
# FS helpers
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
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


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
# Protected state paths / lease
# ---------------------------------------------------------------------------

class Paths:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()

    @property
    def stop(self) -> Path:
        return self.root / "STOP"

    @property
    def lock(self) -> Path:
        return self.root / "experiments.lock"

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
    def outbox_dir(self) -> Path:
        return self.root / "outbox"

    @property
    def handoff_outbox(self) -> Path:
        return self.outbox_dir / "curiosity_observations.jsonl"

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
        if self.root.is_symlink() or not self.root.is_dir():
            raise StateCorrupt("state path is not a protected directory")
        os.chmod(self.root, 0o700)
        for directory in (self.checkpoints, self.outbox_dir, self.history,
                          self.forks_dir, self.sandbox_dir):
            directory.mkdir(parents=True, exist_ok=True)
            if directory.is_symlink():
                raise StateCorrupt(
                    f"subdirectory must not be symlink: {directory.name}")
            os.chmod(directory, 0o700)
        if not self.handoff_outbox.exists():
            fd = os.open(str(self.handoff_outbox),
                         os.O_WRONLY | os.O_CREAT, 0o600)
            os.close(fd)
        os.chmod(self.handoff_outbox, 0o600)

    def rel(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.root))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(f"path escapes state directory: {path}") from exc

    def safe_path(self, rel: str) -> Path:
        candidate = (self.root / rel).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise StateCorrupt(f"unsafe state path: {rel}") from exc
        return candidate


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
                f"another experiment writer holds {self.paths.lock}") from exc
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


@dataclass
class Config:
    state: Path
    curiosity_state: Path = Path(DEFAULT_CURIOSITY_STATE)
    worker_state: Path = Path(DEFAULT_WORKER_STATE)
    source_root: Path = Path(DEFAULT_SOURCE_ROOT)
    interval: float = 1.0
    once: bool = False
    max_cycles: int | None = None
    max_rounds: int = 8
    max_nodes: int = 200_000
    max_checkpoint_bytes: int = 64 * 1024 * 1024
    max_curiosity_checkpoint_bytes: int = 64 * 1024 * 1024
    max_worker_checkpoint_bytes: int = 64 * 1024 * 1024
    max_subjects: int = 2000
    max_plans_per_run: int = 32
    max_cases_per_plan: int = 8
    max_forks_per_run: int = 32
    max_turns_per_case: int = 4
    max_text_chars: int = 8000
    max_reply_chars: int = 8000
    max_source_bytes: int = 2 * 1024 * 1024
    max_oracle_tokens_per_spec: int = 32
    max_outbox_bytes: int = 4 * 1024 * 1024
    max_snapshots: int = 8
    max_history: int = 8


# ---------------------------------------------------------------------------
# Read-only upstream verification / extraction
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WorkerSnapshot:
    generation: int
    checkpoint_rel: str
    checkpoint_sha256: str
    checkpoint_bytes: bytes


@dataclass(frozen=True)
class CuriosityBacklog:
    generation: int
    checkpoint_sha256: str
    requests: list[dict]
    pending_total: int


def _verify_readonly_checkpoint(root: Path, manifest_path: Path, *,
                                schema: str, max_bytes: int,
                                kind: str) -> tuple[dict, Path, str]:
    root = root.expanduser().resolve()
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise StateCorrupt(f"{kind} commit manifest unavailable")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(
            f"{kind} commit manifest unreadable: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != schema:
        raise StateCorrupt(f"{kind} commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or not expected_sha or expected_bytes <= 0:
        raise StateCorrupt(f"{kind} commit manifest incomplete")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt(f"{kind} checkpoint escapes state dir") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt(f"{kind} checkpoint missing or symlinked")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded(f"{kind} checkpoint exceeds read bound")
    try:
        data = candidate.read_bytes()
    except OSError as exc:
        raise StateCorrupt(
            f"{kind} checkpoint unreadable: {type(exc).__name__}") from exc
    if len(data) != expected_bytes:
        raise StateCorrupt(f"{kind} checkpoint size mismatch")
    if _sha_bytes(data) != expected_sha:
        raise StateCorrupt(f"{kind} checkpoint sha256 mismatch")
    return manifest, candidate, expected_sha


def load_curiosity_backlog(curiosity_root: Path, *,
                           max_bytes: int) -> CuriosityBacklog:
    root = Path(curiosity_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("curiosity STOP flag present")
    manifest, candidate, expected_sha = _verify_readonly_checkpoint(
        root, root / "commit.json", schema=CURIOSITY_COMMIT_SCHEMA,
        max_bytes=max_bytes, kind="curiosity")
    agent = None
    try:
        try:
            agent = WorldAdapter.load(str(candidate))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"curiosity checkpoint load failed: {type(exc).__name__}"
            ) from exc
        evidence_text: dict[str, str] = {}
        for node in agent.s.nodes("CuriosityEvidence"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            sha = str(attrs.get("evidence_sha") or "")
            if sha and isinstance(attrs.get("input_text"), str):
                evidence_text[sha] = str(attrs["input_text"])
        requests: list[dict] = []
        try:
            for node in agent.s.nodes("CuriosityObservationRequest"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node).get("attrs") or {}
                if str(attrs.get("status") or "") != "pending":
                    continue
                req = {
                    "request_key": str(attrs.get("request_key") or ""),
                    "gap_key": str(attrs.get("gap_key") or ""),
                    "evidence_sha": str(attrs.get("evidence_sha") or ""),
                    "capability_key": str(attrs.get("capability_key") or ""),
                    "requested_observation": str(
                        attrs.get("requested_observation") or ""),
                    "discriminating_dimension": str(
                        attrs.get("discriminating_dimension") or ""),
                    "input_text": evidence_text.get(
                        str(attrs.get("evidence_sha") or ""), ""),
                }
                if req["request_key"]:
                    requests.append(req)
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"curiosity checkpoint read failed: {type(exc).__name__}"
            ) from exc
        requests.sort(key=lambda row: row["request_key"])
        return CuriosityBacklog(
            generation=int(manifest.get("generation") or 0),
            checkpoint_sha256=expected_sha,
            requests=requests,
            pending_total=len(requests),
        )
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def load_worker_snapshot(worker_root: Path, *,
                         max_bytes: int) -> WorkerSnapshot:
    root = Path(worker_root).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present")
    manifest, candidate, expected_sha = _verify_readonly_checkpoint(
        root, root / "commit.json", schema=WORKER_COMMIT_SCHEMA,
        max_bytes=max_bytes, kind="worker")
    data = candidate.read_bytes()
    return WorkerSnapshot(
        generation=int(manifest.get("generation") or 0),
        checkpoint_rel=str(manifest.get("active_checkpoint") or ""),
        checkpoint_sha256=expected_sha,
        checkpoint_bytes=data,
    )


# ---------------------------------------------------------------------------
# Mechanical source oracle extraction (read-only files, AST only)
# ---------------------------------------------------------------------------

def _safe_source_path(source_root: Path, rel: str,
                      max_bytes: int) -> tuple[Path, bytes, str]:
    root = Path(source_root).expanduser().resolve()
    raw = str(rel or "")
    if not raw or raw.startswith("/") or ".." in Path(raw).parts:
        raise StateCorrupt("unsafe source oracle path")
    candidate = (root / raw).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StateCorrupt("source oracle path escapes root") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt("source oracle file missing or symlinked")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded("source oracle file exceeds byte bound")
    try:
        data = candidate.read_bytes()
    except OSError as exc:
        raise StateCorrupt(
            f"source oracle unreadable: {type(exc).__name__}") from exc
    return candidate, data, _sha_bytes(data)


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
                    for key_node, value_node in zip(
                            sub.keys, sub.values):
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


def _source_specs(agent: Any, target_key: str) -> list[dict]:
    specs = []
    try:
        for node in agent.s.nodes(SOURCE_SPEC_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            if str(attrs.get("target_key") or "") == str(target_key):
                specs.append(attrs)
    except Exception:
        return []
    specs.sort(key=lambda row: str(row.get("spec_key") or ""))
    return specs


# ---------------------------------------------------------------------------
# Disposable forks / sandbox trace
# ---------------------------------------------------------------------------

def _count_types(adapter: Any, types: tuple[str, ...]) -> int:
    total = 0
    for node_type in types:
        try:
            total += sum(1 for node in adapter.s.nodes(node_type)
                         if adapter.s.has_node(node))
        except Exception:
            pass
    return total


def _isolate_fork_teacher_host(fork: Any) -> int:
    """Tombstone teacher/host-minting rules inside the disposable fork only."""
    removed = 0
    try:
        rules = list(fork.inner.export_rules())
    except Exception:
        return 0
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or not rule.get("active"):
            continue
        dangerous = False
        for effect in rule.get("effects") or []:
            if not isinstance(effect, (list, tuple)) or not effect:
                continue
            head = str(effect[0])
            if (head == "add_node" and len(effect) >= 3 and str(effect[2])
                    in ("TeacherRequest", "TeacherEvidence", "HostAction")):
                dangerous = True
            elif head in ("use_tool", "call_tool", "invoke_tool"):
                dangerous = True
            if dangerous:
                break
        if dangerous:
            try:
                if fork.inner.remove_rule(index):
                    removed += 1
            except Exception:
                pass
    return removed


def _run_case_fork(snapshot: WorkerSnapshot, paths: Paths, *,
                   case_attrs: dict, config: Config) -> dict:
    case_key = str(case_attrs.get("case_key") or "")
    if not case_key:
        raise StateCorrupt("case_key missing")
    tag = _sha_bytes(case_key.encode("utf-8"))[:24]
    fork_path = paths.forks_dir / f"fork-{tag}.save"
    _write_fsync(fork_path, snapshot.checkpoint_bytes, mode=0o600)
    fork = None
    try:
        try:
            fork = WorldAdapter.load(str(fork_path))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"disposable fork load failed: {type(exc).__name__}") from exc
        _isolate_fork_teacher_host(fork)
        configure_worker_policies(fork)
        _settle_rules(fork, rounds=4, max_steps=4000)
        session = "experiment:" + _sha_bytes(
            case_key.encode("utf-8"))[:24]
        try:
            fork.inner.set_attr(
                fork.agent, "active_persistent_conversation_id", session)
        except Exception:
            pass
        forbidden_before = _count_types(fork, WORKER_FORBIDDEN_TYPES)
        nodes_before = fork.s.node_count()
        edges_before = fork.s.edge_count()
        turns = [str(case_attrs.get("turn1") or "")]
        turn2 = str(case_attrs.get("turn2") or "")
        if turn2.strip():
            turns.append(turn2)
        if len(turns) > int(config.max_turns_per_case):
            raise LimitExceeded("case turns exceed max_turns_per_case")
        reply_text = ""
        observe_error = ""
        for turn in turns:
            try:
                _mid, reply = bounded_turn(
                    fork, turn[:int(config.max_text_chars)],
                    speaker="IndependentExperiment")
                reply_text = str(reply or "")
            except Exception as exc:  # noqa: BLE001
                observe_error = type(exc).__name__
                reply_text = ""
                break
        forbidden_after = _count_types(fork, WORKER_FORBIDDEN_TYPES)
        forbidden = max(0, forbidden_after - forbidden_before)
        reply_text = reply_text[:int(config.max_reply_chars)]
        return {
            "reply_text": reply_text,
            "reply_present": 1.0 if reply_text.strip() else 0.0,
            "reply_len": len(reply_text),
            "forbidden_effects": forbidden,
            "turn_new_nodes": max(0, fork.s.node_count() - nodes_before),
            "turn_new_edges": max(0, fork.s.edge_count() - edges_before),
            "worker_checkpoint_sha256": snapshot.checkpoint_sha256,
            "observe_error": observe_error,
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        with contextlib.suppress(OSError):
            fork_path.unlink()


def _project_trace_for_plan(agent: Any, paths: Paths, plan: dict,
                            config: Config) -> bool:
    plan_key = str(plan.get("plan_key") or "")
    if not plan_key:
        return False
    existing = None
    try:
        for node in agent.s.nodes(TRACE_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if str(attrs.get("plan_key") or "") == plan_key:
                existing = attrs
                break
    except Exception:
        existing = None
    if existing is not None and float(
            existing.get("execution_verified") or 0.0) == 1.0:
        trace_sha = str(existing.get("trace_sha256") or "")
        return set_plan_oracle_state(
            agent, plan_key, status="ready", oracle_sha256=trace_sha,
            trace_sha256=trace_sha)
    tok = _sha_bytes((plan_key + ":trace").encode("utf-8"))[:10]
    sandbox = paths.sandbox_dir / ("trace-" + tok)
    if sandbox.exists():
        shutil.rmtree(sandbox, ignore_errors=True)
    sandbox.mkdir(parents=True, exist_ok=False)
    os.chmod(sandbox, 0o700)
    first_file = sandbox / f"event_{tok}_a.dat"
    second_file = sandbox / f"event_{tok}_b.dat"
    try:
        data1 = ("local trace first event " + tok + "\n").encode("utf-8")
        with open(first_file, "wb") as handle:
            handle.write(data1)
            handle.flush()
            os.fsync(handle.fileno())
        events = [{
            "seq": 1, "op": "write", "file": first_file.name,
            "bytes": len(data1), "sha256": _sha_bytes(data1),
        }]
        data2 = ("local trace second event " + tok + "\n").encode("utf-8")
        with open(second_file, "ab") as handle:
            handle.write(data2)
            handle.flush()
            os.fsync(handle.fileno())
        events.append({
            "seq": 2, "op": "append", "file": second_file.name,
            "bytes": len(data2), "sha256": _sha_bytes(data2),
        })
        read1 = first_file.read_bytes() if first_file.exists() else b""
        read2 = second_file.read_bytes() if second_file.exists() else b""
        verified = (
            _sha_bytes(read1) == events[0]["sha256"]
            and _sha_bytes(read2) == events[1]["sha256"]
            and len(read1) > 0 and len(read2) > 0
        )
        first_label = f"event_{tok}_a was written"
        second_label = f"event_{tok}_b was appended"
        manifest = {
            "events": events,
            "first_label": first_label,
            "second_label": second_label,
            "verified": bool(verified),
            "provenance": "executed_local_trace_sandbox",
        }
        trace_sha = _sha_bytes(_canonical_json(manifest))
        if not verified:
            return set_plan_oracle_state(
                agent, plan_key, status="missing", oracle_sha256="")
        projected = project_trace(agent, {
            "plan_key": plan_key,
            "first_label": first_label,
            "second_label": second_label,
            "trace_sha256": trace_sha,
            "execution_verified": 1.0,
            "event_count": 2,
        })
        changed = bool(projected.get("changed"))
        changed |= set_plan_oracle_state(
            agent, plan_key, status="ready", oracle_sha256=trace_sha,
            trace_sha256=trace_sha)
        return changed
    except OSError:
        return set_plan_oracle_state(
            agent, plan_key, status="missing", oracle_sha256="")
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def _project_source_oracles(agent: Any, plan: dict, config: Config) -> bool:
    plan_key = str(plan.get("plan_key") or "")
    target_key = str(plan.get("source_target_key") or "")
    specs = _source_specs(agent, target_key)
    if not plan_key or not specs:
        return set_plan_oracle_state(
            agent, plan_key, status="missing", oracle_sha256="")
    rows: list[dict] = []
    cache: dict[str, tuple[Path, bytes, str, str]] = {}
    try:
        for spec in specs:
            source_file = str(spec.get("source_file") or "")
            if source_file not in cache:
                path_info = _safe_source_path(
                    Path(config.source_root), source_file,
                    int(config.max_source_bytes))
                cache[source_file] = (
                    path_info[0], path_info[1], path_info[2],
                    path_info[1].decode("utf-8", errors="replace"))
            _path, _data, file_sha, text = cache[source_file]
            extractor = str(spec.get("extractor") or "")
            symbol = str(spec.get("symbol") or "")
            tokens = _ast_tokens(extractor, symbol, text,
                                 int(config.max_oracle_tokens_per_spec))
            if not tokens:
                return set_plan_oracle_state(
                    agent, plan_key, status="missing", oracle_sha256="")
            for token in tokens:
                fact_key = "fact:" + _sha_bytes((
                    f"{plan_key}|{spec.get('spec_key')}|"
                    f"{spec.get('fact_role')}|{token}").encode("utf-8"))[:32]
                rows.append({
                    "fact_key": fact_key,
                    "plan_key": plan_key,
                    "target_key": target_key,
                    "spec_key": str(spec.get("spec_key") or ""),
                    "fact_role": str(spec.get("fact_role") or "positive"),
                    "token": token,
                    "required": float(spec.get("required") or 0.0),
                    "source_file": source_file,
                    "source_sha256": file_sha,
                    "extractor": extractor,
                })
    except (StateCorrupt, LimitExceeded):
        return set_plan_oracle_state(
            agent, plan_key, status="missing", oracle_sha256="")
    positive_required = sum(
        1 for row in rows
        if row["fact_role"] == "positive" and row["required"] >= 1.0)
    control_required = sum(
        1 for row in rows
        if row["fact_role"] == "control" and row["required"] >= 1.0)
    if positive_required < 1 or control_required < 1:
        return set_plan_oracle_state(
            agent, plan_key, status="missing", oracle_sha256="")
    changed = False
    for row in rows:
        if project_oracle_fact(agent, row).get("changed"):
            changed = True
    oracle_sha = _sha_bytes(_canonical_json({
        "target_key": target_key,
        "facts": sorted(
            [row["spec_key"], row["fact_role"], row["token"]]
            for row in rows),
    }))
    changed |= set_plan_oracle_state(
        agent, plan_key, status="ready", oracle_sha256=oracle_sha,
        trace_sha256="")
    return changed


# ---------------------------------------------------------------------------
# Manifest / state helpers
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "rollbacks": 0,
        "subjects_projected": 0,
        "plans_composed": 0,
        "cases_executed": 0,
        "forks_executed": 0,
        "handoffs_emitted": 0,
        "external_network_calls_attempted": 0,
        "teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "host_actions_attempted": 0,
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
    except Exception as exc:  # noqa: BLE001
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
    except Exception as exc:  # noqa: BLE001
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
    agent = WorldAdapter(seeds=SEEDS)
    tmp_path = None
    try:
        configure_policy(agent, observe=True, enabled=True)
        _settle_rules(agent, rounds=2, max_steps=2000)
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
            raise LimitExceeded("initial checkpoint exceeds bound")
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
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
            "counters": _initial_counters(),
            "outbox_ledger": {"next_seq": 1, "emitted": {}},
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
        for entry in paths.checkpoints.iterdir():
            if not entry.name.startswith(".tmp-"):
                continue
            with contextlib.suppress(OSError):
                entry.unlink()
                removed += 1
    except OSError:
        pass
    return removed


def _commit_generation(agent: Any, paths: Paths, state: dict, *,
                       config: Config, label: str = "",
                       phase: str = "cycle") -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit")
    stats = _graph_stats(agent)
    if stats["nodes"] > int(config.max_nodes):
        raise LimitExceeded("node count exceeds max_nodes")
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
            raise LimitExceeded("checkpoint bytes exceeds max_checkpoint_bytes")
        digest = _sha_file(tmp_path)
        os.replace(str(tmp_path), str(final_path))
        _fsync_dir(paths.checkpoints)
    finally:
        with contextlib.suppress(FileNotFoundError):
            if tmp_path.exists():
                tmp_path.unlink()
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit publish")
    next_manifest = {
        k: v for k, v in state.items() if not str(k).startswith("_")
    }
    next_manifest.update({
        "schema": COMMIT_SCHEMA,
        "version": "1.0.0",
        "generation": generation,
        "phase": phase,
        "label": label,
        "updated_at": _now_iso(),
        "active_checkpoint": paths.rel(final_path),
        "checkpoint_sha256": digest,
        "checkpoint_bytes": size,
        "graph": stats,
    })
    snapshots = list(state.get("snapshots") or [])
    snapshots.append(_snapshot_entry(next_manifest))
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
        try:
            check_agent = WorldAdapter.load(str(target_path))
            graph_stats = _graph_stats(check_agent)
            check_agent.close()
        except Exception as exc:  # noqa: BLE001
            raise RollbackFailed(
                f"target snapshot load failed: {type(exc).__name__}") from exc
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
            "version": "1.0.0",
            "generation": generation,
            "phase": "rollback",
            "label": f"rollback_to_gen_{to_generation}",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": _sha_file(final_path),
            "checkpoint_bytes": len(data),
            "graph": graph_stats,
            "counters": counters,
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
            "observation_ledger_retained": bool(
                manifest.get("outbox_ledger")),
        }


# ---------------------------------------------------------------------------
# Outbox emission / run cycle
# ---------------------------------------------------------------------------

def _outbox_payload(row: dict) -> tuple[str, dict, str]:
    def _num(value: Any, integer: bool = True) -> Any:
        try:
            if integer:
                return int(value or 0)
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0 if integer else 0.0

    payload = {
        "schema": PAYLOAD_SCHEMA,
        "verdict": str(row.get("verdict") or ""),
        "family_key": str(row.get("family_key") or ""),
        "subject_key": str(row.get("subject_key") or ""),
        "request_key": str(row.get("request_key") or ""),
        "gap_key": str(row.get("gap_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "observed_kind": str(row.get("observed_kind") or ""),
        "positive_passes": _num(row.get("positive_passes")),
        "positive_total": _num(row.get("positive_total")),
        "control_passes": _num(row.get("control_passes")),
        "control_total": _num(row.get("control_total")),
        "negative_results": _num(row.get("negative_results")),
        "false_positives": _num(row.get("false_positives")),
        "oracle_verified": _num(row.get("oracle_verified")),
        "controls_present": _num(row.get("controls_present")),
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "oracle_sha256": str(row.get("oracle_sha256") or ""),
        "trace_sha256": str(row.get("trace_sha256") or ""),
    }
    observed_value = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload_sha = _sha_bytes(observed_value.encode("utf-8"))
    observation_key = "obs:indep:" + _sha_bytes(
        str(row.get("handoff_key") or "").encode("utf-8"))[:32]
    record = {
        "schema": OBSERVATION_SCHEMA,
        "observation_key": observation_key,
        "request_key": payload["request_key"],
        "observed_kind": payload["observed_kind"],
        "observed_value": observed_value,
        "provenance": {
            "producer": PRODUCER,
            "source": SOURCE_KIND,
            "observed_at": _now_iso(),
            "source_sha256": payload["oracle_sha256"],
            "payload_sha256": payload_sha,
        },
    }
    return observation_key, record, payload_sha


def _emit_handoff_outbox(agent: Any, paths: Paths,
                         config: Config) -> dict:
    existing = _read_jsonl_keys(paths.handoff_outbox, "observation_key")
    rows = handoff_rows(agent)
    emitted = 0
    graph_changed = False
    for row in rows:
        handoff_key = str(row.get("handoff_key") or "")
        if not handoff_key:
            continue
        observation_key, record, _payload_sha = _outbox_payload(row)
        if observation_key not in existing:
            if paths.stop.exists():
                raise StopFlagged("STOP flag present before outbox append")
            _append_line_fsync(
                paths.handoff_outbox, record,
                max_bytes=int(config.max_outbox_bytes))
            existing.add(observation_key)
            emitted += 1
        if mark_handoff_emitted(agent, handoff_key):
            graph_changed = True
    return {"emitted": emitted, "graph_changed": graph_changed,
            "outbox_keys": len(existing)}


def _handle_signal(_signum: int, _frame: Any) -> None:
    global _SIGNAL_STOP
    _SIGNAL_STOP = True


_SIGNAL_STOP = False


def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None) -> dict:
    counts = graph_counts(agent) if agent is not None else {}
    graph = _graph_stats(agent) if agent is not None else (
        manifest.get("graph") or {})
    summary = {
        "schema": SUMMARY_SCHEMA,
        "version": "1.0.0",
        "status": status,
        "state_dir": "",
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "graph": graph,
        "counts": counts,
        "committed": False,
        "idle": False,
        "wall_seconds": round(float(wall_seconds), 6),
        "privacy": {
            "raw_text_in_status": False,
            "raw_text_in_health": False,
            "raw_text_in_last_run": False,
            "raw_text_in_outbox": False,
        },
    }
    if extra:
        summary.update(extra)
    return summary


def _write_health(paths: Paths, summary: dict, graph: dict,
                  counts: dict) -> None:
    payload = {
        "schema": HEALTH_SCHEMA,
        "version": "1.0.0",
        "status": summary.get("status"),
        "generation": summary.get("generation"),
        "active_checkpoint": summary.get("active_checkpoint"),
        "checkpoint_sha256": summary.get("checkpoint_sha256"),
        "graph": graph,
        "counts": counts,
        "counters": summary.get("counters") or {},
        "host": socket.gethostname(),
        "pid": os.getpid(),
        "last_heartbeat": _now_iso(),
        "last_heartbeat_epoch": time.time(),
        "last_error": summary.get("error"),
        "stop_flag_present": paths.stop.exists(),
        "state_dir": str(paths.root),
        "privacy": {
            "raw_text_in_logs": False,
            "raw_text_in_status": False,
            "raw_text_in_summary": False,
            "raw_text_in_health": False,
        },
    }
    _atomic_write_json(paths.health, payload)


def _write_run_records(paths: Paths, summary: dict, graph: dict,
                       counts: dict) -> None:
    _write_health(paths, summary, graph, counts)
    _atomic_write_json(paths.last_run, summary)


def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()

    def _stops() -> list[str]:
        out = []
        if paths.stop.exists():
            out.append("experiment_stop")
        if worker_root.joinpath("STOP").exists():
            out.append("worker_stop")
        if curiosity_root.joinpath("STOP").exists():
            out.append("curiosity_stop")
        return out

    stops = _stops()
    if stops:
        summary = _safe_summary(
            None, {}, status="stopped_by_flag",
            wall_seconds=time.monotonic() - started,
            extra={"error": ",".join(stops)})
        return EXIT_STOP, summary
    paths.ensure()
    try:
        lease = WriterLease(paths)
        try:
            lease.acquire()
        except LeaseHeld as exc:
            summary = _safe_summary(
                None, {}, status="lease_held",
                wall_seconds=time.monotonic() - started,
                extra={"error": str(exc)})
            return EXIT_LEASE_HELD, summary
        try:
            stops = _stops()
            if stops:
                raise StopFlagged(",".join(stops))
            backlog = load_curiosity_backlog(
                curiosity_root,
                max_bytes=int(config.max_curiosity_checkpoint_bytes))
            snapshot = load_worker_snapshot(
                worker_root,
                max_bytes=int(config.max_worker_checkpoint_bytes))
            if len(backlog.requests) > int(config.max_subjects):
                raise LimitExceeded("subject bound exceeded")
            manifest, agent = _load_or_init(paths, config)
            _cleanup_orphans(paths, manifest)
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["cycles"] = int(counters.get("cycles") or 0) + 1
            graph_changed = False
            try:
                if configure_policy(
                        agent, observe=True, enabled=True)["changed"]:
                    graph_changed = True
                projected = 0
                for req in backlog.requests:
                    row = dict(req)
                    row["worker_checkpoint_sha256"] = (
                        snapshot.checkpoint_sha256)
                    row["worker_generation"] = snapshot.generation
                    result = project_subject(agent, row)
                    if result.get("changed"):
                        graph_changed = True
                    if result.get("created"):
                        projected += 1
                    if int(subject_rows_count(agent)) > int(
                            config.max_subjects):
                        raise LimitExceeded("subject bound exceeded")
                counters["subjects_projected"] = int(
                    counters.get("subjects_projected") or 0) + projected
                steps = _settle_rules(agent, rounds=int(config.max_rounds),
                                      max_steps=20000)
                if steps > 0:
                    graph_changed = True
                plans = _pending_plans(agent)
                if len(plans) > int(config.max_plans_per_run):
                    raise LimitExceeded("plan bound exceeded for one run")
                for plan in plans:
                    probe_kind = str(plan.get("probe_kind") or "")
                    if probe_kind == "trace_temporal":
                        if _project_trace_for_plan(
                                agent, paths, plan, config):
                            graph_changed = True
                    elif probe_kind == "source_fact":
                        if _project_source_oracles(agent, plan, config):
                            graph_changed = True
                    else:
                        if set_plan_oracle_state(
                                agent, str(plan.get("plan_key") or ""),
                                status="missing", oracle_sha256=""):
                            graph_changed = True
                if _check_case_quota(agent, config):
                    raise LimitExceeded("case bound exceeded for a plan")
                steps = _settle_rules(agent, rounds=int(config.max_rounds),
                                      max_steps=20000)
                if steps > 0:
                    graph_changed = True
                fork_counts = _process_pending_cases(
                    agent, paths, snapshot, config)
                if fork_counts["executed"] or fork_counts["graph_changed"]:
                    graph_changed = True
                counters["forks_executed"] = int(
                    counters.get("forks_executed") or 0) + int(
                        fork_counts["executed"])
                counters["cases_executed"] = int(
                    counters.get("cases_executed") or 0) + int(
                        fork_counts["executed"])
                if fork_counts["executed"]:
                    steps = _settle_rules(
                        agent, rounds=int(config.max_rounds),
                        max_steps=20000)
                    if steps > 0:
                        graph_changed = True
                outbox = _emit_handoff_outbox(agent, paths, config)
                if outbox["graph_changed"]:
                    graph_changed = True
                counters["handoffs_emitted"] = int(
                    counters.get("handoffs_emitted") or 0) + int(
                        outbox["emitted"])
                steps = _settle_rules(agent, rounds=int(config.max_rounds),
                                      max_steps=20000)
                if steps > 0:
                    graph_changed = True
                counts = graph_counts(agent)
                stats = _graph_stats(agent)
                idle = not graph_changed
                committed = False
                if not idle:
                    stops = _stops()
                    if stops:
                        raise StopFlagged(",".join(stops))
                    counters["commits"] = int(
                        counters.get("commits") or 0) + 1
                    manifest = dict(manifest)
                    manifest["counters"] = counters
                    manifest["outbox_ledger"] = {
                        "next_seq": int((manifest.get("outbox_ledger") or {}).get(
                            "next_seq") or 1),
                        "emitted_keys": outbox["outbox_keys"],
                    }
                    manifest = _commit_generation(
                        agent, paths, manifest, config=config,
                        label="bounded_experiment_cycle", phase="cycle")
                    committed = True
                    stats = manifest.get("graph") or stats
                summary = _safe_summary(
                    agent, manifest, status=(
                        "committed" if committed else "idle"),
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "committed": committed,
                        "idle": idle,
                        "counters": counters,
                        "run": {
                            "pending_requests": backlog.pending_total,
                            "subjects_projected": projected,
                            "plans_pending_before_oracle": len(plans),
                            "forks_executed": fork_counts["executed"],
                            "cases_pending_before": fork_counts[
                                "pending_before"],
                            "cases_remaining": fork_counts["remaining"],
                            "handoffs_emitted": outbox["emitted"],
                            "outbox_keys": outbox["outbox_keys"],
                            "curiosity_checkpoint_generation":
                                backlog.generation,
                            "curiosity_checkpoint_sha256":
                                backlog.checkpoint_sha256,
                            "worker_checkpoint_generation":
                                snapshot.generation,
                            "worker_checkpoint_sha256":
                                snapshot.checkpoint_sha256,
                        },
                    })
                _write_run_records(paths, summary, stats, counts)
                return EXIT_OK, summary
            finally:
                with contextlib.suppress(Exception):
                    agent.close()
        finally:
            lease.release()
    except StopFlagged as exc:
        summary = _safe_summary(
            None, {}, status="stopped_by_flag",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return EXIT_STOP, summary
    except LimitExceeded as exc:
        summary = _safe_summary(
            None, {}, status="limit_exceeded",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return EXIT_LIMIT, summary
    except StateCorrupt as exc:
        summary = _safe_summary(
            None, {}, status="corrupt_state",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return EXIT_CORRUPT, summary
    except ExperimentError as exc:
        summary = _safe_summary(
            None, {}, status="error",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return int(getattr(exc, "exit_code", EXIT_ERROR)), summary


def subject_rows_count(agent: Any) -> int:
    try:
        return sum(1 for node in agent.s.nodes(SUBJECT_TYPE)
                   if agent.s.has_node(node))
    except Exception:
        return 0


def _pending_plans(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(PLAN_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            if str(attrs.get("status") or "") == "pending":
                rows.append(attrs)
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("plan_key") or ""))
    return rows


def _pending_cases(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(CASE_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            if str(attrs.get("status") or "") == "pending":
                rows.append(attrs)
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("case_key") or ""))
    return rows


def _check_case_quota(agent: Any, config: Config) -> bool:
    counts: dict[str, int] = {}
    try:
        for node in agent.s.nodes(CASE_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            plan_key = str(attrs.get("plan_key") or "")
            if not plan_key:
                continue
            counts[plan_key] = counts.get(plan_key, 0) + 1
    except Exception:
        return False
    return any(value > int(config.max_cases_per_plan)
               for value in counts.values())


def _process_pending_cases(agent: Any, paths: Paths, snapshot: WorkerSnapshot,
                           config: Config) -> dict:
    pending = _pending_cases(agent)
    limit = int(config.max_forks_per_run)
    executed = 0
    graph_changed = False
    for case_attrs in pending[:max(0, limit)]:
        if paths.stop.exists():
            raise StopFlagged("STOP flag present before fork")
        case_key = str(case_attrs.get("case_key") or "")
        if not case_key:
            continue
        facts = _run_case_fork(
            snapshot, paths, case_attrs=case_attrs, config=config)
        if project_case_observation(agent, case_key, facts):
            graph_changed = True
        executed += 1
    return {
        "executed": executed,
        "pending_before": len(pending),
        "remaining": max(0, len(pending) - executed),
        "graph_changed": graph_changed,
    }


# ---------------------------------------------------------------------------
# Status / rollback / CLI
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False,
                 worker_state: Path | None = None,
                 curiosity_state: Path | None = None) -> dict:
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
    except Exception as exc:  # noqa: BLE001
        result["lease_error"] = str(exc)
    if worker_state is not None:
        ws = Path(worker_state).expanduser().resolve()
        result["worker_state"] = str(ws)
        result["worker_stop_flag_present"] = (ws / "STOP").exists()
        worker_commit = ws / "commit.json"
        if worker_commit.is_file():
            with contextlib.suppress(Exception):
                wm = json.loads(worker_commit.read_text(encoding="utf-8"))
                result["worker_commit"] = {
                    "schema": wm.get("schema"),
                    "generation": wm.get("generation"),
                    "active_checkpoint": wm.get("active_checkpoint"),
                    "checkpoint_sha256": wm.get("checkpoint_sha256"),
                    "graph": wm.get("graph"),
                }
    if curiosity_state is not None:
        cs = Path(curiosity_state).expanduser().resolve()
        result["curiosity_state"] = str(cs)
        result["curiosity_stop_flag_present"] = (cs / "STOP").exists()
        curiosity_commit = cs / "commit.json"
        if curiosity_commit.is_file():
            with contextlib.suppress(Exception):
                cm = json.loads(curiosity_commit.read_text(encoding="utf-8"))
                result["curiosity_commit"] = {
                    "schema": cm.get("schema"),
                    "generation": cm.get("generation"),
                    "active_checkpoint": cm.get("active_checkpoint"),
                    "checkpoint_sha256": cm.get("checkpoint_sha256"),
                    "graph": cm.get("graph"),
                }
    if paths.health.exists():
        with contextlib.suppress(Exception):
            health = json.loads(paths.health.read_text(encoding="utf-8"))
            result["health"] = {
                k: health.get(k) for k in (
                    "schema", "status", "generation", "active_checkpoint",
                    "checkpoint_sha256", "graph", "counts", "counters",
                    "stop_flag_present", "last_error", "last_heartbeat")
            }
    if paths.last_run.exists():
        with contextlib.suppress(Exception):
            last = json.loads(paths.last_run.read_text(encoding="utf-8"))
            result["last_run"] = {
                k: last.get(k) for k in (
                    "schema", "status", "generation", "committed", "idle",
                    "wall_seconds", "run", "privacy")
            }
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
                    result["structure"] = structural_rows(agent)
                finally:
                    with contextlib.suppress(Exception):
                        agent.close()
        except ExperimentError as exc:
            result["state_error"] = str(exc)
    result["privacy"] = {
        "raw_text_in_status": False,
        "raw_text_in_health": False,
        "raw_text_in_last_run": False,
    }
    return result


def _add_state_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    _add_state_args(parser)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--max-cycles", type=int, default=None)
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--max-nodes", type=int, default=200_000)
    parser.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-curiosity-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-worker-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-subjects", type=int, default=2000)
    parser.add_argument("--max-plans-per-run", type=int, default=32)
    parser.add_argument("--max-cases-per-plan", type=int, default=8)
    parser.add_argument("--max-forks-per-run", type=int, default=32)
    parser.add_argument("--max-turns-per-case", type=int, default=4)
    parser.add_argument("--max-text-chars", type=int, default=8000)
    parser.add_argument("--max-reply-chars", type=int, default=8000)
    parser.add_argument("--max-source-bytes", type=int,
                        default=2 * 1024 * 1024)
    parser.add_argument("--max-oracle-tokens-per-spec", type=int, default=32)
    parser.add_argument("--max-outbox-bytes", type=int,
                        default=4 * 1024 * 1024)
    parser.add_argument("--max-snapshots", type=int, default=8)


def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=Path(args.state),
        curiosity_state=Path(args.curiosity_state),
        worker_state=Path(args.worker_state),
        source_root=Path(args.source_root),
        interval=float(getattr(args, "interval", 1.0)),
        once=bool(getattr(args, "once", False)),
        max_cycles=getattr(args, "max_cycles", None),
        max_rounds=int(getattr(args, "max_rounds", 8)),
        max_nodes=int(getattr(args, "max_nodes", 200_000)),
        max_checkpoint_bytes=int(getattr(
            args, "max_checkpoint_bytes", 64 * 1024 * 1024)),
        max_curiosity_checkpoint_bytes=int(getattr(
            args, "max_curiosity_checkpoint_bytes", 64 * 1024 * 1024)),
        max_worker_checkpoint_bytes=int(getattr(
            args, "max_worker_checkpoint_bytes", 64 * 1024 * 1024)),
        max_subjects=int(getattr(args, "max_subjects", 2000)),
        max_plans_per_run=int(getattr(args, "max_plans_per_run", 32)),
        max_cases_per_plan=int(getattr(args, "max_cases_per_plan", 8)),
        max_forks_per_run=int(getattr(args, "max_forks_per_run", 32)),
        max_turns_per_case=int(getattr(args, "max_turns_per_case", 4)),
        max_text_chars=int(getattr(args, "max_text_chars", 8000)),
        max_reply_chars=int(getattr(args, "max_reply_chars", 8000)),
        max_source_bytes=int(getattr(
            args, "max_source_bytes", 2 * 1024 * 1024)),
        max_oracle_tokens_per_spec=int(getattr(
            args, "max_oracle_tokens_per_spec", 32)),
        max_outbox_bytes=int(getattr(
            args, "max_outbox_bytes", 4 * 1024 * 1024)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Autonomous safe experiments (read-only upstream, "
                    "disposable forks, own protected state)")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run bounded experiment cycle(s)")
    _add_run_args(run_p)

    init_p = sub.add_parser("init", help="initialize protected own state")
    _add_state_args(init_p)
    init_p.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)

    status_p = sub.add_parser("status", help="privacy-safe status readback")
    _add_state_args(status_p)
    status_p.add_argument("--verify-load", action="store_true")
    health_p = sub.add_parser("health", help="alias of status")
    _add_state_args(health_p)
    health_p.add_argument("--verify-load", action="store_true")

    rb_p = sub.add_parser("rollback",
                          help="verified rollback to a retained snapshot")
    _add_state_args(rb_p)
    rb_p.add_argument("--to-generation", type=int, required=True)
    rb_p.add_argument("--reason", default="")
    rb_p.add_argument("--max-snapshots", type=int, default=8)

    args = parser.parse_args(argv)
    if args.command == "init":
        paths = Paths(Path(args.state).expanduser())
        config = Config(
            state=paths.root,
            curiosity_state=Path(args.curiosity_state).expanduser(),
            worker_state=Path(args.worker_state).expanduser(),
            source_root=Path(args.source_root).expanduser(),
            max_checkpoint_bytes=int(args.max_checkpoint_bytes))
        try:
            paths.ensure()
            with WriterLease(paths):
                manifest = initialize_state(paths, config)
            print(json.dumps({
                "status": "initialized",
                "state_dir": str(paths.root),
                "generation": manifest["generation"],
                "checkpoint_sha256": manifest["checkpoint_sha256"],
                "graph": manifest["graph"],
            }, sort_keys=True))
            return EXIT_OK
        except ExperimentError as exc:
            print(json.dumps({
                "status": "error",
                "error": str(exc),
                "state_dir": str(paths.root),
            }, sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    if args.command in {"status", "health"}:
        paths = Paths(Path(args.state).expanduser())
        result = status_state(
            paths, verify_load=bool(args.verify_load),
            worker_state=Path(args.worker_state).expanduser(),
            curiosity_state=Path(args.curiosity_state).expanduser())
        print(json.dumps(result, indent=2, sort_keys=True))
        return EXIT_OK
    if args.command == "rollback":
        paths = Paths(Path(args.state).expanduser())
        config = Config(
            state=paths.root,
            curiosity_state=Path(args.curiosity_state).expanduser(),
            worker_state=Path(args.worker_state).expanduser(),
            max_snapshots=int(args.max_snapshots))
        try:
            result = rollback_state(
                paths, to_generation=int(args.to_generation),
                config=config, reason=args.reason)
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        except ExperimentError as exc:
            print(json.dumps({
                "status": "rollback_failed" if isinstance(
                    exc, RollbackFailed) else "error",
                "error": str(exc),
            }, sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    if args.command == "run":
        config = _config_from_args(args)
        signal.signal(signal.SIGTERM, _handle_signal)
        signal.signal(signal.SIGINT, _handle_signal)
        if config.once:
            code, summary = run_cycle(config)
            print(json.dumps(summary, sort_keys=True))
            return code
        cycles = 0
        last_code = EXIT_OK
        while not _SIGNAL_STOP:
            code, summary = run_cycle(config)
            print(json.dumps(summary, sort_keys=True))
            last_code = code
            cycles += 1
            if code == EXIT_STOP:
                return code
            if config.max_cycles is not None and cycles >= config.max_cycles:
                return code
            time.sleep(max(0.0, float(config.interval)))
        return last_code
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
