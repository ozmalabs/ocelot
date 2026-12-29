"""Separate test of ordered arguments, combinations and teaching order."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from itertools import product
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .function_practice import cost, rows
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

INPUTS = [(-5, 3, 2), (0, 2, -1), (1, -3, 4), (2, 5, -4), (-3, 4, 5), (6, 6, 6),
          (3, 0, -6), (4, -2, -3), (-1, 1, 0), (-6, -5, 1), (5, 3, 1), (-2, -1, -3)]
EXTRA = [(-7, 1, 6), (8, -7, 2), (7, 0, 9), (9, 8, -5)]
# References and harness states never enter the agent. Names, signatures
# and integer examples are the entire instruction.
LESSONS = {
    "rise": (1, lambda x: x * x + x),
    "ramp": (1, lambda x: max(0, x)),
    "reflect": (1, lambda x: min(-x, x)),
    "triple": (1, lambda x: x + x + x),
    "extend": (2, lambda x, y: x * y + x),
    "surplus": (2, lambda x, y: max(x - y, 0)),
}


def experiments():
    for name, (_, f) in list(LESSONS.items())[:4]:
        yield "unary", name + "-reverse", 2, lambda a, b, op=f: a - op(b)
        yield "unary", name + "-either", 2, lambda a, b, op=f: max(op(a), op(b))
        yield "unary", name + "-product", 2, lambda a, b, op=f: op(a * b)
    for name, (_, f) in list(LESSONS.items())[4:]:
        yield "binary", name + "-reverse", 2, lambda a, b, op=f: op(b, a) - a
        yield "binary", name + "-both", 2, lambda a, b, op=f: op(b, a) + op(a, b)
        yield "binary", name + "-third", 3, lambda a, b, c, op=f: op(b, a) * c
    rise, ramp, reflect, triple, extend, surplus = [op for _, op in LESSONS.values()]
    yield "two", "surcharge", 2, lambda a, b: rise(b) + ramp(a)
    yield "two", "spread", 2, lambda a, b: reflect(a) - triple(b)
    yield "two", "nested", 1, lambda a: reflect(rise(a))
    yield "two", "penalty", 2, lambda a, b: triple(surplus(b, a))
    yield "two", "ratio-free", 3, lambda a, b, c: min(extend(a, b), rise(c))
    yield "two", "separate", 3, lambda a, b, c: surplus(a, b) + extend(c, b)
    yield "control", "subtract", 2, lambda a, b: b - a
    yield "control", "least", 2, lambda a, b: min(a, b)
    yield "control", "addend", 3, lambda a, b, c: a * b + c
    yield "control", "middle", 3, lambda a, b, c: min(max(a, c), b)
    yield "control", "double", 2, lambda a, b: a + b + a
    yield "control", "product", 3, lambda a, b, c: a * (b - c)


def examples(args, fn, data=INPUTS):
    return rows(args, fn, [p[:len(args)] for p in data])


def teach(path, order):
    taught = {}
    with closing(WorldAdapter(seeds=())) as agent:
        for name in order:
            arity, fn = LESSONS[name]
            args = ["units", "factor"][:arity]
            first = agent.learn_function(name, args, examples(args, fn))
            checked = agent.challenge_function(first["lesson_ids"][0], examples(args, fn, EXTRA))
            taught[name] = dict(admitted=checked["reusable"], status=checked["status"],
                                draft=cost(first, len(INPUTS)),
                                check=cost(checked, len(INPUTS) + len(EXTRA)))
        agent.save(path)
    return taught


def examine(path, arity, fn):
    args = ["left", "right", "weight"][:arity]
    with closing(WorldAdapter.load(path)) as agent:
        answer = agent.learn_function("amount", args, examples(args, fn))
    observation = dict(called=answer["called"], source=digest(answer["source"]),
                       **cost(answer, len(INPUTS)))
    if not answer["source"]:
        return dict(observation, outcome=answer["status"])
    ns = {"__builtins__": {"max": max, "min": min}}
    exec(answer["source"], ns)
    require(all(ns["amount"](*p[:arity]) == fn(*p[:arity]) for p in INPUTS), "inconsistent draft")
    unseen = set(product(range(-8, 9), repeat=arity)) - {p[:arity] for p in INPUTS}
    wrong = sum(ns["amount"](*p) != fn(*p) for p in unseen)
    return dict(observation, outcome="wrong" if wrong else "passed", wrong=wrong, checks=len(unseen))


def run():
    names = list(LESSONS)
    orders = {"empty": [], "forward": names, "reverse": names[::-1]}
    outcomes, summary = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        learned = {k: teach(root / k, order) for k, order in orders.items()}
        for group, task, arity, fn in experiments():
            scores = summary.setdefault(group, {})
            results = outcomes[task] = {k: examine(root / k, arity, fn) for k in orders}
            for k, result in results.items():
                counts = scores.setdefault(k, Counter())
                counts[result["outcome"]] += 1
                counts["multiple_calls"] += len(result["called"]) > 1
                for key in ("tested", "projected", "column_cells", "screened", "retained", "validated"):
                    counts[key] += result[key]
                base = results["empty"]["outcome"] == "passed"
                passed = result["outcome"] == "passed"
                counts["gains"] += passed and not base
                counts["losses"] += base and not passed
    return dict(orders=orders, preparation=learned, counts=summary, outcomes_sha256=digest(outcomes),
                results={name: {k: [v["outcome"], v["called"], v.get("wrong")] for k, v in result.items()}
                         for name, result in outcomes.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run()
    print(write(args.output, result))
