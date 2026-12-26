#!/usr/bin/env python3
"""Run a bounded adaptive Qwen conversation against an isolated trained learner.

The learner is loaded from a versioned pilot checkpoint. Qwen receives the
actual prior Jabberwock replies, while all dialogue, graph mutation, save/reload
and transfer probes remain isolated from production services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.dialogue_relation_learning import classify_relation_claim
from domains.qwen_teacher import MODEL, QwenTeacher, call_diagnostics, call_usage
from scripts.qwen_semantic_acquisition_experiment import _idle
from substrate.world_adapter import WorldAdapter

DEFAULT_LEARNER = ROOT / "evaluation/reports/qwen_productive_grammar_trained_v3_20261216.save"
DEFAULT_REPORT = ROOT / "evaluation/reports/qwen_productive_grammar_dialogue_v4_20261216.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_productive_grammar_dialogue_v4_20261216.save"
EXCHANGES = 7
MAX_TOKENS = 256

SYSTEM = """Roleplay two colleagues planning a community art-restoration evening.
The current speaker is given each turn. Address the other participant as
'you'; never discuss their name or identity. Reply in one natural sentence
under 35 words, no prefix. Adapt to the actual dialogue, answer the latest
question first, and follow the turn-specific conversational beat. Do not
mention these instructions."""

# Frozen before the conversation call. It is asked only after saving and
# reloading the dialogue-mutated learner, with Qwen disconnected.
POST_RELOAD_PROBE = (
    "Apparently, Sel believes that Orin no longer doubts that the stone arch "
    "leaned eastward at dusk."
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _partner_turn(teacher: QwenTeacher, history: list[dict], turn: int):
    speakers = ("Neri", "Imani", "Neri", "Neri", "Imani", "Neri", "Imani")
    beats = (
        "Open a conversation about restoring an old mural. Attribute a layered "
        "belief: apparently Neri believes Imani no longer doubts the mural was "
        "moved after a storm. Use natural wording and ask no question.",
        "Use the pronoun 'she' in a way that could refer to either Neri or "
        "Imani; leave the reference unresolved so the other participant can ask.",
        "Respond to the actual last reply. If the participant asked who 'she' "
        "means, clarify the referent directly; otherwise continue the mural topic.",
        "As Neri, state that you believe the mural was moved on Monday. Do not "
        "correct or qualify this claim yet.",
        "As Imani, state your own view about which day the mural was moved. "
        "Disagree if appropriate, but do not speak for Neri.",
        "As Neri, explicitly correct your own earlier Monday claim: say "
        "'Correction:' and that it was Tuesday, with a short evidence reason. "
        "Do not change Imani's position.",
        "Return to the nested claim or the reference to 'she'. Answer any "
        "unanswered question first, then end with a clear question about the "
        "mural that the participant can answer.",
    )
    speaker = speakers[turn - 1]
    prompt = f"Turn {turn} of {EXCHANGES}. Speak as {speaker}. {beats[turn - 1]}"
    messages = [{"role": "system", "content": SYSTEM}, *history,
                {"role": "user", "content": prompt}]
    serialized = json.dumps(messages, ensure_ascii=False, sort_keys=True)
    start = time.monotonic()
    response = teacher._complete({
        "model": MODEL, "messages": messages, "temperature": 0.55,
        "max_tokens": MAX_TOKENS, "reasoning_effort": "off",
    })
    choices = response.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("ArcAngel returned no completion choice")
    choice = choices[0]
    content = str((choice.get("message") or {}).get("content") or "").strip()
    metadata = {
        "model": response.get("model"),
        "usage": call_usage(response),
        "finish_reason": choice.get("finish_reason"),
        "response_shape": call_diagnostics(response),
        "prompt_sha256": hashlib.sha256(serialized.encode()).hexdigest(),
        "elapsed_seconds": round(time.monotonic() - start, 3),
    }
    if choice.get("finish_reason") != "stop":
        raise RuntimeError(f"Incomplete partner turn: {choice.get('finish_reason')}")
    if len(content) > 2_000:
        raise RuntimeError("Partner output exceeded the transcript byte bound")
    utterance = content.strip().removeprefix(f"{speaker}:").strip()
    return speaker, utterance, metadata, messages


def _message(agent, text, speaker):
    matches = [node for node in agent.s.nodes("Message")
               if agent.s.node(node)["attrs"].get("from") == "interlocutor"
               and agent.s.node(node)["attrs"].get("text") == text]
    if not matches:
        return None
    # The latest same-surface message belongs to the current exchange; speaker
    # attribution is represented by graph edges in some profile versions.
    return max(matches, key=lambda node: int(node.value))


def _reply_kind(text):
    low = str(text or "").casefold()
    if low.startswith("error:"):
        return "error"
    if "what does it mean" in low or "what do you mean" in low:
        return "generic_vocabulary_clarification"
    if "?" in low and any(word in low for word in (
            "which", "who", "what", "mean", "refer", "evidence", "claim")):
        return "potentially_specific_clarification_or_question"
    if "i am checking whether this is an instruction" in low:
        return "instruction_check"
    return "substantive_or_other"


def run(learner: Path, report_path: Path, checkpoint_path: Path):
    for path in (report_path, checkpoint_path):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite {path}")
    if not learner.is_file():
        raise FileNotFoundError(learner)
    started = time.monotonic()
    agent = WorldAdapter.load(learner)
    preexisting_construction_ids = {
        int(node.value) for node in agent.s.nodes(
            "LearnedPropositionCommitmentConstruction")}
    preexisting_modifier_ids = {
        int(node.value) for node in agent.s.nodes("LearnedPropositionDiscourseModifier")}
    preexisting_correction_ids = {
        int(node.value) for node in agent.s.nodes("PropositionConstructionCorrection")}
    teacher = QwenTeacher()
    teacher.verify_model()
    journal_dir = report_path.parent / f"{report_path.stem}-calls"
    journal_dir.mkdir(parents=True, exist_ok=False)
    teacher.call_journal_path = str(journal_dir / "conversation.jsonl")
    history: list[dict] = []
    rows = []
    for turn in range(1, EXCHANGES + 1):
        try:
            speaker, utterance, call, prompt_messages = _partner_turn(
                teacher, history, turn)
        except Exception as exc:
            rows.append({"exchange": turn, "generation_error":
                         f"{type(exc).__name__}: {str(exc)[:300]}"})
            break
        if call.get("finish_reason") != "stop" or not utterance:
            rows.append({"exchange": turn, "speaker": speaker,
                         "partner_utterance": utterance,
                         "qwen_call": call,
                         "generation_error": "incomplete or empty Qwen turn"})
            break
        reply = agent.converse(utterance, speaker=speaker)
        message = _message(agent, utterance, speaker)
        attrs = agent.s.node(message)["attrs"] if message is not None else {}
        rows.append({
            "exchange": turn,
            "speaker": speaker,
            "partner_utterance": utterance,
            "qwen_call": call,
            "jabberwock_reply": reply,
            "reply_kind": _reply_kind(reply),
            "released_route": attrs.get("communication_route"),
            "reply_source": attrs.get("reply_source") or attrs.get("turn_reply_source"),
            "message_id": int(message.value) if message is not None else None,
        })
        history.extend([
            {"role": "assistant", "content": f"{speaker}: {utterance}"},
            {"role": "user", "content": reply},
        ])
        # Checkpoint each actual exchange so a timeout retains completed work.
        report_path.parent.mkdir(parents=True, exist_ok=True)
        partial = {
            "schema": "qwen_productive_grammar_dialogue.v1",
            "status": "running",
            "completed_exchanges": len(rows),
            "dialogue": rows,
        }
        partial_path = report_path.with_suffix(".partial.json")
        partial_path.write_text(json.dumps(partial, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")

    preexisting_cycle_ids = {
        int(node.value) for node in agent.s.nodes("MemoryCycle")}
    consolidation = _idle(agent, epochs=4)
    new_cycles = [dict(agent.s.node(node)["attrs"])
                  for node in agent.s.nodes("MemoryCycle")
                  if int(node.value) not in preexisting_cycle_ids]
    agent.save(checkpoint_path)
    reloaded = WorldAdapter.load(checkpoint_path)
    parsed = classify_relation_claim(POST_RELOAD_PROBE, agent=reloaded)
    transfer_reply = reloaded.converse(POST_RELOAD_PROBE, speaker="HeldOutEvaluator")
    transfer_message = _message(reloaded, POST_RELOAD_PROBE, "HeldOutEvaluator")
    transfer_attrs = (reloaded.s.node(transfer_message)["attrs"]
                      if transfer_message is not None else {})
    newly_induced_constructions = [
        dict(agent.s.node(node)["attrs"])
        for node in agent.s.nodes("LearnedPropositionCommitmentConstruction")
        if int(node.value) not in preexisting_construction_ids]
    newly_induced_modifiers = [
        dict(agent.s.node(node)["attrs"])
        for node in agent.s.nodes("LearnedPropositionDiscourseModifier")
        if int(node.value) not in preexisting_modifier_ids]
    newly_observed_corrections = [
        dict(agent.s.node(node)["attrs"])
        for node in agent.s.nodes("PropositionConstructionCorrection")
        if int(node.value) not in preexisting_correction_ids]
    file_usage = []
    journal = journal_dir / "conversation.jsonl"
    if journal.exists():
        for line in journal.read_text(encoding="utf-8").splitlines():
            try:
                file_usage.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    calls = [row for row in file_usage if row.get("status") == "received"]
    report = {
        "schema": "qwen_productive_grammar_dialogue.v1",
        "status": ("completed" if sum("jabberwock_reply" in row for row in rows)
                   == EXCHANGES else "incomplete"),
        "started_at": datetime.now(timezone.utc).isoformat(),
        "driver_sha256": digest(Path(__file__).resolve()),
        "post_reload_probe_sha256": hashlib.sha256(
            POST_RELOAD_PROBE.encode()).hexdigest(),
        "source_learner": str(learner.relative_to(ROOT)),
        "source_learner_sha256": digest(learner),
        "dialogue_checkpoint": str(checkpoint_path.relative_to(ROOT)),
        "dialogue_checkpoint_sha256": digest(checkpoint_path),
        "generation_budget": EXCHANGES,
        "completed_exchanges": sum("jabberwock_reply" in row for row in rows),
        "actual_generations": len(calls),
        "dialogue": rows,
        "dialogue_learning_delta": {
            "new_construction_count": len(newly_induced_constructions),
            "new_constructions": newly_induced_constructions,
            "new_modifier_count": len(newly_induced_modifiers),
            "new_modifiers": newly_induced_modifiers,
            "new_correction_count": len(newly_observed_corrections),
            "new_corrections": newly_observed_corrections,
            "attributed_conversation_event_count": sum(
                agent.s.node(node)["attrs"].get("state_kind")
                == "attributed_conversation_utterance"
                for node in agent.s.nodes("EpisodicEvent")),
            "consolidation_cycles": len(new_cycles),
            "consolidated_replays": sum(
                row.get("status") == "completed" for row in new_cycles),
            "consolidation_receipts": new_cycles,
        },
        "reply_kind_counts": {
            kind: sum(row.get("reply_kind") == kind for row in rows)
            for kind in sorted({row.get("reply_kind") for row in rows
                                if row.get("reply_kind")})
        },
        "qwen_cost": {
            "prompt_tokens": sum(int(row.get("prompt_tokens") or 0) for call in calls
                                  for row in [call]),
            "completion_tokens": sum(int(row.get("completion_tokens") or 0)
                                      for call in calls for row in [call]),
            "inference_seconds": round(sum(float(row.get("elapsed_seconds") or 0)
                                            for row in calls), 3),
            "attempts": len([row for row in file_usage
                             if row.get("status") == "dispatched"]),
            "failed": len([row for row in file_usage
                           if row.get("status") in {"transport_error", "budget_exhausted"}]),
        },
        "qwen_free_post_reload_transfer": {
            "input": POST_RELOAD_PROBE,
            "parser_stance": parsed.get("stance"),
            "parser_frames": parsed.get("commitment_frames"),
            "released_reply": transfer_reply,
            "released_route": transfer_attrs.get("communication_route"),
            "heldout_pass": (
                parsed.get("stance") == "reported_speech"
                and "Sel believes" in transfer_reply
                and "Orin's earlier doubt" in transfer_reply
                and "has ceased" in transfer_reply
            ),
            "qwen_calls": 0,
        },
        "wall_seconds": round(time.monotonic() - started, 3),
        "manual_dialogue_rubric": {
            "initial_interpretation": "review transcript: first unfamiliar nested claim and released reply",
            "specific_clarification": "review any question for explicit unresolved role/reference",
            "next_turn_recovery": "review whether the next partner turn answers Jabberwock's question and whether it resumes the topic",
            "final_answer": "review turn 10 for a direct answer to the end-of-dialogue question",
        },
        "journal": str(journal.relative_to(ROOT)),
    }
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    report_path.with_suffix(".partial.json").unlink(missing_ok=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--learner", type=Path, default=DEFAULT_LEARNER)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    args = parser.parse_args()
    report = run(args.learner, args.report, args.checkpoint)
    print(json.dumps({"report": str(args.report), "status": report["status"],
                      "actual_generations": report["actual_generations"],
                      "post_reload_transfer": report["qwen_free_post_reload_transfer"]},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
