"""Separate truth tables for conditions in constructed Python functions."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from itertools import combinations, product
import operator
from pathlib import Path
import subprocess
import tempfile

from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

OPS = (operator.lt, operator.le, operator.eq, operator.ne, operator.ge, operator.gt)
CHOICES = (-3, 7)
LIMIT = 2**31 - 1
GRID = (-LIMIT, -25, -17, -4, -3, -2, -1, 0, 3, 6, 7, 8, 12, 101, LIMIT)
BUDGET = 6


def expected(rule, values):
    cells = values + CHOICES
    return all(OPS[i](cells[left], cells[right]) for left, i, right in rule)


def select(n):
    atoms = [(x, i, y) for x, y in combinations(range(n + len(CHOICES)), 2)
             if x < n for i in range(len(OPS))]
    points = list(product(GRID, repeat=n))
    seen = set()
    for depth in (1, 2):
        count = 0
        for rule in sorted(combinations(atoms, depth), key=digest):
            values = tuple(expected(rule, p) for p in points)
            if len(set(values)) < 2 or values in seen:
                continue
            seen.add(values)
            if count < 8:
                count += 1
                key = f"{n}-{depth}-{count}"
                ordered = sorted(points, key=lambda p: digest([key, p]))
                initial = [next(p for p in ordered if expected(rule, p) is label) for label in (True, False)]
                initial += [p for p in ordered if p not in initial][:2]
                yield key, rule, points, values, sorted(initial)
            if count == 8 and depth == 2:
                break
        require(count == 8, "insufficient distinct behaviours")


def check(source, points, values):
    # Only the constructed function and the graph's own draft are run.
    env = {"__builtins__": {}}
    exec(source, env)
    return all(env["admit"](*p) is v for p, v in zip(points, values, strict=True))


def exercise(folder, n, key, rule, points, values, initial, *, matched=None, reverse=False, budget=BUDGET):
    names = list("xyz"[:n])
    source = f"def admit({', '.join(names)}):\n    if False:\n        return True\n    return False\n"
    target = dict(path="case.py", working=source, target_site=2)
    saved = folder / "session"

    def label(point):
        return {"inputs": dict(zip(names, point, strict=True)), "output": expected(rule, point) != reverse}

    with closing(WorldAdapter(seeds=())) as agent:
        response = agent.learn_function("admit", names, [label(p) for p in initial],
                                        predicate=True, choices=CHOICES, **target)
        agent.save(saved)
    # Same pool as the graph. Take the control in a fixed digest order.
    pool = [*CHOICES, *(min(CHOICES) - i for i in range(1, n + 1)),
            *(k + i for k in CHOICES for i in range(1, n + 1))]
    control = sorted(set(product(pool, repeat=n)) - set(initial), key=lambda p: digest(["control", key, p]))
    answers, trace = [], []
    for step in range(budget + 1):
        question = response["question"]
        patch = response["patch"]
        require(not (question and patch), "edited under disagreement")
        draft = check(response["source"], points, values) if response["source"] else None
        trace.append([draft, response["file_status"], (response["search"] or {}).get("tested", 0)])
        if step == (budget if matched is None else matched) or (matched is None and not question):
            break
        point = control[step] if matched is not None else tuple(question["inputs"][k] for k in names)
        require(point in control and point not in answers, "unexpected or repeated probe")
        answers.append(point)
        with closing(WorldAdapter.load(saved)) as agent:
            if matched is None:
                response = agent.answer_function(response["request_id"], label(point)["output"], **target)
            else:
                response = agent.challenge_function(response["lesson_ids"][0], [label(point)], **target)
            agent.save(saved)
    outcome = "held"
    if patch:
        module = folder / target["path"]
        module.write_text(source)
        subprocess.run(["git", "apply", "--no-index", "-"], input=patch.encode(), cwd=folder,
                       check=True, timeout=10)
        outcome = "correct" if check(module.read_text(), points, values) else "wrong"
    return dict(trace=trace, outcome=outcome, replies=len(answers), digest=digest([answers, patch]))


def run(output, *, reverse=False, budget=BUDGET):
    records = {}
    totals = {k: Counter() for k in ("active", "control")}
    with tempfile.TemporaryDirectory() as tmp:
        for n in (1, 2, 3):
            for case in select(n):
                key, rule, points, values, initial = case
                if reverse:
                    if len(rule) != 2:
                        continue
                    values = tuple(not v for v in values)
                record = records[key] = dict(task=digest([rule, initial, values]), inputs=len(points))
                for mode, stats in totals.items():
                    count = record["active"]["replies"] if mode == "control" else None
                    row = record[mode] = exercise(Path(tmp), n, key, rule, points, values, initial,
                                                 matched=count, reverse=reverse, budget=budget)
                    stats.update(dict(replies=row["replies"], **{row["outcome"]: 1},
                                      initial=int(row["trace"][0][0] is True),
                                      immediate=int(row["trace"][0][1] == "preview"),
                                      final=int(row["trace"][-1][0] is True)))
                print(key, record["active"]["outcome"], record["active"]["replies"],
                      record["control"]["outcome"], flush=True)
    print(totals)
    print(write(output, dict(summary=totals, cases=records)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true", help="complement each two-comparison function")
    parser.add_argument("--budget", type=int, default=BUDGET, choices=range(13))
    args = parser.parse_args()
    run(args.output, reverse=args.reverse, budget=args.budget)
