"""Mechanical projection for live local conversation/signal evidence.

Only external I/O translation lives here: validated evidence payloads become
substrate nodes with explicit provenance.  Every decision (prediction mint,
correction residual, unresolved-concern pursuit, discriminating observation
request, resolution, dedup/retirement) lives in the graph rules of
``seeds/local_conversation_signal_learning.json`` running in the Rust
runtime.  Nothing here selects a lesson, request, outcome or meaning.
"""
from __future__ import annotations

from typing import Any

POLICY_TYPE = "LocalSignalLearningPolicy"
OBSERVATION_TYPE = "LocalConversationObservation"
PREDICTION_TYPE = "LocalPrediction"
CORRECTION_TYPE = "LocalCorrectionObservation"
CONCERN_OBSERVATION_TYPE = "LocalConcernObservation"
INDEPENDENT_OUTCOME_TYPE = "LocalIndependentOutcome"
RESIDUAL_TYPE = "LocalPredictionResidual"
CONCERN_TYPE = "LocalConcern"
REQUEST_TYPE = "LocalDiscriminatingObservationRequest"

RESOLVED_STATUSES = frozenset({
    "resolved", "retired", "processed", "closed", "done", "dismissed",
})


def _mid(node: Any) -> int:
    return int(getattr(node, "value", node))


def _norm(text: Any) -> str:
    return " ".join(str(text or "").casefold().split())


def _existing(agent: Any, node_type: str, key_name: str, key: Any):
    try:
        for node in agent.s.nodes(node_type):
            if not agent.s.has_node(node):
                continue
            if str(agent.s.node(node)["attrs"].get(key_name) or "") == str(key):
                return node
    except Exception:
        pass
    return None


def _provenance_attrs(provenance: Any) -> dict:
    prov = provenance if isinstance(provenance, dict) else {}
    return {
        "producer": str(prov.get("producer") or ""),
        "source": str(prov.get("source") or ""),
        "observed_at": str(prov.get("observed_at") or ""),
        "source_sha256": str(prov.get("source_sha256") or ""),
        "payload_sha256": str(prov.get("payload_sha256") or ""),
    }


def observe_turn_observation(agent: Any, payload: dict, *,
                             event_key: str,
                             message_row: dict | None = None,
                             released_reply: Any = None,
                             query: dict | None = None,
                             provenance: Any = None,
                             event_sha256: str = "") -> Any | None:
    """Record one processed local conversation turn as an observation node.

    The daemon's own reply is never persisted as evidence or truth; the
    ``released_reply`` stored here is the worker graph's own released reply
    (its prediction) and is tagged as such.
    """
    key = f"obs:{event_key}"
    existing = _existing(agent, OBSERVATION_TYPE, "observation_key", key)
    if existing is not None:
        return existing
    payload = payload if isinstance(payload, dict) else {}
    query = query if isinstance(query, dict) else {}
    message_row = message_row if isinstance(message_row, dict) else {}
    source_id = str(payload.get("source_id") or event_key)
    session_id = str(payload.get("session_id") or "")
    predicted_value = ""
    for candidate in (
            query.get("answer_surface"),
            query.get("answer_role"),
            message_row.get("dispatch_path"),
            message_row.get("kind"),
    ):
        if candidate:
            predicted_value = str(candidate)
            break
    attrs = {
        "observation_key": key,
        "event_key": str(event_key),
        "source_id": source_id,
        "session_id": session_id,
        "speaker": str(payload.get("speaker") or ""),
        "utterance_lower": _norm(payload.get("text")),
        "message_id": int(message_row.get("message_id") or 0),
        "comp_kind": str(message_row.get("kind") or ""),
        "dispatch_path": str(message_row.get("dispatch_path") or ""),
        "released_reply": str(released_reply or ""),
        "predicted_value": predicted_value,
        "query_answered": float(query.get("answered") or 0.0),
        "query_answer_role": str(query.get("answer_role") or ""),
        "query_answer_surface": str(query.get("answer_surface") or ""),
        "prediction_status": "unrecorded",
        "status": "observed",
        "event_sha256": str(event_sha256),
        "provenance": "local_conversation_turn_observation",
        **_provenance_attrs(provenance),
    }
    node = agent.s.add_node(OBSERVATION_TYPE, attrs)
    agent.inner.add_edge_unchecked(
        agent.agent, "has_local_conversation_observation", node)
    return node


