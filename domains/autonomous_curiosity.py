"""Mechanical I/O projection for autonomous curiosity investigation.

Only external data translation lives here: validated daemon concern rows become
neutral ``CuriosityEvidence``/``CuriosityBacklogSnapshot`` nodes, validated
external observations become provenance-tagged nodes, and mechanical
experiment observation facts become observation nodes.  Eligibility, selection,
competing hypotheses, experiment design, judgment, retention, deferral and
reopening are Rust graph rules in ``seeds/autonomous_curiosity_investigation.json``.
No Python code chooses a gap, hypothesis, verdict or meaning here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

POLICY_TYPE = "CuriosityPolicy"
TEMPLATE_TYPE = "CuriosityHypothesisTemplate"
SNAPSHOT_TYPE = "CuriosityBacklogSnapshot"
EVIDENCE_TYPE = "CuriosityEvidence"
RUN_TYPE = "CuriosityRun"
GAP_TYPE = "CuriosityGap"
INVESTIGATION_TYPE = "CuriosityInvestigation"
HYPOTHESIS_TYPE = "CuriosityHypothesis"
EXPERIMENT_TYPE = "CuriosityExperiment"
OBSERVATION_TYPE = "CuriosityObservation"
TRACE_TYPE = "CuriosityTraceObservation"
PROBE_TYPE = "CuriosityProbeObservation"
WITNESS_TYPE = "CuriosityWitness"
CONCLUSION_TYPE = "CuriosityConclusion"
RETAINED_TYPE = "CuriosityRetainedKnowledge"
REQUEST_TYPE = "CuriosityObservationRequest"
EXTERNAL_OBS_TYPE = "CuriosityExternalObservation"
CONTROL_TYPE = "CuriosityControlEvent"

QUOTE_CHARS = "\"'“”‘’"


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


def _clean_text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _text_field(value: Any, limit: int = 200) -> str:
    text = _clean_text(value).strip()
    return text[:limit]


def _bounded_text(value: Any, max_chars: int) -> tuple[str, bool]:
    text = _clean_text(value)
    if not text:
        return "", True
    if len(text) > int(max_chars):
        return "", False
    return text, True


def _evidence_exists(agent: Any, evidence_sha: str) -> Any | None:
    try:
        for node in agent.s.nodes(EVIDENCE_TYPE):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get("evidence_sha") or "") == (
                    evidence_sha):
                return node
    except Exception:
        pass
    return None


def _node_with_key(agent: Any, node_type: str, key_name: str,
                   key_value: str) -> Any | None:
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get(key_name) or "") == str(
                    key_value):
                return node
    except Exception:
        pass
    return None


def normalize_concern_row(row: Any, *, max_text_chars: int = 8000
                          ) -> dict | None:
    """Mechanically translate one API concern row into neutral fields."""
    if not isinstance(row, dict):
        return None
    from_message = _clean_text(row.get("from_message"))
    content = _clean_text(row.get("content"))
    if not from_message and not content:
        return None
    status = _text_field(row.get("status"), 80)
    source = _text_field(row.get("source"), 80)
    kind = _text_field(row.get("kind"), 80)
    evidence_sha = _sha_obj({
        "content": content,
        "from_message": from_message,
    })
    input_text, within_bound = _bounded_text(from_message, max_text_chars)
    has_input = 1.0 if (input_text and within_bound) else 0.0
    question_count = from_message.count("?")
    quote_count = sum(from_message.count(ch) for ch in QUOTE_CHARS)
    sentence_count = sum(from_message.count(ch) for ch in ".?!")
    if sentence_count <= 0:
        sentence_count = 1
    return {
        "evidence_sha": evidence_sha,
        "content_sha": _sha_bytes(content.encode("utf-8")),
        "status": status,
        "source": source,
        "kind": kind,
        "has_input": has_input,
        "question_count": question_count,
        "quote_count": quote_count,
        "sentence_count": sentence_count,
        "input_text": input_text if has_input else "",
        "source_id_digest": _sha_bytes(
            str(row.get("id") or "").encode("utf-8")),
        "promoted_count": len(row.get("promoted_to") or [])
        if isinstance(row.get("promoted_to"), list) else 0,
    }


def evidence_variant_key(item: dict) -> str:
    """Stable key for one projected row variant (never id/timestamp)."""
    return _sha_obj({
        "evidence_sha": item.get("evidence_sha"),
        "content_sha": item.get("content_sha"),
        "status": item.get("status"),
        "source": item.get("source"),
        "kind": item.get("kind"),
        "has_input": float(item.get("has_input") or 0.0),
        "question_count": int(item.get("question_count") or 0),
        "quote_count": int(item.get("quote_count") or 0),
        "sentence_count": int(item.get("sentence_count") or 0),
    })


def project_backlog(agent: Any, rows: list[Any], *,
                    max_rows: int = 1200,
                    max_text_chars: int = 8000) -> dict:
    """Mechanically project a backlog snapshot and its concern row variants.

    Rows are deduplicated into neutral variants keyed by evidence payload +
    structural projection fields (never id or timestamp).  A snapshot marks
    which variants are current; repeated identical snapshots mutate nothing.
    """
    counts = {
        "rows_seen": len(rows),
        "rows_projected": 0,
        "rows_skipped_over_bound": max(0, len(rows) - int(max_rows)),
        "malformed_rows": 0,
        "evidence_added": 0,
        "evidence_updated": 0,
        "snapshot_added": 0,
        "snapshot_unchanged": 0,
        "snapshot_sha256": "",
        "changed": False,
    }
    unique: dict[str, dict] = {}
    for row in rows[:int(max_rows)]:
        item = normalize_concern_row(row, max_text_chars=max_text_chars)
        if item is None:
            counts["malformed_rows"] += 1
            continue
        key = evidence_variant_key(item)
        item["variant_key"] = key
        unique[key] = item
    counts["rows_projected"] = len(rows[:int(max_rows)])
    variant_keys = sorted(unique)
    snapshot_sha = _sha_obj({
        "variants": variant_keys,
    })
    counts["snapshot_sha256"] = snapshot_sha
    try:
        prior_snapshot = _node_with_key(
            agent, SNAPSHOT_TYPE, "snapshot_sha", snapshot_sha)
    except Exception:
        prior_snapshot = None
    snapshot_node = prior_snapshot
    if prior_snapshot is None:
        snapshot_node = agent.s.add_node(SNAPSHOT_TYPE, {
            "snapshot_sha": snapshot_sha,
            "row_count": len(rows[:int(max_rows)]),
            "variant_count": len(variant_keys),
            "evidence_count": len({item["evidence_sha"]
                                   for item in unique.values()}),
            "provenance": "loopback_read_only_self_concerns",
            "endpoint_host": "127.0.0.1",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_backlog_snapshot", snapshot_node)
        counts["snapshot_added"] = 1
        counts["changed"] = True
    else:
        counts["snapshot_unchanged"] = 1
    current_by_key: dict[str, Any] = {}
    try:
        for node in agent.s.nodes(EVIDENCE_TYPE):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node)["attrs"]
            key = str(attrs.get("variant_key") or "")
            if key:
                current_by_key[key] = node
    except Exception:
        current_by_key = {}
    for key, item in unique.items():
        existing = current_by_key.get(key)
        if existing is None:
            node = agent.s.add_node(EVIDENCE_TYPE, {
                "variant_key": key,
                "evidence_sha": item["evidence_sha"],
                "content_sha": item["content_sha"],
                "status": item["status"],
                "source": item["source"],
                "kind": item["kind"],
                "has_input": item["has_input"],
                "question_count": item["question_count"],
                "quote_count": item["quote_count"],
                "sentence_count": item["sentence_count"],
                "input_text": item["input_text"],
                "source_id_digest": item["source_id_digest"],
                "promoted_count": item["promoted_count"],
                "in_current_snapshot": 1.0,
                "capability_status": "pending",
                "provenance": "historical_backlog_evidence",
            })
            agent.inner.add_edge_unchecked(
                agent.agent, "has_curiosity_evidence", node)
            if snapshot_node is not None:
                agent.inner.add_edge_unchecked(
                    node, "observed_in_snapshot", snapshot_node)
            counts["evidence_added"] += 1
            counts["changed"] = True
        else:
            attrs = agent.s.node(existing)["attrs"]
            if float(attrs.get("in_current_snapshot") or 0.0) != 1.0:
                agent.inner.set_attr(existing, "in_current_snapshot", 1.0)
                counts["evidence_updated"] += 1
                counts["changed"] = True
    for key, node in current_by_key.items():
        if key in unique:
            continue
        attrs = agent.s.node(node)["attrs"]
        if float(attrs.get("in_current_snapshot") or 0.0) != 0.0:
            agent.inner.set_attr(node, "in_current_snapshot", 0.0)
            counts["evidence_updated"] += 1
            counts["changed"] = True
    return counts


def project_replay_observation(agent: Any, *, experiment_key: str,
                               investigation_key: str, gap_key: str,
                               facts: dict, provenance: str) -> Any | None:
    observation_key = "obs:" + str(experiment_key)
    existing = _node_with_key(
        agent, OBSERVATION_TYPE, "observation_key", observation_key)
    if existing is not None:
        return existing
    node = agent.s.add_node(OBSERVATION_TYPE, {
        "observation_key": observation_key,
        "experiment_key": str(experiment_key),
        "investigation_key": str(investigation_key),
        "gap_key": str(gap_key),
        "probe_kind": "worker_checkpoint_replay",
        "checkpoint_sha256": str(facts.get("checkpoint_sha256") or ""),
        "checkpoint_generation": int(facts.get("checkpoint_generation") or 0),
        "reply_present": float(facts.get("reply_present") or 0.0),
        "reply_len": int(facts.get("reply_len") or 0),
        "reply_text": str(facts.get("reply_text") or ""),
        "temporal_observation_present": float(
            facts.get("temporal_observation_present") or 0.0),
        "temporal_observation_status": str(
            facts.get("temporal_observation_status") or "none"),
        "temporal_connective": str(facts.get("temporal_connective") or ""),
        "temporal_clause_a": str(facts.get("temporal_clause_a") or ""),
        "temporal_clause_b": str(facts.get("temporal_clause_b") or ""),
        "temporal_requested_order": str(
            facts.get("temporal_requested_order") or ""),
        "adopted_binding_count": int(facts.get("adopted_binding_count") or 0),
        "query_answered": float(facts.get("query_answered") or 0.0),
        "forbidden_effects": int(facts.get("forbidden_effects") or 0),
        "teacher_or_host_effects": int(
            facts.get("teacher_or_host_effects") or 0),
        "lesson_staging_effects": int(
            facts.get("lesson_staging_effects") or 0),
        "turn_new_nodes": int(facts.get("turn_new_nodes") or 0),
        "turn_new_edges": int(facts.get("turn_new_edges") or 0),
        "status": "observed",
        "provenance": str(provenance),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_curiosity_observation", node)
    return node


def project_trace_observation(agent: Any, *, experiment_key: str,
                              investigation_key: str, trace: dict,
                              probes: list[dict]) -> dict:
    trace_key = "tobs:" + str(experiment_key)
    trace_node = _node_with_key(
        agent, TRACE_TYPE, "observation_key", trace_key)
    if trace_node is None:
        trace_node = agent.s.add_node(TRACE_TYPE, {
            "observation_key": trace_key,
            "experiment_key": str(experiment_key),
            "investigation_key": str(investigation_key),
            "trace_sha256": str(trace.get("trace_sha256") or ""),
            "checkpoint_sha256": str(trace.get("checkpoint_sha256") or ""),
            "execution_verified": float(
                trace.get("execution_verified") or 0.0),
            "event_count": int(trace.get("event_count") or 0),
            "status": "observed",
            "provenance": "executed_local_trace_sandbox",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_trace_observation", trace_node)
    probe_nodes = []
    for item in probes:
        probe_key = "probe:" + str(experiment_key) + ":" + str(
            item.get("case_id") or "")
        existing = _node_with_key(
            agent, PROBE_TYPE, "probe_key", probe_key)
        if existing is not None:
            probe_nodes.append(existing)
            continue
        node = agent.s.add_node(PROBE_TYPE, {
            "probe_key": probe_key,
            "experiment_key": str(experiment_key),
            "investigation_key": str(investigation_key),
            "case_id": str(item.get("case_id") or ""),
            "mention_order_reversed": float(
                item.get("mention_order_reversed") or 0.0),
            "order_answer_label": str(
                item.get("order_answer_label") or ""),
            "order_other_label": str(item.get("order_other_label") or ""),
            "surface_first_label": str(
                item.get("surface_first_label") or ""),
            "reply_present": float(item.get("reply_present") or 0.0),
            "reply_len": int(item.get("reply_len") or 0),
            "reply_text": str(item.get("reply_text") or ""),
            "trace_sha256": str(trace.get("trace_sha256") or ""),
            "checkpoint_sha256": str(
                trace.get("checkpoint_sha256") or ""),
            "status": "observed",
            "provenance": "disposable_worker_checkpoint_fork",
        })
        agent.inner.add_edge_unchecked(
            agent.agent, "has_curiosity_probe_observation", node)
        agent.inner.add_edge_unchecked(
            node, "tests_trace", trace_node)
        probe_nodes.append(node)
    # Link experiment later by the caller through the experiment node lookup.
    return {"trace_node": trace_node, "probe_nodes": probe_nodes}


def link_observation_to_experiment(agent: Any, observation_node: Any,
                                   experiment_node: Any) -> None:
    if observation_node is not None and experiment_node is not None:
        agent.inner.add_edge_unchecked(
            observation_node, "observed_for_experiment", experiment_node)
        agent.inner.add_edge_unchecked(
            experiment_node, "has_curiosity_observation", observation_node)


def project_external_observation(agent: Any, event: dict) -> Any | None:
    observation_key = str(event.get("observation_key") or "")
    if not observation_key:
        return None
    existing = _node_with_key(
        agent, EXTERNAL_OBS_TYPE, "observation_key", observation_key)
    if existing is not None:
        return existing
    prov = event.get("provenance") or {}
    node = agent.s.add_node(EXTERNAL_OBS_TYPE, {
        "observation_key": observation_key,
        "request_key": str(event.get("request_key") or ""),
        "observed_kind": str(event.get("observed_kind") or ""),
        "observed_value": str(event.get("observed_value") or ""),
        "provenance_verified": 1.0,
        "status": "observed",
        "producer": str(prov.get("producer") or ""),
        "source": str(prov.get("source") or ""),
        "observed_at": str(prov.get("observed_at") or ""),
        "source_sha256": str(prov.get("source_sha256") or ""),
        "payload_sha256": str(prov.get("payload_sha256") or ""),
        "event_sha256": str(event.get("event_sha256") or ""),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_curiosity_external_observation", node)
    request_key = str(event.get("request_key") or "")
    if request_key:
        try:
            for request in agent.s.nodes(REQUEST_TYPE):
                if not agent.s.has_node(request):
                    continue
                if str(agent.s.node(request)["attrs"].get("request_key")
                       or "") == request_key:
                    agent.inner.add_edge_unchecked(
                        node, "responds_to_request", request)
        except Exception:
            pass
    return node


def add_control_event(agent: Any, *, action: str, knowledge_key: str,
                      control_key: str) -> Any:
    node = agent.s.add_node(CONTROL_TYPE, {
        "control_key": str(control_key),
        "action": str(action),
        "knowledge_key": str(knowledge_key),
        "status": "pending",
        "provenance": "operator_control_event",
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_curiosity_control_event", node)
    return node


# ---------------------------------------------------------------------------
# Mechanical readback (privacy-safe counts/structural rows only)
# ---------------------------------------------------------------------------

def curiosity_counts(agent: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return sum(1 for n in agent.s.nodes(kind)
                       if agent.s.has_node(n))
        except Exception:
            return 0

    def count_where(kind: str, predicate) -> int:
        total = 0
        try:
            for node in agent.s.nodes(kind):
                if not agent.s.has_node(node):
                    continue
                if predicate(agent.s.node(node)["attrs"]):
                    total += 1
        except Exception:
            pass
        return total

    return {
        "snapshots": count(SNAPSHOT_TYPE),
        "evidence": count(EVIDENCE_TYPE),
        "evidence_by_status": {
            status: count_where(
                EVIDENCE_TYPE, lambda a, s=status: a.get("status") == s)
            for status in (
                sorted({str(agent.s.node(n)["attrs"].get("status") or "")
                        for n in agent.s.nodes(EVIDENCE_TYPE)
                        if agent.s.has_node(n)}))
        },
        "evidence_by_source": {
            source: count_where(
                EVIDENCE_TYPE, lambda a, s=source: a.get("source") == s)
            for source in (
                sorted({str(agent.s.node(n)["attrs"].get("source") or "")
                        for n in agent.s.nodes(EVIDENCE_TYPE)
                        if agent.s.has_node(n)}))
        },
        "runs": count(RUN_TYPE),
        "gaps": count(GAP_TYPE),
        "gaps_open": count_where(GAP_TYPE, lambda a: a.get("status") == "open"),
        "gaps_selected": count_where(
            GAP_TYPE, lambda a: a.get("status") == "selected"),
        "gaps_awaiting_observation": count_where(
            GAP_TYPE, lambda a: a.get("status") == "awaiting_observation"),
        "gaps_investigated_confirmed": count_where(
            GAP_TYPE, lambda a: a.get("status")
            == "investigated_gap_confirmed"),
        "gaps_refuted_current_answers": count_where(
            GAP_TYPE, lambda a: a.get("status")
            == "refuted_current_worker_answers"),
        "gaps_reopened_new_observation": count_where(
            GAP_TYPE, lambda a: a.get("status")
            == "investigated_with_new_observation"),
        "gaps_stale_closed": count_where(
            GAP_TYPE, lambda a: a.get("status") == "stale_closed"),
        "investigations": count(INVESTIGATION_TYPE),
        "investigations_active": count_where(
            INVESTIGATION_TYPE, lambda a: a.get("status") == "active"),
        "investigations_awaiting_observation": count_where(
            INVESTIGATION_TYPE,
            lambda a: a.get("status") == "awaiting_observation"),
        "investigations_complete": count_where(
            INVESTIGATION_TYPE, lambda a: a.get("status") == "complete"),
        "hypotheses": count(HYPOTHESIS_TYPE),
        "hypotheses_supported": count_where(
            HYPOTHESIS_TYPE, lambda a: a.get("status") == "supported"),
        "hypotheses_falsified": count_where(
            HYPOTHESIS_TYPE, lambda a: a.get("status") == "falsified"),
        "hypotheses_candidate": count_where(
            HYPOTHESIS_TYPE, lambda a: a.get("status") == "candidate"),
        "hypotheses_deferred": count_where(
            HYPOTHESIS_TYPE,
            lambda a: a.get("status") == "deferred_pending_observation"),
        "experiments": count(EXPERIMENT_TYPE),
        "experiments_pending": count_where(
            EXPERIMENT_TYPE, lambda a: a.get("status") == "pending"),
        "experiments_resolved": count_where(
            EXPERIMENT_TYPE, lambda a: a.get("status") == "resolved"),
        "observations": count(OBSERVATION_TYPE),
        "trace_observations": count(TRACE_TYPE),
        "probe_observations": count(PROBE_TYPE),
        "witnesses": count(WITNESS_TYPE),
        "conclusions": count(CONCLUSION_TYPE),
        "retained_knowledge": count(RETAINED_TYPE),
        "retained_active": count_where(
            RETAINED_TYPE, lambda a: a.get("status") == "retained"),
        "retained_withdrawn": count_where(
            RETAINED_TYPE, lambda a: a.get("status") == "withdrawn"),
        "retained_superseded": count_where(
            RETAINED_TYPE,
            lambda a: a.get("status") == "superseded_by_fresh_evidence"),
        "observation_requests": count(REQUEST_TYPE),
        "observation_requests_pending": count_where(
            REQUEST_TYPE, lambda a: a.get("status") == "pending"),
        "observation_requests_fulfilled": count_where(
            REQUEST_TYPE, lambda a: a.get("status") == "fulfilled"),
        "external_observations": count(EXTERNAL_OBS_TYPE),
        "control_events": count(CONTROL_TYPE),
        "teacher_requests": count("TeacherRequest"),
        "teacher_evidence": count("TeacherEvidence"),
        "host_actions": count("HostAction"),
        "rules": len(agent.inner.export_rules()),
    }


def structural_rows(agent: Any) -> dict:
    """Return only provenance/structure fields; never raw input/reply text."""
    def rows(kind: str, keys: tuple[str, ...], predicate=None) -> list[dict]:
        out = []
        try:
            for node in agent.s.nodes(kind):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                if predicate is not None and not predicate(attrs):
                    continue
                out.append({
                    "id": _mid(node),
                    **{key: attrs.get(key) for key in keys},
                })
        except Exception:
            return out
        out.sort(key=lambda row: int(row.get("id") or 0))
        return out

    return {
        "gaps": rows(GAP_TYPE, (
            "gap_key", "evidence_sha", "capability_key", "status",
            "prior_knowledge_key", "retained_applied", "reopened",
        )),
        "hypotheses": rows(HYPOTHESIS_TYPE, (
            "hypothesis_key", "template_key", "hypothesis_kind", "status",
            "investigation_key",
        )),
        "experiments": rows(EXPERIMENT_TYPE, (
            "experiment_key", "probe_kind", "status", "investigation_key",
        )),
        "retained_knowledge": rows(RETAINED_TYPE, (
            "knowledge_key", "status", "capability_key", "probe_family",
            "supported_template_key", "falsified_task_template_key",
            "source_gap_key", "evidence_sha", "checkpoint_sha256",
            "trace_sha256", "reopen_policy",
        )),
        "conclusions": rows(CONCLUSION_TYPE, (
            "conclusion_key", "outcome", "gap_key",
            "conclusion_investigation_key", "reused_knowledge_key",
        )),
        "observation_requests": rows(REQUEST_TYPE, (
            "request_key", "gap_key", "capability_key",
            "requested_observation", "discriminating_dimension", "status",
        )),
        "control_events": rows(CONTROL_TYPE, (
            "control_key", "action", "knowledge_key", "status",
        )),
    }


__all__ = [
    "POLICY_TYPE", "TEMPLATE_TYPE", "SNAPSHOT_TYPE", "EVIDENCE_TYPE",
    "RUN_TYPE", "GAP_TYPE", "INVESTIGATION_TYPE", "HYPOTHESIS_TYPE",
    "EXPERIMENT_TYPE", "OBSERVATION_TYPE", "TRACE_TYPE", "PROBE_TYPE",
    "WITNESS_TYPE", "CONCLUSION_TYPE", "RETAINED_TYPE", "REQUEST_TYPE",
    "EXTERNAL_OBS_TYPE", "CONTROL_TYPE", "normalize_concern_row",
    "evidence_variant_key", "project_backlog", "project_replay_observation",
    "project_trace_observation", "link_observation_to_experiment",
    "project_external_observation", "add_control_event",
    "curiosity_counts", "structural_rows",
]
