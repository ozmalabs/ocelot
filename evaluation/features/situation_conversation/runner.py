#!/usr/bin/env python3
"""Isolated baseline/feature runner for the frozen situation dialogues.

Uses the real conversation-daemon ingress, scheduling, comprehension,
arbitration and release path on disposable copies of the frozen parent
checkpoint. Teacher/Qwen transport and all IP network connections are denied;
no live state, service, unit, or timer is touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _p in (str(ROOT / "runners" / "dsl" / "python"), str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evaluation.features.situation_conversation import scoring  # noqa: E402

CHECKPOINT = Path(
    "~/.local/state/ocelot-conversation-development/baseline-20261219/parent.save"
).expanduser()
MANIFEST = Path(__file__).with_name("dialogue_manifest_v1.json")
KEYS = Path(__file__).with_name("semantic_keys_v1.json")


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _deny_inet_connect():
    """Deny every AF_INET/AF_INET6 socket connection in this process."""
    original = socket.socket.connect

    def guarded(self, address):
        if self.family in (socket.AF_INET, socket.AF_INET6):
            raise OSError(f"external network denied by situation runner: {address!r}")
        return original(self, address)

    socket.socket.connect = guarded
    return original


def _deny_external_transports():
    """Fail-closed offline seams for search, grounding, causal and teacher I/O."""
    import domains.causal_retrieval as cr
    import domains.fetch_dispatch as fd
    import domains.topic_grounding as tg

    cr.retrieve_causal_candidate_payloads = lambda *a, **k: []
    tg.retrieve_search_candidate_payloads = lambda *a, **k: []
    tg.retrieve_ground_payload = lambda *a, **k: {"aspect": k.get("aspect"), "detail_chunks": [], "fallback": None}
    tg.retrieve_detail_payload = lambda *a, **k: []
    if hasattr(fd, "retrieve_detail_payload"):
        fd.retrieve_detail_payload = lambda *a, **k: []
    try:
        import domains.teacher_dispatch as td
        td.scan_and_teach = lambda *a, **k: None
        td.start_async_qwen = lambda *a, **k: None
    except Exception:
        pass
    os.environ["OZMA_NO_LLM"] = "1"
    os.environ["OCELOT_TEACHER"] = "none"


def _prepare_ckpt(scratch: Path) -> Path:
    ckpt_dir = scratch / "checkpoints"
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    dst = ckpt_dir / "snapshot-20261219T000000_000000.save"
    shutil.copyfile(CHECKPOINT, dst)
    return ckpt_dir


def _message_trace(adapter, mid) -> dict:
    import substrate_rs as srs
    mid = srs.NodeID(int(mid)) if isinstance(mid, int) else mid
    if mid is None or not adapter.s.has_node(mid):
        return {}
    attrs = adapter.s.node(mid)["attrs"]
    keys = (
        "communication_route", "comp_kind", "comp_intent", "comp_predicate",
        "comp_dispatch_path", "comp_topic", "turn_outcome",
        "persistent_proposition_capture", "persistent_proposition_count",
        "persistent_conversation_answer_plan_id",
        "dialogue_relation_observed", "dialogue_relation_query_kind",
        "relation_claim_stance", "proposition_commitment_correction_id",
        "situation_model_plan_id", "situation_model_answer_plan_id",
        "situation_model_error", "persistent_reference_binding_proposition_id",
    )
    trace = {k: attrs.get(k) for k in keys if k in attrs}
    iid = attrs.get("communication_interpretation_id")
    if iid is not None and adapter.s.has_node(iid):
        ia = adapter.s.node(iid)["attrs"]
        for k in ("cognitive_disposition", "authority_status", "grounding_status",
                  "arbitration_basis", "literal_form", "communicative_force",
                  "cognitive_goal", "interaction_mode"):
            if k in ia:
                trace[f"interpretation.{k}"] = ia.get(k)
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    if plan_id is not None:
        for plan in adapter.s.nodes("PersistentConversationAnswerPlan"):
            if int(plan.value) == int(plan_id):
                pa = adapter.s.node(plan)["attrs"]
                trace["persistent_plan.basis"] = pa.get("basis")
                trace["persistent_plan.evidence_count"] = pa.get("evidence_count")
    return trace


def _snapshot_counts(adapter) -> dict:
    from collections import Counter
    c = Counter(adapter.s.node(n)["type"] for n in adapter.s.nodes())
    interesting = (
        "Message", "Proposition", "PropositionCommitmentCorrection",
        "PersistentConversationSession", "PersistentConversationAnswerPlan",
        "PersistentConversationClarification", "DialogueRelationEvidence",
        "EpisodicEvent", "SituationClaim", "SituationEntity", "SituationPlan",
        "SituationAnswerPlan",
    )
    return {k: int(c.get(k, 0)) for k in interesting}


class DaemonHarness:
    def __init__(self, scratch: Path, ckpt_dir: Path):
        import scripts.jabberwock_daemon as jd
        self.jd = jd
        self.scratch = scratch
        self.ckpt_dir = ckpt_dir
        self.runs_dir = scratch / "runs"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.stop = None
        self.thread = None
        self.state = None
        self.adapter = None
        self._load_state(initial=True)

    def _load_state(self, initial: bool = False):
        jd = self.jd
        if self.stop is not None:
            self.stop.set()
            self.thread.join(timeout=15)
            self.stop = None
            self.thread = None
        if initial:
            adapter, booted_from = jd.boot(
                self.ckpt_dir, "conversation", strict_profile=True)
        else:
            adapter, booted_from = jd.boot(
                self.ckpt_dir, "conversation", strict_profile=True)
        adapter.s.set_attr(adapter.agent, "local_qwen_teacher_enabled", 0)
        adapter.shadow_read = False
        adapter.deep_ingest = False
        adapter.turn_path = "production"
        state = jd.DaemonState(adapter, booted_from)
        state.runs_dir = str(self.runs_dir)
        jd.init_chat_history(state, self.ckpt_dir, adapter)
        self.state = state
        self.adapter = adapter
        self.stop = threading.Event()
        self.thread = threading.Thread(
            target=jd.tick_loop,
            args=(state, self.stop, 200.0, 0, str(self.runs_dir)),
            kwargs={"fetch_every": 0, "browse_every": 0, "voice_ctx": None,
                    "voice_every": 0, "concern_every": 0, "close_every": 0,
                    "world_every": 0, "world_ctx": None,
                    "auto_approve_every": 0, "imagine_every": 0,
                    "collapse_every": 0, "self_correct_every": 0,
                    "search_every": 0, "detail_every": 0, "steer_every": 0,
                    "study_every": 0},
            daemon=True,
        )
        self.thread.start()

    def begin_session(self, session_id: str):
        from domains.persistent_conversation import begin_session
        with self.jd.AGENT_LOCK:
            begin_session(self.adapter, session_id)
        self.state.dirty.set()

    def reload(self):
        jd = self.jd
        with jd.AGENT_LOCK:
            jd.checkpoint(self.adapter, self.ckpt_dir, 1)
        self._load_state(initial=False)
        # begin_session was stored on the graph; re-select explicitly too.
        return True

    def turn(self, text: str, session_id: str, timeout: float = 15.0) -> dict:
        jd = self.jd
        import substrate_rs as srs
        started = time.monotonic()
        ticks_before = self.state.ticks
        with jd.AGENT_LOCK:
            turn_id = jd._ingest_daemon_chat_turn(self.state, text)
            mid = srs.NodeID(int(turn_id))
        self.state.dirty.set()
        reply = None
        outcome = "pending"
        stalled_reason = None
        deadline = started + timeout
        while time.monotonic() < deadline:
            time.sleep(0.01)
            # Keep the real daemon scheduler awake while this turn is pending
            # instead of waiting for the 1 Hz idle keepalive between passes.
            self.state.dirty.set()
            with jd.AGENT_LOCK:
                reply = self.adapter.graph_turn_reply(mid)
                outcome = self.adapter.graph_turn_reply_outcome(mid)
                still_pending = int(turn_id) in self.state.pending_turns
                ticks = self.state.ticks
                if reply is not None or not still_pending:
                    break
                # Terminal no-reply/error outcomes that the daemon loop keeps
                # in pending_turns (expected/unrepresented/reply_ready without
                # a release) are bounded here rather than waiting forever.
                if (outcome in {"unrepresented", "expected"}
                        and ticks >= ticks_before + 4
                        and not self.state.pending_search_host_actions
                        and not self.state.pending_teacher_host_actions):
                    if outcome == "unrepresented":
                        stalled_reason = "unrepresented_no_release"
                        break
        elapsed = time.monotonic() - started
        timed_out = (reply is None and outcome not in {"not_expected"}
                     and stalled_reason is None
                     and int(turn_id) in self.state.pending_turns
                     and time.monotonic() >= deadline)
        if stalled_reason is not None:
            # Remove the non-terminal pending marker so later turns proceed.
            with jd.AGENT_LOCK:
                self.state.pending_turns.pop(int(turn_id), None)
        with jd.AGENT_LOCK:
            trace = _message_trace(self.adapter, mid)
            if reply is None:
                # Some no-reply paths still carry a terminal graph surface.
                maybe = self.adapter._graph_reply_for(mid)
                if maybe is not None:
                    reply = maybe
            graph_trace_counts = _snapshot_counts(self.adapter)
        return {
            "turn_id": int(turn_id),
            "prompt": text,
            "reply": reply,
            "outcome": outcome,
            "timeout": bool(timed_out),
            "stalled_reason": stalled_reason,
            "elapsed_seconds": round(elapsed, 3),
            "trace": trace,
            "graph_counts": graph_trace_counts,
        }

    def close(self):
        if self.stop is not None:
            self.stop.set()
            if self.thread is not None:
                self.thread.join(timeout=15)
            self.stop = None


def run_dialogue(harness: DaemonHarness, dialogue: dict, timeout: float) -> list[dict]:
    harness.begin_session(dialogue["session_id"])
    results = []
    for turn in dialogue["turns"]:
        if turn.get("reload_before"):
            harness.reload()
            harness.begin_session(dialogue["session_id"])
        result = harness.turn(turn["text"], dialogue["session_id"], timeout=timeout)
        result["turn_key"] = turn["id"]
        results.append(result)
    return results


def run(manifest_path: Path, keys_path: Path, output: Path,
        timeout: float = 15.0, only: str | None = None,
        run_controls: bool = True) -> dict:
    manifest = json.loads(manifest_path.read_text())
    keys = json.loads(keys_path.read_text())
    original_connect = _deny_inet_connect()
    _deny_external_transports()
    rows = []
    started = time.monotonic()
    try:
        for dialogue in manifest["dialogues"]:
            if only and dialogue["id"] != only:
                continue
            with tempfile.TemporaryDirectory(prefix="jbw-situation-") as tmp:
                scratch = Path(tmp)
                ckpt_dir = _prepare_ckpt(scratch)
                source_sha = _sha(ckpt_dir / "snapshot-20261219T000000_000000.save")
                harness = DaemonHarness(scratch, ckpt_dir)
                try:
                    before_counts = _snapshot_counts(harness.adapter)
                    results = run_dialogue(harness, dialogue, timeout)
                    after_counts = _snapshot_counts(harness.adapter)
                    scored = scoring.score_dialogue(dialogue, results, keys)
                    controls = []
                    if run_controls:
                        for control in manifest.get("controls", {}).get("disjoint_sessions", []):
                            if control.get("ask_about") != dialogue["id"]:
                                continue
                            session_id = f"situation-v1:control:{dialogue['id']}"
                            harness.begin_session(session_id)
                            question = (
                                "What did the person say about "
                                + dialogue["id"].replace("_", " ")
                                + "?"
                            )
                            # Ask a concrete question about this dialogue's facts
                            # from a fresh session; nothing from it must leak.
                            if dialogue["id"] == "dev_bakery":
                                question = "What did Lena say about the oven?"
                            elif dialogue["id"] == "heldout_pool":
                                question = "What did Mira say about the shallow pool?"
                            elif dialogue["id"] == "heldout_repeater":
                                question = "Who will inspect the radio repeater?"
                            elif dialogue["id"] == "dev_tool_shed":
                                question = "What did Priya say about the ladder?"
                            result = harness.turn(question, session_id, timeout=timeout)
                            leaked = [
                                surface for surface in control.get("forbidden_surface", [])
                                if result.get("reply") and surface.casefold() in result["reply"].casefold()
                            ]
                            controls.append({
                                "session_id": session_id,
                                "question": question,
                                "reply": result.get("reply"),
                                "outcome": result.get("outcome"),
                                "timeout": result.get("timeout"),
                                "leaked_surfaces": leaked,
                                "passed": not leaked,
                                "trace": result.get("trace"),
                            })
                    rows.append({
                        "dialogue_id": dialogue["id"],
                        "split": dialogue.get("split"),
                        "session_id": dialogue.get("session_id"),
                        "checkpoint_source_sha256": source_sha,
                        "counts_before": before_counts,
                        "counts_after": after_counts,
                        "results": results,
                        "score": scored,
                        "disjoint_session_controls": controls,
                    })
                finally:
                    harness.close()
    finally:
        socket.socket.connect = original_connect
    report = {
        "schema": "jabberwock_situation_run.v1",
        "generated_at": "2026-12-19",
        "manifest_sha256": _sha(manifest_path),
        "semantic_keys_sha256": _sha(keys_path),
        "checkpoint_sha256": _sha(CHECKPOINT),
        "runtime_git_head": os.popen("git rev-parse HEAD").read().strip(),
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "teacher_and_network": "denied (OZMA_NO_LLM=1, OCELOT_TEACHER=none, retrieval seams return empty, AF_INET/AF_INET6 connect raises)",
        "dialogues": rows,
        "total_turns": sum(row["score"]["turns_total"] for row in rows),
        "passed_turns": sum(row["score"]["turns_passed"] for row in rows),
        "failed_turns": sum(row["score"]["turns_failed"] for row in rows),
        "failed_turn_ids": [
            tid for row in rows for tid in row["score"]["failed_turn_ids"]
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--only")
    ap.add_argument("--no-controls", action="store_true")
    args = ap.parse_args()
    report = run(
        MANIFEST, KEYS, Path(args.output), timeout=args.timeout,
        only=args.only, run_controls=not args.no_controls,
    )
    print(json.dumps({
        "output": args.output,
        "total_turns": report["total_turns"],
        "passed_turns": report["passed_turns"],
        "failed_turns": report["failed_turns"],
        "failed_turn_ids": report["failed_turn_ids"],
        "elapsed_seconds": report["elapsed_seconds"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
