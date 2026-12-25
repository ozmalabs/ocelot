import json
from pathlib import Path

from scripts.qwen_persistent_topic_clarification_eval import run


def test_topic_clarification_survives_interruption_and_reload(tmp_path: Path):
    output = tmp_path / "topic-clarification.json"
    run(output)
    report = json.loads(output.read_text())
    assert report["qwen_calls"] == 0
    assert report["score"] == {
        "trained": {"passed": 1, "total": 1},
        "no_teaching": {"passed": 1, "total": 1},
        "transcript_only": {"passed": 1, "total": 1},
    }

    trained = next(row for row in report["results"]
                   if row["arm"] == "trained")
    assert trained["post_reload"] and trained["qwen_disconnected"]
    assert trained["clarification_status"] == "resolved"
    assert trained["resolved_holder"] == "Tomas"
    assert trained["resolution_source_message_ids"]
    assert trained["reload_pass"]

    transcript_only = next(row for row in report["results"]
                           if row["arm"] == "transcript_only")
    assert transcript_only["session_evidence_edge_count_at_query"] == 0
    assert transcript_only["clarification_node_count"] == 0
