import json
from pathlib import Path

from scripts.qwen_persistent_reported_time_correction_eval import run


def test_time_change_replays_after_reload_with_controls(tmp_path: Path):
    report_path = tmp_path / "time-correction.json"
    report = run(report_path)

    assert json.loads(report_path.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["score"] == {"passed": 6, "total": 6}
    assert all(row["passed"] and row["post_reload"] and row["qwen_disconnected"]
               for row in report["arms"])
    by_arm = {row["arm"]: row for row in report["arms"]}
    assert by_arm["time_trained"]["checks"]["current_report_retrieval"]
    assert by_arm["time_trained"]["checks"]["historical_report_retrieval"]
    assert by_arm["time_no_teaching"]["expected"] == "correction_without_taught_report_operation"
    assert by_arm["time_withdrawn"]["passed"]
    assert by_arm["time_restored"]["checks"]["source_linked_report"]
    assert by_arm["time_transcript_only"]["propositions_after_mask"] == 0
    assert report["wrong_speaker_control"]["passed"]
