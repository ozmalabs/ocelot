"""Mechanical validation/readback for audited refinement handoff records.

Only strict schema/provenance validation and graph-node projection live here;
whether a fully valid observation closes a gap is decided by Rust rules in
``seeds/autonomous_experiment_refinement_verified_handoff.json``.
"""
from __future__ import annotations
import hashlib, json
from typing import Any

OBSERVATION_SCHEMA = "ocelot.curiosity_observation.v1"
PAYLOAD_SCHEMA = "ocelot.verified_experiment_refinement_outcome.v1"
PRODUCER = "ocelot-autonomous-experiment-refinement"
SOURCE_KIND = "independent_oracle_refinement_verdict.v1"
POLICY_TYPE = "RefinementVerifiedHandoffPolicy"
EXTERNAL_OBS_TYPE = "CuriosityExternalObservation"
REQUEST_TYPE = "CuriosityObservationRequest"
GAP_TYPE = "CuriosityGap"


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _find_by_key(agent: Any, node_type: str, key: str, value: Any) -> Any | None:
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


def _ensure_edge(agent: Any, src: Any, edge_type: str, tgt: Any) -> bool:
    try:
        for cand in agent.inner.neighbours(src, edge_type):
            if _mid(cand) == _mid(tgt):
                return False
    except Exception:
        pass
    agent.inner.add_edge_unchecked(src, edge_type, tgt)
    return True


def validate_observation_record(obj: Any, *, expected_worker_sha: str = "") -> tuple[dict | None, str | None]:
    if not isinstance(obj, dict):
        return None, "record_not_object"
    if obj.get("schema") != OBSERVATION_SCHEMA:
        return None, "observation_schema_mismatch"
    observation_key = obj.get("observation_key")
    request_key = obj.get("request_key")
    observed_kind = obj.get("observed_kind")
    observed_value = obj.get("observed_value")
    if not isinstance(observation_key, str) or not observation_key.strip():
        return None, "missing_observation_key"
    if not isinstance(request_key, str) or not request_key.strip():
        return None, "missing_request_key"
    if not isinstance(observed_kind, str) or not observed_kind.strip():
        return None, "missing_observed_kind"
    if not isinstance(observed_value, str) or not observed_value.strip():
        return None, "missing_observed_value"
    if len(observed_value) > 16384:
        return None, "observed_value_too_large"
    prov = obj.get("provenance")
    if not isinstance(prov, dict):
        return None, "missing_provenance"
    if prov.get("producer") != PRODUCER:
        return None, "producer_not_trusted_refinement_module"
    if prov.get("source") != SOURCE_KIND:
        return None, "unsupported_source"
    observed_at = prov.get("observed_at")
    source_sha = prov.get("source_sha256")
    payload_sha = prov.get("payload_sha256")
    if not isinstance(observed_at, str) or not observed_at.strip():
        return None, "missing_observed_at"
    if not isinstance(payload_sha, str) or payload_sha != _sha_bytes(
            observed_value.encode("utf-8")):
        return None, "payload_sha256_mismatch"
    try:
        payload = json.loads(observed_value)
    except Exception:
        return None, "observed_value_not_json"
    if not isinstance(payload, dict):
        return None, "payload_not_object"
    if payload.get("schema") != PAYLOAD_SCHEMA:
        return None, "payload_schema_mismatch"
    verdict = payload.get("verdict")
    if verdict not in ("confirmed_gap", "refuted_gap"):
        return None, "unsupported_or_non_genuine_verdict"
    if payload.get("request_key") != request_key:
        return None, "payload_request_key_mismatch"
    if payload.get("observed_kind") != observed_kind:
        return None, "payload_observed_kind_mismatch"
    if payload.get("fully_validated") != 1:
        return None, "not_fully_validated"
    if payload.get("daemon_contacted") is not False:
        return None, "daemon_contact_not_disclaimed"
    def int_field(name: str) -> int | None:
        value = payload.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            return None
        return int(value)
    pos_pass = int_field("positive_passes")
    pos_total = int_field("positive_total")
    ctl_pass = int_field("control_passes")
    ctl_total = int_field("control_total")
    neg = int_field("negative_results")
    fp = int_field("false_positives")
    oracle_ok = int_field("oracle_verified")
    controls_present = int_field("controls_present")
    if None in (pos_pass, pos_total, ctl_pass, ctl_total, neg, fp,
                oracle_ok, controls_present):
        return None, "invalid_outcome_counters"
    if pos_total < 1 or pos_pass > pos_total:
        return None, "invalid_positive_counters"
    if ctl_total < 1 or ctl_pass > ctl_total:
        return None, "missing_matched_controls"
    if controls_present != 1 or oracle_ok != 1:
        return None, "unverified_oracle_or_controls"
    if fp != 0:
        return None, "false_positive_present"
    if verdict == "confirmed_gap":
        if pos_pass != 0 or pos_pass >= pos_total:
            return None, "confirmed_verdict_inconsistent_with_counters"
    else:
        if pos_pass != pos_total:
            return None, "refuted_verdict_inconsistent_with_counters"
    for key in ("subject_key", "gap_key", "evidence_sha", "capability_key",
                "family_key", "oracle_sha256"):
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            return None, f"missing_{key}"
    worker_sha = payload.get("worker_checkpoint_sha256")
    if not isinstance(worker_sha, str) or len(worker_sha) != 64:
        return None, "missing_worker_checkpoint_sha"
    if expected_worker_sha and worker_sha != expected_worker_sha:
        return None, "worker_checkpoint_sha_mismatch"
    oracle_sha = payload.get("oracle_sha256")
    if not isinstance(oracle_sha, str) or len(oracle_sha) != 64:
        return None, "invalid_oracle_sha256"
    if source_sha != oracle_sha:
        return None, "source_sha256_not_oracle_digest"
    trace_sha = payload.get("trace_sha256")
    if trace_sha is None:
        trace_sha = ""
    if not isinstance(trace_sha, str):
        return None, "invalid_trace_sha256"
    return {
        "observation_key": observation_key,
        "request_key": request_key,
        "observed_kind": observed_kind,
        "observed_value": observed_value,
        "producer": PRODUCER,
        "source": SOURCE_KIND,
        "observed_at": observed_at,
        "source_sha256": source_sha,
        "payload_sha256": payload_sha,
        "verdict": verdict,
        "family_key": payload["family_key"],
        "subject_key": payload["subject_key"],
        "gap_key": payload["gap_key"],
        "evidence_sha": payload["evidence_sha"],
        "capability_key": payload["capability_key"],
        "positive_passes": pos_pass,
        "positive_total": pos_total,
        "control_passes": ctl_pass,
        "control_total": ctl_total,
        "negative_results": neg,
        "false_positives": fp,
        "oracle_verified": 1.0,
        "controls_present": 1.0,
        "fully_validated": 1.0,
        "worker_checkpoint_sha256": worker_sha,
        "oracle_sha256": oracle_sha,
        "trace_sha256": trace_sha,
    }, None


