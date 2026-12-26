#!/usr/bin/env python3
"""Guarded idempotent additive seed migration for a refinement state COPY.

Loads ``seeds/autonomous_experiment_refinement_live_reuse.json`` into an
existing stopped refinement state checkpoint, appending rules only (no nodes,
edges, productions, counters or ledger changes).  Writes one atomic generation
through the unmodified refinement module's commit machinery so the existing
``rollback --to-generation`` command restores the exact pre-migration state.

Guards:
  * refuses the default live state unless ``--allow-live-state`` is explicit;
  * refuses an active writer lease (exit 2) or STOP flag (exit 4);
  * refuses corrupt commit/checkpoint or a partial rule installation (exit 3);
  * idempotent replay is a no-op (status ``idle``, same generation/sha).
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

import scripts.ocelot_autonomous_experiment_refinement as ref  # noqa: E402

SEED_ID = "autonomous_experiment_refinement_live_reuse"
SEED_PATH = ROOT / "seeds" / f"{SEED_ID}.json"
BUILDER_PATH = ROOT / "tools/build_autonomous_experiment_refinement_live_reuse_seed.py"
MIGRATION_SCHEMA = "ocelot.experiment_refinement_live_reuse_migration.v1"
STATUS_SCHEMA = "ocelot.experiment_refinement_live_reuse_migration_status.v1"
DEFAULT_LIVE_STATE = ref.DEFAULT_STATE
PREFIX = "arlr_"

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_LEASE_HELD = 2
EXIT_CORRUPT = 3
EXIT_STOP = 4
EXIT_LIMIT = 5


class MigrationError(RuntimeError):
    exit_code = EXIT_ERROR


class LeaseHeld(MigrationError):
    exit_code = EXIT_LEASE_HELD


class StateCorrupt(MigrationError):
    exit_code = EXIT_CORRUPT


class StopFlagged(MigrationError):
    exit_code = EXIT_STOP


class LimitExceeded(MigrationError):
    exit_code = EXIT_LIMIT


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_seed() -> dict:
    if not SEED_PATH.is_file() or SEED_PATH.is_symlink():
        raise StateCorrupt("live reuse seed missing")
    try:
        seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        raise StateCorrupt(
            f"live reuse seed unreadable: {type(exc).__name__}") from exc
    if not isinstance(seed, dict) or seed.get("id") != SEED_ID:
        raise StateCorrupt("live reuse seed id mismatch")
    rules = seed.get("rules")
    if not isinstance(rules, list) or not rules:
        raise StateCorrupt("live reuse seed has no rules")
    if seed.get("nodes") or seed.get("edges") or seed.get("productions"):
        raise StateCorrupt("live reuse seed must be rules-only additive")
    names = [str(r.get("name") or "") for r in rules]
    if (any(not name.startswith(PREFIX) for name in names)
            or len(set(names)) != len(names)):
        raise StateCorrupt("live reuse seed rule names invalid")
    # Reproducibility guard against a stale hand-edited JSON.
    try:
        spec = importlib.util.spec_from_file_location(
            "build_live_reuse_seed", str(BUILDER_PATH))
        mod = importlib.util.module_from_spec(spec)
        assert spec is not None and spec.loader is not None
        spec.loader.exec_module(mod)
        if mod.build() != seed:
            raise StateCorrupt("live reuse seed differs from builder output")
    except StateCorrupt:
        raise
    except Exception as exc:
        raise StateCorrupt(
            f"live reuse builder check failed: {type(exc).__name__}") from exc
    return seed


def _rule_names(agent: Any) -> dict[str, bool]:
    out: dict[str, bool] = {}
    for row in agent.inner.export_rules():
        if isinstance(row, dict):
            name = str(row.get("name") or "")
            if name:
                out[name] = bool(row.get("active", True))
    return out


def _base_status(paths: ref.Paths, manifest: dict, agent: Any,
                 expected: list[str]) -> dict:
    names = _rule_names(agent)
    present = [name for name in expected if name in names]
    active = [name for name in expected if names.get(name) is True]
    try:
        active_lease, _holder = ref._lease_active(paths)
    except Exception:
        active_lease = False
    return {
        "schema": STATUS_SCHEMA,
        "version": "1.0.0",
        "state_dir": str(paths.root),
        "stop_flag_present": paths.stop.exists(),
        "lease_active": bool(active_lease),
        "generation": int(manifest.get("generation") or 0),
        "active_checkpoint": str(manifest.get("active_checkpoint") or ""),
        "checkpoint_sha256": str(manifest.get("checkpoint_sha256") or ""),
        "checkpoint_bytes": int(manifest.get("checkpoint_bytes") or 0),
        "graph": dict(manifest.get("graph") or {}),
        "seed_id": SEED_ID,
        "seed_sha256": _sha_file(SEED_PATH),
        "expected_rules": len(expected),
        "rules_present": len(present),
        "rules_active": len(active),
        "installed": len(active) == len(expected),
        "partial": 0 < len(present) < len(expected),
        "rule_names": expected,
        "snapshot_generations": [
            snap.get("generation")
            for snap in manifest.get("snapshots") or []
            if isinstance(snap, dict)],
    }


def status_state(state: Path) -> dict:
    paths = ref.Paths(state)
    seed = _load_seed()
    expected = [str(r["name"]) for r in seed["rules"]]
    try:
        manifest = ref._load_commit(paths)
        if manifest is None:
            raise StateCorrupt("commit manifest absent")
        agent = ref._verify_checkpoint(paths, manifest, load=True)
        if agent is None:
            raise StateCorrupt("checkpoint agent missing")
        try:
            return _base_status(paths, manifest, agent, expected)
        finally:
            with contextlib.suppress(Exception):
                agent.close()
    except ref.StopFlagged:
        raise
    except ref.StateCorrupt as exc:
        raise StateCorrupt(str(exc)) from exc


def migrate_state(state: Path, *, allow_live_state: bool = False,
                  max_snapshots: int = 8,
                  max_checkpoint_bytes: int = 64 * 1024 * 1024) -> dict:
    paths = ref.Paths(state)
    resolved = paths.root
    if str(resolved) == str(Path(DEFAULT_LIVE_STATE).expanduser().resolve()) \
            and not allow_live_state:
        raise StateCorrupt(
            "refusing default live refinement state without --allow-live-state")
    if paths.stop.exists():
        raise StopFlagged("refinement STOP flag present")
    seed = _load_seed()
    expected = [str(r["name"]) for r in seed["rules"]]
    paths.ensure()
    lease = ref.WriterLease(paths)
    try:
        try:
            lease.acquire()
        except ref.LeaseHeld as exc:
            raise LeaseHeld(str(exc)) from exc
        try:
            if paths.stop.exists():
                raise StopFlagged("refinement STOP flag present")
            manifest = ref._load_commit(paths)
            if manifest is None:
                raise StateCorrupt("commit manifest absent")
            previous_generation = int(manifest.get("generation") or 0)
            previous_sha = str(manifest.get("checkpoint_sha256") or "")
            agent = ref._verify_checkpoint(paths, manifest, load=True)
            if agent is None:
                raise StateCorrupt("checkpoint agent missing")
            try:
                names = _rule_names(agent)
                present = [name for name in expected if name in names]
                active = [name for name in expected
                          if names.get(name) is True]
                base = _base_status(paths, manifest, agent, expected)
                if len(active) == len(expected):
                    return {
                        "schema": MIGRATION_SCHEMA,
                        "version": "1.0.0",
                        "status": "idle",
                        "committed": False,
                        "already_installed": True,
                        "state_dir": str(resolved),
                        "generation": previous_generation,
                        "checkpoint_sha256": previous_sha,
                        "graph": base["graph"],
                        "expected_rules": len(expected),
                        "rules_active": len(active),
                        "rollback_generation": None,
                        "seed_id": SEED_ID,
                        "seed_sha256": _sha_file(SEED_PATH),
                    }
                if present:
                    raise StateCorrupt(
                        "partial live reuse rule installation detected")
                before_rules = len(agent.inner.export_rules())
                summary = agent.inner.load_seed_manifest(seed, agent.agent)
                if (int(summary.get("nodes") or 0) != 0
                        or int(summary.get("edges") or 0) != 0
                        or int(summary.get("productions") or 0) != 0
                        or int(summary.get("rules") or 0) != len(expected)):
                    raise StateCorrupt(
                        "live reuse seed install summary unexpected")
                after_names = _rule_names(agent)
                missing = [name for name in expected
                           if after_names.get(name) is not True]
                after_rules = len(agent.inner.export_rules())
                if missing or after_rules != before_rules + len(expected):
                    raise StateCorrupt(
                        "live reuse rule installation verification failed")
                config = ref.Config(
                    state=resolved,
                    max_snapshots=int(max_snapshots),
                    max_checkpoint_bytes=int(max_checkpoint_bytes))
                manifest = ref._commit_generation(
                    agent, paths, manifest, config=config,
                    label="live_reuse_seed_migration", phase="migration",
                    extra={
                        "live_reuse_seed": {
                            "seed_id": SEED_ID,
                            "seed_sha256": _sha_file(SEED_PATH),
                            "rule_count": len(expected),
                            "rules": expected,
                            "additive_rules_only": True,
                        }
                    })
                return {
                    "schema": MIGRATION_SCHEMA,
                    "version": "1.0.0",
                    "status": "migrated",
                    "committed": True,
                    "already_installed": False,
                    "state_dir": str(resolved),
                    "previous_generation": previous_generation,
                    "previous_checkpoint_sha256": previous_sha,
                    "generation": int(manifest.get("generation") or 0),
                    "checkpoint_sha256": str(
                        manifest.get("checkpoint_sha256") or ""),
                    "checkpoint_bytes": int(
                        manifest.get("checkpoint_bytes") or 0),
                    "graph": dict(manifest.get("graph") or {}),
                    "before_rule_count": before_rules,
                    "after_rule_count": after_rules,
                    "expected_rules": len(expected),
                    "rules_active": len(expected),
                    "rollback_generation": previous_generation,
                    "seed_id": SEED_ID,
                    "seed_sha256": _sha_file(SEED_PATH),
                }
            finally:
                with contextlib.suppress(Exception):
                    agent.close()
        finally:
            lease.release()
    except ref.StopFlagged as exc:
        raise StopFlagged(str(exc)) from exc
    except ref.StateCorrupt as exc:
        raise StateCorrupt(str(exc)) from exc
    except ref.LimitExceeded as exc:
        raise LimitExceeded(str(exc)) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Guarded additive live-reuse seed migration (copy-safe)")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("migrate", "status"):
        p = sub.add_parser(command)
        p.add_argument("--state", required=True)
        if command == "migrate":
            p.add_argument("--allow-live-state", action="store_true")
            p.add_argument("--max-snapshots", type=int, default=8)
            p.add_argument("--max-checkpoint-bytes", type=int,
                           default=64 * 1024 * 1024)
    args = parser.parse_args(argv)
    try:
        if args.command == "migrate":
            out = migrate_state(
                Path(args.state).expanduser(),
                allow_live_state=bool(args.allow_live_state),
                max_snapshots=int(args.max_snapshots),
                max_checkpoint_bytes=int(args.max_checkpoint_bytes))
            print(json.dumps(out, indent=2, sort_keys=True))
            return EXIT_OK
        out = status_state(Path(args.state).expanduser())
        print(json.dumps(out, indent=2, sort_keys=True))
        return EXIT_OK
    except (MigrationError, ref.RefinementError) as exc:
        code = int(getattr(exc, "exit_code", EXIT_ERROR))
        print(json.dumps({
            "status": "error" if code not in (EXIT_STOP,) else "stopped_by_flag",
            "error": str(exc),
            "error_type": type(exc).__name__,
        }, sort_keys=True))
        return code


if __name__ == "__main__":
    raise SystemExit(main())
