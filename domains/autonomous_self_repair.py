"""Mechanical projection and privacy-safe readback for autonomous self-repair.

Only external facts are translated into neutral graph nodes here: verified
retained diagnoses, executed-trace facts, worker probe observations with
hashed attribute values, frozen validation cases, observed validation
results and operator control requests.  No selection, derivation, scoring,
adoption, rejection, withdrawal or lifecycle decision lives here; those are
Rust graph rules in ``seeds/autonomous_self_repair.json``.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "RepairPolicy"
TEMPLATE_TYPE = "RuleShapeTemplate"
RUN_TYPE = "RepairRun"
DIAGNOSIS_TYPE = "RetainedDiagnosis"
OBS_TYPE = "RepairProbeObservation"
ATTR_TYPE = "RepairProbeAttr"
TRACE_TYPE = "RepairTraceFact"
CASE_TYPE = "RepairContrastCase"
MAPPING_TYPE = "DerivedAnswerMapping"
PROPOSAL_TYPE = "RepairProposal"
VCASE_TYPE = "RepairValidationCase"
VRESULT_TYPE = "RepairValidationResult"
SCORE_TYPE = "RepairValidationScore"
ADOPTED_TYPE = "AdoptedRepair"
REJECTION_TYPE = "RepairRejection"
CONTROL_TYPE = "RepairControlEvent"
SCHEMA_TYPE = "RepairObservationSchema"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _sha_text(value: Any) -> str:
    return hashlib.sha256(
        str(value or "").encode("utf-8", errors="replace")).hexdigest()


def _sha_obj(value: Any) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False).encode("utf-8")).hexdigest()


def _find_by_key(adapter: Any, node_type: str, key: str,
                 value: Any) -> Any | None:
    try:
        for node in adapter.s.nodes(node_type):
            if not adapter.s.has_node(node):
                continue
            attrs = adapter.s.node(node).get("attrs") or {}
            if str(attrs.get(key)) == str(value):
                return node
    except Exception:
        return None
    return None


def _ensure_node(adapter: Any, node_type: str, key: str, key_value: Any,
                 attrs: dict) -> tuple[Any, bool, bool]:
    """Find-or-create a projected fact node; update changed scalar attrs."""
    existing = _find_by_key(adapter, node_type, key, key_value)
    if existing is not None:
        current = adapter.s.node(existing).get("attrs") or {}
        changed = False
        for attr_key, value in attrs.items():
            if attr_key == key:
                continue
            if attr_key not in current or current.get(attr_key) != value:
                adapter.inner.set_attr(existing, attr_key, value)
                changed = True
        return existing, False, changed
    node = adapter.s.add_node(node_type, attrs)
    return node, True, True


def _ensure_edge(adapter: Any, src: Any, edge_type: str, tgt: Any) -> bool:
    try:
        existing = adapter.inner.neighbours(src, edge_type)
        for candidate in existing:
            if _mid(candidate) == _mid(tgt):
                return False
    except Exception:
        pass
    adapter.inner.add_edge_unchecked(src, edge_type, tgt)
    return True


def _policy_node(adapter: Any) -> Any | None:
    for node in adapter.s.nodes(POLICY_TYPE):
        if adapter.s.has_node(node):
            return node
    return None


def configure_policy(adapter: Any, *, observe: bool = True,
                     enabled: bool = True) -> dict:
    """Mechanically set the repair policy flags in this module's own state."""
    node = _policy_node(adapter)
    if node is None:
        raise RuntimeError("repair policy node missing from state")
    changed = False
    for key, value in (("observe", 1.0 if observe else 0.0),
                       ("enabled", 1.0 if enabled else 0.0)):
        current = float((adapter.s.node(node).get("attrs") or {}).get(
            key) or 0.0)
        if current != value:
            adapter.inner.set_attr(node, key, value)
            changed = True
    return {"policy_id": _mid(node), "changed": changed,
            "observe": 1.0 if observe else 0.0,
            "enabled": 1.0 if enabled else 0.0}