def project_audited_observation(agent: Any, parsed: dict) -> dict:
    observation_key = str(parsed["observation_key"])
    existing = _find_by_key(agent, EXTERNAL_OBS_TYPE, "observation_key", observation_key)
    if existing is not None:
        attrs = agent.s.node(existing).get("attrs") or {}
        same = (str(attrs.get("observed_value") or "") == str(parsed["observed_value"])
                and str(attrs.get("payload_sha256") or "") == str(parsed["payload_sha256"]))
        return {"status": "duplicate" if same else "conflict",
                "node": _mid(existing), "created": False, "changed": False}
    request = _find_by_key(agent, REQUEST_TYPE, "request_key", parsed["request_key"])
    if request is None:
        return {"status": "unknown_request", "node": None, "created": False, "changed": False}
    req_attrs = agent.s.node(request).get("attrs") or {}
    if str(req_attrs.get("requested_observation") or "") != str(parsed["observed_kind"]):
        return {"status": "requested_observation_mismatch", "node": None, "created": False, "changed": False}
    if str(req_attrs.get("gap_key") or "") != str(parsed["gap_key"]):
        return {"status": "request_gap_mismatch", "node": None, "created": False, "changed": False}
    if str(req_attrs.get("evidence_sha") or "") != str(parsed["evidence_sha"]):
        return {"status": "request_evidence_mismatch", "node": None, "created": False, "changed": False}
    gap = _find_by_key(agent, GAP_TYPE, "gap_key", parsed["gap_key"])
    if gap is None:
        return {"status": "unknown_gap", "node": None, "created": False, "changed": False}
    attrs = {
        "observation_key": observation_key,
        "request_key": str(parsed["request_key"]),
        "observed_kind": str(parsed["observed_kind"]),
        "observed_value": str(parsed["observed_value"]),
        "provenance_verified": 0.0,
        "audited_verified": 1.0,
        "fully_validated": 1.0,
        "status": "observed",
        "producer": str(parsed["producer"]),
        "source": str(parsed["source"]),
        "observed_at": str(parsed["observed_at"]),
        "source_sha256": str(parsed["source_sha256"]),
        "payload_sha256": str(parsed["payload_sha256"]),
        "outcome_verdict": str(parsed["verdict"]),
        "experiment_family": str(parsed["family_key"]),
        "subject_key": str(parsed["subject_key"]),
        "gap_key": str(parsed["gap_key"]),
        "evidence_sha": str(parsed["evidence_sha"]),
        "capability_key": str(parsed["capability_key"]),
        "positive_passes": int(parsed["positive_passes"]),
        "positive_total": int(parsed["positive_total"]),
        "control_passes": int(parsed["control_passes"]),
        "control_total": int(parsed["control_total"]),
        "negative_results": int(parsed["negative_results"]),
        "false_positives": int(parsed["false_positives"]),
        "oracle_verified": 1.0,
        "controls_present": 1.0,
        "worker_checkpoint_sha256": str(parsed["worker_checkpoint_sha256"]),
        "oracle_sha256": str(parsed["oracle_sha256"]),
        "trace_sha256": str(parsed.get("trace_sha256") or ""),
    }
    node = agent.s.add_node(EXTERNAL_OBS_TYPE, attrs)
    _ensure_edge(agent, agent.agent, "has_curiosity_external_observation", node)
    _ensure_edge(agent, node, "responds_to_request", request)
    return {"status": "accepted", "node": _mid(node), "created": True, "changed": True}


