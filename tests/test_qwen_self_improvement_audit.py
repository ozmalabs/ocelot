import json
from pathlib import Path

from domains.qwen_teacher import TEACHER_CONTRAST_CONTRACT
from scripts.qwen_curriculum_wait import _ensure_teacher_lesson_coverage


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "evaluation/reports/qwen_self_improvement_audit_20261217.json"


def test_experiment_audit_classifies_non_supported_logs():
    report = json.loads(AUDIT.read_text())
    experiments = report["experiments"]
    assert experiments["total"] == 107
    assert experiments["outcomes"] == {
        "abstained": 45, "inconclusive": 44, "none": 5, "refuted": 13}
    summary = experiments["non_supported_log_summary"]
    assert summary["inconclusive"]["count"] == 44
    assert summary["inconclusive"]["with_result_json"] == 44
    assert summary["inconclusive"]["zero_flagged_change_and_zero_quality_delta"] == 44
    assert summary["abstained"]["count"] == 45
    assert summary["abstained"]["without_run_dir_or_result"] == 45
    assert summary["refuted"]["count"] == 13
    assert summary["refuted"]["with_result_json"] == 13
    # Every non-supported experiment is represented, with concrete trace
    # evidence for the inconclusive/refuted cases that wrote result artifacts.
    rows = experiments["non_supported_rows"]
    assert len(rows) == 102
    assert all(row["outcome"] in {"abstained", "inconclusive", "refuted"}
               for row in rows)
    assert any(row["log"].get("reason_samples") for row in rows
               if row["outcome"] == "inconclusive")


def test_adopted_lessons_have_replay_and_adoption_but_not_phantom_capability():
    report = json.loads(AUDIT.read_text())
    adopted = report["adopted_lessons"]
    assert adopted["total_considered"] == 16
    assert adopted["all_have_passed_lesson_replay_and_adopted_artifact"] is True
    assert adopted["violations"] == []
    for row in adopted["rows"]:
        assert row["passed_replay"] is True
        assert row["adopted_artifact"] is True
    constraints = report["teacher_constraints"]
    assert constraints["required_chain"] == [
        "LessonCandidate", "LessonReplay passed", "adoption",
        "Qwen-free post-reload transfer"]
    assert constraints["live_teacher_traffic_gated_by_STOP"] is True
    assert constraints["new_qwen_calls"] == 0
    assert report["teacher_requests"]["total"] == 2232
    assert set(report["teacher_requests"]["statuses"]) <= {
        "completed", "unavailable", "cancelled"}


def test_teacher_contrast_contract_is_explicit_and_bounded():
    folded = TEACHER_CONTRAST_CONTRACT.casefold()
    assert "positive contrast" in folded
    assert "negative contrast" in folded
    assert "independent" in folded
    assert "evaluator" in folded or "verifier" in folded
    assert "candidate_constructions empty" in folded


def test_adopted_lesson_without_transfer_receipt_is_not_called_demonstrated():
    lesson = {
        "lesson_key": "llm:test_lesson",
        "status": "adopted",
        "alignment_status": "aligned",
        "teacher_source": "arcangel:qwen4-35b-a3b",
        "replays": ["passed"],
        "candidate_constructions": ["test_construction"],
        "qwen_free_transfer_passed": False,
    }
    snapshot = {"learning": {"conversation_profile": {
        "recent_teacher_lessons": [lesson]}}}
    summary = _ensure_teacher_lesson_coverage("", snapshot)
    assert "no Qwen-free post-reload transfer receipt" in summary
    assert "not counted as demonstrated conversational capability" in summary
    lesson["qwen_free_transfer_passed"] = True
    with_transfer = _ensure_teacher_lesson_coverage("", snapshot)
    # The existing wording remains adoption-only; the receipt is recorded as
    # a separate required gate in the audit rather than invented praise.
    assert "test_lesson" in with_transfer
