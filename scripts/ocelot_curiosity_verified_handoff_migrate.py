#!/usr/bin/env python3
"""Additive guarded handoff migration for a COPY of curiosity state.

The live curiosity investigator's existing external-observation rule accepts
any provenance-verified record as "new evidence" and closes the gap without
judging the observed outcome.  This tool works only on an explicit COPY: it
installs ``seeds/autonomous_curiosity_verified_handoff.json`` additively,
strictly validates audited ``ocelot.curiosity_observation.v1`` records from the
experiment module, projects only validated records with the generic
provenance gate disabled, and lets the additive Rust rules retain verified
diagnoses or refute gaps.  Unsupported/partial/spoofed records are rejected
without modifying the target gap.

The source live curiosity state is never touched by this repository work; the
operator runs this on a stopped copy after review.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import socket
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.curiosity_verified_handoff import (  # noqa: E402
    EXTERNAL_OBS_TYPE,
    POLICY_TYPE,
    counts as handoff_counts,
    project_audited_observation,
    validate_observation_record,
)
from scripts.ocelot_independent_worker import _settle_rules  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_curiosity_verified_handoff"
SEED_PATH = ROOT / "seeds" / f"{SEED_ID}.json"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
MIGRATION_SCHEMA = "ocelot.curiosity_verified_handoff_migration.v1"
DEFAULT_LIVE_CURIOSITY = str(
    Path.home() / ".local/state/ocelot-autonomous-curiosity")

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5


class MigrationError(RuntimeError):
    exit_code = EXIT_ERROR


class StateCorrupt(MigrationError):
    exit_code = EXIT_CORRUPT


class StopFlagged(MigrationError):
    exit_code = EXIT_STOP


class LeaseHeld(MigrationError):
    exit_code = EXIT_LEASE_HELD


class LimitExceeded(MigrationError):
    exit_code = EXIT_LIMIT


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


def _atomic_write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{path.name}-{os.getpid()}-{time.time_ns()}"
    payload = (json.dumps(obj, indent=2, sort_keys=True,
                          ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(tmp), str(path))
        try:
            dirfd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        except OSError:
            pass
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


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
        try:
            dirfd = os.open(str(path.parent), os.O_RDONLY)
            try:
                os.fsync(dirfd)
            finally:
                os.close(dirfd)
        except OSError:
            pass
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


class _Lease:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.path = root / "curiosity.lock"
        self.fd: int | None = None

    def __enter__(self) -> "_Lease":
        if self.path.is_symlink():
            raise StateCorrupt("curiosity lock must not be symlink")
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd)
            raise LeaseHeld("curiosity copy writer lease is held") from exc
        self.fd = fd
        return self

    def __exit__(self, *exc: Any) -> None:
        if self.fd is not None:
            with contextlib.suppress(Exception):
                fcntl.flock(self.fd, fcntl.LOCK_UN)
            with contextlib.suppress(Exception):
                os.close(self.fd)
            self.fd = None


def _load_state(root: Path, max_bytes: int) -> tuple[dict, Path]:
    commit_path = root / "commit.json"
    if not commit_path.is_file() or commit_path.is_symlink():
        raise StateCorrupt("curiosity commit manifest unavailable")
    try:
        manifest = json.loads(commit_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise StateCorrupt(
            f"curiosity commit manifest unreadable: {type(exc).__name__}"
        ) from exc
    if not isinstance(manifest, dict) or manifest.get(
            "schema") != CURIOSITY_COMMIT_SCHEMA:
        raise StateCorrupt("curiosity commit manifest schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected_sha = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or not expected_sha or expected_bytes <= 0:
        raise StateCorrupt("curiosity commit manifest incomplete")
    candidate = (root / rel).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise StateCorrupt("curiosity checkpoint escapes state dir") from exc
    if not candidate.is_file() or candidate.is_symlink():
        raise StateCorrupt("curiosity checkpoint missing or symlinked")
    if candidate.stat().st_size > int(max_bytes):
        raise LimitExceeded("curiosity checkpoint exceeds bound")
    data = candidate.read_bytes()
    if len(data) != expected_bytes:
        raise StateCorrupt("curiosity checkpoint size mismatch")
    if _sha_bytes(data) != expected_sha:
        raise StateCorrupt("curiosity checkpoint sha256 mismatch")
    return manifest, candidate


def _seed_installed(agent: Any) -> bool:
    try:
        return any(agent.s.has_node(node)
                   for node in agent.s.nodes(POLICY_TYPE))
    except Exception:
        return False


def _install_seed(agent: Any) -> bool:
    if _seed_installed(agent):
        return False
    manifest = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    agent.inner.load_seed_manifest(manifest, agent.agent)
    return True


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


def _resolve_expected_worker_sha(worker_state: Path | None,
                                 expected_sha: str) -> str:
    from_state = ""
    if worker_state is not None:
        root = Path(worker_state).expanduser().resolve()
        commit_path = root / "commit.json"
        if not commit_path.is_file() or commit_path.is_symlink():
            raise StateCorrupt("worker commit manifest unavailable")
        try:
            wm = json.loads(commit_path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise StateCorrupt(
                f"worker commit manifest unreadable: {type(exc).__name__}"
            ) from exc
        from_state = str(wm.get("checkpoint_sha256") or "")
        if len(from_state) != 64:
            raise StateCorrupt("worker checkpoint sha invalid")
    if expected_sha and from_state and expected_sha != from_state:
        raise StateCorrupt("expected worker sha disagrees with worker state")
    resolved = from_state or str(expected_sha or "")
    if len(resolved) != 64:
        raise StateCorrupt("expected worker checkpoint sha required")
    return resolved


def migrate_copy(curiosity_state: Path, observations: Path, *,
                 expected_worker_sha: str,
                 max_checkpoint_bytes: int = 64 * 1024 * 1024,
                 max_records: int = 4096,
                 max_snapshots: int = 64,
                 allow_live_state: bool = False) -> dict:
    root = Path(curiosity_state).expanduser().resolve()
    live = Path(DEFAULT_LIVE_CURIOSITY).expanduser().resolve()
    if root == live and not allow_live_state:
        raise MigrationError(
            "refusing live curiosity state; migrate a reviewed copy")
    if (root / "STOP").exists():
        raise StopFlagged("curiosity STOP flag present; refusing migration")
    if not root.is_dir() or root.is_symlink():
        raise StateCorrupt("curiosity copy state directory invalid")
    manifest, checkpoint = _load_state(root, max_checkpoint_bytes)
    agent = None
    summary: dict[str, Any] = {
        "schema": MIGRATION_SCHEMA,
        "version": "1.0.0",
        "status": "idle",
        "state_dir": str(root),
        "accepted": 0,
        "duplicates": 0,
        "rejected": 0,
        "rejected_reasons": {},
        "graph_changed": False,
        "committed": False,
        "generation": int(manifest.get("generation") or 0),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "expected_worker_sha256": expected_worker_sha,
    }
    try:
        with _Lease(root):
            if (root / "STOP").exists():
                raise StopFlagged("curiosity STOP flag present")
            try:
                agent = WorldAdapter.load(str(checkpoint))
            except Exception as exc:  # noqa: BLE001
                raise StateCorrupt(
                    f"curiosity checkpoint load failed: "
                    f"{type(exc).__name__}") from exc
            graph_changed = False
            accepted_count = 0
            seen: dict[str, str] = {}
            raw_lines: list[Any] = []
            if observations.exists():
                try:
                    with observations.open("r", encoding="utf-8") as handle:
                        for index, line in enumerate(handle):
                            if index >= int(max_records):
                                raise LimitExceeded(
                                    "observation record count bound exceeded")
                            if not line.strip():
                                continue
                            try:
                                raw_lines.append(json.loads(line))
                            except Exception:
                                raw_lines.append(None)
                except OSError as exc:
                    raise StateCorrupt(
                        f"observations unreadable: {type(exc).__name__}"
                    ) from exc
            for obj in raw_lines:
                parsed, reason = validate_observation_record(
                    obj, expected_worker_sha=expected_worker_sha)
                if parsed is None:
                    summary["rejected"] += 1
                    reasons = summary["rejected_reasons"]
                    reasons[reason] = int(reasons.get(reason) or 0) + 1
                    continue
                obs_key = str(parsed["observation_key"])
                psha = str(parsed["payload_sha256"])
                if obs_key in seen:
                    if seen[obs_key] == psha:
                        summary["duplicates"] += 1
                    else:
                        summary["rejected"] += 1
                        reasons = summary["rejected_reasons"]
                        reasons["duplicate_key_payload_conflict"] = int(
                            reasons.get("duplicate_key_payload_conflict")
                            or 0) + 1
                    continue
                seen[obs_key] = psha
                projected = project_audited_observation(agent, parsed)
                status = str(projected.get("status") or "")
                if status == "accepted":
                    summary["accepted"] += 1
                    accepted_count += 1
                    graph_changed = True
                elif status == "duplicate":
                    summary["duplicates"] += 1
                else:
                    summary["rejected"] += 1
                    reasons = summary["rejected_reasons"]
                    reasons[status] = int(reasons.get(status) or 0) + 1
            if accepted_count > 0 and _install_seed(agent):
                graph_changed = True
            if graph_changed:
                steps = _settle_rules(agent, rounds=10, max_steps=40000)
                if steps > 0:
                    graph_changed = True
            if graph_changed:
                stats = {
                    "nodes": int(agent.s.node_count()),
                    "edges": int(agent.s.edge_count()),
                    "rules": int(len(agent.inner.export_rules())),
                }
                if stats["nodes"] > 500_000:
                    raise LimitExceeded("node bound exceeded")
                generation = int(manifest.get("generation") or 0) + 1
                filename = f"gen-{generation:06d}.save"
                final_path = root / "checkpoints" / filename
                tmp_path = root / "checkpoints" / (
                    f".tmp-{filename}-{os.getpid()}-{time.time_ns()}")
                try:
                    agent.save(str(tmp_path))
                    with tmp_path.open("rb") as handle:
                        os.fsync(handle.fileno())
                    size = tmp_path.stat().st_size
                    if size > int(max_checkpoint_bytes):
                        raise LimitExceeded(
                            "migrated checkpoint exceeds byte bound")
                    digest = _sha_file(tmp_path)
                    os.replace(str(tmp_path), str(final_path))
                    try:
                        dirfd = os.open(str(final_path.parent), os.O_RDONLY)
                        try:
                            os.fsync(dirfd)
                        finally:
                            os.close(dirfd)
                    except OSError:
                        pass
                finally:
                    with contextlib.suppress(FileNotFoundError):
                        tmp_path.unlink()
                if (root / "STOP").exists():
                    raise StopFlagged("curiosity STOP flag before commit")
                next_manifest = dict(manifest)
                next_manifest.update({
                    "schema": CURIOSITY_COMMIT_SCHEMA,
                    "generation": generation,
                    "phase": "handoff_migration",
                    "label": "verified_handoff_migration",
                    "updated_at": _now_iso(),
                    "active_checkpoint": str(final_path.relative_to(root)),
                    "checkpoint_sha256": digest,
                    "checkpoint_bytes": size,
                    "graph": stats,
                })
                snapshots = list(manifest.get("snapshots") or [])
                snapshots.append(_snapshot_entry(next_manifest))
                keep = max(2, int(max_snapshots))
                while len(snapshots) > keep:
                    snapshots.pop(0)
                next_manifest["snapshots"] = snapshots
                counters = dict(manifest.get("counters") or {})
                counters["handoff_migrations"] = int(
                    counters.get("handoff_migrations") or 0) + 1
                counters["commits"] = int(counters.get("commits") or 0) + 1
                next_manifest["counters"] = counters
                history = root / "history"
                history.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(Exception):
                    _write_fsync(
                        history / (
                            f"commit-gen-{int(manifest.get('generation') or 0):06d}.json"),
                        (root / "commit.json").read_bytes())
                _atomic_write_json(root / "commit.json", next_manifest)
                summary.update({
                    "status": "committed",
                    "graph_changed": True,
                    "committed": True,
                    "generation": generation,
                    "checkpoint_sha256": digest,
                    "graph": stats,
                })
            summary["counts"] = handoff_counts(agent)
            return summary
    finally:
        if agent is not None:
            with contextlib.suppress(Exception):
                agent.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Additive guarded handoff migration for a COPY of "
                    "curiosity state")
    sub = parser.add_subparsers(dest="command", required=True)
    mig = sub.add_parser("migrate", help="project audited observations")
    mig.add_argument("--curiosity-state", required=True)
    mig.add_argument("--observations", required=True)
    mig.add_argument("--worker-state", default=None)
    mig.add_argument("--expected-worker-sha", default="")
    mig.add_argument("--max-checkpoint-bytes", type=int,
                     default=64 * 1024 * 1024)
    mig.add_argument("--max-records", type=int, default=4096)
    mig.add_argument("--max-snapshots", type=int, default=64)
    mig.add_argument("--allow-live-state", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "migrate":
        try:
            worker_sha = _resolve_expected_worker_sha(
                Path(args.worker_state) if args.worker_state else None,
                str(args.expected_worker_sha or ""))
            summary = migrate_copy(
                Path(args.curiosity_state).expanduser(),
                Path(args.observations).expanduser(),
                expected_worker_sha=worker_sha,
                max_checkpoint_bytes=int(args.max_checkpoint_bytes),
                max_records=int(args.max_records),
                max_snapshots=int(args.max_snapshots),
                allow_live_state=bool(args.allow_live_state))
            print(json.dumps(summary, indent=2, sort_keys=True))
            return EXIT_OK
        except MigrationError as exc:
            print(json.dumps({
                "status": "stopped_by_flag" if isinstance(exc, StopFlagged)
                else "error",
                "schema": MIGRATION_SCHEMA,
                "error": str(exc),
            }, sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
