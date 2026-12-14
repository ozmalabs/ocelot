"""Compare trained and fresh graphs on a changed programming specification."""
import argparse
import json
import os
from pathlib import Path

from scripts.qwen_program_episode import evaluate, inputs, synthesize


SPECIFICATION = (
    "write a function variable_cost_excess that returns micros when processed "
    "is more than threshold times progress otherwise zero"
)


def example(processed, progress, micros, threshold):
    return (
        {**inputs(processed, progress, micros), "threshold": threshold},
        micros if processed > threshold * progress else 0,
    )


def transfer(checkpoint, variant=0):
    rows = [
        example(100, 20, 300, 10), example(201, 20, 300, 10),
        example(61, 20, 7, 3), example(60, 20, 11, 3),
    ]
    held_out = [
        example(9, 4, 23, 2), example(8, 4, 23, 2),
        example(41, 8, 31, 5), example(40, 8, 17, 5),
        example(1, 0, 19, 7), example(0, 0, 43, 7),
    ]
    if variant:
        held_out = [
            example(
                values["processed"] + values["progress"] * variant,
                values["progress"], values["micros"] + variant,
                values["threshold"] + variant,
            )
            for values, _ in held_out
        ]
    comparison = {}
    for arm, parent in (("trained", checkpoint), ("fresh", None)):
        adapter, result = synthesize(SPECIFICATION, rows, parent)
        comparison[arm] = {
            "synthesis": result["status"],
            "held_out": evaluate(adapter.s, result, held_out),
            "enumeration_tested": (result.get("enumerate") or {}).get("tested"),
        }
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("--variant", type=int, choices=range(3), default=0)
    args = parser.parse_args()
    os.environ["OZMA_NO_LLM"] = "1"
    print(json.dumps(transfer(args.checkpoint, args.variant), indent=2))


if __name__ == "__main__":
    main()
