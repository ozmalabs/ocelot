"""Teach a counted unit and probe reuse in a different programming task."""
import argparse
import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from domains import prog_synthesis
from domains.qwen_teacher import QwenTeacher
from scripts.qwen_program_episode import evaluate, synthesize
from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


def teach(checkpoint, token, count, proposal, previous=None):
    agent = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
    prog_synthesis.ensure_program_synthesis(agent.s, agent.inner, agent.agent, load_bigrams=False)
    if not agent.s.nodes("QuantityCountObservation"):
        receipt = agent.inner.load_seed_manifest(manifest_for("qwen_quantity_lesson"), agent.agent)
        if receipt["rules_skipped"]:
            raise RuntimeError(f"Quantity lesson rules did not load: {receipt['rules_skipped']}")
    observation = agent.s.add_node("QuantityCountObservation", {"token": token.upper(), "count": count})
    candidate = None
    if proposal is not None:
        candidate = agent.s.add_node("QuantityLesson", {
            "token": token.upper(), "value": proposal, "status": "proposed",
        })
        agent.inner.add_edge(agent.agent, "has_quantity_lesson", candidate)
        agent.inner.add_edge(candidate, "counted_in", observation)
    agent.inner.run_rules(10000)
    agent.save(checkpoint)
    return agent.s.node(candidate)["attrs"]["status"] if candidate is not None else "practice"


EXAMPLE_PACKS = {
    "near_boundary": "Contrast points immediately below and above the same boundary",
    "paired": "Add opposite outcomes with identical progress and micros",
}


@contextmanager
def offline():
    prior = os.environ.get("OZMA_NO_LLM")
    os.environ["OZMA_NO_LLM"] = "1"
    try:
        yield
    finally:
        if prior is None:
            os.environ.pop("OZMA_NO_LLM")
        else:
            os.environ["OZMA_NO_LLM"] = prior


def row(processed, progress, micros, count):
    return ({"processed": processed, "progress": progress, "micros": micros},
            micros if processed > progress * count else 0)


def prepare(checkpoint, token, count, pack, candidate_budget):
    specification = (
        f"write a function charge that returns micros when processed is more than "
        f"{token} times progress otherwise zero"
    )
    initial = [(100, 20, 300), (20 * count + 1, 20, 300),
               (99 * count + 10, 99, 7), (10 * count, 10, 11)]
    packs = {
        "initial": initial,
        "near_boundary": [(20 * count - 1, 20, 300), (20 * count + 1, 20, 414),
                          *initial[2:]],
        "paired": [*initial, (20 * count, 20, 300), (10 * count + 1, 10, 11)],
    }
    with offline():
        return synthesize(
            specification, [row(*example, count) for example in packs[pack]], checkpoint,
            candidate_budget=candidate_budget,
        )


def held_out_rows(count):
    return [row(9 * count - 1, 9, 31, count), row(9 * count, 9, 37, count),
            row(9 * count + 1, 9, 43, count)]


def score(prepared, count):
    adapter, result = prepared
    with offline():
        return {
            "synthesis": result["status"],
            "candidates_tested": result["enumerate"]["tested"],
            "grounded_constants": result["enumerate"]["grounded_constants"],
            "held_out": evaluate(adapter.s, result, held_out_rows(count)),
        }


FIXTURES = [
    ("tavik", (4, 4, 5)), ("nerun", (6, 6, 5)), ("sovek", (6, 6, 7)),
]


def retry_pack(adaptive, teacher):
    if not adaptive:
        return "near_boundary"
    return teacher.choose_exercise(
        {"task": "Thresholded branch", "training_status": "gapped",
         "previous_example_pack": "initial"},
        EXAMPLE_PACKS,
    )


def quantity_episode(checkpoint, previous, variant, adaptive, trial):
    token, groups = FIXTURES[variant]
    token += "x" * trial
    count = sum(len(tuple(range(size))) for size in groups)
    teacher = QwenTeacher()
    proposal = teacher.propose_quantity(
        token, f"One {token} is the combined count of three trays containing {groups} objects.",
    )
    with TemporaryDirectory(prefix="ocelot-quantity-") as directory:
        learned = Path(directory) / "lesson.graph"
        with offline():
            lesson = teach(learned, token, count, proposal, previous)
        if lesson != "adopted":
            raise RuntimeError("The quantity proposal failed world verification")
        pack = "initial"
        adapter, result = prepare(learned, token, count, pack, None)
        attempts = [{"exercise": pack, "synthesis": result["status"]}]
        if result["status"] == "gapped":
            pack = retry_pack(adaptive, teacher)
            adapter, result = prepare(learned, token, count, pack, None)
            attempts.append({"exercise": pack, "synthesis": result["status"]})
        adapter.save(checkpoint)
        return {"attempts": attempts, "goal": result["goal"].value, "quantity_lesson": lesson}


