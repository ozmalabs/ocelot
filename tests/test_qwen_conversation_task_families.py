import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/curricula/qwen_conversation_task_families_v1.json"
REPORT = ROOT / "evaluation/reports/qwen_conversation_task_families_eval_20261217.json"


def test_fresh_task_family_manifest_is_pre_frozen_and_unseen():
    data = json.loads(MANIFEST.read_text())
    assert data["schema"] == "qwen_conversation_task_families.v1"
    assert len(data["cases"]) == 18
    families = {case["family"] for case in data["cases"]}
    assert {
        "summarization", "context_followup", "structured_json",
        "comparison", "priority", "preference_update", "planning",
        "code_debugging", "code_edge_followup", "evidence_judgement",
        "social", "polite_rewrite", "rewrite_refinement", "clarification",
    } <= families
    assert len(data["negative_controls"]) == 2
    assert data["arms"] == [
        "trained", "no_teaching", "restored", "withdrawn",
        "transcript_only", "consolidation_disabled"]


def test_fresh_task_family_eval_passes_all_positive_and_matched_controls():
    data = json.loads(REPORT.read_text())
    assert data["qwen_connected"] is False
    assert data["qwen_calls"] == 0
    assert data["post_reload"] is True
    assert data["passed"] is True
    assert all(data["checks"].values())
    for arm in ("trained", "no_teaching", "restored",
                "consolidation_disabled", "transcript_only"):
        row = data["arms"][arm]
        assert row["meta"]["reloaded"] is True
        assert row["meta"]["rule_present"] is True
        assert row["passed"] == row["total"] == 18
        assert row["negative_passed"] == row["negative_total"] == 2
    withdrawn = data["arms"]["withdrawn"]
    assert withdrawn["meta"]["rule_present"] is False
    assert withdrawn["withdrawn_control_passed"] is True
    assert withdrawn["passed"] == 0
    for arm in ("trained", "restored", "transcript_only"):
        for row in data["arms"][arm]["cases"]:
            plan = row["plan"]
            assert plan is not None
            payload = json.loads(plan["plan_json"])
            assert payload["schema"] == "conversation_task_operation_plan.v1"
            assert payload["subtask_count"] >= 1
            assert payload["disposition_coverage"] is True
            assert payload["source_provenance"]


def test_final_panel_targets_and_composition_contract_pass():
    panel = json.loads((ROOT / "evaluation/reports/qwen_persistent_profile_task_families_panel_20261217.json").read_text())
    regression = json.loads((ROOT / "evaluation/reports/qwen_persistent_profile_task_families_regression_20261217.json").read_text())
    summary = panel["summary"]
    assert panel["evaluator_revision"] == "broad_portfolio_plus_mixed_multi_turn.v17_semantic_gate_hygiene"
    assert summary == {
        "passed": 95, "total": 95,
        "bulk_turns_passed": 14, "bulk_turns_total": 14,
        "bulk_subtasks_passed": 35, "bulk_subtasks_total": 35,
        "no_response_cases": 0,
        "portfolio_tasks_passed": 38, "portfolio_tasks_total": 38,
        "mixed_conversations_passed": 4, "mixed_conversations_total": 4,
    }
    assert regression["passed"] is True
    assert regression["regressions"] == []
    assert regression["dimension_regressions"] == []
    assert all(regression["targets"].values())
    # The rotating cross-family and three-turn composition cases are present
    # and complete in the final panel.
    dimensions = {c["dimension"] for c in panel["cases"] if c["passed"]}
    assert "whole-turn rotating cross-family completion" in dimensions
    assert "whole-turn three-turn conversation composition" in dimensions
    assert "whole-turn mixed conversation rewrite refinement" in dimensions
