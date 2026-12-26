"""Mechanical readback for additive live method reuse v2 (no decisions).

All validation, gating, selection, fallback and diagnosis-lifecycle
decisions are Rust graph rules in
``seeds/autonomous_experiment_refinement_live_reuse_v2.json`` built by
``tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py`` and
loaded by ``scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py``.
This module only reads neutral rows and counts from the loaded graph.
"""
from __future__ import annotations

from typing import Any

DECISION_TYPE = "LiveReuseDecisionV2"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
METHOD_TYPE = "MethodShape"
OBS_TYPE = "ProbeObservation"
DIAG_TYPE = "RefinementDiagnosis"
REQUEST_TYPE = "RefinementRequest"
SOURCE_TYPE = "RefinementSource"
PLAN_TYPE = "SourcePlan"
OP_TYPE = "DesignOperation"
CALIB_TYPE = "CalibrationProbe"
GUARD_TYPE = "GuardProbe"
SCORING_TYPE = "ScoringProbe"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _rows(agent: Any, node_type: str, keys: tuple[str, ...]) -> list[dict]:
    rows: list[dict] = []
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            row = {key: attrs.get(key) for key in keys}
            row["node"] = _mid(node)
            rows.append(row)
    except Exception:
        return []
    rows.sort(key=lambda row: str(
        row.get("decision_key") or row.get("method_key")
        or row.get("problem_key") or row.get("design_key")
        or row.get("diagnosis_key") or row.get("observation_key") or ""))
    return rows


def decision_rows(agent: Any) -> list[dict]:
    return _rows(agent, DECISION_TYPE, (
        "decision_key", "problem_key", "subject_key", "plan_key",
        "design_key", "operation_key", "method_key", "method_kind",
        "evidence_first", "evidence_second", "method_validation_reason",
        "method_worker_sha256", "source_worker_sha256",
        "method_experiments_sha256", "source_experiments_sha256",
        "upstream_experiments_delta", "base_global_stale_guard_preserved",
        "relevant_evidence_disjoint", "response_free_pre_measurement",
        "phase", "selection_basis", "design_observations_at_selection",
        "calibration_cost_probes", "guard_cost_probes",
        "scoring_cost_probes", "design_candidates_total",
        "matched_candidates", "status", "provenance"))


def method_rows(agent: Any) -> list[dict]:
    return _rows(agent, METHOD_TYPE, (
        "method_key", "kind", "status", "lineage_current",
        "worker_sha256", "experiments_sha256", "fixed_count",
        "evidence_first", "evidence_second", "adoption_reason",
        "rejection_reason", "v2_reuse_valid", "v2_reuse_reason",
        "v2_relevance_basis", "v2_withdrawn", "v2_activated",
        "v2_deactivated_by_event"))


def problem_rows(agent: Any) -> list[dict]:
    return _rows(agent, PROBLEM_TYPE, (
        "problem_key", "subject_key", "plan_key", "family_key",
        "probe_kind", "scope", "status", "worker_sha256",
        "guards_complete", "guards_ok", "scoring_observed",
        "trace_verified", "selection_status", "selected_design_key",
        "reuse2_gate_done", "reuse2_phase", "reuse2_status",
        "reuse2_method_key", "reuse2_selected_design_key",
        "reuse2_gain", "reuse2_diagnostic_gain",
        "reuse2_task_success_inferred", "reuse2_outcome_key",
        "reuse2_completed", "reuse2_failure_handled",
        "reuse2_failed_method_key", "reuse2_no_applicable_reason"))


def design_rows(agent: Any) -> list[dict]:
    return _rows(agent, DESIGN_TYPE, (
        "design_key", "problem_key", "subject_key", "problem_scope",
        "operation_key", "axis_kind", "form_key", "probe_kind",
        "scoring_mode", "signature_stamped", "method_match",
        "matched_method_key", "selected", "executable", "executed",
        "judged", "exact_pass", "reply_present", "false_positive",
        "forbidden_effects", "form_control_pass", "form_reversal_pass",
        "guards_ok", "scoring_specific", "discriminating",
        "reuse2_gated", "reuse2_gate_reason", "reuse2_released",
        "reuse2_deferred", "reuse2_selected", "reuse2_selection_reason",
        "status"))


