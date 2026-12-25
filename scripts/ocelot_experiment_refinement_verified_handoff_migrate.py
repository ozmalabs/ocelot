#!/usr/bin/env python3
"""Additive guarded handoff migration for a COPY of curiosity state.

Validates only provenance-bound, fully validated refinement outcomes
(producer=ocelot-autonomous-experiment-refinement) and installs the additive
consumer seed on the copy.  Generic provenance-verified observations, partial
records, spoofed producers and stale worker lineages are rejected without
modifying the target.  The live curiosity state is refused by default.
"""
from __future__ import annotations
import argparse, contextlib, datetime as _dt, fcntl, hashlib, json, os, sys, time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.experiment_refinement_verified_handoff import (  # noqa: E402
    POLICY_TYPE,
    counts as handoff_counts,
    project_audited_observation,
    validate_observation_record,
)
from scripts.ocelot_independent_worker import _settle_rules  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEED_ID = "autonomous_experiment_refinement_verified_handoff"
SEED_PATH = ROOT / "seeds" / f"{SEED_ID}.json"
CURIOSITY_COMMIT_SCHEMA = "ocelot.autonomous_curiosity_commit.v1"
MIGRATION_SCHEMA = "ocelot.experiment_refinement_verified_handoff_migration.v1"
DEFAULT_LIVE_CURIOSITY = str(Path.home() / ".local/state/ocelot-autonomous-curiosity")
EXIT_OK, EXIT_ERROR, EXIT_LEASE_HELD, EXIT_CORRUPT, EXIT_STOP, EXIT_LIMIT = 0, 1, 2, 3, 4, 5


class MigrationError(RuntimeError):
    exit_code = EXIT_ERROR
class LeaseHeld(MigrationError): exit_code = EXIT_LEASE_HELD
class StateCorrupt(MigrationError): exit_code = EXIT_CORRUPT
class StopFlagged(MigrationError): exit_code = EXIT_STOP
class LimitExceeded(MigrationError): exit_code = EXIT_LIMIT


def _now_iso():
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

def _sha_bytes(data): return hashlib.sha256(data).hexdigest()
def _canonical_json(obj): return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for c in iter(lambda: f.read(1024 * 1024), b""): h.update(c)
    return h.hexdigest()

