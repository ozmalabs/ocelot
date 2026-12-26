#!/usr/bin/env python3
"""Replay a saved productive-grammar dialogue with Qwen disconnected."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.dialogue_relation_learning import classify_relation_claim
from scripts.qwen_productive_grammar_dialogue import POST_RELOAD_PROBE
from scripts.qwen_semantic_acquisition_experiment import _idle
from substrate.world_adapter import WorldAdapter

DEFAULT_LEARNER = ROOT / "evaluation/reports/qwen_productive_grammar_trained_v3_20261216.save"
DEFAULT_SOURCE = ROOT / "evaluation/reports/qwen_productive_grammar_dialogue_v4_20261216.json"
DEFAULT_REPORT = ROOT / "evaluation/reports/qwen_productive_grammar_replay_v1_20261216.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_productive_grammar_replay_v1_20261216.save"
IDLE_EPOCHS = 64


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _turn_diagnostics(agent, message):
    attrs = agent.s.node(message)["attrs"] if message is not None else {}
    keys = (
        "comp_kind", "comp_verb", "comp_predicate", "comp_content",
        "sak_first_pos", "instruction_hypothesised",
        "instruction_hypothesis_acknowledged", "communication_route",
        "turn_reply_surface", "conversation_action_error",
        "dialogue_relation_release_error", "relation_claim_clarification_error",
        "relation_claim_alias", "relation_context_alias",
    )
    result = {key: attrs[key] for key in keys if key in attrs}
    interpretation = attrs.get("communication_interpretation_id")
    if interpretation is not None and agent.s.has_node(interpretation):
        result["interpretation"] = dict(agent.s.node(interpretation)["attrs"])
    return result


def replay(learner: Path, source: Path, report_path: Path,
           checkpoint: Path, idle_epochs: int = IDLE_EPOCHS) -> dict:
    for output in (report_path, checkpoint):
        if output.exists():
            raise FileExistsError(output)
    source_report = json.loads(source.read_text(encoding="utf-8"))
    agent = WorldAdapter.load(learner)
    prior_construction_ids = {
        int(node.value) for node in agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")}
    prior_ordinary_correction_ids = {
        int(node.value) for node in agent.s.nodes("PropositionCommitmentCorrection")}
    prior_teacher_correction_ids = {
        int(node.value) for node in agent.s.nodes("PropositionConstructionCorrection")}
    prior_cycle_ids = {int(node.value) for node in agent.s.nodes("MemoryCycle")}
    turns = []
    for original in source_report.get("dialogue", []):
        utterance = original.get("partner_utterance")
        speaker = original.get("speaker")
        if not utterance or not speaker:
            continue
        reply = agent.converse(utterance, speaker=speaker)
        message = next((node for node in reversed(list(agent.s.nodes("Message")))
                        if agent.s.node(node)["attrs"].get("from") == "interlocutor"
                        and agent.s.node(node)["attrs"].get("text") == utterance), None)
        attrs = agent.s.node(message)["attrs"] if message is not None else {}
        turns.append({
            "exchange": original.get("exchange"),
            "speaker": speaker,
            "input": utterance,
            "reply": reply,
            "reply_kind": original.get("reply_kind"),
            "route": attrs.get("communication_route"),
            "reply_source": attrs.get("reply_source") or attrs.get("turn_reply_source"),
            "diagnostics": _turn_diagnostics(agent, message),
            "message_id": int(message.value) if message is not None else None,
        })
    consolidation = _idle(agent, epochs=idle_epochs)
    new_cycles = [dict(agent.s.node(node)["attrs"])
                  for node in agent.s.nodes("MemoryCycle")
                  if int(node.value) not in prior_cycle_ids]
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    parsed = classify_relation_claim(POST_RELOAD_PROBE, agent=restored)
    transfer_reply = restored.converse(POST_RELOAD_PROBE,
                                       speaker="HeldOutEvaluator")
    new_constructions = [dict(agent.s.node(node)["attrs"])
                         for node in agent.s.nodes(
                             "LearnedPropositionCommitmentConstruction")
                         if int(node.value) not in prior_construction_ids]
    new_ordinary_corrections = [
        dict(agent.s.node(node)["attrs"])
        for node in agent.s.nodes("PropositionCommitmentCorrection")
        if int(node.value) not in prior_ordinary_correction_ids]
    new_teacher_corrections = [
        dict(agent.s.node(node)["attrs"])
        for node in agent.s.nodes("PropositionConstructionCorrection")
        if int(node.value) not in prior_teacher_correction_ids]
    dialogue_message_ids = {row["message_id"] for row in turns
                            if row.get("message_id") is not None}
    dialogue_replays = [row for row in consolidation
                        if dialogue_message_ids.intersection(
                            row.get("source_message_ids") or [])]
    report = {
        "schema": "qwen_productive_grammar_qwen_free_replay.v1",
        "source_dialogue": str(source.relative_to(ROOT)),
        "source_dialogue_sha256": _sha(source),
        "learner": str(learner.relative_to(ROOT)),
        "learner_sha256": _sha(learner),
        "checkpoint": str(checkpoint.relative_to(ROOT)),
        "checkpoint_sha256": _sha(checkpoint),
        "qwen_connected": False,
        "new_qwen_calls": 0,
        "replayed_turn_count": len(turns),
        "idle_epochs": idle_epochs,
        "turns": turns,
        "learning_delta": {
            "new_construction_count": len(new_constructions),
            "new_constructions": new_constructions,
            "new_ordinary_correction_count": len(new_ordinary_corrections),
            "new_ordinary_corrections": new_ordinary_corrections,
            "new_teacher_correction_count": len(new_teacher_corrections),
            "new_teacher_corrections": new_teacher_corrections,
            "consolidation_cycles": len(new_cycles),
            "completed_cycles": sum(row.get("status") == "completed"
                                     for row in new_cycles),
            "selected_replay_count": len(consolidation),
            "selected_replays": consolidation,
            "dialogue_message_ids": sorted(dialogue_message_ids),
            "replay_of_dialogue_message_count": len(dialogue_replays),
            "replays_of_dialogue_messages": dialogue_replays,
        },
        "post_reload_transfer": {
            "input": POST_RELOAD_PROBE,
            "stance": parsed.get("stance"),
            "frames": parsed.get("commitment_frames"),
            "reply": transfer_reply,
            "passed": (
                parsed.get("stance") == "reported_speech"
                and "Sel believes" in transfer_reply
                and "Orin's earlier doubt" in transfer_reply
                and "has ceased" in transfer_reply),
        },
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--learner", type=Path, default=DEFAULT_LEARNER)
    parser.add_argument("--source-dialogue", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--idle-epochs", type=int, default=IDLE_EPOCHS)
    args = parser.parse_args()
    report = replay(args.learner.resolve(), args.source_dialogue.resolve(),
                    args.report.resolve(), args.checkpoint.resolve(),
                    idle_epochs=args.idle_epochs)
    print(json.dumps({"report": str(args.report),
                      "replayed_turn_count": report["replayed_turn_count"],
                      "new_qwen_calls": 0,
                      "learning_delta": report["learning_delta"],
                      "post_reload_transfer": report["post_reload_transfer"]["passed"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
