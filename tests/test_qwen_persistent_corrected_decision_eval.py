import json
from pathlib import Path

from scripts.qwen_persistent_corrected_decision_eval import run


def test_current_corrected_report_controls_decision_after_reload(tmp_path: Path):
    report_path = tmp_path / "corrected-decision.json"
    report = run(report_path)

    assert json.loads(report_path.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["score"] == {"passed": 3, "total": 3}
    by_case = {row["case_id"]: row for row in report["results"]}
    assert by_case["corrected_six_verified"]["basis"] == (
        "persistent_decision_from_independent_verification")
    assert by_case["corrected_seven_verified"]["basis"] == (
        "persistent_decision_rejects_independently_verified_mismatch")
    assert by_case["corrected_seven_unverified"]["basis"] == (
        "persistent_decision_withheld_unverified_evidence")
    for row in report["results"]:
        assert row["passed"] and row["post_reload"] and row["qwen_disconnected"]
        assert row["current_report_id"] in {entry["id"] for entry in row["evidence"]}
        assert all(entry["revision_status"] != "superseded_but_retained"
                   for entry in row["evidence"])
        assert row["rule_count_before_reload"] == row["rule_count_after_reload"]
