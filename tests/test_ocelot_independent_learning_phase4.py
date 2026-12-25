"""Phase 4 relation learning: reporter vs belief holder acquisition and controls."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

from domains.local_relation_learning import (  # noqa: E402
    OPERATION as RELATION_OPERATION,
    _source_candidates,
)

REPORT = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_acquisition_20261218.json"
MANIFEST = ROOT / "evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json"
SEED = ROOT / "seeds/local_relation_learning.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_source_projection_is_structural_and_ordered():
    elements = [
        {"surface": "The", "role": "function", "pos": "determiner"},
        {"surface": "captain", "role": "content", "pos": "noun"},
        {"surface": "says", "role": "content", "pos": "verb"},
        {"surface": "the", "role": "function", "pos": "determiner"},
        {"surface": "engineer", "role": "content", "pos": "noun"},
        {"surface": "thinks", "role": "content", "pos": "verb"},
        {"surface": "the", "role": "function", "pos": "determiner"},
        {"surface": "bridge", "role": "content", "pos": "noun"},
        {"surface": "is", "role": "function", "pos": "copula"},
        {"surface": "open.", "role": "content", "pos": "adj"},
    ]
    sources = _source_candidates(elements)
    assert [(row["surface"], row["source_rank"], row["cue_surface"])
            for row in sources] == [
        ("captain", 1, "says"), ("engineer", 2, "thinks")]
    assert [row["cue_pos"] for row in sources] == ["verb", "verb"]
    assert [row["role"] for row in sources] == ["content", "content"]


def test_relation_seed_declares_graph_rules_and_productions():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "lr_mint_gap_for_unbound_source",
        "lr_record_local_role_correction",
        "lr_propose_source_role_binding_from_two_corrections",
        "lr_record_relation_replay_passed",
        "lr_record_relation_replay_failed",
        "lr_adopt_relation_binding_after_replay",
        "lr_materialize_relation_proposition",
        "lr_answer_relation_role_query",
        "lr_clarify_ambiguous_relation_query",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_local_relation_gap",
        "has_local_relation_correction",
        "has_local_relation_proposal",
        "validated_by",
        "has_construction_witness",
        "holds_learned_instruction_construction",
        "from_statement",
        "produced_by_binding",
        "responds_to",
    } <= productions
    assert RELATION_OPERATION == "bind_attribution_source_role_by_learned_shape"
    assert any(node["type"] == "LocalRelationLearningPolicy"
               for node in seed["nodes"])


def test_frozen_manifest_disjointness_and_frozen_before_trial():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    training = {row["text"] for row in manifest["training_turns"]}
    bad = {row["text"] for row in manifest["bad_evidence_training_turns"]}
    validation = {row["statement"] for row in manifest["validation_cases"]}
    sealed = {row["statement"] for row in manifest["sealed_cases"]}
    assert training.isdisjoint(validation)
    assert training.isdisjoint(sealed)
    assert validation.isdisjoint(sealed)
    assert bad.isdisjoint(sealed)
    assert len({row["case_id"] for row in manifest["validation_cases"]}) == 4
    assert len({row["case_id"] for row in manifest["sealed_cases"]}) == 4
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["manifest"]["frozen_before_trial"] is True
    assert report["manifest"]["sha256"] == _sha(MANIFEST)
    assert report["sources"]["seeds/local_relation_learning.json"] == _sha(SEED)


def test_phase4_report_acquired_relation_gap_proposal_and_controls():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot_independent_learning_phase4.v1"
    assert report["teacher_disconnected"] is True
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0
    assert report["result"]["failures_and_limits"] == []

    acquired = report["result"]["acquired"]
    assert acquired["relation_gap_count"] == 4
    assert acquired["relation_correction_count"] == 4
    assert acquired["relation_proposal_count"] == 2
    assert acquired["relation_lesson_count"] == 2
    assert acquired["relation_binding_count"] == 2
    assert acquired["local_origin_count"] == 1
    assert acquired["local_lesson_count"] == 1
    assert acquired["local_binding_count"] == 1
    assert acquired["local_replay_outcome"] == "passed"
    assert acquired["sealed_positive_passed"] == [4, 4]
    assert acquired["ambiguity_control_passed"] == [1, 1]
    assert acquired["absent_control_passed"] == [1, 1]
    assert acquired["first_family_retained_after_reload"] == [2, 2]
    assert acquired["restored_relation_passed"] == [6, 6]
    outcomes = {row["relation_role"]: row for row in
                acquired["relation_replay_outcomes"]}
    assert set(outcomes) == {"reporter", "belief_holder"}
    assert all(row["outcome"] == "passed" and
               row["passed_cases"] == row["total_cases"] == 2
               for row in outcomes.values())
    bindings = {row["relation_role"]: row
                for row in acquired["relation_bindings"]}
    assert set(bindings) == {"reporter", "belief_holder"}
    assert bindings["reporter"]["binding_source_rank"] == 1
    assert bindings["belief_holder"]["binding_source_rank"] == 2
    for row in bindings.values():
        assert row["status"] == "adopted"
        template = json.loads(row["template_json"])
        assert template["surface"] == ["·?·"]
        assert template["cue_surface"] == ["·?·"]
        assert template["role"] == "content" and template["pos"] == "noun"
        assert row["evaluator_id"] == "local_relation_binding_replay.v1"

    gap_proposal = report["result"]["graph_owned_gap_and_proposal"]
    assert gap_proposal["gaps_before_replay"] == 4
    assert gap_proposal["proposals_before_replay"] == 2
    assert gap_proposal["bindings_before_replay"] == 0
    assert len(gap_proposal["gaps"]) == 4
    assert len(gap_proposal["proposals"]) == 2
    assert len(gap_proposal["lessons"]) == 2


def test_phase4_report_controls_and_selective_withdrawal():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    controls = report["result"]["controls"]
    assert controls["frozen_parent_answered"] == 0
    assert controls["no_teaching_answered"] == 0
    assert controls["consolidation_disabled_answered"] == 0
    assert controls["transcript_only_answered"] == 0
    assert controls["bad_evidence_answered"] == 0
    assert controls["no_teaching_counts"]["relation_proposals"] == 0
    assert controls["no_teaching_counts"]["relation_bindings"] == 0
    assert controls["consolidation_disabled_counts"]["relation_proposals"] == 0
    assert controls["consolidation_disabled_counts"]["relation_corrections"] == 4
    assert controls["consolidation_disabled_counts"]["relation_gaps"] == 4
    assert controls["transcript_only_counts"]["relation_proposals"] == 0
    assert controls["transcript_only_counts"]["relation_corrections"] == 4
    assert controls["bad_evidence_counts"]["relation_bindings"] == 0
    assert controls["bad_evidence_counts"]["relation_proposals"] == 2
    assert all(row["outcome"] == "failed" and row["passed_cases"] == 0
               for row in controls["bad_evidence_replay"])

    assert controls["reporter_withdrawn"]["reporter_answer_passed"] == [0, 2]
    assert controls["reporter_withdrawn"]["holder_answer_passed"] == [2, 2]
    assert controls["holder_withdrawn"]["reporter_answer_passed"] == [2, 2]
    assert controls["holder_withdrawn"]["holder_answer_passed"] == [0, 2]
    assert controls["both_withdrawn"]["answered_count"] == 0
    assert controls["restored"]["passed"] == [6, 6]
    assert controls["restored"]["answer_passed"] == [4, 4]
    assert controls["restored"]["first_family_passed"] == [2, 2]

    repeat = report["arms"]["learned"]["repeat_suppression"]
    assert repeat["new_relation_gaps"] == 0
    assert repeat["new_relation_corrections"] == 0
    assert repeat["new_relation_proposals"] == 0
    assert repeat["new_relation_lessons"] == 0
    assert repeat["new_relation_bindings"] == 0
    assert repeat["new_local_origins"] == 0
    assert repeat["new_local_lessons"] == 0
    assert repeat["new_local_bindings"] == 0

    rows = report["arms"]["learned"]["after_reload"]["sealed_and_controls"]
    for row in rows:
        assert row["rules_before_reload"] == row["rules_after_reload"]
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
        assert row["lesson_delta"] == 0
        assert row["proposal_delta"] == 0
    for row in report["arms"]["learned"]["after_reload"]["first_family"]:
        assert row["passed"] is True
        assert row["learned_binding_applied"] == 1.0
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
    assert any(row["family"] == "ambiguity_control" and row["passed"]
               for row in rows)
