#!/usr/bin/env python3
"""Fresh-subprocess ordinary-worker probe for causal investigator v2.

This helper imports the UNMODIFIED ``scripts/ocelot_independent_worker.py``
module and calls its ``_apply_turn`` exactly as the worker intake does, on a
standalone reloaded checkpoint.  It imports NO causal-investigator module,
injects no parse candidate, monkeypatches nothing and never saves the
checkpoint.  It only reads back graph facts and reports them as JSON.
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
)


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_text(value: object) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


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
            # The probe module itself is running as __main__, not this name.
            out.append(name)
    return out


def _candidate_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.neighbours(mid, "has_causal_v2_parse_candidate"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            rows.append({
                key: attrs.get(key) for key in (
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


def _observation_rows(agent, mid) -> list[dict]:
    rows = []
    try:
        for node in agent.inner.neighbours(
                mid, "has_temporal_order_observation"):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            rows.append({
                key: attrs.get(key) for key in (
                    "status", "question", "connective", "clause_a",
                    "clause_b", "requested_order", "list_order", "source",
                    "reply_minted",
                )
            })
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
            })
    except Exception:
        pass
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
    worker.configure_worker_policies  # touch module attr (no monkeypatch)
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
                    "producer": "ocelot_causal_v2_worker_probe",
                    "source": "fresh_isolated_probe",
                    "observed_at": "probe",
                },
            }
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
            if mid is not None and agent.s.has_node(mid):
                raw_attrs = agent.s.node(mid).get("attrs") or {}
                message_attrs = {
                    key: raw_attrs.get(key) for key in (
                        "comp_kind", "comp_intent", "comp_dispatch_path",
                        "communication_route", "conversation_task_plan_id",
                    )
                }
            results.append({
                "turn_index": index,
                "message_id": row_mid,
                "text_sha256": _sha_text(text),
                "released_reply": reply,
                "reply_sha256": _sha_text(reply),
                "reply_len": len(reply),
                "message": message_attrs,
                "parse_candidates": _candidate_rows(agent, mid)
                if mid is not None else [],
                "observations": _observation_rows(agent, mid)
                if mid is not None else [],
                "plans": _plan_rows(agent, mid)
                if mid is not None else [],
                "query": res.get("query") or {},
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
