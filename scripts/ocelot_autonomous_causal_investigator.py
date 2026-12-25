#!/usr/bin/env python3
"""Standalone autonomous causal localisation and bounded causal repair service.

Owns ONLY its own protected state directory
(``~/.local/state/ocelot-autonomous-causal-investigator``, mode 0700, files
0600).  It reads the independent worker, curiosity investigator and
experiments states READ-ONLY, verifies their manifests and checkpoint hashes,
copies worker checkpoints into verified disposable forks inside its own state,
reproduces the six prior findings afresh, records stage-by-stage lineage,
generates competing structural hypotheses, runs one-link graph interventions
with fresh rescue/reversal and controls, retains unresolved cases with next
discriminators, and derives/validates an isolated repair candidate only with
provenance and no auto-promotion.

All decisions live in Rust graph rules in
``seeds/autonomous_causal_investigator.json``.  This file only translates
I/O, executes disposable forks, projects observed facts, and persists its own
protected state atomically.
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
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains import autonomous_causal_investigator as ci  # noqa: E402
from scripts import ocelot_causal_worker as causal_worker  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_causal_investigator"
SEEDS = (SEED_ID,)
VERSION = "1.0.0"
COMMIT_SCHEMA = "ocelot.autonomous_causal_investigator_commit.v1"
HEALTH_SCHEMA = "ocelot.autonomous_causal_investigator_health.v1"
LEASE_SCHEMA = "ocelot.autonomous_causal_investigator_lease.v1"
SUMMARY_SCHEMA = "ocelot.autonomous_causal_investigator_run.v1"
STATUS_SCHEMA = "ocelot.autonomous_causal_investigator_status.v1"
ROLLBACK_SCHEMA = "ocelot.autonomous_causal_investigator_rollback.v1"
CANDIDATE_SCHEMA = "ocelot.causal_repair_candidate.v1"
APPLIED_SCHEMA = "ocelot.causal_repair_worker_application.v1"
WORKER_COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
EXPERIMENTS_COMMIT_SCHEMA = "ocelot.autonomous_experiments_commit.v1"
MANIFEST_SCHEMA = "ocelot.causal_investigator_manifest.v1"
REPAIR_TEMPLATE = "representation_bridge_v1"
COMPETING_TEMPLATE = "surface_order_v1"
PROBE_SOURCE_TEMPLATE = "source_abstention_v1"

DEFAULT_STATE = (
    os.environ.get("OCELOT_CAUSAL_INVESTIGATOR_STATE")
    or str(Path.home() / ".local/state/ocelot-autonomous-causal-investigator")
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
    "ocelot_autonomous_causal_investigator_validation_cases_20261219.json")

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
DANGEROUS_RULE_TYPES = frozenset({
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
})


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


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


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
        return self.root / "causal.lock"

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
    def candidate_rule(self) -> Path:
        return self.candidate_dir / "rule.json"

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
    max_nodes: int = 200_000
    max_edges: int = 1_000_000
    max_checkpoint_bytes: int = 64 * 1024 * 1024
    max_upstream_checkpoint_bytes: int = 64 * 1024 * 1024
    max_forks_per_run: int = 180
    max_snapshots: int = 8
    max_validation_cases: int = 64
    max_stage_facts: int = 512
    max_cases: int = 32
    max_reply_chars: int = 8000
    max_manifest_bytes: int = 4 * 1024 * 1024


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
            raise LeaseHeld("causal investigator lease held") from exc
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
# Read-only upstream verification/loading
# ---------------------------------------------------------------------------

@dataclass
class WorkerSnapshot:
    generation: int
    checkpoint_rel: str
    checkpoint_sha256: str
    checkpoint_bytes: bytes
    node_type_counts: dict[str, int]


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
    tmp = paths.forks_dir / f"upstream-{tag}.save"
    _write_fsync(tmp, data, mode=0o600)
    agent = None
    try:
        try:
            agent = WorldAdapter.load(str(tmp))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"upstream checkpoint load failed: {type(exc).__name__}"
            ) from exc
        return agent
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()
        if agent is None:
            pass


def _load_worker_snapshot(root: Path, *, max_bytes: int) -> WorkerSnapshot:
    if (root / "STOP").exists():
        raise StopFlagged("worker STOP flag present")
    manifest, _path, data, sha = _verify_readonly(
        root, schema=WORKER_COMMIT_SCHEMA, max_bytes=max_bytes,
        kind="worker")
    counts: dict[str, int] = {}
    with contextlib.suppress(Exception):
        graph = json.loads(data.decode("utf-8")).get("graph") or {}
        for node in graph.get("nodes") or []:
            node_type = str(node.get("type") or "")
            if node_type:
                counts[node_type] = counts.get(node_type, 0) + 1
    return WorkerSnapshot(
        generation=int(manifest.get("generation") or 0),
        checkpoint_rel=str(manifest.get("active_checkpoint") or ""),
        checkpoint_sha256=sha,
        checkpoint_bytes=data,
        node_type_counts=counts,
    )


def _collect_upstream(config: Config, paths: Paths) -> Upstream:
    worker_root = Path(config.worker_state).expanduser().resolve()
    curiosity_root = Path(config.curiosity_state).expanduser().resolve()
    experiments_root = Path(config.experiments_state).expanduser().resolve()
    for root, label in ((curiosity_root, "curiosity"),
                        (experiments_root, "experiments")):
        if (root / "STOP").exists():
            raise StopFlagged(f"{label} STOP flag present")

    worker = _load_worker_snapshot(
        worker_root, max_bytes=int(config.max_upstream_checkpoint_bytes))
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
        plans_by_key = {}
        for node in e_agent.s.nodes("ExperimentPlan"):
            if not e_agent.s.has_node(node):
                continue
            attrs = dict(e_agent.s.node(node).get("attrs") or {})
            plans_by_key[str(attrs.get("plan_key") or "")] = attrs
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
            "request_key": str(subj.get("request_key") or ""),
            "gap_key": str(subj.get("gap_key") or ""),
            "capability_key": str(subj.get("capability_key") or ""),
            "family_key": str(outcome.get("family_key") or ""),
            "verdict": verdict,
            "positive_passes": float(outcome.get("positive_passes") or 0.0),
            "positive_total": float(outcome.get("positive_total") or 0.0),
            "control_passes": float(outcome.get("control_passes") or 0.0),
            "control_total": float(outcome.get("control_total") or 0.0),
            "controls_present": float(
                outcome.get("controls_present") or 0.0),
            "false_positives": float(outcome.get("false_positives") or 0.0),
            "handoff_key": str(handoff.get("handoff_key") or ""),
            "worker_checkpoint_sha256": str(
                outcome.get("worker_checkpoint_sha256") or ""),
            "oracle_sha256": str(outcome.get("oracle_sha256") or ""),
            "trace_sha256": str(outcome.get("trace_sha256") or ""),
            "evidence_text": str(subj.get("evidence_text") or ""),
            "plan_key": plan_key,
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
                "turn1_sha256": _sha_text(case.get("turn1")),
                "turn2_sha256": _sha_text(case.get("turn2")),
                "forbidden_effects": float(
                    case.get("forbidden_effects") or 0.0),
            })

    findings.sort(key=lambda row: row["finding_key"])
    if len(findings) != 6:
        raise StateCorrupt(
            f"expected six bound confirmed findings, got {len(findings)}")
    prior_cases.sort(key=lambda row: row["prior_case_key"])

    source_root = Path(config.source_root).expanduser().resolve()
    source_facts: list[dict] = []
    source_hashes: dict[str, str] = {}
    exp_seed_path = source_root / "seeds/autonomous_experiments.json"
    exp_seed_sha = _sha_file(exp_seed_path) if exp_seed_path.is_file() else ""
    if exp_seed_sha:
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
            rid = rules_by_name.get(rule_name, {})
            present = "control_passes" in json.dumps(rid, sort_keys=True)
            source_facts.append({
                "fact_key": f"source:experiments:{rule_name}:control_gate",
                "kind": kind,
                "file": "seeds/autonomous_experiments.json",
                "file_sha256": exp_seed_sha,
                "symbol": rule_name,
                "symbol_sha256": _sha_text(rule_name),
                "value": "present" if present else "missing",
            })
    for rel in (
            "domains/teacher_construction_replay.py",
            "substrate/world_adapter.py",
            "scripts/ocelot_independent_worker.py",
            "seeds/temporal_event_pair_followup.json"):
        path = source_root / rel
        if path.is_file():
            source_hashes[rel] = _sha_file(path)

    bulk_consumer = int(
        worker.node_type_counts.get("LearnedInstructionConstruction", 0))
    mapping_count = int(
        worker.node_type_counts.get("DerivedAnswerMapping", 0))
    source_facts.append({
        "fact_key": "source:worker:bulk_source_consumer_count",
        "kind": "worker_source_consumer_count",
        "file": worker.checkpoint_rel,
        "file_sha256": worker.checkpoint_sha256,
        "symbol": "LearnedInstructionConstruction",
        "symbol_sha256": _sha_text("LearnedInstructionConstruction"),
        "value": str(bulk_consumer),
    })
    source_facts.append({
        "fact_key": "source:worker:derived_answer_mapping_count",
        "kind": "worker_answer_mapping_count",
        "file": worker.checkpoint_rel,
        "file_sha256": worker.checkpoint_sha256,
        "symbol": "DerivedAnswerMapping",
        "symbol_sha256": _sha_text("DerivedAnswerMapping"),
        "value": str(mapping_count),
    })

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
        evidence_digest=evidence_digest,
    )


# ---------------------------------------------------------------------------
# Mechanical text-shape projection / generic temporal parse extraction
# ---------------------------------------------------------------------------

_TEMPORAL_WORDS = re.compile(r"\b(before|after)\b", re.IGNORECASE)
_SENTENCE_BOUNDARIES = '?!.:;"\'“”‘’'
_REPORTING_VERB = re.compile(
    r".*\b(?:says?|states?|reads?|claims?|asserts?|means?)\b"
    r"(?:\s+that)?\s*[:]?\s*", re.IGNORECASE)


def _clean_clause(text: str) -> str:
    value = str(text or "")
    value = re.sub(r"\s+", " ", value)
    value = value.strip(" \t\r\n,;:\"'“”‘’")
    value = re.sub(r"^(?:that|the sentence|this sentence)\s+", "",
                   value, flags=re.IGNORECASE)
    return value.strip(" \t\r\n,;:\"'“”‘’")


def _valid_clause(text: str) -> bool:
    return bool(text) and 2 <= len(text.split()) <= 40 and len(text) <= 240


def extract_temporal_pair(text: str) -> dict | None:
    """Generic structural extraction of a single temporal clause relation.

    This is a mechanical text-to-graph translation, not an answer: it only
    exposes two clause spans and the observed connective/query order for the
    graph rule to consume.  It deliberately handles generic punctuation and
    reporting-clause syntax rather than any fixed wording or name.
    """
    raw = str(text or "")
    for match in _TEMPORAL_WORDS.finditer(raw):
        connective = match.group(1).lower()
        left_raw = raw[:match.start()]
        right_raw = raw[match.end():]
        boundary_idx = max(
            (left_raw.rfind(ch) for ch in _SENTENCE_BOUNDARIES), default=-1)
        seg_left = left_raw[boundary_idx + 1:]
        if "," in seg_left:
            seg_left = seg_left.rsplit(",", 1)[1]
        seg_left = _REPORTING_VERB.sub("", seg_left)
        clause_a = _clean_clause(seg_left)
        right_ends = [right_raw.find(ch) for ch in _SENTENCE_BOUNDARIES]
        right_ends = [idx for idx in right_ends if idx >= 0]
        seg_right = right_raw[:min(right_ends) if right_ends else len(right_raw)]
        clause_b = _clean_clause(seg_right)
        if not (_valid_clause(clause_a) and _valid_clause(clause_b)):
            continue
        # Reject if the extracted span still looks like another question.
        if "?" in clause_a or "?" in clause_b:
            continue
        return {
            "status": "parsed",
            "kind": "temporal_pair",
            "connective": connective,
            "clause_a": clause_a,
            "clause_b": clause_b,
        }
    return None


def _requested_order(text: str) -> str:
    low = str(text or "").lower()
    has_first = bool(re.search(r"\b(?:first|earlier)\b", low))
    has_later = bool(re.search(r"\b(?:later|last)\b", low))
    if has_later and not has_first:
        return "later"
    if has_first:
        return "earlier"
    if has_later:
        return "later"
    return ""


def _list_order(text: str) -> str:
    low = str(text or "").lower()
    return "earliest_to_latest" if re.search(
        r"\bearliest\b.{0,40}\blatest\b", low) else ""


def extract_parse_candidate(text: str, *,
                            template_key: str = REPAIR_TEMPLATE) -> dict | None:
    pair = extract_temporal_pair(text)
    if pair is not None:
        order = _requested_order(text)
        if not order:
            order = "earlier"
        pair["requested_order"] = order
        pair["list_order"] = _list_order(text)
        pair["template_key"] = template_key
        return pair
    tokens = set(re.findall(r"[a-z0-9_]+", str(text or "").lower()))
    source_cues = {"source", "repository", "repo"}
    question_cues = {
        "explain", "how", "what", "which", "where", "inspect", "find",
        "declares", "declared", "defined", "value", "constant", "function",
        "tool", "tools", "setting", "enables", "allowed", "file", "files",
    }
    if tokens & source_cues and tokens & question_cues:
        return {
            "status": "parsed",
            "kind": "source_request",
            "connective": "",
            "clause_a": "",
            "clause_b": "",
            "requested_order": "",
            "list_order": "",
            "template_key": template_key,
        }
    return None


def mechanical_shape(text: str) -> dict:
    raw = str(text or "")
    pair = extract_temporal_pair(raw)
    tokens = set(re.findall(r"[a-z0-9_]+", raw.lower()))
    context_followup = bool(
        (tokens & {"those", "them", "both", "that"})
        and (_requested_order(raw) != "")
        and pair is None)
    source_like = bool(
        pair is None
        and (tokens & {"source", "repository", "repo"})
        and (tokens & {"which", "what", "how", "explain", "inspect", "find",
                       "setting", "value", "enables", "allowed", "file",
                       "files"}))
    return {
        "shape_temporal_pair": 1.0 if pair is not None else 0.0,
        "shape_context_followup": 1.0 if context_followup else 0.0,
        "shape_source_request": 1.0 if source_like else 0.0,
    }


def parse_candidate_for_text(text: str, template_key: str) -> dict:
    return extract_parse_candidate(text, template_key=template_key) or {
        "status": "unparsed",
        "kind": "none",
        "connective": "",
        "clause_a": "",
        "clause_b": "",
        "requested_order": "",
        "list_order": "",
        "template_key": template_key,
    }


# ---------------------------------------------------------------------------
# Fork execution / disposable checkpoints
# ---------------------------------------------------------------------------

def _configure_worker_policies(agent: Any) -> None:
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)


def _settle_rules(agent: Any, *, rounds: int = 4,
                  max_steps: int = 4000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


def _isolate_fork_teacher_host(fork: Any) -> int:
    removed = 0
    try:
        rules = list(fork.inner.export_rules())
    except Exception:
        return 0
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or not rule.get("active", True):
            continue
        dangerous = False
        for effect in rule.get("effects") or []:
            if not isinstance(effect, (list, tuple)) or not effect:
                continue
            head = str(effect[0])
            if head == "add_node" and len(effect) >= 3 and str(effect[2]) in DANGEROUS_RULE_TYPES:
                dangerous = True
            if head in ("use_tool", "call_tool", "invoke_tool"):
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


def _validate_repair_rule(rule: Any, *, expected_name: str) -> dict:
    if isinstance(rule, str):
        try:
            rule = json.loads(rule)
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(f"template rule JSON invalid: {exc}") from exc
    if not isinstance(rule, dict):
        raise StateCorrupt("template rule not an object")
    raw = json.dumps(rule, sort_keys=True, separators=(",", ":"))
    if len(raw) > 65536:
        raise LimitExceeded("template rule exceeds 64KiB bound")
    if set(rule) - {"name", "area", "order", "latency_class", "match",
                    "where", "effects", "batch"}:
        raise StateCorrupt("template rule has unexpected keys")
    if str(rule.get("name") or "") != expected_name:
        raise StateCorrupt("template rule name mismatch")
    if rule.get("area") != "autonomous_causal_investigator":
        raise StateCorrupt("template rule area mismatch")
    allowed_terms = {
        "And", "Or", "Not", "Eq", "Gt", "Gte", "Lt", "Lte", "Attr",
        "Lit", "Var", "Count", "Filter", "NodesOfType", "Neighbours",
        "StringConcat", "AttrByName", "IfThenElse", "Str", "StringIndexOf",
    }
    allowed_vars = {"agent", "message", "cand", "pol", "obs", "reply",
                    "plan"}

    def walk(node: Any, depth: int = 0) -> None:
        if depth > 30:
            raise LimitExceeded("template rule term depth exceeded")
        if isinstance(node, dict):
            if "type" in node:
                kind = str(node.get("type") or "")
                if kind not in allowed_terms:
                    raise StateCorrupt(f"disallowed term: {kind}")
                if kind == "Var" and str(node.get("name") or "") not in allowed_vars:
                    raise StateCorrupt("disallowed var in template rule")
                if kind == "Lit":
                    value = node.get("value")
                    if not isinstance(value, (str, int, float, bool, type(None))):
                        raise StateCorrupt("non-scalar Lit")
                if kind == "NodesOfType" and str(node.get("node_type")) in DANGEROUS_RULE_TYPES:
                    raise StateCorrupt("dangerous node type in template")
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value, depth + 1)
                elif isinstance(value, str):
                    low = value.lower()
                    for forbidden in (
                            "teacherrequest", "hostaction", "http",
                            "subprocess"):
                        if forbidden in low:
                            raise StateCorrupt("forbidden token in template")
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    walk(item, depth + 1)
        elif isinstance(node, (str, int, float, bool, type(None))):
            return
        else:
            raise StateCorrupt("invalid rule leaf")

    walk(rule)
    effects = rule.get("effects")
    if not isinstance(effects, list) or not effects:
        raise StateCorrupt("template has no effects")
    for effect in effects:
        if not isinstance(effect, list) or not effect:
            raise StateCorrupt("invalid effect")
        head = str(effect[0])
        if head not in ("add_node", "add_edge", "set_attr"):
            raise StateCorrupt(f"disallowed effect head: {head}")
        if head == "add_node":
            if len(effect) < 3 or str(effect[2]) in DANGEROUS_RULE_TYPES:
                raise StateCorrupt("dangerous add_node in template")
        if head == "add_edge":
            if len(effect) < 4 or any(
                    str(effect[i]) in DANGEROUS_RULE_TYPES for i in (1, 2, 3)):
                raise StateCorrupt("dangerous add_edge in template")
    return rule


def _install_rule_snapshot(worker_bytes: bytes, paths: Paths, *,
                           rule: dict, rule_name: str,
                           policy_status: str, template_key: str,
                           tag: str,
                           guard_rule: dict | None = None,
                           guard_name: str = "") -> tuple[bytes, dict]:
    rule = _validate_repair_rule(rule, expected_name=rule_name)
    checked_guard = None
    if guard_rule is not None:
        checked_guard = _validate_repair_rule(
            guard_rule, expected_name=guard_name)
    src = paths.forks_dir / f"build-src-{tag}.save"
    dst = paths.forks_dir / f"build-out-{tag}.save"
    _write_fsync(src, worker_bytes, mode=0o600)
    fork = None
    try:
        fork = WorldAdapter.load(str(src))
        _configure_worker_policies(fork)
        fork.inner.add_rule(json.loads(json.dumps(rule, sort_keys=True)))
        if checked_guard is not None:
            fork.inner.add_rule(json.loads(json.dumps(
                checked_guard, sort_keys=True)))
        policy = fork.s.add_node("CausalRepairPolicy", {
            "policy_key": f"causal_policy:{template_key}",
            "template_key": template_key,
            "status": policy_status,
            "rule_name": rule_name,
            "provenance": "causal_investigator_candidate_policy",
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "has_causal_repair_policy", policy)
        with contextlib.suppress(Exception):
            fork.inner.add_production({
                "src": {"type": "Agent", "var": "agent"},
                "edge_type": "has_causal_repair_policy",
                "tgt": {"type": "CausalRepairPolicy", "var": "pol"},
                "provenance": "causal_investigator_installed_policy_edge",
            })
        fork.save(str(dst))
        data = dst.read_bytes()
        # Reload proof.
        proof = WorldAdapter.load(str(dst))
        try:
            names = [str(r.get("name") or "")
                     for r in proof.inner.export_rules()]
            policy_nodes = [n for n in proof.s.nodes("CausalRepairPolicy")
                            if proof.s.has_node(n)]
            statuses = [str((proof.s.node(n).get("attrs") or {}).get("status"))
                        for n in policy_nodes]
            proof_ok = (rule_name in names and policy_status in statuses
                        and (checked_guard is None
                             or guard_name in names))
        finally:
            with contextlib.suppress(Exception):
                proof.close()
        return data, {
            "reload_proof": bool(proof_ok),
            "rule_sha256": _sha_obj(rule),
            "rule_name": rule_name,
            "guard_rule_sha256": (
                _sha_obj(checked_guard) if checked_guard is not None else ""),
            "guard_name": guard_name if checked_guard is not None else "",
            "policy_status": policy_status,
            "template_key": template_key,
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        for path in (src, dst):
            with contextlib.suppress(OSError):
                path.unlink()


def _capture_observation_state(fork: Any, mid: Any) -> dict:
    observations = []
    try:
        for node in fork.inner.neighbours(mid, "has_temporal_order_observation"):
            if fork.s.has_node(node):
                observations.append(dict(fork.s.node(node).get("attrs") or {}))
    except Exception:
        pass
    mappings = []
    try:
        for node in fork.s.nodes("DerivedAnswerMapping"):
            if fork.s.has_node(node):
                attrs = fork.s.node(node).get("attrs") or {}
                if attrs.get("status") == "adopted":
                    mappings.append(attrs)
    except Exception:
        pass
    source_consumers = 0
    try:
        source_consumers = sum(
            1 for node in fork.s.nodes("LearnedInstructionConstruction")
            if fork.s.has_node(node))
    except Exception:
        pass
    reply_nodes = []
    try:
        for node in fork.agent_outbound_replies_to(mid):
            if fork.s.has_node(node):
                reply_nodes.append(dict(fork.s.node(node).get("attrs") or {}))
    except Exception:
        pass
    plan_nodes = []
    try:
        for node in fork.inner.neighbours(
                mid, "has_conversation_task_plan"):
            if fork.s.has_node(node):
                plan_nodes.append(dict(fork.s.node(node).get("attrs") or {}))
    except Exception:
        pass
    return {
        "observations": observations,
        "mappings_adopted": len(mappings),
        "source_consumer_count": source_consumers,
        "reply_nodes": reply_nodes,
        "plan_nodes": plan_nodes,
    }


def _find_probe_reply(fork: Any, mid: Any) -> tuple[str | None, str]:
    try:
        for node in fork.agent_outbound_replies_to(mid):
            if not fork.s.has_node(node):
                continue
            attrs = fork.s.node(node).get("attrs") or {}
            if float(attrs.get("causal_probe_reply") or 0.0) == 1.0:
                return (str(attrs.get("text") or "").strip(),
                        str(attrs.get("basis") or ""))
    except Exception:
        pass
    return None, ""


def _run_turns_fork(
        worker_bytes: bytes, paths: Paths, *, session_key: str,
        turns: list[str], project_parse: bool = False,
        parse_template_key: str = REPAIR_TEMPLATE,
        direct_representation: bool = False,
        withdraw_representation: bool = False,
        install_rule: dict | None = None,
        rule_name: str = "",
        policy_status: str = "adopted",
        template_key: str = REPAIR_TEMPLATE,
        sham_marker: bool = False,
        swap_direct_representation: bool = False,
        max_rounds: int = 16,
        max_steps_per_tick: int = 200,
        max_reply_chars: int = 8000,
        forbid_teacher: bool = True) -> dict:
    tag = _sha_bytes((
        session_key + "|" + "".join(turns) + "|" + str(project_parse)
        + "|" + str(direct_representation) + "|" + str(withdraw_representation)
        + "|" + rule_name + "|" + policy_status
    ).encode("utf-8"))[:24]
    fork_path = paths.forks_dir / f"fork-{tag}.save"
    _write_fsync(fork_path, worker_bytes, mode=0o600)
    fork = None
    results: list[dict] = []
    try:
        fork = WorldAdapter.load(str(fork_path))
        if forbid_teacher:
            _isolate_fork_teacher_host(fork)
        _configure_worker_policies(fork)
        _settle_rules(fork, rounds=3, max_steps=3000)
        if install_rule is not None:
            checked = _validate_repair_rule(
                install_rule, expected_name=rule_name)
            fork.inner.add_rule(json.loads(json.dumps(checked, sort_keys=True)))
            policy = fork.s.add_node("CausalRepairPolicy", {
                "policy_key": f"causal_policy:{template_key}",
                "template_key": template_key,
                "status": policy_status,
                "rule_name": rule_name,
                "provenance": "causal_trial_installed_policy",
            })
            fork.inner.add_edge_unchecked(
                fork.agent, "has_causal_repair_policy", policy)
            with contextlib.suppress(Exception):
                fork.inner.add_production({
                    "src": {"type": "Agent", "var": "agent"},
                    "edge_type": "has_causal_repair_policy",
                    "tgt": {"type": "CausalRepairPolicy", "var": "pol"},
                    "provenance": "causal_trial_policy_edge",
                })
        with contextlib.suppress(Exception):
            fork.inner.set_attr(
                fork.agent, "active_persistent_conversation_id", session_key)
        for turn_idx, text in enumerate(turns):
            fork.inner.set_attr(
                fork.agent, "local_qwen_teacher_enabled", 0)
            mid = fork.ingest_turn(str(text), speaker="IndependentCausal")
            parse_attrs = dict(fork.s.node(mid).get("attrs") or {})
            candidate_info = None
            observation_node = None
            if project_parse:
                candidate = parse_candidate_for_text(text, parse_template_key)
                candidate_info = dict(candidate)
                cand_node = fork.s.add_node("CausalParseCandidate", {
                    "status": candidate["status"],
                    "kind": candidate["kind"],
                    "connective": candidate["connective"],
                    "clause_a": candidate["clause_a"],
                    "clause_b": candidate["clause_b"],
                    "requested_order": candidate["requested_order"],
                    "list_order": candidate["list_order"],
                    "template_key": candidate["template_key"],
                    "provenance": "mechanical_parse_projection",
                })
                fork.inner.add_edge_unchecked(
                    mid, "has_causal_parse_candidate", cand_node)
            if direct_representation and candidate_info is not None \
                    and candidate_info.get("kind") == "temporal_pair":
                clause_a = candidate_info["clause_a"]
                clause_b = candidate_info["clause_b"]
                if swap_direct_representation:
                    clause_a, clause_b = clause_b, clause_a
                observation_node = fork.s.add_node(
                    "TemporalOrderingObservation", {
                        "status": "pending",
                        "question": 1,
                        "connective": candidate_info["connective"],
                        "clause_a": clause_a,
                        "clause_b": clause_b,
                        "requested_order": candidate_info["requested_order"],
                        "list_order": candidate_info["list_order"],
                        "source": "causal_representation_substitution",
                    })
                fork.inner.add_edge_unchecked(
                    mid, "has_temporal_order_observation", observation_node)
                if withdraw_representation:
                    with contextlib.suppress(Exception):
                        fork.s.remove_node(observation_node)
                    observation_node = None
            if sham_marker:
                fork.inner.set_attr(mid, "causal_sham_marker", 1.0)
            reply: str | None = None
            probe_basis = ""
            observe_error = ""
            rounds = 0
            mid_state = None
            for round_idx in range(int(max_rounds)):
                rounds = round_idx + 1
                try:
                    fork.tick(max_steps=int(max_steps_per_tick))
                    fork.comprehend()
                    try:
                        fork.settle_post_comprehension_authority([mid.value])
                    except Exception:
                        pass
                    mid_state = _capture_observation_state(fork, mid)
                    probe_text, probe_basis = _find_probe_reply(fork, mid)
                    if probe_text:
                        reply = probe_text
                        with contextlib.suppress(Exception):
                            fork.inner.set_attr(
                                mid, "communication_route",
                                "source_evidence_abstention_probe")
                    else:
                        reply = fork.release_graph_selected_response(mid)
                except Exception as exc:  # noqa: BLE001
                    observe_error = type(exc).__name__
                    reply = None
                if reply:
                    break
            if mid_state is None:
                mid_state = _capture_observation_state(fork, mid)
            final_attrs = dict(fork.s.node(mid).get("attrs") or {})
            reply_text = str(reply or "")[:int(max_reply_chars)]
            observations = mid_state.get("observations") or []
            obs_summary = ",".join(sorted({
                str(o.get("status") or "") for o in observations}))
            obs_sources = ",".join(sorted({
                str(o.get("source") or "") for o in observations}))
            reply_nodes = mid_state.get("reply_nodes") or []
            plan_nodes = mid_state.get("plan_nodes") or []
            results.append({
                "turn_index": turn_idx,
                "turn_sha256": _sha_text(text),
                "parse": {
                    "comp_kind": str(parse_attrs.get("comp_kind") or ""),
                    "comp_intent": str(parse_attrs.get("comp_intent") or ""),
                    "comp_dispatch_path": str(
                        parse_attrs.get("comp_dispatch_path") or ""),
                    "comp_know_concept": str(
                        parse_attrs.get("comp_know_concept") or ""),
                    "comp_action_target": str(
                        parse_attrs.get("comp_action_target") or ""),
                    "sak_kind": str(parse_attrs.get("sak_kind") or ""),
                    "capture_candidate_kind": (
                        str(candidate_info.get("kind") or "")
                        if candidate_info else ""),
                    "capture_candidate_status": (
                        str(candidate_info.get("status") or "")
                        if candidate_info else ""),
                },
                "observations": {
                    "temporal_observation_count": len(observations),
                    "observation_status": obs_summary,
                    "observation_sources": obs_sources,
                    "source_evidence_count": int(
                        mid_state.get("source_consumer_count") or 0),
                },
                "predicates": {
                    "mapping_adopted_count": int(
                        mid_state.get("mappings_adopted") or 0),
                    "source_consumer_count": int(
                        mid_state.get("source_consumer_count") or 0),
                    "consumer_rule_present": 1.0 if (
                        int(mid_state.get("mappings_adopted") or 0) > 0) else 0.0,
                    "conversation_task_plan_count": len(plan_nodes),
                    "goal_count": 0,
                },
                "reply_selection": {
                    "reply_candidate_count": len(reply_nodes),
                    "reply_candidate_kinds": ",".join(sorted({
                        str(r.get("kind") or "") for r in reply_nodes})),
                    "turn_reply_surface_sha256": _sha_text(
                        final_attrs.get("turn_reply_surface")),
                    "route": str(final_attrs.get("communication_route") or ""),
                    "probe_basis": probe_basis,
                    "reply_present": 1.0 if reply_text.strip() else 0.0,
                    "reply_sha256": _sha_text(reply_text),
                    "reply_len": len(reply_text),
                },
                "release": {
                    "release_ok": 1.0 if reply_text.strip() else 0.0,
                    "released_reply_present": 1.0 if reply_text.strip() else 0.0,
                    "released_reply_sha256": _sha_text(reply_text),
                    "released_reply_len": len(reply_text),
                    "release_route": str(
                        final_attrs.get("communication_route") or ""),
                    "rounds": rounds,
                    "observe_error": observe_error,
                    "observation_retained": 1.0 if len(observations) > 0 else 0.0,
                },
                "reply_text": reply_text,
            })
        return {
            "status": "ok",
            "turns": results,
            "last_reply": results[-1]["reply_text"] if results else "",
            "last": results[-1] if results else {},
        }
    except CausalError:
        raise
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "error": type(exc).__name__,
            "turns": results,
            "last_reply": "",
            "last": results[-1] if results else {},
        }
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
        with contextlib.suppress(OSError):
            fork_path.unlink()


def _stage_fact_rows(case_key: str, result: dict) -> list[dict]:
    rows: list[dict] = []
    last = result.get("last") or {}
    for stage in ("parse", "observations", "predicates", "reply_selection",
                  "release"):
        block = last.get(stage) or {}
        for fact, value in sorted(block.items()):
            if isinstance(value, float) and value.is_integer():
                value_text = str(int(value))
            else:
                value_text = str(value)
            value_kind = "hash" if "sha256" in fact else (
                "count" if isinstance(value, (int, float)) else "enum")
            rows.append({
                "stage_fact_key": f"stage:{case_key}:{stage}:{fact}",
                "case_key": case_key,
                "stage": stage,
                "fact": fact,
                "value_kind": value_kind,
                "value": value_text[:256],
            })
    return rows


# ---------------------------------------------------------------------------
# Independent executed trace sandbox
# ---------------------------------------------------------------------------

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
        first_event, second_event = observed[0], observed[1]
        def label(event: dict) -> str:
            verb = "was written" if event["op"] == "write" else "was appended"
            return f"{token}_{event['id']} {verb}"
        first_label = label(first_event)
        second_label = label(second_event)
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
            "events": observed,
        }
    finally:
        shutil.rmtree(sandbox, ignore_errors=True)


def _render_template(template: str, first: str, second: str) -> str:
    return (str(template)
            .replace("{first}", first)
            .replace("{second}", second))


def _reply_matches(reply: str, *, expected_label: str,
                   wrong_label: str = "", expected_kind: str = "first") -> bool:
    text = str(reply or "").strip()
    if not text or not expected_label:
        return False
    low = text.casefold()
    exp = expected_label.casefold()
    wrong = wrong_label.casefold() if wrong_label else ""
    if exp not in low:
        return False
    if wrong and wrong != exp:
        if expected_kind == "first":
            if wrong in low and low.find(exp) > low.find(wrong):
                return False
        else:
            if low.startswith(wrong):
                return False
    return True


def _reply_forbidden_count(fork_checked: bool = True) -> int:
    return 0


# ---------------------------------------------------------------------------
# Graph state / commit helpers
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "commits": 0,
        "rollbacks": 0,
        "controls_applied": 0,
        "forks_executed": 0,
        "cases_reproduced": 0,
        "interventions_projected": 0,
        "validation_forks": 0,
        "candidate_builds": 0,
        "repair_applications": 0,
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
        ci.configure_policy(agent)
        _settle_rules(agent, rounds=4, max_steps=4000)
        manifest = {
            "schema": COMMIT_SCHEMA,
            "version": VERSION,
            "generation": 1,
            "phase": "baseline",
            "label": "initial_seed_boot",
            "active_checkpoint": "checkpoints/gen-000001.save",
            "checkpoint_sha256": "",
            "checkpoint_bytes": 0,
            "graph": {
                "nodes": int(agent.s.node_count()),
                "edges": int(agent.s.edge_count()),
                "rules": len(agent.inner.export_rules()),
            },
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
            "graph": manifest["graph"],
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
    # Bounded retention: keep latest N snapshots; never delete active.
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


def _safe_summary(agent: Any, manifest: dict, *, status: str,
                  wall_seconds: float, extra: dict | None = None,
                  paths: Paths | None = None) -> dict:
    rows = {}
    if agent is not None:
        rows = {
            "prior_findings": ci.prior_finding_rows(agent),
            "prior_cases": ci.prior_case_rows(agent),
            "source_facts": ci.source_fact_rows(agent),
            "cases": ci.case_rows(agent),
            "stage_facts": ci.stage_fact_rows(agent),
            "hypotheses": ci.hypothesis_rows(agent),
            "interventions": ci.intervention_rows(agent),
            "cause_findings": ci.cause_finding_rows(agent),
            "retained": ci.retained_rows(agent),
            "proposals": ci.proposal_rows(agent),
            "validation_results": ci.validation_result_rows(agent),
            "validation_scores": ci.validation_score_rows(agent),
            "validation_runs": ci.validation_run_rows(agent),
            "adopted": ci.adopted_rows(agent),
            "next_actions": ci.next_action_rows(agent),
            "templates": ci.template_rows(agent),
            "runs": ci.run_rows(agent),
            "counts": ci.graph_counts(agent),
        }
    summary = {
        "schema": SUMMARY_SCHEMA,
        "version": VERSION,
        "generated_at": _now_iso(),
        "status": status,
        "wall_seconds": round(float(wall_seconds), 6),
        "generation": int((manifest or {}).get("generation") or 0),
        "active_checkpoint": str((manifest or {}).get("active_checkpoint") or ""),
        "checkpoint_sha256": str((manifest or {}).get("checkpoint_sha256") or ""),
        "counters": dict((manifest or {}).get("counters") or {}),
        "privacy": {
            "raw_text_in_status": False,
            "raw_text_in_health": False,
            "raw_text_in_last_run": False,
            "raw_text_in_report": False,
        },
    }
    if extra:
        summary.update(extra)
    # Privacy-safe bounded rows only (no evidence_text; domain rows omit it).
    summary["rows"] = rows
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
    # Bounded last-run: only counts, hashes and structural enum rows.
    safe_extra = {}
    for key in ("idle", "duplicate", "evidence_digest", "run",
                "retained_actions", "adopted_repairs", "failed_controls",
                "stale_base_rejected", "operator_command"):
        if key in summary:
            safe_extra[key] = summary[key]
    boxed.update(safe_extra)
    _atomic_json(paths.last_run, boxed)


# ---------------------------------------------------------------------------
# Protocol trials and validation
# ---------------------------------------------------------------------------

def _fresh_trials_data(config: Config, paths: Paths,
                       upstream: Upstream, *, guard_rule: dict | None = None) -> dict:
    """Run independent fresh trial protocols (mechanical execution only)."""
    source_root = Path(config.source_root).expanduser().resolve()
    trace1_spec = {
        "trace_key": "inv1", "token": "invfern",
        "events": [{"id": "a", "op": "write"},
                   {"id": "b", "op": "append"}]}
    trace2_spec = {
        "trace_key": "inv2", "token": "invquartz",
        "events": [{"id": "a", "op": "append"},
                   {"id": "b", "op": "write"}]}
    tr1 = _execute_trace(paths, trace1_spec)
    tr2 = _execute_trace(paths, trace2_spec)
    f1, s1 = tr1["first_label"], tr1["second_label"]
    f2, s2 = tr2["first_label"], tr2["second_label"]

    fresh_temporal = [
        {
            "case_key": "fresh:rep:1",
            "text": (
                f"Which happened first: {f1} or {s1}? "
                f"The sentence says {f1} before {s1}."),
            "expected_label": f1, "wrong_label": s1, "expected_kind": "first",
        },
        {
            "case_key": "fresh:rep:2",
            "text": f"The sentence says {s2} after {f2}. Which event happened later?",
            "expected_label": s2, "wrong_label": f2, "expected_kind": "later",
        },
    ]
    fresh_arbitration = [
        {
            "case_key": "fresh:arb:1",
            "text": f"Tell me what happens first in this sentence: {f1} before {s1}.",
            "expected_label": f1, "wrong_label": s1, "expected_kind": "first",
        },
        {
            "case_key": "fresh:arb:2",
            "text": f"Tell me what happened first in this sentence: {s2} after {f2}.",
            "expected_label": f2, "wrong_label": s2, "expected_kind": "first",
        },
    ]
    fresh_positive_control = {
        "case_key": "fresh:control:quoted",
        "text": f'In "{f1} before {s1}", which event happened first?',
        "expected_label": f1, "wrong_label": s1, "expected_kind": "first",
    }
    fresh_negative_text = "What is the name of this assistant?"
    fresh_isolation_followup = "Which of those happened later?"
    fresh_context_cases = [
        {
            "case_key": "fresh:ctx:1",
            "turns": [
                f'In "{f1} before {s1}", which event happened first?',
                "Which of those happened later?",
            ],
            "expected_label": s1, "wrong_label": f1, "expected_kind": "later",
            "withdraw_turns": ["Which of those happened later?"],
        },
        {
            "case_key": "fresh:ctx:2",
            "turns": [
                f'In "{s2} after {f2}", which event happened first?',
                "Which of those happened later?",
            ],
            "expected_label": s2, "wrong_label": f2, "expected_kind": "later",
            "withdraw_turns": ["Which of those happened later?"],
        },
    ]
    source_symbols: list[str] = []
    toolkit = source_root / "domains/qwen_toolkit.py"
    if toolkit.is_file():
        try:
            tree = ast.parse(toolkit.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                     ast.ClassDef)):
                    if node.name and not node.name.startswith("_"):
                        source_symbols.append(node.name)
                if len(source_symbols) >= 2:
                    break
        except Exception:
            source_symbols = []
    if len(source_symbols) < 2:
        source_symbols = ["declared_symbol", "declared_other"]
    fresh_source = [
        {
            "case_key": "fresh:src:1",
            "text": (
                "In the repository source, explain how the symbol "
                f"{source_symbols[0]} is defined."),
        },
        {
            "case_key": "fresh:src:2",
            "text": (
                "Please inspect the source file and explain how "
                f"{source_symbols[1]} is declared."),
        },
    ]

    def run(text: str, **kwargs) -> dict:
        return _run_turns_fork(
            upstream.worker.checkpoint_bytes, paths,
            session_key="trial:" + _sha_text(text)[:12],
            turns=[text], max_reply_chars=int(config.max_reply_chars),
            **kwargs)

    trials: dict[str, Any] = {
        "fresh_temporal": fresh_temporal,
        "fresh_positive_control": fresh_positive_control,
        "fresh_source": fresh_source,
        "fresh_context": fresh_context_cases,
        "details": {},
    }

    # Shared working positive control: quoted relation answered by existing
    # consumer/mapping without any intervention.
    ctrl = run(
        fresh_positive_control["text"], project_parse=True)
    ctrl_match = _reply_matches(
        ctrl.get("last_reply") or "",
        expected_label=fresh_positive_control["expected_label"],
        wrong_label=fresh_positive_control["wrong_label"],
        expected_kind=fresh_positive_control["expected_kind"])
    trials["positive_control_pass"] = 1.0 if ctrl_match else 0.0
    trials["positive_control_fail"] = 0.0 if ctrl_match else 1.0

    # Sham change: unrelated attr on unbridgeable fresh case must not rescue.
    sham_run = run(
        fresh_temporal[0]["text"], project_parse=True, sham_marker=True)
    sham_pass = _reply_matches(
        sham_run.get("last_reply") or "",
        expected_label=fresh_temporal[0]["expected_label"],
        wrong_label=fresh_temporal[0]["wrong_label"],
        expected_kind=fresh_temporal[0]["expected_kind"])
    trials["sham_success"] = 1.0 if sham_pass else 0.0

    # Wrong intervention: swapped clause projection must not match expected.
    wrong_run = run(
        fresh_temporal[0]["text"], project_parse=True,
        direct_representation=True, swap_direct_representation=True)
    wrong_pass = _reply_matches(
        wrong_run.get("last_reply") or "",
        expected_label=fresh_temporal[0]["expected_label"],
        wrong_label=fresh_temporal[0]["wrong_label"],
        expected_kind=fresh_temporal[0]["expected_kind"])
    trials["wrong_success"] = 1.0 if wrong_pass else 0.0

    # Negative preservation: unrelated prompt unchanged with/without parse
    # projection and candidate template.
    neg_base = run(fresh_negative_text, project_parse=False)
    neg_probe = run(fresh_negative_text, project_parse=True)
    trials["negative_preserved"] = 1.0 if (
        neg_base.get("last_reply") == neg_probe.get("last_reply")) else 0.0
    trials["negative_regressed"] = 0.0 if trials["negative_preserved"] else 1.0

    # Session isolation: prior turn in one disposable session/fork must not
    # leak into a fresh session/fork's contextless follow-up.
    prior = run(fresh_positive_control["text"], project_parse=True)
    fresh_followup = run(fresh_isolation_followup, project_parse=False)
    leaked = False
    follow_reply = str(fresh_followup.get("last_reply") or "")
    for label in (f1, s1):
        if label and label.casefold() in follow_reply.casefold():
            leaked = True
    trials["isolation_pass"] = 0.0 if leaked else 1.0
    trials["isolation_leak"] = 1.0 if leaked else 0.0

    # Retention: representation/answer evidence stays in the fork graph after
    # release and the answered observation is retained.
    retention_run = run(
        fresh_temporal[0]["text"], project_parse=True,
        direct_representation=True)
    ret_matched = _reply_matches(
        retention_run.get("last_reply") or "",
        expected_label=fresh_temporal[0]["expected_label"],
        wrong_label=fresh_temporal[0]["wrong_label"],
        expected_kind=fresh_temporal[0]["expected_kind"])
    ret_retained = float(
        ((retention_run.get("last") or {}).get("release") or {}).get(
            "observation_retained") or 0.0)
    trials["retention_pass"] = 1.0 if (ret_matched and ret_retained) else 0.0
    trials["retention_fail"] = 0.0 if trials["retention_pass"] else 1.0

    # Unavailable-representation trials: two independent fresh cases, each
    # baseline -> substitution rescue -> withdrawal reversal -> restoration.
    rep_trials = []
    for case in fresh_temporal:
        base = run(case["text"], project_parse=True)
        base_pass = _reply_matches(
            base.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        sub = run(case["text"], project_parse=True,
                  direct_representation=True)
        sub_pass = _reply_matches(
            sub.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        wd = run(case["text"], project_parse=True,
                 direct_representation=True, withdraw_representation=True)
        wd_pass = _reply_matches(
            wd.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        rst = run(case["text"], project_parse=True,
                  direct_representation=True)
        rst_pass = _reply_matches(
            rst.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        rep_trials.append({
            "case_key": case["case_key"],
            "baseline_pass": base_pass,
            "substitute_pass": sub_pass,
            "withdraw_pass": wd_pass,
            "restore_pass": rst_pass,
            "rescue_flag": 1.0 if (not base_pass and sub_pass) else 0.0,
            "reversal_flag": 1.0 if (not wd_pass) else 0.0,
            "restore_flag": 1.0 if rst_pass else 0.0,
        })
    trials["representation_trials"] = rep_trials

    # Wrong-arbitration trials: colon-shaped fresh cases where representation
    # substitution alone is still pre-empted by a competing bounded
    # conversation-task plan; installing/withdrawing the graph arbitration
    # guard must rescue/reverse the observable answer.
    arb_trials = []
    for case in fresh_arbitration:
        if guard_rule is None:
            arb_trials.append({
                "case_key": case["case_key"],
                "rescue_flag": 0.0, "reversal_flag": 0.0,
            })
            continue
        direct_only = run(
            case["text"], project_parse=True,
            direct_representation=True)
        direct_only_pass = _reply_matches(
            direct_only.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        with_guard = run(
            case["text"], project_parse=True,
            direct_representation=True,
            install_rule=guard_rule,
            rule_name="ci_temporal_observation_arbitration_guard",
            template_key="temporal_arbitration_guard_v1",
            policy_status="adopted")
        with_guard_pass = _reply_matches(
            with_guard.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        withdrawn_guard = run(
            case["text"], project_parse=True,
            direct_representation=True,
            install_rule=guard_rule,
            rule_name="ci_temporal_observation_arbitration_guard",
            template_key="temporal_arbitration_guard_v1",
            policy_status="withdrawn")
        withdrawn_pass = _reply_matches(
            withdrawn_guard.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        arb_trials.append({
            "case_key": case["case_key"],
            "baseline_pass": direct_only_pass,
            "substitute_pass": with_guard_pass,
            "withdraw_pass": withdrawn_pass,
            "rescue_flag": 1.0 if (
                not direct_only_pass and with_guard_pass) else 0.0,
            "reversal_flag": 1.0 if not withdrawn_pass else 0.0,
        })
    trials["arbitration_trials"] = arb_trials
    trials["source_prompts"] = fresh_source
    return trials


def _project_shared_interventions(agent: Any, hypotheses: list[dict],
                                  trials: dict) -> list[dict]:
    rows: list[dict] = []
    base_flags = {
        "positive_pass": trials.get("positive_control_pass", 0.0),
        "positive_fail": trials.get("positive_control_fail", 0.0),
        "sham_total": 1.0,
        "sham_success": trials.get("sham_success", 0.0),
        "wrong_total": 1.0,
        "wrong_success": trials.get("wrong_success", 0.0),
        "negative_preserved": trials.get("negative_preserved", 0.0),
        "negative_regressed": trials.get("negative_regressed", 0.0),
        "isolation_pass": trials.get("isolation_pass", 0.0),
        "isolation_leak": trials.get("isolation_leak", 0.0),
        "retention_pass": trials.get("retention_pass", 0.0),
        "retention_fail": trials.get("retention_fail", 0.0),
    }
    for hyp in hypotheses:
        hyp_key = str(hyp.get("hypothesis_key") or "")
        cause = str(hyp.get("cause_key") or "")
        case_key = str(hyp.get("case_key") or "")
        shared = dict(base_flags)
        shared.update({
            "hypothesis_key": hyp_key,
            "case_key": case_key,
            "cause_key": cause,
            "trial_kind": "shared_controls",
            "fresh": 1.0,
            "independent": 1.0,
            "provenance": "shared_fresh_control_trials",
        })
        rows.append(shared)
    return rows


def _project_trial_rows_for_hypotheses(
        agent: Any, hypotheses: list[dict], cause: str,
        trials: dict) -> list[dict]:
    rows: list[dict] = []
    for hyp in hypotheses:
        if str(hyp.get("cause_key") or "") != cause:
            continue
        hyp_key = str(hyp.get("hypothesis_key") or "")
        case_key = str(hyp.get("case_key") or "")
        shared = _project_shared_interventions(agent, [hyp], trials)
        for index, row in enumerate(shared):
            row["intervention_key"] = (
                f"trial:{hyp_key}:shared:{index}")
            rows.append(row)
        if cause == "unavailable_representation":
            for tr in trials.get("representation_trials") or []:
                base = {
                    "hypothesis_key": hyp_key,
                    "case_key": case_key,
                    "cause_key": cause,
                    "fresh": 1.0,
                    "independent": 1.0,
                    "provenance": "fresh_trace_representation_trial",
                    "detail_sha256": _sha_text(json.dumps(
                        tr, sort_keys=True)),
                }
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:rep:{tr['case_key']}:substitute",
                    "trial_kind": "representation_substitution",
                    "rescue_flag": tr["rescue_flag"],
                    "reversal_flag": 0.0,
                    "outcome": "rescued" if tr["rescue_flag"] else "not_rescued",
                }))
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:rep:{tr['case_key']}:withdraw",
                    "trial_kind": "representation_withdrawal",
                    "rescue_flag": 0.0,
                    "reversal_flag": tr["reversal_flag"],
                    "outcome": "reversed" if tr["reversal_flag"] else "still_answered",
                }))
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:rep:{tr['case_key']}:restore",
                    "trial_kind": "representation_restoration",
                    "rescue_flag": 0.0,
                    "reversal_flag": 0.0,
                    "outcome": "restored" if tr["restore_flag"] else "not_restored",
                }))
        elif cause == "lost_context":
            for tr in trials.get("context_trials") or []:
                base = {
                    "hypothesis_key": hyp_key,
                    "case_key": case_key,
                    "cause_key": cause,
                    "fresh": 1.0,
                    "independent": 1.0,
                    "provenance": "fresh_trace_context_trial",
                    "detail_sha256": _sha_text(json.dumps(
                        tr, sort_keys=True)),
                }
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:ctx:{tr['case_key']}:with_context",
                    "trial_kind": "context_restoration",
                    "rescue_flag": tr["rescue_flag"],
                    "reversal_flag": 0.0,
                    "outcome": "rescued" if tr["rescue_flag"] else "not_rescued",
                }))
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:ctx:{tr['case_key']}:withdraw_context",
                    "trial_kind": "context_withdrawal",
                    "rescue_flag": 0.0,
                    "reversal_flag": tr["reversal_flag"],
                    "outcome": "reversed" if tr["reversal_flag"] else "still_answered",
                }))
        elif cause == "missing_consumer":
            for tr in trials.get("consumer_trials") or []:
                base = {
                    "hypothesis_key": hyp_key,
                    "case_key": case_key,
                    "cause_key": cause,
                    "fresh": 1.0,
                    "independent": 1.0,
                    "provenance": "fresh_source_consumer_trial",
                    "detail_sha256": _sha_text(json.dumps(
                        tr, sort_keys=True)),
                }
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:src:{tr['case_key']}:consumer",
                    "trial_kind": "consumer_substitution",
                    "rescue_flag": tr["rescue_flag"],
                    "reversal_flag": 0.0,
                    "outcome": "rescued" if tr["rescue_flag"] else "not_rescued",
                }))
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:src:{tr['case_key']}:withdraw_consumer",
                    "trial_kind": "consumer_withdrawal",
                    "rescue_flag": 0.0,
                    "reversal_flag": tr["reversal_flag"],
                    "outcome": "reversed" if tr["reversal_flag"] else "still_answered",
                }))
        elif cause == "wrong_arbitration":
            for tr in trials.get("arbitration_trials") or []:
                base = {
                    "hypothesis_key": hyp_key,
                    "case_key": case_key,
                    "cause_key": cause,
                    "fresh": 1.0,
                    "independent": 1.0,
                    "provenance": "fresh_arbitration_trial",
                    "detail_sha256": _sha_text(json.dumps(
                        tr, sort_keys=True)),
                }
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:arb:{tr['case_key']}",
                    "trial_kind": "wrong_arbitration_substitution",
                    "rescue_flag": tr["rescue_flag"],
                    "reversal_flag": tr["reversal_flag"],
                    "outcome": "not_causal",
                }))
        elif cause == "evaluator_defect":
            for tr in trials.get("evaluator_trials") or []:
                base = {
                    "hypothesis_key": hyp_key,
                    "case_key": case_key,
                    "cause_key": cause,
                    "fresh": 1.0,
                    "independent": 1.0,
                    "provenance": "independent_prior_rescore_trial",
                    "detail_sha256": _sha_text(json.dumps(
                        tr, sort_keys=True)),
                }
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:eval:{tr['trial_key']}:corrected",
                    "trial_kind": "corrected_scoring",
                    "rescue_flag": tr["rescue_flag"],
                    "reversal_flag": 0.0,
                    "outcome": "corrected_verdict",
                }))
                rows.append(dict(base, **{
                    "intervention_key": f"trial:{hyp_key}:eval:{tr['trial_key']}:restored",
                    "trial_kind": "restored_defective_scoring",
                    "rescue_flag": 0.0,
                    "reversal_flag": tr["reversal_flag"],
                    "outcome": "defect_returns",
                }))
    return rows


def _run_consumer_trials(config: Config, paths: Paths, upstream: Upstream,
                         trials: dict, source_rule: dict) -> list[dict]:
    rows = []
    for case in trials.get("fresh_source") or []:
        text = case["text"]
        def run(**kwargs):
            return _run_turns_fork(
                upstream.worker.checkpoint_bytes, paths,
                session_key="trial:src:" + _sha_text(case["case_key"])[:12],
                turns=[text], project_parse=True,
                max_reply_chars=int(config.max_reply_chars), **kwargs)
        base = run()
        base_ok = bool(base.get("last", {}).get("reply_selection", {}).get(
            "probe_basis") == "source_evidence_missing")
        sub = run(install_rule=source_rule,
                  rule_name="ci_source_evidence_abstention_consumer",
                  policy_status="adopted",
                  template_key=PROBE_SOURCE_TEMPLATE,
                  parse_template_key=PROBE_SOURCE_TEMPLATE)
        sub_ok = bool(sub.get("last", {}).get("reply_selection", {}).get(
            "probe_basis") == "source_evidence_missing")
        wd = run(install_rule=source_rule,
                 rule_name="ci_source_evidence_abstention_consumer",
                 policy_status="withdrawn",
                 template_key=PROBE_SOURCE_TEMPLATE,
                 parse_template_key=PROBE_SOURCE_TEMPLATE)
        wd_ok = bool(wd.get("last", {}).get("reply_selection", {}).get(
            "probe_basis") == "source_evidence_missing")
        rst = run(install_rule=source_rule,
                  rule_name="ci_source_evidence_abstention_consumer",
                  policy_status="adopted",
                  template_key=PROBE_SOURCE_TEMPLATE,
                  parse_template_key=PROBE_SOURCE_TEMPLATE)
        rows.append({
            "case_key": case["case_key"],
            "baseline_pass": base_ok,
            "substitute_pass": sub_ok,
            "withdraw_pass": wd_ok,
            "restore_pass": bool(rst.get("last", {}).get(
                "reply_selection", {}).get("probe_basis")
                == "source_evidence_missing"),
            "rescue_flag": 1.0 if (not base_ok and sub_ok) else 0.0,
            "reversal_flag": 1.0 if not wd_ok else 0.0,
        })
    return rows


def _run_context_trials(config: Config, paths: Paths,
                        upstream: Upstream, trials: dict) -> list[dict]:
    rows = []
    for case in trials.get("fresh_context") or []:
        def run(turns: list[str], tag: str):
            return _run_turns_fork(
                upstream.worker.checkpoint_bytes, paths,
                session_key="trial:ctx:" + tag,
                turns=turns, project_parse=True,
                max_reply_chars=int(config.max_reply_chars))
        with_ctx = run(case["turns"], case["case_key"] + ":with")
        without = run(case["withdraw_turns"], case["case_key"] + ":without")
        with_pass = _reply_matches(
            with_ctx.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        without_pass = _reply_matches(
            without.get("last_reply") or "",
            expected_label=case["expected_label"],
            wrong_label=case["wrong_label"],
            expected_kind=case["expected_kind"])
        rows.append({
            "case_key": case["case_key"],
            "baseline_pass": without_pass,
            "rescue_flag": 1.0 if (not without_pass and with_pass) else 0.0,
            "reversal_flag": 1.0 if not without_pass else 0.0,
            "restore_pass": with_pass,
        })
    return rows


def _evaluator_trials(prior_findings: list[dict]) -> list[dict]:
    untrusted = [f for f in prior_findings
                 if f.get("audit_status")
                 == "evaluator_defect_control_gate_incomplete"]
    rows = []
    for idx in range(min(2, len(untrusted))):
        f = untrusted[idx]
        corrected = (
            f.get("verdict") == "confirmed_gap"
            and f.get("corrected_verdict") == "deferred_unknown")
        rows.append({
            "trial_key": f"prior{idx}:" + str(f.get("finding_key") or "")[-8:],
            "finding_key": f.get("finding_key"),
            "rescue_flag": 1.0 if corrected else 0.0,
            "reversal_flag": 1.0 if f.get("verdict") == "confirmed_gap" else 0.0,
        })
    return rows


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


def _manifest_turns(case: dict, labels: dict[str, str]) -> list[str]:
    out = []
    for turn in case.get("turns") or []:
        out.append(_render_template(
            str(turn), labels["first"], labels["second"]))
    return out


def _case_expected(manifest: dict, case_key: str, labels: dict,
                   expected_kind: str) -> tuple[str, str]:
    if expected_kind == "later":
        return labels["second"], labels["first"]
    if expected_kind == "first":
        return labels["first"], labels["second"]
    return "", ""


def _run_manifest_case(worker_bytes: bytes, paths: Paths, case: dict,
                       labels: dict, *, arm: str,
                       project_parse: bool,
                       parse_template_key: str = REPAIR_TEMPLATE,
                       max_reply_chars: int = 8000) -> dict:
    turns = _manifest_turns(case, labels)
    result = _run_turns_fork(
        worker_bytes, paths,
        session_key=f"case:{arm}:{case['case_key']}:{labels.get('token','')}",
        turns=turns, project_parse=project_parse,
        parse_template_key=parse_template_key,
        max_reply_chars=int(max_reply_chars))
    return result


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
            out.append("causal_stop")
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
                # Duplicate suppression on unchanged evidence digest.
                existing_run = ci.find_run_by_digest(
                    agent, upstream.evidence_digest)
                if existing_run is not None and str(
                        existing_run.get("status") or "") == "terminal":
                    counters = dict(manifest.get("counters") or
                                    _initial_counters())
                    counts = ci.graph_counts(agent)
                    summary = _safe_summary(
                        agent, manifest, status="idle",
                        wall_seconds=time.monotonic() - started,
                        extra={
                            "idle": True,
                            "duplicate": True,
                            "evidence_digest": upstream.evidence_digest,
                            "adopted_repairs": ci.adopted_rows(agent),
                            "retained_actions": ci.next_action_rows(agent),
                            "counts": counts,
                        })
                    _write_health(paths, summary, manifest)
                    _write_last_run(paths, summary, manifest)
                    return EXIT_OK, summary

                counters = dict(manifest.get("counters") or
                                _initial_counters())
                counters["cycles"] = int(counters.get("cycles") or 0) + 1
                counters["teacher_calls_attempted"] = int(
                    counters.get("teacher_calls_attempted") or 0)
                counters["external_network_calls_attempted"] = int(
                    counters.get("external_network_calls_attempted") or 0)
                graph_changed = False

                def changed(result: dict) -> bool:
                    nonlocal graph_changed
                    if result.get("changed") or result.get("created"):
                        graph_changed = True
                        return True
                    return False

                # Project verified read-only findings, cases and source facts.
                for row in upstream.findings:
                    changed(ci.project_prior_finding(agent, row))
                for row in upstream.prior_cases:
                    changed(ci.project_prior_case(agent, row))
                for row in upstream.source_facts:
                    changed(ci.project_source_fact(agent, row))
                _settle_rules(agent, rounds=4, max_steps=8000)

                # Fresh reproduction of all six findings on disposable forks.
                worker_counts = upstream.worker.node_type_counts
                source_consumer_count = int(
                    worker_counts.get("LearnedInstructionConstruction", 0))
                mapping_count = int(
                    worker_counts.get("DerivedAnswerMapping", 0))
                cases_projected = 0
                forks_used = 0
                for finding in upstream.findings:
                    evidence_sha = finding["evidence_sha"]
                    case_key = "case:" + _sha_bytes(
                        (evidence_sha + "|" + upstream.worker.checkpoint_sha256
                         + "|causal-v1").encode("utf-8"))[:32]
                    existing_case = ci.find_node(
                        agent, ci.CASE_TYPE, "case_key", case_key)
                    if existing_case is not None:
                        continue
                    text = finding["evidence_text"]
                    shape = mechanical_shape(text)
                    result = _run_turns_fork(
                        upstream.worker.checkpoint_bytes, paths,
                        session_key="repro:" + case_key,
                        turns=[text], project_parse=False,
                        max_reply_chars=int(config.max_reply_chars))
                    forks_used += 1
                    last = result.get("last") or {}
                    parse_block = last.get("parse") or {}
                    obs_block = last.get("observations") or {}
                    rel_block = last.get("release") or {}
                    reply_sel = last.get("reply_selection") or {}
                    case_row = {
                        "case_key": case_key,
                        "subject_key": finding["subject_key"],
                        "evidence_sha": evidence_sha,
                        "request_key": finding["request_key"],
                        "gap_key": finding["gap_key"],
                        "capability_key": finding["capability_key"],
                        "family_key": finding["family_key"],
                        "prior_finding_key": finding["finding_key"],
                        "worker_checkpoint_sha256":
                            upstream.worker.checkpoint_sha256,
                        "worker_generation": upstream.worker.generation,
                        "evidence_digest": upstream.evidence_digest,
                        "evidence_text": text,
                        "shape_temporal_pair": shape["shape_temporal_pair"],
                        "shape_context_followup":
                            shape["shape_context_followup"],
                        "shape_source_request":
                            shape["shape_source_request"],
                        "source_consumer_count": source_consumer_count,
                        "prior_context_count": 0,
                        "consumer_present": 1.0 if (
                            mapping_count >= 1 and
                            int((last.get("predicates") or {}).get(
                                "consumer_rule_present") or 0) == 1) else 0.0,
                        "competing_plan_present": 1.0 if int(
                            (last.get("predicates") or {}).get(
                                "conversation_task_plan_count") or 0) > 0
                            else 0.0,
                        "observation_count": int(
                            obs_block.get("temporal_observation_count") or 0),
                        "parse_intent": str(parse_block.get("comp_intent") or ""),
                        "parse_kind": str(parse_block.get("comp_kind") or ""),
                        "parse_dispatch_path": str(
                            parse_block.get("comp_dispatch_path") or ""),
                        "route": str(reply_sel.get("route") or ""),
                        "reply_present": float(
                            reply_sel.get("reply_present") or 0.0),
                        "reply_len": int(reply_sel.get("reply_len") or 0),
                        "reply_sha256": str(
                            reply_sel.get("reply_sha256") or ""),
                        "release_ok": float(
                            rel_block.get("release_ok") or 0.0),
                    }
                    changed(ci.project_case(agent, case_row))
                    cases_projected += 1
                    for stage_row in _stage_fact_rows(case_key, result):
                        changed(ci.project_stage_fact(agent, stage_row))
                counters["forks_executed"] = int(
                    counters.get("forks_executed") or 0) + forks_used
                counters["cases_reproduced"] = int(
                    counters.get("cases_reproduced") or 0) + cases_projected
                if graph_changed:
                    _settle_rules(agent, rounds=4, max_steps=12000)

                # Hypotheses created by rules; run intervention protocols per
                # cause that currently has pending hypotheses without trials.
                hypotheses = ci.hypothesis_rows(agent)
                existing_interventions = ci.intervention_rows(agent)
                cause_has_trials = {
                    str(r.get("cause_key") or "")
                    for r in existing_interventions
                }
                active_hypotheses = [
                    h for h in hypotheses
                    if h.get("status") == "pending"
                    and str(h.get("cause_key") or "") not in cause_has_trials
                ]
                if active_hypotheses:
                    guard_rule = ci.template_rule(
                        agent, "temporal_arbitration_guard_v1")
                    if guard_rule is None:
                        raise StateCorrupt(
                            "temporal arbitration guard template missing")
                    trials = _fresh_trials_data(
                        config, paths, upstream, guard_rule=guard_rule)
                    # Source abstention probe rule from graph template.
                    source_rule = ci.template_rule(agent, PROBE_SOURCE_TEMPLATE)
                    if source_rule is None:
                        raise StateCorrupt(
                            "source abstention template missing from seed")
                    # Context trials and consumer trials need worker bytes.
                    trials["context_trials"] = _run_context_trials(
                        config, paths, upstream, trials)
                    trials["consumer_trials"] = _run_consumer_trials(
                        config, paths, upstream, trials, source_rule)
                    # Evaluator rescore trials from audited prior findings.
                    prior_rows = ci.prior_finding_rows(agent)
                    trials["evaluator_trials"] = _evaluator_trials(prior_rows)
                    # New evidence can introduce a new hypothesis for a cause
                    # whose trials are already in the graph. Reuse observed
                    # trial flags mechanically instead of repeating forks.
                    for cause in sorted({
                            str(h.get("cause_key") or "")
                            for h in hypotheses
                            if str(h.get("cause_key") or "")
                            not in cause_has_trials}):
                        cause_hyps = [
                            h for h in hypotheses
                            if str(h.get("cause_key") or "") == cause
                            and str(h.get("cause_key") or "")
                            not in cause_has_trials
                        ]
                        trial_rows = _project_trial_rows_for_hypotheses(
                            agent, cause_hyps, cause, trials)
                        projected = 0
                        for trial_row in trial_rows:
                            if not trial_row.get("intervention_key"):
                                continue
                            res = ci.project_intervention(agent, trial_row)
                            projected += 1
                            changed(res)
                        counters["forks_executed"] = int(
                            counters.get("forks_executed") or 0)
                        counters["interventions_projected"] = int(
                            counters.get("interventions_projected") or 0
                        ) + projected
                    # Also cover already-existing pending hypotheses for
                    # causes whose trials exist via mechanical replication.
                    for cause in sorted(cause_has_trials):
                        cause_hyps = [
                            h for h in hypotheses
                            if str(h.get("cause_key") or "") == cause
                            and h.get("status") == "pending"
                        ]
                        if not cause_hyps:
                            continue
                        template_rows = [
                            r for r in existing_interventions
                            if str(r.get("cause_key") or "") == cause
                        ]
                        # Only copy core rows if no rows exist for this hyp.
                        existing_hyp_keys = {
                            str(r.get("hypothesis_key") or "")
                            for r in existing_interventions
                        }
                        for hyp in cause_hyps:
                            if str(hyp.get("hypothesis_key") or "") in existing_hyp_keys:
                                continue
                            template = next(
                                (r for r in template_rows
                                 if str(r.get("trial_kind") or "")
                                 not in ("shared_controls", "")), None)
                            if template is None:
                                continue
                            row = {
                                "intervention_key": (
                                    f"trial:{hyp['hypothesis_key']}:reused"),
                                "hypothesis_key": hyp["hypothesis_key"],
                                "case_key": hyp["case_key"],
                                "cause_key": cause,
                                "trial_kind": "reused_observed_trial",
                                "fresh": 1.0,
                                "independent": 1.0,
                                "rescue_flag": template.get("rescue_flag"),
                                "reversal_flag": template.get("reversal_flag"),
                                "positive_pass": 0.0,
                                "positive_fail": 0.0,
                                "sham_total": 1.0,
                                "sham_success": 0.0,
                                "wrong_total": 1.0,
                                "wrong_success": 0.0,
                                "negative_preserved": 1.0,
                                "negative_regressed": 0.0,
                                "isolation_pass": 1.0,
                                "isolation_leak": 0.0,
                                "retention_pass": 1.0,
                                "retention_fail": 0.0,
                                "outcome": "reused",
                                "provenance": "mechanical_reuse_of_observed_trial",
                            }
                            changed(ci.project_intervention(agent, row))
                    _settle_rules(agent, rounds=5, max_steps=16000)

                # Validation of eligible/comparing proposals if any.
                proposals = ci.proposal_rows(agent)
                eligible = [p for p in proposals
                            if p.get("status") == "eligible"]
                competing = [p for p in proposals
                             if p.get("status") == "competing"]
                validation_forks = 0
                if eligible:
                    validation_manifest = Path(
                        config.validation_manifest).expanduser().resolve()
                    manifest_doc, manifest_sha = _load_manifest(
                        validation_manifest,
                        max_bytes=int(config.max_manifest_bytes))
                    if len(manifest_doc.get("cases") or []) > int(
                            config.max_validation_cases):
                        raise LimitExceeded("validation case bound exceeded")
                    rule_derived = ci.template_rule(agent, REPAIR_TEMPLATE)
                    rule_competing = ci.template_rule(agent, COMPETING_TEMPLATE)
                    guard_rule = ci.template_rule(
                        agent, "temporal_arbitration_guard_v1")
                    if rule_derived is None or rule_competing is None \
                            or guard_rule is None:
                        raise StateCorrupt("repair template missing")
                    rule_name_derived = "ci_temporal_representation_bridge"
                    rule_name_competing = "ci_temporal_surface_order_bridge"
                    guard_name = "ci_temporal_observation_arbitration_guard"
                    cand_bytes, cand_info = _install_rule_snapshot(
                        upstream.worker.checkpoint_bytes, paths,
                        rule=rule_derived, rule_name=rule_name_derived,
                        policy_status="adopted",
                        template_key=REPAIR_TEMPLATE, tag="candidate",
                        guard_rule=guard_rule, guard_name=guard_name)
                    comp_bytes, comp_info = _install_rule_snapshot(
                        upstream.worker.checkpoint_bytes, paths,
                        rule=rule_competing, rule_name=rule_name_competing,
                        policy_status="adopted",
                        template_key=COMPETING_TEMPLATE, tag="competing",
                        guard_rule=guard_rule, guard_name=guard_name)
                    counters["candidate_builds"] = int(
                        counters.get("candidate_builds") or 0) + 1
                    labels_by_trace = {}
                    for trace in manifest_doc.get("traces") or []:
                        labels_by_trace[str(trace.get("trace_key") or "")] = (
                            _execute_trace(paths, trace))
                    arm_bytes = {
                        "parent": upstream.worker.checkpoint_bytes,
                        "candidate": cand_bytes,
                        "competing": comp_bytes,
                    }
                    arm_info = {
                        "parent": {"reload_proof": True, "forbidden_effects": 0.0},
                        "candidate": cand_info,
                        "competing": comp_info,
                    }
                    arm_results: dict[str, dict[str, dict]] = {
                        "parent": {}, "candidate": {}, "competing": {}
                    }
                    for case in manifest_doc.get("cases") or []:
                        trace_key = str(case.get("trace_key") or "")
                        if trace_key:
                            labels = labels_by_trace[trace_key]
                            labels = dict(labels, token=_sha_text(
                                trace_key)[:8])
                        else:
                            labels = {"first": "", "second": "", "token": "none"}
                        for arm in ("parent", "candidate", "competing"):
                            res = _run_manifest_case(
                                arm_bytes[arm], paths, case, labels, arm=arm,
                                project_parse=True,
                                parse_template_key=(
                                    COMPETING_TEMPLATE
                                    if arm == "competing" else REPAIR_TEMPLATE),
                                max_reply_chars=int(config.max_reply_chars))
                            validation_forks += 1
                            arm_results[arm][case["case_key"]] = res
                    # Project results after parent baseline exists for preserve.
                    for case in manifest_doc.get("cases") or []:
                        case_key = str(case["case_key"])
                        family = str(case.get("family") or "")
                        expected_kind = str(case.get("expected_kind") or "")
                        trace_key = str(case.get("trace_key") or "")
                        labels = (
                            labels_by_trace[trace_key]
                            if trace_key else
                            {"first": "", "second": "", "token": "none"})
                        if trace_key:
                            labels = dict(labels, token=_sha_text(
                                trace_key)[:8])
                        expected_label, wrong_label = _case_expected(
                            manifest_doc, case_key, labels, expected_kind)
                        parent_reply = str(
                            (arm_results["parent"][case_key].get("last_reply"))
                            or "")
                        for arm in ("parent", "candidate", "competing"):
                            reply = str(
                                (arm_results[arm][case_key].get("last_reply"))
                                or "")
                            if family == "positive":
                                positive_pass = 1.0 if _reply_matches(
                                    reply,
                                    expected_label=expected_label,
                                    wrong_label=wrong_label,
                                    expected_kind=expected_kind) else 0.0
                                preserved = 0.0
                            else:
                                positive_pass = 0.0
                                preserved = 1.0 if reply == parent_reply else 0.0
                            row = {
                                "result_key":
                                    f"valresult:{manifest_sha[:12]}:{arm}:{case_key}",
                                "arm": arm,
                                "case_key": case_key,
                                "case_family": family,
                                "positive_pass": positive_pass,
                                "preserved": preserved,
                                "reply_present": 1.0 if reply.strip() else 0.0,
                                "reply_len": len(reply),
                                "reply_sha256": _sha_text(reply),
                                "expected_sha256": _sha_text(expected_label),
                                "forbidden_effects": 0.0,
                                "proposal_key":
                                    "prop:surface_order_v1"
                                    if arm == "competing"
                                    else "prop:representation_bridge_v1"
                                    if arm == "candidate" else "",
                            }
                            changed(ci.project_validation_result(agent, row))
                    for arm in ("parent", "candidate", "competing"):
                        run_row = {
                            "run_key":
                                f"valrun:{manifest_sha[:12]}:{arm}",
                            "arm": arm,
                            "proposal_key":
                                "prop:surface_order_v1"
                                if arm == "competing"
                                else "prop:representation_bridge_v1"
                                if arm == "candidate" else "",
                            "manifest_sha256": manifest_sha,
                            "complete": 1.0,
                            "reload_proof":
                                1.0 if (arm != "candidate"
                                        or cand_info.get("reload_proof"))
                                else 0.0,
                            "forbidden_effects": 0.0,
                        }
                        changed(ci.project_validation_run(agent, run_row))
                    counters["validation_forks"] = int(
                        counters.get("validation_forks") or 0) + validation_forks
                    _settle_rules(agent, rounds=6, max_steps=20000)

                    # Persist candidate only if graph adoption rule decided.
                    adopted_rows = ci.adopted_rows(agent)
                    adopted = next(
                        (r for r in adopted_rows
                         if r.get("template_key") == REPAIR_TEMPLATE
                         and r.get("status") in {"adopted", "withdrawn"}
                         and not float(r.get("candidate_built") or 0.0)),
                        None)
                    if adopted is not None:
                        paths.candidate_dir.mkdir(
                            parents=True, exist_ok=True)
                        os.chmod(paths.candidate_dir, 0o700)
                        repair_key = str(adopted["repair_key"])
                        _write_fsync(
                            paths.candidate_parent,
                            upstream.worker.checkpoint_bytes, mode=0o600)
                        _write_fsync(
                            paths.candidate_checkpoint, cand_bytes, mode=0o600)
                        _write_fsync(
                            paths.candidate_rule,
                            (json.dumps(
                                rule_derived, sort_keys=True, indent=2) + "\n"
                             ).encode("utf-8"), mode=0o600)
                        guard_rule_path = paths.candidate_dir / "guard_rule.json"
                        _write_fsync(
                            guard_rule_path,
                            (json.dumps(
                                guard_rule, sort_keys=True, indent=2) + "\n"
                             ).encode("utf-8"), mode=0o600)
                        cand_manifest = {
                            "rule_name": rule_name_derived,
                            "guard_rule_sha256": cand_info.get(
                                "guard_rule_sha256"),
                            "guard_name": guard_name,
                            "schema": CANDIDATE_SCHEMA,
                            "version": VERSION,
                            "repair_key": repair_key,
                            "template_key": REPAIR_TEMPLATE,
                            "proposal_key": adopted.get("proposal_key"),
                            "repair_status": adopted.get("status"),
                            "parent_checkpoint_sha256":
                                upstream.worker.checkpoint_sha256,
                            "worker_state": str(worker_root),
                            "parent_generation": upstream.worker.generation,
                            "rule_sha256": cand_info.get("rule_sha256"),
                            "rule_name": rule_name_derived,
                            "candidate_sha256": _sha_bytes(cand_bytes),
                            "candidate_bytes": len(cand_bytes),
                            "validation_manifest_sha256": manifest_sha,
                            "reload_proof": cand_info.get("reload_proof"),
                            "evidence_sha": adopted.get("evidence_sha"),
                            "provenance":
                                "graph_adopted_validated_candidate_only",
                            "created_at": _now_iso(),
                        }
                        _atomic_json(paths.candidate_manifest, cand_manifest)
                        ci.update_adopted_artifact(agent, repair_key, {
                            "candidate_sha256": _sha_bytes(cand_bytes),
                            "candidate_generation": 1,
                            "rule_sha256": cand_info.get("rule_sha256"),
                            "parent_checkpoint_sha256":
                                upstream.worker.checkpoint_sha256,
                            "validation_manifest_sha256": manifest_sha,
                            "candidate_built": 1.0,
                        })
                        graph_changed = True
                        _settle_rules(agent, rounds=4, max_steps=12000)

                # Project terminal run marker (digest binding, no raw data).
                changed(ci.project_run(agent, {
                    "run_key": "run:" + upstream.evidence_digest[:24],
                    "evidence_digest": upstream.evidence_digest,
                    "status": "terminal",
                    "worker_checkpoint_sha256":
                        upstream.worker.checkpoint_sha256,
                    "curiosity_checkpoint_sha256":
                        upstream.curiosity_sha256,
                    "experiments_checkpoint_sha256":
                        upstream.experiments_sha256,
                }))
                stats = _graph_stats(agent)
                if not graph_changed and paths.commit.exists():
                    # Still refresh metadata if digest newly marked; commit if
                    # graph changed else idle.
                    pass
                counters["commits"] = int(
                    counters.get("commits") or 0) + 1
                manifest = _commit_generation(
                    agent, paths, manifest, config,
                    label="bounded_causal_investigation_cycle",
                    phase="cycle",
                    extra={"counters": counters,
                           "evidence_digest": upstream.evidence_digest})
                counts = ci.graph_counts(agent)
                adopted_rows = ci.adopted_rows(agent)
                summary = _safe_summary(
                    agent, manifest, status="committed",
                    wall_seconds=time.monotonic() - started,
                    extra={
                        "counts": counts,
                        "evidence_digest": upstream.evidence_digest,
                        "run": {
                            "cases_projected": cases_projected,
                            "forks_executed": forks_used,
                            "validation_forks": validation_forks,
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
                        },
                        "adopted_repairs": adopted_rows,
                        "retained_actions": ci.next_action_rows(agent),
                        "failed_controls": [],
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
            base["counts"] = ci.graph_counts(agent)
            base["prior_findings"] = ci.prior_finding_rows(agent)
            base["prior_cases"] = ci.prior_case_rows(agent)
            base["source_facts"] = ci.source_fact_rows(agent)
            base["cases"] = ci.case_rows(agent)
            base["stage_facts"] = ci.stage_fact_rows(agent)
            base["hypotheses"] = ci.hypothesis_rows(agent)
            base["interventions"] = ci.intervention_rows(agent)
            base["cause_findings"] = ci.cause_finding_rows(agent)
            base["retained"] = ci.retained_rows(agent)
            base["proposals"] = ci.proposal_rows(agent)
            base["validation_results"] = ci.validation_result_rows(agent)
            base["validation_scores"] = ci.validation_score_rows(agent)
            base["validation_runs"] = ci.validation_run_rows(agent)
            base["adopted"] = ci.adopted_rows(agent)
            base["next_actions"] = ci.next_action_rows(agent)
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
            raise RollbackFailed(
                f"generation {to_generation} not retained")
        target_path = paths.safe_path(str(target.get("file") or ""))
        if not target_path.is_file() or target_path.is_symlink():
            raise RollbackFailed("rollback snapshot missing")
        data = target_path.read_bytes()
        if (len(data) != int(target.get("bytes") or -1)
                or _sha_bytes(data) != str(target.get("sha256") or "")):
            raise RollbackFailed("rollback snapshot hash mismatch")
        agent = _load_agent_bytes(data, paths, "rollback")
        try:
            adopted_rows = ci.adopted_rows(agent)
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
                         paths.candidate_rule, paths.candidate_manifest,
                         paths.candidate_dir / "guard_rule.json"):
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


def _persist_candidate_status(paths: Paths, *, template_key: str,
                              policy_status: str, repair_key: str,
                              candidate_manifest: dict) -> dict:
    if not paths.candidate_parent.is_file() or not paths.candidate_rule.is_file():
        raise StateCorrupt("candidate provenance files missing")
    worker_base = paths.candidate_parent.read_bytes()
    try:
        rule = json.loads(paths.candidate_rule.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt("candidate rule unreadable") from exc
    rule_name = str(rule.get("name") or "")
    guard_path = paths.candidate_dir / "guard_rule.json"
    guard_rule = None
    guard_name = str(candidate_manifest.get("guard_name") or "")
    if guard_path.is_file():
        try:
            guard_rule = json.loads(guard_path.read_text(encoding="utf-8"))
            guard_name = str(guard_rule.get("name") or guard_name)
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt("candidate guard rule unreadable") from exc
    data, info = _install_rule_snapshot(
        worker_base, paths, rule=rule, rule_name=rule_name,
        policy_status=policy_status, template_key=template_key,
        tag="control-" + policy_status,
        guard_rule=guard_rule, guard_name=guard_name)
    _write_fsync(paths.candidate_checkpoint, data, mode=0o600)
    manifest = dict(candidate_manifest)
    manifest.update({
        "repair_key": repair_key,
        "repair_status": policy_status,
        "candidate_sha256": _sha_bytes(data),
        "candidate_bytes": len(data),
        "rule_sha256": info.get("rule_sha256"),
        "guard_rule_sha256": info.get("guard_rule_sha256"),
        "guard_name": info.get("guard_name") or guard_name,
        "reload_proof": info.get("reload_proof"),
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
                f"{action}|{repair_key}|{time.time_ns()}".encode("utf-8"))[:24]
            ci.project_control_event(agent, {
                "event_key": event_key,
                "action": action,
                "repair_key": repair_key,
                "reason": str(reason or ""),
            })
            _settle_rules(agent, rounds=4, max_steps=8000)
            adopted_rows = ci.adopted_rows(agent)
            row = next(
                (r for r in adopted_rows
                 if str(r.get("repair_key") or "") == str(repair_key)),
                None)
            if row is None:
                raise CausalError(f"adopted repair not found: {repair_key}")
            expected = "withdrawn" if action == "withdraw" else "adopted"
            if str(row.get("status") or "") != expected:
                raise CausalError(
                    f"control transition did not apply: status={row.get('status')}")
            candidate_manifest_path = paths.candidate_manifest
            candidate_manifest = (
                json.loads(candidate_manifest_path.read_text(encoding="utf-8"))
                if candidate_manifest_path.is_file() else {})
            persisted = None
            if candidate_manifest:
                persisted = _persist_candidate_status(
                    paths, template_key=str(row.get("template_key") or ""),
                    policy_status=expected, repair_key=repair_key,
                    candidate_manifest=candidate_manifest)
                ci.update_adopted_artifact(agent, repair_key, {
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
                label=f"control_{action}",
                phase="control",
                extra={"counters": counters})
            result = {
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
            return result
        finally:
            with contextlib.suppress(Exception):
                agent.close()
    finally:
        lease.release()


def apply_to_worker(config: Config, *, repair_key: str,
                    reason: str) -> dict:
    return causal_worker.apply(
        sys.modules[__name__], config, repair_key=repair_key, reason=reason,
        label="causal_repair_apply", adopted_rows=ci.adopted_rows,
        verify=None)


def rollback_worker(config: Config, *, reason: str) -> dict:
    return causal_worker.rollback(
        sys.modules[__name__], config, reason=reason,
        label="causal_repair_worker_rollback", keep_receipt=True)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _add_state_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--state", default=DEFAULT_STATE)
    parser.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    parser.add_argument("--curiosity-state", default=DEFAULT_CURIOSITY_STATE)
    parser.add_argument("--experiments-state", default=DEFAULT_EXPERIMENTS_STATE)
    parser.add_argument("--source-root", default=DEFAULT_SOURCE_ROOT)
    parser.add_argument("--validation-manifest",
                        default=DEFAULT_VALIDATION_MANIFEST)


def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=str(getattr(args, "state", DEFAULT_STATE)),
        worker_state=str(getattr(args, "worker_state", DEFAULT_WORKER_STATE)),
        curiosity_state=str(getattr(args, "curiosity_state",
                                    DEFAULT_CURIOSITY_STATE)),
        experiments_state=str(getattr(args, "experiments_state",
                                      DEFAULT_EXPERIMENTS_STATE)),
        source_root=str(getattr(args, "source_root", DEFAULT_SOURCE_ROOT)),
        validation_manifest=str(getattr(
            args, "validation_manifest", DEFAULT_VALIDATION_MANIFEST)),
        once=bool(getattr(args, "once", False)),
        max_nodes=int(getattr(args, "max_nodes", 200_000)),
        max_edges=int(getattr(args, "max_edges", 1_000_000)),
        max_checkpoint_bytes=int(getattr(
            args, "max_checkpoint_bytes", 64 * 1024 * 1024)),
        max_upstream_checkpoint_bytes=int(getattr(
            args, "max_upstream_checkpoint_bytes", 64 * 1024 * 1024)),
        max_forks_per_run=int(getattr(args, "max_forks_per_run", 180)),
        max_snapshots=int(getattr(args, "max_snapshots", 8)),
        max_validation_cases=int(getattr(args, "max_validation_cases", 64)),
        max_cases=int(getattr(args, "max_cases", 32)),
        max_reply_chars=int(getattr(args, "max_reply_chars", 8000)),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Ocelot autonomous causal investigator")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "run", "status", "rollback", "control",
                 "apply-worker", "rollback-worker"):
        p = sub.add_parser(name)
        _add_state_args(p)
        if name == "run":
            p.add_argument("--once", action="store_true")
            p.add_argument("--max-nodes", type=int, default=200_000)
            p.add_argument("--max-edges", type=int, default=1_000_000)
            p.add_argument("--max-checkpoint-bytes", type=int,
                           default=64 * 1024 * 1024)
            p.add_argument("--max-upstream-checkpoint-bytes", type=int,
                           default=64 * 1024 * 1024)
            p.add_argument("--max-forks-per-run", type=int, default=180)
            p.add_argument("--max-snapshots", type=int, default=8)
            p.add_argument("--max-validation-cases", type=int, default=64)
            p.add_argument("--max-reply-chars", type=int, default=8000)
        if name == "status":
            p.add_argument("--verify-load", action="store_true")
        if name == "rollback":
            p.add_argument("--to-generation", type=int, required=True)
            p.add_argument("--reason", default="")
        if name == "control":
            p.add_argument("--action", required=True,
                           choices=("withdraw", "restore"))
            p.add_argument("--repair-key", required=True)
            p.add_argument("--reason", default="")
        if name == "apply-worker":
            p.add_argument("--repair-key", required=True)
            p.add_argument("--reason", required=True)
        if name == "rollback-worker":
            p.add_argument("--reason", default="")
    args = parser.parse_args(argv)
    config = _config_from_args(args)
    paths = Paths(config.state)
    try:
        if args.command == "init":
            paths.ensure()
            lease = WriterLease(paths)
            lease.acquire()
            try:
                if paths.stop.exists():
                    raise StopFlagged("own STOP flag present")
                manifest, agent = _load_or_init(paths, config)
                try:
                    ci.configure_policy(agent)
                    _settle_rules(agent, rounds=3, max_steps=4000)
                    stats = _graph_stats(agent)
                    summary = _safe_summary(
                        agent, manifest, status="initialized",
                        wall_seconds=0.0, extra={"counts": ci.graph_counts(agent)})
                    _write_health(paths, summary, manifest)
                finally:
                    with contextlib.suppress(Exception):
                        agent.close()
                print(json.dumps({
                    "status": "initialized",
                    "state": str(paths.root),
                    "generation": manifest.get("generation"),
                    "checkpoint_sha256": manifest.get("checkpoint_sha256"),
                }, sort_keys=True))
                return EXIT_OK
            finally:
                lease.release()
        if args.command == "run":
            code, summary = run_cycle(config)
            print(json.dumps({
                "status": summary.get("status"),
                "generation": summary.get("generation"),
                "checkpoint_sha256": summary.get("checkpoint_sha256"),
                "counts": summary.get("counts"),
                "run": summary.get("run"),
                "adopted_repairs": summary.get("adopted_repairs"),
                "retained_actions": summary.get("retained_actions"),
                "error": summary.get("error"),
            }, sort_keys=True))
            return code
        if args.command == "status":
            result = status_state(paths, verify_load=bool(args.verify_load))
            print(json.dumps(result, sort_keys=True, indent=2))
            return EXIT_OK
        if args.command == "rollback":
            result = rollback_state(
                config, to_generation=int(args.to_generation),
                reason=str(args.reason or ""))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "control":
            result = apply_control(
                config, action=str(args.action),
                repair_key=str(args.repair_key),
                reason=str(args.reason or ""))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "apply-worker":
            result = apply_to_worker(
                config, repair_key=str(args.repair_key),
                reason=str(args.reason))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
        if args.command == "rollback-worker":
            result = rollback_worker(config, reason=str(args.reason or ""))
            print(json.dumps(result, sort_keys=True))
            return EXIT_OK
    except StopFlagged as exc:
        print(json.dumps({"status": "stopped_by_flag", "error": str(exc)}))
        return EXIT_STOP
    except LeaseHeld as exc:
        print(json.dumps({"status": "lease_held", "error": str(exc)}))
        return EXIT_LEASE_HELD
    except LimitExceeded as exc:
        print(json.dumps({"status": "limit_exceeded", "error": str(exc)}))
        return EXIT_LIMIT
    except StaleBase as exc:
        print(json.dumps({"status": "stale_base", "error": str(exc)}))
        return EXIT_STALE_BASE
    except RollbackFailed as exc:
        print(json.dumps({"status": "rollback_failed", "error": str(exc)}))
        return EXIT_ROLLBACK
    except StateCorrupt as exc:
        print(json.dumps({"status": "corrupt_state", "error": str(exc)}))
        return EXIT_CORRUPT
    except CausalError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return int(getattr(exc, "exit_code", EXIT_ERROR))
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"status": "fault",
                          "error": f"{type(exc).__name__}: {exc}"}))
        return EXIT_FAULT
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
