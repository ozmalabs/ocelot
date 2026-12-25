import json
from pathlib import Path

from scripts.qwen_persistent_plan_gaps_eval import run


def test_fresh_domain_plan_gaps_with_matched_controls(tmp_path: Path):
    output = tmp_path / "plan-gaps.json"
    report = run(output)
    assert json.loads(output.read_text()) == report
    assert report["qwen_connected"] is False
    assert all(row["total"] == 5 and row["passed"] == 5
               for row in report["scope_scores"].values())
    assert report["correction_scores"] == {
        "trained": {"passed": 3, "total": 3},
        "no_teaching": {"passed": 3, "total": 3},
    }
    assert report["decision_score"] == {"passed": 5, "total": 5}
    assert report["false_teacher_score"] == {"rejected": 7, "total": 7}

    scope = {(r["arm"], r["case_id"]): r for r in report["scope_transfer"]}
    trained = scope[("trained", "fresh_orchard_inherited_report")]
    assert trained["expected"] == "source_linked_report_and_attitude_after_reload"
    assert trained["reported_speech_nodes"][0]["source_binding"] == (
        "inherit_previous_clause_subject")
    assert trained["reported_speech_nodes"][0]["holder"] == "Tessa"
    assert trained["report_checks"][0]["passed"]
    assert trained["report_checks"][0]["source_message_ids"]
    assert trained["attitude_checks"][0]["passed"]
    assert trained["query"]["route"] == "persistent_conversation_graph"
    assert trained["query"]["evidence_source_message_ids"]
    for arm in ("no_teaching", "withdrawn"):
        control = scope[(arm, "fresh_orchard_inherited_report")]
        assert control["expected"] == "no_inherited_report_without_acquired_operation"
        assert control["reported_speech_nodes"] == []
        assert control["query"]["route"] != "persistent_conversation_graph"
    restored = scope[("restored", "fresh_orchard_inherited_report")]
    assert restored["passed"] and restored["reported_speech_nodes"]
    explicit_control = scope[("withdrawn", "fresh_explicit_source_switch")]
    assert explicit_control["passed"]
    assert explicit_control["reported_speech_nodes"][0]["holder"] == "Hugo"
    transcript = scope[("transcript_only", "fresh_orchard_inherited_report")]
    assert transcript["raw_messages_survive"] is True
    assert transcript["proposition_count"] == 0
    assert transcript["query"]["route"] != "persistent_conversation_graph"

    corrections = {(r["arm"], r["case_id"]): r
                   for r in report["correction_cases"]}
    for name in ("ambiguous_quoted_target_abstains",
                 "different_speaker_correction_abstains"):
        for arm in ("trained", "no_teaching"):
            row = corrections[(arm, name)]
            assert row["passed"]
            assert row["correction_records"] == []
            assert all(item["revision_status"] != "current"
                       for item in row["reported_speech"])
    misleading = corrections[("trained", "misleading_revision_attributed_not_promoted")]
    assert misleading["passed"]
    assert misleading["checks"]["applied_correction_count"]
    assert misleading["checks"]["successor_count"]
    assert misleading["checks"]["historical_retained"]
    assert misleading["checks"]["current_attributed_not_verified"]
    assert misleading["checks"]["no_world_fact"]
    assert misleading["queries"]["decision"]["basis"] == (
        "persistent_decision_withheld_unverified_evidence")

    decisions = {r["case_id"]: r for r in report["decision_cases"]}
    assert decisions["orchard_independent_support"]["basis"] == (
        "persistent_decision_from_independent_verification")
    assert decisions["orchard_independent_refute"]["basis"] == (
        "persistent_decision_rejects_independently_refuted_evidence")
    assert decisions["orchard_unverified_withhold"]["basis"] == (
        "persistent_decision_withheld_unverified_evidence")
    assert decisions["orchard_conflicting_verifications_withhold"]["basis"] == (
        "persistent_decision_withheld_conflicting_verifications")
    assert decisions["orchard_registered_source_plan"]["basis"] == (
        "persistent_decision_qualified_registered_report")
    for row in decisions.values():
        assert row["passed"] and row["post_reload"] and row["qwen_disconnected"]
        assert row["reload_pass"] and row["route"] == "persistent_conversation_graph"
    assert all(row["rejected"] for row in report["false_teacher_lessons"])