def _write_fsync(path: Path, payload: bytes, *, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".tmp-{path.name}-{os.getpid()}-{time.time_ns()}"
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(payload); f.flush(); os.fsync(f.fileno())
        os.replace(str(tmp), str(path))
        with contextlib.suppress(OSError):
            dfd = os.open(str(path.parent), os.O_RDONLY)
            try: os.fsync(dfd)
            finally: os.close(dfd)
    finally:
        with contextlib.suppress(FileNotFoundError): tmp.unlink()

def _atomic_write_json(path: Path, obj: Any) -> None:
    _write_fsync(path, (json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))

class _Lease:
    def __init__(self, root: Path): self.root, self.path, self.fd = root, root / "curiosity.lock", None
    def __enter__(self):
        if self.path.is_symlink(): raise StateCorrupt("curiosity lock symlink")
        fd = os.open(str(self.path), os.O_RDWR | os.O_CREAT, 0o600)
        try: fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            os.close(fd); raise LeaseHeld("curiosity copy lease held") from exc
        self.fd = fd; return self
    def __exit__(self, *exc):
        if self.fd is not None:
            with contextlib.suppress(Exception): fcntl.flock(self.fd, fcntl.LOCK_UN)
            with contextlib.suppress(Exception): os.close(self.fd)
            self.fd = None

def _load_state(root: Path, max_bytes: int):
    commit = root / "commit.json"
    if not commit.is_file() or commit.is_symlink(): raise StateCorrupt("curiosity commit unavailable")
    try: manifest = json.loads(commit.read_text(encoding="utf-8"))
    except Exception as exc: raise StateCorrupt(f"curiosity commit unreadable: {type(exc).__name__}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema") != CURIOSITY_COMMIT_SCHEMA:
        raise StateCorrupt("curiosity commit schema mismatch")
    rel = str(manifest.get("active_checkpoint") or "")
    expected = str(manifest.get("checkpoint_sha256") or "")
    expected_bytes = int(manifest.get("checkpoint_bytes") or 0)
    if not rel or len(expected) != 64 or expected_bytes <= 0: raise StateCorrupt("curiosity commit incomplete")
    cand = (root / rel).resolve()
    try: cand.relative_to(root.resolve())
    except ValueError as exc: raise StateCorrupt("curiosity checkpoint escapes root") from exc
    if not cand.is_file() or cand.is_symlink(): raise StateCorrupt("curiosity checkpoint missing or symlink")
    if cand.stat().st_size > int(max_bytes): raise LimitExceeded("curiosity checkpoint exceeds bound")
    data = cand.read_bytes()
    if len(data) != expected_bytes: raise StateCorrupt("curiosity checkpoint size mismatch")
    if _sha_bytes(data) != expected: raise StateCorrupt("curiosity checkpoint sha mismatch")
    return manifest, cand

def _seed_installed(agent) -> bool:
    try: return any(agent.s.has_node(n) for n in agent.s.nodes(POLICY_TYPE))
    except Exception: return False

def _install_seed(agent) -> bool:
    if _seed_installed(agent): return False
    manifest = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    agent.inner.load_seed_manifest(manifest, agent.agent)
    return True

def _snapshot_entry(manifest: dict) -> dict:
    return {"generation": int(manifest["generation"]), "phase": str(manifest.get("phase") or ""),
            "label": str(manifest.get("label") or ""), "file": str(manifest["active_checkpoint"]),
            "sha256": str(manifest["checkpoint_sha256"]), "bytes": int(manifest.get("checkpoint_bytes") or 0),
            "nodes": int((manifest.get("graph") or {}).get("nodes") or 0),
            "edges": int((manifest.get("graph") or {}).get("edges") or 0),
            "rules": int((manifest.get("graph") or {}).get("rules") or 0),
            "created_at": str(manifest.get("updated_at") or _now_iso())}

def _resolve_expected_worker_sha(worker_state: Path | None, expected_sha: str) -> str:
    from_state = ""
    if worker_state is not None:
        root = Path(worker_state).expanduser().resolve()
        commit = root / "commit.json"
        if not commit.is_file(): raise StateCorrupt("worker commit unavailable")
        wm = json.loads(commit.read_text(encoding="utf-8"))
        from_state = str(wm.get("checkpoint_sha256") or "")
        if len(from_state) != 64: raise StateCorrupt("worker sha invalid")
    if expected_sha and from_state and expected_sha != from_state:
        raise StateCorrupt("expected worker sha disagrees")
    out = from_state or str(expected_sha or "")
    if len(out) != 64: raise StateCorrupt("expected worker sha required")
    return out

def migrate_copy(curiosity_state: Path, observations: Path, *,
                 expected_worker_sha: str,
                 max_checkpoint_bytes: int = 64 * 1024 * 1024,
                 max_records: int = 4096, max_snapshots: int = 64,
                 allow_live_state: bool = False) -> dict:
    root = Path(curiosity_state).expanduser().resolve()
    if root == Path(DEFAULT_LIVE_CURIOSITY).expanduser().resolve() and not allow_live_state:
        raise MigrationError("refusing live curiosity state; migrate a reviewed copy")
    if (root / "STOP").exists(): raise StopFlagged("curiosity STOP present")
    if not root.is_dir() or root.is_symlink(): raise StateCorrupt("curiosity copy invalid")
    manifest, checkpoint = _load_state(root, max_checkpoint_bytes)
    agent = None
    summary = {"schema": MIGRATION_SCHEMA, "version": "1.0.0", "status": "idle",
               "state_dir": str(root), "accepted": 0, "duplicates": 0, "rejected": 0,
               "rejected_reasons": {}, "graph_changed": False, "committed": False,
               "generation": int(manifest.get("generation") or 0),
               "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
               "expected_worker_sha256": expected_worker_sha}
    try:
        with _Lease(root):
            if (root / "STOP").exists(): raise StopFlagged("curiosity STOP present")
            try: agent = WorldAdapter.load(str(checkpoint))
            except Exception as exc: raise StateCorrupt(f"curiosity load failed: {type(exc).__name__}") from exc
            graph_changed = False; accepted = 0; seen = {}; raw_lines = []
            if observations.exists():
                with observations.open("r", encoding="utf-8") as handle:
                    for idx, line in enumerate(handle):
                        if idx >= int(max_records): raise LimitExceeded("record count bound")
                        if not line.strip(): continue
                        try: raw_lines.append(json.loads(line))
                        except Exception: raw_lines.append(None)
            for obj in raw_lines:
                parsed, reason = validate_observation_record(obj, expected_worker_sha=expected_worker_sha)
                if parsed is None:
                    summary["rejected"] += 1; summary["rejected_reasons"][reason] = int(summary["rejected_reasons"].get(reason) or 0) + 1; continue
                okey, psha = str(parsed["observation_key"]), str(parsed["payload_sha256"])
                if okey in seen:
                    if seen[okey] == psha: summary["duplicates"] += 1
                    else:
                        summary["rejected"] += 1; summary["rejected_reasons"]["duplicate_key_payload_conflict"] = int(summary["rejected_reasons"].get("duplicate_key_payload_conflict") or 0) + 1
                    continue
                seen[okey] = psha
                projected = project_audited_observation(agent, parsed)
                if projected.get("status") == "accepted":
                    summary["accepted"] += 1; accepted += 1; graph_changed = True
                elif projected.get("status") == "duplicate": summary["duplicates"] += 1
                else:
                    summary["rejected"] += 1; summary["rejected_reasons"][str(projected.get("status"))] = int(summary["rejected_reasons"].get(str(projected.get("status"))) or 0) + 1
            if accepted > 0 and _install_seed(agent): graph_changed = True
            if graph_changed and _settle_rules(agent, rounds=10, max_steps=40000) > 0: graph_changed = True
            if graph_changed:
                stats = {"nodes": int(agent.s.node_count()), "edges": int(agent.s.edge_count()), "rules": int(len(agent.inner.export_rules()))}
                if stats["nodes"] > 500000: raise LimitExceeded("node bound")
                generation = int(manifest.get("generation") or 0) + 1
                filename = f"gen-{generation:06d}.save"
                final_path = root / "checkpoints" / filename
                tmp = root / "checkpoints" / f".tmp-{filename}-{os.getpid()}-{time.time_ns()}"
                try:
                    agent.save(str(tmp))
                    with tmp.open("rb") as f: os.fsync(f.fileno())
                    size = tmp.stat().st_size
                    if size > int(max_checkpoint_bytes): raise LimitExceeded("checkpoint bound")
                    digest = _sha_file(tmp)
                    os.replace(str(tmp), str(final_path))
                    with contextlib.suppress(OSError):
                        dfd = os.open(str(final_path.parent), os.O_RDONLY)
                        try: os.fsync(dfd)
                        finally: os.close(dfd)
                finally:
                    with contextlib.suppress(FileNotFoundError): tmp.unlink()
                if (root / "STOP").exists(): raise StopFlagged("curiosity STOP before commit")
                nxt = dict(manifest)
                nxt.update({"schema": CURIOSITY_COMMIT_SCHEMA, "generation": generation, "phase": "handoff_migration", "label": "refinement_verified_handoff_migration", "updated_at": _now_iso(), "active_checkpoint": str(final_path.relative_to(root)), "checkpoint_sha256": digest, "checkpoint_bytes": size, "graph": stats})
                snaps = list(manifest.get("snapshots") or []); snaps.append(_snapshot_entry(nxt))
                while len(snaps) > max(2, int(max_snapshots)): snaps.pop(0)
                nxt["snapshots"] = snaps
                counters = dict(manifest.get("counters") or {}); counters["commits"] = int(counters.get("commits") or 0) + 1; counters["refinement_handoff_migrations"] = int(counters.get("refinement_handoff_migrations") or 0) + 1; nxt["counters"] = counters
                history = root / "history"; history.mkdir(parents=True, exist_ok=True)
                with contextlib.suppress(Exception): _write_fsync(history / f"commit-gen-{int(manifest.get('generation') or 0):06d}.json", (root / "commit.json").read_bytes())
                _atomic_write_json(root / "commit.json", nxt)
                summary.update({"status": "committed", "graph_changed": True, "committed": True, "generation": generation, "checkpoint_sha256": digest, "graph": stats})
            summary["counts"] = handoff_counts(agent)
            return summary
    finally:
        if agent is not None:
            with contextlib.suppress(Exception): agent.close()

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Additive guarded refinement handoff migration for a curiosity COPY")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("migrate", help="project audited refinement observations")
    p.add_argument("--curiosity-state", required=True)
    p.add_argument("--observations", required=True)
    p.add_argument("--worker-state", default=None)
    p.add_argument("--expected-worker-sha", default="")
    p.add_argument("--max-checkpoint-bytes", type=int, default=64 * 1024 * 1024)
    p.add_argument("--max-records", type=int, default=4096)
    p.add_argument("--max-snapshots", type=int, default=64)
    p.add_argument("--allow-live-state", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "migrate":
        try:
            worker_sha = _resolve_expected_worker_sha(Path(args.worker_state) if args.worker_state else None, str(args.expected_worker_sha or ""))
            summary = migrate_copy(Path(args.curiosity_state).expanduser(), Path(args.observations).expanduser(),
                                   expected_worker_sha=worker_sha,
                                   max_checkpoint_bytes=int(args.max_checkpoint_bytes),
                                   max_records=int(args.max_records),
                                   max_snapshots=int(args.max_snapshots),
                                   allow_live_state=bool(args.allow_live_state))
            print(json.dumps(summary, indent=2, sort_keys=True))
            return EXIT_OK
        except MigrationError as exc:
            print(json.dumps({"status": "stopped_by_flag" if isinstance(exc, StopFlagged) else "error", "schema": MIGRATION_SCHEMA, "error": str(exc)}, sort_keys=True))
            return int(getattr(exc, "exit_code", EXIT_ERROR))
    return EXIT_ERROR

if __name__ == "__main__":
    raise SystemExit(main())
