"""Probe exact-scope instruction reuse with Qwen disabled."""
import argparse
import json
import os
from pathlib import Path

from scripts.qwen_relation_episode import submit_instruction
from substrate.world_adapter import WorldAdapter


def probe(checkpoint, sensor, *, remove_learned=False):
    agent = WorldAdapter.load(checkpoint)
    if remove_learned:
        for proposal in agent.s.nodes("TeacherRelationCandidate"):
            attrs = agent.s.node(proposal)["attrs"]
            if attrs.get("subject") == "calibrate" and attrs.get("object") == sensor:
                agent.inner.set_attr(proposal, "status", "withdrawn")
    message = submit_instruction(agent, sensor)
    agent.tick()
    requests = {
        request for interpretation in agent.s.nodes("InstructionInterpretation")
        if message in agent.inner.neighbours(interpretation, "interprets")
        for request in agent.inner.neighbours(interpretation, "seeks_teacher")
    }
    return {
        "activated": any(
            message in agent.inner.neighbours(goal, "comprehends")
            for goal in agent.s.nodes("Goal")
        ),
        "teacher_requests": len(requests),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--sensor", action="append")
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    os.environ["OZMA_NO_LLM"] = "1"
    reports = {
        sensor: {
            "retained": probe(args.checkpoint, sensor),
            "withdrawn": probe(args.checkpoint, sensor, remove_learned=True),
            "unseen": probe(args.checkpoint, sensor + " unseen"),
        }
        for sensor in args.sensor or ["sensor"]
    }
    print(json.dumps(reports if args.gate else next(iter(reports.values())), indent=2))
    if args.gate:
        expected = {
            "retained": {"activated": True, "teacher_requests": 0},
            "withdrawn": {"activated": False, "teacher_requests": 1},
            "unseen": {"activated": False, "teacher_requests": 1},
        }
        return int(any(report != expected for report in reports.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
