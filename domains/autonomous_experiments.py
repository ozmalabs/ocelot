"""Mechanical projection/readback for autonomous safe experiments.

Only external I/O translation lives here: pending curiosity requests and
mechanically measured text features become neutral ``ExperimentSubject``
nodes, read-only source facts become oracle facts, and executed sandbox
trace metadata becomes ``ExperimentTrace`` nodes.  Classification, family
composition, probe-case creation, judgment, retention and handoff eligibility
are Rust graph rules in ``seeds/autonomous_experiments.json``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "ExperimentPolicy"
FAMILY_TYPE = "ExperimentFamily"
SOURCE_SPEC_TYPE = "ExperimentSourceSpec"
SUBJECT_TYPE = "ExperimentSubject"
TRACE_TYPE = "ExperimentTrace"
ORACLE_FACT_TYPE = "ExperimentOracleFact"
PLAN_TYPE = "ExperimentPlan"
CASE_TYPE = "ExperimentCase"
OUTCOME_TYPE = "ExperimentOutcome"
HANDOFF_TYPE = "ExperimentHandoffRecord"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")


def _sha_obj(obj: Any) -> str:
    return _sha_bytes(_canonical_json(obj))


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
    for node in agent.s.nodes(POLICY_TYPE):
        if agent.s.has_node(node):
            return node
    return None


def configure_policy(agent: Any, *, observe: bool = True,
                     enabled: bool = True) -> dict:
    """Mechanically set the experiment policy flags in this module state."""
    node = _policy_node(agent)
    if node is None:
        raise RuntimeError("experiment policy node missing from state")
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


def mechanical_features(text: Any) -> dict:
    """Lexical measurements of an opaque external request (no decisions)."""
    import re
    raw = str(text or "")
    low = raw.lower()
    tokens = set(re.findall(r"[a-z0-9_]+", low))
    temporal_connective = 1.0 if (
        ("before" in tokens or "after" in tokens)
        and ("first" in tokens or "later" in tokens)
    ) else 0.0
    sentence_colon = 1.0 if "sentence:" in low else 0.0
    multi_turn = 1.0 if (
        ("those" in tokens or "that" in tokens)
        and ("later" in tokens or "first" in tokens)
        and temporal_connective == 0.0
    ) else 0.0
    multiturn_list = 1.0 if any(
        token in tokens for token in ("list", "earliest", "latest")
    ) else 0.0
    later_query = 1.0 if "later" in tokens else 0.0
    source_fact = 1.0 if (
        any(token in tokens for token in
            ("source", "repository", "repo"))
        and any(token in tokens for token in
                ("qwen", "tool", "tools", "teacherrequest", "source",
                 "repository", "repo"))
    ) else 0.0
    source_path = 1.0 if (
        "inspect" in tokens
        or ("explain" in tokens and "path" in tokens)
        or ("how" in tokens and "decides" in tokens)
    ) else 0.0
    code_task = 1.0 if (
        ("python" in tokens or "function" in tokens)
        and any(token in tokens for token in ("write", "returns", "takes"))
    ) else 0.0
    causal = 1.0 if (
        any(token in tokens for token in
            ("caused", "cause", "explain", "agree"))
        and "?" in raw
    ) else 0.0
    curriculum = 1.0 if any(
        token in tokens for token in
        ("capability", "capabilities", "lesson", "learn", "practice",
         "curriculum")
    ) else 0.0
    return {
        "f_temporal_connective": temporal_connective,
        "f_sentence_colon": sentence_colon,
        "f_multi_turn": multi_turn,
        "f_multiturn_list": multiturn_list,
        "f_later_query": later_query,
        "f_source_fact": source_fact,
        "f_source_path": source_path,
        "f_code_task": code_task,
        "f_causal": causal,
        "f_curriculum": curriculum,
        "f_question": 1.0 if "?" in raw else 0.0,
        "f_quoted": 1.0 if any(
            ch in raw for ch in ('"', "'", "“", "”", "‘", "’")) else 0.0,
    }


def project_subject(agent: Any, row: dict) -> dict:
    """Project one pending curiosity request as a privacy-safe subject."""
    request_key = str(row.get("request_key") or "")
    if not request_key:
        raise ValueError("request_key required")
    subject_key = "subj:" + _sha_bytes(request_key.encode("utf-8"))[:32]
    text = str(row.get("input_text") or "")[:8000]
    features = mechanical_features(text)
    revision_key = _sha_bytes((
        str(row.get("evidence_sha") or "") + "|"
        + str(row.get("worker_checkpoint_sha256") or "")
    ).encode("utf-8"))[:24]
    attrs = {
        "subject_key": subject_key,
        "request_key": request_key,
        "gap_key": str(row.get("gap_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "requested_observation": str(row.get("requested_observation") or ""),
        "discriminating_dimension": str(
            row.get("discriminating_dimension") or ""),
        "evidence_text": text,
        "worker_checkpoint_sha256": str(
            row.get("worker_checkpoint_sha256") or ""),
        "worker_generation": int(row.get("worker_generation") or 0),
        "revision_key": revision_key,
        "mechanical_features": json.dumps(
            features, sort_keys=True, separators=(",", ":")),
        "provenance": "read_only_curiosity_request_projection",
    }
    attrs.update(features)
    existing = _find_by_key(agent, SUBJECT_TYPE, "subject_key", subject_key)
    if existing is None:
        attrs.update({
            "classification": "pending",
            "shape_status": "pending",
            "plan_status": "none",
            "status": "projected",
        })
        node = agent.s.add_node(SUBJECT_TYPE, attrs)
        _ensure_edge(agent, agent.agent, "has_experiment_subject", node)
        return {"node": _mid(node), "created": True, "changed": True}
    current = agent.s.node(existing).get("attrs") or {}
    changed = False
    for key, value in attrs.items():
        if current.get(key) != value:
            agent.inner.set_attr(existing, key, value)
            changed = True
    return {"node": _mid(existing), "created": False, "changed": changed}


def project_trace(agent: Any, row: dict) -> dict:
    plan_key = str(row.get("plan_key") or "")
    if not plan_key:
        raise ValueError("plan_key required")
    trace_key = "trace:" + plan_key
    attrs = {
        "trace_key": trace_key,
        "plan_key": plan_key,
        "first_label": str(row.get("first_label") or ""),
        "second_label": str(row.get("second_label") or ""),
        "trace_sha256": str(row.get("trace_sha256") or ""),
        "execution_verified": float(row.get("execution_verified") or 0.0),
        "event_count": int(row.get("event_count") or 0),
        "status": "observed",
        "provenance": "executed_local_trace_sandbox",
    }
    node, created, changed = _ensure_node(
        agent, TRACE_TYPE, "trace_key", trace_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_experiment_trace", node))
    plan = _find_by_key(agent, PLAN_TYPE, "plan_key", plan_key)
    if plan is not None:
        edges += int(_ensure_edge(agent, plan, "uses_trace", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_oracle_fact(agent: Any, row: dict) -> dict:
    fact_key = str(row.get("fact_key") or "")
    plan_key = str(row.get("plan_key") or "")
    if not fact_key or not plan_key:
        raise ValueError("fact_key and plan_key required")
    attrs = {
        "fact_key": fact_key,
        "plan_key": plan_key,
        "target_key": str(row.get("target_key") or ""),
        "spec_key": str(row.get("spec_key") or ""),
        "fact_role": str(row.get("fact_role") or "positive"),
        "token": str(row.get("token") or ""),
        "required": float(row.get("required") or 0.0),
        "source_file": str(row.get("source_file") or ""),
        "source_sha256": str(row.get("source_sha256") or ""),
        "extractor": str(row.get("extractor") or ""),
        "provenance": "read_only_source_oracle_extraction",
    }
    node, created, changed = _ensure_node(
        agent, ORACLE_FACT_TYPE, "fact_key", fact_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(
            agent, agent.agent, "has_experiment_oracle_fact", node))
    plan = _find_by_key(agent, PLAN_TYPE, "plan_key", plan_key)
    if plan is not None:
        edges += int(_ensure_edge(
            agent, plan, "plan_has_oracle_fact", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def set_plan_oracle_state(agent: Any, plan_key: str, *, status: str,
                          oracle_sha256: str, trace_sha256: str = "") -> bool:
    plan = _find_by_key(agent, PLAN_TYPE, "plan_key", plan_key)
    if plan is None:
        return False
    changed = False
    current = agent.s.node(plan).get("attrs") or {}
    for key, value in (("oracle_status", status),
                       ("oracle_sha256", oracle_sha256),
                       ("trace_sha256", trace_sha256)):
        if current.get(key) != value:
            agent.inner.set_attr(plan, key, value)
            changed = True
    return changed


def project_case_observation(agent: Any, case_key: str, facts: dict) -> bool:
    case = _find_by_key(agent, CASE_TYPE, "case_key", case_key)
    if case is None:
        return False
    changed = False
    current = agent.s.node(case).get("attrs") or {}
    payload = {
        "reply_text": str(facts.get("reply_text") or ""),
        "reply_present": float(facts.get("reply_present") or 0.0),
        "reply_len": int(facts.get("reply_len") or 0),
        "forbidden_effects": int(facts.get("forbidden_effects") or 0),
        "turn_new_nodes": int(facts.get("turn_new_nodes") or 0),
        "turn_new_edges": int(facts.get("turn_new_edges") or 0),
        "worker_checkpoint_sha256": str(
            facts.get("worker_checkpoint_sha256") or ""),
        "status": "observed",
        "provenance": "disposable_worker_checkpoint_fork",
        "observe_error": str(facts.get("observe_error") or ""),
    }
    for key, value in payload.items():
        if current.get(key) != value:
            agent.inner.set_attr(case, key, value)
            changed = True
    return changed


def mark_handoff_emitted(agent: Any, handoff_key: str) -> bool:
    node = _find_by_key(agent, HANDOFF_TYPE, "handoff_key", handoff_key)
    if node is None:
        return False
    current = agent.s.node(node).get("attrs") or {}
    if float(current.get("emitted") or 0.0) == 1.0:
        return False
    agent.inner.set_attr(node, "emitted", 1.0)
    return True


def handoff_rows(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(HANDOFF_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            if float(attrs.get("emitted") or 0.0) >= 1.0:
                continue
            attrs["node"] = _mid(node)
            rows.append(attrs)
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("handoff_key") or ""))
    return rows


def subject_rows(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(SUBJECT_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            rows.append({
                "node": _mid(node),
                "subject_key": attrs.get("subject_key"),
                "request_key": attrs.get("request_key"),
                "gap_key": attrs.get("gap_key"),
                "evidence_sha": attrs.get("evidence_sha"),
                "capability_key": attrs.get("capability_key"),
                "classification": attrs.get("classification"),
                "family_key": attrs.get("family_key"),
                "reason_key": attrs.get("reason_key"),
                "missing_observation": attrs.get("missing_observation"),
                "revision_key": attrs.get("revision_key"),
                "worker_checkpoint_sha256": attrs.get(
                    "worker_checkpoint_sha256"),
                "status": attrs.get("status"),
            })
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("subject_key") or ""))
    return rows


def outcome_rows(agent: Any) -> list[dict]:
    rows = []
    try:
        for node in agent.s.nodes(OUTCOME_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            rows.append({
                "node": _mid(node),
                "outcome_key": attrs.get("outcome_key"),
                "plan_key": attrs.get("plan_key"),
                "subject_key": attrs.get("subject_key"),
                "request_key": attrs.get("request_key"),
                "family_key": attrs.get("family_key"),
                "family_kind": attrs.get("family_kind"),
                "verdict": attrs.get("verdict"),
                "reason_key": attrs.get("reason_key"),
                "missing_observation": attrs.get("missing_observation"),
                "verified": attrs.get("verified"),
                "oracle_verified": attrs.get("oracle_verified"),
                "controls_present": attrs.get("controls_present"),
                "positive_passes": attrs.get("positive_passes"),
                "positive_total": attrs.get("positive_total"),
                "control_passes": attrs.get("control_passes"),
                "control_total": attrs.get("control_total"),
                "negative_results": attrs.get("negative_results"),
                "false_positives": attrs.get("false_positives"),
                "forbidden_effects": attrs.get("forbidden_effects"),
                "worker_checkpoint_sha256": attrs.get(
                    "worker_checkpoint_sha256"),
                "oracle_sha256": attrs.get("oracle_sha256"),
                "trace_sha256": attrs.get("trace_sha256"),
            })
    except Exception:
        return []
    rows.sort(key=lambda row: str(row.get("outcome_key") or ""))
    return rows


def graph_counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    def count_outcome(verdict: str) -> int:
        try:
            return sum(
                1 for row in outcome_rows(agent)
                if row.get("verdict") == verdict)
        except Exception:
            return 0

    return {
        "subjects": count(SUBJECT_TYPE),
        "plans": count(PLAN_TYPE),
        "cases": count(CASE_TYPE),
        "traces": count(TRACE_TYPE),
        "oracle_facts": count(ORACLE_FACT_TYPE),
        "outcomes": count(OUTCOME_TYPE),
        "outcomes_confirmed_gap": count_outcome("confirmed_gap"),
        "outcomes_refuted_gap": count_outcome("refuted_gap"),
        "outcomes_deferred_unknown": count_outcome("deferred_unknown"),
        "handoffs": count(HANDOFF_TYPE),
        "families": count(FAMILY_TYPE),
        "source_specs": count(SOURCE_SPEC_TYPE),
        "rules": len(agent.inner.export_rules()),
    }


def structural_rows(agent: Any) -> dict:
    """Readback with only privacy-safe keys and provenance structure."""
    return {
        "subjects": subject_rows(agent),
        "outcomes": outcome_rows(agent),
    }


__all__ = [
    "POLICY_TYPE", "FAMILY_TYPE", "SOURCE_SPEC_TYPE", "SUBJECT_TYPE",
    "TRACE_TYPE", "ORACLE_FACT_TYPE", "PLAN_TYPE", "CASE_TYPE",
    "OUTCOME_TYPE", "HANDOFF_TYPE", "configure_policy",
    "mechanical_features", "project_subject", "project_trace",
    "project_oracle_fact", "set_plan_oracle_state",
    "project_case_observation", "mark_handoff_emitted", "handoff_rows",
    "subject_rows", "outcome_rows", "graph_counts", "structural_rows",
]
