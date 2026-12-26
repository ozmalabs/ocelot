#!/usr/bin/env python3
"""Bounded proof driver for one graph-owned live conversation learning cycle.

The driver targets the live Jabberwock daemon and its promoted checkpoint; it
never reads or mutates the stale continuous-worker `learner.graph`.  It posts
the same graph-owned curriculum wake-up used by the continuous worker, then
mechanically observes the daemon's graph (selection -> TeacherRequest ->
TeacherEvidence -> LessonCandidate -> LessonReplay -> adoption) under fixed
caps and a hard supervisor stop.  All decisions remain in the daemon graph.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8788"
LIVE_STATE = Path.home() / ".local/state/jabberwock-local-qwen"
CONTINUOUS_STATE = Path.home() / ".local/state/ocelot-qwen-continuous"
STOP = CONTINUOUS_STATE / "STOP"
TEACHER_CALLS = LIVE_STATE / "teacher-calls"
CHECKPOINT_DIR = LIVE_STATE / "checkpoints"
BACKUP_DIR = LIVE_STATE / "backups"

PROMPT = (
    "Choose your next conversation capability from your open dialogue gaps. "
    "Your primary goal is broad conversational ability, including complete "
    "multi-part turns and follow-ups. From your own graph, prefer a reusable "
    "capability or composition that could improve several distinct failed "
    "families; state the expected transfer and what would disconfirm it. "
    "Choose a narrow gap only when you judge it to be the best building "
    "block toward that broader goal."
)

WATCH_TYPES = (
    "TeacherRequest", "TeacherEvidence", "LessonCandidate", "LessonReplay",
    "LearnedInstructionConstruction", "SelfCurriculumSelection",
    "IndependentConstructionReplayWitness", "ConversationTaskOperationPlan",
)
TERMINAL_REQUEST = {"completed", "unavailable", "cancelled", "failed"}
NONTERMINAL_REQUEST = {"requested", "running", "dispatched", "io_pending", "pending"}


def utcnow() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def systemctl(*args: str, timeout: float = 60.0) -> str:
    try:
        result = subprocess.run(["systemctl", "--user", *args],
                                capture_output=True, text=True, timeout=timeout)
        return str(result.stdout or "").strip() or f"rc={result.returncode}"
    except subprocess.TimeoutExpired as exc:
        return f"timeout_after_{exc.timeout}s"


def http_json(method: str, path: str, payload: dict[str, Any] | None = None,
              timeout: float = 30.0) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        BASE_URL + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def api_get(path: str, timeout: float = 30.0) -> dict[str, Any]:
    return http_json("GET", path, timeout=timeout)


def api_post(path: str, payload: dict[str, Any], timeout: float = 30.0) -> dict[str, Any]:
    return http_json("POST", path, payload, timeout=timeout)


def node_total(node_type: str) -> int:
    try:
        return int(api_get(
            f"/api/debug/graph/nodes?type={node_type}&offset=0&limit=1",
            timeout=15).get("total") or 0)
    except Exception:
        return 0


def newest_nodes(node_type: str, base_total: int, limit: int = 100) -> list[dict[str, Any]]:
    offset = max(0, int(base_total))
    result = api_get(
        f"/api/debug/graph/nodes?type={node_type}&offset={offset}&limit={limit}",
        timeout=20)
    return [node for node in (result.get("nodes") or []) if isinstance(node, dict)]


def node_detail(node_id: int) -> dict[str, Any]:
    return api_get(f"/api/debug/graph/nodes/{int(node_id)}", timeout=15)


def live_snapshot() -> Path | None:
    snapshots = sorted(CHECKPOINT_DIR.glob("snapshot-*.save"),
                       key=lambda path: path.stat().st_mtime, reverse=True)
    return snapshots[0] if snapshots else None


def teacher_journal_state() -> dict[str, dict[str, int]]:
    state: dict[str, dict[str, int]] = {}
    if not TEACHER_CALLS.is_dir():
        return state
    for path in TEACHER_CALLS.glob("teacher-*.jsonl"):
        stat = path.stat()
        state[path.name] = {"size": int(stat.st_size),
                            "mtime_ns": int(stat.st_mtime_ns)}
    return state


def _journal_summary(baseline: dict[str, dict[str, int]]) -> dict[str, Any]:
    changed = []
    if not TEACHER_CALLS.is_dir():
        return {"files": [], "dispatched": 0, "received": 0, "prompt_tokens": 0,
                "completion_tokens": 0, "inference_seconds": 0.0,
                "changed_files": changed, "errors": []}
    for path in sorted(TEACHER_CALLS.glob("teacher-*.jsonl"),
                       key=lambda p: p.stat().st_mtime):
        stat = path.stat()
        identity = baseline.get(path.name)
        if (identity is not None and identity.get("size") == stat.st_size
                and identity.get("mtime_ns") == stat.st_mtime_ns):
            continue
        events = []
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    events.append(json.loads(line))
        except (OSError, ValueError):
            continue
        dispatched = sum(event.get("status") == "dispatched" for event in events)
        received = [event for event in events if event.get("status") == "received"]
        changed.append({
            "file": path.name,
            "bytes": int(stat.st_size),
            "dispatched": dispatched,
            "received": len(received),
            "prompt_tokens": sum(int(event.get("prompt_tokens") or 0)
                                 for event in received),
            "completion_tokens": sum(int(event.get("completion_tokens") or 0)
                                     for event in received),
            "inference_seconds": round(sum(float(event.get("elapsed_seconds") or 0)
                                           for event in received), 3),
            "statuses": sorted({str(event.get("status")) for event in events}),
        })
    return {
        "files": [row["file"] for row in changed],
        "changed_files": changed,
        "dispatched": sum(row["dispatched"] for row in changed),
        "received": sum(row["received"] for row in changed),
        "prompt_tokens": sum(row["prompt_tokens"] for row in changed),
        "completion_tokens": sum(row["completion_tokens"] for row in changed),
        "inference_seconds": round(sum(row["inference_seconds"]
                                       for row in changed), 3),
    }


def live_identity() -> dict[str, Any]:
    status = api_get("/api/status", timeout=20)
    graph = api_get("/api/debug/graph", timeout=20)
    rules = api_get("/api/debug/graph/rules?name=graph_native_conversation_task_outcome",
                    timeout=20)
    improvement = api_get("/api/self_improvement", timeout=30)
    stages: dict[str, int] = {}
    for item in improvement.get("items", []):
        stage = str(item.get("stage") or "")
        stages[stage] = stages.get(stage, 0) + 1
    task_rules = [rule for rule in rules.get("rules", [])
                  if rule.get("name") == "graph_native_conversation_task_outcome"]
    snapshot = live_snapshot()
    return {
        "queried_at": utcnow(),
        "status": status,
        "graph": graph,
        "task_rule_active": any(rule.get("active") is True for rule in task_rules),
        "task_rule_count": len(task_rules),
        "self_improvement_stages": stages,
        "unhandled_concerns": int(stages.get("reply_fix_unhandled", 0)),
        "latest_checkpoint": str(snapshot) if snapshot else None,
        "latest_checkpoint_sha256": sha(snapshot) if snapshot else None,
        "latest_checkpoint_nodes": len(
            json.loads(snapshot.read_text(encoding="utf-8"))["graph"]["nodes"])
        if snapshot else None,
        "latest_checkpoint_rules": len(
            json.loads(snapshot.read_text(encoding="utf-8")).get("rules", []))
        if snapshot else None,
        "service_state": systemctl("is-active", "jabberwock-local-qwen.service"),
        "continuous_worker_state": systemctl("is-active",
                                              "ocelot-qwen-continuous.service"),
        "stop_marker_present": STOP.exists(),
    }


def safe_newest_nodes(node_type: str, base_total: int, limit: int = 100) -> list[dict[str, Any]]:
    try:
        return newest_nodes(node_type, base_total, limit)
    except Exception:
        return []


def snapshot_identity(snapshot: Path) -> dict[str, Any]:
    data = json.loads(snapshot.read_text(encoding="utf-8"))
    graph = data.get("graph") or {}
    nodes = graph.get("nodes") or []
    rules = data.get("rules") or []
    task_rules = [rule for rule in rules
                  if rule.get("name") == "graph_native_conversation_task_outcome"]
    totals: dict[str, int] = {}
    for node in nodes:
        kind = str(node.get("type") or "")
        if kind in WATCH_TYPES:
            totals[kind] = totals.get(kind, 0) + 1
    # Count unhandled concerns via the same mechanical list_self_improvement
    # read used by the live daemon; this is offline and Qwen-free.
    unhandled = 0
    try:
        sys.path.insert(0, str(ROOT))
        from substrate.world_adapter import WorldAdapter
        from scripts.jabberwock_daemon import list_self_improvement
        adapter = WorldAdapter.load(str(snapshot))
        items = list_self_improvement(adapter).get("items", [])
        unhandled = sum(1 for item in items
                        if item.get("stage") == "reply_fix_unhandled")
        stages: dict[str, int] = {}
        for item in items:
            stage = str(item.get("stage") or "")
            stages[stage] = stages.get(stage, 0) + 1
    except Exception:
        stages = {}
    return {
        "queried_at": utcnow(),
        "status": {"ok": False, "source": "offline_snapshot"},
        "graph": {
            "ok": True,
            "node_count": len(nodes),
            "edge_count": len(graph.get("edges") or []),
            "rule_count": len(rules),
            "next_id": graph.get("next_id"),
        },
        "task_rule_active": any(rule.get("active") is True for rule in task_rules),
        "task_rule_count": len(task_rules),
        "self_improvement_stages": stages,
        "unhandled_concerns": unhandled,
        "latest_checkpoint": str(snapshot),
        "latest_checkpoint_sha256": sha(snapshot),
        "latest_checkpoint_nodes": len(nodes),
        "latest_checkpoint_rules": len(rules),
        "service_state": systemctl("is-active", "jabberwock-local-qwen.service"),
        "continuous_worker_state": systemctl("is-active",
                                              "ocelot-qwen-continuous.service"),
        "stop_marker_present": STOP.exists(),
    }


def request_single_target_check(requests: list[dict[str, Any]],
                                target_concern: dict[str, Any]) -> list[dict[str, Any]]:
    """Mechanically verify each request carries the one frozen target.

    A target concern's own content may mention its source concern id (for
    example #39107 inside #136018), so check the first occurrence and require
    the full frozen target content rather than rejecting nested source ids.
    """
    import re as _re
    target_id = int(target_concern.get("concern_id"))
    target_content = str(target_concern.get("content") or "")
    rows = []
    for node in requests:
        attrs = node.get("attrs") if isinstance(node.get("attrs"), dict) else node
        content = str((attrs or {}).get("question_content") or "")
        mentioned = [int(v) for v in _re.findall(r"concern #(\d+)", content)]
        rows.append({
            "id": node.get("id") if isinstance(node, dict) else None,
            "mentioned_concern_ids_in_order": mentioned,
            "first_mentioned_concern_id": mentioned[0] if mentioned else None,
            "contains_frozen_target_content": bool(
                target_content and target_content in content),
        })
    return rows


def target_concern_for_snapshot(snapshot: Path) -> dict[str, Any] | None:
    """Pre-freeze the graph-owned selector's first genuine remaining gap."""
    from domains.conversation_action import (
        concern_replayable_evidence, select_curriculum_concerns)
    from substrate.world_adapter import WorldAdapter
    adapter = WorldAdapter.load(str(snapshot))
    try:
        selected = select_curriculum_concerns(adapter, framing=PROMPT, limit=1)
        if not selected:
            return None
        node, attrs = selected[0]
        evidence = concern_replayable_evidence(adapter, node, attrs)
        return {
            "concern_id": int(node.value),
            "source": attrs.get("source"),
            "kind": attrs.get("kind"),
            "status": attrs.get("status"),
            "evaluation_dimension": attrs.get("evaluation_dimension"),
            "content": str(attrs.get("content") or ""),
            "content_sha256": hashlib.sha256(
                str(attrs.get("content") or "").encode("utf-8")).hexdigest(),
            "selected_concern_ids": [int(n.value) for n, _ in selected],
            "replayable_evidence": evidence,
            "evidence_complete": bool(evidence and evidence.get("complete")),
        }
    finally:
        adapter.close()


