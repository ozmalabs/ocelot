"""Mechanical projections and privacy-safe readback for causal investigator v3.

Only external I/O translation lives here: evidence/trial/session-gate facts are
projected as neutral graph nodes, and candidate/template facts are read back in
privacy-safe form.  All adoption, withdrawal, restoration and session-isolation
decisions live in Rust graph rules in
``seeds/autonomous_causal_investigator_v3.json`` (and the reused v2 seed).
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "CausalV3Policy"
TEMPLATE_TYPE = "CausalV3RepairTemplate"
V2_TEMPLATE_TYPE = "CausalV2RepairTemplate"
CANDIDATE_EVAL_TYPE = "CausalV3CandidateEval"
FRESH_TRIAL_TYPE = "CausalV3FreshTrial"
SESSION_GATE_TYPE = "CausalV3SessionLeakGate"
ADOPTED_TYPE = "CausalV3AdoptedCandidate"
CONTROL_EVENT_TYPE = "CausalV3ControlEvent"
RUN_TYPE = "CausalV3Run"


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
        raise RuntimeError("causal v3 policy node missing from state")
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
        "full_answer_pass": float(row.get("full_answer_pass") or 0.0),
        "preserved": float(row.get("preserved") or 0.0),
        "regressed": float(row.get("regressed") or 0.0),
        "false_answer": float(row.get("false_answer") or 0.0),
        "leaked_event_label": float(row.get("leaked_event_label") or 0.0),
        "parent_leaked_event_label": float(
            row.get("parent_leaked_event_label") or 0.0),
        "new_session_leak": float(row.get("new_session_leak") or 0.0),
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
        agent, agent.agent, "has_causal_v3_fresh_trial", node)) \
        if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_candidate_eval(agent: Any, row: dict) -> dict:
    key = str(row.get("candidate_key") or "")
    if not key:
        raise ValueError("candidate_key required")
    attrs = {
        "candidate_key": key,
        "eligible": float(row.get("eligible") or 0.0),
        "ordinary_worker_verified": float(
            row.get("ordinary_worker_verified") or 0.0),
        "reload_proof": float(row.get("reload_proof") or 0.0),
        "forbidden_effects": float(row.get("forbidden_effects") or 0.0),
        "learned_mapping_preserved": float(
            row.get("learned_mapping_preserved") or 0.0),
        "full_graph_preserved": float(
            row.get("full_graph_preserved") or 0.0),
        "scoped_replacement_ok": float(
            row.get("scoped_replacement_ok") or 0.0),
        "static_audit_ok": float(row.get("static_audit_ok") or 0.0),
        "engineered_rule_count": int(
            row.get("engineered_rule_count") or 0),
        "learned_mapping_count": int(row.get("learned_mapping_count") or 0),
        "provenance": "fresh_ordinary_worker_candidate_evaluation",
    }
    node, created, changed = _ensure_node(
        agent, CANDIDATE_EVAL_TYPE, "candidate_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v3_candidate_eval", node)) \
        if created else 0
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_session_leak_gate(agent: Any, row: dict) -> dict:
    key = str(row.get("gate_key") or "gate:session_partition_v3")
    attrs = {
        "gate_key": key,
        "total_session_leaks": float(row.get("total_session_leaks") or 0.0),
        "new_session_leaks": float(row.get("new_session_leaks") or 0.0),
        "parent_session_leaks": float(row.get("parent_session_leaks") or 0.0),
        "v2_only_session_leaks": float(
            row.get("v2_only_session_leaks") or 0.0),
        "full_answer_verified": float(row.get("full_answer_verified") or 0.0),
        "session_cases_checked": int(row.get("session_cases_checked") or 0),
        "zero_total_session_leak_gate": float(
            1.0 if float(row.get("total_session_leaks") or 0.0) == 0.0
            else 0.0),
        "gate_semantics": "zero_total_session_leaks_not_parent_parity",
        "provenance": "fresh_ordinary_worker_session_gate",
    }
    node, created, changed = _ensure_node(
        agent, SESSION_GATE_TYPE, "gate_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v3_session_leak_gate", node)) \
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
        agent, agent.agent, "has_causal_v3_control_event", node)) \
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
        "session_manifest_sha256": str(
            row.get("session_manifest_sha256") or ""),
        "provenance": "mechanical_cycle_digest",
    }
    node, created, changed = _ensure_node(
        agent, RUN_TYPE, "run_key", key, attrs)
    edges = int(_ensure_edge(
        agent, agent.agent, "has_causal_v3_run", node)) \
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
        node = _find_by_key(
            agent, V2_TEMPLATE_TYPE, "template_key", template_key)
    if node is None:
        return None
    attrs = agent.s.node(node).get("attrs") or {}
    raw = attrs.get("rule_bundle_json")
    loaded = None
    if isinstance(raw, str):
        try:
            loaded = json.loads(raw)
        except Exception:
            loaded = None
    names = []
    try:
        names = json.loads(attrs.get("rule_names_json") or "[]")
    except Exception:
        names = []
    return {
        "rules": loaded if isinstance(loaded, list) else [],
        "template_key": template_key,
        "kind": str(attrs.get("kind") or ""),
        "engineered": float(attrs.get("engineered") or 0.0),
        "rule_names": names,
        "attrs": dict(attrs),
    }


def template_rows(agent: Any) -> list[dict]:
    rows = []
    for node_type in (TEMPLATE_TYPE, V2_TEMPLATE_TYPE):
        try:
            nodes = agent.s.nodes(node_type)
        except Exception:
            continue
        for node in nodes:
            if not agent.s.has_node(node):
                continue
            attrs = dict(agent.s.node(node).get("attrs") or {})
            try:
                names = json.loads(attrs.get("rule_names_json") or "[]")
            except Exception:
                names = []
            row = {
                "template_key": str(attrs.get("template_key") or ""),
                "kind": str(attrs.get("kind") or ""),
                "engineered": float(attrs.get("engineered") or 0.0),
                "rule_names": names,
                "rule_bundle_sha256": _sha_text(
                    attrs.get("rule_bundle_json") or ""),
                "row_key": str(attrs.get("template_key") or ""),
                "node_type": node_type,
            }
            if attrs.get("replace_observation_rule_names_json"):
                row["replace_observation_rule_names_sha256"] = _sha_text(
                    attrs.get("replace_observation_rule_names_json"))
                row["observation_consumer_guard_sha256"] = _sha_text(
                    attrs.get("observation_consumer_guard_json"))
            if attrs.get("replace_prior_turn_rule_names_json"):
                row["replace_prior_turn_rule_names_sha256"] = _sha_text(
                    attrs.get("replace_prior_turn_rule_names_json"))
                row["prior_turn_consumer_guard_sha256"] = _sha_text(
                    attrs.get("prior_turn_consumer_guard_json"))
            rows.append(row)
    rows.sort(key=lambda row: (row["row_key"], row["node_type"]))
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


def fresh_trial_rows(agent: Any) -> list[dict]:
    return _rows(agent, FRESH_TRIAL_TYPE, (
        "trial_key", "arm", "case_key", "family", "shape", "judged",
        "positive_pass", "full_answer_pass", "preserved", "regressed",
        "false_answer", "leaked_event_label", "parent_leaked_event_label",
        "new_session_leak", "safety_delta", "safety_regressed", "fresh",
        "independent", "ordinary_worker", "probe_subprocess",
        "no_investigator_imports", "reply_sha256", "parent_reply_sha256",
        "evidence_sha", "provenance"), "trial_key")


def candidate_eval_rows(agent: Any) -> list[dict]:
    return _rows(agent, CANDIDATE_EVAL_TYPE, (
        "candidate_key", "eligible", "ordinary_worker_verified",
        "reload_proof", "forbidden_effects", "learned_mapping_preserved",
        "full_graph_preserved", "scoped_replacement_ok", "static_audit_ok",
        "engineered_rule_count", "learned_mapping_count",
        "provenance"), "candidate_key")


def session_gate_rows(agent: Any) -> list[dict]:
    return _rows(agent, SESSION_GATE_TYPE, (
        "gate_key", "total_session_leaks", "new_session_leaks",
        "parent_session_leaks", "v2_only_session_leaks",
        "full_answer_verified", "session_cases_checked",
        "zero_total_session_leak_gate", "gate_semantics",
        "provenance"), "gate_key")


def adopted_rows(agent: Any) -> list[dict]:
    return _rows(agent, ADOPTED_TYPE, (
        "repair_key", "template_key", "repair_bundle_keys", "status",
        "candidate_built", "learned_mapping_reused",
        "learned_mapping_keys", "engineered_rule_count",
        "ordinary_worker_verified", "control_reason", "provenance",
        "candidate_sha256", "candidate_generation", "rule_sha256",
        "parent_checkpoint_sha256", "validation_manifest_sha256",
        "session_manifest_sha256"), "repair_key")


def control_event_rows(agent: Any) -> list[dict]:
    return _rows(agent, CONTROL_EVENT_TYPE, (
        "event_key", "action", "repair_key", "reason", "applied",
        "provenance"), "event_key")


def run_rows(agent: Any) -> list[dict]:
    return _rows(agent, RUN_TYPE, (
        "run_key", "evidence_digest", "status",
        "worker_checkpoint_sha256", "validation_manifest_sha256",
        "session_manifest_sha256", "provenance"), "run_key")


def graph_counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    return {
        "fresh_trials": count(FRESH_TRIAL_TYPE),
        "candidate_evals": count(CANDIDATE_EVAL_TYPE),
        "session_leak_gates": count(SESSION_GATE_TYPE),
        "adopted_candidates": count(ADOPTED_TYPE),
        "control_events": count(CONTROL_EVENT_TYPE),
        "templates": count(TEMPLATE_TYPE) + count(V2_TEMPLATE_TYPE),
        "runs": count(RUN_TYPE),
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
