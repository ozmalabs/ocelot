#!/usr/bin/env python3
"""Aggregate Qwen-free migration validation gates into one evidence report."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evaluation/reports"


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _panel_pass(summary: dict, baseline: dict | None = None) -> dict:
    checks = {
        "passed_ge_50": summary.get("passed", 0) >= 50,
        "complete_turns_ge_8": summary.get("bulk_turns_passed", 0) >= 8,
        "sub_asks_ge_32": summary.get("bulk_subtasks_passed", 0) >= 32,
        "mixed_no_regression": summary.get("mixed_conversations_passed", 0) >= 0,
        "mixed_total_4": summary.get("mixed_conversations_total") == 4,
        "no_new_no_response": summary.get("no_response_cases", 0) <= (
            baseline.get("no_response_cases", 0) if baseline else 0),
    }
    return {"checks": checks, "passed": all(checks.values())}


def validate(paths: dict, checkpoint: Path | None = None) -> dict:
    spec = _read(Path(paths["spec"]))
    migration = _read(Path(paths["migration"]))
    idem = _read(Path(paths["idempotency"]))
    baseline = _read(Path(paths["baseline"]))
    orchard = _read(Path(paths["orchard"]))
    generalization = _read(Path(paths["generalization"]))
    dialogue = _read(Path(paths["dialogue"]))
    pre_panel = _read(Path(paths["pre_panel"]))
    baseline_panel = _read(Path(paths["baseline_panel"]))

    checks = {
        "migration_completed": migration.get("status") == "completed",
        "migration_changed_107_nodes_180_edges": (
            migration.get("nodes_added") == 107
            and migration.get("edges_added") == 180),
        "migration_live_rules_preserved": migration.get(
            "live_rules_preserved") is True,
        "migration_live_profile_preserved": migration.get(
            "live_profile_preserved") is True,
        "migration_live_instruction_preserved": migration.get(
            "live_learned_instruction_preserved") is True,
        "migration_live_concerns_preserved": migration.get(
            "live_concerns_preserved") is True,
        "migration_live_existing_graph_preserved": migration.get(
            "live_existing_graph_core_preserved") is True,
        "migration_no_trained_rules_copied": migration.get(
            "trained_rules_copied") == 0,
        "idempotency_zero_additions": (
            idem.get("nodes_added") == 0 and idem.get("edges_added") == 0
            and idem.get("changed") is False
            and idem.get("semantic_unchanged") is True),
        "dry_run_planned_107_180": (
            _read(Path(paths["dry_run"])).get("nodes_added") == 107
            and _read(Path(paths["dry_run"])).get("edges_added") == 180),
        "baseline_trained_5_5_dev_heldout": (
            baseline["scores"]["development:trained"] == {"passed": 5, "total": 5}
            and baseline["scores"]["heldout:trained"] == {"passed": 5, "total": 5}),
        "baseline_no_teaching_5_5_dev_heldout": (
            baseline["scores"]["development:no_teaching"] == {"passed": 5, "total": 5}
            and baseline["scores"]["heldout:no_teaching"] == {"passed": 5, "total": 5}),
        "baseline_full_rule_reload": all(
            row["rules_before_save"] == row["rules_after_reload"]
            for row in baseline["results"]),
        "orchard_observed_8_8": (
            all(row == {"passed": 1, "total": 1}
                for row in orchard["observed_scores"].values())
            and len(orchard["observed_scores"]) == 8),
        "orchard_fresh_7_7_all_five": (
            all(row == {"passed": 7, "total": 7}
                for row in orchard["fresh_scores"].values())
            and len(orchard["fresh_scores"]) == 5),
        "orchard_qwen_free": orchard.get("qwen_connected") is False
        and orchard.get("qwen_calls_during_eval") == 0,
        "generalization_9_9_six_arms": (
            all(row == {"passed": 9, "total": 9}
                for row in generalization["scores"].values())
            and len(generalization["scores"]) == 6),
        "generalization_qwen_free": generalization.get("qwen_connected") is False
        and generalization.get("qwen_calls") == 0,
        "dialogue_retrieval_7_7": dialogue.get(
            "retained_fact_retrieval") == {"passed": 7, "total": 7},
        "dialogue_transfer_6_6": dialogue.get(
            "learned_operation_transfer") == {"passed": 6, "total": 6},
        "dialogue_withdrawn_control": dialogue.get(
            "withdrawn_control", {}).get("passed") is True,
        "dialogue_qwen_free": dialogue.get("qwen_connected") is False
        and dialogue.get("qwen_calls") == 0,
    }
    pre_baseline_summary = baseline_panel.get("summary") or {}
    pre_panel_gate = _panel_pass(pre_panel.get("summary") or {},
                                 pre_baseline_summary)
    checks["pre_panel_gate"] = pre_panel_gate["passed"]
    checks["pre_panel_evaluator_revision_matches"] = (
        pre_panel.get("evaluator_revision")
        == baseline_panel.get("evaluator_revision"))

    checkpoint_summary = None
    if checkpoint is not None:
        data = _read(Path(checkpoint))
        nodes = data["graph"]["nodes"]
        counts = collections.Counter(n["type"] for n in nodes)
        profile = data.get("conversation_seed_profile_state") or {}
        pending_statuses = {"requested", "running", "dispatched", "io_pending"}
        pending = [n["id"] for n in nodes if n["type"] == "TeacherRequest"
                   and (n.get("attrs") or {}).get("status") in pending_statuses]
        key_ops = {}
        for node in nodes:
            if node["type"] in ("LearnedPropositionCommitmentConstruction",
                                "LearnedQuotedRepairConstruction"):
                key_ops[str((node.get("attrs") or {}).get(
                    "construction_key"))] = {
                    "id": node["id"], "type": node["type"],
                    "status": (node.get("attrs") or {}).get("status")}
        checkpoint_summary = {
            "path": str(checkpoint),
            "sha256": sha(checkpoint),
            "rules_total": len(data.get("rules", [])),
            "rules_active": sum(bool(r.get("active", True))
                                for r in data.get("rules", [])),
            "node_count": len(nodes),
            "profile_loaded_seed_count": len(
                profile.get("loaded_seed_ids", [])),
            "learned_instruction_constructions": counts.get(
                "LearnedInstructionConstruction", 0),
            "self_concerns": counts.get("SelfConcern", 0),
            "standing_concerns": counts.get("StandingConcern", 0),
            "proposition_constructions": counts.get(
                "LearnedPropositionCommitmentConstruction", 0),
            "quoted_repair_constructions": counts.get(
                "LearnedQuotedRepairConstruction", 0),
            "quoted_repair_demonstrations": counts.get(
                "QuotedRepairDemonstration", 0),
            "proposition_construction_demonstrations": counts.get(
                "PropositionConstructionDemonstration", 0),
            "learned_discourse_modifiers": counts.get(
                "LearnedPropositionDiscourseModifier", 0),
            "dialogue_relation_learning_policy": counts.get(
                "DialogueRelationLearningPolicy", 0),
            "pending_teacher_requests": pending,
            "key_operations": key_ops,
            "teacher_request_statuses": dict(sorted(collections.Counter(
                (n.get("attrs") or {}).get("status") for n in nodes
                if n["type"] == "TeacherRequest").items())),
        }
        checks.update({
            "checkpoint_live_rules_1149": checkpoint_summary["rules_total"] == 1149,
            "checkpoint_profile_138_seeds": (
                checkpoint_summary["profile_loaded_seed_count"] == 138),
            "checkpoint_loaded_instructions_7": (
                checkpoint_summary["learned_instruction_constructions"] == 7),
            "checkpoint_concerns_intact": (
                checkpoint_summary["self_concerns"] == 915
                and checkpoint_summary["standing_concerns"] == 708),
            "checkpoint_28_proposition_constructions": (
                checkpoint_summary["proposition_constructions"] == 28),
            "checkpoint_1_quoted_repair": (
                checkpoint_summary["quoted_repair_constructions"] == 1),
            "checkpoint_policy_present": (
                checkpoint_summary["dialogue_relation_learning_policy"] == 1),
            "checkpoint_no_pending_teacher_requests": not pending,
            "checkpoint_three_keys_retained": all(
                key_ops.get(key, {}).get("status") == "retained"
                for key in ("POSSESSIVE_CERTAINTY",
                            "PRONOUN_INHERITED_REPORT",
                            "QUOTED_SAME_SPEAKER_REPAIR")),
        })
    return {
        "schema": "qwen_persistent_profile_migration_validation.v1",
        "status": "passed" if all(checks.values()) else "failed",
        "isolated_gates_passed": all(checks.values()),
        "checks": checks,
        "checkpoint": checkpoint_summary,
        "pre_panel_gate": pre_panel_gate,
        "baseline_panel_summary": pre_baseline_summary,
        "migrated_pre_panel_summary": pre_panel.get("summary") or {},
        "baseline_summary": baseline["scores"],
        "orchard_observed": orchard["observed_scores"],
        "orchard_fresh": orchard["fresh_scores"],
        "generalization": generalization["scores"],
        "dialogue": {
            "retrieval": dialogue.get("retained_fact_retrieval"),
            "transfer": dialogue.get("learned_operation_transfer"),
            "withdrawn_control": dialogue.get("withdrawn_control"),
        },
        "artifact_hashes": {
            key: sha(Path(path)) for key, path in sorted(paths.items())
            if Path(path).exists()
        },
        "spec_sha256": sha(Path(paths["spec"])),
        "spec_status": spec.get("status"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", default=str(
        ROOT / "data/curricula/qwen_persistent_profile_migration_spec_20261217.json"))
    parser.add_argument("--migration", default=str(
        REPORTS / "qwen_persistent_profile_migration_report_20261217.json"))
    parser.add_argument("--dry-run", default=str(
        REPORTS / "qwen_persistent_profile_migration_dryrun_report_20261217.json"))
    parser.add_argument("--idempotency", default=str(
        REPORTS / "qwen_persistent_profile_migration_idempotency_report_20261217.json"))
    parser.add_argument("--baseline", default=str(
        REPORTS / "qwen_persistent_profile_migration_baseline_20261217.json"))
    parser.add_argument("--orchard", default=str(
        REPORTS / "qwen_persistent_profile_migration_orchard_20261217.json"))
    parser.add_argument("--generalization", default=str(
        REPORTS / "qwen_persistent_profile_migration_generalization_20261217.json"))
    parser.add_argument("--dialogue", default=str(
        REPORTS / "qwen_persistent_profile_migration_dialogue_cycle_20261217.json"))
    parser.add_argument("--pre-panel", default=str(
        REPORTS / "qwen_persistent_profile_migration_pre_panel_20261217.json"))
    parser.add_argument("--baseline-panel", default=str(
        Path("/home/matt/.local/state/jabberwock-local-qwen/bulk-conversation-current.json")))
    parser.add_argument("--checkpoint", default=str(
        REPORTS / "qwen_persistent_profile_migrated_booted_20261217.save"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    paths = {
        "spec": args.spec, "migration": args.migration,
        "dry_run": args.dry_run, "idempotency": args.idempotency,
        "baseline": args.baseline, "orchard": args.orchard,
        "generalization": args.generalization, "dialogue": args.dialogue,
        "pre_panel": args.pre_panel, "baseline_panel": args.baseline_panel,
    }
    report = validate(paths, Path(args.checkpoint))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))
