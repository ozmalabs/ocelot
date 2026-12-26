import json

from scripts.qwen_persistent_reported_scope_correction_eval import run


def test_reported_claim_and_quoted_correction_survive_reload_with_controls(tmp_path):
    output = tmp_path / "reported-correction.json"
    report = run(output)
    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    arms = {row["arm"]: row for row in report["arms"]}
    assert set(arms) == {"trained", "no_teaching", "withdrawn", "restored",
                         "transcript_only"}
    assert all(row["passed"] and row["post_reload"] and row["qwen_disconnected"]
               and row["rule_reload_pass"] for row in arms.values())

    trained = arms["trained"]
    assert trained["checks"] == {
        "source_linked_report": True,
        "unique_correction_target_and_source": True,
        "historical_retrieval": True,
        "corrected_retrieval": True,
        "original_source_query": True,
        "current_report_retrieval": True,
        "historical_report_retrieval": True,
        "answer_routes": 5,
    }
    correction = trained["correction_records"][0]
    assert correction["correction_alignment"] == "unique_same_speaker_quoted_antecedent"
    assert correction["prior_evidence_retained"] is True
    assert correction["target_ids"] == [trained["source_message_id"]]
    assert correction["recorded_by_ids"] == [trained["correction_message_id"]]

    for name in ("no_teaching", "withdrawn"):
        row = arms[name]
        assert row["reported_speech"] == []
        assert row["checks"]["historical_retrieval"]
        assert row["checks"]["corrected_retrieval"]
        assert not row["checks"]["original_source_query"]

    restored = arms["restored"]
    assert restored["reported_speech"] == trained["reported_speech"]
    transcript = arms["transcript_only"]
    assert transcript["raw_dialogue_messages_survive"]
    assert transcript["propositions_after_mask"] == 0
    assert transcript["corrections_after_mask"] == 0
    assert transcript["checks"]["answer_routes"] == 0

    reporter_arms = {row["arm"]: row for row in report["reporter_change_arms"]}
    assert set(reporter_arms) == {
        "reporter_change_trained", "reporter_change_no_teaching",
        "reporter_change_withdrawn", "reporter_change_restored",
        "reporter_change_transcript_only",
    }
    assert all(row["passed"] and row["post_reload"] and row["qwen_disconnected"]
               and row["rule_reload_pass"] for row in reporter_arms.values())
    for name in ("reporter_change_trained", "reporter_change_restored"):
        current = [row for row in reporter_arms[name]["reported_speech"]
                   if row["revision_status"] == "current"]
        historical = [row for row in reporter_arms[name]["reported_speech"]
                      if row["revision_status"] == "superseded_but_retained"]
        assert len(current) == len(historical) == 1
        assert current[0]["holder"] == "Mira"
        assert historical[0]["holder"] == "Nora"
        assert "we should wait until the ranger inspects the bridge" in \
            reporter_arms[name]["answers"]["current_report"].casefold()

    for name in ("reporter_change_no_teaching", "reporter_change_withdrawn"):
        assert reporter_arms[name]["reported_speech"] == []
        assert not reporter_arms[name]["checks"]["current_report_retrieval"]
    assert reporter_arms["reporter_change_transcript_only"]["checks"]["answer_routes"] == 0

    false_controls = {row["arm"]: row for row in report["false_correction_controls"]}
    assert set(false_controls) == {"ambiguous_quote", "different_speaker"}
    assert all(row["passed"] and row["post_reload"] and row["qwen_disconnected"]
               for row in false_controls.values())
    assert false_controls["ambiguous_quote"]["applied_corrections_after_reload"] == 0
    assert false_controls["different_speaker"]["applied_corrections_after_reload"] == 0
