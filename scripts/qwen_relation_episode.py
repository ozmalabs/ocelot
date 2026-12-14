"""Run one disposable Arcangel relation lesson and check checkpoint reload."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.qwen_teacher import QwenTeacher
from domains.teacher_dispatch import scan_and_teach
from substrate.seed_loader import manifest_for
from substrate.world_adapter import WorldAdapter


def submit_instruction(agent, sensor):
    message = agent.s.add_node("Message", {
        "from": "interlocutor", "comp_kind": "instruction",
        "comp_predicate": "calibrate", "comp_content": sensor,
    })
    mention = agent.s.add_node("Mention", {"text": "calibrate"})
    concept = agent.s.add_node(
        "Concept", {"name": "calibrate", "instruction_route": "world_action"},
    )
    agent.inner.add_edge_unchecked(agent.agent, "received", message)
    agent.inner.add_edge_unchecked(message, "has_mention", mention)
    agent.inner.add_edge_unchecked(mention, "refers_to", concept)
    return message


def observe_calibration(sensor, reading, reference):
    """Compare the sensor output before and after applying a zero offset."""
    offset = reference - reading
    adjusted = reading + offset
    return {
        "subject": "calibrate",
        "predicate": "adjusts" if adjusted != reading else "leaves_unchanged",
        "object": sensor,
        "exclusive_predicate": True,
    }


def dispatch_fixture_requests(agent):
    """Admit the three graph-issued requests in this isolated exercise."""
    tiers = []
    verdicts = []
    for _ in range(3):
        agent.tick()
        pending = [
            node for node in agent.s.nodes("TeacherRequest")
            if agent.s.node(node)["attrs"].get("status") == "requested"
        ]
        if len(pending) != 1:
            raise RuntimeError(f"Expected one graph request, found {len(pending)}")
        request = pending[0]
        tier = agent.s.node(request)["attrs"]["teacher_tier"]
        if tier in tiers:
            raise RuntimeError(f"Duplicate teacher tier {tier}")
        tiers.append(tier)
        host = agent.s.add_node("HostActionRequest", {
            "action": "teacher", "source_type": "TeacherRequest", "source": request,
            "status": "requested", "urgency": 1, "residual": 1,
            "estimated_cost": 1, "deadline": 0,
        })
        if scan_and_teach(agent) != 1:
            raise RuntimeError(f"Dispatch failed for {tier}")
        agent.inner.set_attr(host, "status", "completed")
        evidence = list(agent.inner.neighbours(request, "has_evidence"))
        if len(evidence) != 1:
            raise RuntimeError(f"Expected one evidence record for {tier}")
        verdicts.append(agent.s.node(evidence[0])["attrs"]["verdict"])
    if tiers != ["dictionary", "wikipedia", "llm"]:
        raise RuntimeError(f"Unexpected teacher sequence {tiers}")
    return tiers, verdicts


EXERCISES = {
    "raise": "Adjust a reading below the reference upward",
    "lower": "Adjust a reading above the reference downward",
    "signed": "Adjust a negative reading toward a positive reference",
}


def episode(checkpoint, *, previous=None, trial=0, training_summary=None, variant=0):
    agent = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
    if not agent.s.nodes("TeacherWeaningMetrics"):
        agent.inner.load_seed_manifest(manifest_for("instruction_understanding"), agent.agent)

    prior_lessons = set(agent.s.nodes("LessonCandidate"))
    prior_replays = set(agent.s.nodes("LessonReplay"))
    prior_goals = set(agent.s.nodes("Goal"))
    sensor = "sensor" if trial == 0 else f"sensor {trial + 1}"
    submit_instruction(agent, sensor)
    tiers, verdicts = dispatch_fixture_requests(agent)
    agent.tick()
    if set(agent.s.nodes("Goal")) != prior_goals or set(agent.s.nodes("LessonReplay")) != prior_replays:
        raise RuntimeError("Teacher evidence activated a goal before observation")

    exercise = (
        QwenTeacher().choose_exercise(training_summary, EXERCISES)
        if training_summary is not None else tuple(EXERCISES)[variant]
    )
    readings = {"raise": (17, 20), "lower": (23, 20), "signed": (-3, 2)}
    reading, reference = readings[exercise]
    observation = observe_calibration(sensor, reading * (variant + 1), reference * (variant + 1))
    event = agent.s.add_node("LessonRelationObservation", observation)
    for lesson in set(agent.s.nodes("LessonCandidate")) - prior_lessons:
        agent.inner.add_edge_unchecked(lesson, "observed_relation", event)
    agent.tick()

    agent.save(checkpoint)
    restored = WorldAdapter.load(checkpoint)
    relations = [
        dict(restored.s.node(node)["attrs"])
        for node in restored.s.nodes("TeacherRelationCandidate")
    ]
    return {
        "exercise": exercise,
        "variant": variant,
        "teacher_tiers": tiers,
        "observation": observation,
        "teacher_verdicts": verdicts,
        "restored_relations": relations,
        "restored_goal_count": len(restored.s.nodes("Goal")),
    }


def main():
    if os.environ.get("OCELOT_TEACHER") != "arcangel":
        raise SystemExit("Select the local transport with OCELOT_TEACHER=arcangel")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--trial", type=int, default=0)
    parser.add_argument("--training-summary")
    parser.add_argument("--variant", type=int, choices=range(3), default=0)
    args = parser.parse_args()
    if args.checkpoint is not None:
        if args.checkpoint.exists():
            parser.error("checkpoint already exists")
        summary = json.loads(args.training_summary) if args.training_summary else None
        result = episode(args.checkpoint, previous=args.previous, trial=args.trial,
                         training_summary=summary, variant=args.variant)
        print(json.dumps(result, indent=2))
        return
    with TemporaryDirectory(prefix="ocelot-relation-") as directory:
        print(json.dumps(episode(Path(directory) / "episode.graph", variant=args.variant), indent=2))


if __name__ == "__main__":
    main()
