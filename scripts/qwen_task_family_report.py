#!/usr/bin/env python3
"""Aggregate task-family improvement evidence, controls, targets, and costs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "evaluation/reports"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _panel_gate(summary: dict) -> dict:
    checks = {
        "passed_ge_70": summary.get("passed", 0) >= 70,
        "complete_turns_ge_12": summary.get("bulk_turns_passed", 0) >= 12,
        "sub_asks_ge_34": summary.get("bulk_subtasks_passed", 0) >= 34,
        "mixed_ge_2": summary.get("mixed_conversations_passed", 0) >= 2,
        "no_response_zero": summary.get("no_response_cases", 0) == 0,
    }
    return {"checks": checks, "passed": all(checks.values())}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=(
        R / "qwen_task_family_improvement_final_20261217.json"))
    args = parser.parse_args()
    taxonomy = _read(R / "qwen_panel_failure_taxonomy_20261217.json")
    gate_panel = _read(R / "qwen_persistent_profile_gate_hygiene_panel_20261217.json")
    gate_reg = _read(R / "qwen_persistent_profile_gate_hygiene_regression_20261217.json")
    fresh = _read(R / "qwen_conversation_task_families_eval_20261217.json")
    audit = _read(R / "qwen_self_improvement_audit_20261217.json")
    panel_path = R / "qwen_persistent_profile_task_families_panel_20261217.json"
    reg_path = R / "qwen_persistent_profile_task_families_regression_20261217.json"
    panel = _read(panel_path)
    regression = _read(reg_path)
    remeasure = {}
    for name, path, extractor in [
        ("baseline", R / "qwen_persistent_conversation_eval_20261217-post-task-families.json",
         lambda d: {"scores": d.get("scores")}),
        ("orchard", R / "qwen_persistent_orchard_paraphrase_20261217-post-task-families.json",
         lambda d: {"observed": d.get("observed_scores"), "fresh": d.get("fresh_scores"),
                    "qwen_calls": d.get("qwen_calls_during_eval")}),
        ("generalization", R / "qwen_persistent_paraphrase_generalization_20261217-post-task-families.json",
         lambda d: {"scores": d.get("scores"), "qwen_calls": d.get("qwen_calls")}),
        ("dialogue", R / "qwen_persistent_live_dialogue_cycle_20261217-post-task-families.json",
         lambda d: {"retrieval": d.get("retained_fact_retrieval"),
                    "transfer": d.get("learned_operation_transfer"),
                    "withdrawn": d.get("withdrawn_control"), "qwen_calls": d.get("qwen_calls")}),
    ]:
        if path.exists():
            remeasure[name] = extractor(_read(path))
    checks = {
        "baseline_taxonomy_frozen": taxonomy["results"] == {
            "total": 95, "passed": 50, "failed": 45,
            "evaluator_false_negatives": 7, "capability_gaps": 38},
        "gate_hygiene_diagnostic_57_and_zero_capability_credit": (
            gate_panel["summary"]["passed"] == 57
            and taxonomy["diagnostic_gate_fix_ceiling_not_capability_credit"]["capability_credit"] == 0),
        "gate_hygiene_zero_baseline_regressions": (
            gate_reg["targets"]["zero_baseline_regressions"] is True
            and not gate_reg["regressions"]
            and not gate_reg.get("dimension_regressions")),
        "fresh_task_families_and_controls": fresh["passed"] is True,
        "self_improvement_audit_clean": (
            audit["adopted_lessons"]["all_have_passed_lesson_replay_and_adopted_artifact"]
            and not audit["adopted_lessons"]["violations"]
            and audit["teacher_constraints"]["new_qwen_calls"] == 0),
        "live_panel_targets": _panel_gate(panel["summary"])["passed"]
        and regression["passed"] is True and not regression["regressions"],
        "old_report_retained": (
            R / "qwen_persistent_profile_migration_post_panel_20261217.json").exists(),
        "no_new_qwen_calls": fresh["qwen_calls"] == 0,
    }
    if remeasure:
        checks["baseline_5_5_controls"] = (
            remeasure.get("baseline", {}).get("scores") == {
                "development:trained": {"passed": 5, "total": 5},
                "development:no_teaching": {"passed": 5, "total": 5},
                "heldout:trained": {"passed": 5, "total": 5},
                "heldout:no_teaching": {"passed": 5, "total": 5}})
        checks["orchard_8_8_fresh_7_7"] = (
            remeasure.get("orchard", {}).get("observed") ==
            {k: {"passed": 1, "total": 1} for k in (
                "trained", "no_teaching", "withdrawn", "restored",
                "transcript_only", "withdrawn_possessive",
                "withdrawn_pronoun", "withdrawn_quoted_repair")}
            and remeasure.get("orchard", {}).get("fresh") ==
            {k: {"passed": 7, "total": 7} for k in (
                "trained", "no_teaching", "withdrawn", "restored",
                "transcript_only")})
        checks["generalization_9_9_six_arms"] = (
            remeasure.get("generalization", {}).get("scores") ==
            {k: {"passed": 9, "total": 9} for k in (
                "trained", "restored", "no_teaching",
                "consolidation_disabled", "withdrawn", "transcript_only")})
        checks["dialogue_7_7_6_6_control"] = (
            remeasure.get("dialogue", {}).get("retrieval") ==
            {"passed": 7, "total": 7}
            and remeasure.get("dialogue", {}).get("transfer") ==
            {"passed": 6, "total": 6}
            and remeasure.get("dialogue", {}).get("withdrawn", {}).get("passed") is True)
    artifacts = {name: sha(path) for name, path in {
        "taxonomy": R / "qwen_panel_failure_taxonomy_20261217.json",
        "gate_panel": R / "qwen_persistent_profile_gate_hygiene_panel_20261217.json",
        "gate_regression": R / "qwen_persistent_profile_gate_hygiene_regression_20261217.json",
        "fresh_eval": R / "qwen_conversation_task_families_eval_20261217.json",
        "self_improvement_audit": R / "qwen_self_improvement_audit_20261217.json",
        "new_panel": panel_path,
        "new_regression": reg_path,
        "candidate_checkpoint": R / "qwen_persistent_profile_task_families_candidate_20261217.save",
    }.items() if path.exists()}
    result = {
        "schema": "qwen_task_family_improvement_final.v1",
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "failed_checks": [k for k, v in checks.items() if not v],
        "summary": {
            "baseline": {"passed": 50, "total": 95},
            "gate_hygiene_diagnostic": gate_panel["summary"],
            "task_families": panel["summary"],
            "new_evaluator_revision": panel["evaluator_revision"],
            "fresh_cases": {arm: {
                "passed": fresh["arms"][arm]["passed"],
                "total": fresh["arms"][arm]["total"],
                **({"withdrawn_control_passed":
                    fresh["arms"][arm].get("withdrawn_control_passed")}
                   if arm == "withdrawn" else {})}
                for arm in fresh["arms"]},
            "self_improvement": {
                "experiment_outcomes": audit["experiments"]["outcomes"],
                "adopted_lessons": audit["adopted_lessons"]["total_considered"],
                "adopted_lessons_violations": len(audit["adopted_lessons"]["violations"]),
                "teacher_requests": audit["teacher_requests"],
            },
            "remeasure": remeasure,
        },
        "artifact_hashes": artifacts,
        "cost": {
            "new_qwen_calls": 0,
            "remaining_isolated_qwen_call": 1,
            "live_teacher_traffic_gated_by_STOP": True,
            "no_bulk_runs": True,
            "isolated_panel_and_fresh_eval_only": True,
        },
    }
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"status": result["status"], "failed_checks": result["failed_checks"]},
                     ensure_ascii=False))
    return 0 if checks and all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
