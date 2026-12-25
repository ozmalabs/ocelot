#!/usr/bin/env python3
"""Read-only daemon feedback producer for the Ocelot local signal bridge.

Mechanical local I/O only.  It polls the daemon's read-only loopback HTTP
endpoints ``GET /api/self_improvement`` and ``GET /api/self_concerns`` with a
disposable first-success baseline snapshot, and appends structured
``ocelot.local_signal.v1`` records to the bridge's signal directory for fresh
observations after that baseline:

* only an explicit human reply flag (``kind == "reply_fix"`` and
  ``source == "human_feedback"``) becomes a ``correction`` signal; its
  ``target_source_id`` uses the bridge's exact stable ``chat_turn:<digest>``
  key when, and only when, the normalized ``from_message`` matches exactly one
  fresh post-cutoff conversation turn.  Ambiguous/unknown/missing matches stay
  unlinked;
* all non-independent daemon evidence (self-replay verdicts, self-experiment
  outcomes/statuses, and non-human daemon concerns) becomes ``concern``
  signals with explicit provenance and a non-resolving reported status.  It is
  never emitted as an independent ``outcome`` or as a resolution/retirement;
  the Rust graph rules own every prediction/residual/concern/request decision.

No write request verb, no redirect following, no proxy use, no non-loopback networking, no
Qwen/teacher/model import, and no Python agent decisions live here.  Signal
files are appended with fsync under an exclusive producer lock, retained
within explicit byte/record/key bounds, and respect both the worker STOP flag
and this producer's own STOP flag.  A missing/corrupt/orphaned baseline state
fails closed without emitting or backfilling.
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
    _atomic_write_json,
    _canonical_json,
    _fsync_dir,
    _now_iso,
    _sha_bytes,
    _write_fsync,
)
from scripts.ocelot_local_signal_bridge import (  # noqa: E402
    RESOLVED_CONCERN_STATUSES,
    _norm_text,
    _parse_epoch,
    _read_chat_turns,
    is_agent_update_turn,
    turn_source_digest,
)

PRODUCER = "ocelot-daemon-feedback"
PRODUCER_VERSION = "1.0.0"
SIGNAL_SCHEMA = "ocelot.local_signal.v1"
STATE_SCHEMA = "ocelot.daemon_feedback_state.v1"
SUMMARY_SCHEMA = "ocelot.daemon_feedback_summary.v1"
SIGNAL_FILENAME = "daemon_feedback.jsonl"
DEFAULT_CUTOFF_EPOCH = 1797627239
DEFAULT_DAEMON_URL = "http://127.0.0.1:8788"
DEFAULT_DAEMON_STATE = str(
    Path.home() / ".local/state/jabberwock-local-qwen")
DEFAULT_WORKER_STATE = str(
    os.environ.get("OCELOT_WORKER_STATE")
    or (Path.home() / ".local/state/ocelot-independent-worker"))
DEFAULT_STATE_DIR = str(
    os.environ.get("OCELOT_DAEMON_FEEDBACK_STATE")
    or (Path.home() / ".local/state/ocelot-daemon-feedback"))
DEFAULT_SIGNALS_DIRNAME = "local-signals"

EXIT_OK = 0
EXIT_LEASE = 2
EXIT_ERROR = 3
EXIT_STOP = 4
EXIT_LIMIT = 5

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
EXPLICIT_SOURCE = "human_feedback_reply_flag"


class FeedbackError(RuntimeError):
    """Failure that must leave signal files and baseline state untouched."""


class FeedbackLimit(FeedbackError):
    """Configured local bound exceeded; fail closed without writing."""


def _iso_from_epoch(epoch: float) -> str:
    return _dt.datetime.fromtimestamp(
        float(epoch), _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha_text(value: str) -> str:
    return _sha_bytes(value.encode("utf-8"))


def _payload_sha(payload: Any) -> str:
    return _sha_bytes(_canonical_json(payload))


def _parse_loopback_url(url: str) -> tuple[str, int]:
    """Parse an explicit loopback HTTP base URL; refuse anything else.

    Env proxies are irrelevant because the caller uses http.client directly.
    Redirects are refused by the response-status check, never followed.
    """
    text = str(url or "").strip()
    if not text.startswith("http://"):
        raise FeedbackError("daemon url must be loopback http://")
    rest = text[len("http://"):]
    if not rest or any(ch in rest for ch in " \\\\\t\r\n?#@"):
        raise FeedbackError("daemon url has unsupported authority/path")
    slash = rest.find("/")
    authority = rest if slash < 0 else rest[:slash]
    path = "" if slash < 0 else rest[slash:]
    if path not in ("", "/"):
        raise FeedbackError("daemon url must be a base URL without a path")
    if authority.startswith("["):
        end = authority.find("]")
        if end < 0:
            raise FeedbackError("bad ipv6 control url")
        host = authority[1:end]
        tail = authority[end + 1:]
        if tail:
            if not tail.startswith(":"):
                raise FeedbackError("bad ipv6 control port")
            port_text = tail[1:]
            if not port_text.isdigit():
                raise FeedbackError("bad ipv6 control port")
            port = int(port_text)
        else:
            port = 80
    elif ":" in authority:
        host, port_text = authority.rsplit(":", 1)
        if not host or not port_text.isdigit():
            raise FeedbackError("bad control authority")
        port = int(port_text)
    else:
        host, port = authority, 80
    if host.casefold() not in LOOPBACK_HOSTS:
        raise FeedbackError("refusing non-loopback daemon url host")
    if port < 1 or port > 65535:
        raise FeedbackError("daemon url port out of range")
    return host, port


def _fetch_json(url: str, path: str, *,
                timeout: float = 2.0,
                max_bytes: int = 2 * 1024 * 1024) -> dict:
    """GET one loopback JSON endpoint; reject non-200/redirect/oversize."""
    host, port = _parse_loopback_url(url)
    conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", path, headers={
            "Accept": "application/json",
            "Connection": "close",
        })
        response = conn.getresponse()
        status = int(response.status)
        if 300 <= status < 400:
            raise FeedbackError(f"redirect_refused_{status}")
        if status != 200:
            raise FeedbackError(f"http_status_{status}")
        if response.length is not None and response.length > max_bytes:
            raise FeedbackLimit("response_content_length_exceeded")
        raw = response.read(max_bytes + 1)
    except FeedbackError:
        raise
    except Exception as exc:  # noqa: BLE001 -- safe code only, no body/url
        raise FeedbackError(f"http_error_{type(exc).__name__}") from exc
    finally:
        with contextlib.suppress(Exception):
            conn.close()
    if len(raw) > max_bytes:
        raise FeedbackLimit("response_quota_exceeded")
    try:
        obj = json.loads(raw.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise FeedbackError(f"invalid_json_{type(exc).__name__}") from exc
    if not isinstance(obj, dict):
        raise FeedbackError("response_not_object")
    return obj


def _as_id(value: Any) -> str:
    if isinstance(value, bool):
        raise FeedbackError("invalid_numeric_id")
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str) and value.strip():
        return value.strip()
    raise FeedbackError("invalid_or_missing_id")


def _id_sort_key(value: str) -> tuple[int, Any]:
    text = str(value)
    if text.lstrip("-").isdigit():
        return (0, int(text))
    return (1, text)


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _validate_concerns_response(obj: dict) -> list[dict]:
    if "ok" in obj and obj.get("ok") is not True:
        raise FeedbackError("concerns_ok_false")
    rows = obj.get("self_concerns")
    if not isinstance(rows, list):
        raise FeedbackError("concerns_not_list")
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise FeedbackError("concern_row_not_object")
        cid = _as_id(row.get("id"))
        if cid in seen:
            raise FeedbackError("duplicate_concern_id")
        seen.add(cid)
        from_message = row.get("from_message")
        out.append({
            "id": cid,
            "kind": _text(row.get("kind")),
            "source": _text(row.get("source")),
            "status": _text(row.get("status")) or "unknown",
            "content": str(row.get("content") or ""),
            "from_message": (from_message
                             if isinstance(from_message, str) else ""),
        })
    out.sort(key=lambda r: _id_sort_key(r["id"]))
    return out


def _validate_improvement_response(obj: dict) -> list[dict]:
    if "ok" in obj and obj.get("ok") is not True:
        raise FeedbackError("improvement_ok_false")
    rows = obj.get("items")
    if not isinstance(rows, list):
        raise FeedbackError("improvement_not_list")
    out: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise FeedbackError("improvement_row_not_object")
        sid = _as_id(row.get("self_concern_id"))
        if sid in seen:
            raise FeedbackError("duplicate_self_concern_id")
        seen.add(sid)
        exp_id = row.get("experiment_id")
        if exp_id is not None:
            try:
                exp_id = _as_id(exp_id)
            except FeedbackError:
                exp_id = ""
        out.append({
            "self_concern_id": sid,
            "standing_concern_id": _text(row.get("standing_concern_id")),
            "standing_status": _text(row.get("standing_status")),
            "stage": _text(row.get("stage")),
            "experiment_id": exp_id,
            "experiment_status": _text(row.get("experiment_status")),
            "experiment_outcome": _text(row.get("experiment_outcome")),
            "replay_verdict": _text(row.get("replay_verdict")),
            "kind": _text(row.get("kind")),
            "pipeline": _text(row.get("pipeline")),
        })
    out.sort(key=lambda r: _id_sort_key(r["self_concern_id"]))
    return out


def _is_explicit_human_reply_flag(row: dict) -> bool:
    return (row.get("kind") == "reply_fix"
            and row.get("source") == "human_feedback")


def _concern_fingerprint(row: dict) -> str:
    seed: dict[str, Any] = {
        "v": 1,
        "kind": row.get("kind"),
        "source": row.get("source"),
        "content_sha256": _sha_text(str(row.get("content") or "")),
        "from_message_sha256": _sha_text(str(row.get("from_message") or "")),
    }
    if not _is_explicit_human_reply_flag(row):
        seed["status"] = row.get("status")
    return _sha_bytes(_canonical_json(seed))


def _improvement_fingerprint(row: dict) -> str:
    seed = {
        "v": 1,
        "self_concern_id": row.get("self_concern_id"),
        "standing_concern_id": row.get("standing_concern_id"),
        "standing_status": row.get("standing_status"),
        "stage": row.get("stage"),
        "experiment_id": row.get("experiment_id"),
        "experiment_status": row.get("experiment_status"),
        "experiment_outcome": row.get("experiment_outcome"),
        "replay_verdict": row.get("replay_verdict"),
        "kind": row.get("kind"),
        "pipeline": row.get("pipeline"),
    }
    return _sha_bytes(_canonical_json(seed))


def _fresh_turn_index(daemon_state: Path, *, cutoff: float,
                      max_turns: int = 1000) -> tuple[dict[str, list[str]],
                                                      dict]:
    """Map normalized fresh inbound text to matching stable target keys."""
    info = {
        "path": str(daemon_state / "chat_history.json"),
        "exists": (daemon_state / "chat_history.json").is_file(),
        "sha256": None,
        "turn_count": 0,
        "fresh_turn_count": 0,
        "error": None,
    }
    turns, read_info = _read_chat_turns(daemon_state)
    info.update({
        "exists": read_info.get("exists"),
        "sha256": read_info.get("sha256"),
        "turn_count": read_info.get("turn_count"),
        "error": read_info.get("error"),
    })
    index: dict[str, list[str]] = {}
    fresh = 0
    for turn in turns[-max_turns:]:
        if not isinstance(turn, dict):
            continue
        text = str(turn.get("text") or "").strip()
        if not text:
            continue
        ts = _parse_epoch(turn.get("ts"))
        if ts is None or ts <= cutoff:
            continue
        if is_agent_update_turn(turn):
            continue
        fresh += 1
        digest = turn_source_digest(turn)
        target = f"chat_turn:{digest[:32]}"
        norm = _norm_text(text)
        if norm:
            index.setdefault(norm, []).append(target)
    info["fresh_turn_count"] = fresh
    return index, info


def _unique_target(index: dict[str, list[str]], from_message: Any
                   ) -> tuple[str | None, str]:
    norm = _norm_text(from_message)
    if not norm:
        return None, "no_from_message"
    matches = index.get(norm) or []
    if len(matches) == 1:
        return matches[0], "unique_fresh_turn"
    if not matches:
        return None, "no_fresh_turn_match"
    return None, "ambiguous_fresh_turn_match"


def _signal_record(*, kind: str, source: str, payload: dict,
                   now_epoch: float) -> dict:
    identity = {
        "version": 1,
        "kind": kind,
        "producer": PRODUCER,
        "source": source,
        "payload": payload,
    }
    digest = _sha_bytes(_canonical_json(identity))
    return {
        "schema": SIGNAL_SCHEMA,
        "kind": kind,
        "event_key": f"daemon_feedback_{kind}_{digest[:40]}",
        "provenance": {
            "producer": PRODUCER,
            "source": source,
            "observed_at_epoch": float(now_epoch),
            "observed_at": _iso_from_epoch(now_epoch),
        },
        "payload": payload,
        "_stable_key": f"{kind}:{digest}",
    }


def _build_concern_signal(*, concern_id: str, concern_kind: str,
                          content: str, source: str,
                          now_epoch: float) -> dict:
    payload = {
        "concern_id": concern_id,
        "concern_kind": concern_kind,
        "content": content,
        "status": "reported",
        "session_id": "concern:" + _sha_text(concern_id)[:24],
    }
    return _signal_record(kind="concern", source=source, payload=payload,
                          now_epoch=now_epoch)


def _concern_candidate(row: dict, *, fingerprint: str,
                       turn_index: dict[str, list[str]],
                       now_epoch: float, max_text_chars: int,
                       counters: dict) -> dict:
    cid = row["id"]
    kind = row["kind"]
    source_label = row["source"]
    status = row["status"]
    content = str(row.get("content") or "")
    from_message = str(row.get("from_message") or "")
    resolved = status.casefold() in RESOLVED_CONCERN_STATUSES
    is_human_flag = _is_explicit_human_reply_flag(row)
    if is_human_flag and not resolved and content.strip():
        target, reason = _unique_target(turn_index, from_message)
        if target is None:
            counters["ambiguous_or_unlinked_human_turn"] += 1
            counters[f"human_link_{reason}"] += 1
        else:
            counters["linked_human_turns"] += 1
        if len(content) > max_text_chars:
            counters["candidates_skipped_text_quota"] += 1
            return {"skip": True, "fingerprint": fingerprint}
        payload: dict[str, Any] = {
            "correction_id": f"daemon_concern:{cid}",
            "correction_text": content,
            "session_id": (
                "concern:" + _sha_text(f"daemon_concern:{cid}")[:24]),
            "explicit_source": EXPLICIT_SOURCE,
        }
        if target is not None:
            payload["target_source_id"] = target
            payload["target_utterance"] = from_message
        source = f"jabberwock.http:/api/self_concerns#{cid}"
        record = _signal_record(kind="correction", source=source,
                                payload=payload, now_epoch=now_epoch)
        if len(_canonical_json(record)) > 64 * 1024:
            counters["candidates_skipped_record_quota"] += 1
            return {"skip": True, "fingerprint": fingerprint}
        counters["candidate_corrections"] += 1
        return {"skip": False, "fingerprint": fingerprint,
                "record": record, "kind": "correction"}

    # Non-human concerns, non-reply_fix concerns, resolved human concerns:
    # non-independent/reported concern signalling only (never a correction,
    # never an independent outcome, never a resolved/retired status).
    base_content = content.strip()
    content_line = (
        f"daemon self_concern kind={kind or 'unknown'} "
        f"source={source_label or 'unknown'} daemon_status={status or 'unknown'} "
        f"id={cid} evidence=daemon_reported_non_independent")
    if base_content:
        content_line += f" content={base_content}"
    if len(content_line) > max_text_chars:
        content_line = content_line[:max_text_chars]
    record = _build_concern_signal(
        concern_id=f"daemon_concern:{cid}",
        concern_kind="daemon_self_concern",
        content=content_line,
        source=f"jabberwock.http:/api/self_concerns#{cid}",
        now_epoch=now_epoch)
    if len(_canonical_json(record)) > 64 * 1024:
        counters["candidates_skipped_record_quota"] += 1
        return {"skip": True, "fingerprint": fingerprint}
    counters["candidate_concerns"] += 1
    return {"skip": False, "fingerprint": fingerprint,
            "record": record, "kind": "concern"}


def _improvement_candidate(row: dict, *, fingerprint: str,
                           now_epoch: float,
                           max_text_chars: int,
                           counters: dict) -> dict:
    replay = row.get("replay_verdict") or ""
    exp_status = row.get("experiment_status") or ""
    exp_outcome = row.get("experiment_outcome") or ""
    exp_id = row.get("experiment_id") or ""
    if replay:
        concern_kind = "daemon_self_replay"
    elif exp_outcome or exp_status or exp_id:
        concern_kind = "daemon_self_experiment"
    else:
        concern_kind = "daemon_self_improvement"
    parts = [
        "daemon self_improvement (non-independent; reported, not proof)",
        f"self_concern={row.get('self_concern_id')}",
        f"standing_concern={row.get('standing_concern_id') or 'none'}",
        f"stage={row.get('stage') or 'unknown'}",
        f"kind={row.get('kind') or 'unknown'}",
        f"pipeline={row.get('pipeline') or 'unknown'}",
    ]
    if replay:
        parts.append(f"replay_verdict={replay}")
    if exp_id:
        parts.append(f"experiment_id={exp_id}")
    if exp_status:
        parts.append(f"experiment_status={exp_status}")
    if exp_outcome:
        parts.append(f"experiment_outcome={exp_outcome}")
    content = " ".join(parts)
    if len(content) > max_text_chars:
        content = content[:max_text_chars]
    source = (f"jabberwock.http:/api/self_improvement#"
              f"{row.get('self_concern_id')}")
    record = _build_concern_signal(
        concern_id=(
            f"daemon_self_improvement:{row.get('self_concern_id')}:"
            f"{fingerprint[:16]}"),
        concern_kind=concern_kind,
        content=content,
        source=source,
        now_epoch=now_epoch)
    if len(_canonical_json(record)) > 64 * 1024:
        counters["candidates_skipped_record_quota"] += 1
        return {"skip": True, "fingerprint": fingerprint}
    counters["candidate_concerns"] += 1
    return {"skip": False, "fingerprint": fingerprint,
            "record": record, "kind": "concern"}


def _state_paths(state_dir: Path) -> dict[str, Path]:
    return {
        "dir": state_dir,
        "state": state_dir / "state.json",
        "lock": state_dir / "feedback.lock",
        "last_run": state_dir / "last_run.json",
    }


def _ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(path, 0o700)


def _load_state(path: Path, *, cutoff: float, daemon_url: str) -> dict | None:
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink():
        raise FeedbackError("state_not_regular_file")
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise FeedbackError(f"state_corrupt_{type(exc).__name__}") from exc
    if not isinstance(obj, dict) or obj.get("schema") != STATE_SCHEMA:
        raise FeedbackError("state_schema_mismatch")
    try:
        stored_cutoff = float(obj.get("cutoff_epoch"))
    except (TypeError, ValueError):
        raise FeedbackError("state_cutoff_invalid")
    if abs(stored_cutoff - float(cutoff)) > 1e-6:
        raise FeedbackError("state_cutoff_mismatch")
    if str(obj.get("daemon_url") or "") != daemon_url:
        raise FeedbackError("state_daemon_url_mismatch")
    if obj.get("baseline_done") is not True:
        raise FeedbackError("state_baseline_missing")
    concerns = obj.get("concerns")
    improvements = obj.get("improvements")
    emitted = obj.get("emitted")
    if not isinstance(concerns, dict) or not isinstance(improvements, dict) \
            or not isinstance(emitted, dict):
        raise FeedbackError("state_maps_invalid")
    try:
        next_seq = int(obj.get("next_seq") or 1)
    except (TypeError, ValueError):
        raise FeedbackError("state_next_seq_invalid")
    return {
        "schema": STATE_SCHEMA,
        "producer": PRODUCER,
        "producer_version": PRODUCER_VERSION,
        "cutoff_epoch": float(cutoff),
        "daemon_url": daemon_url,
        "baseline_done": True,
        "baseline_at": obj.get("baseline_at"),
        "concerns": {str(k): str(v) for k, v in concerns.items()},
        "improvements": {str(k): str(v) for k, v in improvements.items()},
        "emitted": {str(k): v for k, v in emitted.items()
                    if isinstance(v, dict)},
        "next_seq": next_seq,
    }


def _new_state(*, cutoff: float, daemon_url: str, now_epoch: float,
               concerns: dict[str, str], improvements: dict[str, str]) -> dict:
    return {
        "schema": STATE_SCHEMA,
        "producer": PRODUCER,
        "producer_version": PRODUCER_VERSION,
        "cutoff_epoch": float(cutoff),
        "daemon_url": daemon_url,
        "baseline_done": True,
        "baseline_at": _iso_from_epoch(now_epoch),
        "concerns": dict(concerns),
        "improvements": dict(improvements),
        "emitted": {},
        "next_seq": 1,
    }


def _signal_file_keys(path: Path, *, max_scan_bytes: int
                      ) -> tuple[set[str], int, int]:
    if not path.exists():
        return set(), 0, 0
    if path.is_symlink() or not path.is_file():
        raise FeedbackError("signal_file_not_regular")
    size = path.stat().st_size
    if size > max_scan_bytes:
        raise FeedbackLimit("signal_file_exceeds_bound")
    keys: set[str] = set()
    lines = 0
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FeedbackError(f"signal_file_read_{type(exc).__name__}") from exc
    for line in raw.splitlines():
        if not line.strip():
            continue
        lines += 1
        try:
            obj = json.loads(line.decode("utf-8"))
        except Exception:
            continue
        if isinstance(obj, dict):
            key = obj.get("event_key")
            if isinstance(key, str) and key:
                keys.add(key)
    return keys, lines, size


def _append_records_fsync(path: Path, records: list[dict], *,
                          max_record_bytes: int) -> int:
    if not records:
        return 0
    if path.exists() and (path.is_symlink() or not path.is_file()):
        raise FeedbackError("signal_file_not_regular")
    flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(path), flags, 0o600)
    except OSError as exc:
        raise FeedbackError(f"signal_file_open_{type(exc).__name__}") from exc
    written = 0
    try:
        os.fchmod(fd, 0o600)
        for record in records:
            line = (json.dumps(
                record, sort_keys=True, ensure_ascii=False) + "\n").encode(
                    "utf-8")
            if len(line) > max_record_bytes:
                raise FeedbackLimit("signal_record_exceeds_bound")
            offset = 0
            while offset < len(line):
                chunk = os.write(fd, line[offset:])
                if chunk <= 0:
                    raise FeedbackError("signal_append_short_write")
                offset += chunk
            os.fsync(fd)
            written += len(line)
        _fsync_dir(path.parent)
    finally:
        with contextlib.suppress(Exception):
            os.close(fd)
    return written


def _trim_signal_file(path: Path, *, max_bytes: int, max_records: int
                      ) -> int:
    if not path.exists():
        return 0
    if path.is_symlink() or not path.is_file():
        raise FeedbackError("signal_file_not_regular")
    raw = path.read_bytes()
    lines = [line for line in raw.splitlines() if line.strip()]
    if len(lines) <= max_records and len(raw) <= max_bytes:
        return 0
    kept: list[bytes] = []
    total = 0
    for line in reversed(lines):
        piece_len = len(line) + 1
        if len(kept) >= max_records or total + piece_len > max_bytes:
            break
        kept.append(line)
        total += piece_len
    kept.reverse()
    payload = b"".join(line + b"\n" for line in kept)
    removed = len(lines) - len(kept)
    if removed <= 0 and len(payload) == len(raw):
        return 0
    _write_fsync(path, payload, mode=0o600)
    return max(0, removed)


def _prune_map(mapping: dict, max_keys: int) -> None:
    if max_keys <= 0 or len(mapping) <= max_keys:
        return
    def seq_of(item: tuple[str, Any]) -> int:
        value = item[1]
        if isinstance(value, dict):
            try:
                return int(value.get("seq") or 0)
            except (TypeError, ValueError):
                return 0
        return 0
    ordered = sorted(mapping.items(), key=seq_of)
    for key, _ in ordered[:len(mapping) - max_keys]:
        mapping.pop(key, None)


def _clean_record(record: dict) -> dict:
    return {k: v for k, v in record.items() if not k.startswith("_")}


def run_once(*, state_dir: Path, worker_state: Path, daemon_state: Path,
             signals_dir: Path | None, daemon_url: str,
             cutoff: float,
             max_events_per_run: int = 64,
             max_ledger_keys: int = 4096,
             max_snapshot_keys: int = 8192,
             max_text_chars: int = 8000,
             max_response_bytes: int = 2 * 1024 * 1024,
             max_signal_bytes: int = 8 * 1024 * 1024,
             max_signal_records: int = 4096,
             max_record_bytes: int = 64 * 1024,
             max_state_bytes: int = 8 * 1024 * 1024,
             timeout: float = 2.0,
             max_turns: int = 1000,
             now_epoch: float | None = None) -> dict:
    started = time.monotonic()
    state_dir = Path(state_dir).expanduser().resolve()
    worker_state = Path(worker_state).expanduser().resolve()
    daemon_state = Path(daemon_state).expanduser().resolve()
    signals_dir = (Path(signals_dir).expanduser().resolve()
                   if signals_dir is not None
                   else daemon_state / DEFAULT_SIGNALS_DIRNAME)
    signal_path = signals_dir / SIGNAL_FILENAME
    paths = _state_paths(state_dir)
    now = float(now_epoch if now_epoch is not None else time.time())
    counters: dict[str, int] = {
        "concerns_seen": 0,
        "improvements_seen": 0,
        "candidate_corrections": 0,
        "candidate_concerns": 0,
        "appended_events": 0,
        "appended_corrections": 0,
        "appended_concerns": 0,
        "signals_emitted": 0,
        "corrections_emitted": 0,
        "concerns_emitted": 0,
        "skipped_duplicates": 0,
        "candidates_skipped_text_quota": 0,
        "candidates_skipped_record_quota": 0,
        "unprocessed_due_event_quota": 0,
        "linked_human_turns": 0,
        "ambiguous_or_unlinked_human_turn": 0,
        "human_link_no_from_message": 0,
        "human_link_no_fresh_turn_match": 0,
        "human_link_ambiguous_fresh_turn_match": 0,
        "trimmed_signal_records": 0,
        "baseline_concerns": 0,
        "baseline_improvements": 0,
        "pruned_ledger_keys": 0,
    }
    summary: dict[str, Any] = {
        "schema": SUMMARY_SCHEMA,
        "producer": PRODUCER,
        "producer_version": PRODUCER_VERSION,
        "status": "ok",
        "cutoff_epoch": float(cutoff),
        "state_dir": str(state_dir),
        "worker_state": str(worker_state),
        "daemon_state": str(daemon_state),
        "signals_dir": str(signals_dir),
        "daemon_url": daemon_url,
        "counts": counters,
        "privacy": {
            "raw_text_in_summary": False,
            "raw_text_in_state": False,
            "raw_text_in_logs": False,
        },
        "daemon_http": {},
        "chat_history": {},
        "signal_file_bytes": 0,
        "state_keys": {"concerns": 0, "improvements": 0, "emitted": 0},
        "wall_seconds": 0.0,
    }

    def finish(status: str, exit_code: int, error: str | None = None
               ) -> tuple[dict, int]:
        summary["status"] = status
        if error is not None:
            summary["error"] = error
        summary["wall_seconds"] = round(time.monotonic() - started, 3)
        if status not in {"stopped_by_flag", "lease_held", "error"}:
            with contextlib.suppress(Exception):
                if paths["dir"].is_dir():
                    _atomic_write_json(paths["last_run"], summary)
        return summary, exit_code

    # STOP and worker-state checks precede every write/lock/mkdir.
    if (worker_state / "STOP").exists() or (state_dir / "STOP").exists():
        return finish("stopped_by_flag", EXIT_STOP,
                      "STOP flag present; no signals/state write")
    if not (worker_state / "commit.json").is_file():
        return finish("error", EXIT_ERROR, "worker_commit_missing")
    try:
        parsed_url = _parse_loopback_url(daemon_url)
        host_key = parsed_url[0]
        if ":" in host_key and not host_key.startswith("["):
            host_key = f"[{host_key}]"
        url_key = f"http://{host_key}:{parsed_url[1]}"
    except FeedbackError as exc:
        return finish("error", EXIT_ERROR, str(exc))

    # Validate existing baseline before locking/creating state, fail closed.
    try:
        if paths["state"].exists():
            state = _load_state(paths["state"], cutoff=cutoff,
                                daemon_url=url_key)
        else:
            state = None
            if signal_path.exists() and signal_path.is_file() \
                    and signal_path.stat().st_size > 0:
                raise FeedbackError("orphan_signal_file_without_state")
    except FeedbackError as exc:
        return finish("error", EXIT_ERROR, str(exc))

    try:
        _ensure_dir(state_dir)
        lock_fd = os.open(str(paths["lock"]),
                          os.O_RDWR | os.O_CREAT, 0o600)
    except OSError as exc:
        return finish("error", EXIT_ERROR,
                      f"state_dir_error_{type(exc).__name__}")
    try:
        try:
            os.fchmod(lock_fd, 0o600)
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return finish("lease_held", EXIT_LEASE,
                          "another feedback run holds feedback.lock")
        if (worker_state / "STOP").exists() or (state_dir / "STOP").exists():
            return finish("stopped_by_flag", EXIT_STOP,
                          "STOP flag appeared; no signals/state write")
        try:
            concerns_obj = _fetch_json(
                daemon_url, "/api/self_concerns", timeout=timeout,
                max_bytes=max_response_bytes)
            improvement_obj = _fetch_json(
                daemon_url, "/api/self_improvement", timeout=timeout,
                max_bytes=max_response_bytes)
            concern_rows = _validate_concerns_response(concerns_obj)
            improvement_rows = _validate_improvement_response(improvement_obj)
        except FeedbackError as exc:
            code = EXIT_LIMIT if isinstance(exc, FeedbackLimit) else EXIT_ERROR
            status = "limit_exceeded" if isinstance(exc, FeedbackLimit) else "error"
            return finish(status, code, str(exc))
        counters["concerns_seen"] = len(concern_rows)
        counters["improvements_seen"] = len(improvement_rows)
        summary["daemon_http"] = {
            "concerns_seen": len(concern_rows),
            "improvements_seen": len(improvement_rows),
            "loopback_only": True,
            "redirects_followed": False,
            "methods": ["GET"],
            "reachable": True,
        }
        summary["daemon"] = dict(summary["daemon_http"])
        if len(concern_rows) > max_snapshot_keys \
                or len(improvement_rows) > max_snapshot_keys:
            return finish("limit_exceeded", EXIT_LIMIT,
                          "snapshot_exceeds_max_snapshot_keys")

        concern_fps = {row["id"]: _concern_fingerprint(row)
                       for row in concern_rows}
        improvement_fps = {
            row["self_concern_id"]: _improvement_fingerprint(row)
            for row in improvement_rows
        }

        # First successful complete fetch: record baseline only, never backfill.
        if state is None:
            if now <= cutoff:
                return finish("before_cutoff", EXIT_OK)
            state = _new_state(
                cutoff=cutoff, daemon_url=url_key, now_epoch=now,
                concerns=concern_fps, improvements=improvement_fps)
            counters["baseline_concerns"] = len(concern_fps)
            counters["baseline_improvements"] = len(improvement_fps)
            payload = json.dumps(
                state, indent=2, sort_keys=True, ensure_ascii=False
            ).encode("utf-8") + b"\n"
            if len(payload) > max_state_bytes:
                return finish("limit_exceeded", EXIT_LIMIT,
                              "state_exceeds_max_state_bytes")
            try:
                _atomic_write_json(paths["state"], state)
            except OSError as exc:
                return finish("error", EXIT_ERROR,
                              f"state_write_{type(exc).__name__}")
            summary["baseline_recorded"] = True
            summary["state_keys"] = {
                "concerns": len(state["concerns"]),
                "improvements": len(state["improvements"]),
                "emitted": len(state["emitted"]),
            }
            return finish("ok", EXIT_OK)

        # Post-baseline: no state mutation before a complete validated fetch.
        if now <= cutoff:
            return finish("before_cutoff", EXIT_OK)

        turn_index, chat_info = _fresh_turn_index(
            daemon_state, cutoff=cutoff, max_turns=max_turns)
        summary["chat_history"] = chat_info

        file_keys, file_lines, file_size = _signal_file_keys(
            signal_path, max_scan_bytes=max(max_signal_bytes,
                                             max_state_bytes))
        prev_concerns = dict(state["concerns"])
        prev_improvements = dict(state["improvements"])
        emitted = {k: dict(v) for k, v in state["emitted"].items()}

        # Build deterministic candidates for new/changed observations.
        concern_candidates: list[tuple[dict, dict, str]] = []
        for row in concern_rows:
            cid = row["id"]
            fp = concern_fps[cid]
            if prev_concerns.get(cid) == fp:
                continue
            cand = _concern_candidate(
                row, fingerprint=fp, turn_index=turn_index,
                now_epoch=now, max_text_chars=max_text_chars,
                counters=counters)
            concern_candidates.append((row, cand, fp))
        improvement_candidates: list[tuple[dict, dict, str]] = []
        for row in improvement_rows:
            sid = row["self_concern_id"]
            fp = improvement_fps[sid]
            if prev_improvements.get(sid) == fp:
                continue
            cand = _improvement_candidate(
                row, fingerprint=fp, now_epoch=now,
                max_text_chars=max_text_chars, counters=counters)
            improvement_candidates.append((row, cand, fp))

        ordered = ([("concern", item) for item in concern_candidates]
                   + [("improvement", item) for item in improvement_candidates])
        selected: list[tuple[str, dict, dict, str]] = []
        processed_ids: set[tuple[str, str]] = set()
        for endpoint, (row, cand, fp) in ordered:
            item_id = row["id"] if endpoint == "concern" \
                else row["self_concern_id"]
            if cand.get("skip"):
                processed_ids.add((endpoint, item_id))
                continue
            record = cand["record"]
            stable_key = str(record["_stable_key"])
            event_key = str(record["event_key"])
            if stable_key in emitted or event_key in file_keys:
                counters["skipped_duplicates"] += 1
                processed_ids.add((endpoint, item_id))
                emitted.setdefault(stable_key, {
                    "seq": int(state.get("next_seq") or 1),
                    "event_key": event_key,
                    "kind": record["kind"],
                    "payload_sha256": _payload_sha(record["payload"]),
                })
                continue
            if len(selected) >= max_events_per_run:
                counters["unprocessed_due_event_quota"] += 1
                continue
            selected.append((endpoint, row, cand, fp))

        # Build prospective snapshot/state before appending anything.
        new_concerns: dict[str, str] = {}
        concern_ids = {row["id"] for row in concern_rows}
        for cid in concern_ids:
            fp = concern_fps[cid]
            if prev_concerns.get(cid) == fp \
                    or ("concern", cid) in processed_ids:
                new_concerns[cid] = fp
            else:
                old = prev_concerns.get(cid)
                if old is not None:
                    new_concerns[cid] = old
        new_improvements: dict[str, str] = {}
        improvement_ids = {row["self_concern_id"] for row in improvement_rows}
        for sid in improvement_ids:
            fp = improvement_fps[sid]
            if prev_improvements.get(sid) == fp \
                    or ("improvement", sid) in processed_ids:
                new_improvements[sid] = fp
            else:
                old = prev_improvements.get(sid)
                if old is not None:
                    new_improvements[sid] = old
        # Selected candidates are processed in this run; update snapshots.
        for endpoint, row, _cand, fp in selected:
            if endpoint == "concern":
                new_concerns[row["id"]] = fp
            else:
                new_improvements[row["self_concern_id"]] = fp
        next_seq = int(state.get("next_seq") or 1)
        prospective_emitted = dict(emitted)
        for _endpoint, _row, cand, _fp in selected:
            record = cand["record"]
            stable_key = str(record["_stable_key"])
            prospective_emitted[stable_key] = {
                "seq": next_seq,
                "event_key": str(record["event_key"]),
                "kind": record["kind"],
                "payload_sha256": _payload_sha(record["payload"]),
            }
            next_seq += 1
        before_prune = len(prospective_emitted)
        _prune_map(prospective_emitted, max_ledger_keys)
        counters["pruned_ledger_keys"] = max(
            0, before_prune - len(prospective_emitted))
        new_state = {
            "schema": STATE_SCHEMA,
            "producer": PRODUCER,
            "producer_version": PRODUCER_VERSION,
            "cutoff_epoch": float(cutoff),
            "daemon_url": url_key,
            "baseline_done": True,
            "baseline_at": state.get("baseline_at"),
            "concerns": new_concerns,
            "improvements": new_improvements,
            "emitted": prospective_emitted,
            "next_seq": next_seq,
        }
        new_state_bytes = len(json.dumps(
            new_state, indent=2, sort_keys=True, ensure_ascii=False
        ).encode("utf-8")) + 1
        if len(new_concerns) > max_snapshot_keys \
                or len(new_improvements) > max_snapshot_keys:
            return finish("limit_exceeded", EXIT_LIMIT,
                          "snapshot_exceeds_max_snapshot_keys")
        if new_state_bytes > max_state_bytes:
            return finish("limit_exceeded", EXIT_LIMIT,
                          "state_exceeds_max_state_bytes")

        records_to_append = [_clean_record(item[2]["record"])
                             for item in selected]
        if records_to_append:
            if (worker_state / "STOP").exists() \
                    or (state_dir / "STOP").exists():
                return finish("stopped_by_flag", EXIT_STOP,
                              "STOP flag present before signal append")
            if not signals_dir.exists():
                _ensure_dir(signals_dir)
            elif signals_dir.is_symlink() or not signals_dir.is_dir():
                raise FeedbackError("signals_dir_invalid")
            try:
                appended_bytes = _append_records_fsync(
                    signal_path, records_to_append,
                    max_record_bytes=max_record_bytes)
            except FeedbackLimit as exc:
                return finish("limit_exceeded", EXIT_LIMIT, str(exc))
            except FeedbackError as exc:
                return finish("error", EXIT_ERROR, str(exc))
            counters["appended_events"] = len(records_to_append)
            for item in selected:
                if item[2]["kind"] == "correction":
                    counters["appended_corrections"] += 1
                else:
                    counters["appended_concerns"] += 1
            counters["signals_emitted"] = counters["appended_events"]
            counters["corrections_emitted"] = counters["appended_corrections"]
            counters["concerns_emitted"] = counters["appended_concerns"]
            summary["signal_file_bytes"] = appended_bytes
            try:
                counters["trimmed_signal_records"] = _trim_signal_file(
                    signal_path, max_bytes=max_signal_bytes,
                    max_records=max_signal_records)
            except FeedbackError as exc:
                # Records are durably appended; fail closed on trim error and
                # leave state uncommitted so replay is deduplicated by keys.
                return finish("error", EXIT_ERROR, str(exc))
        # Re-check STOP before the final state publish.
        if (worker_state / "STOP").exists() or (state_dir / "STOP").exists():
            return finish("stopped_by_flag", EXIT_STOP,
                          "STOP flag present before state commit")
        try:
            _atomic_write_json(paths["state"], new_state)
        except OSError as exc:
            return finish("error", EXIT_ERROR,
                          f"state_write_{type(exc).__name__}")
        summary["state_keys"] = {
            "concerns": len(new_concerns),
            "improvements": len(new_improvements),
            "emitted": len(prospective_emitted),
        }
        try:
            if signal_path.exists():
                summary["signal_file_bytes"] = signal_path.stat().st_size
                summary["signal_file_records"] = len([
                    line for line in signal_path.read_bytes().splitlines()
                    if line.strip()])
        except OSError:
            pass
        return finish("ok", EXIT_OK)
    except FeedbackError as exc:
        code = EXIT_LIMIT if isinstance(exc, FeedbackLimit) else EXIT_ERROR
        status = "limit_exceeded" if isinstance(exc, FeedbackLimit) else "error"
        return finish(status, code, str(exc))
    except Exception as exc:  # noqa: BLE001 -- never leak content/paths detail
        return finish("error", EXIT_ERROR, f"unexpected_{type(exc).__name__}")
    finally:
        with contextlib.suppress(Exception):
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
        with contextlib.suppress(Exception):
            os.close(lock_fd)


def _config(args: argparse.Namespace) -> dict:
    daemon_state = Path(args.daemon_state)
    signals_dir = (Path(args.signals_dir) if args.signals_dir
                   else daemon_state / DEFAULT_SIGNALS_DIRNAME)
    return {
        "state_dir": Path(args.state_dir),
        "worker_state": Path(args.worker_state),
        "daemon_state": daemon_state,
        "signals_dir": signals_dir,
        "daemon_url": args.daemon_url,
        "cutoff": float(args.cutoff),
        "max_events_per_run": int(args.max_events_per_run),
        "max_ledger_keys": int(args.max_ledger_keys),
        "max_snapshot_keys": int(args.max_snapshot_keys),
        "max_text_chars": int(args.max_text_chars),
        "max_response_bytes": int(args.max_response_bytes),
        "max_signal_bytes": int(args.max_signal_bytes),
        "max_signal_records": int(args.max_signal_records),
        "max_record_bytes": int(args.max_record_bytes),
        "max_state_bytes": int(args.max_state_bytes),
        "timeout": float(args.timeout),
        "max_turns": int(args.max_turns),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only daemon feedback producer for Ocelot local "
                    "signal bridge")
    sub = parser.add_subparsers(dest="command", required=True)
    run_p = sub.add_parser("run", help="run one bounded feedback cycle")
    run_p.add_argument("--state-dir", default=DEFAULT_STATE_DIR)
    run_p.add_argument("--worker-state", default=DEFAULT_WORKER_STATE)
    run_p.add_argument("--daemon-state", default=DEFAULT_DAEMON_STATE)
    run_p.add_argument("--signals-dir", default=None)
    run_p.add_argument("--daemon-url", default=DEFAULT_DAEMON_URL)
    run_p.add_argument("--cutoff", type=float,
                       default=float(DEFAULT_CUTOFF_EPOCH))
    run_p.add_argument("--max-events-per-run", type=int, default=64)
    run_p.add_argument("--max-ledger-keys", type=int, default=4096)
    run_p.add_argument("--max-snapshot-keys", type=int, default=8192)
    run_p.add_argument("--max-text-chars", type=int, default=8000)
    run_p.add_argument("--max-response-bytes", type=int,
                       default=2 * 1024 * 1024)
    run_p.add_argument("--max-signal-bytes", type=int,
                       default=8 * 1024 * 1024)
    run_p.add_argument("--max-signal-records", type=int, default=4096)
    run_p.add_argument("--max-record-bytes", type=int,
                       default=64 * 1024)
    run_p.add_argument("--max-state-bytes", type=int,
                       default=8 * 1024 * 1024)
    run_p.add_argument("--timeout", type=float, default=2.0)
    run_p.add_argument("--max-turns", type=int, default=1000)
    run_p.add_argument("--once", action="store_true", default=True)
    args = parser.parse_args(argv)
    if args.command == "run":
        result, code = run_once(**_config(args))
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return code
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
