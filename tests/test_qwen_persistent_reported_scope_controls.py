import json
from pathlib import Path

from scripts.qwen_persistent_reported_scope_controls import run


def test_qwen_taught_inherited_report_transfer_requires_retained_form(tmp_path):
    output = tmp_path / "reported-scope-controls.json"
    report = run(output)
    assert output.is_file()
    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    arms = {row["arm"]: row for row in report["arms"]}
    assert set(arms) == {"trained", "no_teaching", "withdrawn", "restored",
                         "transcript_only"}
    assert all(row["passed"] and row["post_reload"] and row["qwen_disconnected"]
               and row["rule_reload_pass"] for row in arms.values())

    assert arms["trained"]["matched_construction"] == "SUBJECT_INHERITED_REPORT"
    assert arms["trained"]["answer_route"] == "persistent_conversation_graph"
    assert arms["trained"]["answer_plan_count"] == 1

    assert arms["no_teaching"]["matched_construction"] is None
    assert arms["no_teaching"]["answer_route"] is None
    assert arms["withdrawn"]["construction_status"] == "withdrawn"
    assert arms["withdrawn"]["matched_construction"] is None
    assert arms["restored"]["construction_status"] == "retained"
    assert arms["restored"]["matched_construction"] == "SUBJECT_INHERITED_REPORT"

    transcript = arms["transcript_only"]
    assert transcript["raw_dialogue_message_survives"] is True
    assert transcript["propositions_before_mask"] > 0
    assert transcript["propositions_after_mask"] == 0
    assert transcript["answer_route"] is None
