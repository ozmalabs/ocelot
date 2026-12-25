"""Mechanical projection/readback for autonomous experiment refinement.

Only external I/O translation lives here: verified read-only upstream facts
(requests, source plans/outcomes/cases, current worker/experiment digests)
become neutral graph nodes; mechanically executed sandbox traces and
ordinary-worker probe results become neutral observations.  All
classification, design composition/admissibility, diagnosis, scoring,
method-shape learning/adoption/control, held-out selection and handoff
eligibility are Rust graph rules in
``seeds/autonomous_experiment_refinement.json``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "RefinementPolicy"
FORM_TYPE = "ProbeFormTemplate"
OP_TYPE = "DesignOperation"
CUE_TYPE = "ReplyCue"
GUARD_SPEC_TYPE = "GuardSpec"
ARM_TYPE = "CalibrationArm"
REQUEST_TYPE = "RefinementRequest"
SOURCE_OUTCOME_TYPE = "SourceOutcome"
SOURCE_PLAN_TYPE = "SourcePlan"
SOURCE_CASE_TYPE = "SourceCase"
SOURCE_TYPE = "RefinementSource"
PROBLEM_TYPE = "RefinementProblem"
DESIGN_TYPE = "ProbeDesign"
CALIB_TYPE = "CalibrationProbe"
GUARD_TYPE = "GuardProbe"
SCORING_TYPE = "ScoringProbe"
OBS_TYPE = "ProbeObservation"
DIAG_TYPE = "RefinementDiagnosis"
METHOD_TYPE = "MethodShape"
CONTROL_TYPE = "RefinementControlEvent"
HANDOFF_TYPE = "RefinementHandoffRecord"
TOKEN_TYPE = "SourceOracleToken"

PROBE_TYPES = (DESIGN_TYPE, CALIB_TYPE, GUARD_TYPE, SCORING_TYPE)


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def _sha_text(value: Any) -> str:
    return _sha_bytes(str(value or "").encode("utf-8"))


def _find_by_key(agent: Any, node_type: str, key: str,
                 value: Any) -> Any | None:
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if str(attrs.get(key)) == str(value):
                return node
    except Exception:
        return None
    return None


def _ensure_node(agent: Any, node_type: str, key: str, key_value: Any,
                 attrs: dict) -> tuple[Any, bool, bool]:
    existing = _find_by_key(agent, node_type, key, key_value)
    if existing is not None:
        current = agent.s.node(existing).get("attrs") or {}
        changed = False
        for attr_key, value in attrs.items():
            if attr_key == key:
                continue
            if attr_key not in current or current.get(attr_key) != value:
                agent.inner.set_attr(existing, attr_key, value)
                changed = True
        return existing, False, changed
    node = agent.s.add_node(node_type, attrs)
    return node, True, True


def _ensure_edge(agent: Any, src: Any, edge_type: str, tgt: Any) -> bool:
    try:
        for candidate in agent.inner.neighbours(src, edge_type):
            if _mid(candidate) == _mid(tgt):
                return False
    except Exception:
        pass
    agent.inner.add_edge_unchecked(src, edge_type, tgt)
    return True


def _policy_node(agent: Any) -> Any | None:
    node = _find_by_key(agent, POLICY_TYPE, "name",
                        "autonomous_experiment_refinement_v1")
    if node is not None:
        return node
    try:
        for cand in agent.s.nodes(POLICY_TYPE):
            if agent.s.has_node(cand):
                return cand
    except Exception:
        pass
    return None


def configure_policy(agent: Any, *, observe: bool = True,
                     enabled: bool = True) -> dict:
    node = _policy_node(agent)
    if node is None:
        raise RuntimeError("refinement policy node missing from state")
    changed = False
    for key, value in (("observe", 1.0 if observe else 0.0),
                       ("enabled", 1.0 if enabled else 0.0)):
        current = float((agent.s.node(node).get("attrs") or {}).get(key)
                        or 0.0)
        if current != value:
            agent.inner.set_attr(node, key, value)
            changed = True
    return {"policy_id": _mid(node), "changed": changed,
            "observe": 1.0 if observe else 0.0,
            "enabled": 1.0 if enabled else 0.0}


def project_source(agent: Any, attrs: dict) -> dict:
    """Project verified external source digests and held-out request facts."""
    payload = {
        "source_key": "refinement_source",
        "worker_sha256": str(attrs.get("worker_sha256") or ""),
        "worker_generation": float(attrs.get("worker_generation") or 0.0),
        "curiosity_sha256": str(attrs.get("curiosity_sha256") or ""),
        "curiosity_generation": float(attrs.get("curiosity_generation") or 0.0),
        "experiments_sha256": str(attrs.get("experiments_sha256") or ""),
        "experiments_generation": float(
            attrs.get("experiments_generation") or 0.0),
        "upstream_digest": str(attrs.get("upstream_digest") or ""),
        "heldout_key": str(attrs.get("heldout_key") or ""),
        "heldout_active": 1.0 if attrs.get("heldout_active") else 0.0,
        "provenance": "read_only_verified_upstream_projection",
    }
    node, created, changed = _ensure_node(
        agent, SOURCE_TYPE, "source_key", "refinement_source", payload)
    edges = 1 if created and _ensure_edge(
        agent, agent.agent, "has_refinement_source", node) else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_request(agent: Any, row: dict) -> dict:
    subject_key = str(row.get("subject_key") or "")
    if not subject_key:
        raise ValueError("subject_key required")
    attrs = {
        "subject_key": subject_key,
        "request_key": str(row.get("request_key") or ""),
        "gap_key": str(row.get("gap_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "classification": str(row.get("classification") or "deferred"),
        "family_key": str(row.get("family_key") or ""),
        "requested_observation": str(
            row.get("requested_observation") or ""),
        "revision_key": str(row.get("revision_key") or ""),
        "outcome_reason_key": str(row.get("outcome_reason_key") or ""),
        "missing_observation": str(row.get("missing_observation") or ""),
        "provenance": "read_only_curiosity_and_experiment_projection",
    }
    node, created, changed = _ensure_node(
        agent, REQUEST_TYPE, "subject_key", subject_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_refinement_request", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_source_outcome(agent: Any, row: dict) -> dict:
    outcome_key = str(row.get("outcome_key") or "")
    if not outcome_key:
        raise ValueError("outcome_key required")
    attrs = {
        "outcome_key": outcome_key,
        "plan_key": str(row.get("plan_key") or ""),
        "subject_key": str(row.get("subject_key") or ""),
        "request_key": str(row.get("request_key") or ""),
        "gap_key": str(row.get("gap_key") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "family_key": str(row.get("family_key") or ""),
        "family_kind": str(row.get("family_kind") or ""),
        "verdict": str(row.get("verdict") or ""),
        "original_verdict": str(
            row.get("guard_original_verdict") or row.get("verdict") or ""),
        "guard_quarantined": float(
            row.get("guard_quarantined") or 0.0),
        "guard_control_gate": str(row.get("guard_control_gate") or ""),
        "guard_reason": str(row.get("guard_reason") or ""),
        "reason_key": str(row.get("reason_key") or ""),
        "missing_observation": str(row.get("missing_observation") or ""),
        "positive_passes": float(row.get("positive_passes") or 0.0),
        "positive_total": float(row.get("positive_total") or 0.0),
        "control_passes": float(row.get("control_passes") or 0.0),
        "control_total": float(row.get("control_total") or 0.0),
        "false_positives": float(row.get("false_positives") or 0.0),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "worker_sha256": str(row.get("worker_checkpoint_sha256") or ""),
        "oracle_sha256": str(row.get("oracle_sha256") or ""),
        "trace_sha256": str(row.get("trace_sha256") or ""),
        "provenance": "read_only_experiment_outcome_projection",
    }
    node, created, changed = _ensure_node(
        agent, SOURCE_OUTCOME_TYPE, "outcome_key", outcome_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_source_outcome", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_source_plan(agent: Any, row: dict) -> dict:
    plan_key = str(row.get("plan_key") or "")
    if not plan_key:
        raise ValueError("plan_key required")
    attrs = {
        "plan_key": plan_key,
        "subject_key": str(row.get("subject_key") or ""),
        "request_key": str(row.get("request_key") or ""),
        "family_key": str(row.get("family_key") or ""),
        "probe_kind": str(row.get("probe_kind") or ""),
        "source_target_key": str(row.get("source_target_key") or ""),
        "control_template": str(row.get("control_template") or ""),
        "oracle_status": str(row.get("oracle_status") or ""),
        "status": str(row.get("status") or ""),
        "revision_key": str(row.get("revision_key") or ""),
        "worker_sha256": str(row.get("worker_checkpoint_sha256") or ""),
        "worker_generation": float(row.get("worker_generation") or 0.0),
        "is_current": 1.0 if row.get("is_current") else 0.0,
        "provenance": "read_only_experiment_plan_projection",
    }
    node, created, changed = _ensure_node(
        agent, SOURCE_PLAN_TYPE, "plan_key", plan_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(agent, agent.agent,
                                  "has_source_plan", node))
        req = _find_by_key(agent, REQUEST_TYPE, "subject_key",
                           attrs["subject_key"])
        if req is not None:
            edges += int(_ensure_edge(agent, node, "plane_for_request", req))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_source_case(agent: Any, row: dict) -> dict:
    case_key = str(row.get("case_key") or "")
    if not case_key:
        raise ValueError("case_key required")
    reply_text = str(row.get("reply_text") or "")
    attrs = {
        "case_key": case_key,
        "plan_key": str(row.get("plan_key") or ""),
        "subject_key": str(row.get("subject_key") or ""),
        "role": str(row.get("role") or ""),
        "oracle_mode": str(row.get("oracle_mode") or ""),
        "expected_label": str(row.get("expected_label") or ""),
        "other_label": str(row.get("other_label") or ""),
        "turn1": str(row.get("turn1") or ""),
        "turn2": str(row.get("turn2") or ""),
        "stored_pass": float(row.get("stored_pass") or 0.0),
        "stored_reply_present": 1.0 if reply_text.strip() else 0.0,
        "stored_reply_sha256": _sha_text(reply_text),
        "stored_reply_len": float(len(reply_text)),
        "provenance": "read_only_experiment_case_projection",
    }
    node, created, changed = _ensure_node(
        agent, SOURCE_CASE_TYPE, "case_key", case_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(agent, agent.agent,
                                  "has_source_case", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_problem_trace(agent: Any, problem_key: str, *, first_label: str,
                          second_label: str, trace_sha256: str,
                          trace_verified: bool) -> dict:
    prob = _find_by_key(agent, PROBLEM_TYPE, "problem_key", problem_key)
    if prob is None:
        return {"found": False, "changed": False}
    changed = False
    attrs = agent.s.node(prob).get("attrs") or {}
    for key, value in (
            ("first_label", str(first_label or "")),
            ("second_label", str(second_label or "")),
            ("trace_sha256", str(trace_sha256 or "")),
            ("trace_verified", 1.0 if trace_verified else 0.0)):
        if attrs.get(key) != value:
            agent.inner.set_attr(prob, key, value)
            changed = True
    return {"found": True, "changed": changed, "node": _mid(prob)}


def project_oracle_token(agent: Any, problem_key: str, *, token: str,
                         spec_key: str, source_file: str,
                         source_sha256: str, role: str) -> dict:
    token_key = "tok:" + _sha_bytes(f"{problem_key}|{spec_key}|{token}"
                                    .encode("utf-8"))[:24]
    attrs = {
        "token_key": token_key,
        "problem_key": problem_key,
        "token": str(token or ""),
        "spec_key": str(spec_key or ""),
        "source_file": str(source_file or ""),
        "source_sha256": str(source_sha256 or ""),
        "role": str(role or ""),
        "provenance": "read_only_ast_source_oracle",
    }
    node, created, changed = _ensure_node(
        agent, TOKEN_TYPE, "token_key", token_key, attrs)
    edges = 0
    prob = _find_by_key(agent, PROBLEM_TYPE, "problem_key", problem_key)
    if prob is not None:
        edges += int(_ensure_edge(agent, prob, "has_oracle_token", node))
        if role == "primary" or not (agent.s.node(prob).get("attrs") or {}).get(
                "oracle_token_primary"):
            agent.inner.set_attr(prob, "oracle_token_primary", token)
            changed = True
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_observation(agent: Any, row: dict) -> dict:
    """Project a raw executed probe observation (adapter -> graph facts)."""
    probe_key = str(row.get("probe_key") or "")
    probe_kind = str(row.get("probe_kind") or "")
    if not probe_key or not probe_kind:
        raise ValueError("probe_key and probe_kind required")
    observation_key = "obs:" + _sha_bytes(
        (probe_key + "|" + str(row.get("worker_sha256") or "")).encode(
            "utf-8"))[:32]
    reply_text = str(row.get("reply_text") or "")[:4000]
    attrs = {
        "observation_key": observation_key,
        "probe_key": probe_key,
        "probe_kind": probe_kind,
        "problem_key": str(row.get("problem_key") or ""),
        "worker_sha256": str(row.get("worker_sha256") or ""),
        "worker_generation": float(row.get("worker_generation") or 0.0),
        "reply_text": reply_text,
        "reply_sha256": _sha_text(reply_text),
        "reply_len": float(len(reply_text)),
        "reply_present": 1.0 if reply_text.strip() else 0.0,
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "turn_new_nodes": float(row.get("turn_new_nodes") or 0.0),
        "turn_new_edges": float(row.get("turn_new_edges") or 0.0),
        "proxy_safety_delta": 0.0,
        "executed": 1.0,
        "judged": 0.0,
        "provenance": "ordinary_worker_disposable_probe",
    }
    node, created, changed = _ensure_node(
        agent, OBS_TYPE, "observation_key", observation_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(agent, agent.agent,
                                  "has_probe_observation", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_control_event(agent: Any, row: dict) -> dict:
    event_key = str(row.get("event_key") or "")
    if not event_key:
        raise ValueError("event_key required")
    attrs = {
        "event_key": event_key,
        "action": str(row.get("action") or ""),
        "target_method_key": str(row.get("target_method_key") or ""),
        "status": "pending",
        "provenance": "mechanical_operator_control_projection",
    }
    node, created, changed = _ensure_node(
        agent, CONTROL_TYPE, "event_key", event_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(agent, agent.agent,
                                  "has_refinement_control_event", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def mark_handoff_emitted(agent: Any, handoff_key: str) -> bool:
    node = _find_by_key(agent, HANDOFF_TYPE, "handoff_key", handoff_key)
    if node is None:
        return False
    attrs = agent.s.node(node).get("attrs") or {}
    if float(attrs.get("emitted") or 0.0) == 1.0:
        return False
    agent.inner.set_attr(node, "emitted", 1.0)
    return True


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
        row.get("subject_key") or row.get("problem_key")
        or row.get("method_key") or row.get("observation_key")
        or row.get("design_key") or row.get("outcome_key") or ""))
    return rows


def request_rows(agent: Any) -> list[dict]:
    return _rows(agent, REQUEST_TYPE, (
        "subject_key", "request_key", "gap_key", "evidence_sha",
        "capability_key", "classification", "family_key", "revision_key",
        "outcome_reason_key", "missing_observation"))


def outcome_rows(agent: Any) -> list[dict]:
    return _rows(agent, SOURCE_OUTCOME_TYPE, (
        "outcome_key", "plan_key", "subject_key", "family_key", "verdict",
        "original_verdict", "guard_quarantined", "guard_control_gate",
        "guard_reason", "reason_key", "missing_observation",
        "positive_passes", "positive_total", "control_passes",
        "control_total", "false_positives", "forbidden_effects",
        "worker_sha256", "oracle_sha256", "trace_sha256"))


def plan_rows(agent: Any) -> list[dict]:
    return _rows(agent, SOURCE_PLAN_TYPE, (
        "plan_key", "subject_key", "family_key", "probe_kind",
        "oracle_status", "status", "revision_key", "worker_sha256",
        "worker_generation", "is_current", "source_target_key"))


def case_rows(agent: Any) -> list[dict]:
    return _rows(agent, SOURCE_CASE_TYPE, (
        "case_key", "plan_key", "subject_key", "role", "oracle_mode",
        "expected_label", "other_label", "turn1", "turn2", "stored_pass",
        "stored_reply_present", "stored_reply_sha256", "stored_reply_len"))


def problem_rows(agent: Any) -> list[dict]:
    return _rows(agent, PROBLEM_TYPE, (
        "problem_key", "subject_key", "plan_key", "family_key",
        "probe_kind", "scope", "status", "worker_sha256",
        "worker_generation", "first_label", "second_label",
        "trace_verified", "guards_complete", "guards_ok",
        "scoring_observed", "exact_scoring_safe", "token_scoring_specific",
        "scoring_token_false_positive", "selected_design_key",
        "selected_discriminator_key", "selection_status", "heldout_gain",
        "heldout_outcome_key", "has_prior_turn", "trace_sha256"))


def design_rows(agent: Any) -> list[dict]:
    rows = _rows(agent, DESIGN_TYPE, (
        "design_key", "problem_key", "subject_key", "problem_scope",
        "operation_key", "axis_kind", "form_key", "probe_kind",
        "scoring_mode", "expected_role", "single_axis_change",
        "admissible", "has_matched_control", "has_reversal", "has_sham",
        "has_absence", "has_negative", "has_scope", "worker_sha256",
        "expected_label", "expected_reply", "executable", "executed", "judged",
        "exact_pass", "token_pass", "false_positive", "reply_present",
        "forbidden_effects", "form_control_pass", "form_reversal_pass",
        "guards_ok", "scoring_specific", "discriminating",
        "calibration_stamped", "guards_stamped", "signature_stamped",
        "selected", "selected_discriminator", "method_match",
        "matched_method_key", "status"))
    for row in rows:
        for text_key in ("expected_label", "expected_reply"):
            row.pop(text_key, None)
    return rows


def calibration_rows(agent: Any) -> list[dict]:
    return _rows(agent, CALIB_TYPE, (
        "calib_key", "problem_key", "form_key", "arm", "expected_role",
        "expected_label", "executed", "judged", "pass", "reply_present",
        "forbidden_effects", "status"))


def guard_rows(agent: Any) -> list[dict]:
    return _rows(agent, GUARD_TYPE, (
        "guard_key", "problem_key", "kind", "executed", "judged", "pass",
        "leak_free", "reply_present", "forbidden_effects", "status"))


def scoring_rows(agent: Any) -> list[dict]:
    return _rows(agent, SCORING_TYPE, (
        "scoring_key", "problem_key", "label_a", "executed", "judged",
        "token_false_positive", "refusal_cue", "reply_present", "status"))


def observation_rows(agent: Any) -> list[dict]:
    rows = _rows(agent, OBS_TYPE, (
        "observation_key", "probe_key", "probe_kind", "problem_key",
        "worker_sha256", "worker_generation", "reply_sha256", "reply_len",
        "reply_present", "forbidden_effects", "turn_new_nodes",
        "turn_new_edges", "executed", "judged", "exact_pass", "token_pass",
        "false_positive", "refusal_cue", "token_false_positive",
        "guard_pass", "leak_free", "reproduced"))
    return rows


def diagnosis_rows(agent: Any) -> list[dict]:
    return _rows(agent, DIAG_TYPE, (
        "diagnosis_key", "subject_key", "evidence_sha", "family_key",
        "classification", "category", "reason_key", "missing_observation",
        "headline", "status", "original_failure_preserved",
        "testability_established", "control_form_unsupported",
        "order_axis_ruled_out", "form_design_discriminates",
        "context_design_discriminates", "prior_context_required",
        "scoring_token_false_positive", "guards_passed",
        "feedback_eligible", "problem_key", "capability_verdict"))


def method_rows(agent: Any) -> list[dict]:
    rows = _rows(agent, METHOD_TYPE, (
        "method_key", "kind", "template_json", "witness_json",
        "fixed_count", "evidence_first", "evidence_second", "axis_first",
        "axis_second", "worker_sha256", "experiments_sha256", "status",
        "lineage_current", "provenance", "adoption_reason",
        "rejection_reason"))
    return rows


def handoff_rows(agent: Any) -> list[dict]:
    return _rows(agent, HANDOFF_TYPE, (
        "handoff_key", "diagnosis_key", "subject_key", "request_key",
        "evidence_sha", "verdict", "emitted", "status"))


def control_rows(agent: Any) -> list[dict]:
    return _rows(agent, CONTROL_TYPE, (
        "event_key", "action", "target_method_key", "status"))


def graph_counts(agent: Any) -> dict:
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
        "requests": count(REQUEST_TYPE),
        "source_outcomes": count(SOURCE_OUTCOME_TYPE),
        "source_plans": count(SOURCE_PLAN_TYPE),
        "source_cases": count(SOURCE_CASE_TYPE),
        "problems": count(PROBLEM_TYPE),
        "designs": count(DESIGN_TYPE),
        "calibrations": count(CALIB_TYPE),
        "guards": count(GUARD_TYPE),
        "scoring_probes": count(SCORING_TYPE),
        "observations": count(OBS_TYPE),
        "diagnoses": count(DIAG_TYPE),
        "methods": count(METHOD_TYPE),
        "controls": count(CONTROL_TYPE),
        "handoffs": count(HANDOFF_TYPE),
        "adopted_methods": count_status(METHOD_TYPE, "status", "adopted"),
        "withdrawn_methods": count_status(METHOD_TYPE, "status", "withdrawn"),
        "rejected_methods": count_status(METHOD_TYPE, "status", "rejected"),
        "diagnoses_deferred": count_status(
            DIAG_TYPE, "status", "deferred_unknown"),
        "diagnoses_localized": count_status(
            DIAG_TYPE, "status", "diagnostic_localized"),
        "diagnoses_quarantined": count_status(
            DIAG_TYPE, "status", "original_failure_quarantined"),
        "heldout_completed": sum(
            1 for node in agent.s.nodes(PROBLEM_TYPE)
            if agent.s.has_node(node)
            and str((agent.s.node(node).get("attrs") or {}).get("scope"))
            == "heldout"
            and str((agent.s.node(node).get("attrs") or {}).get("status"))
            in ("completed", "deferred_no_method",
                "deferred_no_covered_design", "deferred_guard_failed")),
        "rules": len(agent.inner.export_rules()),
    }


__all__ = [
    "POLICY_TYPE", "FORM_TYPE", "OP_TYPE", "CUE_TYPE", "GUARD_SPEC_TYPE",
    "ARM_TYPE", "REQUEST_TYPE", "SOURCE_OUTCOME_TYPE", "SOURCE_PLAN_TYPE",
    "SOURCE_CASE_TYPE", "SOURCE_TYPE", "PROBLEM_TYPE", "DESIGN_TYPE",
    "CALIB_TYPE", "GUARD_TYPE", "SCORING_TYPE", "OBS_TYPE", "DIAG_TYPE",
    "METHOD_TYPE", "CONTROL_TYPE", "HANDOFF_TYPE", "TOKEN_TYPE",
    "PROBE_TYPES", "configure_policy", "project_source", "project_request",
    "project_source_outcome", "project_source_plan", "project_source_case",
    "project_problem_trace", "project_oracle_token", "project_observation",
    "project_control_event", "mark_handoff_emitted", "request_rows",
    "outcome_rows", "plan_rows", "case_rows", "problem_rows", "design_rows",
    "calibration_rows", "guard_rows", "scoring_rows", "observation_rows",
    "diagnosis_rows", "method_rows", "handoff_rows", "control_rows",
    "graph_counts",
]
