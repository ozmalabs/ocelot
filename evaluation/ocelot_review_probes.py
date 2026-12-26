"""Disposable measurements for the December Ocelot validation.

Run one mode per process so peak RSS is attributable. No service or live
checkpoint is needed. All conversation inputs are synthetic.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import resource
import statistics
import tempfile
import time

from domains.engine_provenance import assert_measuring_engine


def timed(call, *args, **kwargs):
    start = time.perf_counter()
    value = call(*args, **kwargs)
    return value, round(time.perf_counter() - start, 4)


def worker_cycle(root):
    from scripts import ocelot_independent_learning_worker_experiment as trial
    from scripts import ocelot_independent_worker as worker

    paths = worker.Paths(root)
    paths.ensure()
    config = worker.Config(state=root)
    events = trial._events_from_manifest(json.loads(trial.CASES.read_bytes()))
    rows = []

    def record(phase, result, expected=0):
        if result["returncode"] != expected:
            raise RuntimeError(result)
        manifest = worker._load_commit(paths)
        agent, elapsed = timed(worker._verify_checkpoint, paths, manifest)
        with closing(agent):
            assert worker._graph_stats(agent) == manifest["graph"]
        rows.append({
            "phase": phase, "exit": result["returncode"],
            "seconds": result["wall_seconds"], "verified_load_s": elapsed,
            "generation": manifest["generation"], "bytes": manifest["checkpoint_bytes"],
            **manifest["graph"], **manifest["cursor"],
            "ledger_keys": len(manifest["ledger"]["applied"]),
        })
        return manifest

    start = record("init", trial._init_worker(root))
    batch = events["validation"] + events["training_flat"]
    paths.inbox.write_bytes(b"malformed\n" + b"".join(
        worker._canonical_json(event) + b"\n" for event in batch))

    def once():
        return trial._run_worker(root, "--once")

    # Crash after intake to measure replay separately in another interpreter.
    intake = record("intake", trial._run_worker(
        root, "--once", "--inject-fault", "after_intake_commit_before_replay"),
        worker.EXIT_FAULT)
    assert intake["cursor"]["offset"] == paths.inbox.stat().st_size
    rejected = paths.rejected.read_bytes()
    assert len(rejected.splitlines()) == 1
    learned = record("replay", once())
    assert learned["phase"] == "replay"
    assert record("idle_restart", once()) == learned
    assert len(trial._summary(root)["bindings"]) == 2

    answers = []
    for i, (session, actor, role, label) in enumerate((
            ("worker_live_assert_1", "guards", "reporter", "reporter"),
            ("worker_live_suspect_1", "farmers", "belief_holder", "holder"))):
        trial._append(root, events["fresh"][2*i:2*i+2])
        record(f"query_{role}", once())
        probe = trial._probe_fresh_query_assertion(
            trial._summary(root), session, actor, role, label)
        assert probe["passed"], probe
        answers.append(probe["reply_row"]["released_reply"])

    prior = worker._load_commit(paths)
    worker._append_line_fsync(paths.inbox, batch[0])
    duplicate = record("duplicate", once())
    assert duplicate["ledger"] == prior["ledger"]
    assert duplicate["counters"]["evidence_duplicates"] == 1
    assert paths.rejected.read_bytes() == rejected
    rollback = record("rollback", trial._rollback_worker(
        root, start["generation"], "disposable review control"))
    assert rollback["checkpoint_sha256"] == start["checkpoint_sha256"]
    assert rollback["ledger"] == duplicate["ledger"]
    assert rollback["cursor"] == duplicate["cursor"]
    assert record("post_rollback_idle", once()) == rollback
    return {"budget_bytes": config.max_checkpoint_bytes, "phases": rows,
            "answers": answers, "children_max_rss_kib":
                resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}


def boot_profile():
    from substrate.world_adapter import WorldAdapter
    from substrate.boot_profiles import load_conversation_seed_profile

    adapter = WorldAdapter(seeds=())
    report = load_conversation_seed_profile(adapter)
    assert report["selection_complete"] and not report["failed"], report["failed"]
    assert {"situation_conversation", "situation_conversation_cues"}.issubset(
        report["loaded_seed_ids"])
    return adapter


def profile(root):
    from substrate.world_adapter import WorldAdapter
    from scripts.ocelot_independent_worker import _graph_stats

    path = root / "conversation.save"
    agent, boot = timed(boot_profile)
    with closing(agent):
        graph = _graph_stats(agent)
        _, save = timed(agent.save, path)
    resumed, load = timed(WorldAdapter.load, path)
    turns = []
    with closing(resumed):
        restored_graph = _graph_stats(resumed)
        for text in (
            "Maya says Julia lent the flute to David on Friday.",
            "Correction: Maya says Julia lent the flute to Helen, not David.",
            "Correction: Maya says Julia lent the flute to Rachel, not Helen.",
            "Who borrowed the flute before Rachel?",
            "Who borrowed the flute before Helen?",
            "Who borrowed the flute before David?",
            "Ben says Julia lent the flute to Helen on Sunday.",
            "Who borrowed the flute before Helen?",
            "Who does Maya say borrowed the flute before Helen?",
        ):
            reply, wall = timed(resumed.converse, text,
                                speech_act=resumed.classify_speech_act(text))
            attrs = resumed.s.node(resumed._last_turn_inbound)["attrs"]
            turns.append({"text": text, "reply": reply, "seconds": wall,
                          "route": attrs.get("communication_route")})
    return {"boot_s": boot, "save_s": save, "load_s": load, "graph": graph,
            "bytes": path.stat().st_size, "restored": restored_graph, "turns": turns}


def curriculum(agent):
    from domains.conversation_action import select_curriculum_concerns

    # Vary open concerns while retaining the same real profile and no teacher.
    measurements = []
    for i in range(1, 257):
        interpretation = agent.s.add_node("CommunicationInterpretation", {
            "schema": "communication_interpretation.v1", "dispatch_path": "wordplay",
            "native_kind": "instruction", "intent": "wordplay:recognize",
            "arbitration_basis": "declarative_force", "status": "selected"})
        case = agent.s.add_node("ConversationEvaluationCase", {
            "case_key": str(i), "prompt": f"calendar question {i}", "passed": False,
            "dispatch_trace": {"reply_from": "agent"},
            "communication_interpretation_id": {"__nid__": int(interpretation.value)}})
        agent.inner.add_edge_unchecked(case, "has_interpretation", interpretation)
        agent.s.add_node("SelfConcern", {
            "source": "human_feedback", "status": "noted", "kind": "reply_fix",
            "content": f"calendar concern {i}", "priority": i, "evaluation_case_key": str(i)})
        if i in (32, 128, 256):
            for check in (False, True):
                samples = []
                for _ in range(5):
                    rows, elapsed = timed(select_curriculum_concerns, agent, limit=8,
                                          framing="calendar", require_replayable_evidence=check)
                    assert rows and rows[0][1]["priority"] == i
                    samples.append(elapsed)
                measurements.append({"concerns": i, "check_evidence": check,
                                     "median_s": statistics.median(samples),
                                     "samples_s": samples})
    return measurements


def construction(agent, mode):
    from domains import teacher_construction_replay as replay
    if mode == "source":
        declaration = {
            "name": "conversation evidence disagreement",
            "pattern": "compare_explicit_source_and_claim(source, claim)",
            "operation": "conversation_evidence_disagreement",
            "bindings": {"source": "source", "claim": "claim"},
        }
    else:
        first, last = ("x", "y") if mode == "reverse" else ("y", "x")
        declaration = {"name": "ordering", "pattern":
                       f"For X after Y, answer: {first} is the earlier event; {last} is later."}
    lesson = agent.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned"})
    evidence = agent.s.add_node("TeacherEvidence", {
        "verification_policy": "independent_witness"})
    proposal = agent.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", **declaration})
    agent.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
    agent.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
    count, elapsed = timed(replay.evaluate_pending, agent)
    results = [agent.s.node(n)["attrs"] for edge in
               ("has_independent_witness", "has_replay_blocker", "has_replay_failure")
               for n in agent.inner.neighbours(proposal, edge)]
    assert len(results) == 1, results
    result, = results
    return {"witnesses": count, "seconds": elapsed, "outcome": result.get("outcome"),
            "reason": result.get("reason"), "replay_kind": result.get("replay_kind"),
            "controls_preserved": result.get("controls_preserved"),
            "cases": [{k: row.get(k) for k in ("prompt", "expected", "passed",
                                                "improved", "stable", "turns")}
                      for row in result.get("cases", [])]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=(
        "worker", "profile", "curriculum", "ordering", "reverse", "source"))
    mode = parser.parse_args().mode
    os.environ["OZMA_SEED_PERSIST_DISABLED"] = "1"
    provenance = assert_measuring_engine()
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ocelot-review-") as directory:
        root = Path(directory)
        if mode == "worker":
            result = worker_cycle(root)
        elif mode == "profile":
            result = profile(root)
        else:
            with closing(boot_profile()) as agent:
                result = (curriculum(agent) if mode == "curriculum"
                          else construction(agent, mode))
    print(json.dumps({"mode": mode, "engine": provenance["sha256"],
                      "sources": provenance["source_fingerprint"], "result": result,
                      "seconds": round(time.perf_counter() - start, 4),
                      "max_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
