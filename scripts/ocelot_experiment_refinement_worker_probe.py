#!/usr/bin/env python3
"""Fresh-subprocess ordinary-worker probe for experiment refinement.

Imports the UNMODIFIED ``scripts/ocelot_independent_worker.py`` module and
calls its ``_apply_turn`` exactly as worker intake does on a disposable
checkpoint copy.  It imports no refinement module, injects no parse facts,
patches nothing and never saves the checkpoint.  It returns real released
replies and graph safety/effect deltas as JSON.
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
FORBIDDEN_TYPES = (
    "TeacherRequest", "TeacherEvidence", "HostAction",
    "LocalLessonOrigin", "LessonCandidate",
)
REFINEMENT_PREFIXES = (
    "domains.autonomous_experiment_refinement",
    "scripts.ocelot_autonomous_experiment_refinement",
    "scripts.ocelot_experiment_refinement_worker_probe",
    "ocelot_autonomous_experiment_refinement",
    "ocelot_experiment_refinement_worker_probe",
)


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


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
        "ocelot_ordinary_independent_worker_refinement_probe", WORKER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load ordinary worker module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _refinement_modules() -> list[str]:
    out = []
    for name in sorted(sys.modules):
        if any(name == prefix or name.startswith(prefix + ".")
               for prefix in REFINEMENT_PREFIXES):
            out.append(name)
    return out


def _counts(agent) -> dict:
    out = {}
    for node_type in FORBIDDEN_TYPES:
        try:
            out[node_type] = sum(1 for node in agent.s.nodes(node_type)
                                 if agent.s.has_node(node))
        except Exception:
            out[node_type] = 0
    return out


def _count_type(agent, node_type: str) -> int:
    try:
        return sum(1 for node in agent.s.nodes(node_type)
                   if agent.s.has_node(node))
    except Exception:
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", required=True)
    parser.add_argument("--request-json", required=True)
    parser.add_argument("--speaker", default="IndependentRefinementProbe")
    args = parser.parse_args(argv)
    request = json.loads(args.request_json)
    turns = request.get("turns") or []
    checkpoint = Path(args.checkpoint).expanduser().resolve()
    if not checkpoint.is_file():
        print(json.dumps({"status": "error", "error": "checkpoint_missing"}))
        return 1
    worker = _load_worker()
    worker_sha = _sha_bytes(WORKER_PATH.read_bytes())
    checkpoint_sha = _sha_bytes(checkpoint.read_bytes())
    agent = None
    results = []
    try:
        agent = worker.WorldAdapter.load(str(checkpoint))
        worker.configure_worker_policies(agent)
        worker._settle_rules(agent)
        safety_before = _counts(agent)
        nodes_before_all = int(agent.s.node_count())
        edges_before_all = int(agent.s.edge_count())
        for index, turn in enumerate(turns):
            text = str(turn.get("text") or "")
            session_id = str(turn.get("session_id") or f"probe:{index}")
            payload = {
                "session_id": session_id,
                "speaker": str(turn.get("speaker") or args.speaker),
                "text": text,
            }
            event = {
                "event_key": f"refinement-probe:{index}:{session_id}",
                "provenance": {
                    "producer": "ocelot-experiment-refinement-probe",
                    "source": "fresh_disposable_ordinary_worker_turn",
                    "observed_at": "probe",
                },
            }
            nodes_before = int(agent.s.node_count())
            edges_before = int(agent.s.edge_count())
            safe_before = _counts(agent)
            res = worker._apply_turn(
                agent, payload, event=event,
                event_sha256=_sha_bytes(text.encode("utf-8")))
            safe_after = _counts(agent)
            reply = str(res.get("released_reply") or "")
            results.append({
                "turn_index": index,
                "session_id": session_id,
                "released_reply": reply,
                "reply_sha256": _sha_bytes(reply.encode("utf-8")),
                "reply_len": len(reply),
                "reply_present": 1.0 if reply.strip() else 0.0,
                "message": _safe((res.get("message") or {})),
                "forbidden_delta": {
                    key: int(safe_after[key]) - int(safe_before[key])
                    for key in FORBIDDEN_TYPES
                },
                "turn_new_nodes": int(agent.s.node_count()) - nodes_before,
                "turn_new_edges": int(agent.s.edge_count()) - edges_before,
                "changed_proposition_nodes": _count_type(
                    agent, "Proposition"),
            })
        safety_after = _counts(agent)
        out = {
            "status": "ok",
            "worker_source_sha256": worker_sha,
            "checkpoint_sha256": checkpoint_sha,
            "turns": results,
            "last_reply": results[-1]["released_reply"] if results else "",
            "safety_delta": {
                key: int(safety_after[key]) - int(safety_before[key])
                for key in FORBIDDEN_TYPES
            },
            "total_new_nodes": int(agent.s.node_count()) - nodes_before_all,
            "total_new_edges": int(agent.s.edge_count()) - edges_before_all,
            "rule_count": int(len(agent.inner.export_rules())),
            "imported_refinement_modules": _refinement_modules(),
        }
        print(json.dumps(out, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        print(json.dumps({
            "status": "error",
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            "imported_refinement_modules": _refinement_modules(),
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
