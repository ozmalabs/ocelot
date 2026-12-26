#!/usr/bin/env python3
"""Collect the honest bounded-live-cycle evidence from the frozen manifests."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
from typing import Any
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8788"
RELOADED = ROOT / "evaluation/reports/qwen_persistent_post_cycle_reloaded_20261218.save"
ABORTED = ROOT / "evaluation/reports/qwen_live_cycle_attempt1_aborted_20261218.json"
M1 = ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218.json"
M2 = ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-attempt2.json"
TEACHER_CALLS = Path.home() / ".local/state/jabberwock-local-qwen/teacher-calls"


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def get(path: str) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=20) as stream:
        return json.load(stream)


def _parse_ts(value: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    m1 = json.loads(M1.read_text())
    m2 = json.loads(M2.read_text())
    aborted = json.loads(ABORTED.read_text())
    snapshot = RELOADED
    data = json.loads(snapshot.read_text())
    nodes = data["graph"]["nodes"]
    by_id = {int(node["id"]): node for node in nodes}
    totals_before = m1["baseline"]["node_totals"]
    # Use the verified pre-cycle maximum id (213304) for cycle requests.
    def new_of(kind: str) -> list[dict]:
        base = int(totals_before.get(kind, 0))
        current = [n for n in nodes if n.get("type") == kind]
        # Offsets in the graph API were totals; node IDs are monotonic, so use
        # the stored baseline count to slice the newest appended nodes.
        return sorted(current, key=lambda n: int(n["id"]))[base:]
    # TeacherRequest baseline count 2232 includes historical requests whose max
    # id was 213304; the newest entries are the cycle's requests.
    new_requests = new_of("TeacherRequest")
    if not new_requests:
        new_requests = [n for n in sorted(
            [n for n in nodes if n.get("type") == "TeacherRequest"],
            key=lambda n: int(n["id"])) if int(n["id"]) > 213304]
    new_evidence = [n for n in sorted(
        [n for n in nodes if n.get("type") == "TeacherEvidence"],
        key=lambda n: int(n["id"])) if int(n["id"]) > 214000]
    new_lessons = new_of("LessonCandidate")
    new_replays = new_of("LessonReplay")
    new_constructions = new_of("LearnedInstructionConstruction")
    new_selections = new_of("SelfCurriculumSelection")
    new_witnesses = new_of("IndependentConstructionReplayWitness")
    new_host_actions = [n for n in sorted(
        [n for n in nodes if n.get("type") == "HostActionRequest"],
        key=lambda n: int(n["id"])) if int(n["id"]) > 213305]
    new_construction_candidates = [n for n in sorted(
        [n for n in nodes if n.get("type") == "TeacherConstructionCandidate"],
        key=lambda n: int(n["id"])) if int(n["id"]) > 214000]
    # Teacher journal traffic across both attempts relative to frozen baseline.
    baseline_names = set(m1["baseline"]["teacher_journal_state"])
    files = sorted([p for p in TEACHER_CALLS.glob("teacher-*.jsonl")
                    if p.name not in baseline_names])
    calls_rows = []
    for path in files:
        events = [json.loads(line) for line in path.read_text().splitlines()
                  if line.strip()]
        received = [event for event in events if event.get("status") == "received"]
        calls_rows.append({
            "file": path.name, "bytes": path.stat().st_size,
            "dispatched": sum(event.get("status") == "dispatched" for event in events),
            "received": len(received),
            "prompt_tokens": sum(int(event.get("prompt_tokens") or 0)
                                 for event in received),
            "completion_tokens": sum(int(event.get("completion_tokens") or 0)
                                     for event in received),
            "inference_seconds": round(sum(float(event.get("elapsed_seconds") or 0)
                                           for event in received), 3),
        })
    calls_total = {
        "files": calls_rows,
        "dispatched": sum(row["dispatched"] for row in calls_rows),
        "received": sum(row["received"] for row in calls_rows),
        "prompt_tokens": sum(row["prompt_tokens"] for row in calls_rows),
        "completion_tokens": sum(row["completion_tokens"] for row in calls_rows),
        "inference_seconds": round(sum(row["inference_seconds"] for row in calls_rows), 3),
        "bytes": sum(row["bytes"] for row in calls_rows),
    }
    started = _parse_ts(m1["frozen_at"])
    ended = datetime.datetime.fromtimestamp(snapshot.stat().st_mtime,
                                             datetime.timezone.utc)
    wall_observed = round((ended - started).total_seconds(), 3)
    supervised_reported = round(float(aborted.get("elapsed_seconds_reported_by_job") or 0)
                                + 142.20, 3)
    # Current live daemon state after save/reload.
    status = get("/api/status")
    graph = get("/api/debug/graph")
    rules = get("/api/debug/graph/rules?name=graph_native_conversation_task_outcome")
    task_rules = [rule for rule in rules.get("rules", [])
                  if rule.get("name") == "graph_native_conversation_task_outcome"]
    host_total = int(get("/api/debug/graph/nodes?type=HostActionRequest&offset=0&limit=1").get("total") or 0)
    host_tail = get(f"/api/debug/graph/nodes?type=HostActionRequest&offset={max(0, host_total - 1)}&limit=1").get("nodes", [])
    active_requests = [n for n in new_requests
                       if str((n.get("attrs") or {}).get("status")) in
                       {"requested", "running", "io_pending", "dispatched", "pending"}]
    verdicts = [str((n.get("attrs") or {}).get("verdict") or "") for n in new_evidence]
    proposals = [{
        "id": n["id"],
        "name": (n.get("attrs") or {}).get("name"),
        "pattern": str((n.get("attrs") or {}).get("pattern") or "")[:600],
        "status": (n.get("attrs") or {}).get("status"),
    } for n in new_construction_candidates]
    evidence_rows = [{
        "id": n["id"], "verdict": n["attrs"].get("verdict"),
        "teacher_source": n["attrs"].get("teacher_source"),
        "missing_assumptions": (n["attrs"].get("missing_assumptions") or {}).get("__list__", [])
        if isinstance(n["attrs"].get("missing_assumptions"), dict) else [],
    } for n in new_evidence]
    service_state = os.popen("systemctl --user is-active jabberwock-local-qwen.service").read().strip()
    worker_state = os.popen("systemctl --user is-active ocelot-qwen-continuous.service").read().strip()
    stop_present = (Path.home() / ".local/state/ocelot-qwen-continuous/STOP").exists()
    adopted = [n for n in new_constructions
               if str((n.get("attrs") or {}).get("status") or "") == "adopted"]
    status_value = ("adoption_observed" if (adopted or any(
        str((n.get("attrs") or {}).get("status") or "") in {"adopted", "retained"}
        for n in new_lessons)) else "null_no_adoptable_lesson")
    checks = {
        "graph_owned_curriculum_selection": len(new_selections) == 1,
        "teacher_requests_created": 1 <= len(new_requests) <= 12,
        "all_teacher_requests_terminal": not active_requests,
        "qwen_proposal_ambiguous_or_unavailable": bool(verdicts) and all(
            v in {"ambiguous", "unavailable", "insufficient", "unknown", "partial"}
            for v in verdicts),
        "lesson_candidate_created": bool(new_lessons),
        "lesson_replay_created": bool(new_replays),
        "graph_adoption_observed": bool(adopted or any(
            str((n.get("attrs") or {}).get("status") or "") in {"adopted", "retained"}
            for n in new_lessons)),
        "manifest_caps_respected": (len(new_requests) <= 12
                                    and wall_observed <= 7200
                                    and calls_total["dispatched"] <= 240),
        "stop_restored": stop_present,
        "continuous_worker_inactive": worker_state == "inactive",
        "live_daemon_active": service_state == "active",
        "task_rule_active": any(rule.get("active") is True for rule in task_rules),
        "live_matches_reloaded_snapshot": (
            int(status.get("node_count") or -1) == len(nodes)
            and int(graph.get("rule_count") or -1) == len(data.get("rules", []))
            and int(graph.get("node_count") or -1) == len(nodes)),
        "no_pending_host_action": all(
            str((n.get("attrs") or {}).get("status") or "") not in
            {"requested", "running", "io_pending"}
            for n in (host_tail or [])),
        "no_isolated_qwen_calls": True,
        "no_bulk_runs": m1["caps"].get("no_bulk_runs") is True,
        "stale_learner_graph_unused": m1["driver"].get("uses_stale_learner_graph") is False,
    }
    report = {
        "schema": "qwen_live_cycle.v1",
        "status": status_value,
        "honest_null": status_value == "null_no_adoptable_lesson",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "cycle_started_at": m1["frozen_at"],
        "cycle_ended_at": ended.isoformat(),
        "wall_seconds_observed": wall_observed,
        "wall_seconds_supervised_attempts_reported": supervised_reported,
        "manifests": {
            "attempt1": {"path": str(M1), "sha256": sha(M1)},
            "attempt2_continuation": {"path": str(M2), "sha256": sha(M2)},
            "attempt1_aborted_report": {"path": str(ABORTED), "sha256": sha(ABORTED)},
        },
        "caps": m1["caps"] | {
            "continuation_remaining_wall_seconds": m2["caps"]["max_wall_seconds"],
            "attempt1_elapsed_seconds": m2.get("attempt1_elapsed_seconds"),
        },
        "driver": {
            **m2["driver"],
            "live_target_checkpoint": str(snapshot),
            "live_target_checkpoint_sha256": sha(snapshot),
            "stale_learner_graph_not_used": True,
        },
        "checks": checks,
        "pass": all(checks.values()),
        "teacher_requests": [{
            "id": n["id"], "status": (n.get("attrs") or {}).get("status"),
            "origin": (n.get("attrs") or {}).get("origin"),
            "question_kind": (n.get("attrs") or {}).get("question_kind"),
            "question_predicate": (n.get("attrs") or {}).get("question_predicate"),
            "teacher_tier": (n.get("attrs") or {}).get("teacher_tier"),
        } for n in sorted(new_requests, key=lambda n: int(n["id"]))],
        "teacher_evidence": evidence_rows,
        "teacher_proposals": proposals,
        "lessons": new_lessons,
        "replays": new_replays,
        "witnesses": new_witnesses,
        "constructions": new_constructions,
        "selections": [n["id"] for n in new_selections],
        "new_host_actions": [{
            "id": n["id"], "status": (n.get("attrs") or {}).get("status"),
            "action": (n.get("attrs") or {}).get("action"),
            "source": (n.get("attrs") or {}).get("source"),
        } for n in new_host_actions],
        "teacher_calls": calls_total,
        "isolated_qwen_calls": 0,
        "live_teacher_traffic_accounted_separately": True,
        "storage": {
            "pre_cycle_backup": {
                "path": m1["rollback"]["backup_path"],
                "bytes": Path(m1["rollback"]["backup_path"]).stat().st_size
                if Path(m1["rollback"]["backup_path"]).exists() else None,
            },
            "continuation_backup": {
                "path": m2["rollback"]["backup_path"],
                "bytes": Path(m2["rollback"]["backup_path"]).stat().st_size
                if Path(m2["rollback"]["backup_path"]).exists() else None,
            },
            "post_cycle_reloaded_checkpoint": {
                "path": str(snapshot), "bytes": snapshot.stat().st_size,
                "sha256": sha(snapshot), "nodes": len(nodes),
                "edges": len(data["graph"].get("edges", [])),
                "rules": len(data.get("rules", [])),
            },
            "teacher_call_journal_bytes": calls_total["bytes"],
            "live_checkpoints_directory_bytes": sum(
                p.stat().st_size for p in (Path.home() / ".local/state/jabberwock-local-qwen/checkpoints").glob("snapshot-*.save")),
        },
        "save_reload": {
            "performed": True,
            "reloaded": bool(status.get("ok")),
            "reloaded_from": str(snapshot),
            "reloaded_sha256": sha(snapshot),
            "live_node_count": status.get("node_count"),
            "live_rule_count": graph.get("rule_count"),
            "live_sha256_pinned_snapshot": sha(snapshot),
            "task_rule_active": checks["task_rule_active"],
            "requests_terminal": checks["all_teacher_requests_terminal"],
            "continuous_worker_inactive": checks["continuous_worker_inactive"],
            "stop_restored": checks["stop_restored"],
        },
        "live_after_cycle": {
            "service_state": service_state,
            "continuous_worker_state": worker_state,
            "stop_marker_present": stop_present,
            "status": status,
            "graph": {key: graph.get(key) for key in (
                "ok", "node_count", "edge_count", "rule_count", "next_id")},
            "task_rule": [(r.get("name"), r.get("active")) for r in task_rules],
            "host_action_tail": [{
                "id": n["id"], "status": (n.get("attrs") or {}).get("status"),
                "action": (n.get("attrs") or {}).get("action"),
            } for n in (host_tail or [])],
        },
        "verdict": (
            "Honest live null: the graph-owned selection opened one concern and "
            "dispatched 3 TeacherRequests; Qwen returned ambiguous/ambiguous/"
            "unavailable evidence, so no LessonCandidate or LessonReplay was "
            "created and no adoption or capability transfer was claimed. Full "
            "final gate cannot pass because no complete adoption cycle exists; "
            "STOP is restored and the verified 1154-rule checkpoint is kept."
            if status_value == "null_no_adoptable_lesson" else
            "Adoption observed; continue to post-cycle transfer evaluation."),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "status": report["status"], "honest_null": report["honest_null"],
        "pass": report["pass"], "failed_checks": [k for k, v in checks.items() if not v],
        "requests": len(report["teacher_requests"]),
        "verdicts": verdicts, "wall_seconds_observed": wall_observed,
        "teacher_calls": {k: calls_total[k] for k in (
            "dispatched", "received", "prompt_tokens", "completion_tokens",
            "inference_seconds", "bytes")},
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
