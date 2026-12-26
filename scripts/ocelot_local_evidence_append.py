#!/usr/bin/env python3
"""Durable append helper for real local Ocelot evidence producers.

This is the documented passive intake path: a local producer writes
``ocelot.local_evidence.v1`` JSON objects (or JSONL) to the worker's protected
``inbox/evidence.jsonl`` with fsync. Stable producer-side ``event_key`` is
preserved; when omitted the helper derives a deterministic key from the
canonical provenance+kind+payload so re-sending the same observation is
idempotent after worker restart.

Only schema validation + durable append live here — no agent decision.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from scripts.ocelot_independent_worker import (  # noqa: E402
    EVIDENCE_SCHEMA,
    LimitExceeded,
    Paths,
    _append_line_fsync,
    _canonical_json,
    _now_iso,
    _sha_bytes,
    _validate_evidence,
)


def prepare_event(obj: Any, *, producer: str | None = None,
                  source: str | None = None, observed_at: str | None = None,
                  derive_key: bool = True) -> tuple[dict | None, str | None]:
    if not isinstance(obj, dict):
        return None, "event_not_object"
    event = json.loads(json.dumps(obj, ensure_ascii=False))
    if event.get("schema") is None:
        event["schema"] = EVIDENCE_SCHEMA
    prov = event.get("provenance")
    if not isinstance(prov, dict):
        prov = {}
        event["provenance"] = prov
    if producer and not prov.get("producer"):
        prov["producer"] = producer
    if source is not None and not prov.get("source"):
        prov["source"] = source
    if observed_at and not prov.get("observed_at"):
        prov["observed_at"] = observed_at
    if not prov.get("observed_at"):
        prov["observed_at"] = _now_iso()
    if not event.get("event_key"):
        if not derive_key:
            return None, "event_key_missing"
        seed = {
            "kind": event.get("kind"),
            "payload": event.get("payload"),
            "provenance": {
                k: v for k, v in prov.items()
                if k not in {"observed_at", "source_sha256", "payload_sha256"}
            },
        }
        event["event_key"] = "ev_" + _sha_bytes(_canonical_json(seed))[:32]
    raw = json.dumps(event, sort_keys=True, ensure_ascii=False).encode("utf-8")
    valid, error, _digest = _validate_evidence(raw)
    if error is not None or valid is None:
        return None, str(error)
    return valid, None


def append_events(state: Path | str, events: list[dict], *,
                  producer: str | None = None, source: str | None = None,
                  observed_at: str | None = None, derive_key: bool = True,
                  max_inbox_bytes: int = 16 * 1024 * 1024) -> dict:
    paths = Paths(Path(state).expanduser())
    paths.ensure()
    if paths.stop.exists():
        return {
            "schema": "ocelot.local_evidence_append.v1",
            "state_dir": str(paths.root),
            "inbox": str(paths.inbox),
            "appended": [],
            "rejected": [],
            "error": "stopped_by_flag",
        }
    appended: list[dict] = []
    rejected: list[dict] = []
    # Serialise appends against every other producer (bridge, local helpers)
    # so complete JSONL lines never interleave.  The lock is released on
    # process death by the kernel; the worker's separate worker.lock keeps
    # its single-writer commit lease.
    lock_path = paths.inbox_dir / "append.lock"
    lock_fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.chmod(lock_path, 0o600)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        try:
            for index, obj in enumerate(events):
                prepared, error = prepare_event(
                    obj, producer=producer, source=source,
                    observed_at=observed_at, derive_key=derive_key)
                if prepared is None:
                    rejected.append({"index": index, "error": error})
                    continue
                raw = json.dumps(prepared, sort_keys=True,
                                 ensure_ascii=False).encode("utf-8")
                # Re-validate after canonical serialisation.
                valid, error, digest = _validate_evidence(raw)
                if valid is None or error is not None:
                    rejected.append({"index": index, "error": error})
                    continue
                offset = (paths.inbox.stat().st_size
                          if paths.inbox.exists() else 0)
                size = _append_line_fsync(
                    paths.inbox, valid, max_bytes=max_inbox_bytes)
                appended.append({
                    "index": index,
                    "event_key": valid["event_key"],
                    "kind": valid["kind"],
                    "event_sha256": digest,
                    "offset": offset,
                    "bytes": size,
                })
        except LimitExceeded as exc:
            return {
                "schema": "ocelot.local_evidence_append.v1",
                "state_dir": str(paths.root),
                "inbox": str(paths.inbox),
                "appended": appended,
                "rejected": rejected,
                "error": f"inbox_limit:{exc}",
            }
    finally:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(lock_fd)
    return {
        "schema": "ocelot.local_evidence_append.v1",
        "state_dir": str(paths.root),
        "inbox": str(paths.inbox),
        "inbox_bytes": paths.inbox.stat().st_size if paths.inbox.exists() else 0,
        "appended": appended,
        "rejected": rejected,
    }


def _load_events(path: str) -> list[dict]:
    if path == "-":
        text = sys.stdin.read()
    else:
        text = Path(path).read_text(encoding="utf-8")
    stripped = text.strip()
    if not stripped:
        return []
    try:
        loaded = json.loads(stripped)
        if isinstance(loaded, list):
            return [item for item in loaded if isinstance(item, dict)]
        if isinstance(loaded, dict):
            # A top-level JSONL stream is not one JSON object when multiple
            # lines are present; json.loads above would already fail then.
            return [loaded]
    except json.JSONDecodeError:
        pass
    out = []
    for line in text.splitlines():
        if not line.strip():
            continue
        out.append(json.loads(line))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Append durable local evidence to an Ocelot worker inbox")
    parser.add_argument("--state", required=True,
                        help="worker protected state directory")
    parser.add_argument("--events", required=True,
                        help="JSON event, JSONL file, or - for stdin")
    parser.add_argument("--producer", default="local-producer")
    parser.add_argument("--source", default=None)
    parser.add_argument("--observed-at", default=None)
    parser.add_argument("--no-derive-key", action="store_true")
    parser.add_argument("--max-inbox-bytes", type=int,
                        default=16 * 1024 * 1024)
    args = parser.parse_args(argv)
    try:
        events = _load_events(args.events)
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({"error": f"event_input_unreadable:{exc}"}))
        return 2
    source = args.source or (args.events if args.events != "-" else "stdin")
    result = append_events(
        args.state, events, producer=args.producer, source=source,
        observed_at=args.observed_at,
        derive_key=not args.no_derive_key,
        max_inbox_bytes=args.max_inbox_bytes)
    print(json.dumps(result, indent=2, sort_keys=True, ensure_ascii=False))
    return 0 if not result.get("error") and not result.get("rejected") else 1


if __name__ == "__main__":
    raise SystemExit(main())
