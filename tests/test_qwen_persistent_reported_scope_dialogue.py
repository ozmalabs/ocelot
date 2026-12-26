import json
from pathlib import Path

from scripts.qwen_persistent_reported_scope_dialogue import run


def test_station_dash_report_inherits_jordan_and_survives_reload(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    report_path = tmp_path / "reported-scope-dialogue.json"
    report = run({
        "trained": root / "evaluation/reports/qwen_persistent_reported_scope_trained_20261217.save",
        "no_teaching": root / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.save",
    }, report_path)

    assert json.loads(report_path.read_text()) == report
    assert report["qwen_calls_during_replay"] == 0
    trained, no_teaching = report["results"]
    assert all(trained["checks"].values())
    assert trained["qwen_disconnected"]
    assert trained["rule_count_before_save"] == trained["rule_count_after_reload"]
    assert len(trained["report_nodes"]) == 1
    report_node = trained["report_nodes"][0]
    assert report_node["holder"] == "Jordan"
    assert report_node["source_binding"] == "inherit_previous_clause_subject"
    source_answer = trained["post_reload_questions"][0]
    assert source_answer["route"] == "persistent_conversation_graph"
    assert source_answer["evidence_source_message_ids"] == [report_node["source_message_id"]]
    assert trained["checks"]["stairs_plan_revision_answered"]
    # Turn 5's "Actually" has no unique earlier antecedent and stays pending.
    assert "Which earlier claim should I revise?" in (
        trained["turns"][4]["jabberwock_reply"])
    assert len(trained["corrections_after_reload"]) == 1
    correction = trained["corrections_after_reload"][0]
    assert correction["correction_alignment"] == (
        "unique_same_speaker_quoted_antecedent")
    assert correction["target_message_id"] == trained["turns"][1]["message_id"]
    assert correction["source_message_id"] == trained["turns"][5]["message_id"]
    assert correction["prior_evidence_retained"] is True
    correction_answer = trained["post_reload_questions"][2]
    assert {correction["source_message_id"], correction["target_message_id"]} <= set(
        correction_answer["evidence_source_message_ids"])

    # Correction memory works in the base learner too; the teaching-specific
    # result here is the inherited, source-linked Jordan report.
    assert no_teaching["checks"]["reported_source_retained"] is False
    assert no_teaching["checks"]["source_answer_released"] is False
