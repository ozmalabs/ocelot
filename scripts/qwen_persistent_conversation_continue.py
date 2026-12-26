#!/usr/bin/env python3
"""Continue the six remaining bounded Qwen turns for the station episode."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session
from domains.qwen_teacher import MODEL, QwenTeacher, call_diagnostics, call_usage
from scripts.qwen_persistent_conversation_pilot import EPISODES
from scripts.qwen_semantic_acquisition_experiment import _idle
from substrate.world_adapter import WorldAdapter


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(partial_path: Path, checkpoint_in: Path, report_path: Path,
        checkpoint_out: Path, journal_path: Path) -> dict:
    for path in (report_path, checkpoint_out, journal_path):
        if path.exists():
            raise FileExistsError(path)
    partial = json.loads(partial_path.read_text())
    source_episode = next(row for row in partial["episodes"]
                          if row["id"] == "station_accessibility")
    agent = WorldAdapter.load(checkpoint_in)
    begin_session(agent, "station_accessibility")
    history = []
    for turn in source_episode["turns"]:
        if not turn.get("qwen_utterance"):
            continue
        history.extend([
            {"role": "user", "content": turn["qwen_utterance"]},
            {"role": "assistant", "content": turn.get("jabberwock_reply") or ""},
        ])
    episode = next(row for row in EPISODES if row["id"] == "station_accessibility")
    teacher = QwenTeacher()
    teacher.verify_model()
    teacher.call_journal_path = str(journal_path)
    before_constructions = {int(n.value) for n in agent.s.nodes(
        "LearnedPropositionCommitmentConstruction")}
    turns = []
    started = time.monotonic()
    for index in range(3, 9):
        prompt = (f"Conversation context: {episode['scene']}\n"
                  f"This is exchange {index} of 8. {episode['beats'][index - 1]}\n"
                  "Speak naturally in one or two sentences, at most 45 words. "
                  "Respond to the partner's actual last reply where relevant. "
                  "Do not mention an experiment or hidden evaluation.")
        messages = [{"role": "system", "content": (
            "You are one neighbor having a practical conversation. Use only the "
            "situation and dialogue history. Keep claims attributed to their speakers.")},
            *history, {"role": "user", "content": prompt}]
        call_start = time.monotonic()
        response = teacher._complete({
            "model": MODEL, "messages": messages, "temperature": 0.5,
            "max_tokens": 220, "reasoning_effort": "off",
        })
        choices = response.get("choices") or []
        if not choices or choices[0].get("finish_reason") != "stop":
            turns.append({"turn": index, "error": "missing choice or incomplete generation"})
            break
        utterance = str((choices[0].get("message") or {}).get("content") or "").strip()
        if not utterance:
            turns.append({"turn": index, "error": "empty partner utterance"})
            break
        reply = agent.converse(utterance, speaker="Qwen-station_accessibility")
        message = max((m for m in agent.s.nodes("Message")
                       if agent.s.node(m)["attrs"].get("text") == utterance
                       and agent.s.node(m)["attrs"].get("from") == "interlocutor"),
                      key=lambda m: int(m.value), default=None)
        attrs = agent.s.node(message)["attrs"] if message is not None else {}
        turns.append({
            "turn": index, "qwen_utterance": utterance,
            "jabberwock_reply": reply, "message_id": int(message.value)
            if message is not None else None,
            "reply_route": attrs.get("communication_route"),
            "reply_source": attrs.get("reply_source") or attrs.get("turn_reply_source"),
            "retained_proposition_count": attrs.get("persistent_proposition_count", 0),
            "capture_error": attrs.get("persistent_conversation_capture_error"),
            "call": {"usage": call_usage(response),
                     "diagnostics": call_diagnostics(response),
                     "elapsed_seconds": round(time.monotonic() - call_start, 3)},
        })
        history.extend([{"role": "user", "content": utterance},
                        {"role": "assistant", "content": reply or ""}])
        agent.save(checkpoint_out)
    consolidation = _idle(agent, epochs=4)
    agent.save(checkpoint_out)
    new_constructions = [dict(agent.s.node(n)["attrs"])
                         for n in agent.s.nodes("LearnedPropositionCommitmentConstruction")
                         if int(n.value) not in before_constructions]
    journal = [json.loads(line) for line in journal_path.read_text().splitlines()]
    received = [row for row in journal if row.get("status") == "received"]
    report = {
        "schema": "qwen_persistent_conversation_continuation.v1",
        "status": "completed" if len(turns) == 6 else "partial",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "input_partial": str(partial_path), "input_partial_sha256": sha(partial_path),
        "input_checkpoint": str(checkpoint_in), "input_checkpoint_sha256": sha(checkpoint_in),
        "episode": "station_accessibility",
        "completed_turns_in_episode": 2 + len(turns),
        "turns": turns,
        "qwen_generation_calls": len(received),
        "usage": {"prompt_tokens": sum(row.get("prompt_tokens", 0) for row in received),
                  "completion_tokens": sum(row.get("completion_tokens", 0) for row in received),
                  "inference_seconds": round(sum(row.get("elapsed_seconds", 0)
                                                  for row in received), 3)},
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "consolidation_cycles": len(consolidation),
        "new_commitment_constructions": new_constructions,
        "persistent_propositions_in_episode": [dict(agent.s.node(p)["attrs"])
            for p in agent.s.nodes("Proposition")
            if agent.s.node(p)["attrs"].get("session_id") == "station_accessibility"],
        "checkpoint": str(checkpoint_out),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--partial", type=Path, required=True)
    parser.add_argument("--checkpoint-in", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.partial, args.checkpoint_in, args.report,
                         args.checkpoint_out, args.journal), ensure_ascii=False))
