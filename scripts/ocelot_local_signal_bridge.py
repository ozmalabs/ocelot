#!/usr/bin/env python3
"""Deployable read-only bridge from local daemon sources to the worker inbox.

Mechanical host I/O only.  It never mutates the daemon, its checkpoint,
sockets or state; it reads:

* the daemon's atomic ``chat_history.json`` turns (post-cutoff only, agent
  updates skipped, stable content identity, per-turn isolated sessions);
* read-only structured local signal files (``correction``, ``concern``,
  ``outcome`` and held-out ``validation_case``) with explicit provenance and
  explicit post-cutoff observation timestamps;
* optionally the daemon's read-only loopback HTTP ``GET /api/self_concerns``
  endpoint (never a non-loopback host), with baseline-snapshot non-backfill.

It appends `ocelot.local_evidence.v1` records to the worker inbox through
``scripts/ocelot_local_evidence_append.py`` (fsynced, serialised by flock),
tracks a bounded durable dedup ledger in ``<worker_state>/bridge/state.json``
and respects ``<worker_state>/STOP`` and inbox/outbox/ledger quotas.

All decisions about predictions, residuals, concerns, requests, confirmation
and retirement remain in the Rust graph rules of
``seeds/local_conversation_signal_learning.json``.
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
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from scripts.ocelot_independent_worker import (  # noqa: E402
    EVIDENCE_SCHEMA,
    Paths,
    _atomic_write_json,
    _canonical_json,
    _fsync_dir,
    _now_iso,
    _sha_bytes,
    _validate_evidence,
)
from scripts.ocelot_local_evidence_append import append_events  # noqa: E402

BRIDGE_SCHEMA = "ocelot.local_signal_bridge.v1"
BRIDGE_STATE_SCHEMA = "ocelot.local_signal_bridge_state.v1"
SIGNAL_SCHEMA = "ocelot.local_signal.v1"
DEFAULT_CUTOFF_EPOCH = 1797627239
DEFAULT_DAEMON_STATE = str(
    Path.home() / ".local/state/jabberwock-local-qwen")
DEFAULT_WORKER_STATE = str(
    os.environ.get("OCELOT_WORKER_STATE")
    or (Path.home() / ".local/state/ocelot-independent-worker"))
DEFAULT_SIGNALS_DIRNAME = "local-signals"

EXIT_OK = 0
EXIT_LEASE = 2
EXIT_ERROR = 3
EXIT_STOP = 4
EXIT_LIMIT = 5

RESOLVED_CONCERN_STATUSES = frozenset({
    "resolved", "retired", "processed", "closed", "done", "dismissed",
})
AGENT_UPDATE_MARKERS = (
    "[self-improvement update]",
    "[self-improvement",
    "[agent update",
    "[system update",
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class BridgeError(RuntimeError):
    pass


def _iso_from_epoch(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(
        float(epoch), _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_epoch(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        try:
            number = float(text)
            if math.isfinite(number):
                return number
        except ValueError:
            pass
        candidate = text[:-1] + "+00:00" if text.endswith("Z") else text
        try:
            parsed = _dt.datetime.fromisoformat(candidate)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=_dt.timezone.utc)
            return parsed.timestamp()
        except ValueError:
            return None
    return None


def _sha_text(value: str) -> str:
    return _sha_bytes(value.encode("utf-8"))


def _payload_sha(payload: Any) -> str:
    return _sha_bytes(_canonical_json(payload))


def turn_source_digest(turn: dict) -> str:
    """Stable content identity preserved across daemon history merge/rotation.

    The daemon's ``_merge_chat_turns`` deliberately keeps only
    ``text``, ``reply``, ``heard``, ``ts`` and may drop ``turn_id`` /
    ``reply_from``; identity is therefore computed from those preserved
    fields only (never from list index or a droppable id).
    """
    canonical = {
        "kind": "chat_history_turn_v1",
        "text": str(turn.get("text") or "").strip(),
        "reply": str(turn.get("reply") or "").strip(),
        "heard": list(turn.get("heard") or []),
        "ts": float(turn.get("ts")),
    }
    return _sha_bytes(_canonical_json(canonical))


def is_agent_update_turn(turn: dict) -> bool:
    """Mechanical skip for internal agent/self-improvement updates."""
    text = str(turn.get("text") or "").strip()
    if not text:
        return True
    lower = text.casefold()
    if any(lower.startswith(marker) for marker in AGENT_UPDATE_MARKERS):
        return True
    speaker = str(turn.get("speaker") or "").strip().casefold()
    if speaker in {"agent", "assistant", "system"}:
        return True
    if (str(turn.get("reply_from") or "").casefold() == "agent"
            and turn.get("turn_id") is None
            and text.startswith("[")):
        return True
    return False


def _turn_evidence(turn: dict, *, cutoff: float,
                   max_text_chars: int) -> tuple[dict | None, str]:
    """Convert one post-cutoff daemon turn into one observation event."""
    if not isinstance(turn, dict):
        return None, "turn_not_object"
    text = str(turn.get("text") or "").strip()
    if not text:
        return None, "turn_text_empty"
    ts = _parse_epoch(turn.get("ts"))
    if ts is None:
        return None, "turn_undated"
    if ts <= cutoff:
        return None, "pre_cutoff"
    if is_agent_update_turn(turn):
        return None, "agent_update"
    if len(text) > max_text_chars:
        return None, "text_quota_exceeded"
    digest = turn_source_digest(turn)
    source_id = f"chat_turn:{digest[:32]}"
    session_id = f"chat_turn:{digest[:24]}"  # reliable session absent -> isolate
    payload = {
        "text": text,
        "speaker": "interlocutor",
        "session_id": session_id,
        "source_id": source_id,
    }
    event = {
        "schema": EVIDENCE_SCHEMA,
        "event_key": f"chat_turn_{digest[:40]}",
        "kind": "turn",
        "provenance": {
            "producer": "ocelot-chat-history-bridge",
            "source": f"jabberwock.chat_history.v1:{source_id}",
            "observed_at": _iso_from_epoch(ts),
            "source_sha256": digest,
            "payload_sha256": _payload_sha(payload),
        },
        "payload": payload,
    }
    return event, "ok"


def _signal_evidence(record: Any, *, source_file: Path, cutoff: float,
                     file_mtime: float, max_text_chars: int
                     ) -> tuple[dict | None, str, str | None]:
    """Validate one structured local signal into an evidence event.

    Returns (event, reason, stable_identity).  Freshness requires an explicit
    observation timestamp strictly after the cutoff AND a signal file modified
    after the cutoff; no backfill.
    """
    if not isinstance(record, dict):
        return None, "signal_not_object", None
    schema = record.get("schema")
    if schema not in (None, SIGNAL_SCHEMA, EVIDENCE_SCHEMA):
        return None, "signal_schema_unknown", None
    if file_mtime <= cutoff:
        return None, "stale_signal_file", None
    kind = str(record.get("kind") or "")
    if kind not in {"correction", "concern", "outcome", "validation_case"}:
        return None, "signal_kind_unknown", None
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return None, "signal_payload_missing", None
    prov = record.get("provenance")
    if not isinstance(prov, dict):
        return None, "signal_provenance_missing", None
    producer = prov.get("producer")
    source = prov.get("source")
    if not isinstance(producer, str) or not producer.strip():
        return None, "signal_producer_missing", None
    if not isinstance(source, str) or not source.strip():
        return None, "signal_source_missing", None
    observed_epoch = _parse_epoch(
        prov.get("observed_at_epoch",
                 prov.get("observed_at", record.get("observed_at_epoch"))))
    if observed_epoch is None:
        return None, "signal_undated", None
    if observed_epoch <= cutoff:
        return None, "signal_pre_cutoff", None
    for key in ("text", "correction_text", "content"):
        value = payload.get(key)
        if isinstance(value, str) and len(value) > max_text_chars:
            return None, "text_quota_exceeded", None
    identity_seed = {
        "kind": kind,
        "producer": producer.strip(),
        "source": source.strip(),
        "payload": payload,
    }
    identity_digest = _sha_bytes(_canonical_json(identity_seed))
    stable_identity = f"signal:{identity_digest}"
    event_key = record.get("event_key")
    if not isinstance(event_key, str) or not event_key.strip() or \
            len(event_key) > 256:
        event_key = "bridge_" + kind + "_" + identity_digest[:36]
    provenance = {
        "producer": producer.strip(),
        "source": source.strip(),
        "observed_at": _iso_from_epoch(observed_epoch),
        "source_sha256": identity_digest,
        "payload_sha256": _payload_sha(payload),
    }
    event = {
        "schema": EVIDENCE_SCHEMA,
        "event_key": event_key,
        "kind": kind,
        "provenance": provenance,
        "payload": payload,
    }
    return event, "ok", stable_identity


def _read_chat_turns(daemon_state: Path) -> tuple[list[dict], dict]:
    path = daemon_state / "chat_history.json"
    info = {
        "path": str(path),
        "exists": path.is_file(),
        "sha256": None,
        "turn_count": 0,
        "error": None,
    }
    if not path.is_file():
        return [], info
    try:
        raw = path.read_bytes()
        info["sha256"] = _sha_bytes(raw)
        parsed = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001 -- corrupt snapshot -> no turns
        info["error"] = f"{type(exc).__name__}"
        return [], info
    turns = parsed.get("turns") if isinstance(parsed, dict) else parsed
    if not isinstance(turns, list):
        info["error"] = "turns_not_list"
        return [], info
    rows = [row for row in turns if isinstance(row, dict)]
    info["turn_count"] = len(rows)
    return rows, info


def _read_signal_records(signals_dir: Path | None, *, cutoff: float,
                         max_files: int) -> tuple[list[tuple[Path, float, Any]],
                                                   int]:
    if signals_dir is None or not signals_dir.is_dir():
        return [], 0
    files = []
    try:
        for path in sorted(signals_dir.iterdir()):
            if path.name.startswith("."):
                continue
            if path.suffix not in {".json", ".jsonl"}:
                continue
            if not path.is_file() or path.is_symlink():
                continue
            files.append(path)
    except OSError:
        return [], 0
    skipped = max(0, len(files) - max_files)
    records: list[tuple[Path, float, Any]] = []
    for path in files[:max_files]:
        try:
            mtime = path.stat().st_mtime
            raw = path.read_bytes()
        except OSError:
            continue
        text = raw.decode("utf-8", "replace")
        if path.suffix == ".jsonl":
            for line in text.splitlines():
                if not line.strip():
                    continue
                try:
                    records.append((path, mtime, json.loads(line)))
                except Exception:
                    records.append((path, mtime, {"__invalid__": True}))
        else:
            try:
                parsed = json.loads(text)
            except Exception:
                records.append((path, mtime, {"__invalid__": True}))
                continue
            if isinstance(parsed, list):
                records.extend((path, mtime, item) for item in parsed)
            else:
                records.append((path, mtime, parsed))
    return records, skipped


def _parse_loopback_url(url: str) -> tuple[str, int, str]:
    text = str(url or "").strip()
    if not text.startswith("http://"):
        raise BridgeError("daemon url must be local http://loopback")
    rest = text[len("http://"):]
    slash = rest.find("/")
    authority = rest if slash < 0 else rest[:slash]
    path = "/" if slash < 0 else rest[slash:]
    if authority.startswith("["):
        end = authority.find("]")
        if end < 0:
            raise BridgeError("bad ipv6 loopback url")
        host = authority[1:end]
        port_text = authority[end + 1:]
        port = int(port_text[1:]) if port_text.startswith(":") else 80
    elif ":" in authority:
        host, port_text = authority.rsplit(":", 1)
        port = int(port_text)
    else:
        host, port = authority, 80
    if host.casefold() not in LOOPBACK_HOSTS:
        raise BridgeError(f"refusing non-loopback daemon url host {host!r}")
    return host, port, path


def _fetch_self_concerns(url: str | None, *, max_bytes: int = 2 * 1024 * 1024
                         ) -> tuple[list[dict] | None, dict]:
    info = {
        "url": url,
        "reachable": False,
        "status": None,
        "concerns_seen": 0,
        "error": None,
    }
    if not url:
        return None, info
    host, port, _path = _parse_loopback_url(url)
    try:
        conn = http.client.HTTPConnection(host, port, timeout=2.0)
        try:
            conn.request("GET", "/api/self_concerns", headers={
                "Accept": "application/json"})
            response = conn.getresponse()
            info["status"] = int(response.status)
            if response.status != 200:
                info["error"] = f"http_status_{response.status}"
                return None, info
            raw = response.read(max_bytes + 1)
        finally:
            conn.close()
        if len(raw) > max_bytes:
            info["error"] = "response_quota_exceeded"
            return None, info
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(
                payload.get("self_concerns"), list):
            info["error"] = "unexpected_response_shape"
            return None, info
        rows = [row for row in payload["self_concerns"]
                if isinstance(row, dict)]
        info["reachable"] = True
        info["concerns_seen"] = len(rows)
        return rows, info
    except Exception as exc:  # noqa: BLE001 -- daemon unavailable is non-fatal
        info["error"] = f"{type(exc).__name__}"
        return None, info


def _norm_text(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _daemon_concern_events(
        rows: list[dict], *, state: dict, cutoff: float,
        turn_text_to_source: dict[str, str],
        max_text_chars: int) -> list[tuple[str, dict, str]]:
    """Map read-only daemon concerns/corrections to evidence events.

    First successful fetch records unmatched pre-existing concerns as a
    baseline without emitting them (no backfill).  Concerns matched to a
    post-cutoff conversation turn are fresh and may be emitted immediately.
    Returns [(stable_identity, event, disposition)].
    """
    out: list[tuple[str, dict, str]] = []
    now = time.time()
    if now <= cutoff:
        return out
    observed_at = _iso_from_epoch(now)
    daemon_map = state.setdefault("daemon_concerns", {})
    baseline_done = bool(state.get("daemon_baseline_done"))
    seen_ids: set[str] = set()
    for row in rows:
        raw_id = row.get("id")
        if raw_id is None or str(raw_id).strip() == "":
            continue
        concern_id = f"daemon_concern:{raw_id}"
        seen_ids.add(concern_id)
        status_text = str(row.get("status") or "noted").strip()
        kind = str(row.get("kind") or "self_concern").strip() or "self_concern"
        content = str(row.get("content") or row.get("title")
                      or row.get("detail") or "").strip()
        if not content:
            content = f"concern_{kind}"
        content = content[:max_text_chars]
        from_message = _norm_text(row.get("from_message"))
        target_source_id = ""
        if from_message and from_message in turn_text_to_source:
            target_source_id = turn_text_to_source[from_message]
        session_id = "concern:" + _sha_text(concern_id)[:24]
        is_resolved = status_text.casefold() in RESOLVED_CONCERN_STATUSES
        previously = daemon_map.get(concern_id)
        baseline_skip = (not baseline_done and not target_source_id
                         and raw_id is not None)
        content_digest = _sha_text(f"{kind}|{content}")
        if baseline_skip or (
                previously is not None
                and not previously.get("emitted")
                and not target_source_id
                and not is_resolved):
            daemon_map[concern_id] = {
                "emitted": False,
                "last_status": status_text,
                "kind": kind,
                "content_digest": content_digest,
            }
            continue
        if kind == "reply_fix" and not is_resolved:
            payload = {
                "correction_id": concern_id,
                "correction_text": content,
                "session_id": session_id,
                "explicit_source": "daemon_self_concern_reply_fix",
            }
            if target_source_id:
                payload["target_source_id"] = target_source_id
                if row.get("from_message"):
                    payload["target_utterance"] = str(row["from_message"])
            identity_seed = {
                "kind": "correction",
                "id": concern_id,
                "content": content,
                "target": target_source_id,
                "producer": "jabberwock-local-qwen-daemon",
                "source": f"jabberwock.http:/api/self_concerns#{raw_id}",
            }
            digest = _sha_bytes(_canonical_json(identity_seed))
            stable = f"daemon_correction:{digest}"
            event = {
                "schema": EVIDENCE_SCHEMA,
                "event_key": "bridge_daemon_correction_" + digest[:36],
                "kind": "correction",
                "provenance": {
                    "producer": "jabberwock-local-qwen-daemon",
                    "source": (
                        f"jabberwock.http:/api/self_concerns#{raw_id}"),
                    "observed_at": observed_at,
                    "source_sha256": digest,
                    "payload_sha256": _payload_sha(payload),
                },
                "payload": payload,
            }
            out.append((stable, event, "correction"))
            daemon_map[concern_id] = {
                "emitted": True,
                "last_status": status_text,
                "kind": kind,
                "content_digest": content_digest,
            }
            continue
        # Unresolved non-reply_fix concern, or a resolved/retired update for
        # either kind.  A previously emitted baseline-old concern that was
        # never emitted is not retired (no backfill).
        if previously is not None and not previously.get("emitted") \
                and is_resolved:
            daemon_map[concern_id] = {
                "emitted": False,
                "last_status": status_text,
                "kind": kind,
                "content_digest": content_digest,
            }
            continue
        payload = {
            "concern_id": concern_id,
            "concern_kind": kind,
            "content": content,
            "status": status_text,
            "session_id": session_id,
        }
        if target_source_id:
            payload["target_source_id"] = target_source_id
        identity_seed = {
            "kind": "concern",
            "id": concern_id,
            "concern_kind": kind,
            "content": content,
            "status": status_text,
            "target": target_source_id,
            "producer": "jabberwock-local-qwen-daemon",
            "source": f"jabberwock.http:/api/self_concerns#{raw_id}",
        }
        digest = _sha_bytes(_canonical_json(identity_seed))
        stable = f"daemon_concern:{digest}"
        event = {
            "schema": EVIDENCE_SCHEMA,
            "event_key": "bridge_daemon_concern_" + digest[:36],
            "kind": "concern",
            "provenance": {
                "producer": "jabberwock-local-qwen-daemon",
                "source": f"jabberwock.http:/api/self_concerns#{raw_id}",
                "observed_at": observed_at,
                "source_sha256": digest,
                "payload_sha256": _payload_sha(payload),
            },
            "payload": payload,
        }
        out.append((stable, event, "concern_resolved" if is_resolved
                    else "concern"))
        daemon_map[concern_id] = {
            # A resolution observation is emitted once; disappearance later
            # must not emit a second retirement observation.
            "emitted": not is_resolved,
            "last_status": status_text,
            "kind": kind,
            "content_digest": content_digest,
        }
    # Concerns that disappeared from the read-only endpoint after being
    # emitted earlier -> retirement observation (no stored raw text).
    for concern_id, prior in list(daemon_map.items()):
        if concern_id in seen_ids or not isinstance(prior, dict):
            continue
        if not prior.get("emitted"):
            continue
        key = str(concern_id)
        kind = str(prior.get("kind") or "self_concern")
        placeholder = f"retired:{str(prior.get('content_digest') or '')[:16]}"
        payload = {
            "concern_id": key,
            "concern_kind": kind,
            "content": placeholder,
            "status": "retired",
            "session_id": "concern:" + _sha_text(key)[:24],
        }
        identity_seed = {
            "kind": "concern",
            "id": key,
            "concern_kind": kind,
            "content": placeholder,
            "status": "retired",
            "producer": "jabberwock-local-qwen-daemon",
            "source": key,
        }
        digest = _sha_bytes(_canonical_json(identity_seed))
        stable = f"daemon_concern:{digest}"
        event = {
            "schema": EVIDENCE_SCHEMA,
            "event_key": "bridge_daemon_concern_" + digest[:36],
            "kind": "concern",
            "provenance": {
                "producer": "jabberwock-local-qwen-daemon",
                "source": key,
                "observed_at": observed_at,
                "source_sha256": digest,
                "payload_sha256": _payload_sha(payload),
            },
            "payload": payload,
        }
        out.append((stable, event, "concern_disappeared"))
        prior["emitted"] = False
        prior["last_status"] = "retired"
    state["daemon_baseline_done"] = True
    return out


def _bridge_paths(worker_state: Path) -> dict[str, Path]:
    bridge_dir = worker_state / "bridge"
    return {
        "dir": bridge_dir,
        "state": bridge_dir / "state.json",
        "last_run": bridge_dir / "last_run.json",
        "lock": bridge_dir / "bridge.lock",
    }


def _ensure_bridge_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def _load_bridge_state(path: Path, cutoff: float) -> dict:
    if not path.is_file():
        return {
            "schema": BRIDGE_STATE_SCHEMA,
            "cutoff_epoch": cutoff,
            "emitted": {},
            "quarantined": {},
            "daemon_concerns": {},
            "daemon_baseline_done": False,
            "next_seq": 1,
        }
    obj = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(obj, dict) or obj.get("schema") != BRIDGE_STATE_SCHEMA:
        raise BridgeError("bridge state schema mismatch")
    obj.setdefault("emitted", {})
    obj.setdefault("quarantined", {})
    obj.setdefault("daemon_concerns", {})
    obj.setdefault("daemon_baseline_done", False)
    obj.setdefault("next_seq", 1)
    return obj


def _prune_map(mapping: dict, max_keys: int) -> None:
    if max_keys <= 0 or len(mapping) <= max_keys:
        return
    ordered = sorted(mapping.items(),
                     key=lambda item: int((item[1] or {}).get("seq") or 0)
                     if isinstance(item[1], dict) else 0)
    for key, _ in ordered[:len(mapping) - max_keys]:
        mapping.pop(key, None)


def run_once(*, worker_state: Path, daemon_state: Path,
             signals_dir: Path | None, cutoff: float,
             daemon_url: str | None = None,
             max_events_per_run: int = 64,
             max_ledger_keys: int = 4096,
             max_text_chars: int = 8000,
             max_signal_files: int = 256,
             max_history_turns: int = 1000,
             max_inbox_bytes: int = 16 * 1024 * 1024) -> dict:
    started = time.monotonic()
    worker_state = worker_state.expanduser().resolve()
    daemon_state = daemon_state.expanduser().resolve()
    signals_dir = (signals_dir.expanduser().resolve()
                   if signals_dir is not None else None)
    summary: dict[str, Any] = {
        "schema": BRIDGE_SCHEMA,
        "status": "ok",
        "cutoff_epoch": cutoff,
        "worker_state": str(worker_state),
        "daemon_state": str(daemon_state),
        "signals_dir": str(signals_dir) if signals_dir else None,
        "daemon_url": daemon_url,
        "counts": {
            "turns_in_snapshot": 0,
            "turns_emitted": 0,
            "turns_skipped_pre_cutoff": 0,
            "turns_skipped_agent_update": 0,
            "turns_skipped_duplicate": 0,
            "turns_skipped_quota": 0,
            "signals_seen": 0,
            "signals_emitted": 0,
            "signals_skipped_stale": 0,
            "signals_skipped_duplicate": 0,
            "signals_skipped_quota": 0,
            "signals_rejected": 0,
            "validation_cases_emitted": 0,
            "daemon_concerns_emitted": 0,
            "appended_events": 0,
            "appended_duplicate_retry": 0,
        },
        "privacy": {
            "raw_text_in_summary": False,
            "raw_text_in_bridge_state": False,
            "worker_replies_used_as_evidence": False,
        },
        "appended_event_keys": [],
        "source_snapshot_sha256": None,
        "wall_seconds": 0.0,
    }
    # Read-only sources never mutate the daemon state directory.
    if not (worker_state / "commit.json").is_file():
        summary["status"] = "worker_state_missing"
        summary["error"] = "worker commit.json not found"
        summary["wall_seconds"] = round(time.monotonic() - started, 3)
        return summary
    paths = Paths(worker_state)
    if paths.stop.exists():
        summary["status"] = "stopped_by_flag"
        summary["error"] = "STOP flag present; no inbox/state write"
        summary["wall_seconds"] = round(time.monotonic() - started, 3)
        return summary
    bpaths = _bridge_paths(worker_state)
    _ensure_bridge_dir(bpaths["dir"])
    lock_fd = os.open(str(bpaths["lock"]), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        os.chmod(bpaths["lock"], 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            summary["status"] = "lease_held"
            summary["error"] = "another bridge run holds bridge.lock"
            summary["wall_seconds"] = round(time.monotonic() - started, 3)
            return summary
        state = _load_bridge_state(bpaths["state"], cutoff)
        if float(state.get("cutoff_epoch") or cutoff) != float(cutoff):
            raise BridgeError(
                "bridge state cutoff mismatch; refusing to reuse ledger")
        ledger = state.setdefault("emitted", {})
        quarantined = state.setdefault("quarantined", {})
        seq = int(state.get("next_seq") or 1)

        # --- conversation turns ---
        turns, turn_info = _read_chat_turns(daemon_state)
        summary["source_snapshot_sha256"] = turn_info.get("sha256")
        summary["source_snapshot"] = {
            "exists": turn_info.get("exists"),
            "sha256": turn_info.get("sha256"),
            "turn_count": turn_info.get("turn_count"),
            "error": turn_info.get("error"),
        }
        summary["counts"]["turns_in_snapshot"] = len(turns)
        post_cutoff_texts: dict[str, str] = {}
        pending: list[tuple[str, dict]] = []
        for turn in turns[-max_history_turns:]:
            event, reason = _turn_evidence(
                turn, cutoff=cutoff, max_text_chars=max_text_chars)
            if event is None:
                if reason == "pre_cutoff":
                    summary["counts"]["turns_skipped_pre_cutoff"] += 1
                elif reason == "agent_update":
                    summary["counts"]["turns_skipped_agent_update"] += 1
                elif reason == "text_quota_exceeded":
                    summary["counts"]["turns_skipped_quota"] += 1
                continue
            payload = event["payload"]
            norm_text = _norm_text(payload.get("text"))
            if norm_text and norm_text not in post_cutoff_texts:
                post_cutoff_texts[norm_text] = str(payload["source_id"])
            source_identity = existing_identity = (
                "turn:" + turn_source_digest(turn))
            if source_identity in ledger:
                summary["counts"]["turns_skipped_duplicate"] += 1
                continue
            if source_identity in quarantined:
                continue
            pending.append((source_identity, event))

        # --- structured local signals ---
        records, signal_files_skipped = _read_signal_records(
            signals_dir, cutoff=cutoff, max_files=max_signal_files)
        summary["counts"]["signal_files_skipped"] = signal_files_skipped
        summary["counts"]["signals_seen"] = len(records)
        for source_file, mtime, record in records:
            event, reason, identity = _signal_evidence(
                record, source_file=source_file, cutoff=cutoff,
                file_mtime=mtime, max_text_chars=max_text_chars)
            if event is None:
                if reason in {"stale_signal_file", "signal_pre_cutoff",
                              "signal_undated"}:
                    summary["counts"]["signals_skipped_stale"] += 1
                elif reason == "text_quota_exceeded":
                    summary["counts"]["signals_skipped_quota"] += 1
                else:
                    summary["counts"]["signals_rejected"] += 1
                continue
            assert identity is not None
            if identity in ledger:
                summary["counts"]["signals_skipped_duplicate"] += 1
                continue
            if identity in quarantined:
                summary["counts"]["signals_rejected"] += 1
                continue
            pending.append((identity, event))
            if event["kind"] == "validation_case":
                summary["counts"]["validation_cases_emitted"] += 1

        # --- read-only daemon /api/self_concerns (loopback only) ---
        concern_rows, daemon_info = _fetch_self_concerns(daemon_url)
        summary["daemon"] = daemon_info
        if concern_rows is not None:
            for identity, event, disposition in _daemon_concern_events(
                    concern_rows, state=state, cutoff=cutoff,
                    turn_text_to_source=post_cutoff_texts,
                    max_text_chars=max_text_chars):
                if identity in ledger:
                    continue
                if identity in quarantined:
                    continue
                pending.append((identity, event))
                summary["counts"]["daemon_concerns_emitted"] += 1
                # Annotation only for summary; graph sees the event kind.
                event["_bridge_disposition"] = disposition

        # Bound this run: deterministic source order, emit at most N.
        if len(pending) > max_events_per_run:
            pending = pending[:max_events_per_run]
        events = []
        for identity, event in pending:
            clean = {k: v for k, v in event.items()
                     if not k.startswith("_")}
            events.append((identity, clean))

        if events and not paths.stop.exists():
            result = append_events(
                worker_state, [event for _identity, event in events],
                producer="ocelot-local-signal-bridge",
                source="ocelot-local-signal-bridge",
                derive_key=False, max_inbox_bytes=max_inbox_bytes)
            if result.get("error") == "stopped_by_flag":
                summary["status"] = "stopped_by_flag"
                summary["error"] = "STOP flag present at append"
                summary["wall_seconds"] = round(
                    time.monotonic() - started, 3)
                return summary
            if result.get("error"):
                summary["status"] = (
                    "limit_exceeded" if str(result["error"]).startswith(
                        "inbox_limit") else "append_error")
                summary["error"] = result.get("error")
                summary["wall_seconds"] = round(
                    time.monotonic() - started, 3)
                return summary
            by_key = {event["event_key"]: (identity, event)
                      for identity, event in events}
            for row in result.get("appended") or []:
                item = by_key.get(str(row.get("event_key")))
                if item is None:
                    continue
                identity, event = item
                ledger[identity] = {
                    "seq": seq,
                    "event_key": event["event_key"],
                    "kind": event["kind"],
                    "payload_sha256": event["provenance"].get(
                        "payload_sha256", ""),
                    "observed_at": event["provenance"].get("observed_at"),
                }
                seq += 1
                summary["appended_event_keys"].append(event["event_key"])
                kind = event["kind"]
                if kind == "turn":
                    summary["counts"]["turns_emitted"] += 1
                elif kind == "validation_case":
                    pass
                elif kind == "outcome":
                    summary["counts"]["signals_emitted"] += 1
                elif kind in {"correction", "concern"}:
                    summary["counts"]["signals_emitted"] += 1
            for row in result.get("rejected") or []:
                idx = int(row.get("index") or -1)
                if 0 <= idx < len(events):
                    identity, event = events[idx]
                    quarantined[identity] = {
                        "seq": seq,
                        "reason": str(row.get("error") or "rejected"),
                    }
                    summary["counts"]["signals_rejected"] += 1
                    seq += 1
            summary["counts"]["appended_events"] = len(
                result.get("appended") or [])
            if result.get("rejected"):
                summary["status"] = "partial_reject"
            state["next_seq"] = seq
            _prune_map(ledger, max_ledger_keys)
            _prune_map(quarantined, max_ledger_keys)
            _prune_map(state.setdefault("daemon_concerns", {}),
                       max_ledger_keys)
            if paths.stop.exists():
                summary["status"] = "stopped_by_flag"
                summary["wall_seconds"] = round(
                    time.monotonic() - started, 3)
                return summary
            _atomic_write_json(bpaths["state"], state)
            _fsync_dir(bpaths["dir"])
        else:
            # Persist baseline/daemon snapshot state even when zero events
            # were emitted, so first-seen old daemon concerns are never
            # backfilled on a later run.
            state["next_seq"] = seq
            _prune_map(state.setdefault("daemon_concerns", {}),
                       max_ledger_keys)
            if concern_rows is not None:
                _atomic_write_json(bpaths["state"], state)
                _fsync_dir(bpaths["dir"])

        summary["wall_seconds"] = round(time.monotonic() - started, 3)
        try:
            _atomic_write_json(bpaths["last_run"], summary)
        except OSError:
            pass
        return summary
    except BridgeError as exc:
        summary["status"] = "error"
        summary["error"] = str(exc)
        summary["wall_seconds"] = round(time.monotonic() - started, 3)
        return summary
    finally:
        with contextlib.suppress(Exception):
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        with contextlib.suppress(Exception):
            os.close(lock_fd)


def _config(args: argparse.Namespace) -> dict:
    return {
        "worker_state": Path(args.worker_state),
        "daemon_state": Path(args.daemon_state),
        "signals_dir": (Path(args.signals_dir)
                        if args.signals_dir else
                        Path(args.daemon_state) / DEFAULT_SIGNALS_DIRNAME),
        "cutoff": float(args.cutoff),
        "daemon_url": args.daemon_url,
        "max_events_per_run": int(args.max_events_per_run),
        "max_ledger_keys": int(args.max_ledger_keys),
        "max_text_chars": int(args.max_text_chars),
        "max_signal_files": int(args.max_signal_files),
        "max_history_turns": int(args.max_history_turns),
        "max_inbox_bytes": int(args.max_inbox_bytes),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only local conversation/signal bridge for Ocelot")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="run one bounded bridge cycle")
    run_p.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    run_p.add_argument("--daemon-state", default=DEFAULT_DAEMON_STATE)
    run_p.add_argument("--signals-dir", default=None)
    run_p.add_argument("--cutoff", type=float,
                       default=float(DEFAULT_CUTOFF_EPOCH))
    run_p.add_argument("--daemon-url", default=None)
    run_p.add_argument("--max-events-per-run", type=int, default=64)
    run_p.add_argument("--max-ledger-keys", type=int, default=4096)
    run_p.add_argument("--max-text-chars", type=int, default=8000)
    run_p.add_argument("--max-signal-files", type=int, default=256)
    run_p.add_argument("--max-history-turns", type=int, default=1000)
    run_p.add_argument("--max-inbox-bytes", type=int,
                       default=16 * 1024 * 1024)
    run_p.add_argument("--once", action="store_true", default=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        summary = run_once(**_config(args))
        print(json.dumps(summary, sort_keys=True, ensure_ascii=False))
        if summary.get("status") == "stopped_by_flag":
            return EXIT_STOP
        if summary.get("status") == "lease_held":
            return EXIT_LEASE
        if summary.get("status") == "limit_exceeded":
            return EXIT_LIMIT
        return EXIT_OK if summary.get("status") in {
            "ok", "partial_reject"} else EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
