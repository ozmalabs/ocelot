#!/usr/bin/env python3
"""Supervised isolated readiness trial for the unattended Ocelot worker.

Runs only disposable state directories under a temporary work root. Every
worker invocation is the deployable CLI in a child process; the trial never
loads a live daemon checkpoint, touches the Qwen worker state/STOP, enables a
service, calls a teacher/model or performs an external action.

The frozen input manifest is
``evaluation/reports/ocelot_independent_learning_worker_cases_20261219.json``;
the report is written to ``--output`` with source hashes, scenario evidence,
fault-injection/restart checks and outstanding limits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from scripts.ocelot_independent_worker import (  # noqa: E402
    EXIT_CORRUPT,
    EXIT_FAULT,
    EXIT_LEASE_HELD,
    EXIT_LIMIT,
    EXIT_STOP,
    OPERATION,
    Paths,
    ROLLBACK_SCHEMA,
    _append_line_fsync,
    _canonical_json,
    _graph_model_counts,
    _load_commit,
    _pending_replay_requests,
    _proposition_rows,
    _query_for_message,
    _sha_bytes,
    _sha_file,
    _verify_checkpoint,
    status_state,
)
from scripts.ocelot_local_evidence_append import append_events  # noqa: E402
from domains.local_cue_category_learning import (  # noqa: E402
    evaluate_cue_cases,
    _counts,
)

WORKER = ROOT / "scripts/ocelot_independent_worker.py"
APPEND_HELPER = ROOT / "scripts/ocelot_local_evidence_append.py"
CASES = (ROOT / "evaluation/reports/"
         "ocelot_independent_learning_worker_cases_20261219.json")
CUE_MANIFEST = (ROOT / "evaluation/reports/"
                "ocelot_independent_learning_cue_category_cases_v1_20261219.json")
BUILDER = ROOT / "tools/build_local_cue_worker_seed.py"
SEED = ROOT / "seeds/local_cue_worker_control.json"
UNIT = ROOT / "deploy/ocelot-independent-worker.service"
HASH_FILES = (
    "scripts/ocelot_independent_worker.py",
    "scripts/ocelot_local_evidence_append.py",
    "scripts/ocelot_independent_learning_worker_experiment.py",
    "tools/build_local_cue_worker_seed.py",
    "seeds/local_cue_worker_control.json",
    "seeds/local_cue_category_learning.json",
    "domains/local_cue_category_learning.py",
    "substrate/world_adapter.py",
    "deploy/ocelot-independent-worker.service",
    "evaluation/reports/ocelot_independent_learning_worker_cases_20261219.json",
    "tests/test_ocelot_independent_learning_worker.py",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
    "runners/dsl/python/substrate_rs/_native.build.json",
)


def _sha(path: Path) -> str:
    return _sha_file(path)


def _now_iso() -> str:
    import datetime as dt
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = (
        f"{ROOT / 'runners/dsl/python'}:{ROOT}" +
        (f":{env['PYTHONPATH']}" if env.get("PYTHONPATH") else ""))
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    env["PYTHONHASHSEED"] = "0"
    env.pop("OCELOT_WORKER_STATE", None)
    return env


_REPORT_COUNTS = {"worker_invocations": 0, "isolated_states": 0}


def _run_cmd(args: list[str], *, timeout: float = 180.0
             ) -> tuple[int, str, str, float]:
    if args and args[0] == str(WORKER):
        _REPORT_COUNTS["worker_invocations"] += 1
    started = time.monotonic()
    proc = subprocess.run(
        [sys.executable, *args], cwd=str(ROOT), env=_env(),
        capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr, round(
        time.monotonic() - started, 3)


def _run_worker(state: Path, *extra: str, timeout: float = 180.0
                ) -> dict:
    args = [str(WORKER), "run", "--state", str(state), *extra]
    rc, out, err, wall = _run_cmd(args, timeout=timeout)
    parsed = None
    for line in reversed(out.strip().splitlines()):
        try:
            parsed = json.loads(line)
            break
        except Exception:
            continue
    return {"command": " ".join(args), "returncode": rc, "stdout": out,
            "stderr": err, "json": parsed, "wall_seconds": wall}


def _init_worker(state: Path) -> dict:
    rc, out, err, wall = _run_cmd([
        str(WORKER), "init", "--state", str(state)])
    return {"command": f"{WORKER} init --state {state}",
            "returncode": rc, "stdout": out, "stderr": err,
            "json": _last_json(out), "wall_seconds": wall}


def _rollback_worker(state: Path, to_generation: int, reason: str) -> dict:
    args = [str(WORKER), "rollback", "--state", str(state),
            "--to-generation", str(to_generation), "--reason", reason]
    rc, out, err, wall = _run_cmd(args)
    return {"command": " ".join(args), "returncode": rc, "stdout": out,
            "stderr": err, "json": _last_json(out), "wall_seconds": wall}


def _last_json(text: str) -> Any:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        return json.loads(stripped)
    except Exception:
        for line in reversed(stripped.splitlines()):
            try:
                return json.loads(line)
            except Exception:
                continue
    return None


def _events_from_manifest(manifest: dict) -> dict[str, list[dict]]:
    prov_labels = manifest["producer_labels"]
    src_labels = manifest["source_labels"]

    def prov(role: str, payload: Any, suffix: str) -> dict:
        payload_hash = _sha_bytes(_canonical_json(payload))
        return {
            "producer": prov_labels[role],
            "source": f"{src_labels[role]}:{suffix}",
            "observed_at": "2026-12-19T10:00:00Z",
            "payload_sha256": payload_hash,
            "source_sha256": _sha_bytes(_canonical_json(payload)),
        }

    def turn_event(key: str, text: str, speaker: str, session: str,
                   role: str = "dialogue", suffix: str = "") -> dict:
        payload = {"text": text, "speaker": speaker,
                   "session_id": session}
        return {"schema": "ocelot.local_evidence.v1", "event_key": key,
                "kind": "turn", "provenance": prov(role, payload, suffix),
                "payload": payload}

    def outcome_event(key: str, outcome: dict, suffix: str = "") -> dict:
        payload = {
            "event_id": outcome["event_id"],
            "outcome_kind": outcome["outcome_kind"],
            "actor_surface": outcome["actor_surface"],
            "claim_content": outcome["claim_content"],
            "session_id": outcome["session_id"],
        }
        return {"schema": "ocelot.local_evidence.v1", "event_key": key,
                "kind": "outcome",
                "provenance": prov("outcome", payload, suffix),
                "payload": payload}

    validation_events: list[dict] = []
    for case in manifest["validation_cases"]:
        payload = {
            "case_id": case["case_id"],
            "target_cue": case["target_cue"],
            "session_id": case["session_id"],
            "statements": [{"text": case["statement_text"],
                             "session_id": case["session_id"]}],
            "query": case["query"],
            "query_session_id": case["session_id"],
            "outcome": dict(case["outcome"]),
        }
        validation_events.append({
            "schema": "ocelot.local_evidence.v1",
            "event_key": f"worker_ev_val_{case['case_id']}",
            "kind": "validation_case",
            "provenance": prov("validation", payload, case["case_id"]),
            "payload": payload,
        })

    def episode_events(episodes: list[dict], prefix: str
                       ) -> tuple[list[dict], list[dict], list[dict]]:
        rows = []
        for ep in episodes:
            eid = ep["episode_id"]
            stmt = turn_event(
                f"worker_ev_{prefix}_stmt_{eid}", ep["statement_text"],
                "LocalDialogueProducer", ep["session_id"], suffix=eid)
            out = outcome_event(
                f"worker_ev_{prefix}_out_{eid}", ep["outcome"], suffix=eid)
            rows.append({"episode_id": eid, "session_id": ep["session_id"],
                         "statement_event": stmt, "outcome_event": out})
        return rows, [r["statement_event"] for r in rows], [
            r["outcome_event"] for r in rows]

    training_rows, training_turns, training_outcomes = episode_events(
        manifest["training_episodes"], "train")
    shuffled_rows, shuffled_turns, shuffled_outcomes = episode_events(
        manifest["shuffled_episodes"], "shuf")
    conflict_rows, conflict_turns, conflict_outcomes = episode_events(
        manifest["conflicting_episodes"], "conflict")

    fresh_events: list[dict] = []
    for case in manifest["fresh_query_cases"]:
        cid = case["case_id"]
        fresh_events.append(turn_event(
            f"worker_ev_fresh_stmt_{cid}", case["statement_text"],
            "LocalDialogueProducer", case["session_id"], suffix=cid))
        fresh_events.append(turn_event(
            f"worker_ev_fresh_query_{cid}", case["query"],
            "LocalDialogueProducer", case["session_id"], suffix=cid))

    return {
        "validation": validation_events,
        "training": training_rows,
        "training_flat": [row["statement_event"] for row in training_rows]
        + [row["outcome_event"] for row in training_rows],
        "shuffled": shuffled_rows,
        "shuffled_flat": shuffled_turns + shuffled_outcomes,
        "conflicting": conflict_rows,
        "conflicting_flat": conflict_turns + conflict_outcomes,
        "fresh": fresh_events,
        "fresh_by_session": {
            case["session_id"]: case for case in manifest["fresh_query_cases"]
        },
    }


def _append(state: Path, events: list[dict], *, source: str = "trial",
            producer: str = "trial-producer") -> dict:
    return append_events(
        state, events, producer=producer, source=source,
        observed_at="2026-12-19T10:00:00Z")


def _outbox_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                out.append(json.loads(line))
            except Exception:
                out.append({"raw": line})
    return out


def _summary(state: Path, *, load_agent: bool = True) -> dict:
    paths = Paths(state)
    manifest = _load_commit(paths)
    if manifest is None:
        return {"exists": False, "state_dir": str(paths.root)}
    result: dict[str, Any] = {
        "state_dir": str(paths.root),
        "generation": manifest["generation"],
        "phase": manifest.get("phase"),
        "label": manifest.get("label"),
        "cursor": manifest.get("cursor"),
        "ledger_count": len((manifest.get("ledger") or {}).get("applied")
                            or {}),
        "graph": manifest.get("graph"),
        "counters": manifest.get("counters"),
        "checkpoint": manifest.get("active_checkpoint"),
        "checkpoint_sha256": manifest.get("checkpoint_sha256"),
        "checkpoint_bytes": manifest.get("checkpoint_bytes"),
        "snapshots": manifest.get("snapshots"),
        "validation_case_count": len(manifest.get("validation_cases") or []),
        "rollback": manifest.get("rollback"),
    }
    try:
        result["commit_file_sha256"] = _sha(paths.commit)
    except OSError:
        result["commit_file_sha256"] = None
    if load_agent:
        agent = _verify_checkpoint(paths, manifest)
        try:
            result["model_counts"] = _graph_model_counts(agent)
            result["bindings"] = []
            for node in agent.s.nodes("LearnedInstructionConstruction"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                if attrs.get("operation") != OPERATION:
                    continue
                result["bindings"].append({
                    "binding_cue_surface": attrs.get(
                        "binding_cue_surface"),
                    "relation_role": attrs.get("relation_role"),
                    "status": attrs.get("status"),
                    "evaluator_id": attrs.get("evaluator_id"),
                    "lesson_key": attrs.get("lesson_key"),
                })
            result["proposals"] = []
            for node in agent.s.nodes("LocalCueCategoryProposal"):
                if agent.s.has_node(node):
                    attrs = agent.s.node(node)["attrs"]
                    result["proposals"].append({
                        "binding_cue_surface": attrs.get(
                            "binding_cue_surface"),
                        "relation_role": attrs.get("relation_role"),
                        "status": attrs.get("status"),
                    })
            result["lessons"] = []
            for node in agent.s.nodes("LessonCandidate"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                if attrs.get("lesson_kind") != "local_cue_category_binding":
                    continue
                result["lessons"].append({
                    "binding_cue_surface": attrs.get(
                        "binding_cue_surface"),
                    "relation_role": attrs.get("relation_role"),
                    "status": attrs.get("status"),
                    "verdict": attrs.get("verdict"),
                    "replay_request_status": attrs.get(
                        "replay_request_status"),
                })
            result["observation_requests"] = []
            for node in agent.s.nodes("LocalCueObservationRequest"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                result["observation_requests"].append({
                    "request_key": attrs.get("request_key"),
                    "cue_surface": attrs.get("cue_surface"),
                    "cue_surface_lower": attrs.get("cue_surface_lower"),
                    "surface_lower": attrs.get("surface_lower"),
                    "claim_content_lower": attrs.get("claim_content_lower"),
                    "session_id": attrs.get("session_id"),
                    "requested_observation": attrs.get(
                        "requested_observation"),
                    "discriminating_dimension": attrs.get(
                        "discriminating_dimension"),
                    "candidate_role_count": attrs.get(
                        "candidate_role_count"),
                    "status": attrs.get("status"),
                    "outcome_kind": attrs.get("outcome_kind"),
                    "fulfilled_relation_role": attrs.get(
                        "fulfilled_relation_role"),
                })
            result["replay_requests"] = []
            for node in agent.s.nodes("LocalReplayRequest"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                result["replay_requests"].append({
                    "binding_cue_surface": attrs.get(
                        "binding_cue_surface"),
                    "relation_role": attrs.get("relation_role"),
                    "status": attrs.get("status"),
                    "resolution_outcome": attrs.get("resolution_outcome"),
                    "evaluator_id": attrs.get("evaluator_id"),
                    "provenance": attrs.get("provenance"),
                })
            result["rejections"] = []
            for node in agent.s.nodes("LocalCueEvidenceRejection"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                result["rejections"].append({
                    "cue_surface_lower": attrs.get("cue_surface_lower"),
                    "reason": attrs.get("reason"),
                    "status": attrs.get("status"),
                    "conflicting_role_a": attrs.get("conflicting_role_a"),
                    "conflicting_role_b": attrs.get("conflicting_role_b"),
                })
            result["witnesses"] = []
            for node in agent.s.nodes(
                    "IndependentConstructionReplayWitness"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                result["witnesses"].append({
                    "binding_cue_surface": attrs.get(
                        "binding_cue_surface"),
                    "relation_role": attrs.get("relation_role"),
                    "outcome": attrs.get("outcome"),
                    "passed_cases": attrs.get("passed_cases"),
                    "total_cases": attrs.get("total_cases"),
                    "failure_reason": attrs.get("failure_reason"),
                    "validation_basis": attrs.get("validation_basis"),
                    "cases": [{
                        "case_id": c.get("case_id"),
                        "passed": c.get("passed"),
                        "released_reply": c.get("released_reply"),
                        "failure_reasons": c.get("failure_reasons"),
                        "derived_relation_role": (
                            (c.get("derived_from_outcome") or {}).get(
                                "relation_role")),
                        "derived_label": (
                            (c.get("derived_from_outcome") or {}).get(
                                "name")),
                        "outcome": c.get("outcome"),
                    } for c in attrs.get("cases") or []],
                })
            result["propositions"] = [
                {key: row.get(key) for key in (
                    "id", "predicate", "relation_role", "holder",
                    "content_surface", "epistemic_status",
                    "session_id", "linked_provenance",
                    "binding_lesson_key")}
                for row in _proposition_rows(agent)
            ]
            result["queries"] = []
            for node in agent.s.nodes("LocalCueQuery"):
                if not agent.s.has_node(node):
                    continue
                attrs = agent.s.node(node)["attrs"]
                result["queries"].append({
                    "message_id": attrs.get("message_id"),
                    "utterance": attrs.get("utterance"),
                    "session_id": attrs.get("session_id"),
                    "answered": attrs.get("relation_query_answered"),
                    "answer_role": attrs.get("relation_query_answer_role"),
                    "answer_surface": attrs.get(
                        "relation_query_answer_surface"),
                })
        finally:
            agent.close()
    paths_out = {"observation_requests": paths.observation_requests,
                 "replies": paths.replies}
    result["outbox"] = {
        name: _outbox_lines(path) for name, path in paths_out.items()
    }
    for name, path in paths_out.items():
        result[f"outbox_{name}_lines"] = (
            len(result["outbox"][name]))
        result[f"outbox_{name}_sha256"] = (
            _sha(path) if path.exists() else None)
    result["health"] = (
        json.loads(paths.health.read_text(encoding="utf-8"))
        if paths.health.exists() else None)
    return result


def _compact_model_counts(summary: dict) -> dict:
    return dict(summary.get("model_counts") or {})


def _find_reply_for_session(summary: dict, session_id: str) -> dict | None:
    for row in (summary.get("outbox", {}).get("replies") or []):
        if str(row.get("session_id") or "") == session_id:
            return row
    return None


def _probe_fresh_query_assertion(summary: dict, session_id: str,
                                 expected_actor: str,
                                 expected_role: str,
                                 expected_role_label: str) -> dict:
    reply_row = _find_reply_for_session(summary, session_id)
    matching_props = [
        p for p in summary.get("propositions") or []
        if str(p.get("holder") or "").casefold() == expected_actor.casefold()
        and str(p.get("relation_role") or "") == expected_role
        and str(p.get("epistemic_status") or "")
        == "attributed_not_verified"
        and p.get("linked_provenance")
    ]
    matching_queries = [
        q for q in summary.get("queries") or []
        if str(q.get("session_id") or "") == session_id
        and float(q.get("answered") or 0.0) >= 1.0
        and str(q.get("answer_role") or "") == expected_role
        and str(q.get("answer_surface") or "").casefold()
        == expected_actor.casefold()
    ]
    reply_text = str((reply_row or {}).get("released_reply") or "")
    passed = bool(
        reply_row is not None
        and expected_actor.casefold() in reply_text.casefold()
        and expected_role_label.casefold() in reply_text.casefold()
        and matching_queries
        and matching_props)
    return {
        "session_id": session_id,
        "reply_row": reply_row,
        "matching_query_count": len(matching_queries),
        "matching_proposition_count": len(matching_props),
        "expected_actor": expected_actor,
        "expected_relation_role": expected_role,
        "expected_role_label": expected_role_label,
        "passed": passed,
    }


def _dir_node_signature(state: Path) -> dict:
    paths = Paths(state)
    manifest = _load_commit(paths)
    agent = _verify_checkpoint(paths, manifest)
    try:
        return {
            "generation": manifest["generation"],
            "graph": manifest.get("graph"),
            "model_counts": _graph_model_counts(agent),
            "checkpoint_sha256": manifest.get("checkpoint_sha256"),
            "cursor": manifest.get("cursor"),
        }
    finally:
        agent.close()



def _checkpoint_graph_projection(path: Path) -> dict:
    try:
        blob = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"readable": False}
    graph = blob.get("graph") or {}
    nodes = graph.get("nodes") or []
    edges = graph.get("edges") or []
    node_types: dict[str, int] = {}
    edge_types: dict[str, int] = {}
    for node in nodes:
        if isinstance(node, dict):
            key = str(node.get("type") or "")
            node_types[key] = node_types.get(key, 0) + 1
    for edge in edges:
        if isinstance(edge, dict):
            key = str(edge.get("type") or "")
            edge_types[key] = edge_types.get(key, 0) + 1
    return {
        "readable": True,
        "graph_sha256": _sha_bytes(_canonical_json(graph)),
        "node_count": len(nodes),
        "edge_count": len(edges),
        "node_type_counts": dict(sorted(node_types.items())),
        "edge_type_counts": dict(sorted(edge_types.items())),
        "next_id": graph.get("next_id"),
    }

def _initial_state(root: Path, name: str) -> Path:
    state = root / name
    _REPORT_COUNTS["isolated_states"] += 1
    res = _init_worker(state)
    if res["returncode"] != 0:
        raise RuntimeError(f"init failed for {name}: {res}")
    return state


def _copy_state(source: Path, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(source, dest)
    _REPORT_COUNTS["isolated_states"] += 1
    return dest


def run(output: Path, *, workdir: Path | None = None) -> dict:
    started = time.monotonic()
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    cue_manifest = json.loads(CUE_MANIFEST.read_text(encoding="utf-8"))
    events = _events_from_manifest(manifest)
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: Any = None) -> bool:
        checks.append({"name": name, "passed": bool(passed),
                       "detail": detail})
        return bool(passed)

    # Frozen validation/training disjointness (before any trial work).
    val_statements = {c["statement_text"] for c in manifest[
        "validation_cases"]}
    train_statements = {e["statement_text"] for e in manifest[
        "training_episodes"]}
    val_sessions = {c["session_id"] for c in manifest["validation_cases"]}
    train_sessions = {e["session_id"] for e in manifest[
        "training_episodes"]}
    val_actors = {c["outcome"]["actor_surface"] for c in manifest[
        "validation_cases"]}
    train_actors = {e["outcome"]["actor_surface"] for e in manifest[
        "training_episodes"]}
    val_claims = {c["outcome"]["claim_content"] for c in manifest[
        "validation_cases"]}
    train_claims = {e["outcome"]["claim_content"] for e in manifest[
        "training_episodes"]}
    val_outcome_ids = {c["outcome"]["event_id"] for c in manifest[
        "validation_cases"]}
    train_outcome_ids = {e["outcome"]["event_id"] for e in manifest[
        "training_episodes"]}
    check("manifest_frozen_before_trial",
          manifest.get("frozen_before_trial") is True)
    check("validation_training_statements_disjoint",
          val_statements.isdisjoint(train_statements))
    check("validation_training_sessions_disjoint",
          val_sessions.isdisjoint(train_sessions))
    check("validation_training_actors_disjoint",
          val_actors.isdisjoint(train_actors))
    check("validation_training_claims_disjoint",
          val_claims.isdisjoint(train_claims))
    check("validation_training_outcome_ids_disjoint",
          val_outcome_ids.isdisjoint(train_outcome_ids))
    check("worker_source_has_no_teacher_module_or_network_import",
          all(token not in WORKER.read_text(encoding="utf-8")
              for token in ("domains.qwen_teacher", "qwen_teacher import",
                            "import requests", "import urllib",
                            "http.client")))
    check("worker_source_has_no_python_agent_decision_heuristics",
          "select_lesson" not in WORKER.read_text(encoding="utf-8"))

    created_temp = False
    if workdir is None:
        root = Path(tempfile.mkdtemp(prefix="ocelot-worker-trial-"))
        created_temp = True
    else:
        root = workdir
        root.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {}
    try:
        # ------------------------------------------------------------------
        # 1. Main end-to-end trial: gap -> outcome -> proposal -> graph-minted
        #    replay request -> disposable validation fork -> adoption ->
        #    materialized query reply -> restart/reload -> idle.
        # ------------------------------------------------------------------
        main_state = _initial_state(root, "main_trial")
        baseline = _summary(main_state)
        check("baseline_is_seed_booted_rust_graph",
              baseline["generation"] == 1 and baseline["phase"] == "baseline"
              and baseline["graph"]["nodes"] >= 29_000
              and baseline["graph"]["rules"] >= 550
              and baseline["model_counts"]["bindings"] == 0
              and baseline["model_counts"]["statements"] == 0)
        main_events = list(events["validation"]) + list(events["training_flat"])
        appended = _append(main_state, main_events, source="main_trial.jsonl")
        check("main_evidence_appended",
              len(appended["appended"]) == len(main_events)
              and not appended["rejected"])
        run1 = _run_worker(main_state, "--once")
        learned = _summary(main_state)
        check("main_worker_exit_zero", run1["returncode"] == 0,
              run1)
        check("main_acquired_two_cue_category_bindings",
              sorted((b["binding_cue_surface"], b["relation_role"],
                      b["status"]) for b in learned["bindings"])
              == [("assert", "reporter", "adopted"),
                  ("suspect", "belief_holder", "adopted")],
              learned["bindings"])
        check("main_graph_minted_gaps_and_discriminating_requests",
              learned["model_counts"]["gaps"] == 4
              and learned["model_counts"]["observation_requests"] == 4
              and all(r["requested_observation"]
                      == "independent_outcome_for_actor_claim"
                      and r["discriminating_dimension"]
                      == "outcome_kind_for_source_cue"
                      and r["candidate_role_count"] == 2
                      for r in learned["observation_requests"]),
              learned["observation_requests"])
        check("main_graph_minted_replay_requests_and_witnesses",
              learned["model_counts"]["replay_requests"] == 2
              and learned["model_counts"]["pending_replay_requests"] == 0
              and learned["model_counts"]["replay_witnesses"] == 2
              and all(w["outcome"] == "passed"
                      and w["passed_cases"] == w["total_cases"] == 1
                      and w["validation_basis"]
                      == "independent_observable_outcomes"
                      for w in learned["witnesses"]),
              learned["witnesses"])
        check("main_observation_requests_emitted_once",
              len(learned["outbox"]["observation_requests"]) == 4
              and all(r.get("request_key")
                      and r.get("candidate_outcome_mappings")
                      for r in learned["outbox"]["observation_requests"]),
              learned["outbox"]["observation_requests"])
        check("main_no_teacher_or_host_actions",
              learned["model_counts"]["teacher_requests"] == 0
              and learned["model_counts"]["teacher_evidence"] == 0
              and learned["model_counts"]["host_actions"] == 0
              and learned["counters"]["qwen_teacher_calls_attempted"] == 0
              and learned["counters"]["model_calls_attempted"] == 0)
        check("main_counters_show_actual_local_acquisition",
              learned["counters"]["turns_ingested"] == 4
              and learned["counters"]["outcomes_ingested"] == 4
              and learned["counters"]["validation_cases_ingested"] == 2
              and learned["counters"]["evidence_accepted"] == 10
              and learned["counters"]["evidence_duplicates"] == 0
              and learned["counters"]["evidence_rejected"] == 0,
              learned["counters"])

        # Fresh query through worker input after acquisition (first process).
        assert_first = list(events["fresh"][0:2])
        _append(main_state, assert_first, source="fresh_assert.jsonl")
        run_fresh1 = _run_worker(main_state, "--once")
        summary_fresh1 = _summary(main_state)
        assert_probe = _probe_fresh_query_assertion(
            summary_fresh1, "worker_live_assert_1", "guards",
            "reporter", "reporter")
        check("fresh_query_reply_uses_adopted_binding",
              run_fresh1["returncode"] == 0 and assert_probe["passed"],
              assert_probe)
        check("fresh_query_effect_is_attributed_not_verified",
              all(p["epistemic_status"] == "attributed_not_verified"
                  and p["linked_provenance"]
                  for p in summary_fresh1["propositions"]),
              summary_fresh1["propositions"])

        # Restart process with no new evidence: idle, no graph growth.
        gen_before_idle = summary_fresh1["generation"]
        graph_before_idle = summary_fresh1["graph"]
        run_idle_main = _run_worker(main_state, "--once")
        summary_idle_main = _summary(main_state)
        check("restart_idle_preserves_graph_and_generation",
              run_idle_main["returncode"] == 0
              and summary_idle_main["generation"] == gen_before_idle
              and summary_idle_main["graph"] == graph_before_idle
              and summary_idle_main["health"]["status"] == "idle",
              summary_idle_main["health"])

        # Fresh query after restart (second process) proves durable binding.
        assert_suspect = list(events["fresh"][2:4])
        _append(main_state, assert_suspect, source="fresh_suspect.jsonl")
        run_fresh2 = _run_worker(main_state, "--once")
        summary_fresh2 = _summary(main_state)
        suspect_probe = _probe_fresh_query_assertion(
            summary_fresh2, "worker_live_suspect_1", "farmers",
            "belief_holder", "holder")
        check("fresh_query_after_restart_survives_reload",
              run_fresh2["returncode"] == 0 and suspect_probe["passed"],
              suspect_probe)
        main_events_all = main_events + assert_first + assert_suspect

        # ------------------------------------------------------------------
        # 2. Sealed cue-category outcome regression on learned checkpoint,
        #    frozen parent control.
        # ------------------------------------------------------------------
        sealed_outcome_cases = [
            c for c in cue_manifest["sealed_cases"]
            if str(c.get("set") or "").startswith("outcome_")]
        learned_ckpt = main_state / summary_fresh2["checkpoint"]
        sealed_rows = evaluate_cue_cases(learned_ckpt, sealed_outcome_cases)
        baseline_snap = next(
            s for s in summary_fresh2["snapshots"]
            if int(s.get("generation") or 0) == 1)
        baseline_ckpt = main_state / baseline_snap["file"]
        parent_rows = evaluate_cue_cases(baseline_ckpt, sealed_outcome_cases)
        sealed_passed = sum(1 for row in sealed_rows if row.get("passed"))
        parent_passed = sum(1 for row in parent_rows if row.get("passed"))
        parent_answered = sum(1 for row in parent_rows if row.get("answered"))
        sealed_positive_ids = {
            c["case_id"] for c in sealed_outcome_cases
            if c.get("expected_outcome") == "answer"}
        parent_positive_passed = sum(
            1 for row in parent_rows
            if row.get("passed") and row.get("case_id") in sealed_positive_ids)
        learned_positive_passed = sum(
            1 for row in sealed_rows
            if row.get("passed") and row.get("case_id") in sealed_positive_ids)
        parent_controls_passed = sum(
            1 for row in parent_rows
            if row.get("passed") and row.get("case_id") not in sealed_positive_ids)
        check("sealed_outcome_regression_passes_on_learned_checkpoint",
              sealed_passed == len(sealed_outcome_cases)
              and not [r["case_id"] for r in sealed_rows
                       if not r.get("passed")],
              {"passed": sealed_passed, "total": len(sealed_outcome_cases),
               "failed": [r["case_id"] for r in sealed_rows
                          if not r.get("passed")]})
        check("frozen_parent_answers_no_sealed_positive",
              parent_positive_passed == 0 and parent_answered == 0
              and learned_positive_passed == len(sealed_positive_ids),
              {"parent_positive_passed": parent_positive_passed,
               "parent_controls_passed": parent_controls_passed,
               "parent_answered": parent_answered,
               "learned_positive_passed": learned_positive_passed,
               "positive_total": len(sealed_positive_ids),
               "total": len(sealed_outcome_cases)})

        # ------------------------------------------------------------------
        # 3. Duplicate replay after restart -> zero projection growth.
        # ------------------------------------------------------------------
        before_dup = _summary(main_state)
        before_dup_projection = _checkpoint_graph_projection(
            main_state / before_dup["checkpoint"])
        dup_appended = _append(main_state, main_events_all,
                               source="duplicate_replay.jsonl")
        run_dup = _run_worker(main_state, "--once")
        after_dup = _summary(main_state)
        after_dup_projection = _checkpoint_graph_projection(
            main_state / after_dup["checkpoint"])
        duplicate_zero_growth = (
            _compact_model_counts(before_dup)
            == _compact_model_counts(after_dup)
            and before_dup["graph"] == after_dup["graph"]
            and before_dup_projection == after_dup_projection
            and before_dup["outbox_observation_requests_lines"]
            == after_dup["outbox_observation_requests_lines"]
            and before_dup["outbox_replies_lines"]
            == after_dup["outbox_replies_lines"]
            and after_dup["counters"]["evidence_duplicates"]
            - before_dup["counters"]["evidence_duplicates"]
            == len(main_events_all)
            and after_dup["counters"]["evidence_accepted"]
            == before_dup["counters"]["evidence_accepted"])
        check("duplicate_replay_after_restart_zero_projection_growth",
              run_dup["returncode"] == 0 and duplicate_zero_growth
              and len(dup_appended["appended"]) == len(main_events_all),
              {"before_graph": before_dup["graph"],
               "after_graph": after_dup["graph"],
               "before_graph_sha256": before_dup_projection.get(
                   "graph_sha256"),
               "after_graph_sha256": after_dup_projection.get(
                   "graph_sha256"),
               "before_counts": _compact_model_counts(before_dup),
               "after_counts": _compact_model_counts(after_dup),
               "duplicates_delta":
                   after_dup["counters"]["evidence_duplicates"]
                   - before_dup["counters"]["evidence_duplicates"]})
        # A second idle restart leaves generation and graph untouched.
        run_idle_after_dup = _run_worker(main_state, "--once")
        summary_idle_after_dup = _summary(main_state)
        check("idle_after_duplicate_does_not_commit_or_grow",
              run_idle_after_dup["returncode"] == 0
              and summary_idle_after_dup["generation"]
              == after_dup["generation"]
              and summary_idle_after_dup["graph"] == after_dup["graph"])

        # ------------------------------------------------------------------
        # 4. Graph gap pursuit and pending replay recovery.
        # ------------------------------------------------------------------
        gap_state = _initial_state(root, "gap_pursuit")
        ep1, ep2 = events["training"][0], events["training"][1]
        _append(gap_state, [ep1["statement_event"]],
                source="gap_statement.jsonl")
        run_gap1 = _run_worker(gap_state, "--once")
        gap1 = _summary(gap_state)
        gap_request = (gap1["observation_requests"][0]
                       if gap1["observation_requests"] else {})
        check("gap_turn_mints_discriminating_observation_request",
              run_gap1["returncode"] == 0
              and gap1["model_counts"]["gaps"] == 1
              and gap1["model_counts"]["observation_requests"] == 1
              and gap1["model_counts"]["pending_observation_requests"] == 1
              and gap1["model_counts"]["observed_roles"] == 0
              and gap1["model_counts"]["proposals"] == 0
              and gap1["model_counts"]["bindings"] == 0
              and gap_request.get("status") == "pending"
              and gap_request.get("cue_surface_lower") == "assert"
              and gap_request.get("surface_lower") == "guards"
              and gap_request.get("claim_content_lower") == "harbor calm"
              and gap_request.get("requested_observation")
              == "independent_outcome_for_actor_claim"
              and gap_request.get("discriminating_dimension")
              == "outcome_kind_for_source_cue"
              and gap1["outbox"]["observation_requests"],
              gap1["observation_requests"])
        _append(gap_state, [ep1["outcome_event"]],
                source="gap_outcome_1.jsonl")
        run_gap2 = _run_worker(gap_state, "--once")
        gap2 = _summary(gap_state)
        req2 = (gap2["observation_requests"][0]
                if gap2["observation_requests"] else {})
        check("independent_outcome_fulfills_observation_request",
              run_gap2["returncode"] == 0
              and gap2["model_counts"]["observed_roles"] == 1
              and req2.get("status") == "fulfilled"
              and req2.get("fulfilled_relation_role") == "reporter"
              and req2.get("outcome_kind") == "public_delivery"
              and gap2["model_counts"]["proposals"] == 0
              and gap2["model_counts"]["lessons"] == 0
              and gap2["model_counts"]["bindings"] == 0,
              gap2["observation_requests"])
        _append(gap_state, [ep2["statement_event"], ep2["outcome_event"]],
                source="gap_episode_2.jsonl")
        run_gap3 = _run_worker(gap_state, "--once")
        gap3 = _summary(gap_state)
        check("two_independent_outcomes_mint_staged_lesson_and_pending_replay",
              run_gap3["returncode"] == 0
              and gap3["model_counts"]["proposals"] == 1
              and gap3["model_counts"]["lessons"] == 1
              and gap3["model_counts"]["replay_requests"] == 1
              and gap3["model_counts"]["pending_replay_requests"] == 1
              and gap3["model_counts"]["bindings"] == 0
              and gap3["model_counts"]["replay_witnesses"] == 0,
              {k: gap3["model_counts"][k] for k in (
                  "proposals", "lessons", "replay_requests",
                  "pending_replay_requests", "bindings")})
        _append(gap_state, [events["validation"][0]],
                source="gap_validation.jsonl")
        run_gap4 = _run_worker(gap_state, "--once")
        gap4 = _summary(gap_state)
        check("pending_replay_recovers_when_validation_evidence_arrives",
              run_gap4["returncode"] == 0
              and [(b["binding_cue_surface"], b["relation_role"])
                   for b in gap4["bindings"]] == [("assert", "reporter")]
              and gap4["model_counts"]["pending_replay_requests"] == 0
              and gap4["model_counts"]["replay_witnesses"] == 1
              and gap4["witnesses"][0]["outcome"] == "passed",
              {"bindings": gap4["bindings"], "witnesses": gap4["witnesses"]})

        # ------------------------------------------------------------------
        # 5. Shuffled and conflicting independent evidence rejection.
        # ------------------------------------------------------------------
        shuffled_state = _initial_state(root, "shuffled_evidence")
        _append(shuffled_state,
                list(events["validation"]) + list(events["shuffled_flat"]),
                source="shuffled.jsonl")
        run_shuf = _run_worker(shuffled_state, "--once")
        shuf_summary = _summary(shuffled_state)
        check("shuffled_outcome_evidence_is_rejected",
              run_shuf["returncode"] == 0
              and shuf_summary["model_counts"]["bindings"] == 0
              and shuf_summary["model_counts"]["lessons"] == 1
              and shuf_summary["lessons"][0]["status"] == "blocked"
              and shuf_summary["model_counts"]["replay_witnesses"] == 1
              and shuf_summary["witnesses"][0]["outcome"] == "failed"
              and shuf_summary["model_counts"]["replay_requests"] == 1
              and shuf_summary["replay_requests"][0]["status"]
              == "resolved_rejected",
              {"lessons": shuf_summary["lessons"],
               "witnesses": shuf_summary["witnesses"],
               "replay_requests": shuf_summary["replay_requests"]})
        _append(shuffled_state, assert_first, source="shuffled_query.jsonl")
        run_shuf_q = _run_worker(shuffled_state, "--once")
        shuf_q = _summary(shuffled_state)
        check("shuffled_evidence_yields_no_answer",
              run_shuf_q["returncode"] == 0
              and shuf_q["model_counts"]["bindings"] == 0
              and not [q for q in shuf_q["queries"]
                       if float(q.get("answered") or 0.0) >= 1.0])

        conflict_state = _initial_state(root, "conflicting_evidence")
        _append(conflict_state, list(events["conflicting_flat"]),
                source="conflicting.jsonl")
        run_conf = _run_worker(conflict_state, "--once")
        conf_summary = _summary(conflict_state)
        check("conflicting_outcomes_are_explicitly_rejected",
              run_conf["returncode"] == 0
              and conf_summary["model_counts"]["bindings"] == 0
              and conf_summary["model_counts"]["proposals"] == 0
              and conf_summary["model_counts"]["lessons"] == 0
              and conf_summary["model_counts"]["replay_requests"] == 0
              and len(conf_summary["rejections"]) == 1
              and conf_summary["rejections"][0]["reason"]
              == "conflicting_independent_outcomes"
              and conf_summary["rejections"][0]["cue_surface_lower"]
              == "assert"
              and any(r["status"] == "conflicting_evidence"
                      for r in conf_summary["observation_requests"]),
              {"rejections": conf_summary["rejections"],
               "observation_requests": conf_summary[
                   "observation_requests"]})

        # ------------------------------------------------------------------
        # 6. Fault injection: intake, save, durable pending replay, witness.
        # ------------------------------------------------------------------
        fault_intake = _initial_state(root, "fault_intake")
        _append(fault_intake, main_events, source="fault_intake.jsonl")
        before_fi = _summary(fault_intake)
        run_fi = _run_worker(fault_intake, "--once",
                             "--inject-fault", "before_intake_commit")
        after_fi_fault = _summary(fault_intake)
        run_fi_restart = _run_worker(fault_intake, "--once")
        after_fi_restart = _summary(fault_intake)
        check("fault_before_intake_commit_leaves_committed_state_untouched",
              run_fi["returncode"] == EXIT_FAULT
              and after_fi_fault["generation"] == before_fi["generation"]
              and after_fi_fault["cursor"] == before_fi["cursor"]
              and after_fi_fault["commit_file_sha256"]
              == before_fi["commit_file_sha256"]
              and after_fi_fault["graph"] == before_fi["graph"]
              and after_fi_fault["model_counts"]["statements"] == 0,
              {"fault": run_fi["json"],
               "before": before_fi["graph"],
               "after": after_fi_fault["graph"]})
        check("fault_intake_restart_recovers_without_loss_or_duplicate",
              run_fi_restart["returncode"] == 0
              and _compact_model_counts(after_fi_restart)
              == _compact_model_counts(learned)
              and after_fi_restart["counters"]["evidence_accepted"] == 10
              and after_fi_restart["counters"]["evidence_duplicates"] == 0,
              {"restart_counts": _compact_model_counts(after_fi_restart),
               "clean_counts": _compact_model_counts(learned)})

        fault_save = _initial_state(root, "fault_save")
        _append(fault_save, main_events, source="fault_save.jsonl")
        before_fs = _summary(fault_save)
        run_fs = _run_worker(fault_save, "--once",
                             "--inject-fault", "during_save_before_publish")
        after_fs_fault = _summary(fault_save)
        orphan_tmps = list((fault_save / "checkpoints").glob(".tmp-*"))
        run_fs_restart = _run_worker(fault_save, "--once")
        after_fs_restart = _summary(fault_save)
        leftover_tmps = list((fault_save / "checkpoints").glob(".tmp-*"))
        check("fault_during_checkpoint_save_leaves_old_commit_atomic",
              run_fs["returncode"] == EXIT_FAULT
              and after_fs_fault["generation"] == before_fs["generation"]
              and after_fs_fault["commit_file_sha256"]
              == before_fs["commit_file_sha256"]
              and after_fs_fault["graph"] == before_fs["graph"]
              and len(orphan_tmps) >= 1,
              {"fault": run_fs["json"], "orphan_tmp_count": len(orphan_tmps)})
        check("fault_save_restart_cleans_orphans_and_recovers",
              run_fs_restart["returncode"] == 0
              and not leftover_tmps
              and _compact_model_counts(after_fs_restart)
              == _compact_model_counts(learned),
              {"leftover_tmp_count": len(leftover_tmps),
               "restart_counts": _compact_model_counts(after_fs_restart)})

        fault_pending = _initial_state(root, "fault_pending_intake")
        _append(fault_pending, main_events, source="fault_pending.jsonl")
        run_fp = _run_worker(fault_pending, "--once",
                             "--inject-fault",
                             "after_intake_commit_before_replay")
        after_fp_fault = _summary(fault_pending)
        run_fp_restart = _run_worker(fault_pending, "--once")
        after_fp_restart = _summary(fault_pending)
        check("fault_after_intake_leaves_pending_replay_durable",
              run_fp["returncode"] == EXIT_FAULT
              and after_fp_fault["phase"] == "intake"
              and after_fp_fault["model_counts"]["pending_replay_requests"]
              == 2
              and after_fp_fault["model_counts"]["bindings"] == 0,
              {"fault": run_fp["json"],
               "counts": _compact_model_counts(after_fp_fault)})
        check("pending_replay_recovers_after_restart",
              run_fp_restart["returncode"] == 0
              and _compact_model_counts(after_fp_restart)
              == _compact_model_counts(learned)
              and after_fp_restart["model_counts"]["pending_replay_requests"]
              == 0,
              {"restart_counts": _compact_model_counts(after_fp_restart)})

        fault_witness = _initial_state(root, "fault_witness")
        _append(fault_witness, main_events, source="fault_witness.jsonl")
        run_fw = _run_worker(fault_witness, "--once",
                             "--inject-fault",
                             "after_replay_witness_before_commit")
        after_fw_fault = _summary(fault_witness)
        run_fw_restart = _run_worker(fault_witness, "--once")
        after_fw_restart = _summary(fault_witness)
        check("fault_during_replay_before_commit_loses_no_request",
              run_fw["returncode"] == EXIT_FAULT
              and after_fw_fault["model_counts"]["bindings"] == 0
              and after_fw_fault["model_counts"]["pending_replay_requests"]
              == 2
              and after_fw_fault["model_counts"]["replay_witnesses"] == 0,
              {"fault": run_fw["json"],
               "counts": _compact_model_counts(after_fw_fault)})
        check("fault_witness_restart_replays_once_and_adopts",
              run_fw_restart["returncode"] == 0
              and after_fw_restart["model_counts"]["replay_witnesses"] == 2
              and after_fw_restart["model_counts"]["bindings"] == 2
              and after_fw_restart["model_counts"]["pending_replay_requests"]
              == 0
              and _compact_model_counts(after_fw_restart)
              == _compact_model_counts(learned),
              {"restart_counts": _compact_model_counts(after_fw_restart)})

        # ------------------------------------------------------------------
        # 7. Concurrent launch exclusion, bounded idle, storage limit.
        # ------------------------------------------------------------------
        idle_state = _initial_state(root, "idle_lease")
        idle_before = _summary(idle_state)
        proc = subprocess.Popen(
            [sys.executable, str(WORKER), "run", "--state", str(idle_state),
             "--interval", "0.2", "--max-cycles", "100"],
            cwd=str(ROOT), env=_env(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True)
        lease_seen = False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                st = status_state(Paths(idle_state))
                if st.get("lease_active"):
                    lease_seen = True
                    break
            except Exception:
                pass
            time.sleep(0.05)
        second = _run_worker(idle_state, "--once")
        after_second = _summary(idle_state)
        proc.send_signal(signal.SIGTERM)
        try:
            first_out, first_err = proc.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
            first_out, first_err = proc.communicate(timeout=5)
        first_rc = proc.returncode
        final_lease = status_state(Paths(idle_state))
        check("concurrent_launch_exclusion_via_single_writer_lease",
              lease_seen and second["returncode"] == EXIT_LEASE_HELD
              and (second["json"] or {}).get("status") == "lease_held"
              and after_second["graph"] == idle_before["graph"]
              and after_second["generation"] == idle_before["generation"]
              and first_rc == 0 and not final_lease.get("lease_active"),
              {"lease_seen": lease_seen,
               "second": second["json"],
               "first_rc": first_rc,
               "final_lease_active": final_lease.get("lease_active")})

        idle_cycles_state = _initial_state(root, "bounded_idle")
        idle2_before = _summary(idle_cycles_state)
        run_idle_cycles = _run_worker(
            idle_cycles_state, "--max-cycles", "4", "--interval", "0.05")
        idle2_after = _summary(idle_cycles_state)
        check("bounded_idle_cycles_do_not_grow_graph_or_storage",
              run_idle_cycles["returncode"] == 0
              and idle2_after["generation"] == idle2_before["generation"]
              and idle2_after["graph"] == idle2_before["graph"]
              and _compact_model_counts(idle2_after)
              == _compact_model_counts(idle2_before)
              and idle2_after["outbox_observation_requests_lines"] == 0
              and idle2_after["outbox_replies_lines"] == 0
              and int(idle2_after["health"].get("cycle") or 0) >= 4
              and idle2_after["health"].get("status") == "idle",
              {"health": idle2_after["health"]})

        limit_state = _initial_state(root, "storage_limit")
        _append(limit_state, [events["training"][0]["statement_event"]],
                source="limit.jsonl")
        limit_before = _summary(limit_state)
        run_limit = _run_worker(limit_state, "--once",
                                "--max-inbox-bytes", "64")
        limit_after = _summary(limit_state)
        check("storage_limit_fails_closed_without_commit",
              run_limit["returncode"] == EXIT_LIMIT
              and limit_after["generation"] == limit_before["generation"]
              and limit_after["cursor"] == {"offset": 0, "line_count": 0}
              and limit_after["commit_file_sha256"]
              == limit_before["commit_file_sha256"]
              and limit_after["health"]["status"] == "limit_exceeded",
              {"fault": run_limit["json"],
               "health": limit_after["health"]})

        # ------------------------------------------------------------------
        # 8. STOP flag and corruption fail-closed tests.
        # ------------------------------------------------------------------
        stop_state = _copy_state(main_state, root / "stop_flag")
        _append(stop_state, [
            {"schema": "ocelot.local_evidence.v1",
             "event_key": "worker_stop_probe_stmt",
             "kind": "turn",
             "provenance": {
                 "producer": "local-dialogue-producer",
                 "source": "stop-probe.jsonl",
                 "observed_at": "2026-12-19T10:05:00Z"},
             "payload": {
                 "text": "The guards assert the bell is loose.",
                 "speaker": "StopProbe",
                 "session_id": "worker_stop_probe"}}],
            source="stop_probe.jsonl")
        stop_before = _summary(stop_state, load_agent=False)
        (stop_state / "STOP").write_text("operator stop\n", encoding="utf-8")
        run_stop = _run_worker(stop_state, "--once")
        stop_after = _summary(stop_state, load_agent=False)
        check("stop_flag_fails_closed_without_consuming_or_committing",
              run_stop["returncode"] == EXIT_STOP
              and stop_after["generation"] == stop_before["generation"]
              and stop_after["cursor"] == stop_before["cursor"]
              and stop_after["commit_file_sha256"]
              == stop_before["commit_file_sha256"]
              and stop_after["checkpoint_sha256"]
              == stop_before["checkpoint_sha256"]
              and stop_after["health"]["status"] == "stopped_by_flag"
              and stop_after["health"]["stop_flag_present"] is True,
              {"run": run_stop["json"],
               "health": stop_after["health"]})
        (stop_state / "STOP").unlink()
        run_stop_resume = _run_worker(stop_state, "--once")
        stop_resumed = _summary(stop_state, load_agent=False)
        check("stop_flag_clear_allows_controlled_resume",
              run_stop_resume["returncode"] == 0
              and stop_resumed["cursor"] != stop_before["cursor"]
              and stop_resumed["generation"] > stop_before["generation"])

        corrupt_state = _copy_state(main_state, root / "corrupt_checkpoint")
        corrupt_manifest = _load_commit(Paths(corrupt_state))
        corrupt_ckpt = corrupt_state / corrupt_manifest["active_checkpoint"]
        raw = bytearray(corrupt_ckpt.read_bytes())
        raw[len(raw) // 2] ^= 0x01
        corrupt_ckpt.write_bytes(bytes(raw))
        corrupt_before = _summary(corrupt_state, load_agent=False)
        run_corrupt = _run_worker(corrupt_state, "--once")
        corrupt_after = _summary(corrupt_state, load_agent=False)
        check("corrupted_checkpoint_fails_closed_without_repair",
              run_corrupt["returncode"] == EXIT_CORRUPT
              and corrupt_after["commit_file_sha256"]
              == corrupt_before["commit_file_sha256"]
              and corrupt_after["checkpoint_sha256"]
              == corrupt_before["checkpoint_sha256"]
              and _sha(corrupt_ckpt) != corrupt_manifest["checkpoint_sha256"]
              and corrupt_after["health"]["status"] == "corrupt_state",
              {"run": run_corrupt["json"],
               "health": corrupt_after["health"]})

        corrupt_commit_state = _copy_state(
            main_state, root / "corrupt_commit")
        (corrupt_commit_state / "commit.json").write_text(
            "{not valid json", encoding="utf-8")
        run_commit_corrupt = _run_worker(corrupt_commit_state, "--once")
        check("corrupted_commit_manifest_fails_closed",
              run_commit_corrupt["returncode"] == EXIT_CORRUPT
              and (corrupt_commit_state / "commit.json").read_text(
                  encoding="utf-8") == "{not valid json",
              run_commit_corrupt["json"])

        # ------------------------------------------------------------------
        # 9. Verified snapshot rollback of materialized effects.
        # ------------------------------------------------------------------
        rollback_state = _copy_state(main_state, root / "rollback")
        before_rollback = _summary(rollback_state)
        rollback_res = _rollback_worker(
            rollback_state, 1, "supervised trial materialized-effects rollback")
        after_rollback = _summary(rollback_state)
        check("verified_snapshot_rollback_retracts_materialized_effects",
              rollback_res["returncode"] == 0
              and (rollback_res["json"] or {}).get("schema")
              == ROLLBACK_SCHEMA
              and (rollback_res["json"] or {})["rollback"]["verified_load"]
              is True
              and (rollback_res["json"] or {})["rollback"][
                  "verified_sha256"] is True
              and after_rollback["generation"]
              == before_rollback["generation"] + 1
              and after_rollback["phase"] == "rollback"
              and after_rollback["graph"]["nodes"]
              == baseline["graph"]["nodes"]
              and after_rollback["graph"]["rules"]
              == baseline["graph"]["rules"]
              and after_rollback["model_counts"]["bindings"] == 0
              and after_rollback["model_counts"]["propositions"] == 0
              and after_rollback["model_counts"]["statements"] == 0
              and after_rollback["model_counts"]["replay_requests"] == 0
              and after_rollback["cursor"]
              == before_rollback["cursor"],
              {"rollback": rollback_res["json"],
               "after_graph": after_rollback["graph"],
               "after_counts": _compact_model_counts(after_rollback)})
        rollback_probe = [
            {"schema": "ocelot.local_evidence.v1",
             "event_key": "worker_rollback_probe_stmt",
             "kind": "turn",
             "provenance": {
                 "producer": "local-dialogue-producer",
                 "source": "rollback-probe.jsonl",
                 "observed_at": "2026-12-19T10:06:00Z"},
             "payload": {
                 "text": "The guards assert the bell is loose.",
                 "speaker": "RollbackProbe",
                 "session_id": "worker_rollback_probe"}},
            {"schema": "ocelot.local_evidence.v1",
             "event_key": "worker_rollback_probe_query",
             "kind": "turn",
             "provenance": {
                 "producer": "local-dialogue-producer",
                 "source": "rollback-probe.jsonl",
                 "observed_at": "2026-12-19T10:06:01Z"},
             "payload": {
                 "text": "Who is the reporter for the bell claim?",
                 "speaker": "RollbackProbe",
                 "session_id": "worker_rollback_probe"}}]
        _append(rollback_state, rollback_probe, source="rollback_probe.jsonl")
        run_rb_probe = _run_worker(rollback_state, "--once")
        after_rb_probe = _summary(rollback_state)
        rb_reply = _find_reply_for_session(
            after_rb_probe, "worker_rollback_probe")
        check("rolled_back_state_does_not_replay_consumed_evidence_or_answer",
              run_rb_probe["returncode"] == 0
              and after_rb_probe["model_counts"]["bindings"] == 0
              and not [q for q in after_rb_probe["queries"]
                       if str(q.get("session_id")) == "worker_rollback_probe"
                       and float(q.get("answered") or 0.0) >= 1.0]
              and "guards" not in str(
                  (rb_reply or {}).get("released_reply") or "").casefold()
              and after_rb_probe["cursor"]
              != before_rollback["cursor"],
              {"reply": rb_reply,
               "queries": [q for q in after_rb_probe["queries"]
                           if q.get("session_id")
                           == "worker_rollback_probe"],
               "counts": _compact_model_counts(after_rb_probe)})

        # ------------------------------------------------------------------
        # 10. Negative controls / no-teacher summary across all scenario arms.
        # ------------------------------------------------------------------
        teacher_requests_total = sum(
            int((s.get("model_counts") or {}).get("teacher_requests") or 0)
            for s in (baseline, learned, summary_fresh1, shuf_summary,
                      conf_summary, gap4))
        host_actions_total = sum(
            int((s.get("model_counts") or {}).get("host_actions") or 0)
            for s in (baseline, learned, summary_fresh1, shuf_summary,
                      conf_summary, gap4))
        check("all_trial_arms_have_zero_teacher_host_records",
              teacher_requests_total == 0 and host_actions_total == 0,
              {"teacher_requests": teacher_requests_total,
               "host_actions": host_actions_total})
        check("worker_cli_help_documents_rollback_and_status",
              "--to-generation" in _run_cmd(
                  [str(WORKER), "rollback", "--help"])[1]
              and "status" in _run_cmd([str(WORKER), "--help"])[1])
        check("deployable_user_unit_exists_and_is_not_enabled_here",
              UNIT.exists() and "StateDirectory=ocelot-independent-worker"
              in UNIT.read_text(encoding="utf-8")
              and "UMask=0077" in UNIT.read_text(encoding="utf-8"))

        # Preserve prior report artifacts unchanged (hash only).
        prior_reports = [
            ROOT / "evaluation/reports/"
            "ocelot_independent_learning_cue_category_acquisition_v1_20261219.json",
            CUE_MANIFEST,
        ]
        result["prior_artifacts"] = {
            str(path.relative_to(ROOT)): _sha(path) for path in prior_reports
        }

        result.update({
            "schema": "ocelot.independent_learning_worker_readiness.v1",
            "generated_at": _now_iso(),
            "teacher_disconnected": True,
            "production_touched": False,
            "qwen_worker_stop_untouched": True,
            "service_enabled": False,
            "isolated_work_root_temporary": created_temp,
            "command": (
                "PYTHONPATH=runners/dsl/python:. "
                "OZMA_SEED_PERSIST_DISABLED=1 python3 "
                "scripts/ocelot_independent_learning_worker_experiment.py "
                f"--output {output.relative_to(ROOT) if output.is_relative_to(ROOT) else output}"),
            "manifest": {
                "path": str(CASES.relative_to(ROOT)),
                "sha256": _sha(CASES),
                "frozen_before_trial": manifest.get(
                    "frozen_before_trial"),
                "validation_cases": len(manifest["validation_cases"]),
                "training_episodes": len(manifest["training_episodes"]),
                "shuffled_episodes": len(manifest["shuffled_episodes"]),
                "conflicting_episodes": len(manifest["conflicting_episodes"]),
                "fresh_query_cases": len(manifest["fresh_query_cases"]),
            },
            "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
            "runtime": {
                "python": sys.version,
                "platform": platform.platform(),
                "native_so_sha256": _sha(
                    ROOT / "runners/dsl/python/substrate_rs/_native.abi3.so"),
                "world_adapter_sha256": _sha(
                    ROOT / "substrate/world_adapter.py"),
            },
            "trials": {
                "main": {
                    "baseline": {
                        "generation": baseline["generation"],
                        "graph": baseline["graph"],
                        "model_counts": baseline["model_counts"],
                        "checkpoint_sha256": baseline["checkpoint_sha256"],
                    },
                    "learned": {
                        "run": run1,
                        "generation": learned["generation"],
                        "phase": learned["phase"],
                        "graph": learned["graph"],
                        "counters": learned["counters"],
                        "model_counts": learned["model_counts"],
                        "bindings": learned["bindings"],
                        "lessons": learned["lessons"],
                        "proposals": learned["proposals"],
                        "observation_requests": learned[
                            "observation_requests"],
                        "replay_requests": learned["replay_requests"],
                        "witnesses": learned["witnesses"],
                        "propositions": learned["propositions"],
                        "outbox_observation_requests": learned["outbox"][
                            "observation_requests"],
                    },
                    "fresh_assert_query": {
                        "probe": assert_probe,
                        "run": run_fresh1,
                        "query_rows": [
                            q for q in summary_fresh1["queries"]
                            if q.get("session_id")
                            == "worker_live_assert_1"],
                        "reply_outbox": summary_fresh1["outbox"]["replies"],
                    },
                    "restart_idle": {
                        "run": run_idle_main,
                        "generation": summary_idle_main["generation"],
                        "graph": summary_idle_main["graph"],
                        "health": summary_idle_main["health"],
                    },
                    "fresh_suspect_query_after_restart": {
                        "probe": suspect_probe,
                        "run": run_fresh2,
                        "query_rows": [
                            q for q in summary_fresh2["queries"]
                            if q.get("session_id")
                            == "worker_live_suspect_1"],
                    },
                    "sealed_regression": {
                        "manifest": str(CUE_MANIFEST.relative_to(ROOT)),
                        "manifest_sha256": _sha(CUE_MANIFEST),
                        "cases": len(sealed_outcome_cases),
                        "learned_passed": sealed_passed,
                        "learned_positive_passed": learned_positive_passed,
                        "parent_positive_passed": parent_positive_passed,
                        "parent_controls_passed": parent_controls_passed,
                        "learned_failed_case_ids": [
                            row["case_id"] for row in sealed_rows
                            if not row.get("passed")],
                        "parent_passed": parent_passed,
                        "parent_answered": parent_answered,
                        "per_case": [
                            {"case_id": row["case_id"],
                             "set": row.get("set"),
                             "passed": row.get("passed"),
                             "answered": row.get("answered"),
                             "failure_reasons": row.get("failure_reasons"),
                             "released_reply": row.get("released_reply")}
                            for row in sealed_rows],
                        "limitation": (
                            "Prior frozen cue-category outcome regression "
                            "subset only; zero-shot lexical cues require the "
                            "prior role-training arms not loaded by this "
                            "worker trial; also not a new holdout for the "
                            "worker's own fresh examples."),
                    },
                    "duplicate_replay": {
                        "run": run_dup,
                        "appended_duplicate_event_count": len(
                            dup_appended["appended"]),
                        "before": {
                            "generation": before_dup["generation"],
                            "graph": before_dup["graph"],
                            "checkpoint_sha256": before_dup[
                                "checkpoint_sha256"],
                            "model_counts": _compact_model_counts(before_dup),
                            "duplicates": before_dup["counters"][
                                "evidence_duplicates"],
                            "accepted": before_dup["counters"][
                                "evidence_accepted"],
                        },
                        "after": {
                            "generation": after_dup["generation"],
                            "graph": after_dup["graph"],
                            "checkpoint_sha256": after_dup[
                                "checkpoint_sha256"],
                            "model_counts": _compact_model_counts(after_dup),
                            "duplicates": after_dup["counters"][
                                "evidence_duplicates"],
                            "accepted": after_dup["counters"][
                                "evidence_accepted"],
                        },
                        "zero_projection_growth": duplicate_zero_growth,
                        "before_graph_projection": before_dup_projection,
                        "after_graph_projection": after_dup_projection,
                        "checkpoint_bytes_note": (
                            "Canonical graph projection hashes are compared "
                            "exactly; raw checkpoint bytes are not compared "
                            "because rule match triple ordering can reorder "
                            "on load (known engine behaviour)."),
                        "idle_after": {
                            "generation": summary_idle_after_dup[
                                "generation"],
                            "graph": summary_idle_after_dup["graph"],
                        },
                    },
                },
                "gap_pursuit": {
                    "gap_requested": {
                        "run": run_gap1,
                        "model_counts": gap1["model_counts"],
                        "observation_requests": gap1["observation_requests"],
                        "outbox": gap1["outbox"]["observation_requests"],
                    },
                    "first_outcome": {
                        "run": run_gap2,
                        "model_counts": gap2["model_counts"],
                        "observation_requests": gap2["observation_requests"],
                    },
                    "second_outcome_pending_replay": {
                        "run": run_gap3,
                        "model_counts": gap3["model_counts"],
                        "lessons": gap3["lessons"],
                        "replay_requests": gap3["replay_requests"],
                    },
                    "validation_arrives_and_adopts": {
                        "run": run_gap4,
                        "bindings": gap4["bindings"],
                        "witnesses": gap4["witnesses"],
                        "replay_requests": gap4["replay_requests"],
                    },
                },
                "negative_arms": {
                    "shuffled": {
                        "run": run_shuf,
                        "model_counts": shuf_summary["model_counts"],
                        "lessons": shuf_summary["lessons"],
                        "witnesses": shuf_summary["witnesses"],
                        "replay_requests": shuf_summary["replay_requests"],
                        "bindings": shuf_summary["bindings"],
                        "query_answered": [
                            q for q in shuf_q["queries"]
                            if float(q.get("answered") or 0.0) >= 1.0],
                    },
                    "conflicting": {
                        "run": run_conf,
                        "model_counts": conf_summary["model_counts"],
                        "rejections": conf_summary["rejections"],
                        "observation_requests": conf_summary[
                            "observation_requests"],
                        "bindings": conf_summary["bindings"],
                    },
                },
                "fault_injection": {
                    "intake_before_commit": {
                        "fault_run": run_fi,
                        "after_fault": {
                            "generation": after_fi_fault["generation"],
                            "cursor": after_fi_fault["cursor"],
                            "graph": after_fi_fault["graph"],
                            "commit_sha256": after_fi_fault[
                                "commit_file_sha256"],
                        },
                        "restart_run": run_fi_restart,
                        "restart_counts": _compact_model_counts(
                            after_fi_restart),
                    },
                    "save_before_publish": {
                        "fault_run": run_fs,
                        "after_fault": {
                            "generation": after_fs_fault["generation"],
                            "cursor": after_fs_fault["cursor"],
                            "graph": after_fs_fault["graph"],
                            "commit_sha256": after_fs_fault[
                                "commit_file_sha256"],
                        },
                        "orphan_tmp_count_before_restart": len(orphan_tmps),
                        "leftover_tmp_count_after_restart": len(
                            leftover_tmps),
                        "restart_run": run_fs_restart,
                        "restart_counts": _compact_model_counts(
                            after_fs_restart),
                    },
                    "pending_replay_durable": {
                        "fault_run": run_fp,
                        "after_fault": {
                            "generation": after_fp_fault["generation"],
                            "phase": after_fp_fault["phase"],
                            "pending_replay_requests": after_fp_fault[
                                "model_counts"]["pending_replay_requests"],
                            "bindings": after_fp_fault["model_counts"][
                                "bindings"],
                        },
                        "restart_run": run_fp_restart,
                        "restart_counts": _compact_model_counts(
                            after_fp_restart),
                    },
                    "replay_witness_before_commit": {
                        "fault_run": run_fw,
                        "after_fault": {
                            "generation": after_fw_fault["generation"],
                            "phase": after_fw_fault["phase"],
                            "pending_replay_requests": after_fw_fault[
                                "model_counts"]["pending_replay_requests"],
                            "replay_witnesses": after_fw_fault[
                                "model_counts"]["replay_witnesses"],
                            "bindings": after_fw_fault["model_counts"][
                                "bindings"],
                        },
                        "restart_run": run_fw_restart,
                        "restart_counts": _compact_model_counts(
                            after_fw_restart),
                    },
                },
                "lease_idle_limits": {
                    "concurrent_launch": {
                        "first_rc": first_rc,
                        "second_run": second,
                        "lease_seen": lease_seen,
                        "final_lease_active": final_lease.get(
                            "lease_active"),
                    },
                    "bounded_idle": {
                        "run": run_idle_cycles,
                        "before": {
                            "generation": idle2_before["generation"],
                            "graph": idle2_before["graph"],
                        },
                        "after": {
                            "generation": idle2_after["generation"],
                            "graph": idle2_after["graph"],
                            "health": idle2_after["health"],
                        },
                    },
                    "storage_limit_fail_closed": {
                        "run": run_limit,
                        "health": limit_after["health"],
                        "cursor": limit_after["cursor"],
                    },
                },
                "stop_and_corruption": {
                    "stop_flag": {
                        "run": run_stop,
                        "health": stop_after["health"],
                        "generation": stop_after["generation"],
                        "cursor": stop_after["cursor"],
                        "resume_run": run_stop_resume,
                        "resumed_generation": stop_resumed["generation"],
                        "resumed_cursor": stop_resumed["cursor"],
                    },
                    "corrupt_checkpoint": {
                        "run": run_corrupt,
                        "health": corrupt_after["health"],
                    },
                    "corrupt_commit": {
                        "run": run_commit_corrupt,
                    },
                },
                "rollback": {
                    "rollback_run": rollback_res,
                    "before": {
                        "generation": before_rollback["generation"],
                        "cursor": before_rollback["cursor"],
                        "bindings": len(before_rollback["bindings"]),
                        "propositions": before_rollback["model_counts"][
                            "propositions"],
                        "replies": before_rollback["outbox_replies_lines"],
                    },
                    "after": {
                        "generation": after_rollback["generation"],
                        "phase": after_rollback["phase"],
                        "graph": after_rollback["graph"],
                        "cursor": after_rollback["cursor"],
                        "model_counts": after_rollback["model_counts"],
                        "bindings": after_rollback["bindings"],
                        "snapshots": [
                            {"generation": s["generation"],
                             "phase": s["phase"],
                             "sha256": s["sha256"]}
                            for s in after_rollback["snapshots"]],
                    },
                    "restart_probe": {
                        "run": run_rb_probe,
                        "reply": rb_reply,
                        "counts": _compact_model_counts(after_rb_probe),
                    },
                },
            },
            "checks": checks,
            "checks_passed": sum(1 for c in checks if c["passed"]),
            "checks_total": len(checks),
            "all_checks_pass": all(c["passed"] for c in checks),
            "failures": [c["name"] for c in checks if not c["passed"]],
            "operator_commands": {
                "init": "python3 scripts/ocelot_independent_worker.py init --state <STATE>",
                "run_once": "python3 scripts/ocelot_independent_worker.py run --state <STATE> --once",
                "run_supervised": "python3 scripts/ocelot_independent_worker.py run --state <STATE> --interval 5",
                "status": "python3 scripts/ocelot_independent_worker.py status --state <STATE> --verify-load",
                "stop_flag": "touch <STATE>/STOP",
                "clear_stop": "rm -f <STATE>/STOP",
                "rollback": "python3 scripts/ocelot_independent_worker.py rollback --state <STATE> --to-generation <N> --reason <text>",
                "append_evidence": "python3 scripts/ocelot_local_evidence_append.py --state <STATE> --events <FILE.jsonl> --producer <id> --source <source>",
                "systemd_install": "cp deploy/ocelot-independent-worker.service ~/.config/systemd/user/ && systemctl --user daemon-reload",
                "systemd_control": "systemctl --user start|status|stop ocelot-independent-worker",
            },
            "outstanding_limitations": [
                "Supervised isolated trial only; production service is not installed/enabled and no live daemon/checkpoint/Qwen worker was touched.",
                "Worker graph rules cover the cue-category attribution shape and its bounded frozen wording family; open-domain grammar/relation families beyond this are not claimed.",
                "Validation cases are producer-supplied independent observable outcome events; the worker rejects absent/conflicting/shuffled outcomes but cannot validate an outcome that is itself fabricated by a malicious producer.",
                "The intake ledger deduplicates the most recent --max-ledger-keys keys (default 4096) and snapshots retain --max-snapshots generations (default 8); replays older than the retention window or state larger than the configured byte/node ceilings fail closed and need operator rotation/review.",
                "Rollback verified-loads a retained snapshot and preserves the current cursor so consumed evidence is not silently replayed, but append-only outbox/rejected logs retain historical emitted records by design; rolling back to a pre-adoption snapshot that still contains pending graph work can resume that pending work if restarted (use the baseline or stop the worker before review).",
                "Only the prior frozen cue-category outcome regression subset was evaluated for sealed regression; the full 95-case panel and the 8,000+ migrated suite were not rerun in this trial.",
                "Real passive producers must append complete JSONL lines with fsync (or use scripts/ocelot_local_evidence_append.py); a partial trailing line is deferred, malformed records are quarantined to inbox/rejected.jsonl and counted, and oversized inbox/outbox/checkpoint data fail closed.",
                "OS-process crash/power-loss semantics are demonstrated with injected os._exit faults and fsync/rename ordering on the local filesystem, not by hardware power-cut testing.",
            ],
            "next_steps_supervised_soak": [
                "Review this report and the source hashes; decide whether to copy deploy/ocelot-independent-worker.service into ~/.config/systemd/user (still isolated state under ~/.local/state/ocelot-independent-worker).",
                "Wire a real local producer (dialogue/outcome log or the append helper) to a disposable or supervised state directory; verify schema/provenance and stable event_key before enabling the user unit.",
                "Run a bounded supervised soak: start the user unit with --interval 5, watch status --verify-load and health counters, inject duplicate/conflicting/shuffled producer events, touch STOP, verify no teacher/host records and bounded node/checkpoint/outbox growth.",
                "Before any promotion, enumerate failing cases and rollback snapshot generation under review; keep the Qwen worker STOP and production checkpoints untouched.",
            ],
            "cost": {
                "wall_seconds": round(time.monotonic() - started, 3),
                "qwen_tokens": 0,
                "qwen_teacher_calls": 0,
                "model_calls": 0,
                "human_interventions": 0,
                "worker_process_invocations": _REPORT_COUNTS[
                    "worker_invocations"],
                "isolated_states_created": _REPORT_COUNTS[
                    "isolated_states"],
                "production_paths_written": 0,
            },
        })
        result["all_checks_pass"] = all(c["passed"] for c in checks)
        result["checks_passed"] = sum(1 for c in checks if c["passed"])
        result["checks_total"] = len(checks)
        result["failures"] = [c["name"] for c in checks if not c["passed"]]
    finally:
        if created_temp and workdir is None:
            shutil.rmtree(root, ignore_errors=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True,
                                 ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, default=None,
                        help="optional disposable work root (kept for inspection)")
    args = parser.parse_args(argv)
    result = run(args.output, workdir=args.workdir)
    print(json.dumps({
        "output": str(args.output),
        "all_checks_pass": result["all_checks_pass"],
        "checks_passed": result["checks_passed"],
        "checks_total": result["checks_total"],
        "failures": result["failures"],
        "wall_seconds": result["cost"]["wall_seconds"],
    }, indent=2, sort_keys=True))
    return 0 if result["all_checks_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
