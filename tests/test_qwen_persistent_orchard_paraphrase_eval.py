import json
from pathlib import Path

from scripts.qwen_persistent_orchard_paraphrase_eval import run


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-eval.json"


def test_orchard_paraphrase_acquisition_replays_qwen_free_with_controls(tmp_path: Path):
    frozen = json.loads(FROZEN.read_text())
    assert frozen["qwen_connected"] is False
    assert frozen["qwen_calls_during_eval"] == 0
    assert all(row == {"passed": 1, "total": 1}
               for row in frozen["observed_scores"].values())
    assert all(row == {"passed": 7, "total": 7}
               for row in frozen["fresh_scores"].values())

    output = tmp_path / "orchard-eval.json"
    report = run(output)
    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert report["qwen_calls_during_eval"] == 0
    assert report["observed_scores"] == {
        "trained": {"passed": 1, "total": 1},
        "no_teaching": {"passed": 1, "total": 1},
        "withdrawn": {"passed": 1, "total": 1},
        "restored": {"passed": 1, "total": 1},
        "transcript_only": {"passed": 1, "total": 1},
        "withdrawn_possessive": {"passed": 1, "total": 1},
        "withdrawn_pronoun": {"passed": 1, "total": 1},
        "withdrawn_quoted_repair": {"passed": 1, "total": 1},
    }
    assert report["fresh_scores"] == {
        arm: {"passed": 7, "total": 7} for arm in (
            "trained", "no_teaching", "withdrawn", "restored",
            "transcript_only")}

    observed = {row["arm"]: row for row in report["observed_results"]}
    trained = observed["trained"]
    assert trained["checks"]["possessive_belief_retained"]
    assert trained["checks"]["pronoun_report_retained"]
    assert trained["checks"]["unique_quoted_repair_applied"]
    assert trained["checks"]["turn1_attributed_reading_not_pretty_alias"]
    assert trained["checks"]["turn6_quoted_repair_acknowledged"]
    assert all(query["route"] == "persistent_conversation_graph"
               for query in trained["queries"])
    assert all(query["evidence_source_message_ids"]
               for query in trained["queries"])
    attitude = trained["snapshot"]["attitudes"][0]
    assert attitude["holder"] == "Tessa"
    assert attitude["commitment"] == "belief"
    assert "north store is safe" in attitude["content"].casefold()
    report_node = trained["snapshot"]["reports"][0]
    assert report_node["holder"] == "Tessa"
    assert report_node["source_binding"] == (
        "pronoun_inherits_previous_clause_subject")
    correction = trained["snapshot"]["corrections"][0]
    assert correction["correction_alignment"] == (
        "unique_same_speaker_quoted_antecedent")
    assert correction["prior_evidence_retained"] is True
    assert "maren should check it" in correction[
        "corrected_proposition"].casefold()

    for arm in ("no_teaching", "withdrawn"):
        row = observed[arm]
        assert row["checks"]["no_acquired_possessive_belief"]
        assert row["checks"]["no_acquired_pronoun_report"]
        assert row["checks"]["no_acquired_quoted_repair"]
        assert not row["snapshot"]["attitudes"]
        # The pre-existing unresolved explicit "she says" report may remain,
        # but it has no acquired Tessa binding.
        assert all(item["holder"] != "Tessa" for item in row["snapshot"]["reports"])

    selective = observed["withdrawn_possessive"]
    assert selective["checks"]["attitude_query_withheld"]
    assert selective["checks"]["report_query_withheld"]
    assert selective["checks"]["quoted_repair_preserved"]
    selective = observed["withdrawn_pronoun"]
    assert selective["checks"]["possessive_belief_preserved"]
    assert selective["checks"]["report_query_withheld"]
    assert selective["checks"]["quoted_repair_preserved"]
    selective = observed["withdrawn_quoted_repair"]
    assert selective["checks"]["possessive_belief_preserved"]
    assert selective["checks"]["pronoun_report_preserved"]
    assert selective["checks"]["quote_queries_withheld"]

    transcript = observed["transcript_only"]
    assert transcript["checks"]["target_propositions_masked"]
    assert transcript["checks"]["corrections_masked"]
    assert transcript["checks"]["raw_messages_survive"]
    assert transcript["checks"]["queries_abstain_from_retained_evidence"]

    fresh = {(row["arm"], row["case_id"]): row
             for row in report["fresh_results"]}
    greenhouse = fresh[("trained", "fresh_greenhouse_possessive_pronoun")]
    assert greenhouse["passed"]
    assert greenhouse["snapshot"]["attitudes"][0]["holder"] == "Bram"
    assert greenhouse["snapshot"]["reports"][0]["holder"] == "Bram"
    assert fresh[("trained", "fresh_observatory_possessive_pronoun")]["passed"]
    unique_quote = fresh[("trained", "fresh_quoted_repair_unique")]
    assert unique_quote["passed"]
    assert unique_quote["snapshot"]["corrections"][0][
        "correction_alignment"] == "unique_same_speaker_quoted_antecedent"
    assert fresh[("trained", "fresh_quoted_repair_repeated_quote_abstains")][
        "passed"]
    assert fresh[("trained", "fresh_quoted_repair_different_speaker_abstains")][
        "passed"]
    old_control = fresh[("no_teaching", "fresh_explicit_old_operation_control")]
    assert old_control["passed"]
    assert old_control["snapshot"]["reports"][0]["source_binding"] == (
        "inherit_previous_clause_subject")
    assert fresh[("trained", "fresh_plain_assertion_control")]["passed"]
