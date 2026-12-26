#!/usr/bin/env python3
"""Standalone autonomous curiosity investigator for Ocelot.

This is an additive, teacher-free background service with its OWN protected
state directory.  It reads only:

* loopback ``GET http://127.0.0.1:8788/api/self_concerns`` (read-only, no
  redirects, no proxies, bounded response);
* the independent worker's read-only state (commit manifest + verified
  checkpoint bytes, copied to a disposable fork inside this module's state);
* its own protected inbox of explicitly-provenanced external observations.

It NEVER writes the daemon, the independent worker state, Qwen/teacher state,
live checkpoints or STOP flags, and performs no external network, teacher,
model or arbitrary host actions.  The fixed local trace experiment executes
only bounded sandbox file writes/appends inside its own state directory.

All decisions (eligibility, dedup by evidence+capability, one-gap selection,
competing hypotheses, experiment design, judgment, retention/rejection/
deferral, reopening only on new relevant evidence) are Rust graph rules in
``seeds/autonomous_curiosity_investigation.json``.  This file only translates
I/O, verifies/forks checkpoints, executes the bounded trace probe, and commits
atomic durable state.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import http.client
import json
import math
import os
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

from domains.autonomous_curiosity import (  # noqa: E402
    CONCLUSION_TYPE,
    CONTROL_TYPE,
    EVIDENCE_TYPE,
    EXPERIMENT_TYPE,
    EXTERNAL_OBS_TYPE,
    GAP_TYPE,
    HYPOTHESIS_TYPE,
    INVESTIGATION_TYPE,
    OBSERVATION_TYPE,
    PROBE_TYPE,
    REQUEST_TYPE,
    RETAINED_TYPE,
    RUN_TYPE,
    SNAPSHOT_TYPE,
    TRACE_TYPE,
    WITNESS_TYPE,
    add_control_event,
    curiosity_counts,
    project_backlog,
    project_external_observation,
    project_replay_observation,
    project_trace_observation,
    structural_rows,
)
from domains.local_lesson_learning import bounded_turn  # noqa: E402
from domains.local_cue_category_learning import _query_for_message  # noqa: E402
from scripts.ocelot_independent_worker import (  # noqa: E402
    _append_line_fsync,
    _atomic_write_json,
    _canonical_json,
    _fsync_dir,
    _now_iso,
    _read_jsonl_keys,
    _settle_rules,
    _sha_bytes,
    _sha_file,
    _write_fsync,
    configure_worker_policies,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_curiosity_investigation"
SEEDS = (SEED_ID,)

COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_curiosity_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_curiosity_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_curiosity_summary.v1"
STATUS_SCHEMA = "ocelot.autonomous_curiosity_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_curiosity_rollback.v1"
OBSERVATION_SCHEMA = "ocelot.curiosity_observation.v1"
REQUEST_SCHEMA = "ocelot.curiosity_observation_request.v1"
REJECTED_SCHEMA = "ocelot.curiosity_observation_rejection.v1"
CONTROL_EVENT_SCHEMA = "ocelot.curiosity_control_event.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
CONTROL_SCHEMA = "ocelot.curiosity_control.v1"

DEFAULT_STATE = (
    os.environ.get("OCELOT_CURIOSITY_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
)
DEFAULT_WORKER_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)
DEFAULT_DAEMON_URL = "http://127.0.0.1:8788"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6
EXIT_FAULT = 70

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
WORKER_TEACHER_HOST_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
)
WORKER_LESSON_STAGING_TYPES = (
    "LocalLessonOrigin", "LessonCandidate",
)


class CuriosityError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(CuriosityError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(CuriosityError):
    exit_code = EXIT_CORRUPT


class StopFlagged(CuriosityError):
    exit_code = EXIT_STOP


class LimitExceeded(CuriosityError):
    exit_code = EXIT_LIMIT


class RollbackFailed(CuriosityError):
    exit_code = EXIT_ROLLBACK


# ---------------------------------------------------------------------------
# Protected state paths / config
# ---------------------------------------------------------------------------

class Paths:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).expanduser().resolve()

    @property
    def stop(self) -> Path:
        return self.root / "STOP"

    @property
    def lock(self) -> Path:
        return self.root / "curiosity.lock"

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
    def inbox_dir(self) -> Path:
        return self.root / "inbox"

    @property
    def observations(self) -> Path:
        return self.inbox_dir / "observations.jsonl"

    @property
    def rejected(self) -> Path:
        return self.inbox_dir / "rejected.jsonl"

    @property
    def outbox_dir(self) -> Path:
        return self.root / "outbox"

    @property
    def observation_requests(self) -> Path:
        return self.outbox_dir / "observation_requests.jsonl"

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
        for directory in (self.checkpoints, self.inbox_dir, self.outbox_dir,
                          self.history, self.forks_dir, self.sandbox_dir):
            directory.mkdir(parents=True, exist_ok=True)
            if directory.is_symlink():
                raise StateCorrupt(
                    f"subdirectory must not be symlink: {directory.name}")
            os.chmod(directory, 0o700)
        for file_path, mode in ((self.observations, 0o600),
                                (self.rejected, 0o600)):
            if not file_path.exists():
                fd = os.open(str(file_path),
                             os.O_WRONLY | os.O_CREAT, mode)
                os.close(fd)
            os.chmod(file_path, mode)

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


@dataclass
class Config:
    state: Path
    worker_state: Path
    daemon_url: str = DEFAULT_DAEMON_URL
    interval: float = 1.0
    once: bool = False
    max_cycles: int | None = None
    max_rows: int = 1200
    max_text_chars: int = 8000
    max_nodes: int = 100_000
    max_checkpoint_bytes: int = 64 * 1024 * 1024
    max_inbox_bytes: int = 4 * 1024 * 1024
    max_outbox_bytes: int = 4 * 1024 * 1024
    max_rejected_bytes: int = 2 * 1024 * 1024
    max_snapshots: int = 8
    max_obs_events_per_cycle: int = 64
    max_ledger_keys: int = 4096
    max_experiments_per_cycle: int = 8
    max_rounds: int = 8
    max_requests_emitted_per_run: int = 16
    max_worker_checkpoint_bytes: int = 64 * 1024 * 1024
    http_timeout: float = 2.0
    max_http_bytes: int = 4 * 1024 * 1024


# ---------------------------------------------------------------------------
# Lease / file helpers
# ---------------------------------------------------------------------------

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
                f"another curiosity writer holds {self.paths.lock}") from exc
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
# Loopback-only read-only daemon backlog read
# ---------------------------------------------------------------------------

def _parse_loopback_url(url: str) -> tuple[str, int]:
    text = str(url or "").strip()
    if not text.startswith("http://"):
        raise CuriosityError("daemon url must be loopback http://")
    rest = text[len("http://"):]
    if not rest or any(ch in rest for ch in " \\\t\r\n?#@"):
        raise CuriosityError("daemon url has unsupported authority/path")
    slash = rest.find("/")
    authority = rest if slash < 0 else rest[:slash]
    path = "" if slash < 0 else rest[slash:]
    if path not in ("", "/"):
        raise CuriosityError("daemon url must be a base URL without a path")
    if authority.startswith("["):
        end = authority.find("]")
        if end < 0:
            raise CuriosityError("bad ipv6 control url")
        host = authority[1:end]
        tail = authority[end + 1:]
        if tail:
            if not tail.startswith(":") or not tail[1:].isdigit():
                raise CuriosityError("bad ipv6 control port")
            port = int(tail[1:])
        else:
            port = 80
    elif ":" in authority:
        host, port_text = authority.rsplit(":", 1)
        if not host or not port_text.isdigit():
            raise CuriosityError("bad control authority")
        port = int(port_text)
    else:
        host, port = authority, 80
    if host.casefold() not in LOOPBACK_HOSTS:
        raise CuriosityError("refusing non-loopback daemon url host")
    if port < 1 or port > 65535:
        raise CuriosityError("daemon url port out of range")
    return host, port


def fetch_self_concerns(url: str, *, timeout: float = 2.0,
                        max_bytes: int = 4 * 1024 * 1024) -> list[Any]:
    host, port = _parse_loopback_url(url)
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/api/self_concerns", headers={
            "Accept": "application/json",
            "Connection": "close",
        })
        response = conn.getresponse()
        status = int(response.status)
        if 300 <= status < 400:
            raise CuriosityError(f"redirect_refused_{status}")
        if status != 200:
            raise CuriosityError(f"http_status_{status}")
        if (response.length is not None
                and response.length > max_bytes):
            raise LimitExceeded("response_content_length_exceeded")
        raw = response.read(max_bytes + 1)
    except CuriosityError:
        raise
    except Exception as exc:  # noqa: BLE001 -- no body/url in error
        raise CuriosityError(f"http_error_{type(exc).__name__}") from exc
    finally:
        with contextlib.suppress(Exception):
            conn.close()
    if len(raw) > max_bytes:
        raise LimitExceeded("response_quota_exceeded")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise CuriosityError(
            f"invalid_json_{type(exc).__name__}") from exc
    if not isinstance(obj, dict):
        raise CuriosityError("response_not_object")
    if "ok" in obj and obj.get("ok") is not True:
        raise CuriosityError("concerns_ok_false")
    rows = obj.get("self_concerns")
    if not isinstance(rows, list):
        raise CuriosityError("concerns_not_list")
    return rows


# ---------------------------------------------------------------------------
# Worker read-only verification and disposable forks
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class WorkerSnapshot:
    generation: int
    checkpoint_rel: str
    checkpoint_sha256: str
    checkpoint_bytes: bytes


def load_worker_snapshot(worker_state: Path, *,
                         max_bytes: int) -> WorkerSnapshot:
    root = Path(worker_state).expanduser().resolve()
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing to fork")
    commit_path = root / "commit.json"
    if not commit_path.is_file() or commit_path.is_symlink():
        raise StateCorrupt("worker commit manifest unavailable")
    try:
        manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"worker commit manifest unreadable: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get(
            "schema") != WORKER_COMMIT_SCHEMA:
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
    try:
        data = candidate.read_bytes()
    except OSError as exc:
        raise StateCorrupt(
            f"worker checkpoint unreadable: {type(exc).__name__}") from exc
    if len(data) != expected_bytes:
        raise StateCorrupt("worker checkpoint size mismatch")
    if hashlib_sha(data) != expected_sha:
        raise StateCorrupt("worker checkpoint sha256 mismatch")
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing to fork")
    return WorkerSnapshot(
        generation=int(manifest.get("generation") or 0),
        checkpoint_rel=rel,
        checkpoint_sha256=expected_sha,
        checkpoint_bytes=data,
    )


def hashlib_sha(data: bytes) -> str:
    return _sha_bytes(data)


def _fork_path(paths: Paths, tag: str) -> Path:
    return paths.forks_dir / (
        "fork-" + _sha_bytes(tag.encode("utf-8"))[:24] + ".save")


def _isolate_fork_teacher_host(fork: Any) -> int:
    """Tombstone teacher/host-minting rules inside the DISPOSABLE fork only.

    The production worker checkpoint is never modified.  This mechanical
    isolation boundary ensures an experiment fork cannot even stage a
    TeacherRequest/TeacherEvidence/HostAction or invoke a tool effect.
    """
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


def _with_worker_fork(snapshot: WorkerSnapshot, paths: Paths, tag: str,
                      action) -> Any:
    fork_path = _fork_path(paths, tag)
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
        return action(fork)
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        with contextlib.suppress(OSError):
            fork_path.unlink()


def _count_types(adapter: Any, types: tuple[str, ...]) -> int:
    total = 0
    for node_type in types:
        try:
            total += sum(1 for n in adapter.s.nodes(node_type)
                         if adapter.s.has_node(n))
        except Exception:
            pass
    return total


def _replay_worker_facts(snapshot: WorkerSnapshot, paths: Paths, *,
                         experiment_key: str, input_text: str,
                         max_text_chars: int) -> dict:
    session = "curiosity:" + _sha_bytes(
        experiment_key.encode("utf-8"))[:24]
    bounded_input = str(input_text or "")[:int(max_text_chars)]

    def action(fork: Any) -> dict:
        fork.inner.set_attr(
            fork.agent, "active_persistent_conversation_id", session)
        teacher_host_before = _count_types(fork, WORKER_TEACHER_HOST_TYPES)
        lesson_staging_before = _count_types(
            fork, WORKER_LESSON_STAGING_TYPES)
        nodes_before = fork.s.node_count()
        edges_before = fork.s.edge_count()
        mid, reply = bounded_turn(
            fork, bounded_input, speaker="IndependentCuriosityReplay")
        reply_text = str(reply or "")
        temporal_nodes = []
        try:
            if fork.s.has_node(mid):
                temporal_nodes = [
                    n for n in fork.inner.neighbours(
                        mid, "has_temporal_order_observation")
                    if fork.s.has_node(n)
                ]
        except Exception:
            temporal_nodes = []
        temporal_nodes.sort(key=lambda n: int(getattr(n, "value", n)))
        present = 1.0 if temporal_nodes else 0.0
        tattrs: dict = {}
        if temporal_nodes:
            tattrs = fork.s.node(temporal_nodes[0])["attrs"]
            tstatus = str(tattrs.get("status") or "pending")
        else:
            tstatus = "none"
        adopted_bindings = 0
        try:
            for node in fork.s.nodes("LearnedInstructionConstruction"):
                if fork.s.has_node(node) and str(
                        fork.s.node(node)["attrs"].get("status")
                        or "") == "adopted":
                    adopted_bindings += 1
        except Exception:
            pass
        query_answered = 0.0
        try:
            q = _query_for_message(fork, mid) or {}
            if float(q.get("answered") or 0.0) >= 1.0:
                query_answered = 1.0
        except Exception:
            query_answered = 0.0
        teacher_host_after = _count_types(fork, WORKER_TEACHER_HOST_TYPES)
        lesson_staging_after = _count_types(
            fork, WORKER_LESSON_STAGING_TYPES)
        return {
            "checkpoint_sha256": snapshot.checkpoint_sha256,
            "checkpoint_generation": snapshot.generation,
            "reply_present": 1.0 if reply_text.strip() else 0.0,
            "reply_len": len(reply_text),
            "reply_text": reply_text[:int(max_text_chars)],
            "temporal_observation_present": present,
            "temporal_observation_status": tstatus,
            "temporal_connective": str(tattrs.get("connective") or ""),
            "temporal_clause_a": str(tattrs.get("clause_a") or ""),
            "temporal_clause_b": str(tattrs.get("clause_b") or ""),
            "temporal_requested_order": str(
                tattrs.get("requested_order") or ""),
            "adopted_binding_count": adopted_bindings,
            "query_answered": query_answered,
            "teacher_or_host_effects": max(
                0, teacher_host_after - teacher_host_before),
            "lesson_staging_effects": max(
                0, lesson_staging_after - lesson_staging_before),
            "forbidden_effects": max(
                0, teacher_host_after - teacher_host_before)
            + max(0, lesson_staging_after - lesson_staging_before),
            "turn_new_nodes": max(0, fork.s.node_count() - nodes_before),
            "turn_new_edges": max(0, fork.s.edge_count() - edges_before),
        }

    return _with_worker_fork(
        snapshot, paths, experiment_key + ":replay", action)


def _probe_worker_reply(snapshot: WorkerSnapshot, paths: Paths, *,
                        experiment_key: str, case_id: int,
                        sentence: str, max_text_chars: int) -> dict:
    session = "curiosity:" + _sha_bytes(
        (experiment_key + ":" + str(case_id)).encode("utf-8"))[:24]

    def action(fork: Any) -> dict:
        fork.inner.set_attr(
            fork.agent, "active_persistent_conversation_id", session)
        _mid, reply = bounded_turn(
            fork, str(sentence)[:int(max_text_chars)],
            speaker="IndependentCuriosityReplay")
        text = str(reply or "")
        return {
            "reply_present": 1.0 if text.strip() else 0.0,
            "reply_len": len(text),
            "reply_text": text[:int(max_text_chars)],
        }

    return _with_worker_fork(
        snapshot, paths,
        experiment_key + ":probe:" + str(case_id), action)


def _execute_trace(snapshot: WorkerSnapshot, paths: Paths, *,
                   experiment_key: str, exp_attrs: dict,
                   max_text_chars: int) -> tuple[dict, list[dict]]:
    tok = _sha_bytes((experiment_key + ":trace").encode("utf-8"))[:10]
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
        order_raw = str(exp_attrs.get("requested_order") or "first").strip()
        order_word = "later" if order_raw.casefold() == "later" else "first"
        expected_label = (first_label if order_word == "first"
                          else second_label)
        other_label = (second_label if order_word == "first"
                       else first_label)
        template_true = str(exp_attrs.get("probe_template_true")
                            or "In \"{first} before {second}\", which "
                               "event happened {order}?")
        template_reversed = str(exp_attrs.get("probe_template_reversed")
                                or "In \"{second} after {first}\", which "
                                   "event happened {order}?")
        cases = [
            (0, template_true, 0.0, first_label),
            (1, template_reversed, 1.0, second_label),
        ]
        probes: list[dict] = []
        for case_id, template, reversed_flag, surface_first in cases:
            sentence = (template.replace("{first}", first_label)
                        .replace("{second}", second_label)
                        .replace("{order}", order_word))
            result = _probe_worker_reply(
                snapshot, paths, experiment_key=experiment_key,
                case_id=case_id, sentence=sentence,
                max_text_chars=max_text_chars)
            probes.append({
                "case_id": str(case_id),
                "mention_order_reversed": reversed_flag,
                "order_answer_label": expected_label,
                "order_other_label": other_label,
                "surface_first_label": surface_first,
                "reply_present": result["reply_present"],
                "reply_len": result["reply_len"],
                "reply_text": result["reply_text"],
                "trace_sha256": trace_sha,
                "checkpoint_sha256": snapshot.checkpoint_sha256,
            })
        trace = {
            "trace_sha256": trace_sha,
            "checkpoint_sha256": snapshot.checkpoint_sha256,
            "execution_verified": 1.0 if verified else 0.0,
            "event_count": len(events),
            "first_label": first_label,
            "second_label": second_label,
            "requested_order": order_word,
        }
        return trace, probes
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


# ---------------------------------------------------------------------------
# External observation intake (explicit provenance only)
# ---------------------------------------------------------------------------

def _clean_short(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _validate_observation_record(raw: bytes, *,
                                 max_text_chars: int
                                 ) -> tuple[dict | None, str | None, str]:
    if len(raw) > 64 * 1024:
        return None, "record_too_large", _sha_bytes(raw)
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception:
        return None, "invalid_json", _sha_bytes(raw)
    if not isinstance(obj, dict):
        return None, "record_not_object", _sha_bytes(raw)
    if obj.get("schema") != OBSERVATION_SCHEMA:
        return None, "schema_mismatch", _sha_bytes(raw)
    observation_key = _clean_short(obj.get("observation_key"), 200)
    request_key = _clean_short(obj.get("request_key"), 500)
    observed_kind = _clean_short(obj.get("observed_kind"), 120)
    observed_value_raw = obj.get("observed_value")
    if not observation_key:
        return None, "missing_observation_key", _sha_bytes(raw)
    if not request_key:
        return None, "missing_request_key", _sha_bytes(raw)
    if not observed_kind:
        return None, "missing_observed_kind", _sha_bytes(raw)
    if not isinstance(observed_value_raw, str) or not observed_value_raw.strip():
        return None, "missing_observed_value", _sha_bytes(raw)
    if len(observed_value_raw) > int(max_text_chars):
        return None, "observed_value_over_bound", _sha_bytes(raw)
    prov = obj.get("provenance")
    if not isinstance(prov, dict):
        return None, "missing_provenance", _sha_bytes(raw)
    producer = _clean_short(prov.get("producer"), 200)
    source = _clean_short(prov.get("source"), 300)
    observed_at = _clean_short(prov.get("observed_at"), 80)
    if not (producer and source and observed_at):
        return None, "incomplete_provenance", _sha_bytes(raw)
    event = {
        "schema": OBSERVATION_SCHEMA,
        "observation_key": observation_key,
        "request_key": request_key,
        "observed_kind": observed_kind,
        "observed_value": observed_value_raw,
        "provenance": {
            "producer": producer,
            "source": source,
            "observed_at": observed_at,
            "source_sha256": _clean_short(prov.get("source_sha256"), 128),
            "payload_sha256": _clean_short(
                prov.get("payload_sha256"), 128),
        },
    }
    digest = _sha_bytes(_canonical_json(event))
    event["event_sha256"] = digest
    return event, None, digest


def _reject_observation(paths: Paths, config: Config, *, line_no: int,
                        raw: bytes, reason: str) -> None:
    record = {
        "schema": REJECTED_SCHEMA,
        "line": int(line_no),
        "reason": str(reason)[:120],
        "input_sha256": _sha_bytes(raw),
        "recorded_at": _now_iso(),
    }
    with contextlib.suppress(LimitExceeded):
        if paths.rejected.exists() and (
                paths.rejected.stat().st_size
                + len(_canonical_json(record)) + 1 > config.max_rejected_bytes):
            return
        _append_line_fsync(
            paths.rejected, record, max_bytes=config.max_rejected_bytes)


def _ingest_observations(agent: Any, paths: Paths, manifest: dict,
                         config: Config) -> dict:
    cursor = dict(manifest.get("observation_cursor") or {
        "offset": 0, "line_count": 0})
    ledger = dict(manifest.get("observation_ledger") or {
        "next_seq": 1, "applied": {}})
    applied = dict(ledger.get("applied") or {})
    counts = {
        "accepted": 0, "duplicates": 0, "rejected": 0,
        "cursor_advanced": False, "ledger_changed": False,
    }
    if not paths.observations.exists():
        return counts
    offset = int(cursor.get("offset") or 0)
    line_count = int(cursor.get("line_count") or 0)
    file_size = paths.observations.stat().st_size
    if offset > file_size:
        raise StateCorrupt("observation inbox cursor beyond file end")
    read_bytes = 0
    processed = 0
    pos = offset
    with paths.observations.open("rb") as handle:
        handle.seek(offset)
        while processed < int(config.max_obs_events_per_cycle):
            line_start = handle.tell()
            raw = handle.readline()
            if not raw:
                break
            if not raw.endswith(b"\n"):
                break
            read_bytes += len(raw)
            if read_bytes > int(config.max_inbox_bytes):
                raise LimitExceeded("observation inbox batch exceeds bound")
            pos = line_start + len(raw)
            line_count += 1
            processed += 1
            line_no = line_count
            event, error, digest = _validate_observation_record(
                raw, max_text_chars=config.max_text_chars)
            if event is None:
                counts["rejected"] += 1
                _reject_observation(paths, config, line_no=line_no,
                                    raw=raw, reason=str(error))
                continue
            key = str(event["observation_key"])
            prior = applied.get(key)
            if prior is not None:
                if isinstance(prior, dict) and str(
                        prior.get("sha256") or "") == digest:
                    counts["duplicates"] += 1
                    continue
                counts["rejected"] += 1
                _reject_observation(
                    paths, config, line_no=line_no, raw=raw,
                    reason="observation_key_payload_conflict")
                continue
            node = project_external_observation(agent, event)
            if node is None:
                counts["rejected"] += 1
                _reject_observation(paths, config, line_no=line_no,
                                    raw=raw, reason="projection_failed")
                continue
            seq = int(ledger.get("next_seq") or 1)
            applied[key] = {
                "seq": seq,
                "sha256": digest,
                "line": line_no,
                "observed_kind": str(event.get("observed_kind") or ""),
            }
            ledger["next_seq"] = seq + 1
            counts["accepted"] += 1
            counts["ledger_changed"] = True
    # Bounded ledger retention.
    keep = max(1, int(config.max_ledger_keys))
    if len(applied) > keep:
        ordered = sorted(applied.items(),
                         key=lambda item: int(
                             (item[1] or {}).get("seq") or 0))
        for key, _value in ordered[:len(applied) - keep]:
            applied.pop(key, None)
    ledger["applied"] = applied
    if pos != offset or line_count != int(cursor.get("line_count") or 0):
        counts["cursor_advanced"] = True
        manifest["observation_cursor"] = {
            "offset": int(pos),
            "line_count": int(line_count),
        }
    manifest["observation_ledger"] = ledger
    return counts


# ---------------------------------------------------------------------------
# Graph readback helpers / experiment processing
# ---------------------------------------------------------------------------

def _node_by_key(agent: Any, node_type: str, key: str, value: str) -> Any | None:
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get(key) or "") == str(value):
                return node
    except Exception:
        pass
    return None


def _open_gaps(agent: Any) -> list[Any]:
    out = []
    try:
        for node in agent.s.nodes(GAP_TYPE):
            if agent.s.has_node(node) and str(
                    agent.s.node(node)["attrs"].get("status") or "") == "open":
                out.append(node)
    except Exception:
        pass
    return out


def _pending_run(agent: Any) -> Any | None:
    try:
        for node in agent.s.nodes(RUN_TYPE):
            if agent.s.has_node(node) and str(
                    agent.s.node(node)["attrs"].get("status")
                    or "") == "pending":
                return node
    except Exception:
        pass
    return None


def _add_run(agent: Any, snapshot_sha: str, generation: int = 0) -> Any:
    open_keys = sorted(
        str(agent.s.node(node)["attrs"].get("gap_key") or "")
        for node in _open_gaps(agent))
    seed = _canonical_json({
        "snapshot_sha256": str(snapshot_sha),
        "generation": int(generation or 0),
        "open_gap_keys": open_keys,
    })
    run_key = "run:" + _sha_bytes(seed)[:24]
    node = agent.s.add_node(RUN_TYPE, {
        "run_key": run_key,
        "status": "pending",
        "snapshot_sha256": snapshot_sha,
        "provenance": "bounded_curiosity_run_trigger",
    })
    agent.inner.add_edge_unchecked(agent.agent, "has_curiosity_run", node)
    return node


def _pending_experiments(agent: Any) -> list[Any]:
    out = []
    try:
        for node in agent.s.nodes(EXPERIMENT_TYPE):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get("status")
                   or "") == "pending":
                out.append(node)
    except Exception:
        return []
    out.sort(key=lambda n: str(
        agent.s.node(n)["attrs"].get("experiment_key") or ""))
    return out


def _input_for_experiment(agent: Any, experiment_attrs: dict) -> str:
    gap_key = str(experiment_attrs.get("gap_key") or "")
    gap = _node_by_key(agent, GAP_TYPE, "gap_key", gap_key)
    if gap is None:
        return ""
    try:
        evidences = [n for n in agent.inner.neighbours(
            gap, "about_evidence") if agent.s.has_node(n)]
    except Exception:
        evidences = []
    if not evidences:
        return ""
    return str(agent.s.node(evidences[0])["attrs"].get("input_text") or "")


def _process_pending_experiments(agent: Any, paths: Paths, config: Config,
                                 snapshot: WorkerSnapshot) -> dict:
    counts = {"replay_executed": 0, "trace_executed": 0,
              "still_pending": 0}
    pending = _pending_experiments(agent)
    if not pending:
        return counts
    for exp_node in pending[:int(config.max_experiments_per_cycle)]:
        attrs = dict(agent.s.node(exp_node)["attrs"])
        experiment_key = str(attrs.get("experiment_key") or "")
        investigation_key = str(attrs.get("investigation_key") or "")
        gap_key = str(attrs.get("gap_key") or "")
        probe_kind = str(attrs.get("probe_kind") or "")
        if not experiment_key:
            continue
        if probe_kind == "worker_checkpoint_replay":
            key = "obs:" + experiment_key
            if _node_by_key(agent, OBSERVATION_TYPE,
                            "observation_key", key) is not None:
                counts["still_pending"] += 1
                continue
            input_text = _input_for_experiment(agent, attrs)
            facts = _replay_worker_facts(
                snapshot, paths, experiment_key=experiment_key,
                input_text=input_text, max_text_chars=config.max_text_chars)
            obs = project_replay_observation(
                agent, experiment_key=experiment_key,
                investigation_key=investigation_key, gap_key=gap_key,
                facts=facts, provenance="disposable_worker_checkpoint_fork")
            if obs is not None:
                agent.inner.add_edge_unchecked(
                    obs, "observed_for_experiment", exp_node)
                inv = _node_by_key(
                    agent, INVESTIGATION_TYPE, "investigation_key",
                    investigation_key)
                if inv is not None:
                    agent.inner.add_edge_unchecked(
                        obs, "observed_for_investigation", inv)
            counts["replay_executed"] += 1
        elif probe_kind == "executed_trace_order_probe":
            key = "tobs:" + experiment_key
            if _node_by_key(agent, TRACE_TYPE,
                            "observation_key", key) is not None:
                counts["still_pending"] += 1
                continue
            trace, probes = _execute_trace(
                snapshot, paths, experiment_key=experiment_key,
                exp_attrs=attrs, max_text_chars=config.max_text_chars)
            projected = project_trace_observation(
                agent, experiment_key=experiment_key,
                investigation_key=investigation_key, trace=trace,
                probes=probes)
            trace_node = projected["trace_node"]
            agent.inner.add_edge_unchecked(
                trace_node, "observed_for_experiment", exp_node)
            for probe_node in projected["probe_nodes"]:
                agent.inner.add_edge_unchecked(
                    probe_node, "part_of_experiment", exp_node)
            counts["trace_executed"] += 1
        else:
            counts["still_pending"] += 1
            continue
    return counts


def _reconcile_observation_requests(agent: Any, paths: Paths,
                                    config: Config) -> int:
    emitted = 0
    existing = _read_jsonl_keys(paths.observation_requests, "request_key")
    try:
        nodes = sorted(
            agent.s.nodes(REQUEST_TYPE),
            key=lambda n: int(getattr(n, "value", n)))
    except Exception:
        return 0
    for node in nodes:
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        key = str(attrs.get("request_key") or "")
        if not key or key in existing:
            continue
        if emitted >= int(config.max_requests_emitted_per_run):
            break
        record = {
            "schema": REQUEST_SCHEMA,
            "request_key": key,
            "gap_key": attrs.get("gap_key"),
            "capability_key": attrs.get("capability_key"),
            "evidence_sha": attrs.get("evidence_sha"),
            "requested_observation": attrs.get("requested_observation"),
            "discriminating_dimension": attrs.get("discriminating_dimension"),
            "status_at_emit": attrs.get("status"),
            "provenance": attrs.get("provenance"),
            "emitted_at": _now_iso(),
        }
        try:
            _append_line_fsync(
                paths.observation_requests, record,
                max_bytes=config.max_outbox_bytes)
            existing.add(key)
            emitted += 1
        except LimitExceeded:
            raise
    return emitted


# ---------------------------------------------------------------------------
# Commit / verify / initialize / rollback
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "backlog_fetches": 0,
        "rows_projected": 0,
        "observations_accepted": 0,
        "observations_duplicates": 0,
        "observations_rejected": 0,
        "replay_forks_executed": 0,
        "trace_forks_executed": 0,
        "observation_requests_emitted": 0,
        "rollbacks": 0,
        "controls_applied": 0,
        "teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "external_network_calls_attempted": 0,
    }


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
    agent = WorldAdapter(seeds=SEEDS)
    tmp_path = None
    try:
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
            "generation": generation,
            "phase": "baseline",
            "label": "initial_seed_boot",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": size,
            "graph": _graph_stats(agent),
            "observation_cursor": {"offset": 0, "line_count": 0},
            "observation_ledger": {"next_seq": 1, "applied": {}},
            "counters": _initial_counters(),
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
    # Disposable fork/sandbox leftovers are always safe to remove at start.
    for directory in (paths.forks_dir, paths.sandbox_dir):
        with contextlib.suppress(OSError):
            for item in list(directory.iterdir()):
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink()
    return removed


def _commit_generation(agent: Any, paths: Paths, state: dict, *,
                       config: Config, label: str = "",
                       phase: str = "cycle") -> dict:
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
            "observation_cursor_retained": bool(
                manifest.get("observation_cursor")),
            "observation_ledger_retained": bool(
                manifest.get("observation_ledger")),
        }


# ---------------------------------------------------------------------------
# Bounded run
# ---------------------------------------------------------------------------

_SIGNAL_STOP = False


def _handle_signal(_signum: int, _frame: Any) -> None:
    global _SIGNAL_STOP
    _SIGNAL_STOP = True


def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None) -> dict:
    counts = curiosity_counts(agent) if agent is not None else {}
    return {
        "schema": SUMMARY_SCHEMA,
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


def _write_run_records(paths: Paths, summary: dict) -> None:
    with contextlib.suppress(Exception):
        _atomic_write_json(paths.last_run, summary)
    with contextlib.suppress(Exception):
        _atomic_write_json(paths.health, {
            "schema": HEALTH_SCHEMA,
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
            "stop_flag_present": paths.stop.exists(),
            "last_error": summary.get("error"),
            "privacy": summary.get("privacy"),
        })


def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    # Fail closed before creating/writing anything if either STOP is present.
    if paths.stop.exists():
        summary = _safe_summary(None, {}, status="stopped_by_flag",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": "own STOP flag present"})
        return EXIT_STOP, summary
    if (worker_root / "STOP").exists():
        summary = _safe_summary(None, {}, status="stopped_by_worker_flag",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": "worker STOP flag present"})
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
            if paths.stop.exists():
                raise StopFlagged("STOP flag present after lease")
            # Fetch first: a daemon outage fails closed before any state write.
            rows = fetch_self_concerns(
                config.daemon_url, timeout=config.http_timeout,
                max_bytes=config.max_http_bytes)
            # Verify worker checkpoint read-only before any exploration.
            snapshot = load_worker_snapshot(
                worker_root, max_bytes=config.max_worker_checkpoint_bytes)
            manifest, agent = _load_or_init(paths, config)
            _cleanup_orphans(paths, manifest)
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["cycles"] = int(counters.get("cycles") or 0) + 1
            counters["backlog_fetches"] = int(
                counters.get("backlog_fetches") or 0) + 1
            graph_changed = False
            manifest_changed = False
            try:
                projection = project_backlog(
                    agent, rows, max_rows=config.max_rows,
                    max_text_chars=config.max_text_chars)
                if projection.get("changed"):
                    graph_changed = True
                counters["rows_projected"] = int(
                    counters.get("rows_projected") or 0) + int(
                        projection.get("rows_projected") or 0)
                obs_intake = _ingest_observations(
                    agent, paths, manifest, config)
                if obs_intake["accepted"]:
                    graph_changed = True
                    counters["observations_accepted"] = int(
                        counters.get("observations_accepted") or 0) + int(
                            obs_intake["accepted"])
                counters["observations_duplicates"] = int(
                    counters.get("observations_duplicates") or 0) + int(
                        obs_intake["duplicates"])
                counters["observations_rejected"] = int(
                    counters.get("observations_rejected") or 0) + int(
                        obs_intake["rejected"])
                if obs_intake["cursor_advanced"] or obs_intake[
                        "ledger_changed"]:
                    manifest_changed = True
                steps = _settle_rules(agent, rounds=6, max_steps=6000)
                if steps > 0:
                    graph_changed = True
                # One bounded selection trigger per invocation when open gaps exist.
                if _open_gaps(agent) and _pending_run(agent) is None:
                    _add_run(
                        agent, projection.get("snapshot_sha256") or "",
                        int(manifest.get("generation") or 0))
                    graph_changed = True
                    steps = _settle_rules(agent, rounds=6, max_steps=6000)
                    if steps > 0:
                        graph_changed = True
                processed = {
                    "replay_forks_executed": 0,
                    "trace_forks_executed": 0,
                }
                for _round in range(max(1, int(config.max_rounds))):
                    steps = _settle_rules(agent, rounds=6, max_steps=6000)
                    if steps > 0:
                        graph_changed = True
                    exp_counts = _process_pending_experiments(
                        agent, paths, config, snapshot)
                    if exp_counts["replay_executed"] or exp_counts[
                            "trace_executed"]:
                        graph_changed = True
                        processed["replay_forks_executed"] += int(
                            exp_counts["replay_executed"])
                        processed["trace_forks_executed"] += int(
                            exp_counts["trace_executed"])
                        steps = _settle_rules(
                            agent, rounds=6, max_steps=6000)
                        if steps > 0:
                            graph_changed = True
                        continue
                    if steps == 0:
                        break
                final_steps = _settle_rules(
                    agent, rounds=6, max_steps=6000)
                if final_steps > 0:
                    graph_changed = True
                counters["replay_forks_executed"] = int(
                    counters.get("replay_forks_executed") or 0) + int(
                        processed["replay_forks_executed"])
                counters["trace_forks_executed"] = int(
                    counters.get("trace_forks_executed") or 0) + int(
                        processed["trace_forks_executed"])
                emitted = _reconcile_observation_requests(
                    agent, paths, config)
                counters["observation_requests_emitted"] = int(
                    counters.get("observation_requests_emitted") or 0
                ) + int(emitted)
                idle = not (graph_changed or manifest_changed)
                committed = False
                if not idle:
                    if paths.stop.exists():
                        raise StopFlagged("STOP flag present before commit")
                    counters["commits"] = int(
                        counters.get("commits") or 0) + 1
                    manifest = dict(manifest)
                    manifest["counters"] = counters
                    manifest = _commit_generation(
                        agent, paths, manifest, config=config,
                        label="bounded_curiosity_cycle", phase="cycle")
                    committed = True
                else:
                    # Idle repeat: no graph write, no checkpoint, no commit.
                    manifest["counters"] = counters
                summary = _safe_summary(
                    agent, manifest, status=(
                        "committed" if committed else "idle"),
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "committed": committed,
                        "idle": idle,
                        "projection": {
                            k: v for k, v in projection.items()
                            if k in ("rows_seen", "rows_projected",
                                     "rows_skipped_over_bound",
                                     "malformed_rows",
                                     "evidence_added", "evidence_updated",
                                     "snapshot_added",
                                     "snapshot_unchanged",
                                     "snapshot_sha256")
                        },
                        "observation_intake": obs_intake,
                        "experiments": processed,
                        "observation_requests_emitted": int(emitted),
                        "worker_checkpoint_generation":
                            snapshot.generation,
                        "worker_checkpoint_sha256":
                            snapshot.checkpoint_sha256,
                    })
                _write_run_records(paths, summary)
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
    except CuriosityError as exc:
        summary = _safe_summary(None, {}, status="error",
                                wall_seconds=time.monotonic() - started,
                                extra={"error": str(exc)})
        return int(getattr(exc, "exit_code", EXIT_ERROR)), summary


# ---------------------------------------------------------------------------
# Operator control (withdraw / restore retained knowledge)
# ---------------------------------------------------------------------------

def apply_control(config: Config, *, action: str, knowledge_key: str) -> dict:
    if action not in {"withdraw", "restore"}:
        raise CuriosityError("control action must be withdraw or restore")
    paths = Paths(config.state)
    paths.ensure()
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing control")
    if (Path(config.worker_state).expanduser().resolve()
            / "STOP").exists():
        raise StopFlagged("worker STOP flag present; refusing control")
    with WriterLease(paths):
        manifest, agent = _load_or_init(paths, config)
        try:
            control_key = "ctl:" + _sha_bytes(
                f"{action}:{knowledge_key}:{time.time_ns()}".encode(
                    "utf-8"))[:24]
            node = add_control_event(
                agent, action=action, knowledge_key=knowledge_key,
                control_key=control_key)
            _settle_rules(agent, rounds=4, max_steps=4000)
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["controls_applied"] = int(
                counters.get("controls_applied") or 0) + 1
            counters["commits"] = int(counters.get("commits") or 0) + 1
            manifest = dict(manifest)
            manifest["counters"] = counters
            manifest = _commit_generation(
                agent, paths, manifest, config=config,
                label=f"control_{action}", phase="control")
            km = _node_by_key(agent, RETAINED_TYPE, "knowledge_key",
                              knowledge_key)
            return {
                "schema": CONTROL_SCHEMA,
                "status": "applied",
                "action": action,
                "knowledge_key": knowledge_key,
                "control_key": control_key,
                "control_node_id": int(getattr(node, "value", node)),
                "knowledge_status": (
                    agent.s.node(km)["attrs"].get("status")
                    if km is not None and agent.s.has_node(km) else None),
                "knowledge_found": km is not None,
                "generation": manifest["generation"],
                "checkpoint_sha256": manifest["checkpoint_sha256"],
                "counts": curiosity_counts(agent),
            }
        finally:
            with contextlib.suppress(Exception):
                agent.close()


# ---------------------------------------------------------------------------
# Status / health readback (privacy-safe, no raw text)
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False,
                 worker_state: Path | None = None) -> dict:
    paths = Paths(paths.root)
    result: dict[str, Any] = {
        "schema": STATUS_SCHEMA,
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
    if paths.health.exists():
        with contextlib.suppress(Exception):
            health = json.loads(paths.health.read_text(encoding="utf-8"))
            result["health"] = {
                k: health.get(k) for k in (
                    "schema", "status", "generation", "active_checkpoint",
                    "checkpoint_sha256", "graph", "counts",
                    "stop_flag_present", "last_error",
                    "last_heartbeat")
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
                "observation_cursor": manifest.get("observation_cursor"),
                "observation_ledger_keys": len(
                    (manifest.get("observation_ledger") or {}).get(
                        "applied") or {}),
                "snapshot_generations": [
                    snap.get("generation")
                    for snap in manifest.get("snapshots") or []],
            })
            if verify_load:
                agent = _verify_checkpoint(paths, manifest, load=True)
                try:
                    result["verified_load"] = True
                    result["counts"] = curiosity_counts(agent)
                    result["structure"] = structural_rows(agent)
                finally:
                    with contextlib.suppress(Exception):
                        agent.close()
        except CuriosityError as exc:
            result["state_error"] = str(exc)
    result["privacy"] = {
        "raw_text_in_status": False,
        "raw_text_in_health": False,
        "raw_text_in_last_run": False,
    }
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=Path(args.state),
        worker_state=Path(args.worker_state),
        daemon_url=str(args.daemon_url),
        interval=float(args.interval),
        once=bool(getattr(args, "once", False)),
        max_cycles=(int(args.max_cycles)
                    if getattr(args, "max_cycles", None) is not None else None),
        max_rows=int(getattr(args, "max_rows", 1200)),
        max_text_chars=int(getattr(args, "max_text_chars", 8000)),
        max_nodes=int(getattr(args, "max_nodes", 100_000)),
        max_checkpoint_bytes=int(getattr(
            args, "max_checkpoint_bytes", 64 * 1024 * 1024)),
        max_inbox_bytes=int(getattr(
            args, "max_inbox_bytes", 4 * 1024 * 1024)),
        max_outbox_bytes=int(getattr(
            args, "max_outbox_bytes", 4 * 1024 * 1024)),
        max_rejected_bytes=int(getattr(
            args, "max_rejected_bytes", 2 * 1024 * 1024)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
        max_obs_events_per_cycle=int(getattr(
            args, "max_obs_events_per_cycle", 64)),
        max_ledger_keys=int(getattr(args, "max_ledger_keys", 4096)),
        max_experiments_per_cycle=int(getattr(
            args, "max_experiments_per_cycle", 8)),
        max_rounds=int(getattr(args, "max_rounds", 8)),
        max_requests_emitted_per_run=int(getattr(
            args, "max_requests_emitted_per_run", 16)),
        max_worker_checkpoint_bytes=int(getattr(
            args, "max_worker_checkpoint_bytes", 64 * 1024 * 1024)),
    )


def _add_state_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    _add_state_args(parser)
    parser.add_argument("--daemon-url", default=DEFAULT_DAEMON_URL)
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--max-cycles", type=int, default=None)
    parser.add_argument("--max-rows", type=int, default=1200)
    parser.add_argument("--max-text-chars", type=int, default=8000)
    parser.add_argument("--max-nodes", type=int, default=100_000)
    parser.add_argument("--max-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)
    parser.add_argument("--max-inbox-bytes", type=int,
                        default=4 * 1024 * 1024)
    parser.add_argument("--max-outbox-bytes", type=int,
                        default=4 * 1024 * 1024)
    parser.add_argument("--max-rejected-bytes", type=int,
                        default=2 * 1024 * 1024)
    parser.add_argument("--max-snapshots", type=int, default=8)
    parser.add_argument("--max-obs-events-per-cycle", type=int, default=64)
    parser.add_argument("--max-ledger-keys", type=int, default=4096)
    parser.add_argument("--max-experiments-per-cycle", type=int, default=8)
    parser.add_argument("--max-rounds", type=int, default=8)
    parser.add_argument("--max-requests-emitted-per-run", type=int,
                        default=16)
    parser.add_argument("--max-worker-checkpoint-bytes", type=int,
                        default=64 * 1024 * 1024)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Autonomous curiosity investigator (read-only backlog, "
                    "disposable worker checkpoint forks, own protected state)")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run one bounded investigation cycle")
    _add_run_args(run_p)

    init_p = sub.add_parser("init", help="initialize disposable state")
    _add_state_args(init_p)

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

    ctl_p = sub.add_parser("control",
                           help="operator withdraw/restore retained knowledge")
    _add_state_args(ctl_p)
    ctl_p.add_argument("--action", choices=("withdraw", "restore"),
                       required=True)
    ctl_p.add_argument("--knowledge-key", required=True)

    args = parser.parse_args(argv)
    if args.command == "init":
        paths = Paths(Path(args.state).expanduser())
        config = Config(state=paths.root,
                        worker_state=Path(args.worker_state).expanduser())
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
        except CuriosityError as exc:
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
            worker_state=Path(args.worker_state).expanduser())
        print(json.dumps(result, indent=2, sort_keys=True))
        return EXIT_OK
    if args.command == "rollback":
        paths = Paths(Path(args.state).expanduser())
        config = Config(
            state=paths.root,
            worker_state=Path(args.worker_state).expanduser(),
            max_snapshots=int(args.max_snapshots))
        try:
            result = rollback_state(
                paths, to_generation=int(args.to_generation),
                config=config, reason=args.reason)
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        except CuriosityError as exc:
            print(json.dumps({
                "status": "rollback_failed" if isinstance(
                    exc, RollbackFailed) else "error",
                "error": str(exc),
            }, sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    if args.command == "control":
        config = Config(state=Path(args.state).expanduser(),
                        worker_state=Path(args.worker_state).expanduser())
        try:
            result = apply_control(
                config, action=str(args.action),
                knowledge_key=str(args.knowledge_key))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        except CuriosityError as exc:
            print(json.dumps({
                "status": "error",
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
            if code in (EXIT_STOP,):
                return code
            if config.max_cycles is not None and cycles >= config.max_cycles:
                return code
            time.sleep(max(0.0, float(config.interval)))
        return last_code
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
