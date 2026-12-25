"""Mechanical readback for additive live method reuse (no decisions).

All selection, disjoint-evidence, gating, deferral, reopen and finalization
logic lives in Rust graph rules emitted by
``tools/build_autonomous_experiment_refinement_live_reuse_seed.py`` and loaded
by ``scripts/ocelot_experiment_refinement_live_reuse_migrate.py``.  This
module only reads graph rows back for status/reporting.
"""
from __future__ import annotations

from typing import Any

DECISION_TYPE = "LiveReuseDecision"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
METHOD_TYPE = "MethodShape"
OBS_TYPE = "ProbeObservation"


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
        row.get("decision_key") or row.get("problem_key")
        or row.get("design_key") or ""))
    return rows


def decision_rows(agent: Any) -> list[dict]:
    return _rows(agent, DECISION_TYPE, (
        "decision_key", "problem_key", "subject_key", "plan_key",
        "design_key", "operation_key", "method_key", "method_status",
        "method_fixed_count", "evidence_first", "evidence_second",
        "disjoint_evidence", "response_free_pre_measurement", "phase",
        "selection_basis", "design_observations_at_selection",
        "calibration_cost_probes", "guard_cost_probes",
        "scoring_cost_probes", "design_candidates_total",
        "matched_candidates", "status", "provenance"))


def live_reuse_problem_rows(agent: Any) -> list[dict]:
    return _rows(agent, PROBLEM_TYPE, (
        "problem_key", "subject_key", "plan_key", "family_key",
        "probe_kind", "scope", "status", "worker_sha256",
        "worker_generation", "trace_verified", "guards_complete",
        "guards_ok", "scoring_observed", "scoring_token_false_positive",
        "selection_status", "selected_design_key", "selected_discriminator_key",
        "live_reuse_status", "live_reuse_method_key",
        "live_reuse_outcome_key", "live_reuse_gain"))


def live_reuse_design_rows(agent: Any) -> list[dict]:
    return _rows(agent, DESIGN_TYPE, (
        "design_key", "problem_key", "subject_key", "problem_scope",
        "operation_key", "axis_kind", "form_key", "probe_kind",
        "scoring_mode", "worker_sha256", "live_reuse_gated",
        "live_reuse_gate_reason", "signature_stamped", "method_match",
        "matched_method_key", "live_reuse_match_reason", "selected",
        "live_reuse_selected", "live_reuse_deferred", "executable",
        "executed", "judged", "exact_pass", "token_pass", "false_positive",
        "reply_present", "forbidden_effects", "form_control_pass",
        "form_reversal_pass", "guards_ok", "scoring_specific",
        "discriminating", "selected_discriminator", "status"))


def method_rows(agent: Any) -> list[dict]:
    return _rows(agent, METHOD_TYPE, (
        "method_key", "kind", "status", "fixed_count", "lineage_current",
        "worker_sha256", "experiments_sha256", "evidence_first",
        "evidence_second", "axis_first", "axis_second", "provenance",
        "adoption_reason", "rejection_reason"))


def observation_rows(agent: Any) -> list[dict]:
    return _rows(agent, OBS_TYPE, (
        "observation_key", "probe_key", "probe_kind", "problem_key",
        "worker_sha256", "worker_generation", "reply_sha256", "reply_len",
        "reply_present", "forbidden_effects", "executed", "judged",
        "exact_pass", "token_pass", "false_positive", "refusal_cue",
        "token_false_positive", "guard_pass", "leak_free", "reproduced"))


def counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    def count_status(kind: str, key: str, value: str) -> int:
        try:
            return sum(
                1 for node in agent.s.nodes(kind)
                if agent.s.has_node(node)
                and str((agent.s.node(node).get("attrs") or {}).get(key))
                == value)
        except Exception:
            return 0

    return {
        "live_reuse_decisions": count(DECISION_TYPE),
        "live_reuse_chosen": count_status(DECISION_TYPE, "status", "chosen"),
        "problems_deferred_no_method": count_status(
            PROBLEM_TYPE, "live_reuse_status", "deferred_no_method"),
        "problems_deferred_no_covered_design": count_status(
            PROBLEM_TYPE, "live_reuse_status",
            "deferred_no_covered_design"),
        "problems_deferred_guard_failure": count_status(
            PROBLEM_TYPE, "live_reuse_status", "deferred_guard_failure"),
        "problems_method_selected": count_status(
            PROBLEM_TYPE, "live_reuse_status", "method_selected"),
        "problems_live_reuse_completed": count_status(
            PROBLEM_TYPE, "live_reuse_status", "completed"),
        "designs_deferred_unselected": count_status(
            DESIGN_TYPE, "status", "deferred_unselected_by_method"),
        "rules": len(agent.inner.export_rules()),
    }


__all__ = [
    "DECISION_TYPE", "PROBLEM_TYPE", "DESIGN_TYPE", "METHOD_TYPE", "OBS_TYPE",
    "decision_rows", "live_reuse_problem_rows", "live_reuse_design_rows",
    "method_rows", "observation_rows", "counts",
]