def prepare(manifest_path: Path, backup_path: Path,
            continuation_of: Path | None = None,
            attempt1_elapsed_seconds: float = 0.0) -> dict[str, Any]:
    if manifest_path.exists():
        raise FileExistsError(manifest_path)
    if not STOP.exists():
        raise RuntimeError("STOP must be present before preparing the bounded cycle")
    snapshot = live_snapshot()
    if snapshot is None:
        raise RuntimeError("no live checkpoint snapshot")
    if continuation_of is not None:
        previous = json.loads(continuation_of.read_text(encoding="utf-8"))
        # The previous target snapshot may have rotated out of the keep-3
        # checkpoint directory; continuation always targets the newest verified
        # live snapshot and keeps its own rollback backup.
        identity = snapshot_identity(snapshot)
        totals = dict(previous.get("baseline", {}).get("node_totals", {}))
        if not totals:
            totals = {node_type: 0 for node_type in WATCH_TYPES}
        # Continue the cycle from the original baseline totals so every
        # TeacherRequest and journal across both supervised attempts is counted
        # against the same frozen cap.  The interrupted state resumes from the
        # latest live checkpoint, not from the stale learner.graph.
        journal_baseline = previous.get("baseline", {}).get("teacher_journal_state", {})
        live_hash = sha(snapshot)
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        if backup_path.exists():
            raise FileExistsError(backup_path)
        shutil.copyfile(snapshot, backup_path)
        os.utime(backup_path, None)
        if sha(backup_path) != live_hash:
            raise RuntimeError("rollback backup digest mismatch")
        stale_learner = CONTINUOUS_STATE / "learner.graph"
        stale_hash = sha(stale_learner) if stale_learner.exists() else None
        manifest = {
            "schema": "qwen_live_cycle_manifest.v2_continuation",
            "frozen_at": utcnow(),
            "status": "prepared",
            "mode": "continuation",
            "continuation_of": str(continuation_of),
            "continuation_of_sha256": sha(continuation_of),
            "attempt1_elapsed_seconds": attempt1_elapsed_seconds,
            "start_existing_daemon": True,
            "bootstrap_prompt": None,
            "driver": {
                "kind": "live_daemon_http_api_resume_graph_owned_request",
                "base_url": BASE_URL,
                "uses_stale_learner_graph": False,
                "stale_learner_graph": str(stale_learner),
                "stale_learner_graph_sha256": stale_hash,
                "live_target_checkpoint": str(snapshot),
                "live_target_checkpoint_sha256": live_hash,
                "stale_conversation_pending_sha256": (
                    sha(CONTINUOUS_STATE / "conversation-curriculum-pending.json")
                    if (CONTINUOUS_STATE / "conversation-curriculum-pending.json").exists()
                    else None),
            },
            "caps": {
                "max_teacher_requests": 12,
                "max_qwen_call_dispatches": 240,
                "max_wall_seconds_total": 7200,
                "max_wall_seconds": max(1, int(7200 - attempt1_elapsed_seconds)),
                "hard_supervisor_stop": True,
                "no_bulk_runs": True,
                "restore_stop_after_cycle": True,
            },
            "stop_condition": (
                "Same frozen cycle caps: at most 12 TeacherRequests total and "
                "7200 s wall total across the two supervised attempts; resume "
                "the existing graph-owned interrupted TeacherRequest from the "
                "current live checkpoint, hard-stop at caps, restore STOP at "
                "cycle end."),
            "rollback": {
                "backup_path": str(backup_path),
                "backup_sha256": live_hash,
                "live_state_directory": str(LIVE_STATE),
            },
            "baseline": {
                **identity,
                "node_totals": totals,
                "teacher_journal_state": journal_baseline,
                "stale_learner_graph_present": stale_learner.exists(),
                "stale_learner_graph_size": int(stale_learner.stat().st_size)
                if stale_learner.exists() else None,
            },
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        return manifest
    identity = live_identity()
    if identity["service_state"] != "active":
        raise RuntimeError("live daemon is not active")
    if not identity["task_rule_active"]:
        raise RuntimeError("task rule is not active on the live daemon")
    stale_learner = CONTINUOUS_STATE / "learner.graph"
    stale_hash = sha(stale_learner) if stale_learner.exists() else None
    live_hash = sha(snapshot)
    if stale_hash is not None and stale_hash == live_hash:
        raise RuntimeError("stale learner.graph unexpectedly equals live checkpoint")
    backup_path.parent.mkdir(parents=True, exist_ok=True)
    if backup_path.exists():
        raise FileExistsError(backup_path)
    shutil.copyfile(snapshot, backup_path)
    os.utime(backup_path, None)
    if sha(backup_path) != live_hash:
        raise RuntimeError("rollback backup digest mismatch")
    totals = {node_type: node_total(node_type) for node_type in WATCH_TYPES}
    target_concern = target_concern_for_snapshot(snapshot)
    if target_concern is None:
        raise RuntimeError("graph-owned selector has no eligible target concern")
    if len(target_concern.get("selected_concern_ids") or []) != 1:
        raise RuntimeError(
            "single-concern targeting requires exactly one selected concern; "
            f"got {target_concern.get('selected_concern_ids')}")
    if not target_concern.get("evidence_complete") or not target_concern.get(
            "replayable_evidence"):
        raise RuntimeError(
            "selected curriculum concern lacks replayable failed-turn evidence "
            "(utterance + trace + evaluation)")
    manifest = {
        "schema": "qwen_live_cycle_manifest.v1",
        "frozen_at": utcnow(),
        "status": "prepared",
        "mode": "initial",
        "start_existing_daemon": False,
        "driver": {
            "kind": "live_daemon_http_api",
            "base_url": BASE_URL,
            "bootstrap_prompt": PROMPT,
            "uses_stale_learner_graph": False,
            "stale_learner_graph": str(stale_learner),
            "stale_learner_graph_sha256": stale_hash,
            "live_target_checkpoint": str(snapshot),
            "live_target_checkpoint_sha256": live_hash,
            "stale_conversation_pending_sha256": (
                sha(CONTINUOUS_STATE / "conversation-curriculum-pending.json")
                if (CONTINUOUS_STATE / "conversation-curriculum-pending.json").exists()
                else None),
        },
        "caps": {
            "max_teacher_requests": 12,
            "max_qwen_call_dispatches": 240,
            "max_wall_seconds_total": 7200,
            "max_wall_seconds": 7200,
            "hard_supervisor_stop": True,
            "no_bulk_runs": True,
            "restore_stop_after_cycle": True,
        },
        "stop_condition": (
            "Hard supervisor creates/restores STOP at 12 TeacherRequests, a "
            "runaway model-call guard, or 7200 s wall; normal cycle ends when the "
            "graph-owned request reaches a terminal state and the resulting "
            "lesson/replay/adoption state is terminal (or stalls without further "
            "graph progress). STOP is restored immediately at cycle end."),
        "target_concern": target_concern,
        "single_concern_targeting": True,
        "rollback": {
            "backup_path": str(backup_path),
            "backup_sha256": live_hash,
            "live_state_directory": str(LIVE_STATE),
        },
        "baseline": {
            **identity,
            "node_totals": totals,
            "teacher_journal_state": teacher_journal_state(),
            "stale_learner_graph_present": stale_learner.exists(),
            "stale_learner_graph_size": int(stale_learner.stat().st_size)
            if stale_learner.exists() else None,
        },
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


def _stop_hard(report: dict[str, Any], reason: str, *, stop_daemon: bool) -> None:
    STOP.parent.mkdir(parents=True, exist_ok=True)
    STOP.touch()
    report["hard_stop_triggered"] = True
    report["stop_reason"] = reason
    if stop_daemon:
        report["daemon_stop_output"] = systemctl("stop", "jabberwock-local-qwen.service")
        report["daemon_stopped_by_supervisor"] = True


def run(manifest_path: Path, output_path: Path) -> dict[str, Any]:
    if output_path.exists():
        raise FileExistsError(output_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    caps = manifest["caps"]
    if caps.get("hard_supervisor_stop") is not True:
        raise RuntimeError("manifest lacks hard supervisor stop")
    if not STOP.exists():
        raise RuntimeError("STOP must be present before launching the bounded cycle")
    continuation = manifest.get("mode") == "continuation"
    if continuation and systemctl("is-active", "jabberwock-local-qwen.service") != "active":
        # Resume the graph-owned interrupted TeacherRequest from the latest
        # verified live checkpoint; STOP is lifted only inside the supervisor.
        STOP.unlink(missing_ok=True)
        try:
            start_attempt = systemctl("start", "jabberwock-local-qwen.service")
            for _ in range(120):
                try:
                    probe = api_get("/api/status", timeout=5)
                    if probe.get("ok"):
                        break
                except Exception:
                    pass
                time.sleep(1)
        except Exception:
            STOP.parent.mkdir(parents=True, exist_ok=True)
            STOP.touch()
            raise
    else:
        start_attempt = None
    before = live_identity()
    if before["service_state"] != "active":
        raise RuntimeError("live daemon is not active")
    if not before["task_rule_active"]:
        raise RuntimeError("live task rule is not active")
    stale_learner = CONTINUOUS_STATE / "learner.graph"
    current_stale_hash = sha(stale_learner) if stale_learner.exists() else None
    if current_stale_hash != manifest["driver"].get("stale_learner_graph_sha256"):
        raise RuntimeError("stale learner.graph changed; refusing to guess driver state")
    totals_before = {node_type: node_total(node_type) for node_type in WATCH_TYPES}
    baseline = manifest["baseline"]
    report: dict[str, Any] = {
        "schema": "qwen_live_cycle.v1",
        "status": "running",
        "started_at": utcnow(),
        "manifest": str(manifest_path),
        "manifest_sha256": sha(manifest_path),
        "caps": caps,
        "before": {**before, "node_totals": totals_before},
        "teacher_journal_baseline_sha": hashlib.sha256(
            json.dumps(manifest["baseline"].get("teacher_journal_state", {}),
                       sort_keys=True).encode()).hexdigest(),
        "checks": {},
        "events": [],
    }
    start_mono = time.monotonic()
    attempt1_elapsed = float(manifest.get("attempt1_elapsed_seconds") or 0.0)
    deadline = start_mono + int(caps["max_wall_seconds"])
    if start_attempt is not None:
        report["start_attempt"] = start_attempt
    journal_baseline = manifest["baseline"].get("teacher_journal_state", {})
    stop_restored = False
    turn_id = None
    turn_reply = None
    stop_reason = None
    hard_stop = False
    try:
        # Temporarily lift STOP only inside the guarded supervisor window.
        STOP.unlink(missing_ok=True)
        report["stop_removed_at"] = utcnow()
        report["events"].append({"at": utcnow(), "event": "stop_lifted"})
        if continuation:
            report["chat_dispatch"] = None
            report["events"].append({
                "at": utcnow(), "event": "resumed_interrupted_graph_owned_request"})
        else:
            response = api_post("/api/chat", {"text": PROMPT}, timeout=30)
            report["chat_dispatch"] = response
            if not response.get("ok") or not isinstance(response.get("turn_id"), int):
                stop_reason = "chat_dispatch_rejected"
            else:
                turn_id = int(response["turn_id"])
                report["turn_id"] = turn_id
                turn_deadline = min(deadline, time.monotonic() + 180)
                while time.monotonic() < turn_deadline:
                    detail = api_get(f"/api/chat/turns/{turn_id}", timeout=20)
                    if detail.get("status") != "pending":
                        turn_reply = detail.get("reply")
                        report["chat_turn"] = detail
                        break
                    time.sleep(2)
        last_signature = None
        last_change = time.monotonic()
        selected_baseline = None
        while stop_reason is None:
            now_mono = time.monotonic()
            if now_mono >= deadline:
                _stop_hard(report, "hard_wall_cap", stop_daemon=True)
                hard_stop = True
                stop_reason = "hard_wall_cap"
                break
            if STOP.exists() and report.get("events") and any(
                    event.get("event") == "stop_lifted"
                    for event in report["events"]):
                # A supervisor/external STOP created while we were running.
                if report.get("stop_reason") is None:
                    stop_reason = "external_stop_detected"
                    break
            journals = _journal_summary(journal_baseline)
            new_requests = newest_nodes("TeacherRequest", totals_before["TeacherRequest"])
            active_requests = [
                node for node in new_requests
                if str((node.get("attrs") or {}).get("status") or "")
                in NONTERMINAL_REQUEST]
            terminal_requests = [
                node for node in new_requests
                if str((node.get("attrs") or {}).get("status") or "")
                in TERMINAL_REQUEST]
            if len(new_requests) > int(caps["max_teacher_requests"]):
                _stop_hard(report, "hard_teacher_request_cap", stop_daemon=True)
                hard_stop = True
                stop_reason = "hard_teacher_request_cap"
                break
            if journals["dispatched"] > int(caps["max_qwen_call_dispatches"]):
                _stop_hard(report, "hard_qwen_call_cap", stop_daemon=True)
                hard_stop = True
                stop_reason = "hard_qwen_call_cap"
                break
            new_evidence = newest_nodes("TeacherEvidence", totals_before["TeacherEvidence"])
            new_lessons = newest_nodes("LessonCandidate", totals_before["LessonCandidate"])
            new_replays = newest_nodes("LessonReplay", totals_before["LessonReplay"])
            new_construction_witnesses = newest_nodes(
                "IndependentConstructionReplayWitness",
                totals_before["IndependentConstructionReplayWitness"])
            new_constructions = newest_nodes(
                "LearnedInstructionConstruction",
                totals_before["LearnedInstructionConstruction"])
            new_selections = newest_nodes(
                "SelfCurriculumSelection", totals_before["SelfCurriculumSelection"])
            signature = (
                len(new_requests), len(new_evidence), len(new_lessons),
                len(new_replays), len(new_constructions), len(new_selections),
                len(new_construction_witnesses),
                tuple(sorted(str((n.get("attrs") or {}).get("status") or "")
                             for n in new_requests)),
                tuple(sorted(str((n.get("attrs") or {}).get("status") or "")
                             for n in new_lessons)),
                journals["dispatched"], journals["received"],
            )
            if signature != last_signature:
                last_signature = signature
                last_change = now_mono
                report["events"].append({
                    "at": utcnow(), "event": "progress", "signature": list(signature)})
            adopted_constructions = [
                node for node in new_constructions
                if str((node.get("attrs") or {}).get("status") or "") == "adopted"]
            adopted_lessons = [
                node for node in new_lessons
                if str((node.get("attrs") or {}).get("status") or "")
                in {"adopted", "retained"}]
            passed_replays = [
                node for node in new_replays
                if str((node.get("attrs") or {}).get("outcome") or "") == "passed"]
            if (adopted_constructions or adopted_lessons) and not active_requests:
                # Give the graph a moment to finish any post-adoption writes.
                time.sleep(5)
                stop_reason = "adoption_observed"
                break
            if new_requests and not active_requests:
                if passed_replays and now_mono - last_change >= 90:
                    stop_reason = "replay_passed_without_adoption"
                    break
                if not new_lessons and now_mono - last_change >= 120:
                    stop_reason = "request_terminal_no_lesson"
                    break
                if new_lessons and now_mono - last_change >= 180:
                    stop_reason = "lesson_terminal_without_adoption"
                    break
            if (turn_reply is not None and not new_requests
                    and now_mono - last_change >= 120):
                stop_reason = "no_teacher_request_minted"
                break
            if now_mono - last_change >= 300:
                stop_reason = "no_graph_progress_timeout"
                break
            time.sleep(5)
        report["stop_reason"] = stop_reason or "normal_exit"
        report["hard_stop_triggered"] = hard_stop
    finally:
        # Always restore STOP unless a hard stop already stopped the daemon.
        if not report.get("daemon_stopped_by_supervisor"):
            STOP.parent.mkdir(parents=True, exist_ok=True)
            STOP.touch()
            stop_restored = True
        report["stop_restored"] = stop_restored or STOP.exists()
        current_mono = time.monotonic()
        journals = _journal_summary(journal_baseline)
        new_requests = safe_newest_nodes("TeacherRequest", totals_before["TeacherRequest"])
        new_evidence = safe_newest_nodes("TeacherEvidence", totals_before["TeacherEvidence"])
        new_lessons = safe_newest_nodes("LessonCandidate", totals_before["LessonCandidate"])
        new_replays = safe_newest_nodes("LessonReplay", totals_before["LessonReplay"])
        new_constructions = safe_newest_nodes(
            "LearnedInstructionConstruction",
            totals_before["LearnedInstructionConstruction"])
        new_selections = safe_newest_nodes(
            "SelfCurriculumSelection", totals_before["SelfCurriculumSelection"])
        new_witnesses = safe_newest_nodes(
            "IndependentConstructionReplayWitness",
            totals_before["IndependentConstructionReplayWitness"])
        # Save/reload proof: daemon saves on stop, then reloads the newest
        # snapshot if it is still active; if supervisor hard-stopped it, leave
        # the verified checkpoint and record that explicit state.
        reload_result: dict[str, Any] = {}
        if not report.get("daemon_stopped_by_supervisor"):
          try:
            stop_out = systemctl("stop", "jabberwock-local-qwen.service", timeout=60.0)
            for _ in range(60):
                if systemctl("is-active", "jabberwock-local-qwen.service") == "inactive":
                    break
                time.sleep(1)
            time.sleep(2)
            snapshot_after_stop = live_snapshot()
            reload_result["stopped_for_save"] = True
            reload_result["stop_output"] = stop_out
            reload_result["checkpoint_after_stop"] = (
                str(snapshot_after_stop) if snapshot_after_stop else None)
            reload_result["checkpoint_after_stop_sha256"] = (
                sha(snapshot_after_stop) if snapshot_after_stop else None)
            # Restart daemon only with STOP present in the live state; the
            # daemon has no new TeacherRequest in this completed cycle state.
            start_out = systemctl("start", "jabberwock-local-qwen.service")
            reload_result["start_output"] = start_out
            reloaded = False
            for _ in range(90):
                try:
                    status = api_get("/api/status", timeout=5)
                    if status.get("ok"):
                        reloaded = True
                        break
                except Exception:
                    pass
                time.sleep(1)
            reload_result["reloaded"] = reloaded
            try:
                after = live_identity()
                reload_result["after"] = after
            except Exception as exc:
                reload_result["after_error"] = f"{type(exc).__name__}: {exc}"
          except Exception as exc:
            reload_result["reload_error"] = f"{type(exc).__name__}: {exc}"
        report["save_reload"] = reload_result
        report["wall_seconds"] = round(attempt1_elapsed + current_mono - start_mono, 3)
        report["wall_seconds_this_attempt"] = round(current_mono - start_mono, 3)
        report["ended_at"] = utcnow()
        report["teacher_calls"] = journals
        report["new_nodes"] = {
            "TeacherRequest": new_requests,
            "TeacherEvidence": new_evidence,
            "LessonCandidate": new_lessons,
            "LessonReplay": new_replays,
            "LearnedInstructionConstruction": new_constructions,
            "SelfCurriculumSelection": new_selections,
            "IndependentConstructionReplayWitness": new_witnesses,
        }
        report["teacher_requests"] = [
            {key: (node.get("attrs") or {}).get(key)
             for key in ("status", "origin", "question_kind", "question_predicate",
                         "evaluation_dimension", "teacher_tier", "question_content")}
            | {"id": node.get("id")}
            for node in new_requests
        ]
        report["lessons"] = [
            {key: (node.get("attrs") or {}).get(key)
             for key in ("status", "alignment_status", "lesson_key",
                         "unresolved_reason", "teacher_free_transfer_passed")}
            | {"id": node.get("id")}
            for node in new_lessons
        ]
        report["replays"] = [
            {key: (node.get("attrs") or {}).get(key)
             for key in ("outcome", "validation_kind", "evaluator_id",
                         "passed_cases", "total_cases")}
            | {"id": node.get("id")}
            for node in new_replays
        ]
        report["constructions"] = [
            {key: (node.get("attrs") or {}).get(key)
             for key in ("status", "name", "connective", "operation", "source",
                         "evaluator_id", "pattern")}
            | {"id": node.get("id")}
            for node in new_constructions
        ]
        report["new_selections"] = [
            {key: (node.get("attrs") or {}).get(key)
             for key in ("status", "selected_concern_ids",
                         "selected_evaluation_dimension", "selected_kinds",
                         "selection_framing")}
            | {"id": node.get("id")}
            for node in new_selections
        ]
        target_concern_id = (manifest.get("target_concern") or {}).get("concern_id")
        target_selected = any(
            target_concern_id in (node.get("attrs") or {}).get(
                "selected_concern_ids", [])
            for node in new_selections)
        report["target_concern_selected"] = target_selected
        selection_ids = [
            list((node.get("attrs") or {}).get("selected_concern_ids") or [])
            for node in new_selections]
        single_concern_selection = bool(selection_ids) and all(
            len(ids) == 1 for ids in selection_ids)
        if target_concern_id is not None:
            single_concern_selection = (
                single_concern_selection
                and all(ids == [target_concern_id] for ids in selection_ids))
        report["single_concern_selection"] = single_concern_selection
        request_targets = request_single_target_check(
            new_requests, manifest.get("target_concern") or {})
        report["request_targets"] = request_targets
        requests_single_target = bool(request_targets) and all(
            (row["contains_frozen_target_content"]
             and (row["first_mentioned_concern_id"] is None
                  or row["first_mentioned_concern_id"] == target_concern_id))
            for row in request_targets)
        request_evidence_rows = []
        for node in new_requests:
            attrs = node.get("attrs") or {}
            request_evidence_rows.append({
                "id": node.get("id"),
                "utterance_present": bool(attrs.get("evidence_utterance")),
                "trace_present": bool(attrs.get("evidence_trace")),
                "evaluation_present": bool(attrs.get("evidence_evaluation")),
                "utterance_source": attrs.get("evidence_utterance_source"),
                "trace_source": attrs.get("evidence_trace_source"),
                "evaluation_source": attrs.get("evidence_evaluation_source"),
            })
        requests_carry_evidence = bool(request_evidence_rows) and all(
            row["utterance_present"] and row["trace_present"]
            and row["evaluation_present"] for row in request_evidence_rows)
        report["request_evidence"] = request_evidence_rows
        report["checks"] = {
            "target_concern_selected": (
                target_concern_id is None or target_selected),
            "single_concern_selection": single_concern_selection,
            "requests_single_target": requests_single_target,
            "requests_carry_replayable_evidence": requests_carry_evidence,
            "manifest_caps_respected": (
                len(new_requests) <= int(caps["max_teacher_requests"])
                and journals["dispatched"] <= int(caps["max_qwen_call_dispatches"])
                and report["wall_seconds"] <= int(caps["max_wall_seconds"])),
            "stop_restored": STOP.exists(),
            "continuous_worker_inactive": (
                systemctl("is-active", "ocelot-qwen-continuous.service") == "inactive"),
            "no_bulk_runs": caps.get("no_bulk_runs") is True,
            "stale_learner_graph_unused": (
                manifest["driver"].get("uses_stale_learner_graph") is False),
        }
        if new_constructions or new_lessons or new_replays:
            report["status"] = "completed"
        else:
            report["status"] = "null_no_adoptable_lesson"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp = output_path.with_name(output_path.name + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, output_path)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "run"])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--backup", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--continuation-of", type=Path, default=None)
    parser.add_argument("--attempt1-elapsed-seconds", type=float, default=0.0)
    args = parser.parse_args()
    if args.action == "prepare":
        if args.backup is None:
            parser.error("--backup is required for prepare")
        result = prepare(args.manifest, args.backup,
                         continuation_of=args.continuation_of,
                         attempt1_elapsed_seconds=args.attempt1_elapsed_seconds)
        print(json.dumps({
            "status": result["status"],
            "manifest": str(args.manifest),
            "live_target": result["driver"]["live_target_checkpoint_sha256"],
            "target_concern": (result.get("target_concern") or {}).get("concern_id"),
            "stale_learner_graph_sha256": result["driver"]["stale_learner_graph_sha256"],
            "caps": result["caps"],
        }, ensure_ascii=False))
        return 0
    if args.output is None:
        parser.error("--output is required for run")
    result = run(args.manifest, args.output)
    print(json.dumps({
        "status": result["status"],
        "stop_reason": result.get("stop_reason"),
        "wall_seconds": result.get("wall_seconds"),
        "requests": len(result.get("teacher_requests", [])),
        "lessons": len(result.get("lessons", [])),
        "replays": len(result.get("replays", [])),
        "constructions": len(result.get("constructions", [])),
        "teacher_calls": result.get("teacher_calls", {}),
        "stop_restored": result.get("stop_restored"),
        "reload": (result.get("save_reload") or {}).get("reloaded"),
        "checks": result.get("checks"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
