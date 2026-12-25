#!/usr/bin/env python3
"""Matched multi-turn correction/reload controls for inherited reports."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402
from scripts.qwen_persistent_reported_scope_controls import (  # noqa: E402
    BASE, TRAINED, _construction,
)

FIRST = "Nora thinks the footbridge is open, but says we should cross before noon."
INTERRUPTION = "The paintbrushes are stored in the shed."
CORRECTION = (
    'Actually, when I said "we should cross before noon", I meant '
    '"we should wait until the ranger inspects the bridge".')
REPORTER_CHANGE_CORRECTION = (
    'Actually, when I said "we should cross before noon", I meant '
    '"Mira says we should wait until the ranger inspects the bridge".')
HISTORICAL_QUERY = "What did you say before?"
CURRENT_QUERY = "What did you correct?"
REPORT_QUERY = "Who reported that we should cross before noon?"
CURRENT_REPORT_QUERY = "What does Nora now recommend?"
HISTORICAL_REPORT_QUERY = "What did Nora say before?"
OLD_TEXT = "we should cross before noon"
NEW_TEXT = "we should wait until the ranger inspects the bridge"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _query(agent, text):
    answer = agent.converse(text, speaker="IndependentEvaluator")
    message = next((m for m in reversed(list(agent.s.nodes("Message")))
                   if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                   and agent.s.node(m)["attrs"].get("text") == text), None)
    attrs = agent.s.node(message)["attrs"] if message else {}
    return answer, attrs


def _run_arm(arm: str, checkpoint: Path, mutation: str | None,
             scratch: Path, *, correction_text: str = CORRECTION,
             current_holder: str = "Nora") -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    construction = _construction(agent)
    if mutation == "withdraw":
        if construction is None:
            raise AssertionError("withdrawal arm lacks acquired report construction")
        agent.s.set_attr(construction, "status", "withdrawn")
    elif mutation == "restore":
        if construction is None:
            raise AssertionError("restoration arm lacks acquired report construction")
        agent.s.set_attr(construction, "status", "retained")

    session_id = f"reported-correction:{arm}"
    begin_session(agent, session_id)
    first_reply = agent.converse(FIRST, speaker="ScenarioSource")
    first_message = next(m for m in agent.s.nodes("Message")
                         if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                         and agent.s.node(m)["attrs"].get("text") == FIRST)
    interruption_reply = agent.converse(INTERRUPTION, speaker="Neighbor")
    correction_reply = agent.converse(correction_text, speaker="ScenarioSource")
    correction_message = next(m for m in agent.s.nodes("Message")
                              if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                              and agent.s.node(m)["attrs"].get("text") == correction_text)
    corrections_before = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                          if agent.s.node(c)["attrs"].get("session_id") == session_id
                          and agent.s.node(c)["attrs"].get("status") == "applied"]
    props_before = [p for p in agent.s.nodes("Proposition")
                    if agent.s.node(p)["attrs"].get("session_id") == session_id]
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{arm}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)

    # Exact message IDs remain stable across this full graph/rule roundtrip.
    first_after = next(m for m in agent.s.nodes("Message")
                       if int(m.value) == int(first_message.value))
    correction_after = next(m for m in agent.s.nodes("Message")
                            if int(m.value) == int(correction_message.value))
    reports = [p for p in agent.s.nodes("Proposition")
               if agent.s.node(p)["attrs"].get("session_id") == session_id
               and agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    report_nodes = [{"id": int(p.value),
                     "holder": agent.s.node(p)["attrs"].get("holder"),
                     "revision_status": agent.s.node(p)["attrs"].get("revision_status"),
                     "correction_id": agent.s.node(p)["attrs"].get("correction_id"),
                     "content": agent.s.node(p)["attrs"].get("content_surface"),
                     "source_ids": [int(m.value) for m in agent.inner.neighbours(
                         p, "supported_by_source_message")]}
                    for p in reports]
    corrections = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(c)["attrs"].get("session_id") == session_id
                   and agent.s.node(c)["attrs"].get("status") == "applied"]
    correction_rows = [{"id": int(c.value), **agent.s.node(c)["attrs"],
                        "target_ids": [int(m.value) for m in agent.inner.neighbours(
                            c, "corrects_message")],
                        "recorded_by_ids": [int(m.value) for m in agent.inner.neighbours(
                            c, "recorded_by_message")]}
                       for c in corrections]

    if mutation == "transcript_only":
        for proposition in list(agent.s.nodes("Proposition")):
            if agent.s.node(proposition)["attrs"].get("session_id") == session_id:
                agent.s.remove_node(proposition)
        for correction in corrections:
            agent.s.remove_node(correction)
    raw_turns_survive = all(agent.s.has_node(m) for m in
                            (first_after, correction_after))
    remaining_props = [p for p in agent.s.nodes("Proposition")
                       if agent.s.node(p)["attrs"].get("session_id") == session_id]
    remaining_corrections = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                             if agent.s.node(c)["attrs"].get("session_id") == session_id]

    historical, hist_attrs = _query(agent, HISTORICAL_QUERY)
    current, current_attrs = _query(agent, CURRENT_QUERY)
    old_source, old_source_attrs = _query(agent, REPORT_QUERY)
    current_report_query = f"What does {current_holder} now recommend?"
    current_report, current_report_attrs = _query(agent, current_report_query)
    historical_report, historical_report_attrs = _query(agent, HISTORICAL_REPORT_QUERY)
    rules_after = len(agent.inner.export_rules())
    historical_reports = [row for row in report_nodes
                          if row["revision_status"] == "superseded_but_retained"]
    current_reports = [row for row in report_nodes if row["revision_status"] == "current"]
    report_is_linked = (
        len(historical_reports) == 1 and len(current_reports) == 1
        and historical_reports[0]["holder"] == "Nora"
        and current_reports[0]["holder"] == current_holder
        and int(first_after.value) in historical_reports[0]["source_ids"]
        and int(correction_after.value) in current_reports[0]["source_ids"]
        and OLD_TEXT in historical_reports[0]["content"].casefold()
        and NEW_TEXT in current_reports[0]["content"].casefold()
        and current_reports[0]["correction_id"] == int(corrections[0].value))
    correction_is_linked = (len(correction_rows) == 1 and
                            correction_rows[0].get("target_ids") == [int(first_after.value)] and
                            correction_rows[0].get("recorded_by_ids") == [int(correction_after.value)] and
                            correction_rows[0].get("superseded_proposition", "").casefold()
                            == OLD_TEXT and NEW_TEXT in
                            correction_rows[0].get("corrected_proposition", "").casefold())
    historical_pass = OLD_TEXT in historical.casefold() and "history" in historical.casefold()
    current_pass = OLD_TEXT in current.casefold() and NEW_TEXT in current.casefold()
    report_answer_pass = ("Nora" in old_source and "reported" in old_source.casefold()
                          and ("not independently verified" in old_source.casefold()
                               or "does not establish" in old_source.casefold()))
    current_report_pass = (NEW_TEXT in current_report.casefold()
                           and f"{current_holder}'s current reported statement" in current_report
                           and "not independent verification" in current_report.casefold()
                           and OLD_TEXT not in current_report.casefold())
    historical_report_pass = (OLD_TEXT in historical_report.casefold()
                              and "Nora's historical reported statement" in historical_report
                              and NEW_TEXT not in historical_report.casefold())
    route_count = sum(attrs.get("communication_route") == "persistent_conversation_graph"
                      for attrs in (hist_attrs, current_attrs, old_source_attrs,
                                    current_report_attrs, historical_report_attrs))

    if mutation == "transcript_only":
        expected = "raw_transcript_alone_cannot_answer"
        passed = (raw_turns_survive and not remaining_props and not remaining_corrections
                  and all(not a.get("communication_route") for a in
                          (hist_attrs, current_attrs, old_source_attrs,
                           current_report_attrs, historical_report_attrs))
                  and not any(term in (historical + current + old_source + current_report
                                       + historical_report).casefold()
                              for term in ("footbridge", "nora", "noon", "ranger")))
    elif mutation != "withdraw" and "no_teaching" not in arm:
        expected = "retain_report_and_correction_across_reload"
        passed = (report_is_linked and correction_is_linked and historical_pass
                  and current_pass and report_answer_pass and current_report_pass
                  and historical_report_pass and route_count == 5)
    else:
        expected = "correction_without_taught_report_operation"
        passed = (not reports and correction_is_linked and historical_pass and current_pass
                  and not report_answer_pass and not old_source_attrs.get("communication_route")
                  and not current_report_attrs.get("communication_route")
                  and not historical_report_attrs.get("communication_route"))

    return {
        "arm": arm, "mutation": mutation, "expected": expected,
        "turns": [FIRST, INTERRUPTION, correction_text],
        "first_reply": first_reply, "interruption_reply": interruption_reply,
        "correction_reply": correction_reply,
        "answers": {"historical": historical, "current": current,
                    "original_report_source": old_source,
                    "current_report_query": current_report_query,
                    "current_report": current_report,
                    "historical_report": historical_report},
        "post_reload": True, "qwen_disconnected": True,
        "rules_before_save": rules_before, "rules_after_reload": rules_after,
        "rule_reload_pass": rules_before == rules_after,
        "source_message_id": int(first_after.value),
        "correction_message_id": int(correction_after.value),
        "raw_dialogue_messages_survive": raw_turns_survive,
        "propositions_before_mask": len(props_before),
        "propositions_after_mask": len(remaining_props),
        "corrections_before_mask": len(corrections_before),
        "corrections_after_mask": len(remaining_corrections),
        "reported_speech": report_nodes,
        "correction_records": correction_rows,
        "checks": {"source_linked_report": report_is_linked,
                   "unique_correction_target_and_source": correction_is_linked,
                   "historical_retrieval": historical_pass,
                   "corrected_retrieval": current_pass,
                   "original_source_query": report_answer_pass,
                   "current_report_retrieval": current_report_pass,
                   "historical_report_retrieval": historical_report_pass,
                   "answer_routes": route_count},
        "passed": passed,
    }


def _run_unresolved_correction(arm: str, *, ambiguous: bool,
                               scratch: Path) -> dict:
    """Ensure ambiguous or cross-speaker quotes do not revise a claim."""
    agent = WorldAdapter.load(TRAINED)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"reported-correction-negative:{arm}"
    begin_session(agent, session_id)
    agent.converse(FIRST, speaker="ScenarioSource")
    if ambiguous:
        # Two same-speaker antecedents contain the exact quoted phrase; neither
        # may be silently chosen as the correction target.
        agent.converse("Nora again says we should cross before noon.",
                       speaker="ScenarioSource")
        correction_speaker = "ScenarioSource"
        expected = "ambiguous_quoted_target_abstains"
    else:
        correction_speaker = "OtherSource"
        expected = "different_speaker_correction_abstains"
    reply = agent.converse(CORRECTION, speaker=correction_speaker)
    corrections = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                   if agent.s.node(c)["attrs"].get("session_id") == session_id
                   and agent.s.node(c)["attrs"].get("status") == "applied"]
    save_path = scratch / f"{arm}.save"
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    corrections_after = [c for c in agent.s.nodes("PropositionCommitmentCorrection")
                         if agent.s.node(c)["attrs"].get("session_id") == session_id
                         and agent.s.node(c)["attrs"].get("status") == "applied"]
    successors = [p for p in agent.s.nodes("Proposition")
                  if agent.s.node(p)["attrs"].get("session_id") == session_id
                  and agent.s.node(p)["attrs"].get("frame_kind") == "corrected_report"]
    return {
        "arm": arm, "expected": expected, "reply": reply,
        "correction_speaker": correction_speaker,
        "applied_corrections_before_reload": len(corrections),
        "applied_corrections_after_reload": len(corrections_after),
        "corrected_report_successors_after_reload": len(successors),
        "qwen_disconnected": True, "post_reload": True,
        "passed": not corrections and not corrections_after and not successors,
    }


def run(output: Path, trained: Path = TRAINED, base: Path = BASE) -> dict:
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-reported-correction-") as temp:
        scratch = Path(temp)
        arms = [
            _run_arm("trained", trained, None, scratch),
            _run_arm("no_teaching", base, None, scratch),
            _run_arm("withdrawn", trained, "withdraw", scratch),
            _run_arm("restored", trained, "restore", scratch),
            _run_arm("transcript_only", trained, "transcript_only", scratch),
        ]
        reporter_change_arms = [
            _run_arm("reporter_change_trained", trained, None, scratch,
                     correction_text=REPORTER_CHANGE_CORRECTION,
                     current_holder="Mira"),
            _run_arm("reporter_change_no_teaching", base, None, scratch,
                     correction_text=REPORTER_CHANGE_CORRECTION,
                     current_holder="Mira"),
            _run_arm("reporter_change_withdrawn", trained, "withdraw", scratch,
                     correction_text=REPORTER_CHANGE_CORRECTION,
                     current_holder="Mira"),
            _run_arm("reporter_change_restored", trained, "restore", scratch,
                     correction_text=REPORTER_CHANGE_CORRECTION,
                     current_holder="Mira"),
            _run_arm("reporter_change_transcript_only", trained, "transcript_only", scratch,
                     correction_text=REPORTER_CHANGE_CORRECTION,
                     current_holder="Mira"),
        ]
        negative_controls = [
            _run_unresolved_correction("ambiguous_quote", ambiguous=True, scratch=scratch),
            _run_unresolved_correction("different_speaker", ambiguous=False, scratch=scratch),
        ]
    report = {
        "schema": "qwen_persistent_reported_scope_correction_eval.v1",
        "status": "completed", "qwen_connected": False,
        "inputs": {"trained": {"path": str(trained), "sha256": _sha(trained)},
                   "base": {"path": str(base), "sha256": _sha(base)}},
        "dialogue_sha256": hashlib.sha256("\n".join(
            (FIRST, INTERRUPTION, CORRECTION)).encode()).hexdigest(),
        "wall_seconds": round(time.monotonic() - started, 3),
        "arms": arms,
        "reporter_change_arms": reporter_change_arms,
        "false_correction_controls": negative_controls,
        "scores": {row["arm"]: {"passed": int(row["passed"]), "total": 1}
                   for row in arms},
        "reporter_change_scores": {
            row["arm"]: {"passed": int(row["passed"]), "total": 1}
            for row in reporter_change_arms},
        "false_correction_control_scores": {
            row["arm"]: {"passed": int(row["passed"]), "total": 1}
            for row in negative_controls},
        "limitation": ("This one correction trajectory tests source/scope retention, "
                       "current versus historical report retrieval, and the unique "
                       "quoted-correction contract. The ambiguous-quote and different-"
                       "speaker controls reject false bindings. This is not a broad "
                       "multi-family conversation benchmark."),
        "rerun_command": (
            "PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot "
            "python scripts/qwen_persistent_reported_scope_correction_eval.py "
            "--output /tmp/qwen-reported-scope-correction.json"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trained", type=Path, default=TRAINED)
    parser.add_argument("--base", type=Path, default=BASE)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.trained, args.base), ensure_ascii=False))
