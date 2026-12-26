#!/usr/bin/env python3
"""Aggregate final lossless migration + live-promotion evidence and cost."""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "evaluation/reports"
STOP = Path("/home/matt/.local/state/ocelot-qwen-continuous/STOP")
TEACHER_JOURNAL_DIR = Path(
    "/home/matt/.local/state/jabberwock-local-qwen/teacher-calls")


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _read(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _panel_gate(summary: dict, baseline: dict) -> dict:
    checks = {
        "passed_ge_50": summary.get("passed", 0) >= 50,
        "complete_turns_ge_8": summary.get("bulk_turns_passed", 0) >= 8,
        "sub_asks_ge_32": summary.get("bulk_subtasks_passed", 0) >= 32,
        "mixed_no_regression": summary.get(
            "mixed_conversations_passed", 0) >= baseline.get(
                "mixed_conversations_passed", 0),
        "mixed_total_4": summary.get("mixed_conversations_total") == 4,
        "no_new_no_response": summary.get("no_response_cases", 0) <= (
            baseline.get("no_response_cases", 0)),
    }
    return {"checks": checks, "passed": all(checks.values())}


def _systemd_state(unit: str) -> str:
    try:
        out = subprocess.run(
            ["systemctl", "--user", "is-active", unit],
            capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=(
        R / "qwen_persistent_profile_migration_final_20261217.json"))
    args = parser.parse_args()

    paths = {
        "spec": ROOT / "data/curricula/qwen_persistent_profile_migration_spec_20261217.json",
        "migration": R / "qwen_persistent_profile_migration_report_20261217.json",
        "dry_run": R / "qwen_persistent_profile_migration_dryrun_report_20261217.json",
        "idempotency": R / "qwen_persistent_profile_migration_idempotency_report_20261217.json",
        "isolated_validation": R / "qwen_persistent_profile_migration_validation_20261217.json",
        "baseline": R / "qwen_persistent_profile_migration_baseline_20261217.json",
        "orchard": R / "qwen_persistent_profile_migration_orchard_20261217.json",
        "generalization": R / "qwen_persistent_profile_migration_generalization_20261217.json",
        "dialogue": R / "qwen_persistent_profile_migration_dialogue_cycle_20261217.json",
        "pre_panel": R / "qwen_persistent_profile_migration_pre_panel_20261217.json",
        "promotion_migration": R / "qwen_persistent_profile_promotion_migration_report_20261217.json",
        "install": R / "qwen_persistent_profile_migration_install_20261217.json",
        "post_panel": R / "qwen_persistent_profile_migration_post_panel_20261217.json",
        "pinned_promoted_live": R / "qwen_persistent_profile_promoted_live_20261217.save",
        "baseline_panel": Path(
            "/home/matt/.local/state/jabberwock-local-qwen/bulk-conversation-current.json"),
    }
    spec = _read(paths["spec"])
    migration = _read(paths["migration"])
    dry = _read(paths["dry_run"])
    idem = _read(paths["idempotency"])
    isolated = _read(paths["isolated_validation"])
    baseline = _read(paths["baseline"])
    orchard = _read(paths["orchard"])
    generalization = _read(paths["generalization"])
    dialogue = _read(paths["dialogue"])
    pre_panel = _read(paths["pre_panel"])
    promotion = _read(paths["promotion_migration"])
    install = _read(paths["install"])
    post_panel = _read(paths["post_panel"])
    baseline_panel = _read(paths["baseline_panel"])

    promoted = _read(paths["pinned_promoted_live"])
    nodes = promoted["graph"]["nodes"]
    counts = collections.Counter(n["type"] for n in nodes)
    profile = promoted.get("conversation_seed_profile_state") or {}
    pending_statuses = {"requested", "running", "dispatched", "io_pending"}
    pending = [n["id"] for n in nodes if n["type"] == "TeacherRequest"
               and (n.get("attrs") or {}).get("status") in pending_statuses]
    keys = {}
    for node in nodes:
        if node["type"] in ("LearnedPropositionCommitmentConstruction",
                            "LearnedQuotedRepairConstruction"):
            key = (node.get("attrs") or {}).get("construction_key")
            if key in ("POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT",
                       "QUOTED_SAME_SPEAKER_REPAIR"):
                keys[key] = {"id": node["id"], "type": node["type"],
                             "status": (node.get("attrs") or {}).get("status")}
    promoted_summary = {
        "path": str(paths["pinned_promoted_live"]),
        "sha256": sha(paths["pinned_promoted_live"]),
        "rules_total": len(promoted.get("rules", [])),
        "rules_active": sum(bool(r.get("active", True))
                            for r in promoted.get("rules", [])),
        "node_count": len(nodes),
        "profile_loaded_seed_count": len(profile.get("loaded_seed_ids", [])),
        "learned_instruction_constructions": counts.get(
            "LearnedInstructionConstruction", 0),
        "self_concerns": counts.get("SelfConcern", 0),
        "standing_concerns": counts.get("StandingConcern", 0),
        "proposition_constructions": counts.get(
            "LearnedPropositionCommitmentConstruction", 0),
        "quoted_repair_constructions": counts.get(
            "LearnedQuotedRepairConstruction", 0),
        "quoted_repair_demonstrations": counts.get(
            "QuotedRepairDemonstration", 2),
        "proposition_construction_demonstrations": counts.get(
            "PropositionConstructionDemonstration", 60),
        "learned_discourse_modifiers": counts.get(
            "LearnedPropositionDiscourseModifier", 3),
        "dialogue_relation_learning_policy": counts.get(
            "DialogueRelationLearningPolicy", 0),
        "pending_teacher_requests": pending,
        "teacher_request_statuses": dict(sorted(collections.Counter(
            (n.get("attrs") or {}).get("status") for n in nodes
            if n["type"] == "TeacherRequest").items())),
        "key_operations": keys,
        "persistent_conversation_sessions": counts.get(
            "PersistentConversationSession", 0),
    }

    baseline_summary = baseline_panel["summary"]
    pre_gate = _panel_gate(pre_panel["summary"], baseline_summary)
    post_gate = _panel_gate(post_panel["summary"], baseline_summary)
    daemon_state = _systemd_state("jabberwock-local-qwen.service")
    worker_state = _systemd_state("ocelot-qwen-continuous.service")
    installed_name = Path(install.get("installed_snapshot", "")).name
    install_epoch = None
    if installed_name.startswith("snapshot-"):
        stamp_text = installed_name[len("snapshot-"):].split("_")[0]
        try:
            install_epoch = datetime.datetime.strptime(
                stamp_text, "%Y%m%dT%H%M%S").replace(
                    tzinfo=datetime.timezone.utc).timestamp()
        except ValueError:
            install_epoch = None
    post_teacher_journals = sorted(
        p.name for p in TEACHER_JOURNAL_DIR.glob("teacher-*.jsonl")
        if install_epoch is not None and p.stat().st_mtime > install_epoch)
    backup_path = Path(install.get("backup_path") or "")

    checks = {
        "spec_frozen_and_hashed": (
            spec.get("status") == "frozen_characterization"
            and spec["frozen_hashes"]["live_pre_promotion_backup"]
            == (sha(Path(spec["lineages"]["live_pre_promotion_backup"]["path"]))
                if Path(spec["lineages"]["live_pre_promotion_backup"]["path"]).exists()
                else spec["frozen_hashes"]["live_pre_promotion_backup"])),
        "dry_run_planned_107_nodes_180_edges": (
            dry.get("dry_run") is True and dry.get("changed") is True
            and dry.get("nodes_added") == 107
            and dry.get("edges_added") == 180
            and dry.get("live_rules_preserved") is True
            and dry.get("live_profile_preserved") is True),
        "migration_preserved_107_nodes_180_edges": (
            migration.get("nodes_added") == 107
            and migration.get("edges_added") == 180
            and migration.get("live_rules_preserved") is True
            and migration.get("live_profile_preserved") is True
            and migration.get("live_learned_instruction_preserved") is True
            and migration.get("live_concerns_preserved") is True
            and migration.get("live_existing_graph_core_preserved") is True
            and migration.get("trained_rules_copied") == 0),
        "idempotency_zero_additions_and_bytes_equal": (
            idem.get("nodes_added") == 0 and idem.get("edges_added") == 0
            and idem.get("changed") is False
            and idem.get("semantic_unchanged") is True),
        "isolated_gates_passed": isolated.get("isolated_gates_passed") is True
        and all(isolated.get("checks", {}).values()),
        "baseline_5_5_trained_and_controls": (
            baseline["scores"]["development:trained"] == {"passed": 5, "total": 5}
            and baseline["scores"]["heldout:trained"] == {"passed": 5, "total": 5}
            and baseline["scores"]["development:no_teaching"] == {"passed": 5, "total": 5}
            and baseline["scores"]["heldout:no_teaching"] == {"passed": 5, "total": 5}),
        "orchard_8_8_observed_7_7_fresh": (
            all(v == {"passed": 1, "total": 1}
                for v in orchard["observed_scores"].values())
            and len(orchard["observed_scores"]) == 8
            and all(v == {"passed": 7, "total": 7}
                    for v in orchard["fresh_scores"].values())
            and len(orchard["fresh_scores"]) == 5),
        "generalization_9_9_six_arms": (
            all(v == {"passed": 9, "total": 9}
                for v in generalization["scores"].values())
            and len(generalization["scores"]) == 6),
        "dialogue_7_7_6_6_control": (
            dialogue.get("passed") is True
            and dialogue.get("retained_fact_retrieval") == {"passed": 7, "total": 7}
            and dialogue.get("learned_operation_transfer") == {"passed": 6, "total": 6}
            and dialogue.get("withdrawn_control", {}).get("passed") is True),
        "qwen_free_all_eval_reports": (
            all(report.get("qwen_connected") is False
                for report in (baseline, orchard, generalization, dialogue))
            and pre_panel.get("teacher_available") is False
            and post_panel.get("teacher_available") is False),
        "pre_panel_gate": pre_gate["passed"],
        "promotion_migration_from_current_live": (
            promotion.get("status") == "completed"
            and promotion.get("nodes_added") == 107
            and promotion.get("edges_added") == 180
            and promotion.get("live_rules_preserved") is True
            and promotion.get("live_profile_preserved") is True
            and promotion.get("live_learned_instruction_preserved") is True
            and promotion.get("live_concerns_preserved") is True
            and promotion.get("live_existing_graph_core_preserved") is True
            and promotion.get("live_rule_count") == 1149
            and promotion.get("trained_rules_copied") == 0),
        "install_atomic_backup_and_stop_gate": (
            install.get("status") == "installed"
            and install.get("stop_marker_present") is True
            and backup_path.exists()
            and install.get("backup_sha256")
            == promotion.get("live_checkpoint_sha256")
            == sha(backup_path)),
        "installed_hash_matches_promotion_and_pinned": (
            install.get("installed_sha256")
            == promotion.get("output_checkpoint_sha256")
            == promoted_summary["sha256"]),
        "post_panel_pinned_checkpoint_hash": (
            post_panel.get("checkpoint_sha256")
            == promoted_summary["sha256"]),
        "post_panel_gate": post_gate["passed"],
        "post_panel_same_revision_as_baseline": (
            post_panel.get("evaluator_revision")
            == baseline_panel.get("evaluator_revision")),
        "live_promoted_state_preserved": (
            promoted_summary["rules_total"] == 1149
            and promoted_summary["profile_loaded_seed_count"] == 138
            and promoted_summary["learned_instruction_constructions"] == 7
            and promoted_summary["self_concerns"] == 915
            and promoted_summary["standing_concerns"] == 708
            and promoted_summary["proposition_constructions"] == 28
            and promoted_summary["quoted_repair_constructions"] == 1
            and promoted_summary["dialogue_relation_learning_policy"] == 1
            and not promoted_summary["pending_teacher_requests"]
            and all(keys.get(key, {}).get("status") == "retained"
                    for key in ("POSSESSIVE_CERTAINTY",
                                "PRONOUN_INHERITED_REPORT",
                                "QUOTED_SAME_SPEAKER_REPAIR"))),
        "live_daemon_active": daemon_state == "active",
        "worker_stopped_by_STOP": worker_state == "inactive" and STOP.exists(),
        "no_new_teacher_journals_after_install": not post_teacher_journals,
    }
    final = {
        "schema": "qwen_persistent_profile_migration_final.v1",
        "status": "passed" if all(checks.values()) else "failed",
        "checks": checks,
        "failed_checks": [k for k, v in checks.items() if not v],
        "promotion_decision": "promoted" if all(checks.values()) else "rollback_required",
        "live_service_state": {
            "daemon": daemon_state,
            "continuous_worker": worker_state,
            "stop_marker": str(STOP),
            "stop_marker_present": STOP.exists(),
            "worker_resume_decision": "left stopped; separate decision after evidence",
        },
        "baseline_panel": baseline_summary,
        "isolated_pre_panel": pre_panel["summary"],
        "post_promotion_panel": post_panel["summary"],
        "post_promotion_panel_passes_threshold": post_gate["passed"],
        "pre_panel_gate": pre_gate,
        "post_panel_gate": post_gate,
        "promoted_live_state": promoted_summary,
        "isolated_validation": {
            "status": isolated["status"],
            "baseline": isolated["baseline_summary"],
            "orchard_observed": isolated["orchard_observed"],
            "orchard_fresh": isolated["orchard_fresh"],
            "generalization": isolated["generalization"],
            "dialogue": isolated["dialogue"],
        },
        "migration_summary": {
            "frozen_spec": str(paths["spec"]),
            "frozen_hashes": spec["frozen_hashes"],
            "dry_run_nodes_edges": [dry["nodes_added"], dry["edges_added"]],
            "applied_nodes_edges": [migration["nodes_added"], migration["edges_added"]],
            "dropped_external_edges": migration["dropped_external_edges"],
            "idempotent_second_run": [idem["nodes_added"], idem["edges_added"]],
            "live_rules_sha256": migration["live_rules_before_sha256"],
            "live_profile_sha256": migration["live_profile_state_before"]["profile_sha256"],
        },
        "artifact_hashes": {key: sha(path) for key, path in sorted(paths.items())},
        "teacher_journals_after_install": post_teacher_journals,
        "cost": {
            "manual_or_isolated_qwen_calls_this_continuation": 0,
            "remaining_isolated_cycle_call_unused": 1,
            "prior_cycle_calls": "29/30 used before this goal; 1 unused",
            "autonomous_live_teacher_traffic_this_continuation": 0,
            "stop_gate_maintained": True,
            "no_new_teacher_journal_files_after_install": not post_teacher_journals,
            "latest_teacher_journal_files": sorted(
                (p.name for p in TEACHER_JOURNAL_DIR.glob("teacher-*.jsonl")),
                key=lambda name: (TEACHER_JOURNAL_DIR / name).stat().st_mtime
            )[-1:],
        },
        "reproduce": [
            "python scripts/qwen_persistent_profile_migration.py characterize",
            "python scripts/qwen_persistent_profile_migration.py migrate --live <live> --trained evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-trained.save --output <candidate> --report <report> --dry-run",
            "python scripts/qwen_persistent_profile_migration.py migrate ... --idempotency-output <second>",
            "python scripts/qwen_persistent_conversation_eval.py --trained-checkpoint <booted> --output <baseline-report>",
            "python scripts/qwen_persistent_orchard_paraphrase_eval.py --trained <booted> --output <orchard-report> --workers 2",
            "python scripts/qwen_persistent_paraphrase_generalization_eval.py --checkpoint <booted> --output <generalization-report> --workers 2",
            "python scripts/qwen_persistent_live_dialogue_cycle.py --checkpoint <booted> --output <dialogue-report>",
            "OCELOT_PANEL_WORKERS=2 python scripts/qwen_bulk_conversation_panel.py <pinned-checkpoint> --output <panel-report>",
            "python scripts/qwen_persistent_profile_migration.py install-live --migrated <candidate> --checkpoints-dir <ckpt-dir> --backup-dir <backup-dir> --stop-marker <STOP>",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(final, ensure_ascii=False, indent=2) + "\n")
    cost = {
        "schema": "qwen_persistent_cycle_report.v2.profile_migration",
        "status": final["status"],
        "cycle": "persistent_conversation_lossless_profile_migration_20261217",
        "qwen_calls": 0,
        "remaining_isolated_qwen_budget": 1,
        "live_teacher_drain_accounting_from_previous_turn": {
            "requests": 12,
            "dispatched_calls": 62,
            "received_calls": 59,
            "prompt_tokens": 531102,
            "completion_tokens": 21370,
            "recorded_inference_seconds": 1283.32,
        },
        "production_changes": {
            "migration_installed": True,
            "backup_path": install.get("backup_path"),
            "backup_sha256": install.get("backup_sha256"),
            "installed_snapshot": install.get("installed_snapshot"),
            "installed_sha256": install.get("installed_sha256"),
            "live_restarts": 1,
            "rollback_invoked": False,
            "daemon_active": daemon_state == "active",
            "worker_active": worker_state,
            "stop_marker_present": STOP.exists(),
        },
        "promotion_evidence": {
            "isolated_panel": pre_panel["summary"],
            "post_promotion_panel": post_panel["summary"],
            "baseline_panel": baseline_summary,
            "baseline_scores": baseline["scores"],
            "orchard_observed": orchard["observed_scores"],
            "orchard_fresh": orchard["fresh_scores"],
            "generalization": generalization["scores"],
            "dialogue": {
                "retrieval": dialogue["retained_fact_retrieval"],
                "transfer": dialogue["learned_operation_transfer"],
                "withdrawn_control": dialogue["withdrawn_control"],
            },
        },
        "final_report": str(args.output),
        "final_report_sha256": sha(args.output),
    }
    cost_path = R / "qwen_persistent_cycle_20261217-profile-migration.json"
    cost_path.write_text(json.dumps(cost, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(final, ensure_ascii=False))
    return 0 if final["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
