"""Teach a bounded synthesis task with Qwen-selected training examples."""
import argparse
import json
import os
from pathlib import Path

from domains import prog_synthesis
from domains.qwen_teacher import QwenTeacher
from substrate.world_adapter import WorldAdapter


SPECIFICATION = (
    "write a function cost_excess that returns micros when processed "
    "is more than ten times progress otherwise zero"
)
EXERCISES = {
    "balanced": "Include equality and one example on each side of the boundary",
    "boundary": "Compare one below, exactly equal to, and one above the boundary",
    "varied": "Vary progress and micros across cases on both sides of the boundary",
}
TRAINING = {
    "balanced": [(100, 20, 300), (201, 20, 300), (1000, 99, 7), (100, 10, 11)],
    "boundary": [(99, 10, 51), (100, 10, 52), (101, 10, 53), (0, 0, 4)],
    "varied": [(0, 2, 21), (92, 9, 91), (240, 24, 101), (2000, 50, 29)],
}


def inputs(processed, progress, micros):
    return {"processed": processed, "progress": progress, "micros": micros}


def reference(processed, progress, micros):
    return micros if processed > 10 * progress else 0


def synthesize(specification, rows, previous=None, *, candidate_budget=None):
    adapter = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
    substrate, agent = adapter.s, adapter.agent
    # Scalar expressions have no statement ordering to learn.
    prog_synthesis.ensure_program_synthesis(
        substrate, substrate._inner, agent, load_bigrams=False,
    )
    message = prog_synthesis.ingest_spec(substrate, agent, specification, rows)
    if candidate_budget is not None:
        substrate._inner.run_rules(10_000)
        goal = substrate.in_neighbours(message, "about_message")[0]
        substrate.set_attr(goal, "ps_enum_candidate_budget", candidate_budget)
    prog_synthesis.pump(substrate, agent, max_rounds=32)
    goal = substrate.in_neighbours(message, "about_message")[0]
    result = prog_synthesis.read_goal(substrate, goal)
    return adapter, result


def training_rows(exercise):
    return [(inputs(*row), reference(*row)) for row in TRAINING[exercise]]


def replay_rows():
    # These cases stay outside the synthesis graph and all teacher requests.
    held_out = [(501, 50, 19), (500, 50, 23), (499, 50, 37),
                (1, 0, 43), (200, 13, 0), (64, 9, 7)]
    return [(inputs(*row), reference(*row)) for row in held_out]


def evaluate(substrate, result, held_out):
    if result["status"] != "accepted" or result.get("program") is None:
        return {"passed": 0, "total": len(held_out)}
    program = substrate.neighbours(result["program"], "ir_subgraph")[0]
    passed = 0
    for environment, expected in held_out:
        outcome = substrate._inner.evaluate(
            {"type": "ProgEval", "prog": {"type": "Var", "name": "program"},
             "env": {"type": "Var", "name": "inputs"}, "oracles": None,
             "fuel": 1000, "field": ""},
            {"program": program, "inputs": environment},
        )
        passed += (
            outcome["halted"] is True and outcome["trap"] is None
            and outcome["result"] == expected
        )
    return {"passed": passed, "total": len(held_out)}


def replay(checkpoint, goal_id):
    adapter = WorldAdapter.load(checkpoint)
    goals = [goal for goal in adapter.s.nodes("Goal") if goal.value == goal_id]
    if len(goals) != 1:
        raise ValueError(f"Checkpoint has no synthesis goal {goal_id}")
    return evaluate(adapter.s, prog_synthesis.read_goal(adapter.s, goals[0]), replay_rows())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixed", choices=EXERCISES)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--replay-goal", type=int, action="append")
    args = parser.parse_args()
    if args.replay_goal is not None:
        if args.checkpoint is None:
            parser.error("--replay-goal requires --checkpoint")
        os.environ["OZMA_NO_LLM"] = "1"
        scores = {str(goal): replay(args.checkpoint, goal) for goal in args.replay_goal}
        report = {"program_retention": scores}
        if len(scores) == 1:
            report["held_out"] = next(iter(scores.values()))
        print(json.dumps(report))
        return int(any(score["passed"] != score["total"] for score in scores.values()))
    if args.checkpoint is not None and args.checkpoint.exists():
        parser.error("checkpoint already exists")
    attempts = []
    for _ in range(1 if args.fixed else 2):
        available = {
            key: description for key, description in EXERCISES.items()
            if key not in {attempt["exercise"] for attempt in attempts}
        }
        exercise = args.fixed or QwenTeacher().choose_exercise(
            {"task": SPECIFICATION, "objective": "Expose strict inequality and zero fallback",
             "attempts": attempts},
            available,
        )
        os.environ["OZMA_NO_LLM"] = "1"
        try:
            adapter, result = synthesize(SPECIFICATION, training_rows(exercise), args.previous)
        finally:
            if not args.fixed:
                os.environ.pop("OZMA_NO_LLM", None)
        attempts.append({"exercise": exercise, "synthesis": result["status"]})
        if result["status"] == "accepted":
            break
    os.environ["OZMA_NO_LLM"] = "1"
    report = {"attempts": attempts, "goal": result["goal"].value}
    if args.checkpoint is not None:
        adapter.save(args.checkpoint)
        print(json.dumps(report))
        return 0
    report["held_out"] = evaluate(adapter.s, result, replay_rows())
    print(json.dumps(report))
    return int(report["held_out"]["passed"] != report["held_out"]["total"])


if __name__ == "__main__":
    raise SystemExit(main())