def counts(agent: Any) -> dict:
    def ct(kind: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind) if agent.s.has_node(node))
        except Exception:
            return 0
    def cw(kind: str, key: str, value: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(kind)
                       if agent.s.has_node(node)
                       and str((agent.s.node(node).get("attrs") or {}).get(key)) == value)
        except Exception:
            return 0
    return {
        "external_observations": ct(EXTERNAL_OBS_TYPE),
        "witnesses_independent": cw("CuriosityWitness", "kind",
                                    "independent_refinement_oracle_witness"),
        "conclusions_confirmed": cw("CuriosityConclusion", "outcome",
                                    "independent_oracle_refinement_gap_confirmed"),
        "conclusions_refuted": cw("CuriosityConclusion", "outcome",
                                  "independent_oracle_refinement_gap_refuted"),
        "retained_verified": sum(
            1 for node in agent.s.nodes("CuriosityRetainedKnowledge")
            if agent.s.has_node(node)
            and str((agent.s.node(node).get("attrs") or {}).get(
                "supported_template_key") or "") == "independent_oracle_refinement_gap_confirmed"
            and str((agent.s.node(node).get("attrs") or {}).get("status") or "") == "retained"),
        "observation_requests_pending": cw(REQUEST_TYPE, "status", "pending"),
        "observation_requests_fulfilled": cw(REQUEST_TYPE, "status", "fulfilled"),
        "gaps_investigated_confirmed": cw(GAP_TYPE, "status", "investigated_gap_confirmed"),
        "gaps_refuted_current_worker": cw(GAP_TYPE, "status", "refuted_current_worker_answers"),
        "gaps_awaiting_observation": cw(GAP_TYPE, "status", "awaiting_observation"),
        "retained_knowledge_total": ct("CuriosityRetainedKnowledge"),
        "rules": len(agent.inner.export_rules()),
    }


__all__ = ["OBSERVATION_SCHEMA", "PAYLOAD_SCHEMA", "PRODUCER", "SOURCE_KIND",
           "POLICY_TYPE", "EXTERNAL_OBS_TYPE", "REQUEST_TYPE", "GAP_TYPE",
           "validate_observation_record", "project_audited_observation", "counts"]
