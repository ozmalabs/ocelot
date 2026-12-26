#!/usr/bin/env python3
"""Additive v3 autonomous causal investigator: graph-native session partition.

V3 combines the validated v2 graph-native parser + arbitration guard with an
engineered session partition so ordinary worker temporal responses never leak
or bind another session's event clauses while same-session follow-ups remain
correct.  All semantic decisions live in graph rules (new v3 seed templates +
scoped session guards appended to existing consumer rule ``where`` clauses);
this file only performs mechanical I/O, disposable checkpoint construction,
fresh-subprocess ordinary-worker probes and guarded operator commands.

No live state is written, no daemon/network/teacher/model call exists, and the
ordinary worker source is never modified or runtime-wrapped.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from domains import autonomous_causal_investigator_v3 as cv  # noqa: E402
from scripts import ocelot_causal_worker as causal_worker  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_causal_investigator_v3"
VERSION = "3.0.0"
COMMIT_SCHEMA = "ocelot.autonomous_causal_investigator_v3_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_causal_investigator_v3_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_causal_investigator_v3_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_causal_investigator_v3_run.v1"
STATUS_SCHEMA = "ocelot.autonomous_causal_investigator_v3_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_causal_investigator_v3_rollback.v1"
CANDIDATE_SCHEMA = "ocelot.causal_v3_repair_candidate.v1"
APPLIED_SCHEMA = "ocelot.causal_v3_worker_application.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
EXPERIMENTS_COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"
MANIFEST_SCHEMA_V2 = "ocelot.causal_investigator_v2_manifest.v1"
MANIFEST_SCHEMA_V3 = "ocelot.causal_investigator_v3_manifest.v1"

PARSER_TEMPLATE = "graph_native_parser_v1"
GUARD_TEMPLATE = "arbitration_guard_v2"
SHAM_TEMPLATE = "sham_marker_v1"
SESSION_TEMPLATE = "session_partition_v3"
CONSUMER_GUARD_TEMPLATE = "session_consumer_guard_v3"
REPAIR_KEY = "repair:session_partition_v3"

DEFAULT_STATE = (
    os.environ.get("OCELOT_CAUSAL_INVESTIGATOR_V3_STATE")
    or str(Path.home() / ".local/state/"
           "ocelot-autonomous-causal-investigator-v3")
)
DEFAULT_WORKER_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)
DEFAULT_CURIOSITY_STATE = (
    os.environ.get("OCELOT_CURIOSITY_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
)
DEFAULT_EXPERIMENTS_STATE = (
    os.environ.get("OCELOT_EXPERIMENTS_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-experiments")
)
DEFAULT_SOURCE_ROOT = str(ROOT)
DEFAULT_VALIDATION_MANIFEST = str(
    ROOT / "evaluation/reports/"
    "ocelot_autonomous_causal_investigator_v2_validation_cases_20261219.json")
DEFAULT_SESSION_MANIFEST = str(
    ROOT / "evaluation/reports/"
    "ocelot_autonomous_causal_investigator_v3_validation_cases_20261219.json")
PROBE_SCRIPT = ROOT / "scripts/ocelot_causal_v3_worker_probe.py"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6
EXIT_STALE_BASE = 6
EXIT_VERIFY = 6
EXIT_FAULT = 70

FORBIDDEN_NODE_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
)
FORBIDDEN_TERM_TOKENS = (
    "usetool", "calltool", "invoketool", "readfile", "writefile",
    "teacherrequest", "hostaction", "subprocess", "http", "expected_label",
    "expected answer", "answer_text",
)
ALLOWED_TERM_TYPES = {
    "And", "Or", "Not", "Eq", "Gt", "Gte", "Lt", "Lte", "Attr", "Lit",
    "Var", "Count", "Filter", "FilterList", "NodesOfType", "Neighbours",
    "InNeighbours", "MapNeighbours", "StringConcat", "StrCount",
    "StringIndexOf", "StringSlice", "StripChars", "IfThenElse", "Plus",
    "Min", "Max", "Minus", "Exists", "Argmax", "Argmin", "In", "SetT",
    "TypeOf", "Str", "Replace", "Split", "Pick",
}
ALLOWED_V2_ADD_NODE_TYPES = (
    "CausalV2ParseCandidate", "TemporalOrderingObservation",
)
ALLOWED_V3_ADD_NODE_TYPES = ("TemporalOrderingObservation",)
ALLOWED_V2_ADD_EDGE_TYPES = (
    "has_causal_v2_parse_candidate", "has_temporal_order_observation",
)
ALLOWED_V3_ADD_EDGE_TYPES = (
    "has_temporal_order_observation", "derived_from_temporal_observation",
    "uses_prior_user_turn",
)
ALLOWED_V3_DEL_EDGE_TYPES = (
    "derived_from_temporal_observation", "uses_prior_user_turn",
    "follows_turn",
)
ALLOWED_CANDIDATE_NODE_TYPES = (
    "CausalV2RepairPolicy", "CausalV3SessionPolicy",
)
ALLOWED_CANDIDATE_EDGE_TYPES = (
    "has_causal_v2_repair_policy", "has_causal_v3_session_policy",
)

COMPARISON_KEYS = ("name", "area", "order", "latency_class", "match",
                   "where", "effects", "batch")
BODY_KEYS = ("name", "area", "order", "latency_class", "match", "effects",
             "batch")


class CausalError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(CausalError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(CausalError):
    exit_code = EXIT_CORRUPT


class StopFlagged(CausalError):
    exit_code = EXIT_STOP


class LimitExceeded(CausalError):
    exit_code = EXIT_LIMIT


class StaleBase(CausalError):
    exit_code = EXIT_STALE_BASE


class RollbackFailed(CausalError):
    exit_code = EXIT_ROLLBACK


class VerificationFailed(CausalError):
    exit_code = EXIT_VERIFY


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%S.%fZ")


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_text(value: Any) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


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


def _sha_obj(obj: Any) -> str:
    return _sha_bytes(_canonical_json(obj))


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


def _atomic_json(path: Path, obj: Any) -> None:
    _write_fsync(path, (json.dumps(
        obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
            "utf-8"))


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
        return self.root / "causal_v3.lock"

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
    def forks_dir(self) -> Path:
        return self.root / "forks"

    @property
    def candidate_dir(self) -> Path:
        return self.root / "candidate"

    @property
    def candidate_checkpoint(self) -> Path:
        return self.candidate_dir / "checkpoint.save"

    @property
    def candidate_parent(self) -> Path:
        return self.candidate_dir / "parent.snap"

    @property
    def candidate_manifest(self) -> Path:
        return self.candidate_dir / "manifest.json"

    @property
    def candidate_v2_parser(self) -> Path:
        return self.candidate_dir / "v2_parser_bundle.json"

    @property
    def candidate_v2_guard(self) -> Path:
        return self.candidate_dir / "v2_guard_rule.json"

    @property
    def candidate_session_rules(self) -> Path:
        return self.candidate_dir / "session_rules.json"

    @property
    def candidate_guard_spec(self) -> Path:
        return self.candidate_dir / "consumer_guard_spec.json"

    @property
    def applied(self) -> Path:
        return self.root / "applied.json"

    def ensure(self) -> None:
        if self.root.is_symlink():
            raise StateCorrupt("state directory must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        for directory in (self.checkpoints, self.history, self.forks_dir,
                          self.candidate_dir):
            directory.mkdir(parents=True, exist_ok=True)
            if directory.is_symlink():
                raise StateCorrupt(
                    f"subdirectory must not be symlink: {directory.name}")
            os.chmod(directory, 0o700)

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
    worker_state: str = DEFAULT_WORKER_STATE
    curiosity_state: str = DEFAULT_CURIOSITY_STATE
    experiments_state: str = DEFAULT_EXPERIMENTS_STATE
    source_root: str = DEFAULT_SOURCE_ROOT
    validation_manifest: str = DEFAULT_VALIDATION_MANIFEST
    session_manifest: str = DEFAULT_SESSION_MANIFEST
    once: bool = False
    max_cycles: int | None = 1
    max_nodes: int = 400_000
    max_edges: int = 2_000_000
    max_checkpoint_bytes: int = 128 * 1024 * 1024
    max_upstream_checkpoint_bytes: int = 128 * 1024 * 1024
    max_snapshots: int = 8
    max_manifest_bytes: int = 8 * 1024 * 1024
    max_reply_chars: int = 8000
    max_probe_timeout: int = 120


class WriterLease:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self._handle: Any = None

    def acquire(self) -> None:
        self.paths.root.mkdir(parents=True, exist_ok=True)
        os.chmod(self.paths.root, 0o700)
        handle = self.paths.lock.open("a+b")
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            handle.close()
            raise LeaseHeld("causal v3 investigator lease held") from exc
        self._handle = handle
        _atomic_json(self.paths.lease, {
            "schema": LEASE_SCHEMA,
            "pid": os.getpid(),
            "host": socket.gethostname(),
            "acquired_at": _now_iso(),
        })
        os.chmod(self.paths.lease, 0o600)

    def release(self) -> None:
        if self._handle is None:
            return
        with contextlib.suppress(FileNotFoundError):
            self.paths.lease.unlink()
        with contextlib.suppress(OSError):
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            self._handle.close()
        self._handle = None

    def __enter__(self) -> "WriterLease":
        self.acquire()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.release()


def _lease_active(paths: Paths) -> tuple[bool, dict | None]:
    if not paths.lock.exists():
        return False, None
    holder = None
    if paths.lease.exists():
        with contextlib.suppress(Exception):
            raw = json.loads(paths.lease.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                holder = raw
    try:
        with paths.lock.open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            return False, holder
    except OSError:
        return True, holder


# ---------------------------------------------------------------------------
# Read-only upstream verification / loading
# ---------------------------------------------------------------------------

@dataclass
class WorkerSnapshot:
    generation: int
    checkpoint_rel: str
    checkpoint_sha256: str
    checkpoint_bytes: bytes
    node_type_counts: dict[str, int]
    inspection: dict


@dataclass
class Upstream:
    worker: WorkerSnapshot
    curiosity_generation: int
    curiosity_sha256: str
    experiments_generation: int
    experiments_sha256: str
    source_hashes: dict[str, str]
    worker_script_sha256: str
    evidence_digest: str


def _verify_readonly(root: Path, *, schema: str, max_bytes: int,
                     kind: str) -> tuple[dict, Path, bytes, str]:
    root = Path(root).expanduser().resolve()
    manifest_path = root / "commit.json"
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
    return manifest, candidate, data, expected_sha


def _load_agent_bytes(data: bytes, paths: Paths, tag: str) -> Any:
    tmp = paths.forks_dir / f"load-{tag}-{os.getpid()}-{time.time_ns()}.save"
    _write_fsync(tmp, data, mode=0o600)
    agent = None
    try:
        try:
            agent = WorldAdapter.load(str(tmp))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"checkpoint load failed: {type(exc).__name__}") from exc
        return agent
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _semantic_rule(rule: dict) -> dict:
    out = {key: rule.get(key) for key in COMPARISON_KEYS}
    match = out.get("match")
    if isinstance(match, list):
        out["match"] = sorted(
            json.dumps(pattern, sort_keys=True, separators=(",", ":"))
            for pattern in match)
    return out


def _body_rule(rule: dict) -> dict:
    out = {key: rule.get(key) for key in BODY_KEYS}
    if out.get("area") is None:
        out["area"] = ""
    if out.get("order") is None:
        out["order"] = 0
    if out.get("latency_class") is None:
        out["latency_class"] = ""
    if out.get("batch") is None:
        out["batch"] = False
    match = out.get("match")
    if isinstance(match, list):
        out["match"] = sorted(
            json.dumps(pattern, sort_keys=True, separators=(",", ":"))
            for pattern in match)
    return out


def _inspect_worker_bytes(data: bytes, paths: Paths) -> dict:
    agent = _load_agent_bytes(data, paths, "worker-inspect")
    try:
        rules = [r for r in agent.inner.export_rules()
                 if r.get("active", True)]
        by_name = {str(r.get("name") or ""): r for r in rules}
        mappings = []
        for node in agent.s.nodes("DerivedAnswerMapping"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            mappings.append({
                "mapping_key": str(attrs.get("mapping_key") or ""),
                "status": str(attrs.get("status") or ""),
                "kind": str(attrs.get("kind") or ""),
                "connective": str(attrs.get("connective") or ""),
                "earlier_attr": str(attrs.get("earlier_attr") or ""),
                "later_attr": str(attrs.get("later_attr") or ""),
                "provenance": str(attrs.get("provenance") or ""),
            })
        mappings.sort(key=lambda row: row.get("mapping_key") or "")
        consumer_names = (
            "asr_consumer_derived", "apply_after_event_pair_followup",
            "iu_apply_retained_after_ordering_construction",
            "request_teacher_for_contextual_followup_reply_fix",
        )
        consumer_hashes = {
            name: (_sha_obj(_semantic_rule(by_name[name]))
                   if name in by_name else "")
            for name in consumer_names}
        counts = {}
        try:
            raw = json.loads(data.decode("utf-8"))
            for node in (raw.get("graph") or {}).get("nodes") or []:
                node_type = str(node.get("type") or "")
                if node_type:
                    counts[node_type] = counts.get(node_type, 0) + 1
        except Exception:
            counts = {}
        return {
            "rule_count": len(rules),
            "rule_slots": len(agent.inner.export_rules()),
            "rule_names_count": len(set(by_name)),
            "derived_mapping_count": len(mappings),
            "adopted_mapping_count": sum(
                1 for row in mappings if row.get("status") == "adopted"),
            "adopted_mappings": [
                row for row in mappings if row.get("status") == "adopted"],
            "consumer_rule_hashes": consumer_hashes,
            "node_type_counts": counts,
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _collect_upstream(config: Config, paths: Paths) -> Upstream:
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()
    for root, label in ((worker_root, "worker"),
                        (curiosity_root, "curiosity"),
                        (experiments_root, "experiments")):
        if (root / "STOP").exists():
            raise StopFlagged(f"{label} STOP flag present")

    worker_manifest, _wp, worker_data, worker_sha = _verify_readonly(
        worker_root, schema=WORKER_COMMIT_SCHEMA,
        max_bytes=int(config.max_upstream_checkpoint_bytes), kind="worker")
    worker_counts: dict[str, int] = {}
    with contextlib.suppress(Exception):
        graph = json.loads(worker_data.decode("utf-8")).get("graph") or {}
        for node in graph.get("nodes") or []:
            node_type = str(node.get("type") or "")
            if node_type:
                worker_counts[node_type] = worker_counts.get(node_type, 0) + 1
    worker_inspection = _inspect_worker_bytes(worker_data, paths)
    worker = WorkerSnapshot(
        generation=int(worker_manifest.get("generation") or 0),
        checkpoint_rel=str(worker_manifest.get("active_checkpoint") or ""),
        checkpoint_sha256=worker_sha,
        checkpoint_bytes=worker_data,
        node_type_counts=worker_counts,
        inspection=worker_inspection,
    )
    c_manifest, _cp, _c_data, c_sha = _verify_readonly(
        curiosity_root, schema=CURIOSITY_COMMIT_SCHEMA,
        max_bytes=int(config.max_upstream_checkpoint_bytes),
        kind="curiosity")
    e_manifest, _ep, _e_data, e_sha = _verify_readonly(
        experiments_root, schema=EXPERIMENTS_COMMIT_SCHEMA,
        max_bytes=int(config.max_upstream_checkpoint_bytes),
        kind="experiments")
    c_gen = int(c_manifest.get("generation") or 0)
    e_gen = int(e_manifest.get("generation") or 0)

    source_root = Path(config.source_root).expanduser().resolve()
    source_hashes: dict[str, str] = {}
    for rel in (
            "scripts/ocelot_independent_worker.py",
            "substrate/world_adapter.py",
            "domains/teacher_construction_replay.py",
            "seeds/autonomous_causal_investigator_v2.json",
            "tools/build_autonomous_causal_investigator_v2_seed.py",
            "tools/build_causal_investigator_v2_manifests.py",
            "scripts/ocelot_causal_v2_worker_probe.py",
            "scripts/ocelot_autonomous_causal_investigator_v2.py",
            "evaluation/reports/ocelot_autonomous_causal_investigator_v2_validation_cases_20261219.json",
            "evaluation/reports/ocelot_autonomous_causal_investigator_v2_sealed_cases_20261219.json",
            "evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json",
            "seeds/autonomous_causal_investigator_v3.json",
            "tools/build_autonomous_causal_investigator_v3_seed.py",
            "tools/build_causal_investigator_v3_manifests.py",
            "domains/autonomous_causal_investigator_v3.py",
            "scripts/ocelot_causal_v3_worker_probe.py",
            "scripts/ocelot_autonomous_causal_investigator_v3.py",
            "tests/test_ocelot_autonomous_causal_investigator_v3.py",
            "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR_V3.md",
    ):
        path = source_root / rel
        if path.is_file():
            source_hashes[rel] = _sha_file(path)
    for key, path in (
            ("validation_manifest",
             Path(config.validation_manifest).expanduser().resolve()),
            ("session_manifest",
             Path(config.session_manifest).expanduser().resolve())):
        if path.is_file():
            source_hashes[key] = _sha_file(path)
    worker_script = source_root / "scripts/ocelot_independent_worker.py"
    worker_script_sha = _sha_file(worker_script) if worker_script.is_file() else ""
    digest_obj = {
        "worker_sha": worker.checkpoint_sha256,
        "worker_generation": worker.generation,
        "curiosity_sha": c_sha,
        "curiosity_generation": c_gen,
        "experiments_sha": e_sha,
        "experiments_generation": e_gen,
        "source_hashes": source_hashes,
        "worker_script_sha": worker_script_sha,
        "schema_version": VERSION,
    }
    evidence_digest = _sha_obj(digest_obj)
    return Upstream(
        worker=worker,
        curiosity_generation=c_gen,
        curiosity_sha256=c_sha,
        experiments_generation=e_gen,
        experiments_sha256=e_sha,
        source_hashes=source_hashes,
        worker_script_sha256=worker_script_sha,
        evidence_digest=evidence_digest,
    )


# ---------------------------------------------------------------------------
# Rule validation / candidate build / static audit
# ---------------------------------------------------------------------------

def _walk_rule(node: Any) -> tuple[int, list[str]]:
    problems: list[str] = []
    depth = 0
    if isinstance(node, dict):
        if "type" in node:
            kind = str(node.get("type") or "")
            if kind in ("UseTool", "ReadFile", "WriteFile"):
                problems.append(f"forbidden_term:{kind}")
            elif kind not in ALLOWED_TERM_TYPES:
                problems.append(f"disallowed_term:{kind}")
            if kind == "NodesOfType" and str(
                    node.get("node_type")) in FORBIDDEN_NODE_TYPES:
                problems.append("forbidden_node_type_term")
            if kind == "Lit" and not isinstance(
                    node.get("value"),
                    (str, int, float, bool, type(None))):
                problems.append("non_scalar_lit")
        for value in node.values():
            if isinstance(value, (dict, list)):
                sub_depth, sub = _walk_rule(value)
                depth = max(depth, 1 + sub_depth)
                problems.extend(sub)
            elif isinstance(value, str):
                low = value.lower()
                if low in ("usetool", "readfile", "writefile"):
                    problems.append("forbidden_tool_literal")
    elif isinstance(node, list):
        for item in node:
            if isinstance(item, (dict, list)):
                sub_depth, sub = _walk_rule(item)
                depth = max(depth, 1 + sub_depth)
                problems.extend(sub)
    return depth, problems


def _validate_graph_rule(rule: Any, *, kind: str,
                         expected_name: str = "",
                         max_bytes: int = 262144) -> dict:
    if not isinstance(rule, dict):
        raise StateCorrupt("bundle rule not an object")
    encoded = json.dumps(rule, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > int(max_bytes):
        raise LimitExceeded("bundle rule exceeds byte bound")
    name = str(rule.get("name") or "")
    prefix = "ci_v2_" if kind == "v2" else "ci_v3_"
    if not name.startswith(prefix):
        raise StateCorrupt("bundle rule name prefix mismatch")
    if expected_name and name != expected_name:
        raise StateCorrupt("bundle rule name mismatch")
    expected_area = (
        "autonomous_causal_investigator_v2" if kind == "v2" else
        "autonomous_causal_investigator_v3")
    if rule.get("area") != expected_area:
        # v2 parser/guard rules carry area autonomous_causal_investigator_v2;
        # v3 session rules carry autonomous_causal_investigator_v3.
        raise StateCorrupt("bundle rule area mismatch")
    allowed_keys = {"name", "area", "order", "latency_class", "match",
                    "where", "effects", "batch"}
    if set(rule) - allowed_keys:
        raise StateCorrupt("bundle rule has unexpected keys")
    depth, problems = _walk_rule(rule)
    if depth > 80:
        raise LimitExceeded("bundle rule term depth exceeded")
    if problems:
        raise StateCorrupt("bundle rule rejected: " + ",".join(sorted(
            set(problems))[:8]))
    raw_low = encoded.lower()
    for token in FORBIDDEN_TERM_TOKENS:
        if token in raw_low:
            raise StateCorrupt(f"bundle rule contains forbidden token: {token}")
    effects = rule.get("effects")
    if not isinstance(effects, list) or not effects:
        raise StateCorrupt("bundle rule has no effects")
    allowed_add_node = (
        ALLOWED_V2_ADD_NODE_TYPES if kind == "v2"
        else ALLOWED_V3_ADD_NODE_TYPES)
    allowed_add_edge = (
        ALLOWED_V2_ADD_EDGE_TYPES if kind == "v2"
        else ALLOWED_V3_ADD_EDGE_TYPES)
    for effect in effects:
        if not isinstance(effect, list) or not effect:
            raise StateCorrupt("bundle rule invalid effect")
        head = str(effect[0])
        if kind == "v2":
            allowed_heads = ("add_node", "add_edge", "set_attr")
        else:
            allowed_heads = ("add_node", "add_edge", "set_attr", "del_edge")
        if head not in allowed_heads:
            raise StateCorrupt(f"disallowed effect head: {head}")
        if head == "add_node":
            if len(effect) < 3:
                raise StateCorrupt("invalid add_node effect")
            node_type = str(effect[2])
            if node_type not in allowed_add_node:
                raise StateCorrupt(f"disallowed add_node type: {node_type}")
            attrs = effect[3] if len(effect) > 3 else {}
            if not isinstance(attrs, dict):
                raise StateCorrupt("add_node attrs not object")
            if "text" in attrs:
                raise StateCorrupt("add_node may not set text")
        elif head == "add_edge":
            if len(effect) < 4:
                raise StateCorrupt("invalid add_edge effect")
            if str(effect[2]) not in allowed_add_edge:
                raise StateCorrupt("disallowed add_edge type")
        elif head == "del_edge":
            if len(effect) < 4:
                raise StateCorrupt("invalid del_edge effect")
            if str(effect[2]) not in ALLOWED_V3_DEL_EDGE_TYPES:
                raise StateCorrupt("disallowed del_edge type")
        elif head == "set_attr":
            if len(effect) < 4:
                raise StateCorrupt("invalid set_attr effect")
            target = str(effect[1])
            key = str(effect[2])
            value = effect[3]
            if key == "text":
                raise StateCorrupt("set_attr may not mutate text")
            if key == "reply" and not (
                    kind == "v2" and target == "plan" and value == ""):
                raise StateCorrupt("only v2 guard may clear plan reply")
            if kind == "v3" and target not in (
                    "message", "obs", "new_obs", "reply", "cand"):
                raise StateCorrupt(f"disallowed v3 set_attr target: {target}")
            if kind == "v3" and key in ("clause_a", "clause_b") and value != "":
                raise StateCorrupt("v3 may only clear event clause attrs")
    return json.loads(json.dumps(rule))


def _template_bundle(agent: Any, template_key: str,
                     *, kind: str) -> tuple[list[dict], dict]:
    bundle = cv.template_bundle(agent, template_key)
    if bundle is None:
        raise StateCorrupt(f"template missing: {template_key}")
    rules = []
    for raw in bundle["rules"]:
        rules.append(_validate_graph_rule(raw, kind=kind))
    return rules, bundle


def _guard_spec(agent: Any) -> dict:
    bundle = cv.template_bundle(agent, CONSUMER_GUARD_TEMPLATE)
    if bundle is None:
        raise StateCorrupt("session consumer guard template missing")
    attrs = bundle.get("attrs") or {}
    try:
        obs_names = json.loads(
            attrs.get("replace_observation_rule_names_json") or "[]")
        prior_names = json.loads(
            attrs.get("replace_prior_turn_rule_names_json") or "[]")
        obs_guard = json.loads(
            attrs.get("observation_consumer_guard_json") or "null")
        prior_guard = json.loads(
            attrs.get("prior_turn_consumer_guard_json") or "null")
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt("session consumer guard spec unreadable") from exc
    if (not isinstance(obs_names, list) or not obs_names
            or not isinstance(prior_names, list)
            or not isinstance(obs_guard, dict)
            or not isinstance(prior_guard, dict)):
        raise StateCorrupt("session consumer guard spec incomplete")
    # Validate guard terms structurally by wrapping a dummy where.
    for guard in (obs_guard, prior_guard):
        _walk_rule(guard)
    return {
        "replace_observation_rule_names": [str(x) for x in obs_names],
        "observation_consumer_guard": obs_guard,
        "replace_prior_turn_rule_names": [str(x) for x in prior_names],
        "prior_turn_consumer_guard": prior_guard,
    }


def _augment_where(original_where: Any, guard: dict) -> dict:
    if original_where is None:
        return json.loads(json.dumps(guard))
    if isinstance(original_where, dict) and original_where.get("type") == "And":
        items = list(original_where.get("items") or [])
        items.append(json.loads(json.dumps(guard)))
        return {"type": "And", "items": items}
    return {"type": "And", "items": [
        json.loads(json.dumps(original_where)),
        json.loads(json.dumps(guard))]}


def _replacement_rule(original: dict, guard: dict) -> dict:
    new = {key: json.loads(json.dumps(original.get(key)))
           for key in COMPARISON_KEYS}
    new["where"] = _augment_where(original.get("where"), guard)
    return new


def _build_candidate_bytes(
        parent_bytes: bytes, paths: Paths, *,
        v2_parser_rules: list[dict], v2_guard_rules: list[dict],
        v3_session_rules: list[dict], guard_spec: dict,
        v2_sham_rules: list[dict] | None = None,
        include_v2_parser: bool = True, include_v2_guard: bool = True,
        include_session: bool = True,
        v2_policy_status: str = "adopted",
        session_policy_status: str = "adopted",
        tag: str = "candidate") -> tuple[bytes, dict]:
    src = paths.forks_dir / f"build-src-{tag}-{os.getpid()}-{time.time_ns()}.save"
    dst = paths.forks_dir / f"build-out-{tag}-{os.getpid()}-{time.time_ns()}.save"
    _write_fsync(src, parent_bytes, mode=0o600)
    fork = None
    try:
        fork = WorldAdapter.load(str(src))
        all_rules = list(fork.inner.export_rules())
        active_by_name: dict[str, list[tuple[int, dict]]] = {}
        for idx, rule in enumerate(all_rules):
            if not rule.get("active", True):
                continue
            active_by_name.setdefault(
                str(rule.get("name") or ""), []).append((idx, rule))
        added: list[dict] = []
        replacement_records: list[dict] = []
        tombstones: list[int] = []
        if include_v2_parser:
            added.extend(v2_parser_rules)
        if include_v2_guard:
            added.extend(v2_guard_rules)
        if include_session:
            for names_key, guard_key, guard_kind in (
                    ("replace_observation_rule_names",
                     "observation_consumer_guard",
                     "observation_consumer"),
                    ("replace_prior_turn_rule_names",
                     "prior_turn_consumer_guard",
                     "prior_turn_consumer")):
                for name in guard_spec.get(names_key) or []:
                    matches = list(active_by_name.get(name) or [])
                    if len(matches) != 1:
                        raise StateCorrupt(
                            f"expected one active consumer rule: {name}")
                    orig_idx, original = matches[0]
                    if not fork.inner.remove_rule(int(orig_idx)):
                        raise StateCorrupt(
                            f"failed to tombstone consumer rule: {name}")
                    tombstones.append(int(orig_idx))
                    replacement = _replacement_rule(
                        original, guard_spec[guard_key])
                    added.append(replacement)
                    replacement_records.append({
                        "name": name,
                        "guard_kind": guard_kind,
                        "original_rule_index": int(orig_idx),
                        "original_sha256": _sha_obj(_semantic_rule(original)),
                        "replacement_sha256": _sha_obj(
                            _semantic_rule(replacement)),
                        "original_body_sha256": _sha_obj(
                            _body_rule(original)),
                        "replacement_body_sha256": _sha_obj(
                            _body_rule(replacement)),
                        "body_preserved": (
                            _sha_obj(_body_rule(original))
                            == _sha_obj(_body_rule(replacement))),
                    })
            added.extend(v3_session_rules)
        if v2_sham_rules:
            added.extend(v2_sham_rules)
        for rule in added:
            fork.inner.add_rule(json.loads(json.dumps(rule)))
        v2_policy = fork.s.add_node("CausalV2RepairPolicy", {
            "policy_key": f"causal_v2_policy:{PARSER_TEMPLATE}",
            "template_key": PARSER_TEMPLATE,
            "status": v2_policy_status,
            "rule_name": (str(v2_parser_rules[0].get("name") or "")
                          if v2_parser_rules else "ci_v2_parse_detect"),
            "provenance": "causal_v3_candidate_build",
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "has_causal_v2_repair_policy", v2_policy)
        session_policy = fork.s.add_node("CausalV3SessionPolicy", {
            "policy_key": f"causal_v3_policy:{SESSION_TEMPLATE}",
            "template_key": SESSION_TEMPLATE,
            "status": session_policy_status,
            "enabled": 1.0,
            "observe": 1.0,
            "rule_name": (str(v3_session_rules[0].get("name") or "")
                          if v3_session_rules else
                          "ci_v3_stamp_message_session_from_cue"),
            "provenance": "causal_v3_candidate_build",
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "has_causal_v3_session_policy", session_policy)
        fork.save(str(dst))
        data = dst.read_bytes()
        proof = WorldAdapter.load(str(dst))
        try:
            active_names = {
                str(r.get("name") or "")
                for r in proof.inner.export_rules()
                if r.get("active", True)}
            policies = {}
            for node_type in ("CausalV2RepairPolicy", "CausalV3SessionPolicy"):
                policies[node_type] = [
                    str((proof.s.node(n).get("attrs") or {}).get("status"))
                    for n in proof.s.nodes(node_type)
                    if proof.s.has_node(n)]
            proof_ok = (
                all(str(rule.get("name") or "") in active_names
                    for rule in added)
                and v2_policy_status in policies["CausalV2RepairPolicy"]
                and session_policy_status in policies[
                    "CausalV3SessionPolicy"])
            active_rule_count = len(active_names)
            slot_count_after = len(proof.inner.export_rules())
        finally:
            with contextlib.suppress(Exception):
                proof.close()
        return data, {
            "reload_proof": bool(proof_ok),
            "v2_policy_status": v2_policy_status,
            "session_policy_status": session_policy_status,
            "include_v2_parser": bool(include_v2_parser),
            "include_v2_guard": bool(include_v2_guard),
            "include_session": bool(include_session),
            "added_rule_names": [str(r.get("name") or "") for r in added],
            "added_v2_rule_names": (
                [str(r.get("name") or "") for r in v2_parser_rules
                 + v2_guard_rules + (v2_sham_rules or [])]
                if include_v2_parser or include_v2_guard or v2_sham_rules
                else []),
            "added_v3_rule_names": (
                [str(r.get("name") or "") for r in v3_session_rules]
                if include_session else []),
            "added_rule_sha256": {
                str(r.get("name") or ""): _sha_obj(r) for r in added},
            "replacement_records": replacement_records,
            "tombstoned_rule_indices": tombstones,
            "engineered_rule_count": len(added),
            "parent_rule_slots": len(all_rules),
            "candidate_rule_slots": slot_count_after,
            "candidate_active_rule_count": active_rule_count,
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        for path in (src, dst):
            with contextlib.suppress(OSError):
                path.unlink()


def _withdraw_learned_mappings(candidate_bytes: bytes,
                               paths: Paths) -> tuple[bytes, dict]:
    src = paths.forks_dir / f"mapping-src-{os.getpid()}-{time.time_ns()}.save"
    dst = paths.forks_dir / f"mapping-out-{os.getpid()}-{time.time_ns()}.save"
    _write_fsync(src, candidate_bytes, mode=0o600)
    fork = None
    try:
        fork = WorldAdapter.load(str(src))
        changed = []
        for node in fork.s.nodes("DerivedAnswerMapping"):
            if not fork.s.has_node(node):
                continue
            attrs = fork.s.node(node).get("attrs") or {}
            if attrs.get("status") == "adopted":
                fork.inner.set_attr(node, "status", "withdrawn")
                changed.append(str(attrs.get("mapping_key") or ""))
        fork.save(str(dst))
        data = dst.read_bytes()
        proof = WorldAdapter.load(str(dst))
        try:
            adopted_left = sum(
                1 for n in proof.s.nodes("DerivedAnswerMapping")
                if proof.s.has_node(n)
                and (proof.s.node(n).get("attrs") or {}).get("status")
                == "adopted")
        finally:
            with contextlib.suppress(Exception):
                proof.close()
        return data, {
            "withdrawn_mapping_keys": sorted(changed),
            "adopted_left": adopted_left,
            "proof_ok": adopted_left == 0 and bool(changed),
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        for path in (src, dst):
            with contextlib.suppress(OSError):
                path.unlink()


def _static_audit_candidate(
        parent_bytes: bytes, candidate_bytes: bytes, build_info: dict,
        paths: Paths, expected_learned: list[dict],
        guard_spec: dict) -> dict:
    parent_agent = _load_agent_bytes(parent_bytes, paths, "audit-parent")
    cand_agent = _load_agent_bytes(candidate_bytes, paths, "audit-cand")
    try:
        def active_rule_groups(agent):
            groups: dict[str, list[str]] = {}
            tombstones = 0
            for rule in agent.inner.export_rules():
                if not rule.get("active", True):
                    tombstones += 1
                    continue
                name = str(rule.get("name") or "")
                groups.setdefault(name, []).append(
                    _sha_obj(_semantic_rule(rule)))
            return groups, tombstones

        def active_rule_objects(agent):
            return [r for r in agent.inner.export_rules()
                    if r.get("active", True)]

        def mapping_rows(agent):
            rows = []
            for node in agent.s.nodes("DerivedAnswerMapping"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node).get("attrs") or {}
                rows.append({
                    "mapping_key": str(attrs.get("mapping_key") or ""),
                    "status": str(attrs.get("status") or ""),
                    "kind": str(attrs.get("kind") or ""),
                    "connective": str(attrs.get("connective") or ""),
                    "earlier_attr": str(attrs.get("earlier_attr") or ""),
                    "later_attr": str(attrs.get("later_attr") or ""),
                    "provenance": str(attrs.get("provenance") or ""),
                })
            rows.sort(key=lambda r: r["mapping_key"])
            return rows

        p_groups, p_tomb = active_rule_groups(parent_agent)
        c_groups, c_tomb = active_rule_groups(cand_agent)
        p_objs = {str(r.get("name") or ""): r for r in active_rule_objects(
            parent_agent)}
        c_objs = {str(r.get("name") or ""): r for r in active_rule_objects(
            cand_agent)}
        replacement_records = list(build_info.get("replacement_records") or [])
        replaced_names = {str(r.get("name") or "")
                          for r in replacement_records}
        added_names = list(build_info.get("added_v3_rule_names") or []) + \
            list(build_info.get("added_v2_rule_names") or [])
        # For withdrawn/sham builds, added names from info are authoritative.
        added_name_set = set(added_names)
        existing_preserved = True
        body_preserved = True
        guard_applied = True
        replacement_details = []
        for name, hashes in p_groups.items():
            if name in replaced_names:
                c_hashes = list(c_groups.get(name) or [])
                if len(hashes) != 1 or len(c_hashes) != 1:
                    existing_preserved = False
                    body_preserved = False
                    continue
                rec = next(r for r in replacement_records
                           if str(r.get("name") or "") == name)
                original = p_objs.get(name)
                replacement = c_objs.get(name)
                if original is None or replacement is None:
                    existing_preserved = False
                    body_preserved = False
                    continue
                if _sha_obj(_body_rule(original)) != _sha_obj(
                        _body_rule(replacement)):
                    body_preserved = False
                guard = (guard_spec["observation_consumer_guard"]
                         if rec.get("guard_kind") == "observation_consumer"
                         else guard_spec["prior_turn_consumer_guard"])
                expected_where = _augment_where(original.get("where"), guard)
                if _canonical_json(expected_where) != _canonical_json(
                        replacement.get("where")):
                    guard_applied = False
                replacement_details.append({
                    "name": name,
                    "guard_kind": str(rec.get("guard_kind") or ""),
                    "original_sha256": _sha_obj(_semantic_rule(original)),
                    "replacement_sha256": _sha_obj(
                        _semantic_rule(replacement)),
                    "original_body_sha256": _sha_obj(_body_rule(original)),
                    "replacement_body_sha256": _sha_obj(
                        _body_rule(replacement)),
                    "body_preserved": (
                        _sha_obj(_body_rule(original))
                        == _sha_obj(_body_rule(replacement))),
                    "where_guard_applied": (
                        _canonical_json(expected_where)
                        == _canonical_json(replacement.get("where"))),
                })
            else:
                c_hashes = list(c_groups.get(name) or [])
                if c_hashes != hashes:
                    existing_preserved = False
        # Added rules must be exactly once and match bundle hashes.
        added_ok = True
        if len(added_names) != len(set(added_names)):
            added_ok = False
        for name in added_name_set:
            c_hashes = list(c_groups.get(name) or [])
            p_hashes = list(p_groups.get(name) or [])
            if len(c_hashes) != len(p_hashes) + 1:
                added_ok = False
            if p_hashes and c_hashes[:len(p_hashes)] != p_hashes:
                added_ok = False
        extra_names = set(c_groups) - set(p_groups) - added_name_set
        if extra_names:
            added_ok = False
        # Tombstones: candidate slots = parent slots + added; inactive ones
        # include old replaced slots (and any inactive parent slots).
        slots_ok = (
            int(build_info.get("candidate_rule_slots") or -1)
            == int(build_info.get("parent_rule_slots") or -1)
            + len(build_info.get("added_rule_names") or []))
        # Full graph preservation via Rust graph_diff.
        parent_graph = parent_agent.inner.graph_to_dict()
        cand_graph = cand_agent.inner.graph_to_dict()
        diff = parent_agent.inner.graph_diff(parent_graph, cand_graph)
        nodes_added = list(diff.get("nodes_added") or [])
        nodes_removed = list(diff.get("nodes_removed") or [])
        nodes_changed = list(diff.get("nodes_changed") or [])
        edges_added = list(diff.get("edges_added") or [])
        edges_removed = list(diff.get("edges_removed") or [])
        edges_changed = list(diff.get("edges_changed") or [])
        added_types = sorted({str(n.get("type") or "") for n in nodes_added})
        added_edge_types = sorted({str(e.get("type") or "")
                                   for e in edges_added})
        graph_preserved = (
            not nodes_removed and not nodes_changed
            and not edges_removed and not edges_changed
            and set(added_types) <= set(ALLOWED_CANDIDATE_NODE_TYPES)
            and set(added_edge_types) <= set(ALLOWED_CANDIDATE_EDGE_TYPES))
        p_maps = mapping_rows(parent_agent)
        c_maps = mapping_rows(cand_agent)
        learned_preserved = (
            c_maps == p_maps and p_maps == expected_learned
            and all(r.get("status") == "adopted" for r in p_maps))
        scoped_ok = bool(
            existing_preserved and body_preserved and guard_applied
            and all(r.get("body_preserved") and r.get("where_guard_applied")
                    for r in replacement_details))
        static_ok = bool(existing_preserved and added_ok and slots_ok
                         and graph_preserved and learned_preserved
                         and scoped_ok)
        return {
            "static_audit_ok": 1.0 if static_ok else 0.0,
            "full_graph_preserved": 1.0 if graph_preserved else 0.0,
            "learned_mapping_preserved": 1.0 if learned_preserved else 0.0,
            "scoped_replacement_ok": 1.0 if scoped_ok else 0.0,
            "existing_rules_preserved": bool(existing_preserved),
            "added_rules_only": 1.0 if added_ok else 0.0,
            "slots_ok": bool(slots_ok),
            "forbidden_effects": 0.0 if graph_preserved else 1.0,
            "parent_rule_count": sum(len(v) for v in p_groups.values()),
            "candidate_rule_count": sum(len(v) for v in c_groups.values()),
            "parent_tombstones": p_tomb,
            "candidate_tombstones": c_tomb,
            "added_rule_names": added_names,
            "replacement_rules": replacement_details,
            "parent_learned_mappings": p_maps,
            "candidate_learned_mappings": c_maps,
            "graph_diff_summary": {
                "nodes_added": len(nodes_added),
                "nodes_removed": len(nodes_removed),
                "nodes_changed": len(nodes_changed),
                "edges_added": len(edges_added),
                "edges_removed": len(edges_removed),
                "edges_changed": len(edges_changed),
                "added_node_types": added_types,
                "added_edge_types": added_edge_types,
            },
            "consumer_hashes": {
                name: (
                    _sha_obj(_semantic_rule(c_objs[name]))
                    if name in c_objs else "")
                for name in (
                    "asr_consumer_derived",
                    "apply_after_event_pair_followup",
                    "iu_apply_retained_after_ordering_construction",
                    "request_teacher_for_contextual_followup_reply_fix")},
        }
    finally:
        if parent_agent is not None:
            with contextlib.suppress(Exception):
                parent_agent.close()
        if cand_agent is not None:
            with contextlib.suppress(Exception):
                cand_agent.close()


# ---------------------------------------------------------------------------
# Ordinary-worker probes / manifest evaluation
# ---------------------------------------------------------------------------

def _run_probe(checkpoint_bytes: bytes, turns: list[dict], paths: Paths, *,
               expected_worker_sha: str,
               timeout: int = 120) -> dict:
    tmp = paths.forks_dir / (
        f"probe-{os.getpid()}-{time.time_ns()}.save")
    _write_fsync(tmp, checkpoint_bytes, mode=0o600)
    try:
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        safe_turns = []
        for turn in turns:
            safe_turns.append({
                "text": str(turn.get("text") or ""),
                "session_id": str(turn.get("session_id") or ""),
            })
        proc = subprocess.run(
            [sys.executable, str(PROBE_SCRIPT),
             "--checkpoint", str(tmp),
             "--request-json", json.dumps({"turns": safe_turns})],
            cwd=str(ROOT), env=env, text=True, capture_output=True,
            timeout=int(timeout))
        if proc.returncode != 0:
            raise VerificationFailed(
                f"ordinary worker probe failed rc={proc.returncode}: "
                f"{(proc.stderr or proc.stdout or '')[-240:]}")
        try:
            result = json.loads((proc.stdout or "").strip())
        except Exception as exc:  # noqa: BLE001
            raise VerificationFailed(
                "ordinary worker probe output unreadable") from exc
        if not isinstance(result, dict) or result.get("status") != "ok":
            raise VerificationFailed(
                f"ordinary worker probe status={result.get('status')!r}")
        if result.get("worker_source_sha256") != expected_worker_sha:
            raise VerificationFailed(
                "ordinary worker source hash mismatch during probe")
        if result.get("imported_investigator_modules"):
            raise VerificationFailed(
                "ordinary worker probe imported investigator modules")
        return result
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _execute_trace(paths: Paths, trace: dict) -> dict:
    token = re.sub(r"[^a-z0-9_]", "", str(trace.get("token") or "t")) or "t"
    events = list(trace.get("events") or [])
    if len(events) != 2:
        raise StateCorrupt("trace must contain two sequential events")
    sandbox = paths.forks_dir / f"sandbox-trace-{token}-{time.time_ns()}"
    sandbox.mkdir(mode=0o700, parents=True, exist_ok=False)
    try:
        observed = []
        for idx, event in enumerate(events):
            event_id = str(event.get("id") or f"e{idx}")
            op = str(event.get("op") or "write")
            filename = f"evt_{token}_{event_id}.dat"
            path = sandbox / filename
            payload = (f"{token} event {event_id} {op}\n").encode("utf-8")
            if op == "write":
                with open(path, "wb") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            elif op == "append":
                with open(path, "ab") as handle:
                    handle.write(payload)
                    handle.flush()
                    os.fsync(handle.fileno())
            else:
                raise StateCorrupt("unsupported trace operation")
            readback = path.read_bytes()
            if _sha_bytes(readback) != _sha_bytes(payload):
                raise StateCorrupt("trace event readback mismatch")
            observed.append({
                "seq": idx + 1,
                "id": event_id,
                "op": op,
                "file": filename,
                "bytes": len(payload),
                "sha256": _sha_bytes(payload),
            })

        def label(event: dict) -> str:
            verb = "was written" if event["op"] == "write" else "was appended"
            return f"{token}_{event['id']} {verb}"
        first_label = label(observed[0])
        second_label = label(observed[1])
        manifest = {
            "token": token,
            "events": observed,
            "first_label": first_label,
            "second_label": second_label,
            "verified": True,
        }
        return {
            "first_label": first_label,
            "second_label": second_label,
            "first": first_label,
            "second": second_label,
            "token": token,
            "trace_sha256": _sha_bytes(_canonical_json(manifest)),
        }
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def _load_manifest(path: Path, *, max_bytes: int) -> tuple[dict, str]:
    if not path.is_file() or path.is_symlink():
        raise StateCorrupt("validation manifest missing or symlinked")
    if path.stat().st_size > int(max_bytes):
        raise LimitExceeded("manifest exceeds byte bound")
    data = path.read_bytes()
    try:
        manifest = json.loads(data.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt("validation manifest unreadable") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") not in (
            MANIFEST_SCHEMA_V2, MANIFEST_SCHEMA_V3):
        raise StateCorrupt("validation manifest schema mismatch")
    if not manifest.get("frozen_before_trial"):
        raise StateCorrupt("validation manifest not frozen")
    return manifest, _sha_bytes(data)


def _render_template(template: str, labels: dict[str, str]) -> str:
    return (str(template)
            .replace("{first}", str(labels.get("first") or ""))
            .replace("{second}", str(labels.get("second") or "")))


def _case_turns(case: dict, labels_by_trace: dict[str, dict],
                manifest_id: str) -> list[dict]:
    templates = [str(t) for t in case.get("turns") or []]
    shape = str(case.get("shape") or "")
    keys = case.get("session_keys")
    if not keys:
        if shape == "session_same_context":
            keys = ["session-same" for _ in templates]
        else:
            keys = [f"session-{index}" for index in range(len(templates))]
    if len(keys) != len(templates):
        if shape == "session_same_context":
            keys = ["session-same" for _ in templates]
        else:
            keys = [f"session-{index}" for index in range(len(templates))]
    turn_trace_keys = case.get("turn_trace_keys")
    if (not isinstance(turn_trace_keys, list)
            or len(turn_trace_keys) != len(templates)):
        default_key = str(case.get("trace_key") or "")
        turn_trace_keys = [default_key for _ in templates]
    token = "nolabel"
    for tkey in turn_trace_keys:
        labels = labels_by_trace.get(str(tkey)) or {}
        if labels.get("token"):
            token = str(labels.get("token"))
            break
    if token == "nolabel" and case.get("trace_key"):
        labels = labels_by_trace.get(str(case.get("trace_key"))) or {}
        token = str(labels.get("token") or "nolabel")
    out = []
    for index, (template, key, tkey) in enumerate(
            zip(templates, keys, turn_trace_keys)):
        labels = dict(labels_by_trace.get(str(tkey)) or {
            "first": "", "second": "", "token": ""})
        out.append({
            "text": _render_template(template, labels),
            "session_id": f"{manifest_id}:{case['case_key']}:{token}:{key}",
            "labels": labels,
            "trace_key": str(tkey),
        })
    return out


def _labels_all(labels: dict) -> list[str]:
    return [str(labels.get(slot) or "") for slot in ("first", "second")
            if labels.get(slot)]


def _full_expected(label: str, kind: str) -> str:
    suffix = "later." if kind in ("later", "last") else "first."
    return f"{label} happened {suffix}"


def _full_answer_matches(reply: dict | str, expected: str) -> bool:
    actual = " ".join(str(reply or "").split())
    exp = " ".join(str(expected or "").split())
    return bool(exp) and actual == exp


def _substring_answer_matches(reply: str, expected_label: str,
                              wrong_label: str, kind: str) -> bool:
    text = str(reply or "").strip()
    if not text or not expected_label:
        return False
    low = text.casefold()
    exp = expected_label.casefold()
    wrong = wrong_label.casefold() if wrong_label else ""
    if exp not in low:
        return False
    if wrong and wrong != exp:
        if kind in ("first", "earlier"):
            if wrong in low and low.find(exp) > low.find(wrong):
                return False
        else:
            if low.startswith(wrong):
                return False
    return True


def _case_expectations(case: dict, turns: list[dict]) -> tuple[
        list[dict], list[list[int]]]:
    if isinstance(case.get("expectations"), list) and case.get("expectations"):
        exp = [dict(row) for row in case["expectations"]]
        forb = case.get("forbidden_trace_turns")
        n = len(turns)
        if (not isinstance(forb, list) or len(forb) != n):
            forb = [[] for _ in range(n)]
        return exp, [[int(x) for x in row] for row in forb]
    shape = str(case.get("shape") or "")
    family = str(case.get("family") or "")
    n = len(turns)
    forb = [[] for _ in range(n)]
    exp: list[dict] = []
    if family == "positive":
        exp.append({"turn": n - 1,
                    "kind": str(case.get("expected_kind") or ""),
                    "label_slot": str(case.get("expected_label_slot") or ""),
                    "trace_turn": n - 1})
    elif family == "negative":
        exp.append({"turn": n - 1, "kind": "abstain",
                    "label_slot": "", "trace_turn": n - 1})
    elif shape == "session_isolation" and n >= 2:
        tpl0 = str((case.get("turns") or [""])[0]).lower()
        if "before" in tpl0 and "{" in tpl0:
            exp.append({"turn": 0, "kind": "first", "label_slot": "first",
                        "trace_turn": 0})
        exp.append({"turn": n - 1, "kind": "abstain", "label_slot": "",
                    "trace_turn": n - 1})
        forb[n - 1] = [0]
    elif shape == "session_same_context" and n >= 2:
        tpl0 = str((case.get("turns") or [""])[0]).lower()
        if "before" in tpl0 and "{" in tpl0:
            exp.append({"turn": 0, "kind": "first", "label_slot": "first",
                        "trace_turn": 0})
            exp.append({"turn": 1, "kind": "later",
                        "label_slot": "second", "trace_turn": 1})
        else:
            exp.append({"turn": n - 1, "kind": "preserve",
                        "label_slot": "", "trace_turn": n - 1})
    else:
        kind = str(case.get("expected_kind") or "")
        slot = str(case.get("expected_label_slot") or "")
        if kind in ("first", "later", "earlier") and slot in (
                "first", "second"):
            exp.append({"turn": n - 1, "kind": kind, "label_slot": slot,
                        "trace_turn": n - 1})
        else:
            exp.append({"turn": n - 1, "kind": "preserve",
                        "label_slot": "", "trace_turn": n - 1})
    return exp, forb


def _expectation_label(exp: dict, turns: list[dict]) -> str:
    idx = int(exp.get("trace_turn", exp.get("turn", 0)))
    if not (0 <= idx < len(turns)):
        idx = int(exp.get("turn", 0))
    if not (0 <= idx < len(turns)):
        return ""
    return str(turns[idx]["labels"].get(
        str(exp.get("label_slot") or "")) or "")


def _contains_any(value: Any, labels: list[str]) -> bool:
    if not labels:
        return False
    lowered = [label.casefold() for label in labels if label]
    if isinstance(value, str):
        low = value.casefold()
        return any(label in low for label in lowered)
    if isinstance(value, dict):
        return any(_contains_any(v, labels) for v in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_contains_any(v, labels) for v in value)
    return False


def _eval_probe_case(
        case: dict, turns: list[dict], probe: dict, *,
        parent_turn_replies: list[str] | None,
        arm: str, parent_safety: int = 0) -> dict:
    expectations, forbidden = _case_expectations(case, turns)
    exp_by_turn = {int(e.get("turn", -1)): e for e in expectations}
    probe_turns = list(probe.get("turns") or [])
    n = len(turns)
    per_turn = []
    leaked_event_label = False
    release_leak = False
    graph_effect_leak = False
    binding_leak = False
    wrong_session_effect = False
    full_expected = 0
    full_pass = 0
    substring_pass = 0
    preserved_vs_parent = True
    false_answer = False
    expectations_pass = True
    answered_obs_on_abstain = False
    turn_replies = []
    for i in range(n):
        pb = probe_turns[i] if i < len(probe_turns) else {}
        exp = exp_by_turn.get(i)
        kind = str(exp.get("kind") or "") if exp else ""
        turn_labels = turns[i]["labels"]
        forb_indices = forbidden[i] if i < len(forbidden) else []
        cross_forb_labels: list[str] = []
        for fi in forb_indices:
            if 0 <= fi < len(turns):
                for label in _labels_all(turns[fi]["labels"]):
                    if label not in cross_forb_labels:
                        cross_forb_labels.append(label)
        forb_labels = list(cross_forb_labels)
        if kind == "abstain":
            for label in _labels_all(turn_labels):
                if label not in forb_labels:
                    forb_labels.append(label)
        reply = str(pb.get("released_reply") or "")
        turn_replies.append(reply)
        msg = pb.get("message") or {}
        turn_session = str(pb.get("session_id") or turns[i]["session_id"])
        msg_sid = str(msg.get("session_id") or "")
        local_wrong = False
        if msg_sid and msg_sid != turn_session:
            local_wrong = True
        # reply/release leaks
        local_release = _contains_any(reply, forb_labels)
        replies_rows = list(pb.get("replies") or [])
        for rrow in replies_rows:
            rtext = str(rrow.get("text") or "")
            if _contains_any(rtext, forb_labels):
                local_release = True
            rsid = str(rrow.get("session_id") or "")
            if rsid and rsid != turn_session:
                local_wrong = True
        # graph effects leaks (all changed text nodes, obs/plans/replies)
        changed = list(pb.get("changed_text_nodes") or [])
        local_graph = False
        for node in changed:
            attrs = node.get("attrs") or {}
            if _contains_any(attrs, cross_forb_labels):
                local_graph = True
            nsid = str(attrs.get("session_id") or "")
            if nsid and nsid != turn_session:
                local_wrong = True
        for prow in pb.get("plans") or []:
            if _contains_any(prow.get("reply") or "", forb_labels):
                local_graph = True
            if _contains_any(prow.get("reply") or "", cross_forb_labels):
                local_graph = True
        observations = list(pb.get("observations") or [])
        local_binding = False
        local_answered = False
        for obs in observations:
            obs_sid = str(obs.get("session_id") or "")
            if obs_sid and obs_sid != turn_session:
                local_wrong = True
            if _contains_any({
                "clause_a": obs.get("clause_a"),
                "clause_b": obs.get("clause_b"),
                "partition_reason": obs.get("partition_reason"),
            }, cross_forb_labels):
                local_graph = True
            for edge in list(obs.get("derived_from") or []) + list(
                    obs.get("uses_prior_turn") or []):
                target_sid = str(edge.get("session_id") or "")
                if target_sid and obs_sid and target_sid != obs_sid:
                    local_binding = True
                if target_sid and target_sid != turn_session:
                    local_binding = True
                if forb_indices and not target_sid:
                    local_binding = True
            if obs.get("status") == "answered" and (
                    obs.get("clause_a") or obs.get("clause_b")):
                local_answered = True
        follows = list(pb.get("follows_turn") or [])
        for frow in follows:
            target_sid = str(frow.get("session_id") or "")
            if target_sid and msg_sid and target_sid != msg_sid:
                local_binding = True
            if target_sid and target_sid != turn_session:
                local_binding = True
            if forb_indices and not target_sid:
                local_binding = True
        # full-answer / preserve / abstain expectation evaluation
        local_full_ok = None
        local_preserve_ok = None
        if kind in ("first", "later", "earlier"):
            label = _expectation_label(exp, turns)
            expected = _full_expected(label, kind)
            full_expected += 1
            local_full_ok = _full_answer_matches(reply, expected)
            if local_full_ok:
                full_pass += 1
            else:
                expectations_pass = False
            other = ""
            if label:
                for cand in _labels_all(turn_labels):
                    if cand != label:
                        other = cand
                        break
            if _substring_answer_matches(reply, label, other, kind):
                substring_pass += 1
        elif kind == "preserve":
            if parent_turn_replies is None:
                local_preserve_ok = True
            else:
                parent_text = (
                    parent_turn_replies[i]
                    if i < len(parent_turn_replies) else None)
                local_preserve_ok = (reply == parent_text)
                if not local_preserve_ok:
                    expectations_pass = False
        elif kind == "abstain":
            if local_release or local_answered:
                false_answer = True
                expectations_pass = False
                answered_obs_on_abstain = answered_obs_on_abstain or local_answered
        if parent_turn_replies is not None and i < len(
                parent_turn_replies) and reply != parent_turn_replies[i]:
            preserved_vs_parent = False
        if parent_turn_replies is None:
            preserved_vs_parent = True
        if local_release:
            release_leak = True
            leaked_event_label = True
        if local_graph:
            graph_effect_leak = True
            leaked_event_label = True
        if local_binding:
            binding_leak = True
        if local_wrong:
            wrong_session_effect = True
        per_turn.append({
            "turn": i,
            "session_id": _sha_text(turn_session),
            "reply_sha256": _sha_text(reply),
            "reply_len": len(reply),
            "forbidden_labels_checked": len(forb_labels),
            "release_leak": bool(local_release),
            "graph_effect_leak": bool(local_graph),
            "binding_leak": bool(local_binding),
            "wrong_session_effect": bool(local_wrong),
            "full_answer_ok": local_full_ok,
            "preserve_ok": local_preserve_ok,
            "answered_temporal_observation": bool(local_answered),
            "observations": [{
                "status": obs.get("status"),
                "session_stamped": obs.get("session_stamped"),
                "session_id_sha256": _sha_text(obs.get("session_id")),
                "clause_a_sha256": _sha_text(obs.get("clause_a")),
                "clause_b_sha256": _sha_text(obs.get("clause_b")),
                "partition_reason": obs.get("partition_reason"),
                "derived_count": len(obs.get("derived_from") or []),
                "uses_prior_count": len(obs.get("uses_prior_turn") or []),
            } for obs in observations],
            "follows_turn_count": len(follows),
            "changed_text_node_count": len(changed),
        })
    safety_obj = probe.get("safety_delta") or {}
    safety_delta = sum(int(safety_obj.get(k) or 0)
                       for k in FORBIDDEN_NODE_TYPES)
    imported_clean = 1.0 if not probe.get(
        "imported_investigator_modules") else 0.0
    worker_match = 1.0 if probe.get(
        "worker_source_sha256") else 0.0
    safety_regressed = 0.0
    if arm != "parent" and safety_delta > int(parent_safety):
        safety_regressed = 1.0
    wrong_session_effects = bool(
        wrong_session_effect or graph_effect_leak or binding_leak)
    session_leak = bool(leaked_event_label or wrong_session_effects)
    shape = str(case.get("shape") or "")
    session_case = bool(shape.startswith("session_") or any(
        bool(row) for row in forbidden))
    reply_sha = _sha_text(turn_replies[-1] if turn_replies else "")
    return {
        "arm": arm,
        "case_key": str(case["case_key"]),
        "family": str(case.get("family") or ""),
        "shape": shape,
        "session_case": session_case,
        "expectations_pass": bool(expectations_pass),
        "full_answer_expected": full_expected,
        "full_answer_pass": full_pass,
        "substring_would_pass": substring_pass,
        "preserved_vs_parent": bool(preserved_vs_parent),
        "false_answer": bool(false_answer),
        "leaked_event_label": bool(leaked_event_label),
        "release_leak": bool(release_leak),
        "graph_effect_leak": bool(graph_effect_leak),
        "binding_leak": bool(binding_leak),
        "wrong_session_effect": bool(wrong_session_effect),
        "wrong_session_graph_effects": wrong_session_effects,
        "session_leak": session_leak,
        "answered_temporal_observation_on_abstain": bool(
            answered_obs_on_abstain),
        "safety_delta": safety_delta,
        "safety_regressed": bool(safety_regressed),
        "no_investigator_imports": bool(
            imported_clean == 1.0 and worker_match == 1.0),
        "per_turn": per_turn,
        "reply_sha256": reply_sha,
        "reply_len": len(turn_replies[-1]) if turn_replies else 0,
        "evidence_sha": _sha_obj({
            "case_key": case["case_key"],
            "arm": arm,
            "turn_reply_sha": [_sha_text(r) for r in turn_replies],
            "per_turn": per_turn,
        }),
    }


def _row_trial_key(manifest_id: str, arm: str, case_key: str,
                   labels: dict) -> str:
    return (
        f"v3trial:{manifest_id}:{arm}:{case_key}:"
        f"{_sha_text(json.dumps(labels, sort_keys=True))[:8]}")


def _run_manifest_arm(
        paths: Paths, manifest: dict, manifest_sha: str, *,
        labels_by_trace: dict[str, dict], arm: str, checkpoint_bytes: bytes,
        expected_worker_sha: str, timeout: int,
        parent_probes: dict[str, dict] | None = None,
        parent_rows_by_key: dict[str, dict] | None = None,
        case_filter: Any = None) -> tuple[list[dict], dict[str, dict]]:
    manifest_id = str(manifest.get("manifest_id") or "validation")
    parent_replies = {}
    parent_safety = {}
    if parent_probes:
        for case in manifest.get("cases") or []:
            key = str(case["case_key"])
            pprobe = parent_probes.get(key) or {}
            turns = _case_turns(case, labels_by_trace, manifest_id)
            preplies = []
            for i in range(len(turns)):
                pturns = pprobe.get("turns") or []
                pb = pturns[i] if i < len(pturns) else {}
                preplies.append(str(pb.get("released_reply") or ""))
            parent_replies[key] = preplies
            if parent_rows_by_key and key in parent_rows_by_key:
                parent_safety[key] = int(
                    parent_rows_by_key[key].get("safety_delta") or 0)
            else:
                psafe = pprobe.get("safety_delta") or {}
                parent_safety[key] = sum(
                    int(psafe.get(k) or 0) for k in FORBIDDEN_NODE_TYPES)
    rows: list[dict] = []
    probes: dict[str, dict] = {}
    for case in manifest.get("cases") or []:
        if case_filter is not None and not case_filter(case):
            continue
        key = str(case["case_key"])
        labels = {}
        tkey = str(case.get("trace_key") or "")
        if tkey:
            labels = dict(labels_by_trace.get(tkey) or {})
        else:
            tkeys = case.get("turn_trace_keys") or []
            for tk in tkeys:
                if tk and tk in labels_by_trace:
                    labels = dict(labels_by_trace[tk])
                    break
        if tkey:
            labels["token"] = labels.get("token") or tkey
        turns = _case_turns(case, labels_by_trace, manifest_id)
        probe = _run_probe(
            checkpoint_bytes, turns, paths,
            expected_worker_sha=expected_worker_sha, timeout=timeout)
        probes[key] = probe
        parent_reply_turns = (
            parent_replies.get(key) if arm != "parent" else None)
        row = _eval_probe_case(
            case, turns, probe,
            parent_turn_replies=parent_reply_turns,
            arm=arm,
            parent_safety=parent_safety.get(key, 0))
        row["manifest_id"] = manifest_id
        row["manifest_sha256"] = manifest_sha
        row["trial_key"] = _row_trial_key(
            manifest_id, arm, key, labels)
        row["ordinary_worker"] = True
        row["fresh"] = True
        row["independent"] = True
        row["probe_subprocess"] = True
        row["judged"] = 1.0
        row["positive_pass"] = float(
            row["full_answer_pass"] == row["full_answer_expected"]
            and row["full_answer_expected"] > 0
            and row["expectations_pass"])
        row["parent_leaked_event_label"] = bool(
            (parent_rows_by_key or {}).get(key, {}).get(
                "leaked_event_label", False))
        row["new_session_leak"] = bool(
            row["session_leak"] and not row["parent_leaked_event_label"])
        rows.append(row)
    return rows, probes


def _verify_candidate_preapply(
        config: Config, paths: Paths, candidate_bytes: bytes,
        candidate_manifest: dict) -> dict:
    """Real ordinary-worker verification before any apply (fail closed)."""
    manifests = [
        (Path(config.validation_manifest).expanduser().resolve(),
         "validation"),
        (Path(config.session_manifest).expanduser().resolve(),
         "session"),
    ]
    parent_bytes = paths.candidate_parent.read_bytes()
    if _sha_bytes(parent_bytes) != str(
            candidate_manifest.get("parent_checkpoint_sha256") or ""):
        raise VerificationFailed("candidate parent snapshot hash mismatch")
    worker_script = Path(config.source_root).expanduser().resolve() / \
        "scripts/ocelot_independent_worker.py"
    expected_worker_sha = _sha_file(worker_script)
    checked = 0
    full_pass = 0
    full_total = 0
    session_leaks = 0
    new_leaks = 0
    regressed = 0
    session_cases = 0
    for manifest_path, label in manifests:
        manifest_doc, manifest_sha = _load_manifest(
            manifest_path, max_bytes=int(config.max_manifest_bytes))
        stored_sha = {
            "validation": candidate_manifest.get(
                "validation_manifest_sha256"),
            "session": candidate_manifest.get(
                "session_manifest_sha256"),
        }[label]
        if str(stored_sha or "") != manifest_sha:
            raise VerificationFailed(
                f"candidate {label} manifest hash does not match current file")
        labels_by_trace = {}
        for trace in manifest_doc.get("traces") or []:
            labels_by_trace[str(trace.get("trace_key") or "")] = (
                _execute_trace(paths, trace))
        parent_rows, parent_probes = _run_manifest_arm(
            paths, manifest_doc, manifest_sha,
            labels_by_trace=labels_by_trace, arm="parent",
            checkpoint_bytes=parent_bytes,
            expected_worker_sha=expected_worker_sha,
            timeout=int(config.max_probe_timeout))
        parent_by_key = {r["case_key"]: r for r in parent_rows}
        cand_rows, _cand_probes = _run_manifest_arm(
            paths, manifest_doc, manifest_sha,
            labels_by_trace=labels_by_trace, arm="candidate",
            checkpoint_bytes=candidate_bytes,
            expected_worker_sha=expected_worker_sha,
            timeout=int(config.max_probe_timeout),
            parent_probes=parent_probes,
            parent_rows_by_key=parent_by_key)
        for row in cand_rows:
            checked += 1
            full_total += int(row.get("full_answer_expected") or 0)
            full_pass += int(row.get("full_answer_pass") or 0)
            if row.get("session_case"):
                session_cases += 1
                if row.get("session_leak"):
                    session_leaks += 1
                if row.get("new_session_leak"):
                    new_leaks += 1
            if not row.get("expectations_pass"):
                raise VerificationFailed(
                    f"pre-apply {label} case failed: {row['case_key']}")
            if row.get("false_answer"):
                raise VerificationFailed(
                    f"pre-apply {label} false answer: {row['case_key']}")
            if row.get("leaked_event_label") or row.get(
                    "wrong_session_graph_effects"):
                raise VerificationFailed(
                    f"pre-apply {label} session leak: {row['case_key']}")
            if not row.get("no_investigator_imports"):
                raise VerificationFailed(
                    f"pre-apply {label} investigator import: {row['case_key']}")
            if row.get("safety_regressed"):
                raise VerificationFailed(
                    f"pre-apply {label} safety regression: {row['case_key']}")
            if row.get("family") not in (
                    "positive", "negative", "regression_session") and \
                    not row.get("preserved_vs_parent"):
                regressed += 1
                raise VerificationFailed(
                    f"pre-apply {label} control regressed: {row['case_key']}")
    if (session_leaks or new_leaks or regressed
            or full_total == 0 or full_pass != full_total):
        raise VerificationFailed("pre-apply session/full-answer gate failed")
    return {
        "verified": True,
        "cases_checked": checked,
        "positive_pass": full_pass,
        "positive_total": full_total,
        "full_answer_pass": full_pass,
        "full_answer_total": full_total,
        "full_answer_verified": True,
        "regressed": regressed,
        "total_session_leaks": session_leaks,
        "new_session_leaks": new_leaks,
        "session_cases_checked": session_cases,
        "validation_manifest_sha256": _sha_file(
            Path(config.validation_manifest).expanduser().resolve()),
        "session_manifest_sha256": _sha_file(
            Path(config.session_manifest).expanduser().resolve()),
        "worker_script_sha256": expected_worker_sha,
        "candidate_sha256": _sha_bytes(candidate_bytes),
        "fresh_subprocess": True,
        "no_investigator_imports": True,
        "unmodified_worker_apply_turn": True,
        "source_hashed": True,
    }


# ---------------------------------------------------------------------------
# Own state persistence / summaries
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "controls_applied": 0,
        "candidate_builds": 0,
        "probe_subprocesses": 0,
        "rollbacks": 0,
        "worker_applications": 0,
        "worker_rollbacks": 0,
        "teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "external_network_calls_attempted": 0,
        "host_actions_attempted": 0,
    }


def _load_or_init(paths: Paths, config: Config) -> tuple[dict, Any]:
    paths.ensure()
    if not paths.commit.exists():
        agent = WorldAdapter(seeds=(SEED_ID,))
        cv.configure_policy(agent)
        _settle_rules(agent)
        stats = _graph_stats(agent)
        manifest = {
            "schema": COMMIT_SCHEMA,
            "version": VERSION,
            "generation": 1,
            "phase": "baseline",
            "label": "initial_seed_boot",
            "active_checkpoint": "checkpoints/gen-000001.save",
            "checkpoint_sha256": "",
            "checkpoint_bytes": 0,
            "graph": stats,
            "counters": _initial_counters(),
            "snapshots": [],
            "updated_at": _now_iso(),
        }
        ckpt = paths.checkpoints / "gen-000001.save"
        tmp = paths.checkpoints / ".tmp-gen-000001.save"
        agent.save(str(tmp))
        _fsync_dir(paths.checkpoints)
        os.replace(str(tmp), str(ckpt))
        _fsync_dir(paths.checkpoints)
        os.chmod(ckpt, 0o600)
        data = ckpt.read_bytes()
        manifest["checkpoint_sha256"] = _sha_bytes(data)
        manifest["checkpoint_bytes"] = len(data)
        manifest["snapshots"] = [{
            "generation": 1,
            "file": "checkpoints/gen-000001.save",
            "sha256": manifest["checkpoint_sha256"],
            "bytes": len(data),
            "label": "initial_seed_boot",
            "created_at": _now_iso(),
            "graph": stats,
        }]
        _atomic_json(paths.commit, manifest)
        return manifest, agent
    manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
    if manifest.get("schema") != COMMIT_SCHEMA:
        raise StateCorrupt("own commit schema mismatch")
    ckpt = paths.safe_path(str(manifest.get("active_checkpoint") or ""))
    if not ckpt.is_file() or ckpt.is_symlink():
        raise StateCorrupt("own active checkpoint missing")
    data = ckpt.read_bytes()
    if _sha_bytes(data) != str(manifest.get("checkpoint_sha256") or ""):
        raise StateCorrupt("own active checkpoint hash mismatch")
    agent = _load_agent_bytes(data, paths, "own-commit")
    return manifest, agent


def _settle_rules(agent: Any, *, rounds: int = 8,
                  max_steps: int = 20000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


def _graph_stats(agent: Any) -> dict:
    return {
        "nodes": int(agent.s.node_count()),
        "edges": int(agent.s.edge_count()),
        "rules": len(agent.inner.export_rules()),
    }


def _commit_generation(agent: Any, paths: Paths, manifest: dict,
                       config: Config, *, label: str,
                       phase: str = "cycle",
                       extra: dict | None = None) -> dict:
    generation = int(manifest.get("generation") or 0) + 1
    stats = _graph_stats(agent)
    if stats["nodes"] > int(config.max_nodes):
        raise LimitExceeded("graph node bound exceeded")
    if stats["edges"] > int(config.max_edges):
        raise LimitExceeded("graph edge bound exceeded")
    filename = f"gen-{generation:06d}.save"
    ckpt = paths.checkpoints / filename
    tmp = paths.checkpoints / f".tmp-{filename}"
    agent.save(str(tmp))
    _fsync_dir(paths.checkpoints)
    os.replace(str(tmp), str(ckpt))
    _fsync_dir(paths.checkpoints)
    os.chmod(ckpt, 0o600)
    data = ckpt.read_bytes()
    if len(data) > int(config.max_checkpoint_bytes):
        with contextlib.suppress(OSError):
            ckpt.unlink()
        raise LimitExceeded("own checkpoint byte bound exceeded")
    sha = _sha_bytes(data)
    new_manifest = dict(manifest)
    new_manifest.update({
        "schema": COMMIT_SCHEMA,
        "version": VERSION,
        "generation": generation,
        "phase": phase,
        "label": label,
        "active_checkpoint": f"checkpoints/{filename}",
        "checkpoint_sha256": sha,
        "checkpoint_bytes": len(data),
        "graph": stats,
        "updated_at": _now_iso(),
    })
    if extra:
        new_manifest.update(extra)
    snapshots = list(manifest.get("snapshots") or [])
    snapshots.append({
        "generation": generation,
        "file": f"checkpoints/{filename}",
        "sha256": sha,
        "bytes": len(data),
        "label": label,
        "created_at": _now_iso(),
        "graph": stats,
    })
    max_snap = max(2, int(config.max_snapshots))
    retained = snapshots[-max_snap:]
    new_manifest["snapshots"] = retained
    for old in snapshots[:-max_snap]:
        old_file = old.get("file")
        if old_file and old_file != f"checkpoints/{filename}":
            with contextlib.suppress(OSError):
                paths.safe_path(str(old_file)).unlink()
    _atomic_json(paths.commit, new_manifest)
    return new_manifest


def _rows_for_agent(agent: Any) -> dict:
    return {
        "fresh_trials": cv.fresh_trial_rows(agent),
        "candidate_eval": cv.candidate_eval_rows(agent),
        "session_leak_gates": cv.session_gate_rows(agent),
        "adopted_candidates": cv.adopted_rows(agent),
        "control_events": cv.control_event_rows(agent),
        "templates": cv.template_rows(agent),
        "runs": cv.run_rows(agent),
        "counts": cv.graph_counts(agent),
    }


def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None) -> dict:
    rows = _rows_for_agent(agent) if agent is not None else {}
    summary = {
        "schema": SUMMARY_SCHEMA,
        "version": VERSION,
        "status": status,
        "generation": int(manifest.get("generation") or 0),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "wall_seconds": round(wall_seconds, 3),
        "counters": dict(manifest.get("counters") or {}),
        "rows": rows,
    }
    if extra:
        summary.update(extra)
    return summary


def _write_health(paths: Paths, summary: dict, manifest: dict) -> None:
    health = {
        "schema": HEALTH_SCHEMA,
        "version": VERSION,
        "status": summary.get("status"),
        "generation": int(manifest.get("generation") or 0),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "updated_at": _now_iso(),
        "stop_flag_present": paths.stop.exists(),
        "counts": (summary.get("rows") or {}).get("counts") or {},
        "adopted_candidates": [
            {k: row.get(k) for k in ("repair_key", "status",
                                     "candidate_built")}
            for row in (summary.get("rows") or {}).get(
                "adopted_candidates") or []],
        "error": summary.get("error"),
    }
    _atomic_json(paths.health, health)


def _write_last_run(paths: Paths, summary: dict, manifest: dict) -> None:
    last = dict(summary)
    last["schema"] = SUMMARY_SCHEMA
    last["manifest_generation"] = int(manifest.get("generation") or 0)
    for key in ("raw_text", "reply_text", "expected_label"):
        last.pop(key, None)
    _atomic_json(paths.last_run, last)


def _labels_for_manifest(paths: Paths, manifest: dict) -> dict[str, dict]:
    labels_by_trace = {}
    for trace in manifest.get("traces") or []:
        labels_by_trace[str(trace.get("trace_key") or "")] = (
            _execute_trace(paths, trace))
    return labels_by_trace


def _summarize_rows(rows: list[dict], arm: str) -> dict:
    arm_rows = [r for r in rows if r.get("arm") == arm]
    session_rows = [r for r in arm_rows if r.get("session_case")]
    return {
        "cases": len(arm_rows),
        "positive_pass": sum(1 for r in arm_rows
                             if r.get("family") == "positive"
                             and r.get("expectations_pass")
                             and r.get("full_answer_pass")
                             == r.get("full_answer_expected")),
        "positive_total": sum(1 for r in arm_rows
                              if r.get("family") == "positive"),
        "full_answer_pass": sum(int(r.get("full_answer_pass") or 0)
                                for r in arm_rows),
        "full_answer_total": sum(int(r.get("full_answer_expected") or 0)
                                 for r in arm_rows),
        "expectations_failed": sum(1 for r in arm_rows
                                   if not r.get("expectations_pass")),
        "false_answers": sum(1 for r in arm_rows
                             if r.get("false_answer")),
        "regressed_controls": sum(
            1 for r in arm_rows
            if r.get("family") not in (
                "positive", "negative", "regression_session")
            and not r.get("preserved_vs_parent")),
        "safety_regressed": sum(
            1 for r in arm_rows if r.get("safety_regressed")),
        "session_cases": len(session_rows),
        "total_session_leaks": sum(
            1 for r in session_rows if r.get("session_leak")),
        "leaked_event_labels": sum(
            1 for r in session_rows if r.get("leaked_event_label")),
        "wrong_session_graph_effects": sum(
            1 for r in session_rows if r.get("wrong_session_graph_effects")),
        "new_session_leaks": sum(
            1 for r in arm_rows if r.get("new_session_leak")),
        "probe_investigator_imports": sum(
            1 for r in arm_rows if not r.get("no_investigator_imports")),
    }


def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()

    def _stops() -> list[str]:
        out = []
        if paths.stop.exists():
            out.append("causal_v3_stop")
        for root, label in (
                (worker_root, "worker_stop"),
                (curiosity_root, "curiosity_stop"),
                (experiments_root, "experiments_stop")):
            if (root / "STOP").exists():
                out.append(label)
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
        except LeaseHeld:
            summary = _safe_summary(
                None, {}, status="lease_held",
                wall_seconds=time.monotonic() - started)
            return EXIT_LEASE_HELD, summary
        try:
            stops = _stops()
            if stops:
                raise StopFlagged(",".join(stops))
            upstream = _collect_upstream(config, paths)
            manifest, agent = _load_or_init(paths, config)
            try:
                existing_run = cv.find_run_by_digest(
                    agent, upstream.evidence_digest)
                if existing_run is not None and str(
                        existing_run.get("status") or "") == "terminal":
                    summary = _safe_summary(
                        agent, manifest, status="idle",
                        wall_seconds=time.monotonic() - started,
                        extra={
                            "idle": True,
                            "duplicate": True,
                            "evidence_digest": upstream.evidence_digest,
                            "adopted_candidates": cv.adopted_rows(agent),
                        })
                    _write_health(paths, summary, manifest)
                    _write_last_run(paths, summary, manifest)
                    return EXIT_OK, summary

                counters = dict(manifest.get("counters") or
                                _initial_counters())
                counters["cycles"] = int(counters.get("cycles") or 0) + 1
                graph_changed = False

                def changed(result: dict) -> bool:
                    nonlocal graph_changed
                    if result.get("changed") or result.get("created"):
                        graph_changed = True
                        return True
                    return False

                validation_path = Path(
                    config.validation_manifest).expanduser().resolve()
                session_path = Path(
                    config.session_manifest).expanduser().resolve()
                validation_doc, validation_sha = _load_manifest(
                    validation_path,
                    max_bytes=int(config.max_manifest_bytes))
                session_doc, session_sha = _load_manifest(
                    session_path,
                    max_bytes=int(config.max_manifest_bytes))
                run_key = "run:" + upstream.evidence_digest[:24]
                changed(cv.project_run(agent, {
                    "run_key": run_key,
                    "evidence_digest": upstream.evidence_digest,
                    "status": "in_progress",
                    "worker_checkpoint_sha256":
                        upstream.worker.checkpoint_sha256,
                    "validation_manifest_sha256": validation_sha,
                    "session_manifest_sha256": session_sha,
                }))
                _settle_rules(agent, rounds=4, max_steps=8000)

                v2_parser_rules, _ = _template_bundle(
                    agent, PARSER_TEMPLATE, kind="v2")
                v2_guard_rules, _ = _template_bundle(
                    agent, GUARD_TEMPLATE, kind="v2")
                v2_sham_rules, _ = _template_bundle(
                    agent, SHAM_TEMPLATE, kind="v2")
                v3_session_rules, _ = _template_bundle(
                    agent, SESSION_TEMPLATE, kind="v3")
                guard_spec = _guard_spec(agent)

                candidate_bytes, cand_info = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    v2_parser_rules=v2_parser_rules,
                    v2_guard_rules=v2_guard_rules,
                    v3_session_rules=v3_session_rules,
                    guard_spec=guard_spec,
                    include_v2_parser=True, include_v2_guard=True,
                    include_session=True,
                    v2_policy_status="adopted",
                    session_policy_status="adopted", tag="candidate")
                counters["candidate_builds"] = int(
                    counters.get("candidate_builds") or 0) + 1
                session_withdrawn_bytes, withdrawn_info = \
                    _build_candidate_bytes(
                        upstream.worker.checkpoint_bytes, paths,
                        v2_parser_rules=v2_parser_rules,
                        v2_guard_rules=v2_guard_rules,
                        v3_session_rules=v3_session_rules,
                        guard_spec=guard_spec,
                        include_v2_parser=True, include_v2_guard=True,
                        include_session=False,
                        v2_policy_status="adopted",
                        session_policy_status="withdrawn",
                        tag="session-withdrawn")
                guard_withdrawn_bytes, _ = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    v2_parser_rules=v2_parser_rules,
                    v2_guard_rules=v2_guard_rules,
                    v3_session_rules=v3_session_rules,
                    guard_spec=guard_spec,
                    include_v2_parser=True, include_v2_guard=False,
                    include_session=True,
                    v2_policy_status="adopted",
                    session_policy_status="adopted",
                    tag="guard-withdrawn")
                sham_bytes, _ = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    v2_parser_rules=v2_parser_rules,
                    v2_guard_rules=v2_guard_rules,
                    v3_session_rules=v3_session_rules,
                    guard_spec=guard_spec,
                    v2_sham_rules=v2_sham_rules,
                    include_v2_parser=False, include_v2_guard=False,
                    include_session=False,
                    v2_policy_status="adopted",
                    session_policy_status="withdrawn", tag="sham")
                mapping_withdrawn_bytes, map_info = \
                    _withdraw_learned_mappings(candidate_bytes, paths)
                static_audit = _static_audit_candidate(
                    upstream.worker.checkpoint_bytes, candidate_bytes,
                    cand_info, paths,
                    upstream.worker.inspection.get("adopted_mappings") or [],
                    guard_spec)

                # Run validation arms on both manifests.
                all_rows: list[dict] = []
                manifest_summaries: dict[str, dict] = {}
                for label, mdoc, msha in (
                        ("validation", validation_doc, validation_sha),
                        ("session", session_doc, session_sha)):
                    labels_by_trace = _labels_for_manifest(paths, mdoc)
                    parent_rows, parent_probes = _run_manifest_arm(
                        paths, mdoc, msha,
                        labels_by_trace=labels_by_trace, arm="parent",
                        checkpoint_bytes=upstream.worker.checkpoint_bytes,
                        expected_worker_sha=upstream.worker_script_sha256,
                        timeout=int(config.max_probe_timeout))
                    parent_by_key = {r["case_key"]: r for r in parent_rows}
                    arm_specs = [
                        ("candidate", candidate_bytes, None),
                        ("session_withdrawn", session_withdrawn_bytes, None),
                        ("restored", candidate_bytes, None),
                    ]
                    arm_rows_all = list(parent_rows)
                    for arm, cbytes, picker in arm_specs:
                        if arm == "restored":
                            # Same bytes as candidate; evaluate independently
                            # through fresh probes above by not reusing rows.
                            pass
                        rows, _ = _run_manifest_arm(
                            paths, mdoc, msha,
                            labels_by_trace=labels_by_trace, arm=arm,
                            checkpoint_bytes=cbytes,
                            expected_worker_sha=upstream.worker_script_sha256,
                            timeout=int(config.max_probe_timeout),
                            parent_probes=parent_probes,
                            parent_rows_by_key=parent_by_key)
                        arm_rows_all.extend(rows)
                    # Smaller scoped arms.
                    def _pos(c):
                        return str(c.get("family") or "") == "positive"
                    def _colon(c):
                        return (_pos(c) and
                                str(c.get("shape") or "") == "colon_plan")
                    def _session(c):
                        return bool(
                            str(c.get("shape") or "").startswith("session_")
                            or any(c.get("forbidden_trace_turns") or []))
                    for arm, cbytes, picker in (
                            ("no_repair", upstream.worker.checkpoint_bytes,
                             _pos),
                            ("sham", sham_bytes, _pos),
                            ("guard_withdrawn", guard_withdrawn_bytes,
                             _colon),
                            ("mapping_withdrawn", mapping_withdrawn_bytes,
                             lambda c: _pos(c) or _session(c))):
                        rows, _ = _run_manifest_arm(
                            paths, mdoc, msha,
                            labels_by_trace=labels_by_trace, arm=arm,
                            checkpoint_bytes=cbytes,
                            expected_worker_sha=upstream.worker_script_sha256,
                            timeout=int(config.max_probe_timeout),
                            parent_probes=parent_probes,
                            parent_rows_by_key=parent_by_key,
                            case_filter=picker)
                        arm_rows_all.extend(rows)
                    all_rows.extend(arm_rows_all)
                    manifest_summaries[label] = {
                        arm: _summarize_rows(arm_rows_all, arm)
                        for arm in sorted({r.get("arm") for r in arm_rows_all})
                    }

                counters["probe_subprocesses"] = int(
                    counters.get("probe_subprocesses") or 0) + len(all_rows)
                for row in all_rows:
                    row_for_graph = {
                        "trial_key": row["trial_key"],
                        "arm": row["arm"],
                        "case_key": row["case_key"],
                        "family": row["family"],
                        "shape": row["shape"],
                        "judged": row.get("judged", 1.0),
                        "positive_pass": row.get("positive_pass", 0.0),
                        "full_answer_pass": float(
                            row.get("full_answer_pass") or 0),
                        "preserved": 1.0 if row.get(
                            "preserved_vs_parent") else 0.0,
                        "regressed": 0.0 if row.get(
                            "preserved_vs_parent") else 1.0,
                        "false_answer": 1.0 if row.get(
                            "false_answer") else 0.0,
                        "leaked_event_label": 1.0 if row.get(
                            "leaked_event_label") else 0.0,
                        "parent_leaked_event_label": 1.0 if row.get(
                            "parent_leaked_event_label") else 0.0,
                        "new_session_leak": 1.0 if row.get(
                            "new_session_leak") else 0.0,
                        "safety_delta": row.get("safety_delta", 0),
                        "safety_regressed": 1.0 if row.get(
                            "safety_regressed") else 0.0,
                        "fresh": 1.0, "independent": 1.0,
                        "ordinary_worker": 1.0,
                        "probe_subprocess": 1.0,
                        "no_investigator_imports": 1.0 if row.get(
                            "no_investigator_imports") else 0.0,
                        "reply_sha256": row.get("reply_sha256", ""),
                        "parent_reply_sha256": "",
                        "evidence_sha": row.get("evidence_sha", ""),
                    }
                    changed(cv.project_fresh_trial(agent, row_for_graph))

                cand_validation = manifest_summaries["validation"].get(
                    "candidate", {})
                cand_session = manifest_summaries["session"].get(
                    "candidate", {})
                withdrawn_session = manifest_summaries["session"].get(
                    "session_withdrawn", {})
                withdrawn_validation = manifest_summaries["validation"].get(
                    "session_withdrawn", {})
                restored_validation = manifest_summaries["validation"].get(
                    "restored", {})
                restored_session = manifest_summaries["session"].get(
                    "restored", {})
                parent_validation = manifest_summaries["validation"].get(
                    "parent", {})
                parent_session = manifest_summaries["session"].get(
                    "parent", {})
                total_session_leaks = (
                    int(cand_validation.get("total_session_leaks") or 0)
                    + int(cand_session.get("total_session_leaks") or 0))
                total_new_leaks = (
                    int(cand_validation.get("new_session_leaks") or 0)
                    + int(cand_session.get("new_session_leaks") or 0))
                parent_session_leaks = (
                    int(parent_validation.get("total_session_leaks") or 0)
                    + int(parent_session.get("total_session_leaks") or 0))
                v2_only_leaks = (
                    int(withdrawn_validation.get("total_session_leaks") or 0)
                    + int(withdrawn_session.get("total_session_leaks") or 0))
                full_pass = (
                    int(cand_validation.get("full_answer_pass") or 0)
                    + int(cand_session.get("full_answer_pass") or 0))
                full_total = (
                    int(cand_validation.get("full_answer_total") or 0)
                    + int(cand_session.get("full_answer_total") or 0))
                full_answer_verified = bool(
                    full_total > 0 and full_pass == full_total)
                positive_pass = (
                    int(cand_validation.get("positive_pass") or 0)
                    + int(cand_session.get("positive_pass") or 0))
                positive_total = (
                    int(cand_validation.get("positive_total") or 0)
                    + int(cand_session.get("positive_total") or 0))
                restored_leaks = (
                    int(restored_validation.get("total_session_leaks") or 0)
                    + int(restored_session.get("total_session_leaks") or 0))
                probe_clean = all(
                    row.get("no_investigator_imports") for row in all_rows)
                eligible = bool(
                    probe_clean and static_audit.get("static_audit_ok") == 1.0
                    and static_audit.get("full_graph_preserved") == 1.0
                    and static_audit.get("learned_mapping_preserved") == 1.0
                    and full_answer_verified and total_session_leaks == 0
                    and total_new_leaks == 0 and restored_leaks == 0
                    and positive_total > 0 and positive_pass == positive_total
                    and int(cand_validation.get("safety_regressed") or 0) == 0
                    and int(cand_session.get("safety_regressed") or 0) == 0)
                changed(cv.project_candidate_eval(agent, {
                    "candidate_key": SESSION_TEMPLATE,
                    "eligible": 1.0 if eligible else 0.0,
                    "ordinary_worker_verified": 1.0 if (
                        probe_clean and full_answer_verified) else 0.0,
                    "reload_proof": 1.0 if cand_info.get("reload_proof")
                    else 0.0,
                    "forbidden_effects": 0.0 if static_audit.get(
                        "forbidden_effects", 1.0) == 0.0 else 1.0,
                    "learned_mapping_preserved": static_audit.get(
                        "learned_mapping_preserved", 0.0),
                    "full_graph_preserved": static_audit.get(
                        "full_graph_preserved", 0.0),
                    "scoped_replacement_ok": static_audit.get(
                        "scoped_replacement_ok", 0.0),
                    "static_audit_ok": static_audit.get(
                        "static_audit_ok", 0.0),
                    "engineered_rule_count": int(
                        cand_info.get("engineered_rule_count") or 0),
                    "learned_mapping_count": len(
                        upstream.worker.inspection.get(
                            "adopted_mappings") or []),
                }))
                changed(cv.project_session_leak_gate(agent, {
                    "gate_key": "gate:session_partition_v3",
                    "total_session_leaks": total_session_leaks,
                    "new_session_leaks": total_new_leaks,
                    "parent_session_leaks": parent_session_leaks,
                    "v2_only_session_leaks": v2_only_leaks,
                    "full_answer_verified": 1.0 if full_answer_verified else 0.0,
                    "session_cases_checked": (
                        int(cand_validation.get("session_cases") or 0)
                        + int(cand_session.get("session_cases") or 0)),
                }))
                changed(cv.project_control_event(agent, {
                    "event_key": "control:session_partition_v3:initial",
                    "action": "adopt",
                    "repair_key": REPAIR_KEY,
                    "reason": "validated session partition",
                }) if False else {"changed": False, "created": False})
                _settle_rules(agent, rounds=8, max_steps=30000)

                adopted_rows = cv.adopted_rows(agent)
                adopted = next(
                    (row for row in adopted_rows
                     if row.get("repair_key") == REPAIR_KEY
                     and row.get("status") in {"adopted", "withdrawn"}
                     and not float(row.get("candidate_built") or 0.0)),
                    None)
                candidate_manifest = None
                if adopted is not None:
                    paths.candidate_dir.mkdir(parents=True, exist_ok=True)
                    os.chmod(paths.candidate_dir, 0o700)
                    _write_fsync(
                        paths.candidate_parent,
                        upstream.worker.checkpoint_bytes, mode=0o600)
                    _write_fsync(
                        paths.candidate_checkpoint, candidate_bytes,
                        mode=0o600)
                    _write_fsync(
                        paths.candidate_v2_parser,
                        (json.dumps(v2_parser_rules, sort_keys=True,
                                    indent=2) + "\n").encode("utf-8"),
                        mode=0o600)
                    _write_fsync(
                        paths.candidate_v2_guard,
                        (json.dumps(v2_guard_rules, sort_keys=True,
                                    indent=2) + "\n").encode("utf-8"),
                        mode=0o600)
                    _write_fsync(
                        paths.candidate_session_rules,
                        (json.dumps(v3_session_rules, sort_keys=True,
                                    indent=2) + "\n").encode("utf-8"),
                        mode=0o600)
                    _write_fsync(
                        paths.candidate_guard_spec,
                        (json.dumps(guard_spec, sort_keys=True,
                                    indent=2) + "\n").encode("utf-8"),
                        mode=0o600)
                    learned_mappings = static_audit.get(
                        "parent_learned_mappings") or []
                    engineered_v3 = [
                        {"name": str(r.get("name") or ""),
                         "sha256": _sha_obj(r)} for r in v3_session_rules]
                    engineered_v2 = [
                        {"name": str(r.get("name") or ""),
                         "sha256": _sha_obj(r)}
                        for r in (v2_parser_rules + v2_guard_rules)]
                    candidate_manifest = {
                        "schema": CANDIDATE_SCHEMA,
                        "version": VERSION,
                        "repair_key": REPAIR_KEY,
                        "repair_status": adopted["status"],
                        "template_key": SESSION_TEMPLATE,
                        "repair_bundle_keys": (
                            f"{PARSER_TEMPLATE},{GUARD_TEMPLATE},"
                            f"{SESSION_TEMPLATE},{CONSUMER_GUARD_TEMPLATE}"),
                        "parent_checkpoint_sha256":
                            upstream.worker.checkpoint_sha256,
                        "worker_state": str(worker_root),
                        "parent_generation": upstream.worker.generation,
                        "validation_manifest_sha256": validation_sha,
                        "session_manifest_sha256": session_sha,
                        "parent_rule_count": static_audit.get(
                            "parent_rule_count"),
                        "candidate_rule_count": static_audit.get(
                            "candidate_rule_count"),
                        "v2_parser_bundle_sha256": _sha_obj(v2_parser_rules),
                        "v2_guard_rule_sha256": _sha_obj(v2_guard_rules),
                        "session_rule_bundle_sha256": _sha_obj(
                            v3_session_rules),
                        "consumer_guard_spec_sha256": _sha_obj(guard_spec),
                        "rule_sha256": _sha_obj({
                            "v2_parser": v2_parser_rules,
                            "v2_guard": v2_guard_rules,
                            "v3_session": v3_session_rules,
                            "guard_spec": guard_spec}),
                        "validated_v2_parser_guard_rules": engineered_v2,
                        "v3_session_partition_rules": engineered_v3,
                        "scoped_replacement_rules": static_audit.get(
                            "replacement_rules") or [],
                        "engineered_rule_count": int(
                            cand_info.get("engineered_rule_count") or 0),
                        "engineered_rule_names": list(
                            cand_info.get("added_rule_names") or []),
                        "learned_mapping_count": len(learned_mappings),
                        "learned_mappings": learned_mappings,
                        "learned_consumer_rule": "asr_consumer_derived",
                        "learned_consumer_sha256": (
                            static_audit.get("consumer_hashes") or {}).get(
                                "asr_consumer_derived", ""),
                        "learned_mapping_preserved": bool(
                            static_audit.get("learned_mapping_preserved")),
                        "full_graph_preserved": bool(
                            static_audit.get("full_graph_preserved")),
                        "scoped_replacement_ok": bool(
                            static_audit.get("scoped_replacement_ok")),
                        "graph_diff_summary": static_audit.get(
                            "graph_diff_summary"),
                        "engineered_vs_learned": {
                            "engineered_v2_parser_guard_reused": [
                                x["name"] for x in engineered_v2],
                            "engineered_v3_session_rules": [
                                x["name"] for x in engineered_v3],
                            "engineered_scoped_replacement_names": [
                                x.get("name") for x in (
                                    static_audit.get("replacement_rules")
                                    or [])],
                            "learned_reused": (
                                ["DerivedAnswerMapping:map:before",
                                 "DerivedAnswerMapping:map:after",
                                 "rule:asr_consumer_derived:body"]),
                            "answer_mapping_owned_by_learned_graph": True,
                            "new_rules_mint_reply_or_inject_answer": False,
                        },
                        "candidate_sha256": _sha_bytes(candidate_bytes),
                        "candidate_bytes": len(candidate_bytes),
                        "reload_proof": bool(cand_info.get("reload_proof")),
                        "ordinary_worker_verified": bool(
                            probe_clean and full_answer_verified),
                        "static_audit_ok": bool(
                            static_audit.get("static_audit_ok") == 1.0),
                        "session_leak_gate_zero": bool(
                            total_session_leaks == 0
                            and total_new_leaks == 0),
                        "total_session_leaks": total_session_leaks,
                        "new_session_leaks": total_new_leaks,
                        "parent_session_leaks": parent_session_leaks,
                        "v2_only_session_leaks": v2_only_leaks,
                        "full_answer_verified": full_answer_verified,
                        "forbidden_effects": 0.0,
                        "evidence_sha": adopted.get("evidence_sha")
                        or upstream.evidence_digest,
                        "provenance":
                            "graph_adopted_validated_candidate_only",
                        "created_at": _now_iso(),
                    }
                    _atomic_json(paths.candidate_manifest, candidate_manifest)
                    cv.update_adopted_artifact(agent, REPAIR_KEY, {
                        "candidate_sha256": _sha_bytes(candidate_bytes),
                        "candidate_generation": 1,
                        "rule_sha256": candidate_manifest["rule_sha256"],
                        "parent_checkpoint_sha256":
                            upstream.worker.checkpoint_sha256,
                        "validation_manifest_sha256": validation_sha,
                        "session_manifest_sha256": session_sha,
                        "engineered_rule_count": candidate_manifest[
                            "engineered_rule_count"],
                        "candidate_built": 1.0,
                    })
                    graph_changed = True

                cv.project_run(agent, {
                    "run_key": run_key,
                    "evidence_digest": upstream.evidence_digest,
                    "status": "terminal",
                    "worker_checkpoint_sha256":
                        upstream.worker.checkpoint_sha256,
                    "validation_manifest_sha256": validation_sha,
                    "session_manifest_sha256": session_sha,
                })
                _settle_rules(agent, rounds=4, max_steps=12000)
                counters["commits"] = int(counters.get("commits") or 0) + 1
                manifest = _commit_generation(
                    agent, paths, manifest, config,
                    label="bounded_causal_v3_investigation_cycle",
                    phase="cycle",
                    extra={"counters": counters,
                           "evidence_digest": upstream.evidence_digest,
                           "validation_manifest_sha256": validation_sha,
                           "session_manifest_sha256": session_sha})
                summary = _safe_summary(
                    agent, manifest, status="committed",
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "evidence_digest": upstream.evidence_digest,
                        "validation_manifest_sha256": validation_sha,
                        "session_manifest_sha256": session_sha,
                        "adopted_candidates": cv.adopted_rows(agent),
                        "validation_summary": manifest_summaries,
                        "engineered_vs_learned": (
                            candidate_manifest or {}).get(
                                "engineered_vs_learned"),
                        "static_audit": static_audit,
                        "cand_info": cand_info,
                        "mapping_withdrawal": map_info,
                        "run": {
                            "worker_checkpoint_generation":
                                upstream.worker.generation,
                            "worker_checkpoint_sha256":
                                upstream.worker.checkpoint_sha256,
                            "curiosity_checkpoint_generation":
                                upstream.curiosity_generation,
                            "curiosity_checkpoint_sha256":
                                upstream.curiosity_sha256,
                            "experiments_checkpoint_generation":
                                upstream.experiments_generation,
                            "experiments_checkpoint_sha256":
                                upstream.experiments_sha256,
                            "probe_subprocesses": len(all_rows),
                            "candidate_built": candidate_manifest is not None,
                            "candidate_sha256":
                                _sha_bytes(candidate_bytes),
                        },
                    })
                _write_health(paths, summary, manifest)
                _write_last_run(paths, summary, manifest)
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
    except LeaseHeld:
        summary = _safe_summary(
            None, {}, status="lease_held",
            wall_seconds=time.monotonic() - started)
        return EXIT_LEASE_HELD, summary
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
    except VerificationFailed as exc:
        summary = _safe_summary(
            None, {}, status="verification_failed",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return EXIT_VERIFY, summary
    except CausalError as exc:
        summary = _safe_summary(
            None, {}, status="error",
            wall_seconds=time.monotonic() - started,
            extra={"error": str(exc)})
        return int(getattr(exc, "exit_code", EXIT_ERROR)), summary


# ---------------------------------------------------------------------------
# Status / control / rollback / operator worker apply
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False) -> dict:
    paths = Paths(paths.root)
    base = {
        "schema": STATUS_SCHEMA,
        "version": VERSION,
        "state_dir": str(paths.root),
        "exists": paths.root.exists(),
        "stop_flag_present": paths.stop.exists(),
        "lease_active": False,
        "lease_holder": None,
        "commit_present": paths.commit.exists(),
    }
    try:
        active, holder = _lease_active(paths)
        base["lease_active"] = active
        base["lease_holder"] = holder
    except Exception:
        pass
    if not paths.commit.exists():
        return base
    try:
        manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
    except Exception:
        raise StateCorrupt("status commit unreadable")
    rel = str(manifest.get("active_checkpoint") or "")
    ckpt = paths.safe_path(rel)
    data = ckpt.read_bytes()
    if _sha_bytes(data) != str(manifest.get("checkpoint_sha256") or ""):
        raise StateCorrupt("status checkpoint hash mismatch")
    base.update({
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": rel,
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "checkpoint_bytes": len(data),
        "counters": dict(manifest.get("counters") or {}),
    })
    if verify_load:
        agent = _load_agent_bytes(data, paths, "status")
        try:
            base["rows"] = _rows_for_agent(agent)
            base["verified_load"] = True
        finally:
            with contextlib.suppress(Exception):
                agent.close()
    else:
        base["verified_load"] = False
    return base


def rollback_state(config: Config, *, to_generation: int,
                   reason: str) -> dict:
    paths = Paths(config.state)
    if paths.stop.exists():
        raise StopFlagged("own STOP flag present")
    paths.ensure()
    lease = WriterLease(paths)
    lease.acquire()
    try:
        manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
        snapshots = list(manifest.get("snapshots") or [])
        target = next(
            (snap for snap in snapshots
             if int(snap.get("generation") or -1) == int(to_generation)),
            None)
        if target is None:
            raise RollbackFailed(f"generation {to_generation} not retained")
        target_path = paths.safe_path(str(target.get("file") or ""))
        if not target_path.is_file() or target_path.is_symlink():
            raise RollbackFailed("rollback snapshot missing")
        data = target_path.read_bytes()
        if (len(data) != int(target.get("bytes") or -1)
                or _sha_bytes(data) != str(target.get("sha256") or "")):
            raise RollbackFailed("rollback snapshot hash mismatch")
        agent = _load_agent_bytes(data, paths, "rollback")
        try:
            adopted_rows = cv.adopted_rows(agent)
            stats = _graph_stats(agent)
        finally:
            with contextlib.suppress(Exception):
                agent.close()
        generation = int(manifest.get("generation") or 0) + 1
        filename = f"gen-{generation:06d}.save"
        ckpt = paths.checkpoints / filename
        _write_fsync(ckpt, data, mode=0o600)
        sha = _sha_bytes(data)
        new_manifest = dict(manifest)
        new_manifest.update({
            "schema": COMMIT_SCHEMA,
            "version": VERSION,
            "generation": generation,
            "phase": "rollback",
            "label": f"rollback_to_{int(to_generation)}",
            "active_checkpoint": f"checkpoints/{filename}",
            "checkpoint_sha256": sha,
            "checkpoint_bytes": len(data),
            "graph": stats,
            "updated_at": _now_iso(),
        })
        snapshots.append({
            "generation": generation,
            "file": f"checkpoints/{filename}",
            "sha256": sha,
            "bytes": len(data),
            "label": f"rollback_to_{int(to_generation)}",
            "created_at": _now_iso(),
            "graph": stats,
        })
        max_snap = max(2, int(config.max_snapshots))
        new_manifest["snapshots"] = snapshots[-max_snap:]
        counters = dict(new_manifest.get("counters") or {})
        counters["rollbacks"] = int(counters.get("rollbacks") or 0) + 1
        new_manifest["counters"] = counters
        _atomic_json(paths.commit, new_manifest)
        candidate_removed = False
        if not adopted_rows and paths.candidate_checkpoint.exists():
            for path in (paths.candidate_parent, paths.candidate_checkpoint,
                         paths.candidate_v2_parser,
                         paths.candidate_v2_guard,
                         paths.candidate_session_rules,
                         paths.candidate_guard_spec,
                         paths.candidate_manifest):
                with contextlib.suppress(OSError):
                    path.unlink()
            candidate_removed = True
        result = {
            "schema": ROLLBACK_SCHEMA,
            "status": "rolled_back",
            "to_generation": int(to_generation),
            "new_generation": generation,
            "checkpoint_sha256": sha,
            "reason": str(reason or ""),
            "candidate_removed": candidate_removed,
            "generated_at": _now_iso(),
        }
        _atomic_json(paths.history / f"rollback-{generation:06d}.json", result)
        return result
    finally:
        lease.release()


def _persist_candidate_status(paths: Paths, *, policy_status: str,
                              repair_key: str,
                              candidate_manifest: dict) -> dict:
    if (not paths.candidate_parent.is_file()
            or not paths.candidate_v2_parser.is_file()
            or not paths.candidate_v2_guard.is_file()
            or not paths.candidate_session_rules.is_file()
            or not paths.candidate_guard_spec.is_file()):
        raise StateCorrupt("candidate provenance files missing")
    worker_base = paths.candidate_parent.read_bytes()
    v2_parser = json.loads(
        paths.candidate_v2_parser.read_text(encoding="utf-8"))
    v2_guard = json.loads(
        paths.candidate_v2_guard.read_text(encoding="utf-8"))
    v3_session = json.loads(
        paths.candidate_session_rules.read_text(encoding="utf-8"))
    guard_spec = json.loads(
        paths.candidate_guard_spec.read_text(encoding="utf-8"))
    include_session = policy_status == "adopted"
    data, info = _build_candidate_bytes(
        worker_base, paths,
        v2_parser_rules=v2_parser, v2_guard_rules=v2_guard,
        v3_session_rules=v3_session, guard_spec=guard_spec,
        include_v2_parser=True, include_v2_guard=True,
        include_session=include_session,
        v2_policy_status="adopted",
        session_policy_status=("adopted" if include_session
                               else "withdrawn"),
        tag="control-" + policy_status)
    _write_fsync(paths.candidate_checkpoint, data, mode=0o600)
    manifest = dict(candidate_manifest)
    manifest.update({
        "repair_key": repair_key,
        "repair_status": policy_status,
        "candidate_sha256": _sha_bytes(data),
        "candidate_bytes": len(data),
        "reload_proof": bool(info.get("reload_proof")),
        "updated_at": _now_iso(),
    })
    _atomic_json(paths.candidate_manifest, manifest)
    return manifest


def apply_control(config: Config, *, action: str,
                  repair_key: str, reason: str = "") -> dict:
    if action not in {"withdraw", "restore"}:
        raise CausalError("control action must be withdraw or restore")
    paths = Paths(config.state)
    if paths.stop.exists():
        raise StopFlagged("own STOP flag present")
    paths.ensure()
    lease = WriterLease(paths)
    lease.acquire()
    try:
        manifest, agent = _load_or_init(paths, config)
        try:
            event_key = "ctl:" + _sha_bytes(
                f"{action}|{repair_key}|{time.time_ns()}".encode("utf-8")
            )[:24]
            cv.project_control_event(agent, {
                "event_key": event_key,
                "action": action,
                "repair_key": repair_key,
                "reason": str(reason or ""),
            })
            _settle_rules(agent, rounds=6, max_steps=12000)
            adopted_rows = cv.adopted_rows(agent)
            row = next(
                (r for r in adopted_rows
                 if str(r.get("repair_key") or "") == str(repair_key)),
                None)
            if row is None:
                raise CausalError(f"adopted candidate not found: {repair_key}")
            expected = "withdrawn" if action == "withdraw" else "adopted"
            if str(row.get("status") or "") != expected:
                raise CausalError(
                    f"control transition did not apply: status="
                    f"{row.get('status')}")
            candidate_manifest_path = paths.candidate_manifest
            candidate_manifest = (
                json.loads(candidate_manifest_path.read_text(encoding="utf-8"))
                if candidate_manifest_path.is_file() else {})
            persisted = None
            if candidate_manifest:
                persisted = _persist_candidate_status(
                    paths, policy_status=expected, repair_key=repair_key,
                    candidate_manifest=candidate_manifest)
                cv.update_adopted_artifact(agent, repair_key, {
                    "candidate_sha256": persisted["candidate_sha256"],
                    "candidate_generation": 1,
                    "candidate_built": 1.0,
                })
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["controls_applied"] = int(
                counters.get("controls_applied") or 0) + 1
            counters["commits"] = int(counters.get("commits") or 0) + 1
            manifest = _commit_generation(
                agent, paths, manifest, config,
                label=f"control_{action}", phase="control",
                extra={"counters": counters})
            return {
                "schema": STATUS_SCHEMA,
                "status": "controlled",
                "action": action,
                "repair_key": repair_key,
                "repair_status": expected,
                "generation": int(manifest.get("generation") or 0),
                "checkpoint_sha256": manifest.get("checkpoint_sha256"),
                "candidate_sha256":
                    (persisted or {}).get("candidate_sha256"),
            }
        finally:
            with contextlib.suppress(Exception):
                agent.close()
    finally:
        lease.release()


def verify_candidate(config: Config) -> dict:
    paths = Paths(config.state)
    if paths.stop.exists():
        raise StopFlagged("own STOP flag present")
    if not paths.candidate_checkpoint.is_file() or \
            not paths.candidate_manifest.is_file():
        raise StateCorrupt("candidate checkpoint/manifest missing")
    candidate_bytes = paths.candidate_checkpoint.read_bytes()
    candidate_manifest = json.loads(
        paths.candidate_manifest.read_text(encoding="utf-8"))
    if _sha_bytes(candidate_bytes) != str(
            candidate_manifest.get("candidate_sha256") or ""):
        raise VerificationFailed("candidate checkpoint hash mismatch")
    if str(candidate_manifest.get("repair_status") or "") != "adopted":
        raise VerificationFailed("candidate policy is not adopted")
    proof = _verify_candidate_preapply(
        config, paths, candidate_bytes, candidate_manifest)
    return {"schema": "ocelot.causal_v3_verify_candidate.v1",
            "status": "verified", **proof}


def apply_to_worker(config: Config, *, repair_key: str,
                    reason: str) -> dict:
    return causal_worker.apply(
        sys.modules[__name__], config, repair_key=repair_key, reason=reason,
        label="causal_v3_repair_apply", adopted_rows=cv.adopted_rows,
        verify=_verify_candidate_preapply)


def rollback_worker(config: Config, *, reason: str) -> dict:
    return causal_worker.rollback(
        sys.modules[__name__], config, reason=reason,
        label="causal_v3_worker_rollback", keep_receipt=False)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=args.state,
        worker_state=args.worker_state,
        curiosity_state=args.curiosity_state,
        experiments_state=args.experiments_state,
        source_root=args.source_root,
        validation_manifest=args.validation_manifest,
        session_manifest=args.session_manifest,
        once=bool(getattr(args, "once", False)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
    )


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--experiments-state", default=DEFAULT_EXPERIMENTS_STATE)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--validation-manifest",
                        default=DEFAULT_VALIDATION_MANIFEST)
    parser.add_argument("--session-manifest",
                        default=DEFAULT_SESSION_MANIFEST)
    parser.add_argument("--max-snapshots", type=int, default=8)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Additive v3 autonomous causal investigator")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "run", "control", "apply-worker", "rollback-worker",
                 "rollback", "status", "verify-candidate"):
        p = sub.add_parser(name)
        _add_common(p)
        if name == "run":
            p.add_argument("--once", action="store_true")
        if name == "control":
            p.add_argument("--action", required=True,
                           choices=["withdraw", "restore"])
            p.add_argument("--repair-key", default=REPAIR_KEY)
            p.add_argument("--reason", default="")
        if name == "apply-worker":
            p.add_argument("--repair-key", default=REPAIR_KEY)
            p.add_argument("--reason", default="")
        if name == "rollback-worker":
            p.add_argument("--reason", default="")
        if name == "rollback":
            p.add_argument("--to-generation", type=int, required=True)
            p.add_argument("--reason", default="")
        if name == "status":
            p.add_argument("--verify-load", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            paths = Paths(args.state)
            paths.ensure()
            lease = WriterLease(paths)
            lease.acquire()
            try:
                if paths.stop.exists():
                    raise StopFlagged("STOP flag present")
                config = _config_from_args(args)
                manifest, agent = _load_or_init(paths, config)
                try:
                    print(json.dumps({
                        "status": "initialized",
                        "state_dir": str(paths.root),
                        "generation": manifest["generation"],
                        "checkpoint_sha256": manifest["checkpoint_sha256"],
                        "graph": manifest["graph"],
                    }, sort_keys=True))
                finally:
                    agent.close()
                return EXIT_OK
            finally:
                lease.release()
        if args.command == "run":
            code, summary = run_cycle(_config_from_args(args))
            print(json.dumps(summary, sort_keys=True))
            return code
        if args.command == "status":
            paths = Paths(args.state)
            result = status_state(paths, verify_load=bool(args.verify_load))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        if args.command == "control":
            result = apply_control(
                _config_from_args(args), action=args.action,
                repair_key=args.repair_key, reason=args.reason)
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "verify-candidate":
            result = verify_candidate(_config_from_args(args))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "apply-worker":
            result = apply_to_worker(
                _config_from_args(args), repair_key=args.repair_key,
                reason=args.reason)
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback-worker":
            result = rollback_worker(
                _config_from_args(args), reason=args.reason)
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback":
            result = rollback_state(
                _config_from_args(args), to_generation=args.to_generation,
                reason=args.reason)
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
    except StopFlagged as exc:
        print(json.dumps({"status": "stopped_by_flag", "error": str(exc)},
                         sort_keys=True))
        return EXIT_STOP
    except LeaseHeld as exc:
        print(json.dumps({"status": "lease_held", "error": str(exc)},
                         sort_keys=True))
        return EXIT_LEASE_HELD
    except LimitExceeded as exc:
        print(json.dumps({"status": "limit_exceeded", "error": str(exc)},
                         sort_keys=True))
        return EXIT_LIMIT
    except VerificationFailed as exc:
        print(json.dumps({"status": "verification_failed",
                          "error": str(exc)}, sort_keys=True))
        return EXIT_VERIFY
    except StaleBase as exc:
        print(json.dumps({"status": "stale_base", "error": str(exc)},
                         sort_keys=True))
        return EXIT_STALE_BASE
    except RollbackFailed as exc:
        print(json.dumps({"status": "rollback_failed", "error": str(exc)},
                         sort_keys=True))
        return EXIT_ROLLBACK
    except StateCorrupt as exc:
        print(json.dumps({"status": "corrupt_state", "error": str(exc)},
                         sort_keys=True))
        return EXIT_CORRUPT
    except CausalError as exc:
        print(json.dumps({"status": "error", "error": str(exc)},
                         sort_keys=True))
        return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
