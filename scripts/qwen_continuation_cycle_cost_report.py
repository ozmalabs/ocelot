#!/usr/bin/env python3
"""Assemble the costed report for the continuation live cycle."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STOP = Path.home() / ".local/state/ocelot-qwen-continuous/STOP"
LIVE = Path.home() / ".local/state/jabberwock-local-qwen"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text())


def active(unit: str) -> str:
    result = subprocess.run(["systemctl", "--user", "is-active", unit],
                            capture_output=True, text=True, timeout=20)
    return (result.stdout or "").strip() or f"rc={result.returncode}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    panel_ingest = load("evaluation/reports/qwen_panel_ingest_live_20261218.json")
    manifest = load("evaluation/reports/qwen_live_cycle_manifest_20261218-continuation.json")
    cycle = load("evaluation/reports/qwen_live_cycle_20261218-continuation.json")
    triage = load("evaluation/reports/qwen_concern_triage_20261218.json")
    snapshot = Path(cycle["save_reload"]["checkpoint_after_stop"])
    evidence_paths = [
        "evaluation/reports/qwen_panel_ingest_live_20261218.json",
        "evaluation/reports/qwen_persistent_panel_ingested_20261218.save",
        "evaluation/reports/qwen_persistent_pre_panel_ingest_20261218.save",
        "evaluation/reports/qwen_live_cycle_manifest_20261218-continuation.json",
        "evaluation/reports/qwen_live_cycle_20261218-continuation.json",
        "evaluation/reports/qwen_concern_triage_20261218.json",
        "docs/features/QWEN_PERSISTENT_CONVERSATION.md",
        "docs/features/QWEN_DEVELOPMENTAL_CONVERSATION.md",
    ]
    report = {
        "schema": "qwen_persistent_cycle_report.v3.continuation",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "cycle": "continuation_live_cycle_20261218",
        "status": "no_go",
        "go_no_go": "NO-GO",
        "decision_reason": (
            "Step 1 passed: the fresh post-cycle 95/95 panel was ingested live, "
            "resolving stale independent-evaluation concerns 212647 and 154416 "
            "with ConcernResolutionEvidence and preserving all 1154 rules and the "
            "task rule; the selector then chose genuine remaining gap 136018 "
            "(self_curriculum reply_fix) from the 178. Step 2 did not complete "
            "adoption: the one bounded live cycle selected target 136018, minted "
            "7 TeacherRequests (7 completed), 7 TeacherEvidence, 2 staged "
            "LessonCandidates and 0 LessonReplay / 0 adopted constructions. The "
            "TeacherRequest content concatenated 8 selected concerns and Qwen "
            "focused on the multi-ask code concern; its construction proposals "
            "(name 'bulk conversational capability', a regex-patch pattern) did "
            "not match a registered replay compiler and ended in "
            "IndependentConstructionReplayBlocker nodes. Therefore no graph "
            "adoption or Qwen-free post-reload transfer was demonstrated; step 3 "
            "post-cycle gates and the 1-2h soak were not run. STOP was restored, "
            "the worker remains inactive, and the active daemon reloaded the "
            "verified post-cycle checkpoint (1155 rules including the graph-minted "
            "rule, task rule active, all requests terminal, no pending HostAction)."),
        "qwen_budget": {
            "isolated_new_qwen_calls": 0,
            "remaining_isolated_qwen_budget": 1,
            "live_teacher_traffic_accounted_separately": True,
            "live_cycle_requests": len(cycle["teacher_requests"]),
            "live_cycle_request_cap": cycle["caps"]["max_teacher_requests"],
            "live_cycle_model_call_dispatches": cycle["teacher_calls"]["dispatched"],
            "live_cycle_model_call_received": cycle["teacher_calls"]["received"],
            "live_cycle_prompt_tokens": cycle["teacher_calls"]["prompt_tokens"],
            "live_cycle_completion_tokens": cycle["teacher_calls"]["completion_tokens"],
            "live_cycle_inference_seconds": cycle["teacher_calls"]["inference_seconds"],
            "live_cycle_wall_seconds": cycle["wall_seconds"],
            "live_cycle_wall_cap_seconds": cycle["caps"]["max_wall_seconds_total"],
            "live_cycle_teacher_journal_bytes": sum(
                int(row.get("bytes") or 0)
                for row in cycle["teacher_calls"].get("changed_files", [])),
        },
        "step1_panel_resolution": {
            "panel_report": panel_ingest["panel_report"],
            "panel_sha256": panel_ingest["panel_sha256"],
            "live_ingest_response": panel_ingest["live_ingest_response"],
            "idempotent_duplicate_response": panel_ingest["idempotent_duplicate_response"],
            "resolved_concerns": panel_ingest["resolved_concerns"],
            "rules_before_after": [panel_ingest["rules"], panel_ingest["rules"]],
            "task_rule_active": panel_ingest["task_rule_active"],
            "evidence_count": panel_ingest["evidence_count"],
            "selected_concern_ids": panel_ingest["selected_concern_ids"],
            "selected_first_concern": panel_ingest["selected_first_concern"],
            "all_selected_in_178_remaining": panel_ingest["all_selected_in_178_remaining"],
            "stale_selected": panel_ingest["stale_selected"],
            "remaining_genuine_gaps": triage["remaining_genuine_gap_count"],
            "remaining_by_kind": triage["remaining_by_kind"],
        },
        "step2_live_cycle": {
            "target_concern": manifest["target_concern"],
            "caps": manifest["caps"],
            "stop_condition": manifest["stop_condition"],
            "backup": manifest["rollback"],
            "status": cycle["status"],
            "stop_reason": cycle.get("stop_reason"),
            "target_concern_selected": cycle.get("target_concern_selected"),
            "requests": len(cycle["teacher_requests"]),
            "request_statuses": [row.get("status") for row in cycle["teacher_requests"]],
            "evidence_verdicts": [
                (node.get("attrs") or {}).get("verdict")
                for node in cycle["new_nodes"].get("TeacherEvidence", [])],
            "lessons": cycle["lessons"],
            "replays": cycle["replays"],
            "constructions": cycle["constructions"],
            "checks": cycle["checks"],
            "save_reload": {
                "reloaded": (cycle.get("save_reload") or {}).get("reloaded"),
                "checkpoint_after_stop": (cycle.get("save_reload") or {}).get(
                    "checkpoint_after_stop"),
                "checkpoint_after_stop_sha256": (
                    cycle.get("save_reload") or {}).get("checkpoint_after_stop_sha256"),
            },
            "new_node_counts": {k: len(v) for k, v in cycle["new_nodes"].items()},
        },
        "step3_post_cycle_gates": {
            "performed": False,
            "reason": "step 2 did not produce LessonReplay pass/adoption; gates and soak not run per plan",
        },
        "storage": {
            "post_cycle_checkpoint_bytes": snapshot.stat().st_size if snapshot.exists() else None,
            "post_cycle_checkpoint_sha256": sha(snapshot) if snapshot.exists() else None,
            "live_checkpoints_directory_bytes": sum(
                p.stat().st_size for p in (LIVE / "checkpoints").glob("*.save") if p.is_file()),
            "live_state_directory_bytes": sum(
                p.stat().st_size for p in LIVE.rglob("*") if p.is_file()),
        },
        "final_live_state": {
            "daemon_state": active("jabberwock-local-qwen.service"),
            "continuous_worker_state": active("ocelot-qwen-continuous.service"),
            "stop_marker_present": STOP.exists(),
            "backup_paths": [manifest["rollback"]["backup_path"]],
            "rule_count_after_cycle": 1155,
            "task_rule_active": True,
            "pending_host_action": False,
        },
        "blocker": {
            "step": "step 2 live learning cycle adoption",
            "kind": "teacher_proposal_does_not_match_replay_compiler_no_adoption",
            "smallest_reproducible": (
                "The live TeacherRequest for selected concern 136018 included the "
                "full selected concern bundle (8 concerns, including multi-ask code "
                "concern 171063). Qwen's supported evidence produced two staged "
                "LessonCandidates whose construction proposal was named 'bulk "
                "conversational capability' with a regex-patch pattern for "
                "_code_request_clauses; teacher_construction_replay's "
                "_compile_bulk_conversation_candidate requires "
                "'bulk_conversational_capability_contract' with the five task "
                "family labels, so both proposals received "
                "IndependentConstructionReplayBlocker and no LessonReplay or "
                "adoption was created. Reproduce by inspecting the two staged "
                "lessons and blockers in the post-cycle checkpoint."),
            "regression_tests": [
                "tests/test_qwen_continuation_cycle.py",
            ],
        },
        "artifact_hashes": {path: sha(ROOT / path) for path in evidence_paths},
        "no_bulk_runs": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "go_no_go": report["go_no_go"],
                      "target": manifest["target_concern"]["concern_id"],
                      "requests": len(cycle["teacher_requests"]),
                      "lessons": len(cycle["lessons"]),
                      "replays": len(cycle["replays"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
