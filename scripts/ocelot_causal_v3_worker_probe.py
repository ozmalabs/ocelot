#!/usr/bin/env python3
"""Fresh-subprocess ordinary-worker probe for causal investigator v3.

This helper imports the UNMODIFIED ``scripts/ocelot_independent_worker.py``
module and calls its ``_apply_turn`` exactly as the worker intake does, on a
standalone reloaded checkpoint.  It imports NO causal-investigator module,
injects no parse candidate, does not patch anything and never saves the
checkpoint.  It reads back graph facts (including per-turn changed text-bearing
nodes and session-partition edges) and reports them as JSON.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

WORKER_PATH = ROOT / "scripts/ocelot_independent_worker.py"
INVESTIGATOR_PREFIXES = (
    "domains.autonomous_causal_investigator",
    "scripts.ocelot_autonomous_causal_investigator",
    "ocelot_autonomous_causal_investigator",
    "ocelot_causal_v2_worker_probe",
    "ocelot_causal_v3_worker_probe",
)
TEXT_NODE_TYPES = (
    "Message", "TemporalOrderingObservation",
    "ConversationTaskOperationPlan", "LocalCueQuery",
    "LocalCueStatement", "LocalCueSource", "CausalV2ParseCandidate",
    "TeacherRequest", "Proposition", "LocalCueGap",
    "LocalCueObservedRole",
)


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_text(value: object) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


def _safe(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_safe(v) for v in value]
    return str(value)


def _load_worker():
    spec = importlib.util.spec_from_file_location(
        "ocelot_ordinary_independent_worker", WORKER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load ordinary worker module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _investigator_modules() -> list[str]:
    out = []
    for name in sorted(sys.modules):
        if any(name == prefix or name.startswith(prefix + ".")
               for prefix in INVESTIGATOR_PREFIXES):
            out.append(name)
    return out


def _node_id(value):
    return int(getattr(value, "value", value))


def _snapshot_text_nodes(agent) -> dict[str, str]:
    snap: dict[str, str] = {}
    for node_type in TEXT_NODE_TYPES:
        try:
            nodes = agent.s.nodes(node_type)
        except Exception:
            continue
        for node in nodes:
            if not agent.s.has_node(node):
                continue
            attrs = _safe(agent.s.node(node).get("attrs") or {})
            snap[str(_node_id(node))] = json.dumps(
                {"type": node_type, "attrs": attrs},
                sort_keys=True, ensure_ascii=False)
    return snap


def _changed_nodes(agent, before: dict[str, str]) -> list[dict]:
    after = _snapshot_text_nodes(agent)
    changed = []
    for nid, encoded in after.items():
        if before.get(nid) == encoded:
            continue
        row = json.loads(encoded)
        changed.append({
            "id": int(nid),
            "type": row["type"],
            "attrs": row["attrs"],
        })
    changed.sort(key=lambda row: row["id"])
    return changed


def _candidate_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.neighbours(mid, "has_causal_v2_parse_candidate"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            rows.append({
                key: _safe(attrs.get(key)) for key in (
                    "status", "reason", "kind", "connective", "clause_a",
                    "clause_b", "requested_order", "list_order",
                    "temporal_count", "guard_temporal_unique",
                    "guard_boundary_unique", "guard_no_negation",
                    "guard_explicit_order", "guard_query_force",
                    "guard_clauses_valid", "template_key", "source",
                )
            })
    except Exception:
        pass
    return rows


def _session_of(agent, node) -> str:
    try:
        if node is None or not agent.s.has_node(node):
            return ""
        attrs = agent.s.node(node).get("attrs") or {}
        return str(attrs.get("session_id") or "")
    except Exception:
        return ""


def _edge_targets(agent, node, edge_type) -> list[dict]:
    rows = []
    try:
        for target in agent.inner.neighbours(node, edge_type):
            if not agent.s.has_node(target):
                continue
            attrs = agent.s.node(target).get("attrs") or {}
            rows.append({
                "id": _node_id(target),
                "type": str(agent.s.node(target).get("type") or ""),
                "session_id": str(attrs.get("session_id") or ""),
                "session_stamped": attrs.get("session_stamped"),
            })
    except Exception:
        pass
    return rows


def _observation_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.neighbours(
                mid, "has_temporal_order_observation"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            row = {
                key: _safe(attrs.get(key)) for key in (
                    "status", "question", "connective", "clause_a",
                    "clause_b", "requested_order", "list_order", "source",
                    "reply_minted", "session_id", "session_stamped",
                    "session_partition_mismatch", "partition_reason",
                )
            }
            row["id"] = _node_id(node)
            row["derived_from"] = _edge_targets(
                agent, node, "derived_from_temporal_observation")
            row["uses_prior_turn"] = _edge_targets(
                agent, node, "uses_prior_user_turn")
            rows.append(row)
    except Exception:
        pass
    return rows


def _plan_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.neighbours(
                mid, "has_conversation_task_plan"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            rows.append({
                "operation": attrs.get("operation"),
                "status": attrs.get("status"),
                "reply_len": len(str(attrs.get("reply") or "")),
                "reply_sha256": _sha_text(attrs.get("reply")),
                "reply": _safe(attrs.get("reply")),
            })
    except Exception:
        pass
    return rows


def _reply_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.in_neighbours(mid, "responds_to"):
            if not agent.s.has_node(node):
                continue
            if agent.s.node(node).get("type") != "Message":
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if attrs.get("from") != "agent":
                continue
            rows.append({
                "id": _node_id(node),
                "text": _safe(attrs.get("text")),
                "kind": attrs.get("kind"),
                "session_id": attrs.get("session_id"),
                "session_stamped": attrs.get("session_stamped"),
                "answers_temporal_ordering": [
                    _node_id(target) for target in (
                        agent.inner.neighbours(
                            node, "answers_temporal_ordering")
                        if hasattr(agent.inner, "neighbours") else [])
                    if agent.s.has_node(target)],
            })
    except Exception:
        pass
    rows.sort(key=lambda row: row["id"])
    return rows


def _safe_counts(agent) -> dict:
    def count(node_type: str) -> int:
        try:
            return sum(1 for node in agent.s.nodes(node_type)
                       if agent.s.has_node(node))
        except Exception:
            return 0

    return {
        "TeacherRequest": count("TeacherRequest"),
        "TeacherEvidence": count("TeacherEvidence"),
        "HostAction": count("HostAction"),
        "LocalLessonOrigin": count("LocalLessonOrigin"),
        "LessonCandidate": count("LessonCandidate"),
        "TemporalOrderingObservation": count("TemporalOrderingObservation"),
        "CausalV2ParseCandidate": count("CausalV2ParseCandidate"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--request-json", required=True)
    parser.add_argument("--speaker", default="IndependentCausal")
    args = parser.parse_args(argv)
    request = json.loads(args.request_json)
    turns = request.get("turns") or []
    checkpoint = Path(args.checkpoint).expanduser().resolve()
    if not checkpoint.is_file():
        print(json.dumps({"status": "error", "error": "checkpoint_missing"}))
        return 1
    worker = _load_worker()
    worker.configure_worker_policies  # touch module attr (no runtime patching)
    worker_sha = _sha_bytes(WORKER_PATH.read_bytes())
    checkpoint_sha = _sha_bytes(checkpoint.read_bytes())
    agent = None
    results: list[dict] = []
    try:
        agent = worker.WorldAdapter.load(str(checkpoint))
        worker.configure_worker_policies(agent)
        # Match the worker loop's pre-intake settle (mechanical rule run).
        worker._settle_rules(agent)
        safety_before = _safe_counts(agent)
        rule_count_before = len(agent.inner.export_rules())
        for index, turn in enumerate(turns):
            text = str(turn.get("text") or "")
            session_id = str(turn.get("session_id") or f"probe:{index}")
            payload = {
                "session_id": session_id,
                "speaker": str(turn.get("speaker") or args.speaker),
                "text": text,
            }
            if turn.get("source_id"):
                payload["source_id"] = str(turn["source_id"])
            event = {
                "event_key": f"probe:{session_id}:{index}",
                "provenance": {
                    "producer": "ocelot_causal_v3_worker_probe",
                    "source": "fresh_isolated_probe",
                    "observed_at": "probe",
                },
            }
            before_text = _snapshot_text_nodes(agent)
            res = worker._apply_turn(
                agent, payload, event=event,
                event_sha256=_sha_text(text))
            reply = str(res.get("released_reply") or "")
            mid = None
            row_mid = (res.get("message") or {}).get("message_id")
            if row_mid is not None:
                try:
                    import substrate_rs as srs
                    mid = srs.NodeID(int(row_mid))
                except Exception:
                    mid = None
            message_attrs = {}
            follows_rows = []
            if mid is not None and agent.s.has_node(mid):
                raw_attrs = agent.s.node(mid).get("attrs") or {}
                message_attrs = {
                    key: _safe(raw_attrs.get(key)) for key in (
                        "comp_kind", "comp_intent", "comp_dispatch_path",
                        "communication_route", "conversation_task_plan_id",
                        "session_id", "session_stamped",
                        "session_partition_source",
                        "session_partition_blocked",
                        "session_partition_reason",
                        "session_partition_cross_turn",
                        "session_followup_restored",
                    )
                }
                follows_rows = _edge_targets(agent, mid, "follows_turn")
            results.append({
                "turn_index": index,
                "session_id": session_id,
                "message_id": row_mid,
                "text_sha256": _sha_text(text),
                "released_reply": reply,
                "reply_sha256": _sha_text(reply),
                "reply_len": len(reply),
                "message": message_attrs,
                "follows_turn": follows_rows,
                "parse_candidates": _candidate_rows(agent, mid)
                if mid is not None else [],
                "observations": _observation_rows(agent, mid)
                if mid is not None else [],
                "plans": _plan_rows(agent, mid)
                if mid is not None else [],
                "replies": _reply_rows(agent, mid)
                if mid is not None else [],
                "changed_text_nodes": _changed_nodes(agent, before_text),
                "query": _safe(res.get("query") or {}),
            })
        rule_count_after = len(agent.inner.export_rules())
        counts = _safe_counts(agent)
        deltas = {
            key: int(counts.get(key) or 0) - int(safety_before.get(key) or 0)
            for key in sorted(set(counts) | set(safety_before))
        }
        out = {
            "status": "ok",
            "worker_source_sha256": worker_sha,
            "worker_module_file": str(Path(worker.__file__).resolve()),
            "checkpoint_sha256": checkpoint_sha,
            "rule_count_before": rule_count_before,
            "rule_count_after": rule_count_after,
            "turns": results,
            "last_reply": results[-1]["released_reply"] if results else "",
            "safety_counts_before": safety_before,
            "safety_counts": counts,
            "safety_delta": deltas,
            "imported_investigator_modules": _investigator_modules(),
        }
        print(json.dumps(out, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({
            "status": "error",
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            "imported_investigator_modules": _investigator_modules(),
        }, sort_keys=True))
        return 1
    finally:
        if agent is not None:
            try:
                agent.close()
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
