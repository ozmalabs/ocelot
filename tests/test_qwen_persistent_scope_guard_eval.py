import json
from pathlib import Path

from scripts.qwen_persistent_scope_guard_eval import run


def test_unparsed_condition_and_cause_are_not_promoted_to_events(tmp_path: Path):
    output = tmp_path / "scope-guard.json"
    report = run(output)

    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["score"] == {
        "trained": {"passed": 9, "total": 9},
        "no_teaching": {"passed": 9, "total": 9},
        "transcript_only": {"passed": 1, "total": 1},
    }
    for row in report["results"]:
        assert row["post_reload"] and row["qwen_disconnected"]
        if row["case_id"] == "plain_assertion":
            assert row["propositions_after_reload"] > 0
            assert row["unresolved_relations_after_reload"] == []
        elif row["case_id"] in {"condition_initial", "condition_final",
                                 "causal_clause", "condition_antecedent_supported",
                                 "condition_antecedent_refuted",
                                 "condition_antecedent_unknown"}:
            expected_props = 3 if row["case_id"] == "condition_antecedent_unknown" else 2
            assert row["propositions_after_reload"] == expected_props
            assert len(row["clause_relations_after_reload"]) == 1
            assert row["unresolved_relations_after_reload"] == []
            assert row["route"] == "persistent_conversation_graph"
            assert len(row["answer_evidence_source_message_ids"]) == 2
            assert row["answer_evidence_source_message_ids"][0] == row[
                "answer_evidence_source_message_ids"][1]
            assert ("not independent" in row["answer"].casefold()
                    or "does not establish" in row["answer"].casefold()
                    or "does not verify" in row["answer"].casefold()
                    or "unobserved conditional outcome" in row["answer"].casefold())
            expected = next(case["expected"] for case in report["cases"]
                            if case["id"] == row["case_id"])
            assert expected.casefold() in row["answer"].casefold()
            if row["case_id"] == "condition_antecedent_unknown":
                assert row["extra_turn"] == "The gate opens."
                assert row["fixture_receipt_id"] is None
                assert not row["answer_evidence_receipt_ids"]
        elif row["case_id"] == "causal_disagreement":
            if row["arm"] == "trained":
                assert "conflicting attributed accounts" in row["answer"].casefold()
                assert len(row["answer_evidence_source_message_ids"]) == 3
                assert row["answer_evidence_source_message_ids"][0:2] == [
                    row["answer_evidence_source_message_ids"][0]] * 2
                assert row["answer_evidence_source_message_ids"][2] != row[
                    "answer_evidence_source_message_ids"][0]
                assert "no independent evidence" in row["answer"].casefold()
            elif row["arm"] == "no_teaching":
                assert "conflicting attributed accounts" not in row["answer"].casefold()
            else:
                assert row["semantic_memory_before_query"] == {
                    "propositions": 0, "clause_relations": 0}
                assert row["raw_messages_preserved_before_query"] >= 2
                assert row["route"] != "persistent_conversation_graph"
                assert not row["answer_evidence_source_message_ids"]
                assert "conflicting attributed accounts" not in row["answer"].casefold()
        else:
            assert row["propositions_after_reload"] == 0
            unresolved, = row["unresolved_relations_after_reload"]
            assert unresolved["attrs"]["status"] == "unresolved_scope"
            assert unresolved["source_ids"]
