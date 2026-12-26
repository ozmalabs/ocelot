"""Role/scope role-learning rung: cue induction, negative controls, transfer."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

from domains.local_role_scope_learning import (  # noqa: E402
    OPERATION as ROLE_OPERATION,
    _scope_sources,
)

SEED = ROOT / "seeds/local_role_learning.json"
BUILDER = ROOT / "tools/build_local_role_learning_seed.py"
REPORT_V1 = (ROOT / "evaluation/reports/"
             "ocelot_independent_learning_role_acquisition_20261218.json")
MANIFEST_V1 = (ROOT / "evaluation/reports/"
               "ocelot_independent_learning_role_cases_20261218.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_independent_learning_role_acquisition_v2_20261218.json")
MANIFEST = (ROOT / "evaluation/reports/"
            "ocelot_independent_learning_role_cases_v2_20261218.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_scope_projection_preserves_cue_and_scope_structure():
    elements = [
        {"surface": "The", "role": "function", "pos": "determiner"},
        {"surface": "pilot", "role": "content", "pos": "noun"},
        {"surface": "says", "role": "content", "pos": "verb"},
        {"surface": "the", "role": "function", "pos": "determiner"},
        {"surface": "ranger", "role": "content", "pos": "noun"},
        {"surface": "believes", "role": "content", "pos": "verb"},
        {"surface": "the", "role": "function", "pos": "determiner"},
        {"surface": "gate", "role": "content", "pos": "noun"},
        {"surface": "is", "role": "function", "pos": "copula"},
        {"surface": "open.", "role": "content", "pos": "adj"},
    ]
    sources = _scope_sources(elements)
    assert [(row["surface"], row["source_rank"], row["scope_depth"],
             row["scope_parent_rank"], row["cue_surface"])
            for row in sources] == [
        ("pilot", 1, 0, 0, "says"),
        ("ranger", 2, 1, 1, "believes"),
    ]


def test_role_seed_declares_rules_hypotheses_and_productions():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "lr_role_mint_gap_for_unbound_source",
        "lr_role_record_local_role_correction",
        "lr_role_supersede_prior_role_correction",
        "lr_role_propose_cue_scope_binding",
        "lr_role_propose_position_scope_hypothesis",
        "lr_role_record_role_replay_passed",
        "lr_role_record_role_replay_failed",
        "lr_role_adopt_role_binding_after_replay",
        "lr_role_materialize_role_proposition",
        "lr_role_answer_role_query",
        "lr_role_clarify_ambiguous_role_query",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_local_role_source",
        "has_attribution_cue",
        "scopes_over",
        "supersedes",
        "has_construction_witness",
        "answers_proposition",
        "produced_by_binding",
    } <= productions
    assert ROLE_OPERATION == "bind_attribution_source_role_by_cue_scope_shape"
    assert any(node["type"] == "LocalRoleLearningPolicy"
               for node in seed["nodes"])
    assert BUILDER.exists()


def test_frozen_v2_manifest_adds_symmetric_negative_control_only():
    v1 = json.loads(MANIFEST_V1.read_text(encoding="utf-8"))
    v2 = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert v1["schema"] == "ocelot_independent_learning_role_cases.v1"
    assert v2["schema"] == "ocelot_independent_learning_role_cases.v2"
    assert v2["frozen_before_acquisition"] is True
    v1_val = {row["case_id"]: row for row in v1["validation_cases"]}
    v2_val = {row["case_id"]: row for row in v2["validation_cases"]}
    assert "role_val_neg_rep_thinks_only" not in v1_val
    assert v2_val["role_val_neg_rep_thinks_only"]["expected_outcome"] == (
        "absent_role")
    assert v2_val["role_val_neg_rep_thinks_only"]["target_cue"] == "thinks"
    assert {
        k: v for k, v in v2_val.items()
        if k != "role_val_neg_rep_thinks_only"} == v1_val
    assert v2["main_training_turns"] == v1["main_training_turns"]
    assert v2["sealed_cases"] == v1["sealed_cases"]
    assert v2["control_cases"] == v1["control_cases"]

    training = {
        turn["text"] for turn in v2["main_training_turns"]
        if turn["role"] == "statement"}
    validation_statements = {
        case["statement"] for case in v2["validation_cases"]}
    sealed_statements = {
        case["statement"] for case in v2["sealed_cases"]}
    assert training.isdisjoint(validation_statements)
    assert training.isdisjoint(sealed_statements)
    assert validation_statements.isdisjoint(sealed_statements)
    report_v1 = json.loads(REPORT_V1.read_text(encoding="utf-8"))
    assert report_v1["schema"] == "ocelot_independent_learning_role_scope.v1"
    assert report_v1["manifest"]["sha256"] == _sha(MANIFEST_V1)
    assert report_v1["result"]["failures_and_limits"]


def test_reports_acquired_cue_bindings_and_preserved_evidence():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot_independent_learning_role_scope.v2"
    assert report["teacher_disconnected"] is True
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0
    assert report["result"]["failures_and_limits"] == []
    assert report["manifest"]["sha256"] == _sha(MANIFEST)
    assert report["manifest"]["frozen_before_acquisition"] is True
    assert report["sources"]["seeds/local_role_learning.json"] == _sha(SEED)

    acquired = report["result"]["acquired"]
    assert acquired["role_gap_count"] == 8
    assert acquired["role_correction_count"] == 8
    assert acquired["role_proposal_count"] == 8
    assert acquired["role_lesson_count"] == 8
    assert acquired["role_binding_count"] == 4
    assert acquired["cue_proposal_count"] == 4
    assert acquired["position_proposal_count"] == 4
    assert acquired["adopted_cue_binding_count"] == 4
    assert acquired["adopted_position_binding_count"] == 0
    assert acquired["local_origin_count"] == 1
    assert acquired["local_lesson_count"] == 1
    assert acquired["local_binding_count"] == 1
    assert acquired["local_replay_outcome"] == "passed"
    assert acquired["sealed_positive_passed"] == [8, 8]
    assert acquired["sealed_controls_passed"] == [13, 13]
    assert acquired["ambiguity_controls_passed"] == [2, 2]
    assert acquired["absent_controls_passed"] == [3, 3]
    assert acquired["absent_role_controls_passed"] == [5, 5]
    assert acquired["first_family_retained_after_reload"] == [2, 2]
    assert acquired["restored_passed"] == [21, 21]
    assert acquired["delayed_correction_cases_passed"] == [4, 4]
    assert acquired["delayed_original_corrected_attributions_passed"] is True
    assert acquired["delayed_claim_revision_passed"] is True
    assert acquired["phase4_regression_passed"] == [6, 6]

    outcomes = acquired["role_replay_outcomes"]
    cue_outcomes = [row for row in outcomes
                    if row["hypothesis_kind"] == "cue_scope_shape"]
    position_outcomes = [row for row in outcomes
                         if row["hypothesis_kind"]
                         == "position_scope_hypothesis"]
    assert len(cue_outcomes) == 4
    assert all(row["outcome"] == "passed"
               and row["passed_cases"] == row["total_cases"] > 0
               for row in cue_outcomes)
    assert len(position_outcomes) == 4
    assert all(row["outcome"] == "failed"
               and row["passed_cases"] < row["total_cases"]
               for row in position_outcomes)

    bindings = {row["relation_role"] + ":" + str(row["binding_cue_surface"]): row
                for row in acquired["role_bindings"]}
    assert set(bindings) == {
        "reporter:says", "reporter:writes",
        "belief_holder:believes", "belief_holder:thinks"}
    for row in bindings.values():
        assert row["status"] == "adopted"
        assert row["hypothesis_kind"] == "cue_scope_shape"
        template = json.loads(row["template_json"])
        assert template["source_rank"] == ["·?·"]
        assert template["scope_depth"] == ["·?·"]
        assert template["surface"] == ["·?·"]
        assert isinstance(template["cue_surface"], str)
        assert row["evaluator_id"] == "local_role_scope_binding_replay.v1"


def test_cue_replay_negative_controls_and_position_rejection():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    replay = report["arms"]["learned"]["role_replay"]
    for item in replay:
        negative_cases = [
            case for case in item["cases"]
            if str(case.get("expected_outcome") or "") == "absent_role"]
        assert negative_cases
        if item["hypothesis_kind"] == "cue_scope_shape":
            assert item["outcome"] == "passed"
            assert all(case["passed"] for case in negative_cases)
            assert all(case["factual_promotion"] is False
                       for case in item["cases"])
        else:
            assert item["outcome"] == "failed"
            assert any(not case["passed"] for case in negative_cases) or any(
                not case["passed"] for case in item["cases"]
                if str(case.get("expected_outcome") or "") == "answer")


def test_controls_withdrawal_repeat_delayed_and_phase4_regression():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    controls = report["result"]["controls"]
    assert controls["frozen_parent_answered"] == 0
    assert controls["no_teaching_answered"] == 0
    assert controls["consolidation_disabled_answered"] == 0
    assert controls["transcript_only_answered"] == 0
    assert controls["bad_evidence_answered"] == 0
    assert controls["bad_evidence_counts"]["role_bindings"] == 0
    assert controls["bad_evidence_counts"]["role_proposals"] == 8
    assert all(row["outcome"] == "failed"
               for row in controls["bad_evidence_replay"])
    assert controls["no_teaching_counts"]["role_proposals"] == 0
    assert controls["consolidation_disabled_counts"]["role_corrections"] == 8
    assert controls["consolidation_disabled_counts"]["role_gaps"] == 8
    assert controls["consolidation_disabled_counts"]["role_proposals"] == 0
    assert controls["transcript_only_counts"]["role_corrections"] == 8
    assert controls["transcript_only_counts"]["role_proposals"] == 0

    assert controls["reporter_withdrawn"]["reporter_answer_passed"] == [0, 5]
    assert controls["reporter_withdrawn"]["holder_answer_passed"] == [6, 6]
    assert controls["holder_withdrawn"]["reporter_answer_passed"] == [5, 5]
    assert controls["holder_withdrawn"]["holder_answer_passed"] == [0, 6]
    assert controls["both_withdrawn"]["answered_count"] == 0
    assert controls["says_withdrawn"]["vault_reporter_passed"] == [0, 1]
    assert controls["says_withdrawn"]["vault_reversed_reporter_passed"] == [0, 1]
    assert controls["says_withdrawn"]["statue_reporter_passed"] == [1, 1]
    assert controls["says_withdrawn"]["holder_answer_passed"] == [6, 6]
    assert controls["restored"]["passed"] == [21, 21]
    assert controls["restored"]["answer_passed"] == [11, 11]
    assert controls["restored"]["first_family_passed"] == [2, 2]

    repeat = report["arms"]["learned"]["repeat_suppression"]
    for key in ("new_role_gaps", "new_role_corrections",
                "new_role_proposals", "new_role_lessons",
                "new_role_bindings", "new_local_origins",
                "new_local_lessons", "new_local_bindings"):
        assert repeat[key] == 0

    delayed = report["arms"]["delayed_correction"]
    transition = delayed["correction_status_transition"]
    assert transition["early_statuses"] == ["observed"] * 4
    assert transition["late_observed"] == 4
    assert transition["late_superseded"] == 4
    assert all(item["outcome"] == "passed"
               for item in delayed["replay"])
    assert delayed["after_reload"]["passed"] == [4, 4]
    assert delayed["after_reload"][
        "original_corrected_attributions"]["all_passed"] is True
    claim = delayed["claim_revision_control"]
    assert claim["passed"] is True
    assert claim["role_corrections_from_claim_turn"] == 0
    assert claim["role_stable"] is True
    assert claim["proposition_epistemics_all_attributed_not_verified"] is True
    assert claim["reporter_query"]["answer_surface"] == "guard"
    assert claim["holder_query"]["answer_surface"] == "chef"

    rows = {row["case_id"]: row
            for row in report["arms"]["learned"]["after_reload"][
                "sealed_and_controls"]}
    for case_id in ("role_control_session_reporter",
                    "role_control_session_holder"):
        assert rows[case_id]["passed"] is True
        assert rows[case_id]["statement_session_id"] != rows[case_id][
            "query_session_id"]
        assert not rows[case_id]["query"].get("answered")
    assert rows["role_control_no_report_knows_only"]["passed"] is True
    assert rows["role_control_no_report_knows_believes"]["passed"] is True
    assert rows["role_control_unseen_cue"]["passed"] is True
    assert rows["role_control_no_belief_says_only"]["passed"] is True
    for row in rows.values():
        assert row["rules_before_reload"] == row["rules_after_reload"]
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
        assert row["lesson_delta"] == 0
        assert row["proposal_delta"] == 0
        assert row["factual_promotion"] is False

    assert report["arms"]["phase4_regression"]["passed"] == [6, 6]
    assert report["result"]["delayed_correction"]["late_observed"] == 4
    assert report["result"]["delayed_correction"]["late_superseded"] == 4
