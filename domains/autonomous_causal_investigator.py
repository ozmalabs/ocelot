"""Mechanical projection and privacy-safe readback for the causal investigator.

Only external I/O translation lives here: verified read-only facts from the
experiment/curiosity/worker states, fresh disposable-fork observations,
stage-lineage facts, intervention outcomes, validation observations and
operator control events are projected as neutral graph nodes.  Every audit,
hypothesis, causal attribution, retention, proposal, scoring, adoption and
withdrawal/restoration decision lives in Rust graph rules in
``seeds/autonomous_causal_investigator.json``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "CausalPolicy"
PRIOR_FINDING_TYPE = "CausalPriorFinding"
PRIOR_CASE_TYPE = "CausalPriorCase"
SOURCE_FACT_TYPE = "CausalSourceFact"
CASE_TYPE = "CausalCase"
STAGE_FACT_TYPE = "CausalStageFact"
HYPOTHESIS_TYPE = "CausalHypothesis"
INTERVENTION_TYPE = "CausalIntervention"
FINDING_TYPE = "CausalCauseFinding"
RETAINED_TYPE = "CausalRetainedCase"
PROPOSAL_TYPE = "CausalRepairProposal"
VALIDATION_RESULT_TYPE = "CausalValidationResult"
VALIDATION_SCORE_TYPE = "CausalValidationScore"
VALIDATION_RUN_TYPE = "CausalValidationRun"
ADOPTED_TYPE = "CausalAdoptedRepair"
CONTROL_EVENT_TYPE = "CausalControlEvent"
NEXT_ACTION_TYPE = "CausalNextAction"
TEMPLATE_TYPE = "CausalRepairTemplate"
RUN_TYPE = "CausalRun"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _sha_text(value: Any) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


def _sha_obj(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")).hexdigest()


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


def configure_policy(agent: Any, *, observe: bool = True,
                     enabled: bool = True) -> dict:
    node = None
    for candidate in agent.s.nodes(POLICY_TYPE):
        if agent.s.has_node(candidate):
            node = candidate
            break
    if node is None:
        raise RuntimeError("causal policy node missing from state")
    changed = False
    for key, value in (("observe", 1.0 if observe else 0.0),
                       ("enabled", 1.0 if enabled else 0.0)):
        current = float((agent.s.node(node).get("attrs") or {}).get(
            key) or 0.0)
        if current != value:
            agent.inner.set_attr(node, key, value)
            changed = True
    return {"policy_id": _mid(node), "changed": changed,
            "observe": 1.0 if observe else 0.0,
            "enabled": 1.0 if enabled else 0.0}


def project_prior_finding(agent: Any, row: dict) -> dict:
    key = str(row.get("finding_key") or "")
    if not key:
        raise ValueError("finding_key required")
    attrs = {
        "finding_key": key,
        "subject_key": str(row.get("subject_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "request_key": str(row.get("request_key") or ""),
        "gap_key": str(row.get("gap_key") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "family_key": str(row.get("family_key") or ""),
        "verdict": str(row.get("verdict") or ""),
        "positive_passes": float(row.get("positive_passes") or 0.0),
        "positive_total": float(row.get("positive_total") or 0.0),
        "control_passes": float(row.get("control_passes") or 0.0),
        "control_total": float(row.get("control_total") or 0.0),
        "controls_present": float(row.get("controls_present") or 0.0),
        "false_positives": float(row.get("false_positives") or 0.0),
        "handoff_key": str(row.get("handoff_key") or ""),
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "oracle_sha256": str(row.get("oracle_sha256") or ""),
        "trace_sha256": str(row.get("trace_sha256") or ""),
        "audit_status": "pending",
        "trusted": 0.0,
        "corrected_verdict": "",
        "corrected_reason": "",
        "provenance": "read_only_experiments_state_projection",
    }
    node, created, changed = _ensure_node(
        agent, PRIOR_FINDING_TYPE, "finding_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_prior_finding", node)) if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_prior_case(agent: Any, row: dict) -> dict:
    key = str(row.get("prior_case_key") or "")
    if not key:
        raise ValueError("prior_case_key required")
    attrs = {
        "prior_case_key": key,
        "finding_key": str(row.get("finding_key") or ""),
        "case_key": str(row.get("case_key") or ""),
        "family_key": str(row.get("family_key") or ""),
        "role": str(row.get("role") or ""),
        "oracle_role": str(row.get("oracle_role") or ""),
        "oracle_mode": str(row.get("oracle_mode") or ""),
        "pass": float(row.get("pass") or 0.0),
        "judged": float(row.get("judged") or 0.0),
        "oracle_covered": float(row.get("oracle_covered") or 0.0),
        "reply_present": float(row.get("reply_present") or 0.0),
        "reply_len": int(row.get("reply_len") or 0),
        "reply_sha256": str(row.get("reply_sha256") or ""),
        "expected_label_sha256": str(
            row.get("expected_label_sha256") or ""),
        "other_label_sha256": str(row.get("other_label_sha256") or ""),
        "turn1_sha256": str(row.get("turn1_sha256") or ""),
        "turn2_sha256": str(row.get("turn2_sha256") or ""),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "provenance": "read_only_experiments_case_projection",
    }
    node, created, changed = _ensure_node(
        agent, PRIOR_CASE_TYPE, "prior_case_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_prior_case", node))
    finding = _find_by_key(
        agent, PRIOR_FINDING_TYPE, "finding_key",
        str(row.get("finding_key") or ""))
    if finding is not None:
        edges += int(_ensure_edge(
            agent, node, "belongs_to_finding", finding))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_source_fact(agent: Any, row: dict) -> dict:
    key = str(row.get("fact_key") or "")
    if not key:
        raise ValueError("fact_key required")
    attrs = {
        "fact_key": key,
        "kind": str(row.get("kind") or ""),
        "file": str(row.get("file") or ""),
        "file_sha256": str(row.get("file_sha256") or ""),
        "symbol": str(row.get("symbol") or ""),
        "symbol_sha256": str(row.get("symbol_sha256") or ""),
        "value": str(row.get("value") or ""),
        "provenance": "read_only_source_audit",
    }
    node, created, changed = _ensure_node(
        agent, SOURCE_FACT_TYPE, "fact_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_source_fact", node)) if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_case(agent: Any, row: dict) -> dict:
    key = str(row.get("case_key") or "")
    if not key:
        raise ValueError("case_key required")
    attrs = {
        "case_key": key,
        "subject_key": str(row.get("subject_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "request_key": str(row.get("request_key") or ""),
        "gap_key": str(row.get("gap_key") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "family_key": str(row.get("family_key") or ""),
        "prior_finding_key": str(row.get("prior_finding_key") or ""),
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "worker_generation": int(row.get("worker_generation") or 0),
        "evidence_digest": str(row.get("evidence_digest") or ""),
        "evidence_text": str(row.get("evidence_text") or ""),
        "shape_temporal_pair": float(row.get("shape_temporal_pair") or 0.0),
        "shape_context_followup": float(
            row.get("shape_context_followup") or 0.0),
        "shape_source_request": float(
            row.get("shape_source_request") or 0.0),
        "source_consumer_count": int(row.get("source_consumer_count") or 0),
        "prior_context_count": int(row.get("prior_context_count") or 0),
        "consumer_present": float(row.get("consumer_present") or 0.0),
        "competing_plan_present": float(
            row.get("competing_plan_present") or 0.0),
        "observation_count": int(row.get("observation_count") or 0),
        "parse_intent": str(row.get("parse_intent") or ""),
        "parse_kind": str(row.get("parse_kind") or ""),
        "parse_dispatch_path": str(row.get("parse_dispatch_path") or ""),
        "route": str(row.get("route") or ""),
        "reply_present": float(row.get("reply_present") or 0.0),
        "reply_len": int(row.get("reply_len") or 0),
        "reply_sha256": str(row.get("reply_sha256") or ""),
        "release_ok": float(row.get("release_ok") or 0.0),
        "provenance": "fresh_disposable_worker_fork",
    }
    node, created, changed = _ensure_node(
        agent, CASE_TYPE, "case_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_case", node))
    prior = _find_by_key(
        agent, PRIOR_FINDING_TYPE, "finding_key",
        str(row.get("prior_finding_key") or ""))
    if prior is not None:
        edges += int(_ensure_edge(
            agent, node, "from_prior_finding", prior))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_stage_fact(agent: Any, row: dict) -> dict:
    key = str(row.get("stage_fact_key") or "")
    if not key:
        raise ValueError("stage_fact_key required")
    attrs = {
        "stage_fact_key": key,
        "case_key": str(row.get("case_key") or ""),
        "stage": str(row.get("stage") or ""),
        "fact": str(row.get("fact") or ""),
        "value_kind": str(row.get("value_kind") or ""),
        "value": str(row.get("value") or ""),
        "provenance": "disposable_fork_stage_lineage",
    }
    node, created, changed = _ensure_node(
        agent, STAGE_FACT_TYPE, "stage_fact_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_stage_fact", node))
    case = _find_by_key(agent, CASE_TYPE, "case_key",
                        str(row.get("case_key") or ""))
    if case is not None:
        edges += int(_ensure_edge(
            agent, case, "has_stage_fact", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_intervention(agent: Any, row: dict) -> dict:
    key = str(row.get("intervention_key") or "")
    if not key:
        raise ValueError("intervention_key required")
    attrs = {
        "intervention_key": key,
        "hypothesis_key": str(row.get("hypothesis_key") or ""),
        "case_key": str(row.get("case_key") or ""),
        "cause_key": str(row.get("cause_key") or ""),
        "trial_kind": str(row.get("trial_kind") or ""),
        "fresh": float(row.get("fresh") or 0.0),
        "independent": float(row.get("independent") or 0.0),
        "rescue_flag": float(row.get("rescue_flag") or 0.0),
        "reversal_flag": float(row.get("reversal_flag") or 0.0),
        "positive_pass": float(row.get("positive_pass") or 0.0),
        "positive_fail": float(row.get("positive_fail") or 0.0),
        "sham_total": float(row.get("sham_total") or 0.0),
        "sham_success": float(row.get("sham_success") or 0.0),
        "wrong_total": float(row.get("wrong_total") or 0.0),
        "wrong_success": float(row.get("wrong_success") or 0.0),
        "negative_preserved": float(row.get("negative_preserved") or 0.0),
        "negative_regressed": float(row.get("negative_regressed") or 0.0),
        "isolation_pass": float(row.get("isolation_pass") or 0.0),
        "isolation_leak": float(row.get("isolation_leak") or 0.0),
        "retention_pass": float(row.get("retention_pass") or 0.0),
        "retention_fail": float(row.get("retention_fail") or 0.0),
        "outcome": str(row.get("outcome") or ""),
        "detail_sha256": str(row.get("detail_sha256") or ""),
        "provenance": str(
            row.get("provenance") or "controlled_graph_intervention_trial"),
    }
    node, created, changed = _ensure_node(
        agent, INTERVENTION_TYPE, "intervention_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_intervention", node))
    hyp = _find_by_key(agent, HYPOTHESIS_TYPE, "hypothesis_key",
                       str(row.get("hypothesis_key") or ""))
    if hyp is not None:
        edges += int(_ensure_edge(
            agent, node, "tests_hypothesis", hyp))
    case = _find_by_key(agent, CASE_TYPE, "case_key",
                        str(row.get("case_key") or ""))
    if case is not None:
        edges += int(_ensure_edge(
            agent, node, "about_case", case))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_validation_result(agent: Any, row: dict) -> dict:
    key = str(row.get("result_key") or "")
    if not key:
        raise ValueError("result_key required")
    attrs = {
        "result_key": key,
        "arm": str(row.get("arm") or ""),
        "case_key": str(row.get("case_key") or ""),
        "case_family": str(row.get("case_family") or ""),
        "positive_pass": float(row.get("positive_pass") or 0.0),
        "preserved": float(row.get("preserved") or 0.0),
        "reply_present": float(row.get("reply_present") or 0.0),
        "reply_len": int(row.get("reply_len") or 0),
        "reply_sha256": str(row.get("reply_sha256") or ""),
        "expected_sha256": str(row.get("expected_sha256") or ""),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "scored": 0.0,
        "provenance": "disposable_candidate_validation_fork",
    }
    node, created, changed = _ensure_node(
        agent, VALIDATION_RESULT_TYPE, "result_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_validation_result", node))
    prop = _find_by_key(agent, PROPOSAL_TYPE, "proposal_key",
                        str(row.get("proposal_key") or ""))
    if prop is not None:
        edges += int(_ensure_edge(
            agent, node, "for_proposal", prop))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_validation_run(agent: Any, row: dict) -> dict:
    key = str(row.get("run_key") or "")
    if not key:
        raise ValueError("run_key required")
    attrs = {
        "run_key": key,
        "arm": str(row.get("arm") or ""),
        "proposal_key": str(row.get("proposal_key") or ""),
        "manifest_sha256": str(row.get("manifest_sha256") or ""),
        "complete": float(row.get("complete") or 0.0),
        "reload_proof": float(row.get("reload_proof") or 0.0),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "provenance": "disposable_candidate_validation_fork",
    }
    node, created, changed = _ensure_node(
        agent, VALIDATION_RUN_TYPE, "run_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_validation_run", node)) if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_control_event(agent: Any, row: dict) -> dict:
    key = str(row.get("event_key") or "")
    if not key:
        raise ValueError("event_key required")
    attrs = {
        "event_key": key,
        "action": str(row.get("action") or ""),
        "repair_key": str(row.get("repair_key") or ""),
        "reason": str(row.get("reason") or ""),
        "applied": 0.0,
        "provenance": "operator_control_event",
    }
    node, created, changed = _ensure_node(
        agent, CONTROL_EVENT_TYPE, "event_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_control_event", node)) if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_run(agent: Any, row: dict) -> dict:
    key = str(row.get("run_key") or "")
    if not key:
        raise ValueError("run_key required")
    attrs = {
        "run_key": key,
        "evidence_digest": str(row.get("evidence_digest") or ""),
        "status": str(row.get("status") or "in_progress"),
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "curiosity_checkpoint_sha256": str(
            row.get("curiosity_checkpoint_sha256") or ""),
        "experiments_checkpoint_sha256": str(
            row.get("experiments_checkpoint_sha256") or ""),
        "provenance": "mechanical_cycle_digest",
    }
    node, created, changed = _ensure_node(
        agent, RUN_TYPE, "run_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_run", node)) if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def update_adopted_artifact(agent: Any, repair_key: str, row: dict) -> bool:
    node = _find_by_key(agent, ADOPTED_TYPE, "repair_key", repair_key)
    if node is None:
        return False
    changed = False
    current = agent.s.node(node).get("attrs") or {}
    for key, value in row.items():
        if current.get(key) != value:
            agent.inner.set_attr(node, key, value)
            changed = True
    return changed


def find_node(agent: Any, node_type: str, key: str, value: Any) -> Any | None:
    return _find_by_key(agent, node_type, key, value)


def template_rule(agent: Any, template_key: str) -> dict | None:
    node = _find_by_key(agent, TEMPLATE_TYPE, "template_key", template_key)
    if node is None:
        return None
    attrs = agent.s.node(node).get("attrs") or {}
    raw = attrs.get("rule_json")
    if not isinstance(raw, str):
        return None
    try:
        loaded = json.loads(raw)
    except Exception:
        return None
    return loaded if isinstance(loaded, dict) else None


def _rows(agent: Any, node_type: str, projection) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            rows.append(projection(attrs))
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("row_key") or ""))
    return rows


def _safe_attr(attrs: dict, keys: tuple[str, ...]) -> dict:
    out = {}
    for key in keys:
        value = attrs.get(key)
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
        else:
            out[key] = _sha_obj(value)
    return out


def prior_finding_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "finding_key", "subject_key", "evidence_sha", "request_key",
            "gap_key", "capability_key", "family_key", "verdict",
            "positive_passes", "positive_total", "control_passes",
            "control_total", "controls_present", "false_positives",
            "handoff_key", "worker_checkpoint_sha256", "oracle_sha256",
            "trace_sha256", "audit_status", "trusted", "corrected_verdict",
            "corrected_reason", "provenance",
        ))
        row["row_key"] = attrs.get("finding_key")
        return row
    return _rows(agent, PRIOR_FINDING_TYPE, proj)


def prior_case_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "prior_case_key", "finding_key", "case_key", "family_key",
            "role", "oracle_role", "oracle_mode", "pass", "judged",
            "oracle_covered", "reply_present", "reply_len", "reply_sha256",
            "expected_label_sha256", "other_label_sha256", "turn1_sha256",
            "turn2_sha256", "forbidden_effects", "provenance",
        ))
        row["row_key"] = attrs.get("prior_case_key")
        return row
    return _rows(agent, PRIOR_CASE_TYPE, proj)


def source_fact_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "fact_key", "kind", "file", "file_sha256", "symbol",
            "symbol_sha256", "value", "provenance",
        ))
        row["row_key"] = attrs.get("fact_key")
        return row
    return _rows(agent, SOURCE_FACT_TYPE, proj)


def case_rows(agent: Any, *, include_text: bool = False) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "case_key", "subject_key", "evidence_sha", "request_key",
            "gap_key", "capability_key", "family_key", "prior_finding_key",
            "worker_checkpoint_sha256", "worker_generation",
            "evidence_digest", "shape_temporal_pair",
            "shape_context_followup", "shape_source_request",
            "source_consumer_count", "prior_context_count",
            "consumer_present", "competing_plan_present",
            "observation_count", "parse_intent",
            "parse_kind", "parse_dispatch_path", "route", "reply_present",
            "reply_len", "reply_sha256", "release_ok", "provenance",
        ))
        if include_text:
            row["evidence_text"] = attrs.get("evidence_text")
        row["row_key"] = attrs.get("case_key")
        return row
    return _rows(agent, CASE_TYPE, proj)


def stage_fact_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "stage_fact_key", "case_key", "stage", "fact", "value_kind",
            "value", "provenance",
        ))
        row["row_key"] = attrs.get("stage_fact_key")
        return row
    return _rows(agent, STAGE_FACT_TYPE, proj)


def hypothesis_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "hypothesis_key", "case_key", "cause_key", "status",
            "initial_signal", "provenance",
        ))
        row["row_key"] = attrs.get("hypothesis_key")
        return row
    return _rows(agent, HYPOTHESIS_TYPE, proj)


def intervention_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "intervention_key", "hypothesis_key", "case_key", "cause_key",
            "trial_kind", "fresh", "independent", "rescue_flag",
            "reversal_flag", "positive_pass", "positive_fail", "sham_total",
            "sham_success", "wrong_total", "wrong_success",
            "negative_preserved", "negative_regressed", "isolation_pass",
            "isolation_leak", "retention_pass", "retention_fail", "outcome",
            "detail_sha256", "provenance",
        ))
        row["row_key"] = attrs.get("intervention_key")
        return row
    return _rows(agent, INTERVENTION_TYPE, proj)


def cause_finding_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "finding_key", "hypothesis_key", "case_key", "cause_key",
            "evidence_sha", "status", "repair_eligible", "repair_template",
            "provenance",
        ))
        row["row_key"] = attrs.get("finding_key")
        return row
    return _rows(agent, FINDING_TYPE, proj)


def retained_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "retained_key", "case_key", "evidence_digest", "evidence_sha",
            "status", "next_discriminator", "reopen_policy", "provenance",
        ))
        row["row_key"] = attrs.get("retained_key")
        return row
    return _rows(agent, RETAINED_TYPE, proj)


def proposal_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "proposal_key", "template_key", "kind", "status", "finding_key",
            "case_key", "evidence_sha", "rejection_reason", "provenance",
        ))
        row["row_key"] = attrs.get("proposal_key")
        return row
    return _rows(agent, PROPOSAL_TYPE, proj)


def validation_result_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "result_key", "arm", "case_key", "case_family", "positive_pass",
            "preserved", "reply_present", "reply_len", "reply_sha256",
            "expected_sha256", "forbidden_effects", "scored", "provenance",
        ))
        row["row_key"] = attrs.get("result_key")
        return row
    return _rows(agent, VALIDATION_RESULT_TYPE, proj)


def validation_score_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "score_key", "arm", "case_key", "case_family", "passed",
            "provenance",
        ))
        row["row_key"] = attrs.get("score_key")
        return row
    return _rows(agent, VALIDATION_SCORE_TYPE, proj)


def validation_run_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "run_key", "arm", "proposal_key", "manifest_sha256", "complete",
            "reload_proof", "forbidden_effects", "provenance",
        ))
        row["row_key"] = attrs.get("run_key")
        return row
    return _rows(agent, VALIDATION_RUN_TYPE, proj)


def adopted_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "repair_key", "template_key", "proposal_key", "status",
            "candidate_positive", "parent_positive", "competing_positive",
            "control_reason", "provenance", "candidate_sha256",
            "candidate_generation", "rule_sha256", "parent_checkpoint_sha256",
            "validation_manifest_sha256", "candidate_built",
        ))
        row["row_key"] = attrs.get("repair_key")
        return row
    return _rows(agent, ADOPTED_TYPE, proj)


def next_action_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "action_key", "retained_key", "case_key", "action", "status",
            "provenance",
        ))
        row["row_key"] = attrs.get("action_key")
        return row
    return _rows(agent, NEXT_ACTION_TYPE, proj)


def template_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "template_key", "kind", "rule_name", "source",
        ))
        row["rule_sha256"] = _sha_text(attrs.get("rule_json"))
        row["row_key"] = attrs.get("template_key")
        return row
    return _rows(agent, TEMPLATE_TYPE, proj)


def run_rows(agent: Any) -> list[dict]:
    def proj(attrs):
        row = _safe_attr(attrs, (
            "run_key", "evidence_digest", "status",
            "worker_checkpoint_sha256", "curiosity_checkpoint_sha256",
            "experiments_checkpoint_sha256", "provenance",
        ))
        row["row_key"] = attrs.get("run_key")
        return row
    return _rows(agent, RUN_TYPE, proj)


def graph_counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    return {
        "prior_findings": count(PRIOR_FINDING_TYPE),
        "prior_cases": count(PRIOR_CASE_TYPE),
        "source_facts": count(SOURCE_FACT_TYPE),
        "cases": count(CASE_TYPE),
        "stage_facts": count(STAGE_FACT_TYPE),
        "hypotheses": count(HYPOTHESIS_TYPE),
        "interventions": count(INTERVENTION_TYPE),
        "cause_findings": count(FINDING_TYPE),
        "retained_cases": count(RETAINED_TYPE),
        "proposals": count(PROPOSAL_TYPE),
        "validation_results": count(VALIDATION_RESULT_TYPE),
        "validation_scores": count(VALIDATION_SCORE_TYPE),
        "validation_runs": count(VALIDATION_RUN_TYPE),
        "adopted_repairs": count(ADOPTED_TYPE),
        "control_events": count(CONTROL_EVENT_TYPE),
        "next_actions": count(NEXT_ACTION_TYPE),
        "templates": count(TEMPLATE_TYPE),
        "runs": count(RUN_TYPE),
        "proposals_adopted": sum(
            1 for r in proposal_rows(agent) if r.get("status") == "adopted"),
        "proposals_rejected": sum(
            1 for r in proposal_rows(agent) if r.get("status") == "rejected"),
        "causes_attributed": sum(
            1 for r in cause_finding_rows(agent)
            if r.get("status") == "attributed"),
        "retained_unresolved": sum(
            1 for r in retained_rows(agent)
            if str(r.get("status") or "").startswith("unresolved")),
        "repairs_adopted_graph": sum(
            1 for r in adopted_rows(agent) if r.get("status") == "adopted"),
        "rules": len(agent.inner.export_rules()),
    }


def find_run_by_digest(agent: Any, digest: str) -> dict | None:
    for row in run_rows(agent):
        if row.get("evidence_digest") == digest:
            return row
    return None


__all__ = [name for name in dir() if not name.startswith("_")]