def replay(checkpoint, goal_ids, variant):
    count = sum(FIXTURES[variant][1])
    with offline():
        adapter = WorldAdapter.load(checkpoint)
        goals = {goal.value: goal for goal in adapter.s.nodes("Goal")}
        scores = {
            str(goal): evaluate(adapter.s, prog_synthesis.read_goal(adapter.s, goals[goal]),
                                held_out_rows(count))
            for goal in goal_ids
        }
    return {"program_retention": scores}, any(
        score["passed"] != score["total"] for score in scores.values()
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adaptive", action="store_true")
    parser.add_argument("--matched-retry", action="store_true")
    parser.add_argument("--literal-control", action="store_true")
    parser.add_argument("--variant", type=int, choices=range(3), default=0)
    parser.add_argument("--candidate-budget", type=int, choices=(200_000, 2_000_000))
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--trial", type=int, default=0)
    parser.add_argument("--replay-goal", type=int, action="append")
    args = parser.parse_args()
    if args.matched_retry and (not args.adaptive or args.checkpoint is not None):
        parser.error("--matched-retry requires standalone --adaptive mode")
    if args.replay_goal is not None:
        if args.checkpoint is None:
            parser.error("--replay-goal requires --checkpoint")
        report, failed = replay(args.checkpoint, args.replay_goal, args.variant)
        print(json.dumps(report))
        return int(failed)
    if args.checkpoint is not None:
        if args.checkpoint.exists():
            parser.error("checkpoint already exists")
        report = quantity_episode(args.checkpoint, args.previous, args.variant,
                                  args.adaptive, args.trial)
        print(json.dumps(report))
        return 0
    token, groups = FIXTURES[args.variant]
    trays = [tuple(range(size)) for size in groups]
    proposal = QwenTeacher().propose_quantity(
        token, f"One {token} is the combined count of three trays containing {groups} objects.",
    )
    count = sum(len(tray) for tray in trays)
    with TemporaryDirectory(prefix="ocelot-quantity-") as temporary:
        checkpoints = {}
        lessons = {}
        with offline():
            for arm, candidate in (("taught", proposal), ("practice", None),
                                   ("false_claim", count + 1)):
                checkpoints[arm] = Path(temporary) / (arm + ".graph")
                lessons[arm] = teach(checkpoints[arm], token, count, candidate)
        fixed = prepare(checkpoints["taught"], token, count, "initial", args.candidate_budget)
        pack = "initial"
        taught = fixed
        if args.adaptive and fixed[1]["status"] == "gapped":
            pack = retry_pack(True, QwenTeacher())
            taught = prepare(checkpoints["taught"], token, count, pack, args.candidate_budget)
        report = {"example_pack": pack, "fixed_taught": score(fixed, count)}
        if args.matched_retry:
            fixed_pack = "initial"
            fixed_retry = fixed
            if fixed[1]["status"] == "gapped":
                fixed_pack = retry_pack(False, None)
                fixed_retry = prepare(
                    checkpoints["taught"], token, count, fixed_pack, args.candidate_budget,
                )
            report["fixed_matched_retry"] = {"example_pack": fixed_pack, **score(fixed_retry, count)}
        for arm, checkpoint in checkpoints.items():
            prepared = taught if arm == "taught" else prepare(
                checkpoint, token, count, pack, args.candidate_budget,
            )
            report[arm] = {"lesson": lessons[arm], **score(prepared, count)}
        if args.literal_control:
            checkpoint = Path(temporary) / "literal.graph"
            with offline():
                teach(checkpoint, token, count, None)
            report["explicit_literal"] = score(
                prepare(checkpoint, str(count), count, pack, args.candidate_budget), count,
            )
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    raise SystemExit(main())
