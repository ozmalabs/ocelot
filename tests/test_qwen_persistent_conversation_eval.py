import json
from pathlib import Path

from scripts.qwen_persistent_conversation_eval import run


def test_persistent_conversation_eval_scores_positive_and_negative_controls(tmp_path: Path):
    output = tmp_path / "persistent-conversation.json"
    report = run(output)

    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["dialogue_relation_learning_sha256"]
    assert report["conversation_adapter_sha256"]
    assert report["scores"] == {
        "development:trained": {"passed": 5, "total": 5},
        "development:no_teaching": {"passed": 5, "total": 5},
        "heldout:trained": {"passed": 5, "total": 5},
        "heldout:no_teaching": {"passed": 5, "total": 5},
    }
    for row in report["results"]:
        assert row["released_answer_pass"]
        assert row["post_reload"] and row["qwen_disconnected"]
        if row["arm"] == "trained":
            assert row["route"] == "persistent_conversation_graph"
            assert row["answer_evidence_linked_to_scenario"]
        else:
            assert row["expected_outcome"] == "withhold_without_retained_evidence"
            assert row["retained_propositions_before_save"] == 0
            assert row["route"] != "persistent_conversation_graph"
