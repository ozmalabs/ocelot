"""Frozen diagnostic: unchanged phase4 learner separates role from position."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (ROOT / "evaluation/reports/"
            "ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_independent_learning_phase4_role_diagnostic_20261218.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_diagnostic_manifest_frozen_before_runtime_edit():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["schema"] == (
        "ocelot_independent_learning_phase4_role_diagnostic_cases.v1")
    assert manifest["frozen_before_runtime_edit"] is True
    semantics = manifest["semantics"]
    for key in (
            "attribution_chain", "scope", "reporter", "belief_holder",
            "knows_control", "factual_epistemic", "session_isolation"):
        assert semantics[key]
    ids = {row["case_id"] for row in manifest["cases"]}
    assert {
        "diag_cross_ab_reporter", "diag_cross_ab_holder",
        "diag_cross_ba_reporter", "diag_cross_ba_holder",
        "diag_swapped_ba_reporter", "diag_single_role_says_holder",
        "diag_no_report_knows_only", "diag_no_report_knows_believes",
        "diag_ambiguous_reporter", "diag_unrelated_topic",
        "diag_session_isolation_reporter", "diag_session_isolation_holder",
    } <= ids
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["manifest"]["sha256"] == _sha(MANIFEST)
    assert report["manifest"]["frozen_before_trial"] is True
    assert report["manifest"]["frozen_before_runtime_edit"] is True


def test_diagnostic_reports_positional_confounding_and_first_loss():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot_independent_learning_phase4_role_diagnostic.v1")
    assert report["teacher_disconnected"] is True
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0

    arm = report["arms"]["phase4_unchanged"]
    outcomes = {row["relation_role"]: row for row in arm["relation_replay"]}
    assert set(outcomes) == {"reporter", "belief_holder"}
    assert all(row["outcome"] == "passed"
               and row["passed_cases"] == row["total_cases"] == 2
               for row in outcomes.values())
    bindings = {row["relation_role"]: row for row in arm["learned_bindings"]}
    assert bindings["reporter"]["binding_source_rank"] == 1
    assert bindings["belief_holder"]["binding_source_rank"] == 2
    for row in bindings.values():
        template = json.loads(row["template_json"])
        assert template["cue_surface"] == ["·?·"]
        assert template["surface"] == ["·?·"]

    diag = report["diagnostic"]
    assert diag["baseline_agreement_count"] == diag["baseline_agreement_total"]
    assert diag["baseline_agreement_total"] == len(diag["cases"])
    assert diag["outcome_counts"]["wrong"] >= 8
    assert diag["outcome_counts"]["missing"] >= 1
    assert diag["outcome_counts"]["ambiguous"] == 0
    assert diag["unsupported_factual_promotion_cases"] == []

    by_id = {row["case_id"]: row for row in diag["cases"]}
    assert by_id["diag_cross_ab_reporter"]["outcome_category"] == "correct"
    assert by_id["diag_cross_ab_holder"]["outcome_category"] == "correct"
    assert by_id["diag_cross_ba_reporter"]["outcome_category"] == "wrong"
    assert by_id["diag_cross_ba_reporter"]["query_state"]["answer_surface"] == "pilot"
    assert by_id["diag_cross_ba_holder"]["outcome_category"] == "wrong"
    assert by_id["diag_cross_ba_holder"]["query_state"]["answer_surface"] == "ranger"
    assert by_id["diag_single_role_believes_holder"]["outcome_category"] == "missing"
    assert by_id["diag_single_role_believes_reporter"]["outcome_category"] == "wrong"
    assert by_id["diag_no_report_knows_only"]["outcome_category"] == "wrong"
    assert by_id["diag_no_report_knows_believes"]["outcome_category"] == "wrong"
    assert by_id["diag_ambiguous_reporter"]["outcome_category"] == "correct"
    assert by_id["diag_ambiguous_holder"]["outcome_category"] == "correct"
    assert by_id["diag_unrelated_topic"]["outcome_category"] == "correct"
    for case_id in ("diag_session_isolation_reporter",
                    "diag_session_isolation_holder"):
        row = by_id[case_id]
        assert row["outcome_category"] == "wrong"
        assert row["query_state"]["answered"] == 1.0
        assert row["statement_session_id"] != row["query_session_id"]

    loss = diag["first_information_loss"]
    assert loss["stage"] == "binding_induction"
    assert "cue_surface" in loss["finding"]
    assert "source_rank" in loss["finding"]
    ba = loss["source_projection"][
        "The pilot believes the ranger says the gate is open."]["sources"]
    assert [(row["surface"], row["cue_surface"], row["source_rank"])
            for row in ba] == [
        ("pilot", "believes", 1), ("ranger", "says", 2)]
    assert diag["no_report_controls"]
    assert len(diag["per_statement_role"]) == len(diag["cases"])