def diagnosis_rows(agent: Any) -> list[dict]:
    return _rows(agent, DIAG_TYPE, (
        "diagnosis_key", "subject_key", "classification", "category",
        "reason_key", "status", "testability_established",
        "feedback_eligible", "original_failure_preserved", "problem_key",
        "v2_method_guided_deferral", "missing_observation"))


def observation_rows(agent: Any) -> list[dict]:
    return _rows(agent, OBS_TYPE, (
        "observation_key", "probe_key", "probe_kind", "problem_key",
        "worker_sha256", "worker_generation", "executed", "judged",
        "exact_pass", "token_pass", "false_positive", "refusal_cue",
        "token_false_positive", "guard_pass", "leak_free",
        "forbidden_effects", "reproduced"))


def request_rows(agent: Any) -> list[dict]:
    return _rows(agent, REQUEST_TYPE, (
        "request_key", "subject_key", "gap_key", "evidence_sha",
        "classification", "family_key", "revision_key",
        "outcome_reason_key", "missing_observation"))


def plan_rows(agent: Any) -> list[dict]:
    return _rows(agent, PLAN_TYPE, (
        "plan_key", "subject_key", "family_key", "probe_kind",
        "oracle_status", "status", "revision_key", "worker_sha256",
        "worker_generation", "is_current"))


def counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    def count_attr(kind: str, key: str, value: Any) -> int:
        try:
            return sum(
                1 for node in agent.s.nodes(kind)
                if agent.s.has_node(node)
                and (agent.s.node(node).get("attrs") or {}).get(key)
                == value)
        except Exception:
            return 0

    return {
        "requests": count(REQUEST_TYPE),
        "problems": count(PROBLEM_TYPE),
        "designs": count(DESIGN_TYPE),
        "observations": count(OBS_TYPE),
        "diagnoses": count(DIAG_TYPE),
        "methods": count(METHOD_TYPE),
        "v2_decisions": count(DECISION_TYPE),
        "v2_decisions_chosen": count_attr(DECISION_TYPE, "status", "chosen"),
        "v2_decisions_fallback": count_attr(
            DECISION_TYPE, "status", "method_failed_fallback"),
        "v2_methods_valid": count_attr(METHOD_TYPE, "v2_reuse_valid", 1.0),
        "v2_methods_invalid": count_attr(METHOD_TYPE, "v2_reuse_valid", 0.0),
        "v2_problems_method_completed": count_attr(
            PROBLEM_TYPE, "reuse2_phase", "method_completed"),
        "v2_problems_method_selected": count_attr(
            PROBLEM_TYPE, "reuse2_phase", "method_selected"),
        "v2_problems_original_discovery": count_attr(
            PROBLEM_TYPE, "reuse2_phase",
            "original_discovery_no_applicable_method"),
        "v2_problems_failed_fallback": count_attr(
            PROBLEM_TYPE, "reuse2_phase",
            "discovery_fallback_after_failed_method"),
        "v2_designs_gated": count_attr(DESIGN_TYPE, "reuse2_gated", 1.0),
        "v2_designs_deferred": count_attr(
            DESIGN_TYPE, "reuse2_deferred", 1.0),
        "v2_designs_released": count_attr(
            DESIGN_TYPE, "reuse2_released", 1.0),
        "v2_diagnoses_explicit_deferral": count_attr(
            DIAG_TYPE, "v2_method_guided_deferral", 1.0),
    }


__all__ = [
    "DECISION_TYPE", "PROBLEM_TYPE", "DESIGN_TYPE", "METHOD_TYPE",
    "OBS_TYPE", "DIAG_TYPE", "REQUEST_TYPE", "SOURCE_TYPE", "PLAN_TYPE",
    "OP_TYPE", "CALIB_TYPE", "GUARD_TYPE", "SCORING_TYPE",
    "decision_rows", "method_rows", "problem_rows", "design_rows",
    "diagnosis_rows", "observation_rows", "request_rows", "plan_rows",
    "counts",
]
