#!/usr/bin/env python3
"""Run two bounded Qwen-partner dialogues on an isolated trained learner.

The report contains actual turns, graph deltas, Qwen call receipts and a
checkpoint. It never connects to production services.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.persistent_conversation import begin_session
from domains.qwen_teacher import MODEL, QwenTeacher, call_diagnostics, call_usage
from scripts.qwen_productive_grammar_experiment import _acquire_new, _acquire_prior
from scripts.qwen_semantic_acquisition_experiment import _boot, _idle


EPISODES = (
    {
        "id": "mural_restoration",
        "scene": "Two volunteers are planning repairs to a small public mural.",
        "beats": [
            "Mention that a third volunteer believes the mural was moved after a storm; attribute who told you.",
            "Continue naturally and include an ambiguous pronoun about one volunteer.",
            "Answer the partner's last reply, clarify who the pronoun referred to, and explain the reason.",
            "State your own view about whether the mural was moved on Monday.",
            "Introduce a second volunteer who disagrees about the day and give a reason.",
            "Correct your own earlier day claim explicitly, without changing the second volunteer's view.",
            "Briefly switch to an unrelated practical detail about brushes or paint.",
            "Return to the unresolved mural question and decide what should be checked before work begins.",
        ],
    },
    {
        "id": "station_accessibility",
        "scene": "Two neighbors are planning an accessible trip to a regional station.",
        "beats": [
            "Mention a report about whether the lift works, naming who told you and who doubts it.",
            "Continue with a pronoun that could refer to either person, without clarifying yet.",
            "Answer the partner's response and clarify the pronoun if asked.",
            "State your own view about whether the lift is working now.",
            "Introduce another person's conflicting view and their reason.",
            "Correct one of your own earlier details, preserving the source of the correction.",
            "Switch briefly to an unrelated travel detail such as the bus connection.",
            "Return to the lift and decide what evidence is needed before choosing the route.",
        ],
    },
)


def run(report_path: Path, checkpoint_path: Path, journal_path: Path):
    for path in (report_path, checkpoint_path, journal_path):
        if path.exists():
            raise FileExistsError(path)
    agent = _boot(scheduler=True, learner=True)
    _acquire_prior(agent)
    acquisition = _acquire_new(agent)
    teacher = QwenTeacher()
    teacher.verify_model()
    teacher.call_journal_path = str(journal_path)
    report = {
        "schema": "qwen_persistent_conversation_pilot.v1",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "limits": {"episodes": 2, "turns_per_episode": 8, "max_generation_calls": 16},
        "acquisition_before_dialogue": acquisition,
        "episodes": [],
    }
    started = time.monotonic()
    for episode in EPISODES:
        begin_session(agent, episode["id"])
        history, turns = [], []
        for index, beat in enumerate(episode["beats"], 1):
            prompt = (f"Conversation context: {episode['scene']}\n"
                      f"This is exchange {index} of 8. {beat}\n"
                      "Speak naturally in one or two sentences, at most 45 words. "
                      "Respond to the partner's actual last reply where relevant. "
                      "Do not mention an experiment or hidden evaluation.")
            messages = [{"role": "system", "content": (
                "You are one neighbor having a practical conversation. Use only the "
                "situation and dialogue history. Keep claims attributed to their speakers.")},
                *history, {"role": "user", "content": prompt}]
            request_start = time.monotonic()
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
            reply = agent.converse(utterance, speaker=f"Qwen-{episode['id']}")
            inbound = [m for m in agent.s.nodes("Message")
                       if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                       and agent.s.node(m)["attrs"].get("text") == utterance]
            message = max(inbound, key=lambda m: int(m.value)) if inbound else None
            attrs = agent.s.node(message)["attrs"] if message is not None else {}
            turns.append({
                "turn": index,
                "qwen_utterance": utterance,
                "jabberwock_reply": reply,
                "reply_route": attrs.get("communication_route"),
                "reply_source": attrs.get("reply_source") or attrs.get("turn_reply_source"),
                "message_id": int(message.value) if message is not None else None,
                "retained_proposition_count": attrs.get("persistent_proposition_count", 0),
                "capture_error": attrs.get("persistent_conversation_capture_error"),
                "call": {"usage": call_usage(response),
                         "diagnostics": call_diagnostics(response),
                         "elapsed_seconds": round(time.monotonic() - request_start, 3)},
            })
            history.extend([
                {"role": "user", "content": utterance},
                {"role": "assistant", "content": reply or ""},
            ])
            report_path.parent.mkdir(parents=True, exist_ok=True)
            partial = dict(report)
            partial.update({"status": "running", "episodes": report["episodes"] + [
                {"id": episode["id"], "turns": turns}]})
            report_path.with_suffix(".partial.json").write_text(
                json.dumps(partial, ensure_ascii=False, indent=2) + "\n")
        report["episodes"].append({"id": episode["id"], "turns": turns})
    consolidation = _idle(agent, epochs=4)
    report.update({
        "status": "completed",
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "qwen_generation_calls": sum(len(ep["turns"]) for ep in report["episodes"]),
        "consolidation_cycles": len(consolidation),
        "retained_propositions": [dict(agent.s.node(p)["attrs"])
                                  for p in agent.s.nodes("Proposition")
                                  if agent.s.node(p)["attrs"].get("session_id")
                                  in {ep["id"] for ep in EPISODES}],
    })
    agent.save(checkpoint_path)
    report["checkpoint"] = str(checkpoint_path)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    import argparse
    import hashlib
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--replay-partial", type=Path)
    args = parser.parse_args()
    if args.replay_partial:
        if args.report.exists() or args.checkpoint.exists():
            raise FileExistsError("refusing to overwrite final pilot artifacts")
        partial = json.loads(args.replay_partial.read_text())
        agent = _boot(scheduler=True, learner=True)
        _acquire_prior(agent)
        acquisition = _acquire_new(agent)
        replayed, reply_rows = 0, []
        for episode in partial.get("episodes", []):
            begin_session(agent, episode["id"])
            for turn in episode.get("turns", []):
                utterance = turn.get("qwen_utterance")
                if not utterance:
                    continue
                reply = agent.converse(utterance, speaker=f"Qwen-{episode['id']}")
                replayed += 1
                reply_rows.append({"episode": episode["id"], "turn": turn["turn"],
                                   "reply_on_replay": reply,
                                   "matches_partial_reply": reply == turn.get("jabberwock_reply")})
        cycles = _idle(agent, epochs=4)
        # Save/reload with Ocelot's local substrate_rs package first on
        # PYTHONPATH so graph, grammar and the complete executable rule store
        # all use the same checked-out engine implementation.
        agent.save(args.checkpoint)
        from substrate.world_adapter import WorldAdapter
        resumed = WorldAdapter.load(args.checkpoint)
        reload_checks = []
        for episode_id, query in (
                ("mural_restoration", "Who reported that the mural moved?"),
                ("station_accessibility", "Who doubts the station lift is working?")):
            begin_session(resumed, episode_id)
            answer = resumed.converse(query, speaker="Evaluator")
            msg = max((m for m in resumed.s.nodes("Message")
                       if resumed.s.node(m)["attrs"].get("text") == query
                       and resumed.s.node(m)["attrs"].get("from") == "interlocutor"),
                      key=lambda m: int(m.value), default=None)
            attrs = resumed.s.node(msg)["attrs"] if msg is not None else {}
            reload_checks.append({"episode": episode_id, "query": query,
                                  "released_answer": answer,
                                  "route": attrs.get("communication_route"),
                                  "reply_source": attrs.get("reply_source")
                                  or attrs.get("turn_reply_source")})
        journal_events = [json.loads(line) for line in args.journal.read_text().splitlines()]
        received = [row for row in journal_events if row.get("status") == "received"]
        report = {
            "schema": "qwen_persistent_conversation_pilot.v1",
            "status": "partial_budget_limited",
            "source_partial": str(args.replay_partial),
            "source_partial_sha256": hashlib.sha256(args.replay_partial.read_bytes()).hexdigest(),
            "requested_generation_budget": 16,
            "successful_generation_calls": len(received),
            "rejected_over_budget_attempts": sum(
                row.get("status") == "budget_exhausted" for row in journal_events),
            "usage": {"prompt_tokens": sum(row.get("prompt_tokens", 0) for row in received),
                      "completion_tokens": sum(row.get("completion_tokens", 0) for row in received),
                      "inference_seconds": round(sum(row.get("elapsed_seconds", 0) for row in received), 3)},
            "dialogue_turns": partial.get("episodes"),
            "replayed_turns": replayed,
            "reply_replay_matches": sum(row["matches_partial_reply"] for row in reply_rows),
            "replay_replies": reply_rows,
            "acquisition_before_dialogue": acquisition,
            "consolidation_cycles": len(cycles),
            "retained_propositions": [dict(agent.s.node(p)["attrs"])
                                      for p in agent.s.nodes("Proposition")
                                      if agent.s.node(p)["attrs"].get("session_id")
                                      in {ep["id"] for ep in partial.get("episodes", [])}],
            "reload_graph_only_answers": reload_checks,
            "saved_rule_count": len(json.loads(args.checkpoint.read_text()).get("rules", [])),
            "reload_limitation": "Full rule-store reload used Ocelot's own native package via PYTHONPATH; the report separately records whether the sparse natural dialogue produced answerable propositions.",
            "checkpoint": str(args.checkpoint),
            "reload_copy": None,
        }
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(report, ensure_ascii=False))
    else:
        print(json.dumps(run(args.report, args.checkpoint, args.journal), ensure_ascii=False))
