"""Isolate ranking inputs on fresh graphs. Run from the repo with python -m scripts.qwen_replay_priority_probe."""
import json
from collections import Counter
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts import qwen_semantic_consolidation_probe as probe


def measure(fields, correction=False):
    agent = probe._new(teach=True, consolidate=True, false_correction=correction)
    try:
        legacy = [e for e in probe._nodes(agent, "Episode")
                  if probe._attrs(agent, e).get("memory_architecture") == "legacy_message_episode"]
        changed = Counter()
        for episode in legacy:
            for field in fields:
                if field not in probe._attrs(agent, episode):
                    agent.s.set_attr(episode, field, 0.0)
                    changed[field] += 1
        selected = probe._idle_consolidate(agent, epochs=64)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "branch.save"
            agent.save(path)
            restored = probe.WorldAdapter.load(path)
    finally:
        agent.close()
    try:
        summary = probe._summary(restored)
        schemas = {int(n.value): probe._attrs(restored, n).get("name")
                   for n in probe._nodes(restored, "MemorySchema")}
        return {
            "zero_fill": fields, "attributes_added": dict(changed),
            "conflicting_claim": correction,
            "selection_counts": dict(Counter(x["episode_architecture"] for x in selected)),
            "support_after_reload": [
                {"schemas": [schemas[i] for i in item["schema_ids"]],
                 "support_count": item["attrs"]["support_count"],
                 "distinct_episodes": len(set(item["witness_episode_ids"]))}
                for item in summary["semantic_supports"]],
            "held_out_reply": restored.converse(probe.HELD_OUT, speech_act="question", speaker="Qwen"),
        }
    finally:
        restored.close()


def run():
    fields = ("surprise", "value", "replay_count")
    arms = [measure(subset) for size in range(len(fields) + 1)
            for subset in combinations(fields, size)]
    arms.append(measure(("surprise",), correction=True))
    return {"idle_epochs_per_arm": 64, "training": probe.TRAINING,
            "held_out": probe.HELD_OUT, "seeds": probe.SEEDS, "arms": arms}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
