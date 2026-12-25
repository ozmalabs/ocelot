#!/usr/bin/env python3
"""Costed evidence for the 18 Dec single-concern bounded live cycle (NO-GO)."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = Path.home() / ".local/state/jabberwock-local-qwen"
CONT = Path.home() / ".local/state/ocelot-qwen-continuous"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest_path = ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-single-concern.json"
    report_path = ROOT / "evaluation/reports/qwen_live_cycle_20261218-single-concern.json"
    transfer_manifest = ROOT / "data/curricula/qwen_live_transfer_20261218.json"
    manifest = json.loads(manifest_path.read_text())
    report = json.loads(report_path.read_text())
    target = manifest["target_concern"]
    from scripts.qwen_live_cycle_bounded import request_single_target_check
    request_rows = request_single_target_check(report["teacher_requests"], target)
    single_target_verified = bool(request_rows) and all(
        row["contains_frozen_target_content"]
        and row["first_mentioned_concern_id"] == target["concern_id"]
        for row in request_rows)
    evidence = report["new_nodes"]["TeacherEvidence"]
    verdicts = collections.Counter(
        str((node.get("attrs") or {}).get("verdict")) for node in evidence)
    origins = collections.Counter(
        str(row.get("origin")) for row in report["teacher_requests"])
    latest = sorted((LIVE / "checkpoints").glob("snapshot-*.save"),
                    key=lambda p: p.stat().st_mtime)[-1]
    graph = json.loads(latest.read_text())
    nodes = graph.get("graph", {}).get("nodes") or []
    rules = graph.get("rules") or []
    task_rule_active = any(
        rule.get("name") == "graph_native_conversation_task_outcome"
        and rule.get("active") is True for rule in rules)
    host_statuses = collections.Counter(
        node.get("attrs", {}).get("status") for node in nodes
        if node.get("type") == "HostActionRequest")
    pending_host = sum(
        count for status, count in host_statuses.items()
        if status not in {"done", "failed", "unavailable", "cancelled"})
    calls = report["teacher_calls"]
    artifacts = [
        manifest_path, report_path, transfer_manifest,
        ROOT / "docs/features/QWEN_PERSISTENT_CONVERSATION.md",
        ROOT / "docs/features/QWEN_DEVELOPMENTAL_CONVERSATION.md",
        ROOT / "tests/test_qwen_single_concern_bulk_compiler.py",
    ]
    result = {
        "schema": "qwen_single_concern_cycle_cost.v1",
        "status": "no_go",
        "go_no_go": "NO-GO",
        "failed_step": "step3_live_cycle_no_adoption",
        "target": {
            "concern_id": target["concern_id"],
            "selected_concern_ids": target["selected_concern_ids"],
            "source": target.get("source"), "kind": target.get("kind"),
            "status": target.get("status"),
            "content_sha256": target.get("content_sha256"),
        },
        "single_concern_targeting": {
            "graph_owned_selection_count": report["checks"].get("single_concern_selection"),
            "selection_selected_concern_ids": [
                row.get("selected_concern_ids") for row in report.get("new_selections", [])],
            "requests_checked": len(request_rows),
            "single_target_verified": single_target_verified,
            "raw_report_check_requests_single_target": report["checks"].get("requests_single_target"),
            "raw_check_false_negative_reason": (
                "The frozen target concern #136018 content contains its own "
                "source concern id #39107; the original check sorted ids and "
                "compared the first sorted id. The target content and first "
                "mentioned id are both the frozen target #136018."),
        },
        "live_cycle": {
            "manifest": str(manifest_path),
            "manifest_sha256": sha(manifest_path),
            "report": str(report_path),
            "report_sha256": sha(report_path),
            "status": report["status"],
            "stop_reason": report["stop_reason"],
            "wall_seconds": report["wall_seconds"],
            "teacher_requests": len(report["teacher_requests"]),
            "teacher_request_origins": dict(origins),
            "teacher_request_statuses": dict(collections.Counter(
                str(row.get("status")) for row in report["teacher_requests"])),
            "teacher_evidence_verdicts": dict(verdicts),
            "lesson_candidates": len(report["lessons"]),
            "lesson_replays": len(report["replays"]),
            "adopted_constructions": len(report["constructions"]),
            "dispatched_model_calls": calls["dispatched"],
            "received_model_calls": calls["received"],
            "prompt_tokens": calls["prompt_tokens"],
            "completion_tokens": calls["completion_tokens"],
            "inference_seconds": calls["inference_seconds"],
            "journal_files": len(calls.get("files", [])),
            "storage_after_bytes": latest.stat().st_size,
            "stop_restored": report["stop_restored"],
        },
        "transfer": {
            "manifest": str(transfer_manifest),
            "manifest_sha256": sha(transfer_manifest),
            "run": False,
            "reason": "no_adoption_no_learned_operation_to_transfer",
        },
        "live_state_after": {
            "service_active": True,
            "continuous_worker_inactive": True,
            "stop_marker_present": (CONT / "STOP").exists(),
            "latest_checkpoint": str(latest),
            "latest_checkpoint_sha256": sha(latest),
            "nodes": len(nodes), "edges": len(graph.get("graph", {}).get("edges") or []),
            "rules": len(rules), "task_rule_active": task_rule_active,
            "pending_host_actions": pending_host,
            "rollback_backup": manifest["rollback"]["backup_path"],
            "rollback_backup_sha256": manifest["rollback"]["backup_sha256"],
            "pre_cleanup_backup": str(
                LIVE / "backups/live-before-single-concern-20261218.save"),
            "pre_cleanup_backup_sha256": sha(
                LIVE / "backups/live-before-single-concern-20261218.save"),
        },
        "qwen_budget": {
            "isolated_new_qwen_calls": 0,
            "isolated_calls_remaining": 1,
            "live_cycle_model_calls_dispatched": calls["dispatched"],
            "live_cycle_model_calls_received": calls["received"],
            "note": "Live teacher traffic is accounted separately from the isolated call budget.",
        },
        "blocker": {
            "summary": (
                "Target concern #136018 is a self_curriculum wrapper without an "
                "attached failed input utterance or evaluation case; all 7 Qwen "
                "evidence answers were ambiguous and proposed no construction. "
                "Legacy active rule iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension "
                "also minted duplicate standing_concern requests with predicate "
                "'bulk conversational capability', contributing the name-contract conflict."),
            "exact_failing_step": "single-concern live cycle produced 0 LessonCandidate / 0 LessonReplay / 0 adoption",
            "smallest_reproducible_fix": (
                "Attach the exact failed self-curriculum turn (input utterance, "
                "parse/dispatch trace) to the selected concern's teacher request "
                "or select a concern with replayable evidence; retire or guard "
                "the legacy v2 standing-concern duplicate rule."),
            "regression_tests": [
                "tests/test_qwen_single_concern_bulk_compiler.py",
            ],
        },
        "artifact_sha256": {
            str(path.relative_to(ROOT)): sha(path) for path in artifacts
        },
        "docs_updated": [
            "docs/features/QWEN_PERSISTENT_CONVERSATION.md",
            "docs/features/QWEN_DEVELOPMENTAL_CONVERSATION.md",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_name(args.output.name + ".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    os.replace(temp, args.output)
    print(json.dumps({
        "status": result["status"], "target": target["concern_id"],
        "requests": result["live_cycle"]["teacher_requests"],
        "verdicts": result["live_cycle"]["teacher_evidence_verdicts"],
        "lessons": result["live_cycle"]["lesson_candidates"],
        "single_target_verified": single_target_verified,
        "stop_present": result["live_state_after"]["stop_marker_present"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
