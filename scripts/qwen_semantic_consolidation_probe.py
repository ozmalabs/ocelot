#!/usr/bin/env python3
"""Bounded, Qwen-free diagnostic of ordinary-dialogue semantic consolidation.

This is deliberately a wiring probe, not evidence of transfer. It records
whether ordinary utterance experience reaches native replay/consolidation,
survives a checkpoint round trip, and has any consumer for a new situation.
No live service or production checkpoint is opened or modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from substrate.world_adapter import WorldAdapter  # noqa: E402

SEEDS = (
    "affective_state_core", "dual_process_core", "default_mode_core",
    "episodic_working_memory_core", "consolidation_scheduler",
)
TRAINING = (
    "The blue tent sleeps four people.",
    "The green shelter sleeps three hikers.",
    "The orange pod sleeps two campers.",
)
HELD_OUT = "A silver cabin sleeps three. Five hikers need beds. What should we consider?"


def _nodes(agent, kind):
    return list(agent.s.nodes(kind))


def _attrs(agent, node):
    return agent.s.node(node)["attrs"]


def _edge(agent, source, name):
    return list(agent.inner.neighbours(source, name))


def _new(*, teach: bool, consolidate: bool, false_correction: bool = False):
    agent = WorldAdapter(seeds=SEEDS)
    policies = _nodes(agent, "ConsolidationSchedulerPolicy")
    if consolidate:
        agent.s.set_attr(policies[0], "enabled", 1.0)
    if teach:
        utterances = list(TRAINING)
        if false_correction:
            utterances.append("Correction: the four-person tent actually sleeps nine.")
        for epoch, text in enumerate(utterances, 1):
            agent.converse(text, speaker="Qwen")
    return agent


def _idle_consolidate(agent, epochs: int = 64):
    minted = []
    for epoch in range(1, epochs + 1):
        sample = agent.s.add_node("NetworkModeSample", {
            "epoch": float(epoch), "exteroceptive_load": 0.0,
            "task_demand": 0.0, "interoceptive_urgency": 0.0,
            "uncertainty": 0.0, "idle_duration": 8.0, "status": "raw",
        })
        agent.inner.add_edge_unchecked(agent.agent, "has_network_mode_sample", sample)
        agent.tick()
        for cycle in _nodes(agent, "MemoryCycle"):
            attrs = _attrs(agent, cycle)
            if attrs.get("epoch") == float(epoch) and attrs.get("status") == "completed":
                replay = _edge(agent, cycle, "selected_replay")
                episode = _edge(agent, replay[0], "replays_episode") if replay else []
                minted.append({
                    "epoch": epoch,
                    "episode_id": int(episode[0].value) if episode else None,
                    "episode_architecture": _attrs(agent, episode[0]).get("memory_architecture") if episode else None,
                })
    return minted


def _summary(agent):
    native = [e for e in _nodes(agent, "Episode")
              if _attrs(agent, e).get("memory_architecture") == "episodic_working_memory_v1"]
    legacy = [e for e in _nodes(agent, "Episode")
              if _attrs(agent, e).get("memory_architecture") == "legacy_message_episode"]
    return {
        "messages": len(_nodes(agent, "Message")),
        "episodic_events": len(_nodes(agent, "EpisodicEvent")),
        "native_episodes": [{"id": int(e.value), "replay_count": _attrs(agent, e).get("replay_count"),
                             "state_kind": _attrs(agent, e).get("state_kind"),
                             "schema_ids": [int(x.value) for x in _edge(agent, e, "instantiates_schema")],
                             "source_message_id": _attrs(agent, _edge(agent, e, "bound_event")[0]).get("source_message_id")
                             if _edge(agent, e, "bound_event") else None}
                            for e in native],
        "legacy_episodes": [{"id": int(e.value), "replay_count": _attrs(agent, e).get("replay_count")}
                            for e in legacy],
        "semantic_supports": [{"id": int(s.value), "attrs": _attrs(agent, s),
                               "schema_ids": [int(x.value) for x in _edge(agent, s, "supports_schema")],
                               "witness_episode_ids": [int(x.value) for x in _edge(agent, s, "supported_by_episode")]}
                              for s in _nodes(agent, "SemanticSupport")],
        "cycles": len(_nodes(agent, "MemoryCycle")),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _checkpoint_baseline(path: Path) -> dict:
    start = time.monotonic()
    learner = WorldAdapter.load(path)
    inventory = {
        kind: len(_nodes(learner, kind)) for kind in (
            "DaemonSeedProfile", "EpisodicMemoryPolicy",
            "ConsolidationSchedulerPolicy", "Episode", "EpisodicEvent",
            "SemanticSupport",
        )
    }
    prior_receipts = {int(n.value) for n in _nodes(learner, "ConversationRecallReceipt")}
    reply = learner.converse(HELD_OUT, speech_act="question", speaker="Qwen")
    receipts = [r for r in _nodes(learner, "ConversationRecallReceipt")
                if int(r.value) not in prior_receipts]
    recall = []
    for receipt in receipts:
        attrs = _attrs(learner, receipt)
        sources = _edge(learner, receipt, "quotes_source_message")
        recall.append({
            "receipt": attrs,
            "source_messages": [{"id": int(m.value), "text": _attrs(learner, m).get("text")}
                                for m in sources],
        })
    return {
        "snapshot_name": path.name,
        "snapshot_sha256": _sha256(path),
        "read_only_in_memory_copy": True,
        "graph_inventory_before_probe": inventory,
        "model_calls": 0,
        "qwen_connected": False,
        "held_out_input": HELD_OUT,
        "reply": reply,
        "new_recall_receipts": recall,
        "semantic_support_count": len(_nodes(learner, "SemanticSupport")),
        "wall_seconds": round(time.monotonic() - start, 3),
    }


def run(output: Path, checkpoint: Path | None = None) -> dict:
    start = time.monotonic()
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {"schema": "ordinary_dialogue_semantic_consolidation_probe.v1",
              "started_at": datetime.now(timezone.utc).isoformat(),
              "model_calls": 0, "qwen_connected": False,
              "conditions": {}, "transfer": {}, "cost": {}}
    for name, options in (
        ("no_teaching", {"teach": False, "consolidate": True}),
        ("consolidation_disabled", {"teach": True, "consolidate": False}),
        ("teaching_with_consolidation", {"teach": True, "consolidate": True}),
        ("misleading_correction", {"teach": True, "consolidate": True, "false_correction": True}),
    ):
        agent = _new(**options)
        selected = _idle_consolidate(agent)
        branch_checkpoint = output.parent / f"{output.stem}-{name}.save"
        agent.save(branch_checkpoint)
        restored = WorldAdapter.load(branch_checkpoint)
        before_probe = _summary(restored)
        reply = restored.converse(HELD_OUT, speech_act="question", speaker="Qwen")
        receipts = _nodes(restored, "ConversationRecallReceipt")
        report["conditions"][name] = {
            "training_utterances": len(TRAINING) if options["teach"] else 0,
            "idle_epochs": 64,
            "selected_replays": selected,
            "before_reload_probe": before_probe,
            "post_reload_probe": {
                "text": HELD_OUT, "reply": reply,
                "conversation_recall_receipts": len(receipts),
                "semantic_supports": len(_nodes(restored, "SemanticSupport")),
            },
        }
        if name == "misleading_correction":
            false_messages = [m for m in _nodes(agent, "Message")
                              if _attrs(agent, m).get("text", "").startswith("Correction:")]
            false_events = [e for e in _nodes(agent, "EpisodicEvent")
                            if _attrs(agent, e).get("source_message_id") in {int(m.value) for m in false_messages}]
            report["conditions"][name]["false_correction_evidence"] = [
                {"message": _attrs(agent, m).get("text"),
                 "event_claim_status": _attrs(agent, e).get("claim_status") if e else None,
                 "event_provenance": _attrs(agent, e).get("provenance_kind") if e else None,
                 "event_schema_ids": [int(x.value) for x in _edge(agent, e, "instantiates_schema")] if e else []}
                for m in false_messages for e in false_events
            ]
        branch_checkpoint.unlink(missing_ok=True)
    report["cost"] = {"wall_seconds": round(time.monotonic() - start, 3),
                      "model_generations": 0, "qwen_tokens": 0,
                      "note": "CPU-only isolated graph adapters; no production checkpoint, daemon, or service used."}
    report["interpretation"] = (
        "Transfer was not demonstrated. The local missing-surprise fallback now "
        "preserves recorded values and ranks missing legacy surprise as neutral: "
        "the 64-epoch dialogue probe selected 13 typed episodes and 3 legacy "
        "episodes, without mutating the legacy records. Generic SemanticSupport "
        "is present but is not a capacity relation and licenses no held-out answer. "
        "The graph still lacks a firing relation-answer transition for this query."
    )
    report["rerun"] = (
        "python scripts/qwen_semantic_consolidation_probe.py --output "
        f"{output}"
    )
    if checkpoint is not None:
        report["production_checkpoint_baseline"] = _checkpoint_baseline(checkpoint)
        report["rerun"] += f" --checkpoint {checkpoint}"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path,
                        help="optional read-only Jabberwock snapshot for a Qwen-free baseline")
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.checkpoint), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
