import hashlib
import json
from pathlib import Path

from scripts.qwen_persistent_cross_dialogue import replay_from_transcript


ROOT = Path(__file__).resolve().parents[1]
LIVE = ROOT / "evaluation/reports/qwen_persistent_cross_dialogue_20261217.json"


def test_fresh_qwen_dialogue_replay_separates_retained_facts_from_learned_operation(
        tmp_path: Path):
    live = json.loads(LIVE.read_text())
    assert live["schema"] == "qwen_persistent_cross_dialogue_live.v1"
    assert live["status"] == "completed"
    assert live["qwen_generation_calls"] == 8
    assert len(live["turns"]) == 8
    assert all(row.get("qwen_utterance") and row.get("jabberwock_reply")
               for row in live["turns"])
    checkpoint = Path(live["output_checkpoint"])
    assert checkpoint.is_file()
    assert hashlib.sha256(checkpoint.read_bytes()).hexdigest() == (
        live["output_checkpoint_sha256"])
    assert live["usage"]["prompt_tokens"] > 0
    assert live["usage"]["completion_tokens"] > 0
    assert live["usage"]["inference_seconds"] > 0

    output = tmp_path / "cross-dialogue-replay.json"
    report = replay_from_transcript(LIVE, output)
    assert json.loads(output.read_text()) == report
    assert report["qwen_calls_during_replay"] == 0
    assert report["qwen_connected"] is False
    assert all(row == {"passed": 1, "total": 1}
               for row in report["replay_integrity_scores"].values())
    assert all(row == {"passed": 1, "total": 1}
               for row in report["cross_dialogue_transfer_scores"].values())
    retention = report["natural_dialogue_retention_scores"]
    assert retention["trained"] == {"passed": 0, "total": 1}
    assert retention["restored"] == {"passed": 0, "total": 1}
    assert retention["no_teaching"] == {"passed": 1, "total": 1}
    assert retention["withdrawn"] == {"passed": 1, "total": 1}
    assert retention["transcript_only"] == {"passed": 1, "total": 1}
    assert report["natural_dialogue_gap"]["observed"] is True
    assert "pretty sure" in report["natural_dialogue_gap"][
        "smallest_failing_example"]

    arms = {row["arm"]: row for row in report["results"]}
    trained = arms["trained"]
    assert trained["original_dialogue"]["reported_speech"]
    assert not any(str(row.get("holder") or "").casefold() == "tessa"
                   for row in trained["original_dialogue"]["reported_speech"])
    assert trained["original_dialogue"]["attitudes"] == []
    assert trained["original_dialogue"]["corrections"] == []
    assert trained["original_dialogue"]["proposition_count"] > 0
    assert trained["cross_dialogue_transfer_pass"]
    nadia = [row for row in trained["cross_dialogue"]["reported_speech"]
             if str(row.get("holder") or "").casefold() == "nadia"]
    assert len(nadia) == 1
    assert nadia[0]["source_binding"] == "inherit_previous_clause_subject"
    assert nadia[0]["source_message_ids"]
    assert trained["construction_after_reload"]["construction_key"] == (
        "SUBJECT_INHERITED_REPORT")
    assert trained["construction_after_reload"]["status"] == "retained"
    assert trained["rule_count_before_save_a"] == 569
    assert trained["rule_count_after_reload_a"] == 569
    assert trained["rule_count_before_save_b"] == 569
    assert trained["rule_count_after_reload_b"] == 569

    for arm in ("no_teaching", "withdrawn"):
        row = arms[arm]
        assert not any(
            str(node.get("source_binding") or "")
            == "inherit_previous_clause_subject"
            for node in row["cross_dialogue"]["reported_speech"])
        owen = [node for node in row["cross_dialogue"]["reported_speech"]
                if str(node.get("holder") or "").casefold() == "owen"]
        assert len(owen) == 1
    assert arms["withdrawn"]["construction_after_reload"]["status"] == "withdrawn"
    assert arms["restored"]["construction_after_reload"]["status"] == "retained"

    transcript = arms["transcript_only"]
    assert transcript["original_after_mask"]["proposition_count"] == 0
    assert transcript["raw_original_messages_survive"] is True
    assert all(row["route"] != "persistent_conversation_graph"
               for row in transcript["original_queries"])
    assert any(str(node.get("holder") or "").casefold() == "nadia"
               and node.get("source_binding") == "inherit_previous_clause_subject"
               for node in transcript["cross_dialogue"]["reported_speech"])
    assert transcript["cross_queries"][0]["route"] == (
        "persistent_conversation_graph")
    assert "Nadia" in transcript["cross_queries"][0]["answer"]
