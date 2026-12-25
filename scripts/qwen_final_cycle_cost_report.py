#!/usr/bin/env python3
"""Assemble the costed final live-learning/soak cycle report."""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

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
    cycle = load("evaluation/reports/qwen_live_cycle_20261218.json")
    aborted = load("evaluation/reports/qwen_live_cycle_attempt1_aborted_20261218.json")
    triage = load("evaluation/reports/qwen_concern_triage_20261218.json")
    panel = load("evaluation/reports/qwen_persistent_post_cycle_panel_20261218.json")
    regression = load("evaluation/reports/qwen_persistent_post_cycle_regression_20261218.json")
    baseline = load("evaluation/reports/qwen_persistent_conversation_eval_20261218-post-cycle.json")
    orchard = load("evaluation/reports/qwen_persistent_orchard_paraphrase_20261218-post-cycle.json")
    generalization = load("evaluation/reports/qwen_persistent_paraphrase_generalization_20261218-post-cycle.json")
    dialogue = load("evaluation/reports/qwen_persistent_live_dialogue_cycle_20261218-post-cycle.json")
    breadth = load("evaluation/reports/qwen_conversation_task_families_v2_eval_20261218.json")
    evidence_paths = [
        "evaluation/reports/qwen_concern_triage_20261218.json",
        "evaluation/reports/qwen_persistent_concerns_triaged_20261218.save",
        "evaluation/reports/qwen_live_cycle_manifest_20261218.json",
        "evaluation/reports/qwen_live_cycle_manifest_20261218-attempt2.json",
        "evaluation/reports/qwen_live_cycle_attempt1_aborted_20261218.json",
        "evaluation/reports/qwen_live_cycle_20261218.json",
        "evaluation/reports/qwen_persistent_post_cycle_reloaded_20261218.save",
        "evaluation/reports/qwen_persistent_post_cycle_panel_20261218.json",
        "evaluation/reports/qwen_persistent_post_cycle_regression_20261218.json",
        "evaluation/reports/qwen_persistent_conversation_eval_20261218-post-cycle.json",
        "evaluation/reports/qwen_persistent_orchard_paraphrase_20261218-post-cycle.json",
        "evaluation/reports/qwen_persistent_paraphrase_generalization_20261218-post-cycle.json",
        "evaluation/reports/qwen_persistent_live_dialogue_cycle_20261218-post-cycle.json",
        "evaluation/reports/qwen_conversation_task_families_v2_eval_20261218.json",
    ]
    report = {
        "schema": "qwen_persistent_cycle_report.v2.final_live_soak",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "cycle": "final_live_learning_and_soak_20261218",
        "status": "no_go",
        "go_no_go": "NO-GO",
        "decision_reason": (
            "Live learning cycle was an honest null: graph-owned curriculum "
            "selection opened stale independent-evaluation concern 212647 "
            "(conversation preference update), dispatched 3 TeacherRequests "
            "(213990/214020 completed, 214037 unavailable), and Qwen returned "
            "ambiguous/ambiguous/unavailable evidence; no LessonCandidate or "
            "LessonReplay was created, so no graph adoption or Qwen-free "
            "post-reload transfer could be demonstrated. Fix the stale open "
            "independent concern/selection evidence, then rerun one bounded live "
            "cycle. STOP was restored and the verified 1154-rule live checkpoint "
            "was kept on the active daemon. The 1-2 h soak was not run because "
            "step 3 did not pass."),
        "qwen_budget": {
            "isolated_new_qwen_calls": 0,
            "remaining_isolated_qwen_budget": 1,
            "prior_isolated_budget": "29/30 used before this goal; 1 unused",
            "live_teacher_traffic_accounted_separately": True,
            "live_cycle_requests": len(cycle["teacher_requests"]),
            "live_cycle_request_cap": cycle["caps"]["max_teacher_requests"],
            "live_cycle_model_call_dispatches": cycle["teacher_calls"]["dispatched"],
            "live_cycle_model_call_received": cycle["teacher_calls"]["received"],
            "live_cycle_prompt_tokens": cycle["teacher_calls"]["prompt_tokens"],
            "live_cycle_completion_tokens": cycle["teacher_calls"]["completion_tokens"],
            "live_cycle_inference_seconds": cycle["teacher_calls"]["inference_seconds"],
            "live_cycle_wall_seconds_observed": cycle["wall_seconds_observed"],
            "live_cycle_wall_cap_seconds": cycle["caps"].get("max_wall_seconds_total", cycle["caps"].get("max_wall_seconds")),
            "attempt1_aborted": {
                "reason": aborted["reason"],
                "elapsed_seconds_reported_by_job": aborted["elapsed_seconds_reported_by_job"],
                "requests": len(aborted["requests"]),
            },
        },
        "triage": {
            "open_reply_fix_unhandled_before": triage["open_reply_fix_unhandled_before"],
            "demonstrated_resolved": triage["demonstrated_resolved_count"],
            "remaining_genuine_gaps": triage["remaining_genuine_gap_count"],
            "remaining_by_kind": triage["remaining_by_kind"],
            "evidence_type": "ConcernResolutionEvidence",
            "raw_records_preserved": triage["raw_concern_nodes_preserved"],
            "rules_before_after": [triage["rules_before"], triage["rules_after"]],
            "task_rule_preserved": triage["task_rule_present_after"],
        },
        "driver_rebinding": {
            "stale_learner_graph": cycle["driver"]["stale_learner_graph"],
            "stale_learner_graph_sha256": cycle["driver"]["stale_learner_graph_sha256"],
            "live_target_checkpoint": cycle["driver"]["live_target_checkpoint"],
            "live_target_checkpoint_sha256": cycle["driver"]["live_target_checkpoint_sha256"],
            "uses_stale_learner_graph": False,
            "driver_kind": cycle["driver"]["kind"],
            "backup": cycle["storage"]["pre_cycle_backup"],
            "continuation_backup": cycle["storage"]["continuation_backup"],
            "stop_restored": cycle["checks"]["stop_restored"],
            "continuous_worker_state": cycle["live_after_cycle"]["continuous_worker_state"],
            "live_daemon_state": cycle["live_after_cycle"]["service_state"],
            "live_rule_count": cycle["live_after_cycle"]["graph"]["rule_count"],
            "live_node_count": cycle["live_after_cycle"]["graph"]["node_count"],
            "task_rule_active": cycle["live_after_cycle"]["task_rule"],
        },
        "live_cycle": {
            "status": cycle["status"],
            "honest_null": cycle["honest_null"],
            "verdict": cycle["verdict"],
            "teacher_requests": cycle["teacher_requests"],
            "teacher_evidence": cycle["teacher_evidence"],
            "teacher_proposals": cycle["teacher_proposals"],
            "lessons": len(cycle["lessons"]),
            "replays": len(cycle["replays"]),
            "constructions": len(cycle["constructions"]),
            "checks": cycle["checks"],
            "save_reload": cycle["save_reload"],
        },
        "post_cycle_gates": {
            "frozen_panel": {
                "summary": panel["summary"],
                "evaluator_revision": panel["evaluator_revision"],
                "checkpoint_sha256": panel["checkpoint_sha256"],
                "elapsed_seconds": panel["elapsed_seconds"],
                "regression_passed": regression["passed"],
                "regression_targets": regression["targets"],
                "row_regressions": len(regression["regressions"]),
                "dimension_regressions": regression.get("dimension_regressions", []),
            },
            "baseline": baseline["scores"],
            "orchard": {
                "observed": orchard.get("observed_scores"),
                "fresh": orchard.get("fresh_scores"),
                "wall_seconds": orchard.get("wall_seconds"),
            },
            "generalization": generalization.get("scores"),
            "dialogue": {
                "retained_fact_retrieval": dialogue.get("retained_fact_retrieval"),
                "learned_operation_transfer": dialogue.get("learned_operation_transfer"),
                "withdrawn_control": dialogue.get("withdrawn_control"),
                "wall_seconds": dialogue.get("wall_seconds"),
            },
            "fresh_v2_breadth": {
                "passed": breadth["passed"],
                "checks": breadth["checks"],
                "arms": {arm: {"passed": row["passed"], "total": row["total"],
                               "negative_passed": row.get("negative_passed"),
                               "negative_total": row.get("negative_total"),
                               "withdrawn_control_passed": row.get("withdrawn_control_passed")}
                         for arm, row in breadth["arms"].items()},
                "elapsed_seconds": breadth["elapsed_seconds"],
                "checkpoint_sha256": breadth["checkpoint_sha256"],
            },
            "soak": {
                "performed": False,
                "reason": "not run: step 3 live cycle did not produce an adoptable lesson",
            },
        },
        "storage": {
            "live_checkpoint_bytes": cycle["storage"]["post_cycle_reloaded_checkpoint"]["bytes"],
            "post_cycle_reloaded_sha256": cycle["storage"]["post_cycle_reloaded_checkpoint"]["sha256"],
            "checkpoints_directory_bytes": cycle["storage"]["live_checkpoints_directory_bytes"],
            "teacher_call_journal_bytes": cycle["storage"]["teacher_call_journal_bytes"],
            "live_state_directory_bytes": sum(
                p.stat().st_size for p in LIVE.rglob("*") if p.is_file()),
        },
        "final_live_state": {
            "daemon_state": active("jabberwock-local-qwen.service"),
            "continuous_worker_state": active("ocelot-qwen-continuous.service"),
            "stop_marker_present": STOP.exists(),
            "backup_paths": [
                cycle["storage"]["pre_cycle_backup"]["path"],
                cycle["storage"]["continuation_backup"]["path"],
            ],
        },
        "blocker": {
            "step": "step 3 live learning cycle",
            "kind": "honest_null_no_adoptable_lesson_stale_open_concern",
            "smallest_reproducible": (
                "select_curriculum_concerns on the post-cycle live checkpoint "
                "still selects stale independent_evaluation concern 212647 "
                "(then 154416) because the 95/95 panel is not ingested to resolve "
                "independent_evaluation concerns; Qwen evidence for the selected "
                "concern is ambiguous (old audit appears correct), so no "
                "LessonCandidate/LessonReplay/adoption is minted."),
            "regression_tests": [
                "tests/test_qwen_final_triage_cycle.py::test_live_cycle_blocker_is_stale_open_independent_concern",
                "tests/test_qwen_final_triage_cycle.py::test_live_cycle_report_records_honest_null_and_restores_stop",
                "tests/test_qwen_final_triage_cycle.py::test_bounded_live_cycle_manifest_freezes_target_caps_and_stale_state",
            ],
        },
        "artifact_hashes": {path: sha(ROOT / path) for path in evidence_paths},
        "no_bulk_runs": True,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": report["status"], "go_no_go": report["go_no_go"],
                      "panel": panel["summary"], "v2_breadth": breadth["passed"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
