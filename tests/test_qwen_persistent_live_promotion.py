import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROMOTION = ROOT / "evaluation/reports/qwen_persistent_live_promotion_20261217.json"
GENERALIZATION = ROOT / "evaluation/reports/qwen_persistent_paraphrase_generalization_20261217.json"
DIALOGUE = ROOT / "evaluation/reports/qwen_persistent_live_dialogue_cycle_20261217.json"
PROMOTED = ROOT / "evaluation/reports/qwen_persistent_live_promoted_20261217.save"
BOOTED = ROOT / "evaluation/reports/qwen_persistent_promoted_live_strict_booted_20261217.save"


def test_live_promotion_validation_and_rollback_are_consistent():
    report = json.loads(PROMOTION.read_text())
    assert report["status"] == "rolled_back_after_validation"
    assert report["outcome"] == "failed_live_panel_criterion"
    assert report["live_panel_comparison"]["before"]["summary"]["passed"] == 50
    assert report["live_panel_comparison"]["after_promoted"]["summary"]["passed"] == 3
    assert report["backup_and_rollback"]["rollback_restored_live_snapshot_sha256"] == (
        report["backup_and_rollback"]["pre_promotion_backup_sha256"])
    assert report["live_teacher_drain"]["lesson_candidates_after_212900"] == 0
    assert report["live_teacher_drain"]["lesson_replays_after_212900"] == 0
    assert report["repairs_verified"]["old_live_backup_check"][
        "processed_no_axis_after"] == 0
    assert report["isolated_validation"]["baseline_trained_raw_569"][
        "scores"]["development:trained"] == "5/5"
    assert report["isolated_validation"]["orchard_live_promotion_validation"][
        "fresh_scores"]["trained"] == "7/7"


def test_promoted_checkpoints_carry_constructions_but_live_panel_blocks_it():
    promoted = json.loads(PROMOTED.read_text())
    booted = json.loads(BOOTED.read_text())
    for data, rules in ((promoted, 569), (booted, 614)):
        assert len(data["rules"]) == rules
        keys = {node["attrs"].get("construction_key")
                for node in data["graph"]["nodes"]
                if node["type"] == "LearnedPropositionCommitmentConstruction"}
        assert {"POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT"} <= keys
        quoted = [node for node in data["graph"]["nodes"]
                  if node["type"] == "LearnedQuotedRepairConstruction"]
        assert len(quoted) == 1
        assert quoted[0]["attrs"]["construction_key"] == (
            "QUOTED_SAME_SPEAKER_REPAIR")


def test_fresh_generalization_and_dialogue_cycle_evidence():
    general = json.loads(GENERALIZATION.read_text())
    assert general["qwen_connected"] is False and general["qwen_calls"] == 0
    assert general["scores"] == {
        arm: {"passed": 9, "total": 9}
        for arm in ("trained", "restored", "no_teaching",
                    "consolidation_disabled", "withdrawn", "transcript_only")}
    cycle = json.loads(DIALOGUE.read_text())
    assert cycle["passed"] is True
    assert cycle["qwen_connected"] is False and cycle["qwen_calls"] == 0
    assert cycle["retained_fact_retrieval"] == {"passed": 7, "total": 7}
    assert cycle["learned_operation_transfer"] == {"passed": 6, "total": 6}
    assert cycle["withdrawn_control"]["passed"] is True
