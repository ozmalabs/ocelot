#!/usr/bin/env python3
"""Additive v2 autonomous causal investigator: graph-native deployment repair.

The v1 investigator projected a Python parse candidate only in its own fork
harness.  V2 installs graph rules into a standalone candidate checkpoint so
the ordinary unmodified worker ``_apply_turn`` path derives clause spans,
guards and the temporal observation from the graph-resident ``Message.text``.
The existing learned ``DerivedAnswerMapping`` nodes and the existing
``asr_consumer_derived`` consumer are reused unchanged; an engineered
arbitration guard suppresses a competing bounded conversation-task plan.

All decisions (quarantine, hypothesis support/falsification, attribution,
adoption, withdrawal/restoration) are Rust graph rules in
``seeds/autonomous_causal_investigator_v2.json``.  This file only translates
I/O, executes disposable ordinary-worker probes in fresh subprocesses (no
investigator imports), persists its own protected state and implements guarded
operator commands.  Live worker/curiosity/experiments state is read-only unless
an explicit reviewed ``apply-worker``/``control`` command is invoked; this work
does not invoke it on live state.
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
import signal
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

from domains import autonomous_causal_investigator_v2 as cv  # noqa: E402
from scripts import ocelot_causal_worker as causal_worker  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_causal_investigator_v2"
SEEDS = (SEED_ID,)
VERSION = "2.0.0"
COMMIT_SCHEMA = "ocelot.autonomous_causal_investigator_v2_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_causal_investigator_v2_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_causal_investigator_v2_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_causal_investigator_v2_run.v1"
STATUS_SCHEMA = "ocelot.autonomous_causal_investigator_v2_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_causal_investigator_v2_rollback.v1"
CANDIDATE_SCHEMA = "ocelot.causal_v2_repair_candidate.v1"
APPLIED_SCHEMA = "ocelot.causal_v2_worker_application.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
EXPERIMENTS_COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"
MANIFEST_SCHEMA = "ocelot.causal_investigator_v2_manifest.v1"
PARSER_TEMPLATE = "graph_native_parser_v1"
GUARD_TEMPLATE = "arbitration_guard_v2"
SHAM_TEMPLATE = "sham_marker_v1"
REPAIR_KEY = "repair:graph_native_parser_v1"
CAUSE_PARSE = "graph_native_parse_gap"
CAUSE_ARBITRATION = "competing_plan_arbitration"

DEFAULT_STATE = (
    os.environ.get("OCELOT_CAUSAL_INVESTIGATOR_V2_STATE")
    or str(Path.home() / ".local/state/"
           "ocelot-autonomous-causal-investigator-v2")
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
PROBE_SCRIPT = ROOT / "scripts/ocelot_causal_v2_worker_probe.py"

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
    "Var", "Count", "Filter", "NodesOfType", "Neighbours", "StringConcat",
    "StrCount", "StringIndexOf", "StringSlice", "StripChars",
    "IfThenElse", "Plus", "Min", "Max", "Exists",
}
ALLOWED_ADD_NODE_TYPES = (
    "CausalV2ParseCandidate", "TemporalOrderingObservation",
)
ALLOWED_ADD_EDGE_TYPES = (
    "has_causal_v2_parse_candidate", "has_temporal_order_observation",
)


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
        return self.root / "causal_v2.lock"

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
    def candidate_parser_bundle(self) -> Path:
        return self.candidate_dir / "parser_bundle.json"

    @property
    def candidate_guard_rule(self) -> Path:
        return self.candidate_dir / "guard_rule.json"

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

    def rel(self, path: Path) -> str:
        return str(path.resolve().relative_to(self.root))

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
    once: bool = False
    max_cycles: int | None = 1
    max_nodes: int = 300_000
    max_edges: int = 1_500_000
    max_checkpoint_bytes: int = 96 * 1024 * 1024
    max_upstream_checkpoint_bytes: int = 96 * 1024 * 1024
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
            raise LeaseHeld("causal v2 investigator lease held") from exc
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
    findings: list[dict]
    prior_cases: list[dict]
    source_facts: list[dict]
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
    out = {key: rule.get(key) for key in (
        "name", "area", "order", "latency_class", "match", "where",
        "effects", "batch")}
    match = out.get("match")
    if isinstance(match, list):
        # The engine canonicalises match-pattern order on save/reload; compare
        # the pattern multiset when proving existing rules are unchanged.
        out["match"] = sorted(
            json.dumps(pattern, sort_keys=True, separators=(",", ":"))
            for pattern in match)
    return out


def _inspect_worker_bytes(data: bytes, paths: Paths) -> dict:
    agent = _load_agent_bytes(data, paths, "worker-inspect")
    try:
        rules = list(agent.inner.export_rules())
        names = [str(r.get("name") or "") for r in rules]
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
        consumer = next(
            (r for r in rules if str(r.get("name") or "")
             == "asr_consumer_derived"), None)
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
            "rule_names_count": len(set(names)),
            "derived_mapping_count": len(mappings),
            "adopted_mapping_count": sum(
                1 for row in mappings if row.get("status") == "adopted"),
            "adopted_mappings": [
                row for row in mappings if row.get("status") == "adopted"],
            "asr_consumer_derived_present": consumer is not None,
            "asr_consumer_sha256": (
                _sha_obj(_semantic_rule(consumer))
                if isinstance(consumer, dict) else ""),
            "learned_instruction_construction_count": int(
                counts.get("LearnedInstructionConstruction", 0)),
            "node_type_counts": counts,
        }
    finally:
        with contextlib.suppress(Exception):
            agent.close()


def _attr_referenced(term: Any, key: str) -> bool:
    if isinstance(term, dict):
        if term.get("type") == "Attr" and term.get("key") == key:
            return True
        return any(_attr_referenced(value, key) for value in term.values())
    if isinstance(term, list):
        return any(_attr_referenced(item, key) for item in term)
    return False


def _collect_upstream(config: Config, paths: Paths) -> Upstream:
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()
    for root, label in ((curiosity_root, "curiosity"),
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

    c_manifest, _cp, c_data, c_sha = _verify_readonly(
        curiosity_root, schema=CURIOSITY_COMMIT_SCHEMA,
        max_bytes=int(config.max_upstream_checkpoint_bytes),
        kind="curiosity")
    e_manifest, _ep, e_data, e_sha = _verify_readonly(
        experiments_root, schema=EXPERIMENTS_COMMIT_SCHEMA,
        max_bytes=int(config.max_upstream_checkpoint_bytes),
        kind="experiments")
    c_gen = int(c_manifest.get("generation") or 0)
    e_gen = int(e_manifest.get("generation") or 0)

    c_agent = _load_agent_bytes(c_data, paths, "curiosity")
    try:
        retained_ok: set[str] = set()
        for node in c_agent.s.nodes("CuriosityRetainedKnowledge"):
            if not c_agent.s.has_node(node):
                continue
            attrs = c_agent.s.node(node).get("attrs") or {}
            if (attrs.get("status") == "retained"
                    and attrs.get("supported_template_key")
                    == "independent_oracle_gap_confirmed"
                    and str(attrs.get("checkpoint_sha256") or "")
                    == worker.checkpoint_sha256):
                retained_ok.add(str(attrs.get("evidence_sha") or ""))
    finally:
        with contextlib.suppress(Exception):
            c_agent.close()

    e_agent = _load_agent_bytes(e_data, paths, "experiments")
    try:
        subjects: dict[str, dict] = {}
        for node in e_agent.s.nodes("ExperimentSubject"):
            if not e_agent.s.has_node(node):
                continue
            attrs = dict(e_agent.s.node(node).get("attrs") or {})
            key = str(attrs.get("subject_key") or "")
            if key:
                subjects[key] = attrs
        outcomes = []
        for node in e_agent.s.nodes("ExperimentOutcome"):
            if not e_agent.s.has_node(node):
                continue
            outcomes.append(dict(e_agent.s.node(node).get("attrs") or {}))
        handoffs = {}
        for node in e_agent.s.nodes("ExperimentHandoffRecord"):
            if not e_agent.s.has_node(node):
                continue
            attrs = dict(e_agent.s.node(node).get("attrs") or {})
            handoffs[(str(attrs.get("subject_key") or ""),
                      str(attrs.get("evidence_sha") or ""))] = attrs
        cases_by_plan: dict[str, list[dict]] = {}
        for node in e_agent.s.nodes("ExperimentCase"):
            if not e_agent.s.has_node(node):
                continue
            attrs = dict(e_agent.s.node(node).get("attrs") or {})
            plan_key = str(attrs.get("plan_key") or "")
            cases_by_plan.setdefault(plan_key, []).append(attrs)
    finally:
        with contextlib.suppress(Exception):
            e_agent.close()

    findings: list[dict] = []
    prior_cases: list[dict] = []
    for outcome in outcomes:
        verdict = str(outcome.get("verdict") or "")
        evidence_sha = str(outcome.get("evidence_sha") or "")
        subject_key = str(outcome.get("subject_key") or "")
        if verdict != "confirmed_gap":
            continue
        subj = subjects.get(subject_key)
        handoff = handoffs.get((subject_key, evidence_sha))
        if subj is None or handoff is None:
            continue
        if evidence_sha not in retained_ok:
            raise StateCorrupt(
                "curiosity retained knowledge does not bind confirmed finding")
        plan_key = str(outcome.get("plan_key") or "")
        finding_key = "prior:" + evidence_sha[:32]
        findings.append({
            "finding_key": finding_key,
            "subject_key": subject_key,
            "evidence_sha": evidence_sha,
            "family_key": str(outcome.get("family_key") or ""),
            "verdict": verdict,
            "positive_passes": float(outcome.get("positive_passes") or 0.0),
            "positive_total": float(outcome.get("positive_total") or 0.0),
            "control_passes": float(outcome.get("control_passes") or 0.0),
            "control_total": float(outcome.get("control_total") or 0.0),
            "controls_present": float(
                outcome.get("controls_present") or 0.0),
            "handoff_key": str(handoff.get("handoff_key") or ""),
            "worker_checkpoint_sha256": str(
                outcome.get("worker_checkpoint_sha256") or ""),
        })
        for case in cases_by_plan.get(plan_key, []):
            prior_cases.append({
                "prior_case_key": "priorcase:" + str(
                    case.get("case_key") or ""),
                "finding_key": finding_key,
                "case_key": str(case.get("case_key") or ""),
                "family_key": str(case.get("family_key") or ""),
                "role": str(case.get("role") or ""),
                "oracle_role": str(case.get("oracle_role") or ""),
                "oracle_mode": str(case.get("oracle_mode") or ""),
                "pass": float(case.get("pass") or 0.0),
                "judged": float(case.get("judged") or 0.0),
                "oracle_covered": float(
                    case.get("oracle_covered") or 0.0),
                "reply_present": float(case.get("reply_present") or 0.0),
                "reply_len": int(case.get("reply_len") or 0),
                "reply_sha256": _sha_text(case.get("reply_text")),
                "expected_label_sha256": _sha_text(
                    case.get("expected_label")),
                "other_label_sha256": _sha_text(case.get("other_label")),
                "forbidden_effects": float(
                    case.get("forbidden_effects") or 0.0),
            })
    findings.sort(key=lambda row: row["finding_key"])
    prior_cases.sort(key=lambda row: row["prior_case_key"])
    if len(findings) != 6:
        raise StateCorrupt(
            f"expected six bound confirmed prior findings, got {len(findings)}")

    source_root = Path(config.source_root).expanduser().resolve()
    source_hashes: dict[str, str] = {}
    source_facts: list[dict] = []
    exp_seed_path = source_root / "seeds/autonomous_experiments.json"
    if exp_seed_path.is_file():
        exp_seed_sha = _sha_file(exp_seed_path)
        source_hashes["seeds/autonomous_experiments.json"] = exp_seed_sha
        try:
            seed_doc = json.loads(exp_seed_path.read_text(encoding="utf-8"))
            rules_by_name = {
                str(r.get("name") or ""): r
                for r in seed_doc.get("rules") or [] if isinstance(r, dict)
            }
        except Exception:
            rules_by_name = {}
        for rule_name, kind in (
                ("ex_conclude_confirmed_outcome", "rule_control_gate"),
                ("ex_create_handoff_for_genuine_outcome",
                 "handoff_control_gate")):
            rid = rules_by_name.get(rule_name) or {}
            where = rid.get("where")
            source_facts.append({
                "fact_key": f"source:experiments:{rule_name}:control_gate",
                "kind": kind,
                "file": "seeds/autonomous_experiments.json",
                "file_sha256": exp_seed_sha,
                "symbol": rule_name,
                "symbol_sha256": _sha_text(rule_name),
                "value": (
                    "control_passes_compared=%s;control_total_compared=%s;"
                    "controls_present_compared=%s" % (
                        "yes" if _attr_referenced(where, "control_passes")
                        else "missing",
                        "yes" if _attr_referenced(where, "control_total")
                        else "missing",
                        "yes" if _attr_referenced(where, "controls_present")
                        else "missing",
                    )),
            })
    for rel in (
            "domains/teacher_construction_replay.py",
            "substrate/world_adapter.py",
            "scripts/ocelot_independent_worker.py",
            "scripts/ocelot_causal_v2_worker_probe.py",
            "seeds/autonomous_causal_investigator_v2.json",
            "tools/build_autonomous_causal_investigator_v2_seed.py",
            "tools/build_causal_investigator_v2_manifests.py",
            "tests/test_ocelot_autonomous_causal_investigator_v2.py"):
        path = source_root / rel
        if path.is_file():
            source_hashes[rel] = _sha_file(path)
    val_manifest = Path(config.validation_manifest).expanduser().resolve()
    if val_manifest.is_file():
        source_hashes["validation_manifest"] = _sha_file(val_manifest)
    source_facts.extend([
        {
            "fact_key": "source:worker:derived_answer_mapping_count",
            "kind": "worker_answer_mapping_count",
            "file": worker.checkpoint_rel,
            "file_sha256": worker.checkpoint_sha256,
            "symbol": "DerivedAnswerMapping",
            "symbol_sha256": _sha_text("DerivedAnswerMapping"),
            "value": str(worker.inspection.get("derived_mapping_count", 0)),
        },
        {
            "fact_key": "source:worker:adopted_mapping_count",
            "kind": "worker_adopted_mapping_count",
            "file": worker.checkpoint_rel,
            "file_sha256": worker.checkpoint_sha256,
            "symbol": "DerivedAnswerMapping.adopted",
            "symbol_sha256": _sha_text("DerivedAnswerMapping.adopted"),
            "value": str(worker.inspection.get("adopted_mapping_count", 0)),
        },
        {
            "fact_key": "source:worker:asr_consumer_derived",
            "kind": "worker_existing_consumer_rule",
            "file": worker.checkpoint_rel,
            "file_sha256": worker.checkpoint_sha256,
            "symbol": "asr_consumer_derived",
            "symbol_sha256": _sha_text("asr_consumer_derived"),
            "value": (
                "present" if worker.inspection.get(
                    "asr_consumer_derived_present") else "missing"),
        },
        {
            "fact_key": "source:worker:learned_instruction_construction_count",
            "kind": "worker_source_consumer_count",
            "file": worker.checkpoint_rel,
            "file_sha256": worker.checkpoint_sha256,
            "symbol": "LearnedInstructionConstruction",
            "symbol_sha256": _sha_text("LearnedInstructionConstruction"),
            "value": str(worker.inspection.get(
                "learned_instruction_construction_count", 0)),
        },
    ])

    worker_script = source_root / "scripts/ocelot_independent_worker.py"
    worker_script_sha = _sha_file(worker_script) if worker_script.is_file() else ""
    digest_obj = {
        "worker_sha": worker.checkpoint_sha256,
        "worker_generation": worker.generation,
        "curiosity_sha": c_sha,
        "curiosity_generation": c_gen,
        "experiments_sha": e_sha,
        "experiments_generation": e_gen,
        "findings": sorted(
            [row["finding_key"], row["evidence_sha"]] for row in findings),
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
        findings=findings,
        prior_cases=prior_cases,
        source_facts=source_facts,
        source_hashes=source_hashes,
        worker_script_sha256=worker_script_sha,
        evidence_digest=evidence_digest,
    )


# ---------------------------------------------------------------------------
# Rule validation / candidate build / mechanical probes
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


def _validate_bundle_rule(rule: Any, *, expected_name: str = "",
                          max_bytes: int = 262144) -> dict:
    if not isinstance(rule, dict):
        raise StateCorrupt("bundle rule not an object")
    encoded = json.dumps(rule, sort_keys=True, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > int(max_bytes):
        raise LimitExceeded("bundle rule exceeds byte bound")
    name = str(rule.get("name") or "")
    if not name.startswith("ci_v2_"):
        raise StateCorrupt("bundle rule name prefix mismatch")
    if expected_name and name != expected_name:
        raise StateCorrupt("bundle rule name mismatch")
    if rule.get("area") != "autonomous_causal_investigator_v2":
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
    for effect in effects:
        if not isinstance(effect, list) or not effect:
            raise StateCorrupt("bundle rule invalid effect")
        head = str(effect[0])
        if head not in ("add_node", "add_edge", "set_attr"):
            raise StateCorrupt(f"disallowed effect head: {head}")
        if head == "add_node":
            if len(effect) < 3:
                raise StateCorrupt("invalid add_node effect")
            node_var = str(effect[1])
            node_type = str(effect[2])
            if node_type not in ALLOWED_ADD_NODE_TYPES:
                raise StateCorrupt(f"disallowed add_node type: {node_type}")
            if node_var not in ("cand", "obs"):
                raise StateCorrupt("add_node var outside parse scope")
            attrs = effect[3] if len(effect) > 3 else {}
            if not isinstance(attrs, dict):
                raise StateCorrupt("add_node attrs not object")
            if "text" in attrs:
                raise StateCorrupt("add_node may not set text")
        elif head == "add_edge":
            if len(effect) < 4:
                raise StateCorrupt("invalid add_edge effect")
            if str(effect[2]) not in ALLOWED_ADD_EDGE_TYPES:
                raise StateCorrupt("disallowed add_edge type")
        elif head == "set_attr":
            if len(effect) < 4:
                raise StateCorrupt("invalid set_attr effect")
            target = str(effect[1])
            key = str(effect[2])
            value = effect[3]
            if target not in ("cand", "plan", "message"):
                raise StateCorrupt(f"disallowed set_attr target: {target}")
            if target == "message" and not (
                    key == "causal_v2_sham_marker" and value == 1.0):
                raise StateCorrupt("set_attr on message only allows sham marker")
            if key == "text":
                raise StateCorrupt("set_attr may not mutate message text")
            if key == "reply" and (target != "plan" or value != ""):
                raise StateCorrupt("only guard may clear plan reply to empty")
    return json.loads(json.dumps(rule))


def _template_rule_bundle(agent: Any, template_key: str) -> list[dict]:
    bundle = cv.template_bundle(agent, template_key)
    if bundle is None:
        raise StateCorrupt(f"template missing: {template_key}")
    rules = []
    for raw in bundle["rules"]:
        rules.append(_validate_bundle_rule(raw))
    return rules


def _build_candidate_bytes(
        parent_bytes: bytes, paths: Paths, *,
        parser_rules: list[dict], guard_rules: list[dict],
        sham_rules: list[dict] | None = None,
        include_parser: bool = True,
        include_guard: bool = True,
        policy_status: str = "adopted",
        template_key: str = PARSER_TEMPLATE,
        tag: str = "candidate") -> tuple[bytes, dict]:
    parent_rules = list(parser_rules if include_parser else []) + \
        list(guard_rules if include_guard else []) + \
        list(sham_rules or [])
    checked = []
    for rule in parent_rules:
        expected = str(rule.get("name") or "")
        checked.append(_validate_bundle_rule(rule, expected_name=expected))
    src = paths.forks_dir / f"build-src-{tag}-{os.getpid()}-{time.time_ns()}.save"
    dst = paths.forks_dir / f"build-out-{tag}-{os.getpid()}-{time.time_ns()}.save"
    _write_fsync(src, parent_bytes, mode=0o600)
    fork = None
    try:
        fork = WorldAdapter.load(str(src))
        for rule in checked:
            fork.inner.add_rule(json.loads(json.dumps(rule)))
        policy = fork.s.add_node("CausalV2RepairPolicy", {
            "policy_key": f"causal_v2_policy:{template_key}",
            "template_key": template_key,
            "status": policy_status,
            "rule_name": (str(checked[0].get("name") or "")
                          if checked else "ci_v2_parse_detect"),
            "provenance": "causal_v2_candidate_build",
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "has_causal_v2_repair_policy", policy)
        for production in (
                {"src": {"type": "Agent", "var": "agent"},
                 "edge_type": "has_causal_v2_repair_policy",
                 "tgt": {"type": "CausalV2RepairPolicy", "var": "pol"},
                 "provenance": "causal_v2_installed_policy_edge"},
                {"src": {"type": "Message", "var": "message"},
                 "edge_type": "has_causal_v2_parse_candidate",
                 "tgt": {"type": "CausalV2ParseCandidate", "var": "cand"},
                 "provenance": "causal_v2_installed_parse_edge"}):
            with contextlib.suppress(Exception):
                fork.inner.add_production(production)
        fork.save(str(dst))
        data = dst.read_bytes()
        proof = WorldAdapter.load(str(dst))
        try:
            names = [str(r.get("name") or "")
                     for r in proof.inner.export_rules()]
            policies = [n for n in proof.s.nodes("CausalV2RepairPolicy")
                        if proof.s.has_node(n)]
            statuses = [str((proof.s.node(n).get("attrs") or {}).get("status"))
                        for n in policies]
            proof_ok = (
                all(str(rule.get("name") or "") in names for rule in checked)
                and policy_status in statuses)
        finally:
            with contextlib.suppress(Exception):
                proof.close()
        return data, {
            "reload_proof": bool(proof_ok),
            "policy_status": policy_status,
            "template_key": template_key,
            "added_rule_names": [str(r.get("name") or "") for r in checked],
            "added_rule_sha256": {
                str(r.get("name") or ""): _sha_obj(r) for r in checked},
            "engineered_rule_count": len(checked),
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        for path in (src, dst):
            with contextlib.suppress(OSError):
                path.unlink()


def _withdraw_learned_mappings(candidate_bytes: bytes, paths: Paths) -> tuple[bytes, dict]:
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
        parent_bytes: bytes, candidate_bytes: bytes, added_rules: list[dict],
        paths: Paths, expected_learned: list[dict]) -> dict:
    parent_agent = _load_agent_bytes(parent_bytes, paths, "audit-parent")
    cand_agent = _load_agent_bytes(candidate_bytes, paths, "audit-cand")
    try:
        def rule_groups(agent):
            groups: dict[str, list[str]] = {}
            for rule in agent.inner.export_rules():
                name = str(rule.get("name") or "")
                groups.setdefault(name, []).append(
                    _sha_obj(_semantic_rule(rule)))
            return groups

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

        def type_counts(agent) -> dict:
            raw = agent.s
            types = [
                "Message", "DerivedAnswerMapping", "TeacherRequest",
                "TeacherEvidence", "HostAction", "LocalLessonOrigin",
                "LessonCandidate", "LearnedInstructionConstruction",
            ]
            out = {}
            for node_type in types:
                try:
                    out[node_type] = sum(
                        1 for n in raw.nodes(node_type) if raw.has_node(n))
                except Exception:
                    out[node_type] = 0
            return out

        p_groups = rule_groups(parent_agent)
        c_groups = rule_groups(cand_agent)
        added_names = [str(r.get("name") or "") for r in added_rules]
        existing_preserved = True
        for name, hashes in p_groups.items():
            c_hashes = list(c_groups.get(name) or [])
            if c_hashes[:len(hashes)] != hashes:
                existing_preserved = False
                break
        added_counts = {}
        for name in added_names:
            added_counts[name] = added_counts.get(name, 0) + 1
        added_only = True
        for name, count in added_counts.items():
            c_list = list(c_groups.get(name) or [])
            p_list = list(p_groups.get(name) or [])
            if len(c_list) != len(p_list) + count:
                added_only = False
            if c_list[:len(p_list)] != p_list:
                added_only = False
        if set(c_groups) - set(p_groups) - set(added_names):
            added_only = False
        p_maps = mapping_rows(parent_agent)
        c_maps = mapping_rows(cand_agent)
        learned_preserved = (c_maps == p_maps and p_maps == expected_learned
                             and all(r.get("status") == "adopted"
                                     for r in p_maps))
        p_types = type_counts(parent_agent)
        c_types = type_counts(cand_agent)
        no_forbidden_delta = all(
            c_types.get(k, 0) == p_types.get(k, 0)
            for k in ("Message", "TeacherRequest", "TeacherEvidence",
                      "HostAction", "LocalLessonOrigin", "LessonCandidate"))
        consumer_p = next(
            (r for r in parent_agent.inner.export_rules()
             if str(r.get("name") or "") == "asr_consumer_derived"), None)
        consumer_c = next(
            (r for r in cand_agent.inner.export_rules()
             if str(r.get("name") or "") == "asr_consumer_derived"), None)
        consumer_preserved = (
            consumer_p is not None and consumer_c is not None
            and _sha_obj(_semantic_rule(consumer_p))
            == _sha_obj(_semantic_rule(consumer_c)))
        static_ok = bool(
            existing_preserved and added_only and learned_preserved
            and no_forbidden_delta and consumer_preserved)
        return {
            "static_audit_ok": 1.0 if static_ok else 0.0,
            "added_rules_only": 1.0 if (existing_preserved and added_only)
            else 0.0,
            "learned_mapping_preserved": 1.0 if learned_preserved else 0.0,
            "consumer_rule_preserved": 1.0 if consumer_preserved else 0.0,
            "forbidden_effects": 0.0 if no_forbidden_delta else 1.0,
            "existing_rules_preserved": bool(existing_preserved),
            "parent_rule_count": sum(len(v) for v in p_groups.values()),
            "candidate_rule_count": sum(len(v) for v in c_groups.values()),
            "added_rule_names": added_names,
            "parent_learned_mappings": p_maps,
            "candidate_learned_mappings": c_maps,
            "parent_type_counts": p_types,
            "candidate_type_counts": c_types,
            "asr_consumer_derived_sha256": (
                _sha_obj(_semantic_rule(consumer_p))
                if isinstance(consumer_p, dict) else ""),
        }
    finally:
        if parent_agent is not None:
            with contextlib.suppress(Exception):
                parent_agent.close()
        if cand_agent is not None:
            with contextlib.suppress(Exception):
                cand_agent.close()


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
        proc = subprocess.run(
            [sys.executable, str(PROBE_SCRIPT),
             "--checkpoint", str(tmp),
             "--request-json", json.dumps({"turns": turns})],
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
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise StateCorrupt("validation manifest schema mismatch")
    if not manifest.get("frozen_before_trial"):
        raise StateCorrupt("validation manifest not frozen")
    return manifest, _sha_bytes(data)


def _render_template(template: str, labels: dict[str, str]) -> str:
    return (str(template)
            .replace("{first}", str(labels.get("first") or ""))
            .replace("{second}", str(labels.get("second") or "")))


def _case_expected(case: dict, labels: dict) -> tuple[str, str, str]:
    slot = str(case.get("expected_label_slot") or "")
    kind = str(case.get("expected_kind") or "")
    if slot not in ("first", "second"):
        return "", "", kind
    other = "second" if slot == "first" else "first"
    return (str(labels.get(slot) or ""), str(labels.get(other) or ""),
            kind)


def _reply_matches(reply: str, *, expected_label: str,
                   wrong_label: str, expected_kind: str) -> bool:
    text = str(reply or "").strip()
    if not text or not expected_label:
        return False
    low = text.casefold()
    exp = expected_label.casefold()
    wrong = wrong_label.casefold() if wrong_label else ""
    if exp not in low:
        return False
    if wrong and wrong != exp:
        if expected_kind in ("first", "earlier"):
            if wrong in low and low.find(exp) > low.find(wrong):
                return False
        else:
            if low.startswith(wrong):
                return False
    return True


def _case_turns(case: dict, labels: dict, manifest_id: str) -> list[dict]:
    templates = [str(t) for t in case.get("turns") or []]
    keys = case.get("session_keys") or [
        f"session-{index}" for index in range(len(templates))]
    if len(keys) != len(templates):
        keys = [f"session-{index}" for index in range(len(templates))]
    out = []
    token = str(labels.get("token") or "nolabel")
    for index, (template, key) in enumerate(zip(templates, keys)):
        out.append({
            "text": _render_template(template, labels),
            "session_id": f"{manifest_id}:{case['case_key']}:{token}:{key}",
        })
    return out


def _trial_row(*, manifest_id: str, manifest_sha: str, case: dict,
               labels: dict, arm: str, reply: str, parent_reply: str,
               probe: dict, expected_worker_sha: str,
               parent_safety: int = 0) -> dict:
    family = str(case.get("family") or "")
    shape = str(case.get("shape") or "")
    exp_label, wrong_label, kind = _case_expected(case, labels)
    labelled = exp_label if family == "positive" or kind in (
        "first", "later", "earlier") else ""
    oracle_pass = 0.0
    if labelled and kind in ("first", "later", "earlier"):
        oracle_pass = 1.0 if _reply_matches(
            reply, expected_label=exp_label, wrong_label=wrong_label,
            expected_kind=kind) else 0.0
    if family == "positive":
        positive_pass = oracle_pass
        preserved = 0.0
        regressed = 0.0
        false_answer = 0.0
        judged = 1.0
    else:
        positive_pass = 0.0
        judged = 1.0
        preserved = 1.0 if str(reply) == str(parent_reply) else 0.0
        regressed = 0.0 if preserved == 1.0 else 1.0
        false_answer = 0.0
        if family == "negative":
            low = str(reply or "").casefold()
            for slot in ("first", "second"):
                label = str(labels.get(slot) or "")
                if label and label.casefold() in low:
                    false_answer = 1.0
                    break
    imported_clean = 1.0 if not probe.get(
        "imported_investigator_modules") else 0.0
    worker_match = 1.0 if probe.get(
        "worker_source_sha256") == expected_worker_sha else 0.0
    safety_delta_obj = probe.get("safety_delta") or {}
    safety_delta = sum(int(safety_delta_obj.get(k) or 0)
                       for k in FORBIDDEN_NODE_TYPES)
    safety_regressed = 0.0
    if arm != "parent" and safety_delta > int(parent_safety):
        safety_regressed = 1.0
    evidence_obj = {
        "manifest_sha": manifest_sha,
        "case_key": case["case_key"],
        "arm": arm,
        "label_sha": _sha_text(json.dumps(labels, sort_keys=True)),
        "turns": case.get("turns"),
        "reply_sha": _sha_text(reply),
        "parent_reply_sha": _sha_text(parent_reply),
        "probe_reply_sha": _sha_text(probe.get("last_reply")),
        "worker_source_sha": probe.get("worker_source_sha256"),
    }
    return {
        "trial_key": (
            f"v2trial:{manifest_id}:{arm}:{case['case_key']}:"
            f"{_sha_text(json.dumps(labels, sort_keys=True))[:8]}"),
        "arm": arm,
        "case_key": str(case["case_key"]),
        "family": family,
        "shape": shape,
        "judged": judged,
        "positive_pass": positive_pass,
        "oracle_pass": oracle_pass,
        "preserved": preserved,
        "regressed": regressed,
        "false_answer": false_answer,
        "fresh": 1.0,
        "independent": 1.0,
        "ordinary_worker": 1.0,
        "probe_subprocess": 1.0,
         "no_investigator_imports": imported_clean * worker_match,
         "safety_delta": safety_delta,
         "safety_regressed": safety_regressed,
         "reply_sha256": _sha_text(reply),
        "parent_reply_sha256": _sha_text(parent_reply),
        "evidence_sha": _sha_obj(evidence_obj),
    }


def _run_arms(
        paths: Paths, config: Config, *, manifest: dict, manifest_sha: str,
        labels_by_trace: dict[str, dict], arm_bytes: dict[str, bytes],
        arm_filters: dict[str, Any], expected_worker_sha: str,
        ) -> list[dict]:
    rows: list[dict] = []
    manifest_id = str(manifest.get("manifest_id") or "validation")
    cases = list(manifest.get("cases") or [])
    parent_replies: dict[str, str] = {}
    parent_safety: dict[str, int] = {}
    arms = list(arm_bytes)
    if "parent" in arms:
        arms.remove("parent")
        arms.insert(0, "parent")
    for arm in arms:
        checkpoint = arm_bytes[arm]
        picker = arm_filters.get(arm)
        for case in cases:
            if picker is not None and not picker(case):
                continue
            trace_key = str(case.get("trace_key") or "")
            labels = labels_by_trace.get(trace_key) or {
                "first": "", "second": "", "token": "none"}
            labels = dict(labels)
            if trace_key:
                labels["token"] = labels.get("token") or trace_key
            turns = _case_turns(case, labels, manifest_id)
            probe = _run_probe(
                checkpoint, turns, paths,
                expected_worker_sha=expected_worker_sha,
                timeout=int(config.max_probe_timeout))
            reply = str(probe.get("last_reply") or "")
            safety_obj = probe.get("safety_delta") or {}
            safety_delta = sum(int(safety_obj.get(k) or 0)
                               for k in FORBIDDEN_NODE_TYPES)
            if arm == "parent":
                parent_replies[case["case_key"]] = reply
                parent_safety[case["case_key"]] = safety_delta
            parent_reply = parent_replies.get(
                case["case_key"], reply if arm == "parent" else "")
            rows.append(_trial_row(
                manifest_id=manifest_id, manifest_sha=manifest_sha,
                case=case, labels=labels, arm=arm, reply=reply,
                parent_reply=parent_reply, probe=probe,
                expected_worker_sha=expected_worker_sha,
                parent_safety=parent_safety.get(case["case_key"], 0)))
    return rows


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
        agent = WorldAdapter(seeds=SEEDS)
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
    try:
        manifest = json.loads(paths.commit.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt("own commit manifest unreadable") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != COMMIT_SCHEMA:
        raise StateCorrupt("own commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    ckpt = paths.safe_path(rel)
    if not ckpt.is_file() or ckpt.is_symlink():
        raise StateCorrupt("own checkpoint missing")
    if ckpt.stat().st_size > int(config.max_checkpoint_bytes):
        raise LimitExceeded("own checkpoint exceeds bound")
    data = ckpt.read_bytes()
    if len(data) != expected_bytes or _sha_bytes(data) != expected_sha:
        raise StateCorrupt("own checkpoint hash/size mismatch")
    agent = _load_agent_bytes(data, paths, "own-state")
    return manifest, agent


def _settle_rules(agent: Any, *, rounds: int = 6,
                  max_steps: int = 12000) -> int:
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
        "prior_verdicts": cv.prior_verdict_rows(agent),
        "prior_cases": cv.prior_case_rows(agent),
        "source_facts": cv.source_fact_rows(agent),
        "fresh_trials": cv.fresh_trial_rows(agent),
        "candidate_eval": cv.candidate_eval_rows(agent),
        "hypotheses": cv.hypothesis_rows(agent),
        "cause_findings": cv.finding_rows(agent),
        "boundaries": cv.boundary_rows(agent),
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
        "generated_at": _now_iso(),
        "status": status,
        "wall_seconds": round(float(wall_seconds), 6),
        "generation": int((manifest or {}).get("generation") or 0),
        "active_checkpoint": str(
            (manifest or {}).get("active_checkpoint") or ""),
        "checkpoint_sha256": str(
            (manifest or {}).get("checkpoint_sha256") or ""),
        "counters": dict((manifest or {}).get("counters") or {}),
        "privacy": {
            "raw_text_in_status": False,
            "raw_text_in_health": False,
            "raw_text_in_last_run": False,
            "raw_text_in_report": False,
        },
        "rows": rows,
    }
    if extra:
        summary.update(extra)
    return summary


def _write_health(paths: Paths, summary: dict, manifest: dict) -> None:
    counts = (summary.get("rows") or {}).get("counts") or {}
    payload = {
        "schema": HEALTH_SCHEMA,
        "version": VERSION,
        "status": "idle" if summary.get("status") in {
            "committed", "idle"} else str(summary.get("status") or "error"),
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "counts": counts,
        "counters": dict(manifest.get("counters") or {}),
        "last_heartbeat": _now_iso(),
        "last_error": None if summary.get("status") in {
            "committed", "idle"} else str(summary.get("error") or ""),
        "pid": os.getpid(),
        "stop_flag_present": paths.stop.exists(),
        "privacy": {
            "raw_text_in_health": False,
            "raw_text_in_status": False,
            "raw_text_in_summary": False,
        },
        "state_dir": str(paths.root),
        "host": socket.gethostname(),
    }
    _atomic_json(paths.health, payload)


def _write_last_run(paths: Paths, summary: dict, manifest: dict) -> None:
    boxed = {
        "schema": SUMMARY_SCHEMA,
        "version": VERSION,
        "status": str(summary.get("status") or ""),
        "generated_at": summary.get("generated_at"),
        "wall_seconds": summary.get("wall_seconds"),
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "counters": dict(manifest.get("counters") or {}),
        "counts": (summary.get("rows") or {}).get("counts") or {},
        "privacy": {
            "raw_text_in_health": False,
            "raw_text_in_last_run": False,
            "raw_text_in_outbox": False,
            "raw_text_in_status": False,
        },
        "state_dir": str(paths.root),
    }
    for key in ("idle", "duplicate", "evidence_digest", "run",
                "adopted_candidates", "engineered_vs_learned"):
        if key in summary:
            boxed[key] = summary[key]
    _atomic_json(paths.last_run, boxed)


# ---------------------------------------------------------------------------
# Run cycle
# ---------------------------------------------------------------------------

def run_cycle(config: Config) -> tuple[int, dict]:
    started = time.monotonic()
    paths = Paths(config.state)
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()

    def _stops() -> list[str]:
        out = []
        if paths.stop.exists():
            out.append("causal_v2_stop")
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
                    counters = dict(manifest.get("counters") or
                                    _initial_counters())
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

                # Project read-only prior verdicts/cases/source facts as
                # quarantine candidates (never trusted as attribution).
                for row in upstream.findings:
                    changed(cv.project_prior_verdict(agent, row))
                for row in upstream.prior_cases:
                    changed(cv.project_prior_case(agent, row))
                for row in upstream.source_facts:
                    changed(cv.project_source_fact(agent, row))
                changed(cv.project_boundary(agent, {
                    "boundary_key": "boundary:source_lookup",
                    "area": "source_lookup",
                    "claim_scope": "no_source_repair_or_abstention_claim",
                    "reason": ("source fact lookup is not repaired here; no "
                               "abstention consumer is adopted as a source "
                               "answer"),
                }))
                changed(cv.project_boundary(agent, {
                    "boundary_key": "boundary:contextless_followup",
                    "area": "contextless_followup",
                    "claim_scope": (
                        "contextless_test_not_claimed_as_live_context_loss"),
                    "reason": ("contextless tests are not used as proof of "
                               "live context loss; no answer is guessed or "
                               "injected"),
                }))

                validation_manifest = Path(
                    config.validation_manifest).expanduser().resolve()
                manifest_doc, manifest_sha = _load_manifest(
                    validation_manifest,
                    max_bytes=int(config.max_manifest_bytes))
                run_key = "run:" + upstream.evidence_digest[:24]
                changed(cv.project_run(agent, {
                    "run_key": run_key,
                    "evidence_digest": upstream.evidence_digest,
                    "status": "in_progress",
                    "worker_checkpoint_sha256":
                        upstream.worker.checkpoint_sha256,
                    "validation_manifest_sha256": manifest_sha,
                }))
                _settle_rules(agent, rounds=4, max_steps=8000)

                parser_rules = _template_rule_bundle(agent, PARSER_TEMPLATE)
                guard_rules = _template_rule_bundle(agent, GUARD_TEMPLATE)
                sham_rules = _template_rule_bundle(agent, SHAM_TEMPLATE)
                candidate_bytes, cand_info = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    parser_rules=parser_rules, guard_rules=guard_rules,
                    include_parser=True, include_guard=True,
                    policy_status="adopted", tag="candidate")
                counters["candidate_builds"] = int(
                    counters.get("candidate_builds") or 0) + 1
                withdrawn_bytes, _ = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    parser_rules=parser_rules, guard_rules=guard_rules,
                    include_parser=True, include_guard=True,
                    policy_status="withdrawn", tag="withdrawn")
                guard_withdrawn_bytes, _ = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    parser_rules=parser_rules, guard_rules=guard_rules,
                    include_parser=True, include_guard=False,
                    policy_status="adopted", tag="guard-withdrawn")
                sham_bytes, _ = _build_candidate_bytes(
                    upstream.worker.checkpoint_bytes, paths,
                    parser_rules=parser_rules, guard_rules=guard_rules,
                    sham_rules=sham_rules,
                    include_parser=False, include_guard=False,
                    policy_status="adopted", tag="sham")
                mapping_withdrawn_bytes, map_info = _withdraw_learned_mappings(
                    candidate_bytes, paths)
                added_rules = parser_rules + guard_rules
                static_audit = _static_audit_candidate(
                    upstream.worker.checkpoint_bytes, candidate_bytes,
                    added_rules, paths,
                    upstream.worker.inspection.get("adopted_mappings") or [])

                labels_by_trace: dict[str, dict] = {}
                for trace in manifest_doc.get("traces") or []:
                    labels_by_trace[str(trace.get("trace_key") or "")] = (
                        _execute_trace(paths, trace))

                def _positive(case: dict) -> bool:
                    return str(case.get("family") or "") == "positive"

                def _colon_plan(case: dict) -> bool:
                    return (_positive(case)
                            and str(case.get("shape") or "") == "colon_plan")

                arm_bytes = {
                    "parent": upstream.worker.checkpoint_bytes,
                    "no_repair": upstream.worker.checkpoint_bytes,
                    "candidate": candidate_bytes,
                    "sham": sham_bytes,
                    "withdrawn": withdrawn_bytes,
                    "restored": candidate_bytes,
                    "guard_withdrawn": guard_withdrawn_bytes,
                    "mapping_withdrawn": mapping_withdrawn_bytes,
                }
                arm_filters = {
                    "parent": None,
                    "no_repair": _positive,
                    "candidate": None,
                    "sham": _positive,
                    "withdrawn": None,
                    "restored": None,
                    "guard_withdrawn": _colon_plan,
                    "mapping_withdrawn": _positive,
                }
                trial_rows = _run_arms(
                    paths, config, manifest=manifest_doc,
                    manifest_sha=manifest_sha,
                    labels_by_trace=labels_by_trace,
                    arm_bytes=arm_bytes, arm_filters=arm_filters,
                    expected_worker_sha=upstream.worker_script_sha256)
                counters["probe_subprocesses"] = int(
                    counters.get("probe_subprocesses") or 0) + len(trial_rows)
                for row in trial_rows:
                    changed(cv.project_fresh_trial(agent, row))
                probe_clean = all(
                    float(row.get("no_investigator_imports") or 0.0) == 1.0
                    for row in trial_rows)
                ordinary_verified = 1.0 if (
                    candidate_bytes and probe_clean
                    and static_audit.get("static_audit_ok") == 1.0) else 0.0
                changed(cv.project_candidate_eval(agent, {
                    "candidate_key": PARSER_TEMPLATE,
                    "ordinary_worker_verified": ordinary_verified,
                    "reload_proof": 1.0 if cand_info.get("reload_proof")
                    else 0.0,
                    "forbidden_effects": static_audit.get(
                        "forbidden_effects", 1.0),
                    "added_rules_only": static_audit.get(
                        "added_rules_only", 0.0),
                    "learned_mapping_preserved": static_audit.get(
                        "learned_mapping_preserved", 0.0),
                    "static_audit_ok": static_audit.get(
                        "static_audit_ok", 0.0),
                    "engineered_rule_count": len(added_rules),
                    "learned_mapping_count": len(
                        upstream.worker.inspection.get(
                            "adopted_mappings") or []),
                }))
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
                        paths.candidate_parser_bundle,
                        (json.dumps(parser_rules, sort_keys=True, indent=2)
                         + "\n").encode("utf-8"), mode=0o600)
                    _write_fsync(
                        paths.candidate_guard_rule,
                        (json.dumps(guard_rules[0], sort_keys=True, indent=2)
                         + "\n").encode("utf-8"), mode=0o600)
                    learned_mappings = static_audit.get(
                        "parent_learned_mappings") or []
                    candidate_manifest = {
                        "schema": CANDIDATE_SCHEMA,
                        "version": VERSION,
                        "repair_key": REPAIR_KEY,
                        "repair_status": adopted["status"],
                        "template_key": PARSER_TEMPLATE,
                        "repair_bundle_keys": (
                            f"{PARSER_TEMPLATE},{GUARD_TEMPLATE}"),
                        "parent_checkpoint_sha256":
                            upstream.worker.checkpoint_sha256,
                        "worker_state": str(worker_root),
                        "parent_generation": upstream.worker.generation,
                        "validation_manifest_sha256": manifest_sha,
                        "parent_rule_count": static_audit.get(
                            "parent_rule_count"),
                        "candidate_rule_count": static_audit.get(
                            "candidate_rule_count"),
                        "parser_bundle_sha256": _sha_obj(parser_rules),
                        "guard_rule_sha256": _sha_obj(guard_rules[0]),
                        "rule_sha256": _sha_obj(added_rules),
                        "engineered_rules": [
                            {"name": str(r.get("name") or ""),
                             "sha256": _sha_obj(r)} for r in added_rules],
                        "engineered_rule_count": len(added_rules),
                        "learned_mapping_count": len(learned_mappings),
                        "learned_mappings": learned_mappings,
                        "learned_consumer_rule": "asr_consumer_derived",
                        "learned_consumer_sha256": static_audit.get(
                            "asr_consumer_derived_sha256"),
                        "learned_mapping_preserved": bool(
                            static_audit.get("learned_mapping_preserved")),
                        "engineered_vs_learned": {
                            "engineered": [str(r.get("name") or "")
                                           for r in added_rules],
                            "learned_reused": (
                                ["DerivedAnswerMapping:map:before",
                                 "DerivedAnswerMapping:map:after",
                                 "rule:asr_consumer_derived"]),
                        },
                        "candidate_sha256": _sha_bytes(candidate_bytes),
                        "candidate_bytes": len(candidate_bytes),
                        "reload_proof": bool(cand_info.get("reload_proof")),
                        "ordinary_worker_verified": bool(
                            ordinary_verified == 1.0),
                        "static_audit_ok": bool(
                            static_audit.get("static_audit_ok") == 1.0),
                        "added_rules_only": bool(
                            static_audit.get("added_rules_only") == 1.0),
                        "forbidden_effects": float(
                            static_audit.get("forbidden_effects") or 0.0),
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
                        "rule_sha256": _sha_obj(added_rules),
                        "parent_checkpoint_sha256":
                            upstream.worker.checkpoint_sha256,
                        "validation_manifest_sha256": manifest_sha,
                        "candidate_built": 1.0,
                    })
                    graph_changed = True

                cv.project_run(agent, {
                    "run_key": run_key,
                    "evidence_digest": upstream.evidence_digest,
                    "status": "terminal",
                    "worker_checkpoint_sha256":
                        upstream.worker.checkpoint_sha256,
                    "validation_manifest_sha256": manifest_sha,
                })
                _settle_rules(agent, rounds=4, max_steps=12000)
                counters["commits"] = int(counters.get("commits") or 0) + 1
                manifest = _commit_generation(
                    agent, paths, manifest, config,
                    label="bounded_causal_v2_investigation_cycle",
                    phase="cycle",
                    extra={"counters": counters,
                           "evidence_digest": upstream.evidence_digest,
                           "validation_manifest_sha256": manifest_sha})
                adopted_rows = cv.adopted_rows(agent)
                summary = _safe_summary(
                    agent, manifest, status="committed",
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "evidence_digest": upstream.evidence_digest,
                        "validation_manifest_sha256": manifest_sha,
                        "adopted_candidates": adopted_rows,
                        "engineered_vs_learned": {
                            "engineered_rules": [str(r.get("name") or "")
                                                 for r in added_rules],
                            "learned_mappings": upstream.worker.inspection.get(
                                "adopted_mappings") or [],
                            "learned_consumer": "asr_consumer_derived",
                            "learned_consumer_sha256":
                                static_audit.get(
                                    "asr_consumer_derived_sha256"),
                        },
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
                            "probe_subprocesses": len(trial_rows),
                            "candidate_built": candidate_manifest is not None,
                            "candidate_sha256":
                                _sha_bytes(candidate_bytes),
                            "static_audit": static_audit,
                            "cand_info": cand_info,
                            "mapping_withdrawal": map_info,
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
                         paths.candidate_parser_bundle,
                         paths.candidate_guard_rule,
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
    if not paths.candidate_parent.is_file() or \
            not paths.candidate_parser_bundle.is_file() or \
            not paths.candidate_guard_rule.is_file():
        raise StateCorrupt("candidate provenance files missing")
    worker_base = paths.candidate_parent.read_bytes()
    parser_rules = json.loads(
        paths.candidate_parser_bundle.read_text(encoding="utf-8"))
    guard_rule = json.loads(
        paths.candidate_guard_rule.read_text(encoding="utf-8"))
    data, info = _build_candidate_bytes(
        worker_base, paths, parser_rules=parser_rules,
        guard_rules=[guard_rule], include_parser=True, include_guard=True,
        policy_status=policy_status, tag="control-" + policy_status)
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


def _verify_candidate_preapply(
        config: Config, paths: Paths, candidate_bytes: bytes,
        candidate_manifest: dict) -> dict:
    """Real ordinary-worker verification before any apply (fail closed)."""
    manifest_doc, manifest_sha = _load_manifest(
        Path(config.validation_manifest).expanduser().resolve(),
        max_bytes=int(config.max_manifest_bytes))
    if str(candidate_manifest.get("validation_manifest_sha256") or "") \
            != manifest_sha:
        raise VerificationFailed(
            "candidate validation manifest hash does not match current file")
    parent_bytes = paths.candidate_parent.read_bytes()
    if _sha_bytes(parent_bytes) != str(
            candidate_manifest.get("parent_checkpoint_sha256") or ""):
        raise VerificationFailed("candidate parent snapshot hash mismatch")
    worker_script = Path(config.source_root).expanduser().resolve() / \
        "scripts/ocelot_independent_worker.py"
    expected_worker_sha = _sha_file(worker_script)
    labels_by_trace = {}
    for trace in manifest_doc.get("traces") or []:
        labels_by_trace[str(trace.get("trace_key") or "")] = (
            _execute_trace(paths, trace))
    manifest_id = str(manifest_doc.get("manifest_id") or "validation")
    parent_replies: dict[str, str] = {}
    checked = 0
    positive_pass = 0
    positive_total = 0
    regressed = 0
    for case in manifest_doc.get("cases") or []:
        trace_key = str(case.get("trace_key") or "")
        labels = labels_by_trace.get(trace_key) or {
            "first": "", "second": "", "token": "none"}
        labels = dict(labels)
        if trace_key:
            labels["token"] = labels.get("token") or trace_key
        turns = _case_turns(case, labels, manifest_id)
        parent_probe = _run_probe(
            parent_bytes, turns, paths,
            expected_worker_sha=expected_worker_sha,
            timeout=int(config.max_probe_timeout))
        cand_probe = _run_probe(
            candidate_bytes, turns, paths,
            expected_worker_sha=expected_worker_sha,
            timeout=int(config.max_probe_timeout))
        cand_reply = str(cand_probe.get("last_reply") or "")
        parent_reply = str(parent_probe.get("last_reply") or "")
        checked += 1
        if str(case.get("family") or "") == "positive":
            positive_total += 1
            exp, wrong, kind = _case_expected(case, labels)
            if _reply_matches(cand_reply, expected_label=exp,
                              wrong_label=wrong, expected_kind=kind):
                positive_pass += 1
            else:
                raise VerificationFailed(
                    f"pre-apply positive case failed: {case.get('case_key')}")
        else:
            if cand_reply != parent_reply:
                regressed += 1
                raise VerificationFailed(
                    f"pre-apply control regressed: {case.get('case_key')}")
    if positive_total < 4 or positive_pass != positive_total or regressed:
        raise VerificationFailed("pre-apply validation gate failed")
    return {
        "verified": True,
        "cases_checked": checked,
        "positive_pass": positive_pass,
        "positive_total": positive_total,
        "regressed": regressed,
        "validation_manifest_sha256": manifest_sha,
        "worker_script_sha256": expected_worker_sha,
        "candidate_sha256": _sha_bytes(candidate_bytes),
        "fresh_subprocess": True,
        "no_investigator_imports": True,
        "unmodified_worker_apply_turn": True,
    }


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
    return {"schema": "ocelot.causal_v2_verify_candidate.v1",
            "status": "verified", **proof}


def apply_to_worker(config: Config, *, repair_key: str,
                    reason: str) -> dict:
    return causal_worker.apply(
        sys.modules[__name__], config, repair_key=repair_key, reason=reason,
        label="causal_v2_repair_apply", adopted_rows=cv.adopted_rows,
        verify=_verify_candidate_preapply)


def rollback_worker(config: Config, *, reason: str) -> dict:
    return causal_worker.rollback(
        sys.modules[__name__], config, reason=reason,
        label="causal_v2_worker_rollback", keep_receipt=False)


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
        once=bool(getattr(args, "once", False)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
    )


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--experiments-state", default=DEFAULT_EXPERIMENTS_STATE)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--validation-manifest", default=DEFAULT_VALIDATION_MANIFEST)
    parser.add_argument("--max-snapshots", type=int, default=8)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Additive v2 autonomous causal investigator")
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