def observe_correction(agent: Any, payload: dict, *,
                       event_key: str, provenance: Any = None,
                       event_sha256: str = "") -> Any | None:
    """Record an explicit structured correction observation (never inferred)."""
    payload = payload if isinstance(payload, dict) else {}
    correction_key = str(payload.get("correction_id") or event_key)
    existing = _existing(
        agent, CORRECTION_TYPE, "correction_key", correction_key)
    if existing is not None:
        return existing
    node = agent.s.add_node(CORRECTION_TYPE, {
        "correction_key": correction_key,
        "event_key": str(event_key),
        "session_id": str(payload.get("session_id") or ""),
        "correction_text_lower": _norm(payload.get("correction_text")),
        "explicit_source": str(payload.get("explicit_source") or ""),
        "target_source_id": str(payload.get("target_source_id") or ""),
        "target_utterance_lower": _norm(payload.get("target_utterance")),
        "status": "observed",
        "event_sha256": str(event_sha256),
        "provenance": "explicit_local_correction_observation",
        **_provenance_attrs(provenance),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_local_correction_observation", node)
    return node


def observe_concern(agent: Any, payload: dict, *,
                    event_key: str, provenance: Any = None,
                    event_sha256: str = "") -> Any | None:
    """Record one structured unresolved-concern snapshot observation."""
    payload = payload if isinstance(payload, dict) else {}
    concern_key = str(payload.get("concern_id") or event_key)
    existing = _existing(
        agent, CONCERN_OBSERVATION_TYPE, "event_key", event_key)
    if existing is not None:
        return existing
    node = agent.s.add_node(CONCERN_OBSERVATION_TYPE, {
        "concern_key": concern_key,
        "event_key": str(event_key),
        "concern_kind": str(payload.get("concern_kind") or "self_concern"),
        "content_lower": _norm(payload.get("content")),
        "source_status": str(payload.get("status") or "unresolved"),
        "session_id": str(payload.get("session_id") or ""),
        "target_source_id": str(payload.get("target_source_id") or ""),
        "status": "observed",
        "event_sha256": str(event_sha256),
        "provenance": "structured_local_concern_observation",
        **_provenance_attrs(provenance),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_local_concern_observation", node)
    return node


def observe_independent_outcome(agent: Any, payload: dict, *,
                                event_key: str, provenance: Any = None,
                                event_sha256: str = "") -> Any | None:
    """Record one independently observable structured outcome event.

    The node carries only explicit fields supplied by the producer; missing
    links/values stay absent so graph rules keep the case pending rather than
    inventing an agreement or a truth value.
    """
    payload = payload if isinstance(payload, dict) else {}
    outcome_key = str(payload.get("event_id") or event_key)
    existing = _existing(
        agent, INDEPENDENT_OUTCOME_TYPE, "outcome_key", outcome_key)
    if existing is not None:
        return existing
    node = agent.s.add_node(INDEPENDENT_OUTCOME_TYPE, {
        "outcome_key": outcome_key,
        "event_key": str(event_key),
        "event_id": str(payload.get("event_id") or ""),
        "outcome_kind": str(payload.get("outcome_kind") or ""),
        "actor_surface_lower": _norm(payload.get("actor_surface")),
        "claim_content_lower": _norm(payload.get("claim_content")),
        "session_id": str(payload.get("session_id") or ""),
        "target_source_id": str(payload.get("target_source_id") or ""),
        "target_prediction_key": str(
            payload.get("target_prediction_key") or ""),
        "target_concern_key": str(payload.get("target_concern_key") or ""),
        "observed_value": str(
            payload.get("observed_prediction_value",
                        payload.get("observed_value", "")) or ""),
        "status": "observed",
        "event_sha256": str(event_sha256),
        "provenance": "independent_observable_outcome",
        **_provenance_attrs(provenance),
    })
    agent.inner.add_edge_unchecked(
        agent.agent, "has_local_independent_outcome", node)
    return node


# ---------------------------------------------------------------------------
# Mechanical readback (tests / report / status)
# ---------------------------------------------------------------------------

def signal_model_counts(adapter: Any) -> dict:
    def count(kind: str) -> int:
        try:
            return len([n for n in adapter.s.nodes(kind)
                        if adapter.s.has_node(n)])
        except Exception:
            return 0

    def count_where(kind: str, predicate) -> int:
        total = 0
        try:
            for node in adapter.s.nodes(kind):
                if adapter.s.has_node(node) and predicate(
                        adapter.s.node(node)["attrs"]):
                    total += 1
        except Exception:
            pass
        return total

    return {
        "conversation_observations": count(OBSERVATION_TYPE),
        "predictions": count(PREDICTION_TYPE),
        "prediction_residuals": count(RESIDUAL_TYPE),
        "open_prediction_residuals": count_where(
            RESIDUAL_TYPE, lambda a: a.get("status") == "open"),
        "correction_observations": count(CORRECTION_TYPE),
        "concern_observations": count(CONCERN_OBSERVATION_TYPE),
        "concerns": count(CONCERN_TYPE),
        "unresolved_concerns": count_where(
            CONCERN_TYPE, lambda a: a.get("status") == "unresolved"),
        "retired_concerns": count_where(
            CONCERN_TYPE, lambda a: a.get("status") == "retired"),
        "independent_outcomes": count(INDEPENDENT_OUTCOME_TYPE),
        "discriminating_requests": count(REQUEST_TYPE),
        "pending_discriminating_requests": count_where(
            REQUEST_TYPE, lambda a: a.get("status") == "pending"),
    }


def signal_rows(adapter: Any) -> dict:
    def rows(kind: str, fields: tuple[str, ...]) -> list[dict]:
        out = []
        try:
            for node in adapter.s.nodes(kind):
                if not adapter.s.has_node(node):
                    continue
                attrs = adapter.s.node(node)["attrs"]
                out.append({"id": _mid(node),
                            **{name: attrs.get(name) for name in fields}})
        except Exception:
            pass
        out.sort(key=lambda row: int(row.get("id") or 0))
        return out

    return {
        "predictions": rows(PREDICTION_TYPE, (
            "prediction_key", "source_id", "session_id", "predicted_value",
            "status", "message_id")),
        "residuals": rows(RESIDUAL_TYPE, (
            "residual_key", "prediction_key", "source_id", "session_id",
            "residual_kind", "observed_basis", "outcome_agreement",
            "status", "pursuit_status", "correction_key", "outcome_key")),
        "corrections": rows(CORRECTION_TYPE, (
            "correction_key", "session_id", "target_source_id",
            "explicit_source", "status")),
        "concerns": rows(CONCERN_TYPE, (
            "concern_key", "concern_kind", "session_id", "status",
            "pursuit_status", "source_status", "target_source_id")),
        "concern_observations": rows(CONCERN_OBSERVATION_TYPE, (
            "concern_key", "concern_kind", "source_status", "session_id",
            "target_source_id", "status")),
        "discriminating_requests": rows(REQUEST_TYPE, (
            "request_key", "target_kind", "target_key", "prediction_key",
            "source_id", "session_id", "requested_observation",
            "discriminating_dimension", "status", "fulfilled_outcome_key")),
        "independent_outcomes": rows(INDEPENDENT_OUTCOME_TYPE, (
            "outcome_key", "outcome_kind", "session_id", "target_source_id",
            "target_prediction_key", "target_concern_key", "observed_value",
            "status")),
        "conversation_observations": rows(OBSERVATION_TYPE, (
            "observation_key", "source_id", "session_id", "message_id",
            "prediction_status", "status")),
    }
