"""Admit one teaching slot through Ocelot's native ThinkingBudget."""
import argparse
import json
from pathlib import Path

from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


BOOT = ("affective_state_core", "generative_world_model", "default_mode_core", "thinking_budget")
SLOT_COST = 4


def fund_slot(checkpoint, previous, slot):
    agent = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
    if not agent.s.nodes("ThinkingBudget"):
        for seed in BOOT:
            loaded = agent.inner.load_seed_manifest(manifest_for(seed), agent.agent)
            if loaded["rules_skipped"] or loaded["reflexes_skipped"]:
                raise RuntimeError(f"Could not load {seed} for the teaching budget")
        for policy in agent.s.nodes("DefaultModePolicy"):
            agent.inner.set_attr(policy, "enabled", 0)
        budget = agent.s.nodes("ThinkingBudget")[0]
        agent.inner.set_attr(budget, "enabled", 1)
        agent.inner.set_attr(budget, "refill_per_epoch", SLOT_COST)
    budgets = agent.s.nodes("ThinkingBudget")
    modes = agent.s.nodes("NetworkModeState")
    if len(budgets) != 1 or len(modes) != 1:
        raise RuntimeError("Teaching requires a single budget and epoch clock")
    budget, mode = budgets[0], modes[0]
    operation = f"qwen-slot:{slot}"
    if any(agent.s.node(node)["attrs"].get("operation_id") == operation
           for node in agent.s.nodes("ThinkingBudgetRequest")):
        raise RuntimeError(f"Duplicate teaching operation {operation}")
    agent.inner.set_attr(mode, "epoch", slot)
    request = agent.s.add_node("ThinkingBudgetRequest", {
        "requester_kind": "qwen_teaching_slot", "operation_id": operation,
        "requested_epoch": slot, "deadline_epoch": slot,
        "status": "pending", "cost": SLOT_COST,
    })
    agent.inner.add_edge(request, "draws_on_thinking_budget", budget)
    agent.tick(10_000)
    receipt = dict(agent.s.node(request)["attrs"])
    if receipt["status"] != "approved" or receipt["debited_epoch"] != slot:
        raise RuntimeError(f"ThinkingBudget did not approve {operation}")
    agent.save(checkpoint)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("slot", type=int)
    parser.add_argument("--previous", type=Path)
    args = parser.parse_args()
    if args.slot < 0:
        parser.error("slot must be non-negative")
    print(json.dumps(fund_slot(args.checkpoint, args.previous, args.slot)))


if __name__ == "__main__":
    main()
