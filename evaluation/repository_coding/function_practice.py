"""Controlled integer tasks. Nothing from an external repository is executed."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from functools import partial
from itertools import product
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

# Only labels and names enter the graph. References stay in this harness.
SKILLS = {
    "depth": lambda x: 1 + x * x,
    "magnitude": abs,
    "offset": lambda x: 2 * x + 1,
    "cap": lambda x: min(x, 1),
    "pairs": lambda x: x * (x - 1),
    "cube": lambda x: x**3,
}
RELATED = {
    "twice": (1, lambda f, p: f(f(p))),
    "scale": (2, lambda f, p, q: f(p) * q),
    "sum": (2, lambda f, p, q: f(p) + f(q)),
    "delta": (2, lambda f, p, q: f(p) - f(q)),
    "after": (2, lambda f, p, q: f(p + q)),
}
CONTROLS = {
    "add": lambda p, q: p + q,
    "charge": lambda p, q: p * q - q,
    "greater": lambda p, q: max(p * q, q),
    "lower": lambda p, q: min(p + q, 1),
    "difference": lambda p, q: p - q,
    "area": lambda p, q: p * q,
}
GIVEN = {1: [(-3,), (0,), (1,), (4,), (7,), (-2,)],
         2: [(-3, 2), (0, -4), (1, 1), (4, 0), (7, -2), (-2, 3), (-1, -1), (2, 5)]}
CHECK = {1: [(6,), (-7,), (8,)], 2: [(6, 1), (-7, 3), (8, 9)]}


def rows(params, fn, cases):
    return [dict(inputs=dict(zip(params, args, strict=True)), output=fn(*args)) for args in cases]


def cost(answer, observations):
    search = answer["search"]
    columns = search["projected"]
    require(search["probe"] + search["reserve"] == search["tested"], "unaccounted search")
    screened = search["screened"]
    require(search["tested"] + columns + screened * 6 <= 8000, "candidate allowance exceeded")
    return dict(tested=search["tested"], projected=columns, column_cells=columns * observations,
                screened=screened, retained=search["compatible"],
                verified=(answer["verification"] or {}).get("count", 0),
                validated=(answer["validation"] or {}).get("count", 0))


def prepare(path, skills):
    costs = {}
    with closing(WorldAdapter(seeds=())) as agent:
        for name in skills:
            ref = SKILLS[name]
            trial = agent.learn_function(name, ["x"], rows(["x"], ref, GIVEN[1]))
            checked = agent.challenge_function(trial["lesson_ids"][0], rows(["x"], ref, CHECK[1]))
            costs[name] = dict(ready=checked["reusable"], status=checked["status"],
                               trial=cost(trial, len(GIVEN[1])),
                               checked=cost(checked, len(GIVEN[1]) + len(CHECK[1])))
        agent.save(path)
    return dict(functions=costs, bytes=path.stat().st_size)


def tasks():
    for name, fn in SKILLS.items():
        for operation, (arity, transform) in RELATED.items():
            yield name + "/" + operation, name, arity, partial(transform, fn)
    for name, fn in CONTROLS.items():
        yield "controls/" + name, None, 2, fn


def evaluate(path, arity, fn):
    params = ["part", "count"][:arity]
    with closing(WorldAdapter.load(path)) as agent:
        answer = agent.learn_function("total", params, rows(params, fn, GIVEN[arity]))
        outcome = answer["status"]
        if answer["source"]:
            ns = {"__builtins__": {"max": max, "min": min}}
            exec(answer["source"], ns)
            require(all(ns["total"](*args) == fn(*args) for args in GIVEN[arity]),
                    "emitted source missed an observed example")
            unseen = set(product(range(-10, 11), repeat=arity)) - set(GIVEN[arity])
            errors = [args for args in sorted(unseen) if ns["total"](*args) != fn(*args)]
            outcome = "wrong" if errors else "passed"
        return dict(outcome=outcome, called=answer["called"], source=digest(answer["source"]),
                    **cost(answer, len(GIVEN[arity])))


def run():
    names = list(SKILLS)
    tasks_run, counts = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        study = {"none": [], **{name: [name] for name in names}, "combined": names}
        preparation = {key: prepare(directory / key, group) for key, group in study.items()}
        for key, name, arity, fn in tasks():
            group = "related" if name else "controls"
            scores = counts.setdefault(group, {})
            pools = ({"empty": "none", "related": name,
                      "other": names[(names.index(name) + 1) % len(names)], "combined": "combined"}
                     if name else {"empty": "none", "combined": "combined"})
            outcomes = {}
            for label, trained in pools.items():
                outcome = evaluate(directory / trained, arity, fn)
                stats = scores.setdefault(label, Counter())
                stats[outcome["outcome"]] += 1
                for field in ("tested", "projected", "column_cells", "screened", "retained", "validated"):
                    stats[field] += outcome[field]
                stats["called"] += bool(outcome["called"])
                outcomes[label] = outcome
            for label, outcome in outcomes.items():
                base = outcomes["empty"]["outcome"] == "passed"
                passed = outcome["outcome"] == "passed"
                scores[label]["gains"] += passed and not base
                scores[label]["losses"] += base and not passed
            tasks_run[key] = outcomes
    return {"preparation": preparation, "counts": counts, "outcomes_sha256": digest(tasks_run),
            "results": {k: {label: [row["outcome"], row["tested"], row["called"], row["projected"]]
                            for label, row in outcomes.items()} for k, outcomes in tasks_run.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = run()
    print(result["counts"])
    print(write(args.output, result))