def project_diagnosis(adapter: Any, row: dict) -> dict:
    """Project one verified retained diagnosis from the curiosity state."""
    key = str(row.get("diagnosis_key") or "")
    if not key:
        raise ValueError("diagnosis_key required")
    shape = row.get("shape_pattern")
    if not isinstance(shape, dict):
        shape = {}
    attrs = {
        "diagnosis_key": key,
        "knowledge_key": str(row.get("knowledge_key") or ""),
        "capability_key": str(row.get("capability_key") or ""),
        "evidence_sha": str(row.get("evidence_sha") or ""),
        "trace_sha256": str(row.get("trace_sha256") or ""),
        "checkpoint_sha256": str(row.get("checkpoint_sha256") or ""),
        "supported_template_key": str(
            row.get("supported_template_key") or ""),
        "falsified_task_template_key": str(
            row.get("falsified_task_template_key") or ""),
        "probe_family": str(row.get("probe_family") or ""),
        "shape_pattern": shape,
        "provenance": str(row.get("provenance") or ""),
        "curiosity_generation": int(row.get("curiosity_generation") or 0),
        "curiosity_checkpoint_sha256": str(
            row.get("curiosity_checkpoint_sha256") or ""),
        "current_worker_sha": str(row.get("current_worker_sha") or ""),
        "lineage_current": int(bool(row.get("lineage_current"))),
        "status": "retained",
    }
    node, created, changed = _ensure_node(
        adapter, DIAGNOSIS_TYPE, "diagnosis_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_retained_diagnosis", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def has_run(adapter: Any, run_key: str) -> dict | None:
    node = _find_by_key(adapter, RUN_TYPE, "run_key", run_key)
    if node is None:
        return None
    attrs = dict(adapter.s.node(node).get("attrs") or {})
    attrs["node"] = _mid(node)
    return attrs


def project_run(adapter: Any, row: dict) -> dict:
    key = str(row.get("run_key") or "")
    if not key:
        raise ValueError("run_key required")
    attrs = {
        "run_key": key,
        "status": str(row.get("status") or "pending"),
        "worker_checkpoint_sha": str(
            row.get("worker_checkpoint_sha") or ""),
        "worker_generation": int(row.get("worker_generation") or 0),
        "curiosity_checkpoint_sha256": str(
            row.get("curiosity_checkpoint_sha256") or ""),
        "validation_manifest_sha": str(
            row.get("validation_manifest_sha") or ""),
        "input_digest": str(row.get("input_digest") or ""),
        "derivation_complete": int(bool(row.get("derivation_complete"))),
        "provenance": "mechanical_run_trigger",
    }
    node, created, changed = _ensure_node(
        adapter, RUN_TYPE, "run_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_run", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def mark_run_derivation_complete(adapter: Any, run_key: str) -> bool:
    """Mechanical harness phase marker after all probe facts are projected."""
    node = _find_by_key(adapter, RUN_TYPE, "run_key", run_key)
    if node is None:
        return False
    current = (adapter.s.node(node).get("attrs") or {}).get(
        "derivation_complete")
    if int(current or 0) == 1:
        return False
    adapter.inner.set_attr(node, "derivation_complete", 1)
    return True


def project_trace_fact(adapter: Any, row: dict) -> dict:
    key = str(row.get("trace_key") or "")
    if not key:
        raise ValueError("trace_key required")
    attrs = {
        "trace_key": key,
        "execution_verified": int(bool(row.get("execution_verified"))),
        "first_label": str(row.get("first_label") or ""),
        "second_label": str(row.get("second_label") or ""),
        "first_label_sha": _sha_text(row.get("first_label")),
        "second_label_sha": _sha_text(row.get("second_label")),
        "trace_sha256": str(row.get("trace_sha256") or ""),
        "event_count": int(row.get("event_count") or 0),
        "provenance": str(row.get("provenance") or ""),
    }
    node, created, changed = _ensure_node(
        adapter, TRACE_TYPE, "trace_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_trace_fact", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_observation_schema(adapter: Any, schema: dict) -> dict:
    key = str(schema.get("schema_key") or "")
    if not key:
        raise ValueError("schema_key required")
    attrs = {
        "schema_key": key,
        "node_type": str(schema.get("node_type") or ""),
        "observation_edge": str(schema.get("observation_edge") or ""),
        "mapping_edge": str(schema.get("mapping_edge") or ""),
        "status_key": str(schema.get("status_key") or ""),
        "pending_value": str(schema.get("pending_value") or ""),
        "connective_key": str(schema.get("connective_key") or ""),
        "question_key": str(schema.get("question_key") or ""),
        "requested_key": str(schema.get("requested_key") or ""),
        "reply_minted_key": str(schema.get("reply_minted_key") or ""),
        "answer_edge": str(schema.get("answer_edge") or ""),
        "answered_value": str(schema.get("answered_value") or ""),
        "later_requested_value": str(
            schema.get("later_requested_value") or ""),
        "later_question_value": str(
            schema.get("later_question_value") or ""),
        "provenance": str(schema.get("provenance") or ""),
    }
    node, created, changed = _ensure_node(
        adapter, SCHEMA_TYPE, "schema_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_observation_schema", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_observation(adapter: Any, row: dict,
                        attr_facts: list[dict]) -> dict:
    """Project one probe observation (structure, hashes, counts only)."""
    key = str(row.get("observation_key") or "")
    if not key:
        raise ValueError("observation_key required")
    attrs = {
        "observation_key": key,
        "probe_key": str(row.get("probe_key") or ""),
        "run_key": str(row.get("run_key") or ""),
        "role": str(row.get("role") or ""),
        "diagnosis_key": str(row.get("diagnosis_key") or ""),
        "trace_key": str(row.get("trace_key") or ""),
        "node_type": str(row.get("node_type") or ""),
        "edge_type": str(row.get("edge_type") or ""),
        "observation_present": int(bool(row.get("observation_present"))),
        "status_value": str(row.get("status_value") or ""),
        "connective_value": str(row.get("connective_value") or ""),
        "question_value": str(row.get("question_value") or ""),
        "requested_value": str(row.get("requested_value") or ""),
        "reply_present": int(bool(row.get("reply_present"))),
        "reply_sha": str(row.get("reply_sha") or ""),
        "reply_len": int(row.get("reply_len") or 0),
        "forbidden_effects": int(row.get("forbidden_effects") or 0),
        "attr_count": len(attr_facts),
        "provenance": str(row.get("provenance") or ""),
    }
    node, created, changed = _ensure_node(
        adapter, OBS_TYPE, "observation_key", key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_observation", node))
        if row.get("trace_key"):
            trace = _find_by_key(
                adapter, TRACE_TYPE, "trace_key", row["trace_key"])
            if trace is not None:
                edges += int(_ensure_edge(
                    adapter, node, "observed_in_trace", trace))
    added_attrs = 0
    for fact in attr_facts:
        attr_key = str(fact.get("attr_key") or "")
        if not attr_key:
            continue
        value = fact.get("value")
        is_string = isinstance(value, str)
        value_text = value if is_string else json.dumps(
            value, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False) if not isinstance(value, (int, float, bool)) \
            and value is not None else str(value)
        fact_key = _sha_obj({"observation_key": key, "attr_key": attr_key})
        fact_attrs = {
            "attr_fact_key": fact_key,
            "observation_key": key,
            "attr_key": attr_key,
            "value_type": type(value).__name__,
            "value_sha": _sha_text(value_text),
            "value_len": len(value_text),
            "is_string": int(is_string),
        }
        fact_node, fact_created, fact_changed = _ensure_node(
            adapter, ATTR_TYPE, "attr_fact_key", fact_key, fact_attrs)
        if fact_created:
            added_attrs += 1
            edges += int(_ensure_edge(adapter, node, "has_repair_attr",
                                      fact_node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "attrs_added": added_attrs, "edges": edges}


def project_validation_case(adapter: Any, case: dict) -> dict:
    manifest_sha = str(case.get("manifest_sha") or "")
    case_key = str(case.get("case_key") or "")
    node_key = f"{manifest_sha}:{case_key}"
    attrs = {
        "node_key": node_key,
        "manifest_sha": manifest_sha,
        "case_key": case_key,
        "family": str(case.get("family") or ""),
        "positive": int(bool(case.get("positive"))),
        "is_control": int(bool(case.get("is_control"))),
        "expected_kind": str(case.get("expected_kind") or ""),
        "expected_surface": str(case.get("expected_surface") or ""),
        "expected_phrase": str(case.get("expected_phrase") or ""),
        "wrong_surface": str(case.get("wrong_surface") or ""),
        "forbid_present": int(bool(case.get("forbid_present"))),
        "prompt_sha": str(case.get("prompt_sha") or ""),
        "trace_key": str(case.get("trace_key") or ""),
        "provenance": "frozen_validation_manifest",
    }
    node, created, changed = _ensure_node(
        adapter, VCASE_TYPE, "node_key", node_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_validation_case", node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_validation_result(adapter: Any, row: dict) -> dict:
    manifest_sha = str(row.get("manifest_sha") or "")
    arm_key = str(row.get("arm_key") or "")
    case_key = str(row.get("case_key") or "")
    node_key = f"{manifest_sha}:{arm_key}:{case_key}"
    attrs = {
        "node_key": node_key,
        "manifest_sha": manifest_sha,
        "arm_key": arm_key,
        "proposal_key": str(row.get("proposal_key") or ""),
        "proposal_kind": str(row.get("proposal_kind") or ""),
        "case_key": case_key,
        "reply_present": int(bool(row.get("reply_present"))),
        "released_reply": str(row.get("released_reply") or "")[:4000],
        "reply_sha": str(row.get("reply_sha") or ""),
        "route": str(row.get("route") or ""),
        "baseline_reply_present": int(
            bool(row.get("baseline_reply_present"))),
        "baseline_reply_sha": str(row.get("baseline_reply_sha") or ""),
        "baseline_route": str(row.get("baseline_route") or ""),
        "baseline_forbidden_effects": int(
            row.get("baseline_forbidden_effects") or 0),
        "forbidden_effects": int(row.get("forbidden_effects") or 0),
        "invariants_ok": int(bool(row.get("invariants_ok", True))),
        "observation_answered": int(
            bool(row.get("observation_answered"))),
        "consumer_route": int(bool(row.get("consumer_route"))),
        "new_nodes": int(row.get("new_nodes") or 0),
        "new_edges": int(row.get("new_edges") or 0),
        "effects_ok": int(bool(row.get("effects_ok"))),
        "rules_preserved": int(bool(row.get("rules_preserved"))),
        "provenance": str(row.get("provenance") or ""),
    }
    node, created, changed = _ensure_node(
        adapter, VRESULT_TYPE, "node_key", node_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_validation_result", node))
        case_node = _find_by_key(
            adapter, VCASE_TYPE, "node_key",
            f"{manifest_sha}:{case_key}")
        if case_node is not None:
            edges += int(_ensure_edge(
                adapter, node, "for_case", case_node))
    return {"node": _mid(node), "created": created, "changed": changed,
            "edges": edges}


def project_control_event(adapter: Any, *, action: str,
                          target_repair_key: str,
                          control_key: str | None = None) -> dict:
    if action not in {"withdraw", "restore"}:
        raise ValueError("control action must be withdraw or restore")
    if not control_key:
        count = 0
        for node in adapter.s.nodes(CONTROL_TYPE):
            if not adapter.s.has_node(node):
                continue
            attrs = adapter.s.node(node).get("attrs") or {}
            if (attrs.get("action") == action
                    and attrs.get("target_repair_key") == target_repair_key):
                count += 1
        control_key = f"ctl:{action}:{_sha_text(target_repair_key)[:12]}:{count + 1}"
    attrs = {
        "control_key": control_key,
        "action": action,
        "target_repair_key": target_repair_key,
        "status": "pending",
        "provenance": "operator_control",
    }
    node, created, changed = _ensure_node(
        adapter, CONTROL_TYPE, "control_key", control_key, attrs)
    edges = 0
    if created:
        edges += int(_ensure_edge(adapter, adapter.agent,
                                  "has_repair_control_event", node))
    return {"node": _mid(node), "control_key": control_key,
            "created": created, "changed": changed, "edges": edges}


# ---------------------------------------------------------------------------
# Privacy-safe mechanical readback
# ---------------------------------------------------------------------------

def _rows(adapter: Any, node_type: str) -> list[dict]:
    out = []
    try:
        for node in adapter.s.nodes(node_type):
            if not adapter.s.has_node(node):
                continue
            attrs = dict(adapter.s.node(node).get("attrs") or {})
            attrs["_id"] = _mid(node)
            out.append(attrs)
    except Exception:
        return []
    return out


def diagnosis_rows(adapter: Any) -> list[dict]:
    keys = ("diagnosis_key", "knowledge_key", "capability_key",
            "evidence_sha", "trace_sha256", "checkpoint_sha256",
            "supported_template_key", "falsified_task_template_key",
            "probe_family", "provenance", "lineage_current",
            "current_worker_sha", "curiosity_generation", "status")
    return [{k: row.get(k) for k in keys} for row in _rows(
        adapter, DIAGNOSIS_TYPE)]


def run_rows(adapter: Any) -> list[dict]:
    keys = ("run_key", "status", "repro_status", "outcome",
            "worker_checkpoint_sha", "worker_generation",
            "validation_manifest_sha", "diagnosis_key", "evidence_sha",
            "capability_key", "adopted_repair_key", "input_digest")
    return [{k: row.get(k) for k in keys if k in row} for row in _rows(
        adapter, RUN_TYPE)]


def mapping_rows(adapter: Any) -> list[dict]:
    keys = ("mapping_key", "kind", "status", "connective",
            "earlier_attr", "later_attr", "evidence_case_first",
            "evidence_case_second", "template_json", "witness_json",
            "provenance")
    rows = []
    for row in _rows(adapter, MAPPING_TYPE):
        item = {k: row.get(k) for k in keys if k in row}
        item["template_sha"] = _sha_text(row.get("template_json"))
        item["witness_sha"] = _sha_text(row.get("witness_json"))
        item.pop("template_json", None)
        item.pop("witness_json", None)
        rows.append(item)
    return rows


def contrast_rows(adapter: Any) -> list[dict]:
    keys = ("case_key", "observation_key", "probe_key", "trace_key",
            "connective", "question", "requested_order", "earlier_attr",
            "later_attr", "earlier_value_sha", "later_value_sha", "status",
            "provenance")
    return [{k: row.get(k) for k in keys} for row in _rows(
        adapter, CASE_TYPE)]


def trace_rows(adapter: Any) -> list[dict]:
    keys = ("trace_key", "execution_verified", "first_label",
            "second_label", "first_label_sha", "second_label_sha",
            "trace_sha256", "event_count", "provenance")
    return [{k: row.get(k) for k in keys} for row in _rows(
        adapter, TRACE_TYPE)]


def proposal_rows(adapter: Any) -> list[dict]:
    keys = ("proposal_key", "run_key", "diagnosis_key", "kind",
            "mapping_kind", "rule_shape_key", "validation_manifest_sha",
            "parent_checkpoint_sha", "status", "provenance",
            "created_by_rule")
    rows = []
    for row in _rows(adapter, PROPOSAL_TYPE):
        item = {k: row.get(k) for k in keys if k in row}
        item["rule_sha"] = _sha_text(row.get("rule_json"))
        item["rule_json"] = row.get("rule_json")
        rows.append(item)
    return rows


def adopted_rows(adapter: Any) -> list[dict]:
    keys = ("repair_key", "proposal_key", "run_key", "diagnosis_key",
            "mapping_kind", "rule_shape_key", "validation_manifest_sha",
            "parent_checkpoint_sha", "status", "provenance",
            "inverse_action")
    rows = []
    for row in _rows(adapter, ADOPTED_TYPE):
        item = {k: row.get(k) for k in keys if k in row}
        item["rule_sha"] = _sha_text(row.get("rule_json"))
        item["rule_json"] = row.get("rule_json")
        rows.append(item)
    return rows


def rejection_rows(adapter: Any) -> list[dict]:
    keys = ("rejection_key", "proposal_key", "run_key", "diagnosis_key",
            "reason", "provenance", "status")
    return [{k: row.get(k) for k in keys if k in row} for row in _rows(
        adapter, REJECTION_TYPE)]


def score_rows(adapter: Any) -> list[dict]:
    keys = ("score_key", "arm_key", "case_key", "manifest_sha", "family",
            "positive", "is_control", "correct", "regression",
            "forbidden", "provenance")
    return [{k: row.get(k) for k in keys} for row in _rows(
        adapter, SCORE_TYPE)]


def control_rows(adapter: Any) -> list[dict]:
    keys = ("control_key", "action", "target_repair_key", "status",
            "provenance")
    return [{k: row.get(k) for k in keys if k in row} for row in _rows(
        adapter, CONTROL_TYPE)]


def installed_mapping_rows(adapter: Any, repair_key: str) -> list[dict]:
    """Read adopted repair + installed derived mappings for delivery."""
    out = []
    for node in adapter.s.nodes(ADOPTED_TYPE):
        if not adapter.s.has_node(node):
            continue
        attrs = dict(adapter.s.node(node).get("attrs") or {})
        if str(attrs.get("repair_key") or "") != str(repair_key):
            continue
        mapping_nodes = []
        try:
            for cand in adapter.inner.neighbours(node, "installs_mapping"):
                if adapter.s.has_node(cand):
                    mapping_nodes.append(cand)
        except Exception:
            mapping_nodes = []
        mappings = []
        for mn in mapping_nodes:
            mattrs = dict(adapter.s.node(mn).get("attrs") or {})
            mappings.append({
                "mapping_key": mattrs.get("mapping_key"),
                "connective": mattrs.get("connective"),
                "earlier_attr": mattrs.get("earlier_attr"),
                "later_attr": mattrs.get("later_attr"),
                "kind": mattrs.get("kind"),
                "status": mattrs.get("status"),
                "template_json": mattrs.get("template_json"),
                "witness_json": mattrs.get("witness_json"),
                "provenance": mattrs.get("provenance"),
            })
        out.append({
            "repair_key": attrs.get("repair_key"),
            "status": attrs.get("status"),
            "mapping_kind": attrs.get("mapping_kind"),
            "rule_json": attrs.get("rule_json"),
            "rule_sha": _sha_text(attrs.get("rule_json")),
            "proposal_key": attrs.get("proposal_key"),
            "validation_manifest_sha": attrs.get("validation_manifest_sha"),
            "parent_checkpoint_sha": attrs.get("parent_checkpoint_sha"),
            "mappings": mappings,
        })
    return out


def repair_counts(adapter: Any) -> dict:
    def n(node_type: str) -> int:
        try:
            return sum(1 for node in adapter.s.nodes(node_type)
                       if adapter.s.has_node(node))
        except Exception:
            return 0

    def by_status(node_type: str, key: str = "status") -> dict:
        out: dict[str, int] = {}
        for row in _rows(adapter, node_type):
            value = str(row.get(key) or "")
            out[value] = out.get(value, 0) + 1
        return dict(sorted(out.items()))

    return {
        "policies": n(POLICY_TYPE),
        "templates": n(TEMPLATE_TYPE),
        "runs": n(RUN_TYPE),
        "runs_by_status": by_status(RUN_TYPE),
        "diagnoses": n(DIAGNOSIS_TYPE),
        "diagnoses_by_status": by_status(DIAGNOSIS_TYPE),
        "observations": n(OBS_TYPE),
        "observation_attrs": n(ATTR_TYPE),
        "traces": n(TRACE_TYPE),
        "contrast_cases": n(CASE_TYPE),
        "mappings": n(MAPPING_TYPE),
        "mappings_by_kind_status": by_status(MAPPING_TYPE, "kind"),
        "proposals": n(PROPOSAL_TYPE),
        "proposals_by_status": by_status(PROPOSAL_TYPE),
        "validation_cases": n(VCASE_TYPE),
        "validation_results": n(VRESULT_TYPE),
        "validation_scores": n(SCORE_TYPE),
        "adopted_repairs": n(ADOPTED_TYPE),
        "adopted_by_status": by_status(ADOPTED_TYPE),
        "rejections": n(REJECTION_TYPE),
        "controls": n(CONTROL_TYPE),
        "forbidden_teacher_requests": n("TeacherRequest"),
        "forbidden_teacher_evidence": n("TeacherEvidence"),
        "forbidden_host_actions": n("HostAction"),
    }
