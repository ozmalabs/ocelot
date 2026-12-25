import json
from pathlib import Path

from scripts.qwen_persistent_session_scope_eval import run


def test_source_linked_claims_are_scoped_to_dialogue_after_reload(tmp_path: Path):
    output = tmp_path / "session-scope.json"
    report = run(output)
    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["scores"] == {
        "trained": {"passed": 1, "total": 1},
        "no_teaching": {"passed": 1, "total": 1},
        "transcript_only": {"passed": 1, "total": 1},
    }

    trained = next(row for row in report["results"]
                   if row["arm"] == "trained")
    assert trained["empty_session_has_no_private_leak"]
    assert trained["answer_route"] == "persistent_conversation_graph"
    assert trained["answer_evidence_is_current_session_only"]
    assert trained["answer_evidence_source_message_ids"] == [
        trained["new_source_message_id"]]
    assert trained["old_private_content_absent"]
    assert trained["rule_reload_pass"]

    transcript_only = next(row for row in report["results"]
                           if row["arm"] == "transcript_only")
    assert transcript_only["transcript_only_masked_propositions"] > 0
    assert transcript_only["answer_route"] != "persistent_conversation_graph"
    assert not transcript_only["answer_evidence_source_message_ids"]
