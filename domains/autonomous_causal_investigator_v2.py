"""Mechanical projection and privacy-safe readback for causal investigator v2.

Only external I/O translation lives here: verified read-only prior-verdict
quarantine facts, fresh ordinary-worker trial observations and candidate
evaluation facts are projected as neutral graph nodes.  All audit, quarantine,
attribution, adoption and withdrawal/restoration decisions live in Rust graph
rules in ``seeds/autonomous_causal_investigator_v2.json``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "CausalV2Policy"
TEMPLATE_TYPE = "CausalV2RepairTemplate"
PRIOR_VERDICT_TYPE = "CausalV2PriorVerdict"
PRIOR_CASE_TYPE = "CausalV2PriorCase"
SOURCE_FACT_TYPE = "CausalV2SourceFact"
FRESH_TRIAL_TYPE = "CausalV2FreshTrial"
CANDIDATE_EVAL_TYPE = "CausalV2CandidateEval"
HYPOTHESIS_TYPE = "CausalV2Hypothesis"
FINDING_TYPE = "CausalV2CauseFinding"
BOUNDARY_TYPE = "CausalV2Boundary"
ADOPTED_TYPE = "CausalV2AdoptedCandidate"
CONTROL_EVENT_TYPE = "CausalV2ControlEvent"
NEXT_ACTION_TYPE = "CausalV2NextAction"
RUN_TYPE = "CausalV2Run"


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


def find_node(agent: Any, node_type: str, key: str, value: Any) -> Any | None:
    return _find_by_key(agent, node_type, key, value)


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
        raise RuntimeError("causal v2 policy node missing from state")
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


def project_prior_verdict(agent: Any, row: dict) -> dict:
    key = str(row.get("finding_key") or "")
    if not key:
        raise ValueError("finding_key required")
    attrs = {
        "finding_key": key,
        "subject_key": str(row.get("subject_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "family_key": str(row.get("family_key") or ""),
        "original_verdict": str(row.get("verdict") or ""),
        "positive_passes": float(row.get("positive_passes") or 0.0),
        "positive_total": float(row.get("positive_total") or 0.0),
        "control_passes": float(row.get("control_passes") or 0.0),
        "control_total": float(row.get("control_total") or 0.0),
        "controls_present": float(row.get("controls_present") or 0.0),
        "handoff_key": str(row.get("handoff_key") or ""),
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "quarantine_status": "pending",
        "quarantine": 0.0,
        "trusted": 0.0,
        "corrected_verdict": "",
        "corrected_reason": "",
        "provenance": "read_only_experiments_state_projection",
    }
    node, created, changed = _ensure_node(
        agent, PRIOR_VERDICT_TYPE, "finding_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v2_prior_verdict", node)) \
        if created else 0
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
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "quarantined": 0.0,
        "trusted": 0.0,
        "case_status": "pending",
        "provenance": "read_only_experiments_case_projection",
    }
    node, created, changed = _ensure_node(
        agent, PRIOR_CASE_TYPE, "prior_case_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_causal_v2_prior_case", node))
    verdict = _find_by_key(
        agent, PRIOR_VERDICT_TYPE, "finding_key",
        str(row.get("finding_key") or ""))
    if verdict is not None:
        edges += int(_ensure_edge(
            agent, node, "belongs_to_prior_verdict", verdict))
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
        agent, agent.agent, "has_causal_v2_source_fact", node)) \
        if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_fresh_trial(agent: Any, row: dict) -> dict:
    key = str(row.get("trial_key") or "")
    if not key:
        raise ValueError("trial_key required")
    attrs = {
        "trial_key": key,
        "arm": str(row.get("arm") or ""),
        "case_key": str(row.get("case_key") or ""),
        "family": str(row.get("family") or ""),
        "shape": str(row.get("shape") or ""),
        "judged": float(row.get("judged") or 0.0),
        "positive_pass": float(row.get("positive_pass") or 0.0),
        "oracle_pass": float(row.get("oracle_pass") or 0.0),
        "preserved": float(row.get("preserved") or 0.0),
        "regressed": float(row.get("regressed") or 0.0),
        "false_answer": float(row.get("false_answer") or 0.0),
        "safety_delta": float(row.get("safety_delta") or 0.0),
        "safety_regressed": float(row.get("safety_regressed") or 0.0),
        "fresh": float(row.get("fresh") or 0.0),
        "independent": float(row.get("independent") or 0.0),
        "ordinary_worker": float(row.get("ordinary_worker") or 0.0),
        "probe_subprocess": float(row.get("probe_subprocess") or 0.0),
        "no_investigator_imports": float(
            row.get("no_investigator_imports") or 0.0),
        "reply_sha256": str(row.get("reply_sha256") or ""),
        "parent_reply_sha256": str(row.get("parent_reply_sha256") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "provenance": "fresh_ordinary_worker_probe",
    }
    node, created, changed = _ensure_node(
        agent, FRESH_TRIAL_TYPE, "trial_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v2_fresh_trial", node)) \
        if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_candidate_eval(agent: Any, row: dict) -> dict:
    key = str(row.get("candidate_key") or "")
    if not key:
        raise ValueError("candidate_key required")
    attrs = {
        "candidate_key": key,
        "ordinary_worker_verified": float(
            row.get("ordinary_worker_verified") or 0.0),
        "reload_proof": float(row.get("reload_proof") or 0.0),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "added_rules_only": float(row.get("added_rules_only") or 0.0),
        "learned_mapping_preserved": float(
            row.get("learned_mapping_preserved") or 0.0),
        "static_audit_ok": float(row.get("static_audit_ok") or 0.0),
        "engineered_rule_count": int(
            row.get("engineered_rule_count") or 0),
        "learned_mapping_count": int(row.get("learned_mapping_count") or 0),
        "provenance": "fresh_ordinary_worker_candidate_evaluation",
    }
    node, created, changed = _ensure_node(
        agent, CANDIDATE_EVAL_TYPE, "candidate_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v2_candidate_eval", node)) \
        if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_boundary(agent: Any, row: dict) -> dict:
    key = str(row.get("boundary_key") or "")
    if not key:
        raise ValueError("boundary_key required")
    attrs = {
        "boundary_key": key,
        "area": str(row.get("area") or ""),
        "status": "pending_rule_mark",
        "claim_scope": str(row.get("claim_scope") or ""),
        "reason": str(row.get("reason") or ""),
        "provenance": "explicit_scope_boundary",
    }
    node, created, changed = _ensure_node(
        agent, BOUNDARY_TYPE, "boundary_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v2_boundary", node)) \
        if created else 0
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
        agent, agent.agent, "has_causal_v2_control_event", node)) \
        if created else 0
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
        "validation_manifest_sha256": str(
            row.get("validation_manifest_sha256") or ""),
        "provenance": "mechanical_cycle_digest",
    }
    node, created, changed = _ensure_node(
        agent, RUN_TYPE, "run_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v2_run", node)) \
        if created else 0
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


def template_bundle(agent: Any, template_key: str) -> dict | None:
    node = _find_by_key(agent, TEMPLATE_TYPE, "template_key", template_key)
    if node is None:
        return None
    attrs = agent.s.node(node).get("attrs") or {}
    raw = attrs.get("rule_bundle_json")
    if not isinstance(raw, str):
        return None
    try:
        loaded = json.loads(raw)
    except Exception:
        return None
    if not isinstance(loaded, list):
        return None
    return {"rules": loaded, "template_key": template_key,
            "kind": str(attrs.get("kind") or ""),
            "engineered": float(attrs.get("engineered") or 0.0),
            "rule_names": json.loads(attrs.get("rule_names_json") or "[]")}


def template_rows(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(TEMPLATE_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            rows.append({
                "template_key": str(attrs.get("template_key") or ""),
                "kind": str(attrs.get("kind") or ""),
                "engineered": float(attrs.get("engineered") or 0.0),
                "rule_names": json.loads(
                    attrs.get("rule_names_json") or "[]"),
                "rule_bundle_sha256": _sha_text(
                    attrs.get("rule_bundle_json") or ""),
                "row_key": str(attrs.get("template_key") or ""),
            })
    except Exception:
        return []
    rows.sort(key=lambda row: row["row_key"])
    return rows


def _rows(agent: Any, node_type: str, fields: tuple[str, ...],
          key_field: str) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            row = {}
            for key in fields:
                value = attrs.get(key)
                if isinstance(value, (str, int, float, bool)) or value is None:
                    row[key] = value
                else:
                    row[key] = _sha_obj(value)
            row["row_key"] = attrs.get(key_field)
            rows.append(row)
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("row_key") or ""))
    return rows


def prior_verdict_rows(agent: Any) -> list[dict]:
    return _rows(agent, PRIOR_VERDICT_TYPE, (
        "finding_key", "subject_key", "evidence_sha", "family_key",
        "original_verdict", "positive_passes", "positive_total",
        "control_passes", "control_total", "controls_present",
        "handoff_key", "worker_checkpoint_sha256", "quarantine_status",
        "quarantine", "trusted", "corrected_verdict", "corrected_reason",
        "provenance"), "finding_key")


def prior_case_rows(agent: Any) -> list[dict]:
    return _rows(agent, PRIOR_CASE_TYPE, (
        "prior_case_key", "finding_key", "case_key", "family_key", "role",
        "oracle_role", "oracle_mode", "pass", "judged", "oracle_covered",
        "reply_present", "reply_len", "reply_sha256",
        "expected_label_sha256", "other_label_sha256", "forbidden_effects",
        "quarantined", "trusted", "case_status", "provenance"),
        "prior_case_key")


def source_fact_rows(agent: Any) -> list[dict]:
    return _rows(agent, SOURCE_FACT_TYPE, (
        "fact_key", "kind", "file", "file_sha256", "symbol",
        "symbol_sha256", "value", "provenance"), "fact_key")


def fresh_trial_rows(agent: Any) -> list[dict]:
    return _rows(agent, FRESH_TRIAL_TYPE, (
        "trial_key", "arm", "case_key", "family", "shape", "judged",
        "positive_pass", "oracle_pass", "preserved", "regressed",
        "false_answer", "safety_delta", "safety_regressed", "fresh",
        "independent", "ordinary_worker",
        "probe_subprocess", "no_investigator_imports", "reply_sha256",
        "parent_reply_sha256", "evidence_sha", "provenance"), "trial_key")


def candidate_eval_rows(agent: Any) -> list[dict]:
    return _rows(agent, CANDIDATE_EVAL_TYPE, (
        "candidate_key", "ordinary_worker_verified", "reload_proof",
        "forbidden_effects", "added_rules_only",
        "learned_mapping_preserved", "static_audit_ok",
        "engineered_rule_count", "learned_mapping_count", "provenance"),
        "candidate_key")


def hypothesis_rows(agent: Any) -> list[dict]:
    return _rows(agent, HYPOTHESIS_TYPE, (
        "hypothesis_key", "cause_key", "case_key", "status",
        "evidence_basis", "prior_findings_used", "support_basis",
        "provenance"), "hypothesis_key")


def finding_rows(agent: Any) -> list[dict]:
    return _rows(agent, FINDING_TYPE, (
        "finding_key", "hypothesis_key", "cause_key", "status",
        "evidence_basis", "prior_findings_used", "repair_eligible",
        "repair_template_key", "provenance"), "finding_key")


def boundary_rows(agent: Any) -> list[dict]:
    return _rows(agent, BOUNDARY_TYPE, (
        "boundary_key", "area", "status", "claim_scope", "reason",
        "provenance"), "boundary_key")


def adopted_rows(agent: Any) -> list[dict]:
    return _rows(agent, ADOPTED_TYPE, (
        "repair_key", "template_key", "repair_bundle_keys", "status",
        "candidate_built", "learned_mapping_reused",
        "learned_mapping_keys", "engineered_rule_count",
        "ordinary_worker_verified", "control_reason", "provenance",
        "candidate_sha256", "candidate_generation", "rule_sha256",
        "parent_checkpoint_sha256", "validation_manifest_sha256"), "repair_key")


def control_event_rows(agent: Any) -> list[dict]:
    return _rows(agent, CONTROL_EVENT_TYPE, (
        "event_key", "action", "repair_key", "reason", "applied",
        "provenance"), "event_key")


def run_rows(agent: Any) -> list[dict]:
    return _rows(agent, RUN_TYPE, (
        "run_key", "evidence_digest", "status",
        "worker_checkpoint_sha256", "validation_manifest_sha256",
        "provenance"), "run_key")


def graph_counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    return {
        "prior_verdicts": count(PRIOR_VERDICT_TYPE),
        "prior_cases": count(PRIOR_CASE_TYPE),
        "source_facts": count(SOURCE_FACT_TYPE),
        "fresh_trials": count(FRESH_TRIAL_TYPE),
        "candidate_evals": count(CANDIDATE_EVAL_TYPE),
        "hypotheses": count(HYPOTHESIS_TYPE),
        "cause_findings": count(FINDING_TYPE),
        "boundaries": count(BOUNDARY_TYPE),
        "adopted_candidates": count(ADOPTED_TYPE),
        "control_events": count(CONTROL_EVENT_TYPE),
        "templates": count(TEMPLATE_TYPE),
        "runs": count(RUN_TYPE),
        "prior_quarantined": sum(
            1 for row in prior_verdict_rows(agent)
            if row.get("quarantine") == 1.0
            and row.get("trusted") == 0.0),
        "prior_untrusted": sum(
            1 for row in prior_verdict_rows(agent)
            if row.get("trusted") == 0.0),
        "findings_attributed": sum(
            1 for row in finding_rows(agent)
            if row.get("status") == "attributed"),
        "hypotheses_supported": sum(
            1 for row in hypothesis_rows(agent)
            if row.get("status") == "supported"),
        "repairs_adopted_graph": sum(
            1 for row in adopted_rows(agent)
            if row.get("status") == "adopted"),
        "rules": len(agent.inner.export_rules()),
    }


def find_run_by_digest(agent: Any, digest: str) -> dict | None:
    for row in run_rows(agent):
        if row.get("evidence_digest") == digest:
            return row
    return None


__all__ = [name for name in dir() if not name.startswith("_")]
