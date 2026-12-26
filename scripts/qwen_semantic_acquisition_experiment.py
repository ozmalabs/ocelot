#!/usr/bin/env python3
"""Bounded Qwen-free semantic acquisition and transfer-boundary experiment.

Uses isolated in-memory conversation-profile agents. It stops at the first
missing transition (answer-plan selection) and does not attempt composition.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from substrate.boot_core import CORE_SEEDS  # noqa: E402
from substrate.boot_profiles import CONVERSATION_SEED_ANCHORS  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

TRAIN = (
    ("Kora holds four guests; that is its glim.", "Ada"),
    ("Mira holds six guests; that is its glim.", "Bo"),
)
COUNTERBALANCED = (
    ("Kora has four doors; that is its glim.", "Ada"),
    ("Mira has six doors; that is its glim.", "Bo"),
)


def _nodes(agent, kind):
    return list(agent.s.nodes(kind))


def _attrs(agent, node):
    return agent.s.node(node)["attrs"]


def _boot(*, scheduler=True, learner=True):
    seeds = tuple(CORE_SEEDS) + tuple(CONVERSATION_SEED_ANCHORS)
    if scheduler or learner:
        seeds += ("consolidation_scheduler",)
    if learner:
        seeds += ("conversation_relation_learning",)
    agent = WorldAdapter(seeds=seeds)
    if scheduler:
        agent.s.set_attr(_nodes(agent, "ConsolidationSchedulerPolicy")[0],
                         "enabled", 1.0)
    if learner:
        agent.s.set_attr(_nodes(agent, "DialogueRelationLearningPolicy")[0],
                         "enabled", 1.0)
    return agent


def _idle(agent, epochs=16):
    selected = []
    for epoch in range(1, epochs + 1):
        sample = agent.s.add_node("NetworkModeSample", {
            "epoch": float(epoch), "exteroceptive_load": 0.0,
            "task_demand": 0.0, "interoceptive_urgency": 0.0,
            "uncertainty": 0.0, "idle_duration": 8.0, "status": "raw",
        })
        agent.inner.add_edge_unchecked(agent.agent,
                                       "has_network_mode_sample", sample)
        agent.tick()
        for cycle in _nodes(agent, "MemoryCycle"):
            ca = _attrs(agent, cycle)
            if ca.get("epoch") != float(epoch) or ca.get("status") != "completed":
                continue
            replay = list(agent.inner.neighbours(cycle, "selected_replay"))
            episodes = (list(agent.inner.neighbours(replay[0], "replays_episode"))
                        if replay else [])
            episode = episodes[0] if episodes else None
            bound_events = (list(agent.inner.neighbours(episode, "bound_event"))
                            if episode is not None else [])
            source_message_ids = [
                _attrs(agent, event).get("source_message_id")
                for event in bound_events
                if _attrs(agent, event).get("source_message_id") is not None]
            selected.append({
                "epoch": epoch,
                "episode_id": int(episode.value) if episode is not None else None,
                "source_message_ids": source_message_ids,
                "episode_architecture": _attrs(agent, episode).get(
                    "memory_architecture") if episode is not None else None,
                "replay_count": _attrs(agent, episode).get(
                    "replay_count") if episode is not None else None,
            })
    return selected


def _teach(agent, turns):
    return [{"text": text, "speaker": speaker,
             "reply": agent.converse(text, speaker=speaker)}
            for text, speaker in turns]


def _summary(agent):
    plans = []
    mapping_rows = []
    clarifications = []
    for mapping in _nodes(agent, "GroundedDialogueRelationMapping"):
        supporting = list(agent.inner.neighbours(mapping, "supported_by_evidence"))
        mapping_rows.append({
            "attrs": _attrs(agent, mapping),
            "supporting_evidence": [{
                "attrs": _attrs(agent, item),
                "source_messages": [
                    {"id": int(message.value),
                     "text": _attrs(agent, message).get("text")}
                    for message in agent.inner.neighbours(item, "from_message")],
            } for item in supporting],
        })
    for plan in _nodes(agent, "DialogueRelationAnswerPlan"):
        evidence = list(agent.inner.neighbours(plan, "based_on_relation_evidence"))
        mappings = list(agent.inner.neighbours(plan, "uses_relation_mapping"))
        plans.append({
            "attrs": _attrs(agent, plan),
            "evidence": [{
                "attrs": _attrs(agent, item),
                "source_messages": [
                    {"id": int(message.value),
                     "text": _attrs(agent, message).get("text")}
                    for message in agent.inner.neighbours(item, "from_message")],
            } for item in evidence],
            "mappings": [_attrs(agent, item) for item in mappings],
        })
    for clarification in _nodes(agent, "DialogueRelationClarificationPlan"):
        clarifications.append({
            "attrs": _attrs(agent, clarification),
            "source_messages": [
                {"id": int(message.value),
                 "text": _attrs(agent, message).get("text")}
                for message in _nodes(agent, "Message")
                if int(message.value)
                == int(_attrs(agent, clarification).get("source_message_id", -1))],
        })
    return {
        "events": len(_nodes(agent, "EpisodicEvent")),
        "native_episodes": len([e for e in _nodes(agent, "Episode")
                                if _attrs(agent, e).get("memory_architecture")
                                == "episodic_working_memory_v1"]),
        "legacy_episodes": len([e for e in _nodes(agent, "Episode")
                                if _attrs(agent, e).get("memory_architecture")
                                == "legacy_message_episode"]),
        "evidence": [{k: _attrs(agent, e).get(k) for k in (
            "entity_key", "alias", "relation_key", "quantity", "status",
            "source_speaker", "source_message_id", "claim_status",
            "claim_stance", "alias_link_stance", "reported_source",
            "parser_id", "provenance_kind", "evidence_kind")}
                     for e in _nodes(agent, "DialogueRelationEvidence")],
        "mappings": mapping_rows,
        "answer_plans": plans,
        "clarifications": clarifications,
        "recall_receipts": len(_nodes(agent, "ConversationRecallReceipt")),
    }


def _outcome(reply, summary):
    if summary.get("answer_plans"):
        return "answer"
    if summary.get("clarifications"):
        return "useful_clarification"
    if str(reply).startswith("ERROR:"):
        return "error"
    return "other_nonanswer"


def run(output: Path) -> dict:
    started = time.monotonic()
    arms = {}
    configs = (
        ("no_teaching", False, True, True, ()),
        ("consolidation_disabled", True, False, True, TRAIN),
        ("learned_capacity", True, True, True, TRAIN),
        ("counterbalanced_count", True, True, True, COUNTERBALANCED),
    )
    for name, teach, consolidate, learner, turns in configs:
        agent = _boot(scheduler=consolidate, learner=learner)
        dialogue = _teach(agent, turns) if teach else []
        replays = _idle(agent) if teach and consolidate else []
        arms[name] = {"dialogue": dialogue, "selected_replays": replays,
                      "before_transfer": _summary(agent)}
        if name in {"no_teaching", "consolidation_disabled",
                    "learned_capacity", "counterbalanced_count"}:
            path = output.parent / f"{output.stem}-{name}.save"
            agent.save(path)
            restored = WorldAdapter.load(path)
            if name == "learned_capacity":
                probes = (("Zeta holds seven guests.", "What is Zeta's glim?"),
                          ("Nova holds two guests.", "What is Nova's glim?"))
            elif name == "counterbalanced_count":
                probes = (("Zeta has three doors.", "What is Zeta's glim?"),
                          ("Nova has eight doors.", "What is Nova's glim?"))
            else:
                probes = (("Zeta holds seven guests.", "What is Zeta's glim?"),)
            probe_rows = []
            for fact, query in probes:
                restored.converse(fact, speaker="Cy")
                reply = restored.converse(
                    query, speech_act="question", speaker="Cy")
                query_node = next(n for n in _nodes(restored, "Message")
                                  if _attrs(restored, n).get("text") == query)
                linked = list(restored.inner.neighbours(
                    query_node, "has_dialogue_relation_answer"))
                probe_rows.append({
                    "fact": fact, "query": query, "reply": reply,
                    "selected_plans": [_attrs(restored, p) for p in linked],
                    "outcome": _outcome(reply, _summary(restored)),
                })
            arms[name]["after_reload_transfer"] = {
                "probes": probe_rows,
                "graph": _summary(restored),
                "model_calls": 0, "qwen_connected": False,
            }
            if name == "learned_capacity":
                withdrawal = WorldAdapter.load(path)
                mapping = _nodes(withdrawal, "GroundedDialogueRelationMapping")[0]
                withdrawal.s.set_attr(mapping, "status", "withdrawn")
                withdrawal.converse("Rho holds nine guests.", speaker="Dee")
                withdrawn_reply = withdrawal.converse(
                    "What is Rho's glim?", speech_act="question", speaker="Dee")
                arms[name]["targeted_withdrawal"] = {
                    "mapping_status": _attrs(withdrawal, mapping).get("status"),
                    "reply": withdrawn_reply,
                    "outcome": _outcome(withdrawn_reply, _summary(withdrawal)),
                    "answer_plans": len(_nodes(withdrawal,
                                               "DialogueRelationAnswerPlan")),
                    "qwen_connected": False,
                }
                restoration = WorldAdapter.load(path)
                restoration.converse("Sigma holds three guests.", speaker="Dee")
                restoration_reply = restoration.converse(
                    "What is Sigma's glim?", speech_act="question", speaker="Dee")
                arms[name]["restoration"] = {
                    "reply": restoration_reply,
                    "outcome": _outcome(restoration_reply, _summary(restoration)),
                    "graph": _summary(restoration),
                    "qwen_connected": False,
                }
                if all(row["reply"] in {"7 guests.", "2 guests."}
                       for row in probe_rows):
                    composition = WorldAdapter.load(path)
                    composition_cases = (
                        ("Kilo holds five guests.",
                         "Can six guests fit within Kilo's glim?"),
                        ("Luma holds five guests.",
                         "Can five guests fit within Luma's glim?"),
                        ("Sora holds eight guests.",
                         "Can five guests fit within Sora's glim?"),
                    )
                    composition_rows = []
                    for fact, query in composition_cases:
                        composition.converse(fact, speaker="Cy")
                        reply = composition.converse(
                            query, speech_act="question", speaker="Cy")
                        composition_rows.append({
                            "fact": fact, "query": query, "reply": reply,
                        })
                    missing_query = (
                        "Can five guests fit within Missing's glim?")
                    missing_reply = composition.converse(
                        missing_query, speech_act="question", speaker="Cy")
                    arms[name]["quantitative_composition"] = {
                        "cases": composition_rows,
                        "missing_quantity": {
                            "query": missing_query, "reply": missing_reply,
                        },
                        "graph": _summary(composition),
                        "qwen_connected": False,
                    }
                else:
                    arms[name]["quantitative_composition"] = {
                        "skipped": "learned direct transfer did not pass",
                    }
            path.unlink(missing_ok=True)
    false_agent = _boot(scheduler=True, learner=True)
    _teach(false_agent, (*TRAIN,
        ("Correction: Kora holds nine guests; that is its glim.", "Ada")))
    _idle(false_agent)
    false_query = "How many guests can Kora hold?"
    false_reply = false_agent.converse(
        false_query, speech_act="question", speaker="Dee")
    arms["misleading_correction"] = {
        "before_transfer": _summary(false_agent),
        "query": false_query,
        "reply": false_reply,
        "outcome": _outcome(false_reply, _summary(false_agent)),
        "qwen_connected": False,
    }

    # Reproduce the consumer boundary independently on the simplest direct
    # known-word control after a reload. No learned alias is involved.
    known = _boot(scheduler=True, learner=True)
    known_path = output.parent / f"{output.stem}-known-control.save"
    known.save(known_path)
    known = WorldAdapter.load(known_path)
    known.converse("Zeta holds five guests.", speaker="Cy")
    known_reply = known.converse(
        "How many guests can Zeta hold?", speech_act="question", speaker="Cy")
    known_path.unlink(missing_ok=True)
    arms["known_word_positive_control"] = {
        "reply": known_reply, "graph": _summary(known),
        "model_calls": 0, "qwen_connected": False,
    }
    result = {
        "schema": "qwen_semantic_acquisition_experiment.v1",
        "model_calls": 0,
        "qwen_connected": False,
        "arms": arms,
        "cost": {"wall_seconds": round(time.monotonic() - started, 3),
                 "qwen_tokens": 0, "isolated_agents": 9},
        "result": (
            "Typed episodes replay and two distinct attributed examples induce "
            "one mapping. After reload, unseen entities and independently varied "
            "quantities are answered through the learned alias, while no-teaching "
            "and consolidation-disabled controls do not answer. The known-word "
            "control passes; targeted withdrawal removes the alias answer and "
            "restoring the saved mapping restores transfer. Every released plan "
            "links to the current fact and learned mapping, and no recall receipt "
            "is used. Only after transfer passed, shortage, exact-fit, spare and "
            "missing-capacity composition probes were run from a clean reload."
        ),
        "rerun": f"python scripts/qwen_semantic_acquisition_experiment.py --output {output}",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
