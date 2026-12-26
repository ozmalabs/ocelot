#!/usr/bin/env python3
"""Standalone unattended, teacher-free Ocelot local-learning worker.

Only mechanical host I/O lives here: a protected state directory, durable
evidence intake with an explicit schema/provenance and idempotent event keys,
an exclusive single-writer lease, fsync-atomic checkpoint+cursor commits,
bounded retention/limits with fail-closed STOP, heartbeat/health, verified
snapshot rollback, and disposable checkpoint forks that run the validation
world adapter on graph-minted replay requests.

All agent decisions (gap pursuit / distinguishing observation request,
outcome linkage, proposal, replay request, pass/fail recording, adoption,
rejection, pending recovery and query release) are graph data/rules in
``seeds/local_cue_category_learning.json`` and
``seeds/local_cue_worker_control.json``. No Qwen teacher transport, network
call or host action is implemented or invoked by this worker.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import signal
import socket
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.local_lesson_learning import bounded_turn  # noqa: E402
from domains.local_cue_category_learning import (  # noqa: E402
    EVALUATOR_ID,
    OPERATION,
    POLICY_TYPE as CUE_POLICY_TYPE,
    _counts,
    _proposition_rows,
    _query_for_message,
    _reply_proposition_ids,
    _set_eval_policies,
    observe_outcome,
)
from domains.local_role_scope_learning import (  # noqa: E402
    POLICY_TYPE as ROLE_POLICY_TYPE,
)
from domains.local_signal_learning import (  # noqa: E402
    POLICY_TYPE as SIGNAL_POLICY_TYPE,
    observe_concern as observe_local_concern,
    observe_correction as observe_local_correction,
    observe_independent_outcome,
    observe_turn_observation,
    signal_model_counts,
)
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

# Pin the local-learning anchors independently of the daemon profile. Situation
# reasoning and its cues are outside this worker's replay and storage contract.
# WorldAdapter still resolves dependencies from the seed manifests.
SEEDS = tuple(CORE_SEEDS) + (
    "communication_causal_retrieval",
    "communication_causal_identity_binding",
    "communication_causal_evidence_promotion",
    "communication_correction_reply",
    "communication_intent_arbitration",
    "communication_reported_content_recall",
    "communication_standalone_assertion_reply",
    "communication_social_reply",
    "comprehend_instruction",
    "composer_dispatch",
    "conversation_attachment_reply",
    "conversation_attachment_route",
    "conversation_capability_reply",
    "conversation_capability_route",
    "conversation_deliberation_phase4a",
    "conversation_elaborate",
    "conversation_grice",
    "conversation_honest_floor",
    "conversation_reply",
    "conversation_reply_flag",
    "conversation_self_concern",
    "conversation_self_reply",
    "conversation_steering",
    "conversation_topic_reply",
    "conversation_topic_route",
    "conversation_topic_span",
    "conversation_topic_tracking",
    "code_write_gap",
    "code_write_constructions",
    "code_write_request_cues",
    "first_person_routing",
    "gap_awareness",
    "inference_affordances",
    "instruction_understanding",
    "self_curriculum_teacher_dispatch",
    "temporal_event_pair_followup",
    "qwen_program_learning",
    "interlocutor_shapes",
    "interlocutor_trust",
    "minting_recurrence_ledger",
    "conceptualizer",
    "self_processes",
    "speech_act_classify",
    "topic_search",
    "topic_search_verify",
    "topic_sync_ground",
    "wordnet_common_objects",
    "vocabulary_base_en",
    "self_account_reply",
    "improvement_integrity",
    "self_promotion",
    "variation_ops",
    "instruction_repair_retry",
    "adoption_safety",
    "self_optimisation",
    "conversation_experiment",
    "comprehension_health",
    "unanswered_gap",
    "reply_feedback_gap",
    "reply_fix_gap_resolve",
    "unanswered_teacher_escalation",
    "family_programs",
    "operator_authorship",
    "criterion_proposals",
    "consolidation_scheduler",
    "local_lesson_learning",
    "local_role_learning",
    "local_cue_category_learning",
    "local_cue_worker_control",
    "local_conversation_signal_learning",
)

EVIDENCE_SCHEMA = "ocelot.local_evidence.v1"
COMMIT_SCHEMA = "ocelot.independent_worker_commit.v1"
DEFAULT_MAX_CHECKPOINT_BYTES = 64 * 1024 * 1024
HEALTH_SCHEMA = "ocelot.independent_worker_health.v1"
LEASE_SCHEMA = "ocelot.independent_worker_lease.v1"
OBSERVATION_REQUEST_SCHEMA = "ocelot.local_observation_request.v1"
REPLY_SCHEMA = "ocelot.local_reply.v1"
REJECTED_SCHEMA = "ocelot.local_evidence_rejection.v1"
ROLLBACK_SCHEMA = "ocelot.independent_worker_rollback.v1"
DISCRIMINATING_REQUEST_SCHEMA = "ocelot.local_discriminating_request.v1"

DEFAULT_STATE = (
    os.environ.get("OCELOT_WORKER_STATE")
    or str(Path.home() / ".local/state/ocelot-independent-worker")
)

EXIT_OK = 0
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5
EXIT_ROLLBACK = 6
EXIT_FAULT = 70


class WorkerError(RuntimeError):
    exit_code = 1


class LeaseHeld(WorkerError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(WorkerError):
    exit_code = EXIT_CORRUPT


class StopFlagged(WorkerError):
    exit_code = EXIT_STOP


class LimitExceeded(WorkerError):
    exit_code = EXIT_LIMIT


class RollbackFailed(WorkerError):
    exit_code = EXIT_ROLLBACK


class FaultInjected(WorkerError):
    exit_code = EXIT_FAULT


# ---------------------------------------------------------------------------
# Mechanical filesystem helpers
# ---------------------------------------------------------------------------

def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
        with os.fdopen(fd, "wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(str(tmp), str(path))
        _fsync_dir(path.parent)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


def _atomic_write_json(path: Path, obj: Any) -> None:
    _write_fsync(path, (json.dumps(
        obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
            "utf-8"))


def _append_line_fsync(path: Path, obj: Any, *, max_bytes: int | None = None,
                       mode: int = 0o600) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(obj, sort_keys=True, ensure_ascii=False) + "\n").encode(
        "utf-8")
    if max_bytes is not None:
        existing = path.stat().st_size if path.exists() else 0
        if existing + len(line) > max_bytes:
            raise LimitExceeded(
                f"append to {path.name} would exceed bound {max_bytes}")
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_APPEND, mode)
    try:
        os.write(fd, line)
        os.fsync(fd)
    finally:
        os.close(fd)
    return len(line)


def _read_jsonl_keys(path: Path, key_field: str) -> set[str]:
    keys: set[str] = set()
    if not path.exists():
        return keys
    try:
        with path.open("rb") as f:
            for raw in f:
                if not raw.strip():
                    continue
                try:
                    obj = json.loads(raw.decode("utf-8"))
                except Exception:
                    continue
                if isinstance(obj, dict):
                    value = obj.get(key_field) or obj.get("record_key")
                    if isinstance(value, str) and value:
                        keys.add(value)
    except OSError:
        pass
    return keys


@dataclass
class Paths:
    root: Path

    def __post_init__(self) -> None:
        self.root = self.root.expanduser().resolve()

    @property
    def stop(self) -> Path:
        return self.root / "STOP"

    @property
    def lock(self) -> Path:
        return self.root / "worker.lock"

    @property
    def lease(self) -> Path:
        return self.root / "lease.json"

    @property
    def health(self) -> Path:
        return self.root / "health.json"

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
    def inbox(self) -> Path:
        return self.inbox_dir / "evidence.jsonl"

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
    def replies(self) -> Path:
        return self.outbox_dir / "replies.jsonl"

    @property
    def discriminating_requests(self) -> Path:
        return self.outbox_dir / "discriminating_requests.jsonl"

    def ensure(self) -> None:
        if self.root.is_symlink():
            raise StateCorrupt("state directory must not be a symlink")
        self.root.mkdir(parents=True, exist_ok=True)
        if self.root.is_symlink() or not self.root.is_dir():
            raise StateCorrupt("state path is not a protected directory")
        os.chmod(self.root, 0o700)
        for directory in (self.checkpoints, self.inbox_dir, self.outbox_dir,
                          self.history):
            directory.mkdir(parents=True, exist_ok=True)
            if directory.is_symlink():
                raise StateCorrupt(f"subdirectory must not be symlink: "
                                   f"{directory.name}")
            os.chmod(directory, 0o700)
        if not self.inbox.exists():
            fd = os.open(str(self.inbox), os.O_WRONLY | os.O_CREAT, 0o600)
            os.close(fd)
            _fsync_dir(self.inbox_dir)
        os.chmod(self.inbox, 0o600)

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
    interval: float = 1.0
    once: bool = False
    max_cycles: int | None = None
    max_events_per_cycle: int = 64
    max_nodes: int = 200_000
    max_checkpoint_bytes: int = DEFAULT_MAX_CHECKPOINT_BYTES
    max_inbox_bytes: int = 16 * 1024 * 1024
    max_outbox_bytes: int = 8 * 1024 * 1024
    max_rejected_bytes: int = 4 * 1024 * 1024
    max_snapshots: int = 8
    max_ledger_keys: int = 4096
    max_validation_cases: int = 256
    max_receipts: int = 512
    fault: str | None = None
    deny_network: bool = False


# ---------------------------------------------------------------------------
# Lease / health / outbox helpers
# ---------------------------------------------------------------------------

class WriterLease:
    """Exclusive non-blocking flock + lease record for one writer only."""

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
                f"another worker holds {self.paths.lock}") from exc
        except BaseException:
            os.close(fd)
            raise
        try:
            os.fchmod(fd, 0o600)
            _atomic_write_json(self.paths.lease, {
                "schema": LEASE_SCHEMA,
                "active": True,
                "pid": os.getpid(),
                "host": socket.gethostname(),
                "acquired_at": _now_iso(),
                "state_dir": str(self.paths.root),
            })
        except BaseException:
            # __exit__ does not run if acquisition itself fails.
            os.close(fd)
            raise
        self.fd = fd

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
    """Probe the lease without taking it for the lifetime of a status call."""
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


def _write_health(paths: Paths, payload: dict) -> None:
    _atomic_write_json(paths.health, payload)


# ---------------------------------------------------------------------------
# Graph helpers (all mechanical reads/writes; no decisions)
# ---------------------------------------------------------------------------

def configure_worker_policies(agent: Any) -> None:
    """Set the mechanical run profile: cue-category learner enabled, teacher
    and unrelated learning policies disabled. No agent choice is made here."""
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    for node in list(agent.s.nodes(CUE_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", 1.0)
            agent.inner.set_attr(node, "enabled", 1.0)
    for node in list(agent.s.nodes(SIGNAL_POLICY_TYPE)):
        if agent.s.has_node(node):
            agent.inner.set_attr(node, "observe", 1.0)
            agent.inner.set_attr(node, "enabled", 1.0)
    for node_type in (ROLE_POLICY_TYPE, "LessonOriginationPolicy",
                      "LocalRelationLearningPolicy",
                      "ConsolidationSchedulerPolicy"):
        for node in list(agent.s.nodes(node_type)):
            if agent.s.has_node(node):
                agent.inner.set_attr(node, "observe", 0.0)
                agent.inner.set_attr(node, "enabled", 0.0)


def _settle_rules(agent: Any, *, rounds: int = 8,
                  max_steps: int = 4000) -> int:
    total = 0
    for _ in range(rounds):
        steps = int(agent.inner.run_rules(max_steps=max_steps))
        total += steps
        if steps == 0:
            break
    return total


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


def _graph_model_counts(agent: Any) -> dict:
    def count_type(kind: str) -> int:
        try:
            return len([n for n in agent.s.nodes(kind) if agent.s.has_node(n)])
        except Exception:
            return 0

    def count_where(kind: str, predicate) -> int:
        out = 0
        try:
            for node in agent.s.nodes(kind):
                if agent.s.has_node(node) and predicate(
                        agent.s.node(node)["attrs"]):
                    out += 1
        except Exception:
            pass
        return out

    return {
        "statements": count_type("LocalCueStatement"),
        "queries": count_type("LocalCueQuery"),
        "sources": count_type("LocalCueSource"),
        "gaps": count_type("LocalCueGap"),
        "outcomes": count_type("LocalCueOutcome"),
        "observed_roles": count_type("LocalCueObservedRole"),
        "proposals": count_type("LocalCueCategoryProposal"),
        "lessons": count_where(
            "LessonCandidate",
            lambda a: a.get("lesson_kind") == "local_cue_category_binding"),
        "bindings": count_where(
            "LearnedInstructionConstruction",
            lambda a: a.get("operation") == OPERATION),
        "links": count_type("LocalCueAttributionLink"),
        "propositions": count_where(
            "Proposition",
            lambda a: a.get("provenance") == "local_cue_category_binding"),
        "observation_requests": count_type("LocalCueObservationRequest"),
        "pending_observation_requests": count_where(
            "LocalCueObservationRequest",
            lambda a: a.get("status") == "pending"),
        "observation_rejections": count_type("LocalCueEvidenceRejection"),
        "replay_requests": count_type("LocalReplayRequest"),
        "pending_replay_requests": count_where(
            "LocalReplayRequest",
            lambda a: a.get("status") == "pending_replay"),
        "resolved_replay_requests": count_where(
            "LocalReplayRequest",
            lambda a: str(a.get("status") or "").startswith("resolved")),
        "replay_witnesses": count_type(
            "IndependentConstructionReplayWitness"),
        "lesson_replays": count_type("LessonReplay"),
        "evidence_receipts": count_type("LocalEvidenceReceipt"),
        "teacher_requests": count_type("TeacherRequest"),
        "teacher_evidence": count_type("TeacherEvidence"),
        "host_actions": count_type("HostAction"),
        **signal_model_counts(agent),
    }


def _proposal_attrs(agent: Any, proposal_node: Any) -> dict:
    if not agent.s.has_node(proposal_node):
        return {}
    return dict(agent.s.node(proposal_node)["attrs"])


def _role_category_map(agent: Any) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for node in agent.s.nodes("CueRoleCategory"):
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        kind = str(attrs.get("outcome_kind") or "")
        if not kind:
            continue
        out.setdefault(kind, []).append({
            "node_id": int(getattr(node, "value", node)),
            "name": str(attrs.get("name") or ""),
            "match_surface": str(attrs.get("match_surface") or ""),
            "relation_role": str(attrs.get("relation_role") or ""),
            "proposition_predicate": str(
                attrs.get("proposition_predicate") or ""),
            "commitment": str(attrs.get("commitment") or ""),
            "outcome_kind": kind,
        })
    return out


# ---------------------------------------------------------------------------
# Commit / verify / initialize / rollback
# ---------------------------------------------------------------------------

def _initial_counters() -> dict:
    return {
        "cycles": 0,
        "turns_ingested": 0,
        "outcomes_ingested": 0,
        "corrections_ingested": 0,
        "concerns_ingested": 0,
        "validation_cases_ingested": 0,
        "evidence_accepted": 0,
        "evidence_duplicates": 0,
        "evidence_rejected": 0,
        "commits": 0,
        "replay_requests_resolved": 0,
        "observation_requests_emitted": 0,
        "discriminating_requests_emitted": 0,
        "replies_emitted": 0,
        "receipts_pruned": 0,
        "qwen_teacher_calls_attempted": 0,
        "model_calls_attempted": 0,
        "rollbacks": 0,
    }


def _validate_commit_manifest(manifest: Any) -> dict:
    if not isinstance(manifest, dict):
        raise StateCorrupt("commit manifest is not an object")
    if manifest.get("schema") != COMMIT_SCHEMA:
        raise StateCorrupt("commit manifest schema mismatch")
    for key in ("generation", "active_checkpoint", "checkpoint_sha256",
                "cursor", "ledger", "validation_cases", "counters",
                "snapshots"):
        if key not in manifest:
            raise StateCorrupt(f"commit manifest missing {key}")
    if not isinstance(manifest.get("snapshots"), list):
        raise StateCorrupt("snapshots must be a list")
    cursor = manifest.get("cursor")
    if not isinstance(cursor, dict) or not isinstance(
            cursor.get("offset"), int) or cursor["offset"] < 0:
        raise StateCorrupt("invalid cursor")
    return manifest


def _load_commit(paths: Paths) -> dict | None:
    if not paths.commit.exists():
        return None
    try:
        raw = paths.commit.read_text(encoding="utf-8")
        manifest = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"commit manifest unreadable: {exc}") from exc
    return _validate_commit_manifest(manifest)


def _check_checkpoint_size(path: Path, limit: int) -> int:
    size = path.stat().st_size
    if size > limit:
        raise LimitExceeded(
            f"checkpoint {size} bytes exceeds max_checkpoint_bytes {limit}")
    return size


def _verify_checkpoint(paths: Paths, manifest: dict, *, load: bool = True,
                       max_checkpoint_bytes: int = DEFAULT_MAX_CHECKPOINT_BYTES
                       ) -> Any | None:
    rel = str(manifest.get("active_checkpoint") or "")
    if not rel:
        raise StateCorrupt("active_checkpoint missing")
    path = paths.safe_path(rel)
    if not path.is_file():
        raise StateCorrupt(f"checkpoint missing: {rel}")
    _check_checkpoint_size(path, max_checkpoint_bytes)
    actual = _sha_file(path)
    expected = str(manifest.get("checkpoint_sha256") or "")
    if actual != expected:
        raise StateCorrupt(
            f"checkpoint sha256 mismatch: expected {expected}, got {actual}")
    if "checkpoint_bytes" in manifest:
        if path.stat().st_size != int(manifest["checkpoint_bytes"]):
            raise StateCorrupt("checkpoint size mismatch")
    if not load:
        return None
    try:
        agent = WorldAdapter.load(str(path))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(f"checkpoint load failed: {exc}") from exc
    configure_worker_policies(agent)
    try:
        rule_count = len(agent.inner.export_rules())
        expected_rules = (manifest.get("graph") or {}).get("rules")
        if expected_rules is not None and int(expected_rules) != int(
                rule_count):
            agent.close()
            raise StateCorrupt(
                f"rule count mismatch: expected {expected_rules}, got "
                f"{rule_count}")
    except StateCorrupt:
        raise
    except Exception:
        pass
    return agent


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
    return removed


def snapshot_counts(snapshot: dict) -> dict[str, int]:
    """Read worker flat counts or legacy investigator graph counts."""
    if not isinstance(snapshot, dict):
        raise RollbackFailed("invalid snapshot")
    fields = ("nodes", "edges", "rules")
    sources = [snapshot] if any(k in snapshot for k in fields) else []
    if "graph" in snapshot:
        sources.append(snapshot["graph"])
    counts = {}
    for source in sources:
        if not isinstance(source, dict) or any(
                type(source.get(k)) is not int or source[k] < 0 for k in fields):
            raise RollbackFailed("invalid snapshot graph counts")
        if counts and any(counts[k] != source[k] for k in fields):
            raise RollbackFailed("conflicting snapshot graph counts")
        counts = {k: source[k] for k in fields}
    if not counts:
        raise RollbackFailed("missing snapshot graph counts")
    return counts


def _snapshot_entry(manifest: dict) -> dict:
    return {
        "generation": int(manifest["generation"]),
        "phase": str(manifest.get("phase") or ""),
        "label": str(manifest.get("label") or ""),
        "file": str(manifest["active_checkpoint"]),
        "sha256": str(manifest["checkpoint_sha256"]),
        "bytes": int(manifest.get("checkpoint_bytes") or 0),
        **snapshot_counts(manifest),
        "created_at": str(manifest.get("updated_at") or _now_iso()),
    }


def _fault(config: Config | None, point: str) -> None:
    if config is not None and config.fault == point:
        os._exit(EXIT_FAULT)


def _commit_generation(agent: Any, paths: Paths, state: dict, *,
                       phase: str, cursor: dict, ledger: dict,
                       validation_cases: list[dict], counters: dict,
                       config: Config, label: str = "") -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present before commit")
    stats = _graph_stats(agent)
    if stats["nodes"] > config.max_nodes:
        raise LimitExceeded(
            f"node count {stats['nodes']} exceeds max_nodes "
            f"{config.max_nodes}")
    generation = int(state.get("generation") or 0) + 1
    filename = f"gen-{generation:06d}.save"
    final_path = paths.checkpoints / filename
    tmp_path = paths.checkpoints / (
        f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
    # WorldAdapter.save writes the JSON checkpoint; fsync makes it durable
    # before the single atomic commit-manifest publish (cursor + checkpoint).
    try:
        agent.save(str(tmp_path))
        with tmp_path.open("rb") as f:
            os.fsync(f.fileno())
        size = _check_checkpoint_size(tmp_path, config.max_checkpoint_bytes)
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
    now = _now_iso()
    next_manifest = {k: v for k, v in state.items()
                     if not str(k).startswith("_")}
    next_manifest.update({
        "schema": COMMIT_SCHEMA,
        "generation": generation,
        "phase": phase,
        "label": label,
        "updated_at": now,
        "active_checkpoint": paths.rel(final_path),
        "checkpoint_sha256": digest,
        "checkpoint_bytes": size,
        "graph": stats,
        "cursor": dict(cursor),
        "ledger": ledger,
        "validation_cases": validation_cases,
        "counters": counters,
    })
    snapshots = list(state.get("snapshots") or [])
    next_manifest["snapshots"] = snapshots  # populated after manifest draft
    entry = _snapshot_entry(next_manifest)
    snapshots.append(entry)
    pruned: list[str] = []
    keep = max(2, int(config.max_snapshots))
    while len(snapshots) > keep:
        dropped = snapshots.pop(0)
        dropped_file = str(dropped.get("file") or "")
        if dropped_file and dropped_file != next_manifest["active_checkpoint"]:
            pruned.append(dropped_file)
    next_manifest["snapshots"] = snapshots
    # Persist the previous commit manifest for bounded audit history.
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
    for old in files[:-keep]:
        with contextlib.suppress(OSError):
            old.unlink()


def initialize_state(paths: Paths, config: Config) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing initialization")
    existing = _load_commit(paths)
    if existing is not None:
        _check_checkpoint_size(paths.safe_path(existing["active_checkpoint"]),
                               config.max_checkpoint_bytes)
        if (existing.get("graph") or {}).get("nodes", 0) > config.max_nodes:
            raise LimitExceeded("existing checkpoint exceeds max_nodes")
        return existing
    agent = WorldAdapter(seeds=SEEDS)
    try:
        configure_worker_policies(agent)
        _settle_rules(agent)
        return _commit_generation(
            agent, paths, {}, phase="baseline", label="initial_seed_boot",
            cursor={"offset": 0, "line_count": 0},
            ledger={"next_seq": 1, "applied": {}}, validation_cases=[],
            counters=_initial_counters(), config=config)
    finally:
        agent.close()


SIGNAL_SEED_ID = "local_conversation_signal_learning"
SIGNAL_SEED_PROBE_RULE = "lsc_request_observation_for_residual"
MIGRATION_SCHEMA = "ocelot.independent_worker_migration.v1"


def _exported_rule_names(agent: Any) -> set[str]:
    names: set[str] = set()
    try:
        for rule in agent.inner.export_rules():
            if isinstance(rule, dict) and rule.get("name"):
                names.add(str(rule["name"]))
    except Exception:
        pass
    return names


def _missing_signal_seed(agent: Any) -> bool:
    return SIGNAL_SEED_PROBE_RULE not in _exported_rule_names(agent)


def _load_or_init(paths: Paths, config: Config) -> tuple[dict, Any]:
    manifest = _load_commit(paths)
    if manifest is None:
        manifest = initialize_state(paths, config)
    else:
        _validate_commit_manifest(manifest)
    agent = _verify_checkpoint(paths, manifest, max_checkpoint_bytes=config.max_checkpoint_bytes)
    _cleanup_orphans(paths, manifest)
    if _missing_signal_seed(agent):
        agent.close()
        raise StateCorrupt(
            f"checkpoint is missing required seed {SIGNAL_SEED_ID}; "
            "run `ocelot_independent_worker.py migrate --state <STATE>` "
            "before starting the worker")
    return manifest, agent


def rollback_state(paths: Paths, *, to_generation: int,
                   config: Config, reason: str = "",
                   expected_current_generation: int | None = None,
                   expected_current_sha256: str | None = None,
                   expected_target_sha256: str | None = None) -> dict:
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing rollback")
    paths.ensure()
    with WriterLease(paths):
        if paths.stop.exists():
            raise StopFlagged("STOP flag present; refusing rollback")
        manifest = _load_commit(paths)
        if manifest is None:
            raise RollbackFailed("no committed state to roll back")
        if (expected_current_generation is not None and
                manifest["generation"] != expected_current_generation):
            raise RollbackFailed("current generation mismatch")
        if expected_current_sha256 is not None:
            if manifest["checkpoint_sha256"] != expected_current_sha256:
                raise RollbackFailed("current checkpoint sha256 mismatch")
            try:
                _verify_checkpoint(paths, manifest, load=False,
                                   max_checkpoint_bytes=config.max_checkpoint_bytes)
            except (StateCorrupt, LimitExceeded, OSError, ValueError, TypeError) as exc:
                raise RollbackFailed(f"current checkpoint verification failed: {exc}") from exc
        target = None
        for snap in manifest.get("snapshots") or []:
            if int(snap.get("generation") or -1) == int(to_generation):
                target = snap
                break
        if target is None:
            raise RollbackFailed(
                f"snapshot generation {to_generation} is not retained; "
                f"available={[s.get('generation') for s in manifest.get('snapshots') or []]}")
        tpath = paths.safe_path(str(target["file"]))
        if not tpath.is_file():
            raise RollbackFailed(f"snapshot checkpoint missing: {target['file']}")
        actual_sha = _sha_file(tpath)
        if actual_sha != str(target["sha256"]):
            raise RollbackFailed("snapshot checkpoint sha256 mismatch")
        if expected_target_sha256 is not None and actual_sha != expected_target_sha256:
            raise RollbackFailed("target checkpoint sha256 mismatch")
        if tpath.stat().st_size > config.max_checkpoint_bytes:
            raise RollbackFailed("snapshot exceeds max_checkpoint_bytes")
        expected_counts = snapshot_counts(target)
        try:
            verify_agent = WorldAdapter.load(str(tpath))
            try:
                stats = _graph_stats(verify_agent)
            finally:
                verify_agent.close()
        except Exception as exc:  # noqa: BLE001
            raise RollbackFailed(f"snapshot checkpoint did not load: {exc}") from exc
        if expected_counts != stats:
            raise RollbackFailed("snapshot graph counts differ from manifest")
        if stats["nodes"] > config.max_nodes:
            raise RollbackFailed("snapshot exceeds max_nodes")
        # Build new generation from verified snapshot graph, preserving the
        # CURRENT durable intake cursor/ledger so already-consumed evidence is
        # not silently replayed to undo the rollback.
        new_generation = int(manifest["generation"]) + 1
        filename = f"gen-{new_generation:06d}.save"
        final_path = paths.checkpoints / filename
        source_bytes = tpath.read_bytes()
        digest = _sha_bytes(source_bytes)
        if digest != actual_sha:
            raise RollbackFailed("snapshot changed during rollback")
        _write_fsync(final_path, source_bytes)
        if _sha_file(final_path) != digest:
            raise RollbackFailed("copied rollback checkpoint hash mismatch")
        new_manifest = dict(manifest)
        counters = dict(manifest.get("counters") or {})
        counters["rollbacks"] = int(counters.get("rollbacks") or 0) + 1
        counters["commits"] = int(counters.get("commits") or 0) + 1
        new_manifest.update({
            "schema": COMMIT_SCHEMA,
            "generation": new_generation,
            "phase": "rollback",
            "label": f"rollback_to_gen_{to_generation}",
            "updated_at": _now_iso(),
            "active_checkpoint": paths.rel(final_path),
            "checkpoint_sha256": digest,
            "checkpoint_bytes": len(source_bytes),
            "graph": stats,
            "counters": counters,
            "rollback": {
                "target_generation": int(to_generation),
                "target_sha256": actual_sha,
                "target_file": str(target["file"]),
                "verified_load": True,
                "verified_sha256": True,
                "preserved_cursor": dict(manifest.get("cursor") or {}),
                "reason": reason,
                "at": _now_iso(),
            },
        })
        snapshots = list(manifest.get("snapshots") or [])
        entry = _snapshot_entry(new_manifest)
        snapshots.append(entry)
        pruned: list[str] = []
        keep = max(2, int(config.max_snapshots))
        while len(snapshots) > keep:
            dropped = snapshots.pop(0)
            dfile = str(dropped.get("file") or "")
            if dfile and dfile != new_manifest["active_checkpoint"]:
                pruned.append(dfile)
        new_manifest["snapshots"] = snapshots
        if paths.stop.exists():
            raise StopFlagged("STOP flag present before rollback publish")
        with contextlib.suppress(Exception):
            hist = paths.history / (
                f"commit-gen-{int(manifest['generation']):06d}.json")
            _write_fsync(hist, paths.commit.read_bytes())
        _atomic_write_json(paths.commit, new_manifest)
        for rel in pruned:
            with contextlib.suppress(OSError):
                paths.safe_path(rel).unlink()
        _cleanup_history(paths, keep)
        return {
            "schema": ROLLBACK_SCHEMA,
            "state_dir": str(paths.root),
            "rollback": new_manifest["rollback"],
            "new_generation": new_generation,
            "new_checkpoint": new_manifest["active_checkpoint"],
            "new_checkpoint_sha256": digest,
            "graph": stats,
            "cursor_preserved": new_manifest.get("cursor"),
            "snapshots_retained": [
                {"generation": s.get("generation"), "phase": s.get("phase"),
                 "sha256": s.get("sha256"), "file": s.get("file")}
                for s in snapshots],
        }


def migrate_state(paths: Paths, *, allow_nonclean: bool = False,
                  config: Config | None = None) -> dict:
    """Isolated, idempotent migration for an existing worker state.

    Clean gen1 state (baseline generation, empty cursor/ledger, zero consumed
    evidence) is the supported production migration case.  The migration loads
    the committed checkpoint, installs the missing graph-native signal seed,
    enables its mechanical policy, settles rules and commits a new generation
    while preserving the cursor, ledger, validation cases and counters.
    """
    config = config or Config(state=paths.root)
    if paths.stop.exists():
        raise StopFlagged("STOP flag present; refusing migration")
    with WriterLease(paths):
        manifest = _load_commit(paths)
        if manifest is None:
            raise StateCorrupt("no committed worker state to migrate")
        _validate_commit_manifest(manifest)
        counters = dict(manifest.get("counters") or {})
        cursor = dict(manifest.get("cursor") or {})
        ledger = dict(manifest.get("ledger") or {})
        clean = (
            int(manifest.get("generation") or 0) == 1
            and int(cursor.get("offset") or 0) == 0
            and int(cursor.get("line_count") or 0) == 0
            and not (ledger.get("applied") or {})
            and int(counters.get("evidence_accepted") or 0) == 0
            and int(counters.get("turns_ingested") or 0) == 0
            and int(counters.get("outcomes_ingested") or 0) == 0
            and len(manifest.get("validation_cases") or []) == 0
        )
        agent = _verify_checkpoint(paths, manifest, max_checkpoint_bytes=config.max_checkpoint_bytes)
        try:
            installed = False
            if _missing_signal_seed(agent):
                if not clean and not allow_nonclean:
                    raise StateCorrupt(
                        "state is not clean gen1; refusing migration without "
                        "--allow-nonclean")
                from substrate.seed_loader import manifest_for
                seed_manifest = manifest_for(SIGNAL_SEED_ID)
                agent.inner.load_seed_manifest(seed_manifest, agent.agent)
                installed = True
            configure_worker_policies(agent)
            _settle_rules(agent)
            before = {
                "generation": int(manifest.get("generation") or 0),
                "phase": manifest.get("phase"),
                "graph": manifest.get("graph"),
            }
            if not installed and not _missing_signal_seed(agent):
                # Already migrated (rules present); policy flags were applied
                # in-memory only. Commit only when policy actually changed.
                changed = False
                for node in list(agent.s.nodes(SIGNAL_POLICY_TYPE)):
                    if not agent.s.has_node(node):
                        continue
                    attrs = agent.s.node(node)["attrs"]
                    if float(attrs.get("observe") or 0.0) != 1.0 or \
                            float(attrs.get("enabled") or 0.0) != 1.0:
                        changed = True
                if not changed:
                    return {
                        "schema": MIGRATION_SCHEMA,
                        "status": "already_migrated",
                        "state_dir": str(paths.root),
                        "generation": before["generation"],
                        "graph": before["graph"],
                        "clean_before": clean,
                    }
            new_counts = dict(counters)
            new_counts["commits"] = int(new_counts.get("commits") or 0) + 1
            new_manifest = _commit_generation(
                agent, paths, manifest, phase="migration",
                cursor=cursor, ledger=ledger,
                validation_cases=list(manifest.get("validation_cases") or []),
                counters=new_counts, config=config,
                label="install_local_conversation_signal_seed")
            # Verify the new checkpoint loads before reporting success.
            verify_agent = _verify_checkpoint(
                paths, new_manifest, max_checkpoint_bytes=config.max_checkpoint_bytes)
            try:
                verify_graph = _graph_stats(verify_agent)
            finally:
                verify_agent.close()
            return {
                "schema": MIGRATION_SCHEMA,
                "status": "migrated",
                "state_dir": str(paths.root),
                "seed_installed": installed,
                "seed_id": SIGNAL_SEED_ID,
                "clean_before": clean,
                "before": before,
                "generation": new_manifest["generation"],
                "phase": new_manifest.get("phase"),
                "checkpoint": new_manifest.get("active_checkpoint"),
                "checkpoint_sha256": new_manifest.get("checkpoint_sha256"),
                "graph": verify_graph,
                "cursor_preserved": new_manifest.get("cursor"),
                "ledger_preserved": (new_manifest.get("ledger") or {}).get(
                    "applied") == (manifest.get("ledger") or {}).get(
                        "applied"),
                "counters_preserved_except_commit": {
                    k: v for k, v in new_counts.items() if k != "commits"},
            }
        finally:
            with contextlib.suppress(Exception):
                agent.close()


# ---------------------------------------------------------------------------
# Durable evidence intake (schema, validation, idempotent event keys)
# ---------------------------------------------------------------------------

def _rejection(row: dict, reason: str) -> dict:
    raw = row["raw"]
    return {
        "schema": REJECTED_SCHEMA,
        "stream_id": row["stream_id"],
        "offset": row["offset"],
        "line": row["line"],
        "raw_sha256": _sha_bytes(raw),
        "reason": reason,
        "preview": raw[:200].decode("utf-8", "replace"),
        "rejected_at": _now_iso(),
    }


def _publish_rejections(paths: Paths, config: Config, records: list[dict]) -> None:
    """Publish one bounded batch under WriterLease, even on intake retry."""
    if not records:
        return
    path = paths.rejected
    old = b""
    if path.exists():
        if path.stat().st_size > config.max_rejected_bytes:
            raise LimitExceeded("rejection log exceeds max_rejected_bytes")
        old = path.read_bytes()
    # Legacy records predate stream IDs; associate them with the existing inbox.
    def key(record: dict) -> tuple:
        return (record.get("stream_id", records[0]["stream_id"]),
                record["offset"], record["raw_sha256"])

    try:
        seen = {key(json.loads(line)) for line in old.splitlines() if line.strip()}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise StateCorrupt(f"invalid rejection log: {exc}") from exc
    added = bytearray()
    for record in records:
        identity = key(record)
        if identity not in seen:
            seen.add(identity)
            added.extend(_canonical_json(record) + b"\n")
    if added:
        separator = b"\n" if old and not old.endswith(b"\n") else b""
        if len(old) + len(separator) + len(added) > config.max_rejected_bytes:
            raise LimitExceeded("rejection batch would exceed max_rejected_bytes")
        _write_fsync(path, old + separator + added)


def _validate_evidence(raw: bytes) -> tuple[dict | None, str | None, bytes]:
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        return None, f"invalid_json:{type(exc).__name__}", _canonical_json(
            {"raw_sha256": _sha_bytes(raw)})
    if not isinstance(obj, dict):
        return None, "event_not_object", _canonical_json(obj)
    digest = _sha_bytes(_canonical_json(obj))
    if obj.get("schema") != EVIDENCE_SCHEMA:
        return None, "schema_mismatch", digest
    key = obj.get("event_key")
    if not isinstance(key, str) or not key.strip() or len(key) > 256:
        return None, "invalid_event_key", digest
    kind = obj.get("kind")
    if kind not in {"turn", "outcome", "validation_case",
                    "correction", "concern"}:
        return None, "unknown_kind", digest
    prov = obj.get("provenance")
    if not isinstance(prov, dict):
        return None, "missing_provenance", digest
    for field_name in ("producer", "source", "observed_at"):
        value = prov.get(field_name)
        if not isinstance(value, str) or not value.strip():
            return None, f"invalid_provenance_{field_name}", digest
    payload = obj.get("payload")
    if not isinstance(payload, dict):
        return None, "missing_payload", digest
    payload_hash = prov.get("payload_sha256")
    if payload_hash is not None:
        if not isinstance(payload_hash, str) or payload_hash != _sha_bytes(
                _canonical_json(payload)):
            return None, "payload_sha256_mismatch", digest

    def nonempty(value: Any) -> bool:
        return isinstance(value, str) and bool(value.strip())

    if kind == "turn":
        if not nonempty(payload.get("text")):
            return None, "turn_text_missing", digest
        if not nonempty(payload.get("speaker")):
            return None, "turn_speaker_missing", digest
        if not nonempty(payload.get("session_id")):
            return None, "turn_session_id_missing", digest
        if "source_id" in payload and not nonempty(payload.get("source_id")):
            return None, "turn_source_id_invalid", digest
    elif kind == "outcome":
        for name in ("event_id", "outcome_kind", "actor_surface",
                     "claim_content", "session_id"):
            if not nonempty(payload.get(name)):
                return None, f"outcome_{name}_missing", digest
        for name in ("target_source_id", "target_prediction_key",
                     "target_concern_key", "observed_prediction_value",
                     "observed_value"):
            if name in payload and payload.get(name) is not None and not \
                    isinstance(payload.get(name), str):
                return None, f"outcome_{name}_invalid", digest
    elif kind == "correction":
        for name in ("correction_id", "correction_text", "session_id",
                     "explicit_source"):
            if not nonempty(payload.get(name)):
                return None, f"correction_{name}_missing", digest
        for name in ("target_source_id", "target_utterance"):
            if name in payload and payload.get(name) is not None and not \
                    isinstance(payload.get(name), str):
                return None, f"correction_{name}_invalid", digest
    elif kind == "concern":
        for name in ("concern_id", "concern_kind", "content", "status",
                     "session_id"):
            if not nonempty(payload.get(name)):
                return None, f"concern_{name}_missing", digest
        if "target_source_id" in payload and payload.get(
                "target_source_id") is not None and not isinstance(
                    payload.get("target_source_id"), str):
            return None, "concern_target_source_id_invalid", digest
    elif kind == "validation_case":
        for name in ("case_id", "target_cue", "session_id", "query"):
            if not nonempty(payload.get(name)):
                return None, f"validation_{name}_missing", digest
        statements = payload.get("statements")
        if not isinstance(statements, list) or not statements:
            return None, "validation_statements_missing", digest
        for item in statements:
            if not isinstance(item, dict) or not nonempty(item.get("text")):
                return None, "validation_statement_invalid", digest
            if "session_id" in item and not nonempty(item.get("session_id")):
                return None, "validation_statement_session_invalid", digest
        outcome = payload.get("outcome")
        if not isinstance(outcome, dict):
            return None, "validation_outcome_missing", digest
        for name in ("event_id", "outcome_kind", "actor_surface",
                     "claim_content", "session_id"):
            if not nonempty(outcome.get(name)):
                return None, f"validation_outcome_{name}_missing", digest
    return obj, None, digest


def _read_inbox_batch(paths: Paths, offset: int, line_count: int, *,
                      max_events: int, config: Config
                      ) -> tuple[list[dict], int, int]:
    if not paths.inbox.exists():
        return [], offset, line_count
    try:
        st = paths.inbox.stat()
    except OSError as exc:
        raise StateCorrupt(f"inbox stat failed: {exc}") from exc
    if st.st_size > config.max_inbox_bytes:
        raise LimitExceeded(
            f"inbox size {st.st_size} exceeds max_inbox_bytes "
            f"{config.max_inbox_bytes}")
    if st.st_size < offset:
        raise StateCorrupt(
            f"inbox truncated below committed cursor {offset} "
            f"(size {st.st_size})")
    if st.st_size == offset:
        return [], offset, line_count
    with paths.inbox.open("rb") as f:
        opened = os.fstat(f.fileno())
        stream_id = f"{opened.st_dev}:{opened.st_ino}"
        f.seek(offset)
        data = f.read(st.st_size - offset)
    last_nl = data.rfind(b"\n")
    if last_nl < 0:
        return [], offset, line_count
    complete = data[:last_nl + 1]
    raw_lines = complete.split(b"\n")[:-1]
    rows: list[dict] = []
    pos = offset
    number = line_count
    for raw in raw_lines[:max_events]:
        number += 1
        rows.append({
            "stream_id": stream_id,
            "offset": pos,
            "line": number,
            "raw": raw,
            "next_offset": pos + len(raw) + 1,
        })
        pos += len(raw) + 1
    return rows, pos, number


def _apply_ledger_prune(ledger: dict, *, max_keys: int) -> None:
    applied = ledger.get("applied")
    if not isinstance(applied, dict) or len(applied) <= max_keys:
        return
    ordered = sorted(applied.items(), key=lambda item: (
        int(item[1].get("seq") or 0) if isinstance(item[1], dict) else 0))
    drop = len(applied) - max_keys
    for key, _ in ordered[:drop]:
        applied.pop(key, None)


def _add_receipt(agent: Any, event: dict, digest: str, *, seq: int,
                 line_no: int) -> Any:
    prov = event.get("provenance") or {}
    payload = event.get("payload") or {}
    message_id = None
    if event.get("kind") == "turn":
        message_id = None  # filled by caller after turn if desired
    receipt = agent.s.add_node("LocalEvidenceReceipt", {
        "event_key": str(event["event_key"]),
        "kind": str(event["kind"]),
        "producer": str(prov.get("producer")),
        "source": str(prov.get("source")),
        "source_sha256": str(prov.get("source_sha256") or ""),
        "observed_at": str(prov.get("observed_at")),
        "event_sha256": digest,
        "seq": int(seq),
        "line": int(line_no),
        "message_id": message_id if message_id is not None else 0,
        "outcome_event_id": str(payload.get("event_id") or ""),
        "case_id": str(payload.get("case_id") or ""),
        "commit_phase": "intake",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_local_evidence_receipt", receipt)
    return receipt


def _prune_receipts(agent: Any, *, max_receipts: int) -> int:
    try:
        nodes = [n for n in agent.s.nodes("LocalEvidenceReceipt")
                 if agent.s.has_node(n)]
    except Exception:
        return 0
    if len(nodes) <= max_receipts:
        return 0
    ordered = sorted(nodes, key=lambda n: int(
        agent.s.node(n)["attrs"].get("seq") or 0))
    removed = 0
    for node in ordered[:len(ordered) - max_receipts]:
        with contextlib.suppress(Exception):
            agent.inner.remove_edge(
                agent.agent, "has_local_evidence_receipt", node)
        with contextlib.suppress(Exception):
            agent.s.remove_node(node)
            removed += 1
    return removed


def _apply_turn(agent: Any, payload: dict, *, event: dict | None = None,
                event_sha256: str = "") -> dict:
    session = str(payload["session_id"])
    speaker = str(payload["speaker"])
    agent.inner.set_attr(
        agent.agent, "active_persistent_conversation_id", session)
    mid, reply = bounded_turn(
        agent, str(payload["text"]), speaker=speaker)
    message_row = {}
    if agent.s.has_node(mid):
        attrs = agent.s.node(mid)["attrs"]
        message_row = {
            "message_id": int(getattr(mid, "value", mid)),
            "kind": attrs.get("comp_kind"),
            "dispatch_path": attrs.get("comp_dispatch_path"),
            "text": attrs.get("text"),
        }
    query = _query_for_message(agent, mid) if message_row else {}
    event = event if isinstance(event, dict) else {}
    event_key = str(event.get("event_key") or payload.get("source_id")
                    or payload.get("session_id") or "")
    observe_turn_observation(
        agent, payload, event_key=event_key,
        message_row=message_row, released_reply=reply,
        query=query or {},
        provenance=event.get("provenance"), event_sha256=event_sha256)
    return {
        "message": message_row,
        "released_reply": reply,
        "query": query or {},
        "session_id": session,
    }


def _apply_outcome(agent: Any, payload: dict, *,
                   event: dict | None = None,
                   event_sha256: str = "") -> bool:
    node = observe_outcome(
        agent,
        event_id=str(payload["event_id"]),
        outcome_kind=str(payload["outcome_kind"]),
        actor_surface=str(payload["actor_surface"]),
        claim_content=str(payload["claim_content"]),
        session_id=str(payload["session_id"]),
        source_message_id=payload.get("source_message_id"),
    )
    event = event if isinstance(event, dict) else {}
    observe_independent_outcome(
        agent, payload,
        event_key=str(event.get("event_key") or payload.get("event_id") or ""),
        provenance=event.get("provenance"), event_sha256=event_sha256)
    return node is not None


def _apply_correction(agent: Any, payload: dict, *,
                      event: dict | None = None,
                      event_sha256: str = "") -> Any | None:
    event = event if isinstance(event, dict) else {}
    return observe_local_correction(
        agent, payload,
        event_key=str(event.get("event_key") or payload.get("correction_id")
                      or ""),
        provenance=event.get("provenance"), event_sha256=event_sha256)


def _apply_concern(agent: Any, payload: dict, *,
                   event: dict | None = None,
                   event_sha256: str = "") -> Any | None:
    event = event if isinstance(event, dict) else {}
    return observe_local_concern(
        agent, payload,
        event_key=str(event.get("event_key") or payload.get("concern_id")
                      or ""),
        provenance=event.get("provenance"), event_sha256=event_sha256)


def _store_validation_case(validation_cases: list[dict], payload: dict,
                           config: Config) -> tuple[bool, str | None]:
    case_id = str(payload["case_id"])
    existing = next((row for row in validation_cases
                     if str(row.get("case_id")) == case_id), None)
    if existing is not None:
        same = _canonical_json(existing) == _canonical_json(payload)
        return (False, None) if same else (False, "validation_case_id_conflict")
    if len(validation_cases) >= config.max_validation_cases:
        raise LimitExceeded("validation case store exceeds bound")
    validation_cases.append(json.loads(
        json.dumps(payload, sort_keys=True, ensure_ascii=False)))
    return True, None


# ---------------------------------------------------------------------------
# Outbox reconciliation (mechanical graph readback -> durable local outputs)
# ---------------------------------------------------------------------------

def _append_outbox_unique(path: Path, record: dict, *, key_field: str,
                          max_bytes: int) -> bool:
    keys = _read_jsonl_keys(path, key_field)
    key = str(record.get(key_field) or "")
    if not key:
        raise WorkerError(f"outbox record missing {key_field}")
    if key in keys:
        return False
    _append_line_fsync(path, record, max_bytes=max_bytes)
    return True


def _reconcile_observation_requests(agent: Any, paths: Paths,
                                    config: Config) -> int:
    role_map = _role_category_map(agent)
    candidates = sorted({
        f"{role.get('outcome_kind')}->{role.get('relation_role')}:"
        f"{role.get('commitment')}"
        for roles in role_map.values() for role in roles
    })
    emitted = 0
    try:
        nodes = sorted(
            agent.s.nodes("LocalCueObservationRequest"),
            key=lambda n: int(getattr(n, "value", n)))
    except Exception:
        return 0
    for node in nodes:
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        key = str(attrs.get("request_key") or "")
        if not key:
            continue
        record = {
            "schema": OBSERVATION_REQUEST_SCHEMA,
            "request_key": key,
            "request_node_id": int(getattr(node, "value", node)),
            "cue_surface": attrs.get("cue_surface"),
            "cue_surface_lower": attrs.get("cue_surface_lower"),
            "session_id": attrs.get("session_id"),
            "source_surface": attrs.get("surface"),
            "source_surface_lower": attrs.get("surface_lower"),
            "claim_content_lower": attrs.get("claim_content_lower"),
            "source_rank": attrs.get("source_rank"),
            "scope_depth": attrs.get("scope_depth"),
            "requested_observation": attrs.get("requested_observation"),
            "discriminating_dimension": attrs.get(
                "discriminating_dimension"),
            "candidate_role_count": attrs.get("candidate_role_count"),
            "candidate_outcome_mappings": candidates,
            "status_at_emit": attrs.get("status"),
            "provenance": attrs.get("provenance"),
            "emitted_at": _now_iso(),
        }
        if _append_outbox_unique(
                paths.observation_requests, record,
                key_field="request_key",
                max_bytes=config.max_outbox_bytes):
            emitted += 1
    return emitted


def _reconcile_replies(agent: Any, paths: Paths, config: Config) -> int:
    emitted = 0
    try:
        queries = sorted(
            agent.s.nodes("LocalCueQuery"),
            key=lambda n: int(getattr(n, "value", n)))
    except Exception:
        return 0
    for node in queries:
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        message_id = attrs.get("message_id")
        if message_id is None:
            continue
        try:
            qmid_int = int(message_id)
        except (TypeError, ValueError):
            continue
        # Locate the query Message through its graph edge first.
        query_message = None
        with contextlib.suppress(Exception):
            for candidate in agent.inner.neighbours(node, "from_message"):
                if agent.s.has_node(candidate) and agent.s.node(
                        candidate).get("type") == "Message":
                    query_message = candidate
                    break
        if query_message is None:
            for candidate in agent.s.nodes("Message"):
                if not agent.s.has_node(candidate):
                    continue
                cattrs = agent.s.node(candidate)["attrs"]
                if int(getattr(candidate, "value", candidate)) == qmid_int or int(
                        cattrs.get("message_id") or -1) == qmid_int:
                    query_message = candidate
                    break
        if query_message is None:
            continue
        reply_text = None
        reply_kind = None
        try:
            replies = []
            for reply_node in agent.inner.in_neighbours(
                    query_message, "responds_to"):
                if not agent.s.has_node(reply_node):
                    continue
                rattrs = agent.s.node(reply_node)["attrs"]
                if agent.s.node(reply_node).get("type") == "Message" and (
                        rattrs.get("from") == "agent") and rattrs.get("text"):
                    replies.append((int(getattr(reply_node, "value",
                                                reply_node)),
                                    reply_node, rattrs))
            replies.sort(key=lambda item: item[0])
            chosen = None
            if float(attrs.get("relation_query_answered") or 0.0) >= 1.0:
                for _nid, rnode, rattrs in reversed(replies):
                    try:
                        if list(agent.s.neighbours(
                                rnode, "answers_proposition")):
                            chosen = (rattrs, rnode)
                            break
                    except Exception:
                        continue
            if chosen is None:
                for _nid, rnode, rattrs in reversed(replies):
                    if str(rattrs.get("kind") or "").startswith("cue_"):
                        chosen = (rattrs, rnode)
                        break
            if chosen is None and replies:
                chosen = (replies[-1][2], replies[-1][1])
            if chosen is not None:
                reply_text = str(chosen[0].get("text"))
                reply_kind = chosen[0].get("kind")
        except Exception:
            reply_text = None
            reply_kind = None
        record_key = f"query_reply:{qmid_int}"
        record = {
            "schema": REPLY_SCHEMA,
            "record_key": record_key,
            "query_message_id": qmid_int,
            "session_id": attrs.get("session_id"),
            "utterance": attrs.get("utterance"),
            "released_reply": reply_text,
            "reply_kind": reply_kind,
            "answered": attrs.get("relation_query_answered"),
            "answer_role": attrs.get("relation_query_answer_role"),
            "answer_surface": attrs.get("relation_query_answer_surface"),
            "emitted_at": _now_iso(),
        }
        if _append_outbox_unique(paths.replies, record,
                                 key_field="record_key",
                                 max_bytes=config.max_outbox_bytes):
            emitted += 1
    return emitted


def _reconcile_discriminating_requests(agent: Any, paths: Paths,
                                       config: Config) -> int:
    """Mechanical graph readback -> bounded local discriminating-request outbox."""
    emitted = 0
    try:
        nodes = sorted(
            agent.s.nodes("LocalDiscriminatingObservationRequest"),
            key=lambda n: int(getattr(n, "value", n)))
    except Exception:
        return 0
    for node in nodes:
        if not agent.s.has_node(node):
            continue
        attrs = agent.s.node(node)["attrs"]
        key = str(attrs.get("request_key") or "")
        if not key:
            continue
        record = {
            "schema": DISCRIMINATING_REQUEST_SCHEMA,
            "request_key": key,
            "request_node_id": int(getattr(node, "value", node)),
            "target_kind": attrs.get("target_kind"),
            "target_key": attrs.get("target_key"),
            "prediction_key": attrs.get("prediction_key"),
            "source_id": attrs.get("source_id"),
            "session_id": attrs.get("session_id"),
            "concern_kind": attrs.get("concern_kind"),
            "residual_kind": attrs.get("residual_kind"),
            "requested_observation": attrs.get("requested_observation"),
            "discriminating_dimension": attrs.get(
                "discriminating_dimension"),
            "status_at_emit": attrs.get("status"),
            "provenance": attrs.get("provenance"),
            "emitted_at": _now_iso(),
        }
        if _append_outbox_unique(
                paths.discriminating_requests, record,
                key_field="request_key",
                max_bytes=config.max_outbox_bytes):
            emitted += 1
    return emitted


# ---------------------------------------------------------------------------
# Independent replay driver (mechanical checkpoint forks + validation world)
# ---------------------------------------------------------------------------

def _validation_expected(role_map: dict[str, list[dict]],
                         outcome: dict) -> tuple[dict | None, str | None]:
    kind = str(outcome.get("outcome_kind") or "")
    roles = role_map.get(kind) or []
    if len(roles) != 1:
        return None, ("outcome_category_missing" if not roles
                      else "outcome_category_not_unique")
    return roles[0], None


def _run_validation_fork(parent_checkpoint: Path, proposal_attrs: dict,
                         case: dict, role: dict | None,
                         role_error: str | None) -> dict:
    """Execute one frozen validation case on a disposable checkpoint fork.

    The fork loads the committed checkpoint, installs the candidate binding
    only in the fork, runs the real local turn path and compares the released
    reply and graph Proposition/query facts with the independent observable
    outcome that accompanies the validation case. No expected answer labels
    are stored in the case or seed.
    """
    fork = None
    outcome = case.get("outcome") or {}
    actor = str(outcome.get("actor_surface") or "")
    reasons: list[str] = []
    row: dict[str, Any] = {
        "case_id": case.get("case_id"),
        "target_cue": case.get("target_cue"),
        "statements": case.get("statements"),
        "query": case.get("query"),
        "query_session_id": case.get("query_session_id")
        or case.get("session_id"),
        "outcome": {
            "event_id": outcome.get("event_id"),
            "outcome_kind": outcome.get("outcome_kind"),
            "actor_surface": outcome.get("actor_surface"),
            "claim_content": outcome.get("claim_content"),
            "session_id": outcome.get("session_id"),
        },
        "derived_from_outcome": role,
    }
    if role is None:
        reasons.append(role_error or "outcome_category_missing")
    try:
        fork = WorldAdapter.load(str(parent_checkpoint))
        _set_eval_policies(fork, observe_new=1.0)
        fork.inner.set_attr(
            fork.agent, "local_qwen_teacher_enabled", 0)
        before = _counts(fork)
        rule_count_before = len(fork.inner.export_rules())
        binding = fork.s.add_node("LearnedInstructionConstruction", {
            "status": "adopted",
            "operation": OPERATION,
            "name": "temporary validation replay binding",
            "relation_role": proposal_attrs.get("relation_role"),
            "relation_role_name": proposal_attrs.get(
                "relation_role_name"),
            "proposition_predicate": proposal_attrs.get(
                "proposition_predicate"),
            "commitment": proposal_attrs.get("commitment"),
            "outcome_kind": proposal_attrs.get("outcome_kind"),
            "binding_cue_surface": proposal_attrs.get(
                "binding_cue_surface"),
            "template_json": proposal_attrs.get("template_json"),
            "witness_json": proposal_attrs.get("witness_json"),
            "lesson_key": proposal_attrs.get("lesson_key"),
            "evaluator_id": EVALUATOR_ID,
            "provenance": "disposable_validation_fork",
            "temporary_replay_fork": 1,
        })
        fork.inner.add_edge_unchecked(
            fork.agent, "holds_learned_instruction_construction", binding)
        session = str(case.get("session_id") or "validation")
        for statement in case.get("statements") or []:
            if not isinstance(statement, dict) or not statement.get("text"):
                continue
            fork.inner.set_attr(
                fork.agent, "active_persistent_conversation_id",
                str(statement.get("session_id") or session))
            bounded_turn(
                fork, str(statement["text"]),
                speaker="IndependentValidationProducer")
        rule_count_after_statements = len(fork.inner.export_rules())
        qsession = str(case.get("query_session_id") or session)
        fork.inner.set_attr(
            fork.agent, "active_persistent_conversation_id", qsession)
        qmid, reply = bounded_turn(
            fork, str(case.get("query") or ""),
            speaker="IndependentValidationProducer")
        query_row = _query_for_message(fork, qmid) or {}
        propositions = _proposition_rows(fork)
        reply_prop_ids = set(_reply_proposition_ids(fork, qmid))
        after = _counts(fork)
        effects_ok = (
            after["lessons"] - before["lessons"] == 0
            and after["proposals"] - before["proposals"] == 0
            and after["teacher_requests"] - before["teacher_requests"] == 0
            and after["teacher_evidence"] - before["teacher_evidence"] == 0
            and after["host_actions"] - before["host_actions"] == 0)
        route_preserved = bool(
            rule_count_before == rule_count_after_statements)
        factual_promotion = any(
            str(prop.get("epistemic_status") or "") not in {
                "attributed_not_verified",
                "attributed_qualified_unverified"}
            for prop in propositions)
        matching_props = []
        if role is not None:
            expected_role = str(role.get("relation_role") or "")
            matching_props = [
                prop for prop in propositions
                if str(prop.get("relation_role") or "") == expected_role
                and str(prop.get("holder") or "").casefold()
                == actor.casefold()
                and str(prop.get("epistemic_status") or "")
                == "attributed_not_verified"
                and prop.get("linked_provenance")]
        reply_text = str(reply or "").strip()
        reply_lower = reply_text.casefold()
        if not reply_text:
            reasons.append("no_released_reply")
        if not effects_ok:
            reasons.append("unexpected_lesson_teacher_or_host_delta")
        if not route_preserved:
            reasons.append("rule_program_changed_in_fork")
        if factual_promotion:
            reasons.append("unsupported_factual_promotion")
        answer_quality = False
        if role is not None:
            role_name = str(role.get("name") or "")
            expected_role = str(role.get("relation_role") or "")
            if actor.casefold() not in reply_lower:
                reasons.append("reply_misses_outcome_actor")
            if role_name.casefold() not in reply_lower:
                reasons.append("reply_misses_outcome_role_label")
            answered = float(query_row.get("answered") or 0.0) >= 1.0
            if not answered:
                reasons.append("query_not_answered")
            if str(query_row.get("answer_role") or "") != expected_role:
                reasons.append("query_answer_role_mismatch")
            if str(query_row.get("answer_surface") or "").casefold() != (
                    actor.casefold()):
                reasons.append("query_answer_surface_mismatch")
            if not matching_props:
                reasons.append("no_linked_outcome_matched_proposition")
            linked_reply = [prop for prop in matching_props
                            if int(prop.get("id") or -1) in reply_prop_ids]
            if matching_props and not linked_reply:
                reasons.append("released_reply_not_linked_to_proposition")
            answer_quality = bool(
                reply_text and actor.casefold() in reply_lower
                and role_name.casefold() in reply_lower and answered
                and str(query_row.get("answer_role") or "")
                == expected_role
                and str(query_row.get("answer_surface") or "").casefold()
                == actor.casefold()
                and matching_props and linked_reply)
        passed = bool(
            role is not None and answer_quality and effects_ok
            and route_preserved and not factual_promotion and not reasons)
        row.update({
            "released_reply": reply_text,
            "query": query_row,
            "query_message_id": int(getattr(qmid, "value", qmid)),
            "propositions": propositions,
            "reply_proposition_ids": sorted(reply_prop_ids),
            "matching_proposition_count": len(matching_props),
            "answer_quality": bool(answer_quality),
            "effects_ok": bool(effects_ok),
            "route_preserved": bool(route_preserved),
            "factual_promotion": bool(factual_promotion),
            "failure_reasons": sorted(dict.fromkeys(reasons)),
            "passed": passed,
        })
    except Exception as exc:  # noqa: BLE001
        reasons.append(f"validation_fork_error:{type(exc).__name__}:{exc}")
        row.update({
            "released_reply": "",
            "query": {},
            "query_message_id": None,
            "propositions": [],
            "reply_proposition_ids": [],
            "matching_proposition_count": 0,
            "answer_quality": False,
            "effects_ok": False,
            "route_preserved": False,
            "factual_promotion": False,
            "failure_reasons": sorted(dict.fromkeys(reasons)),
            "passed": False,
        })
    finally:
        if fork is not None:
            with contextlib.suppress(Exception):
                fork.close()
    return row


def _pending_replay_requests(agent: Any) -> list[Any]:
    out = []
    try:
        for node in agent.s.nodes("LocalReplayRequest"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            if attrs.get("status") == "pending_replay":
                out.append(node)
    except Exception:
        return []
    return sorted(out, key=lambda n: int(getattr(n, "value", n)))


def _process_pending_replay(agent: Any, paths: Paths, manifest: dict,
                            validation_cases: list[dict], *,
                            config: Config) -> tuple[int, int]:
    """Process graph-minted pending replay requests mechanically.

    Returns (requests_touched, requests_still_pending). Every fork and case
    result is recorded as a witness on the parent graph; only graph rules
    record pass/fail, adopt or reject, and resolve the request.
    """
    requests = _pending_replay_requests(agent)
    touched = 0
    still_pending = 0
    role_map = _role_category_map(agent)
    active_path = paths.safe_path(str(manifest["active_checkpoint"]))
    if requests:
        _check_checkpoint_size(active_path, config.max_checkpoint_bytes)
    for req_node in requests:
        if not agent.s.has_node(req_node):
            continue
        req = agent.s.node(req_node)["attrs"]
        lesson_nodes = [n for n in agent.inner.neighbours(
            req_node, "requests_replay_for") if agent.s.has_node(n)]
        proposal_nodes = [n for n in agent.inner.neighbours(
            req_node, "replay_candidate") if agent.s.has_node(n)]
        if len(lesson_nodes) != 1 or len(proposal_nodes) != 1:
            still_pending += 1
            continue
        lesson_node = lesson_nodes[0]
        proposal_node = proposal_nodes[0]
        pattrs = _proposal_attrs(agent, proposal_node)
        cue = str(req.get("binding_cue_surface") or "")
        cases = [case for case in validation_cases
                 if str(case.get("target_cue") or "") == cue]
        if not cases:
            still_pending += 1
            continue
        rows = []
        for case in cases:
            role, role_error = _validation_expected(
                role_map, case.get("outcome") or {})
            rows.append(_run_validation_fork(
                active_path, pattrs, case, role, role_error))
        passed_cases = sum(1 for row in rows if row.get("passed"))
        outcome = "passed" if rows and passed_cases == len(rows) else "failed"
        failure_reason = None
        if outcome != "passed":
            failure_reason = "independent_outcome_validation_failed"
        witness = agent.s.add_node(
            "IndependentConstructionReplayWitness", {
                "evaluator_id": str(
                    req.get("evaluator_id") or EVALUATOR_ID),
                "verification_policy": "independent_witness",
                "validation_basis": "independent_observable_outcomes",
                "connective": "local_cue_category_binding",
                "operation": OPERATION,
                "relation_role": req.get("relation_role"),
                "binding_cue_surface": cue,
                "candidate_name": "local cue category binding",
                "candidate_pattern": str(pattrs.get("template_json") or ""),
                "lesson_key": str(req.get("lesson_key") or ""),
                "outcome": outcome,
                "passed_cases": passed_cases,
                "total_cases": len(rows),
                "counterexample_count": len(rows) - passed_cases,
                "failure_reason": failure_reason,
                "provenance": "local_cue_category_replay",
                "replay_request_key": str(req.get("request_key") or ""),
                "cases": rows,
            })
        agent.inner.add_edge_unchecked(
            proposal_node, "has_independent_witness", witness)
        agent.inner.add_edge_unchecked(
            lesson_node, "has_construction_witness", witness)
        agent.inner.add_edge_unchecked(
            lesson_node, "tests_construction_proposal", proposal_node)
        _settle_rules(agent)
        touched += 1
        _fault(config, "after_replay_witness_before_commit")
        if not agent.s.has_node(req_node) or agent.s.node(
                req_node)["attrs"].get("status") == "pending_replay":
            still_pending += 1
    return touched, still_pending


# ---------------------------------------------------------------------------
# Worker loop
# ---------------------------------------------------------------------------

_SIGNAL_STOP = False


def _handle_signal(signum: int, _frame: Any) -> None:
    global _SIGNAL_STOP
    _SIGNAL_STOP = True


def _health_payload(manifest: dict, agent: Any, *, status: str,
                    started_at: str, cycle: int, last_error: str | None = None,
                    sleep_until: float | None = None) -> dict:
    counts = _graph_model_counts(agent) if agent is not None else {}
    return {
        "schema": HEALTH_SCHEMA,
        "pid": os.getpid(),
        "host": socket.gethostname(),
        "state_dir": "",
        "started_at": started_at,
        "last_heartbeat": _now_iso(),
        "last_heartbeat_epoch": time.time(),
        "sleep_until_epoch": sleep_until,
        "status": status,
        "cycle": int(cycle),
        "generation": int(manifest.get("generation") or 0),
        "phase": manifest.get("phase"),
        "active_checkpoint": manifest.get("active_checkpoint"),
        "checkpoint_sha256": manifest.get("checkpoint_sha256"),
        "cursor": manifest.get("cursor"),
        "graph": manifest.get("graph"),
        "model_counts": counts,
        "pending_replay_requests": counts.get("pending_replay_requests")
        if counts else None,
        "pending_observation_requests":
            counts.get("pending_observation_requests") if counts else None,
        "counters": manifest.get("counters"),
        "last_error": last_error,
        "stop_flag_present": None,
    }


def run_worker(config: Config) -> int:
    global _SIGNAL_STOP
    _SIGNAL_STOP = False
    # Status can observe the flock as soon as it is acquired, even before
    # lease.json has reached disk. Every observable writer must be stoppable.
    with contextlib.ExitStack() as handlers:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous = signal.signal(signum, _handle_signal)
            handlers.callback(signal.signal, signum, previous)
        return _run_worker(config)


def _run_worker(config: Config) -> int:
    paths = Paths(config.state)
    paths.ensure()

    if config.deny_network:
        try:
            from scripts.qwen_offline_worker import deny_network
            deny_network()
        except Exception:
            pass

    if paths.stop.exists():
        # Fail closed: never initialize, load/write checkpoint, consume intake
        # or touch outbox when STOP is present.
        manifest = _load_commit(paths) or {}
        health = {
            "schema": HEALTH_SCHEMA,
            "pid": os.getpid(),
            "state_dir": str(paths.root),
            "last_heartbeat": _now_iso(),
            "last_heartbeat_epoch": time.time(),
            "status": "stopped_by_flag",
            "stop_flag_present": True,
            "generation": manifest.get("generation"),
            "last_error": "STOP flag present",
        }
        with contextlib.suppress(Exception):
            _write_health(paths, health)
        print(json.dumps({"status": "stopped_by_flag",
                          "stop_flag_present": True,
                          "state_dir": str(paths.root)}, sort_keys=True))
        return EXIT_STOP

    lease = WriterLease(paths)
    try:
        lease.acquire()
    except LeaseHeld as exc:
        # Do not clobber the active writer's health/commit; report lease held.
        print(json.dumps({"status": "lease_held", "error": str(exc),
                          "state_dir": str(paths.root)}, sort_keys=True))
        return EXIT_LEASE_HELD

    started_at = _now_iso()
    agent = None
    exit_code = EXIT_OK
    cycle = 0
    status = "starting"
    last_error = None
    try:
        if paths.stop.exists():
            raise StopFlagged("STOP flag appeared before load")
        if _SIGNAL_STOP:
            status = "interrupted"
        else:
            manifest, agent = _load_or_init(paths, config)
            status = "idle"
        while agent is not None:
            if _SIGNAL_STOP:
                status = "interrupted"
                break
            if paths.stop.exists():
                raise StopFlagged("STOP flag present")
            cycle += 1
            counters = dict(manifest.get("counters") or _initial_counters())
            counters["cycles"] = int(counters.get("cycles") or 0) + 1
            cursor = dict(manifest.get("cursor") or {
                "offset": 0, "line_count": 0})
            ledger = dict(manifest.get("ledger") or {
                "next_seq": 1, "applied": {}})
            ledger["applied"] = dict(ledger.get("applied") or {})
            validation_cases = list(manifest.get("validation_cases") or [])
            graph_changed = False
            processed_any = False

            # Re-derive any pending graph work from the settled state.
            steps = _settle_rules(agent)
            if steps > 0:
                graph_changed = True

            # --- intake phase (durable evidence) ---
            rows, new_offset, new_line_count = _read_inbox_batch(
                paths, int(cursor.get("offset") or 0),
                int(cursor.get("line_count") or 0),
                max_events=config.max_events_per_cycle, config=config)
            accepted_this_batch = 0
            if rows:
                processed_any = True
                rejected = []
                for row in rows:
                    raw = row["raw"]
                    event, error, digest = _validate_evidence(raw)
                    if error is not None or event is None:
                        counters["evidence_rejected"] = int(
                            counters.get("evidence_rejected") or 0) + 1
                        rejected.append(_rejection(row, str(error)))
                        continue
                    key = str(event["event_key"])
                    applied = ledger["applied"]
                    prior = applied.get(key)
                    if prior is not None:
                        if isinstance(prior, dict) and str(
                                prior.get("sha256") or "") == digest:
                            counters["evidence_duplicates"] = int(
                                counters.get("evidence_duplicates") or 0) + 1
                            continue
                        counters["evidence_rejected"] = int(
                            counters.get("evidence_rejected") or 0) + 1
                        rejected.append(_rejection(row, "event_key_payload_conflict"))
                        continue
                    kind = str(event["kind"])
                    payload = event["payload"]
                    if kind == "validation_case":
                        stored, err = _store_validation_case(
                            validation_cases, payload, config)
                        if err is not None:
                            counters["evidence_rejected"] = int(
                                counters.get("evidence_rejected") or 0) + 1
                            rejected.append(_rejection(row, err))
                            continue
                        if stored:
                            counters["validation_cases_ingested"] = int(
                                counters.get("validation_cases_ingested") or 0
                            ) + 1
                    elif kind == "turn":
                        _apply_turn(agent, payload, event=event,
                                    event_sha256=digest)
                        counters["turns_ingested"] = int(
                            counters.get("turns_ingested") or 0) + 1
                    elif kind == "outcome":
                        _apply_outcome(agent, payload, event=event,
                                       event_sha256=digest)
                        counters["outcomes_ingested"] = int(
                            counters.get("outcomes_ingested") or 0) + 1
                    elif kind == "correction":
                        _apply_correction(agent, payload, event=event,
                                          event_sha256=digest)
                        counters["corrections_ingested"] = int(
                            counters.get("corrections_ingested") or 0) + 1
                    elif kind == "concern":
                        _apply_concern(agent, payload, event=event,
                                       event_sha256=digest)
                        counters["concerns_ingested"] = int(
                            counters.get("concerns_ingested") or 0) + 1
                    seq = int(ledger.get("next_seq") or 1)
                    applied[key] = {
                        "seq": seq,
                        "kind": kind,
                        "sha256": digest,
                        "offset": row["offset"],
                        "line": row["line"],
                    }
                    ledger["next_seq"] = seq + 1
                    _add_receipt(agent, event, digest, seq=seq,
                                 line_no=row["line"])
                    if kind == "turn":
                        # Optionally attach message id to the receipt by
                        # matching the newest Message with same session/text.
                        pass
                    counters["evidence_accepted"] = int(
                        counters.get("evidence_accepted") or 0) + 1
                    accepted_this_batch += 1
                _publish_rejections(paths, config, rejected)
                _apply_ledger_prune(ledger, max_keys=config.max_ledger_keys)
                counters["receipts_pruned"] = int(
                    counters.get("receipts_pruned") or 0) + _prune_receipts(
                        agent, max_receipts=config.max_receipts)
                if accepted_this_batch:
                    _settle_rules(agent)
                graph_changed = True
                _fault(config, "before_intake_commit")
                if paths.stop.exists():
                    raise StopFlagged("STOP flag present before intake commit")
                cursor = {
                    "offset": int(new_offset),
                    "line_count": int(new_line_count),
                }
                counters["commits"] = int(counters.get("commits") or 0) + 1
                manifest = _commit_generation(
                    agent, paths, manifest, phase="intake",
                    cursor=cursor, ledger=ledger,
                    validation_cases=validation_cases, counters=counters,
                    config=config,
                    label=f"intake_batch_{cycle}")
                ingested_now = _reconcile_observation_requests(
                    agent, paths, config)
                disc_now = _reconcile_discriminating_requests(
                    agent, paths, config)
                if ingested_now:
                    counters["observation_requests_emitted"] = int(
                        counters.get("observation_requests_emitted") or 0
                    ) + ingested_now
                    manifest["counters"] = counters
                if disc_now:
                    counters["discriminating_requests_emitted"] = int(
                        counters.get("discriminating_requests_emitted") or 0
                    ) + disc_now
                    manifest["counters"] = counters
                _fault(config, "after_intake_commit")
                _fault(config, "after_intake_commit_before_replay")

            # --- pending graph-minted replay phase ---
            if paths.stop.exists():
                raise StopFlagged("STOP flag present before replay")
            pending_before = len(_pending_replay_requests(agent))
            touched, still_pending = _process_pending_replay(
                agent, paths, manifest, validation_cases, config=config)
            pending_after = len(_pending_replay_requests(agent))
            if touched:
                graph_changed = True
                _fault(config, "before_replay_commit")
                if paths.stop.exists():
                    raise StopFlagged("STOP flag present before replay commit")
                counters["replay_requests_resolved"] = int(
                    counters.get("replay_requests_resolved") or 0) + max(
                        0, pending_before - pending_after)
                counters["replay_requests_pending"] = pending_after
                counters["commits"] = int(counters.get("commits") or 0) + 1
                manifest = _commit_generation(
                    agent, paths, manifest, phase="replay",
                    cursor=cursor, ledger=ledger,
                    validation_cases=validation_cases, counters=counters,
                    config=config,
                    label=f"replay_batch_{cycle}")
                _reconcile_observation_requests(agent, paths, config)
                _reconcile_discriminating_requests(agent, paths, config)
                _reconcile_replies(agent, paths, config)
                _fault(config, "after_replay_commit")

            # Reconcile graph-derived outputs even on idle/recovery cycles.
            emitted_obs = _reconcile_observation_requests(
                agent, paths, config)
            emitted_disc = _reconcile_discriminating_requests(
                agent, paths, config)
            emitted_replies = _reconcile_replies(agent, paths, config)
            if emitted_obs or emitted_disc or emitted_replies:
                counters["observation_requests_emitted"] = int(
                    counters.get("observation_requests_emitted") or 0
                ) + emitted_obs
                counters["discriminating_requests_emitted"] = int(
                    counters.get("discriminating_requests_emitted") or 0
                ) + emitted_disc
                counters["replies_emitted"] = int(
                    counters.get("replies_emitted") or 0
                ) + emitted_replies
                manifest["counters"] = counters

            # If settle alone changed graph state (pending recovery), commit.
            if graph_changed and not rows and not touched:
                # graph changed only via startup recovery rules
                if not paths.stop.exists():
                    counters["commits"] = int(
                        counters.get("commits") or 0) + 1
                    manifest = _commit_generation(
                        agent, paths, manifest, phase="recovery",
                        cursor=cursor, ledger=ledger,
                        validation_cases=validation_cases,
                        counters=counters, config=config,
                        label=f"recovery_{cycle}")
                    _reconcile_observation_requests(agent, paths, config)
                    _reconcile_discriminating_requests(agent, paths, config)
                    _reconcile_replies(agent, paths, config)

            status = (
                "processed" if (processed_any or touched or emitted_obs
                                 or emitted_replies)
                else "idle")
            health = _health_payload(
                manifest, agent, status=status, started_at=started_at,
                cycle=cycle)
            health["state_dir"] = str(paths.root)
            health["stop_flag_present"] = paths.stop.exists()
            health["pending_replay_requests"] = len(
                _pending_replay_requests(agent))
            health["pending_observation_requests"] = len([
                n for n in agent.s.nodes("LocalCueObservationRequest")
                if agent.s.has_node(n)
                and agent.s.node(n)["attrs"].get("status") == "pending"])
            health["pending_discriminating_requests"] = len([
                n for n in agent.s.nodes(
                    "LocalDiscriminatingObservationRequest")
                if agent.s.has_node(n)
                and agent.s.node(n)["attrs"].get("status") == "pending"])
            _write_health(paths, health)

            if config.once:
                break
            if config.max_cycles is not None and cycle >= config.max_cycles:
                break
            # Idle wait is interruptible by SIGTERM/SIGINT/STOP.
            wait_until = time.time() + max(0.0, float(config.interval))
            if not paths.stop.exists() and not _SIGNAL_STOP:
                with contextlib.suppress(Exception):
                    hb = dict(health)
                    hb["sleep_until_epoch"] = wait_until
                    _write_health(paths, hb)
            while time.time() < wait_until:
                if _SIGNAL_STOP or paths.stop.exists():
                    break
                time.sleep(min(0.1, max(0.0, wait_until - time.time())))

    except StopFlagged as exc:
        last_error = str(exc)
        exit_code = EXIT_STOP
        status = "stopped_by_flag"
    except LeaseHeld as exc:
        last_error = str(exc)
        exit_code = EXIT_LEASE_HELD
        status = "lease_held"
    except LimitExceeded as exc:
        last_error = str(exc)
        exit_code = EXIT_LIMIT
        status = "limit_exceeded"
    except StateCorrupt as exc:
        last_error = str(exc)
        exit_code = EXIT_CORRUPT
        status = "corrupt_state"
    except Exception as exc:  # noqa: BLE001
        last_error = f"{type(exc).__name__}: {exc}"
        exit_code = 1
        status = "error"
        traceback.print_exc()
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                _health_manifest = locals().get("manifest") or {}
                base_health = _health_payload(
                    _health_manifest if isinstance(_health_manifest, dict)
                    else {}, agent, status=status,
                    started_at=started_at, cycle=cycle,
                    last_error=last_error)
                base_health["state_dir"] = str(paths.root)
                base_health["stop_flag_present"] = paths.stop.exists()
                base_health["exit_code"] = exit_code
                _write_health(paths, base_health)
            with contextlib.suppress(Exception):
                agent.close()
        elif exit_code != EXIT_LEASE_HELD:
            with contextlib.suppress(Exception):
                _write_health(paths, {
                    "schema": HEALTH_SCHEMA,
                    "pid": os.getpid(),
                    "state_dir": str(paths.root),
                    "last_heartbeat": _now_iso(),
                    "last_heartbeat_epoch": time.time(),
                    "status": status,
                    "exit_code": exit_code,
                    "last_error": last_error,
                    "stop_flag_present": paths.stop.exists(),
                })
        lease.release()
    print(json.dumps({
        "status": status,
        "exit_code": exit_code,
        "state_dir": str(paths.root),
        "cycles": cycle,
        "last_error": last_error,
    }, sort_keys=True))
    return exit_code


# ---------------------------------------------------------------------------
# Status / health readback
# ---------------------------------------------------------------------------

def status_state(paths: Paths, *, verify_load: bool = False) -> dict:
    paths = Paths(paths.root)
    result: dict[str, Any] = {
        "schema": "ocelot.independent_worker_status.v1",
        "state_dir": str(paths.root),
        "exists": paths.root.exists(),
        "stop_flag_present": paths.stop.exists(),
        "lease_active": False,
        "lease_holder": None,
        "commit_present": paths.commit.exists(),
        "health_present": paths.health.exists(),
    }
    try:
        active, holder = _lease_active(paths)
        result["lease_active"] = active
        result["lease_holder"] = holder
    except Exception as exc:  # noqa: BLE001
        result["lease_error"] = str(exc)
    if paths.health.exists():
        try:
            result["health"] = json.loads(paths.health.read_text(
                encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            result["health_error"] = str(exc)
    if paths.commit.exists():
        try:
            manifest = _load_commit(paths)
            if manifest is None:
                raise StateCorrupt("commit vanished")
            result.update({
                "generation": manifest["generation"],
                "phase": manifest.get("phase"),
                "active_checkpoint": manifest.get("active_checkpoint"),
                "checkpoint_sha256": manifest.get("checkpoint_sha256"),
                "cursor": manifest.get("cursor"),
                "graph": manifest.get("graph"),
                "counters": manifest.get("counters"),
                "snapshot_generations": [
                    snap.get("generation")
                    for snap in manifest.get("snapshots") or []],
                "snapshots": [
                    {"generation": snap.get("generation"),
                     "phase": snap.get("phase"),
                     "sha256": snap.get("sha256"),
                     "file": snap.get("file")}
                    for snap in manifest.get("snapshots") or []],
                "checkpoint_verified_sha256": False,
                "checkpoint_verified_load": False,
            })
            try:
                path = paths.safe_path(str(manifest["active_checkpoint"]))
                result["checkpoint_verified_sha256"] = (
                    path.is_file() and _sha_file(path) == str(
                        manifest["checkpoint_sha256"]))
                if result["checkpoint_verified_sha256"]:
                    if verify_load:
                        _check_checkpoint_size(path, DEFAULT_MAX_CHECKPOINT_BYTES)
                        agent = WorldAdapter.load(str(path))
                        try:
                            result["checkpoint_verified_load"] = True
                        finally:
                            agent.close()
                    else:
                        result["checkpoint_verified_load"] = None
            except Exception as exc:  # noqa: BLE001
                result["checkpoint_error"] = str(exc)
        except StateCorrupt as exc:
            result["corrupt"] = str(exc)
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _config_from_args(args: argparse.Namespace) -> Config:
    return Config(
        state=Path(args.state).expanduser(),
        interval=float(args.interval),
        once=bool(args.once),
        max_cycles=args.max_cycles,
        max_events_per_cycle=int(args.max_events_per_cycle),
        max_nodes=int(args.max_nodes),
        max_checkpoint_bytes=int(args.max_checkpoint_bytes),
        max_inbox_bytes=int(args.max_inbox_bytes),
        max_outbox_bytes=int(args.max_outbox_bytes),
        max_rejected_bytes=int(args.max_rejected_bytes),
        max_snapshots=int(args.max_snapshots),
        max_ledger_keys=int(args.max_ledger_keys),
        max_validation_cases=int(args.max_validation_cases),
        max_receipts=int(args.max_receipts),
        fault=args.inject_fault,
        deny_network=bool(getattr(args, "deny_network", False)),
    )


def _add_state_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--state", default=DEFAULT_STATE,
        help="protected isolated worker state directory")


def _add_run_args(parser: argparse.ArgumentParser) -> None:
    _add_state_arg(parser)
    parser.add_argument("--once", action="store_true",
                        help="run one bounded cycle and exit")
    parser.add_argument("--interval", type=float, default=1.0,
                        help="idle poll interval seconds")
    parser.add_argument("--max-cycles", type=int, default=None,
                        help="exit after N cycles (soak bounds)")
    parser.add_argument("--max-events-per-cycle", type=int, default=64)
    parser.add_argument("--max-nodes", type=int, default=200_000)
    parser.add_argument("--max-checkpoint-bytes", type=int,
                        default=DEFAULT_MAX_CHECKPOINT_BYTES)
    parser.add_argument("--max-inbox-bytes", type=int,
                        default=16 * 1024 * 1024)
    parser.add_argument("--max-outbox-bytes", type=int,
                        default=8 * 1024 * 1024)
    parser.add_argument("--max-rejected-bytes", type=int,
                        default=4 * 1024 * 1024)
    parser.add_argument("--max-snapshots", type=int, default=8)
    parser.add_argument("--max-ledger-keys", type=int, default=4096)
    parser.add_argument("--max-validation-cases", type=int, default=256)
    parser.add_argument("--max-receipts", type=int, default=512)
    parser.add_argument("--inject-fault", default=None,
                        help="crash-injection point (testing only)")
    parser.add_argument("--deny-network", action="store_true",
                        help="install seccomp network denial before running")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Unattended teacher-free Ocelot independent learner")
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run", help="run the supervised worker")
    _add_run_args(run_p)

    init_p = sub.add_parser("init", help="initialize disposable state")
    _add_state_arg(init_p)
    init_p.add_argument("--max-nodes", type=int, default=Config.max_nodes)
    init_p.add_argument("--max-checkpoint-bytes", type=int,
                        default=DEFAULT_MAX_CHECKPOINT_BYTES)

    status_p = sub.add_parser("status", help="read health/lock/cursor status")
    _add_state_arg(status_p)
    status_p.add_argument("--verify-load", action="store_true")
    health_p = sub.add_parser("health", help="alias of status")
    _add_state_arg(health_p)
    health_p.add_argument("--verify-load", action="store_true")

    rb_p = sub.add_parser("rollback", help="verified rollback to a snapshot")
    _add_state_arg(rb_p)
    rb_p.add_argument("--to-generation", type=int, required=True)
    rb_p.add_argument("--reason", default="")
    rb_p.add_argument("--max-snapshots", type=int, default=8)

    mig_p = sub.add_parser(
        "migrate", help="install missing graph-native seeds into existing state")
    _add_state_arg(mig_p)
    mig_p.add_argument("--allow-nonclean", action="store_true",
                       help="migrate a non-clean state (review before use)")
    mig_p.add_argument("--max-snapshots", type=int, default=8)

    args = parser.parse_args(argv)
    if args.command == "run":
        config = _config_from_args(args)
        return run_worker(config)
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
            config = Config(state=paths.root, max_nodes=args.max_nodes,
                            max_checkpoint_bytes=args.max_checkpoint_bytes)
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
            print(json.dumps({"status": "stopped_by_flag",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_STOP
        except LimitExceeded as exc:
            print(json.dumps({"status": "limit_exceeded", "error": str(exc)}))
            return EXIT_LIMIT
        finally:
            lease.release()
    if args.command in {"status", "health"}:
        paths = Paths(Path(args.state).expanduser())
        result = status_state(paths, verify_load=bool(args.verify_load))
        print(json.dumps(result, indent=2, sort_keys=True))
        return EXIT_OK
    if args.command == "migrate":
        paths = Paths(Path(args.state).expanduser())
        try:
            result = migrate_state(
                paths, allow_nonclean=bool(args.allow_nonclean),
                config=Config(state=paths.root,
                              max_snapshots=int(args.max_snapshots)))
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        except StopFlagged as exc:
            print(json.dumps({"status": "stopped_by_flag",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_STOP
        except LeaseHeld as exc:
            print(json.dumps({"status": "lease_held",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_LEASE_HELD
        except StateCorrupt as exc:
            print(json.dumps({"status": "corrupt_or_ineligible_state",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_CORRUPT
        except LimitExceeded as exc:
            print(json.dumps({"status": "limit_exceeded", "error": str(exc)}))
            return EXIT_LIMIT
    if args.command == "rollback":
        paths = Paths(Path(args.state).expanduser())
        try:
            result = rollback_state(
                paths, to_generation=int(args.to_generation),
                config=Config(state=paths.root,
                              max_snapshots=int(args.max_snapshots)),
                reason=args.reason)
            print(json.dumps(result, indent=2, sort_keys=True))
            return EXIT_OK
        except StopFlagged as exc:
            print(json.dumps({"status": "stopped_by_flag",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_STOP
        except LeaseHeld as exc:
            print(json.dumps({"status": "lease_held",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_LEASE_HELD
        except RollbackFailed as exc:
            print(json.dumps({"status": "rollback_failed",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_ROLLBACK
        except StateCorrupt as exc:
            print(json.dumps({"status": "corrupt_state",
                              "error": str(exc)}, sort_keys=True))
            return EXIT_CORRUPT
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
