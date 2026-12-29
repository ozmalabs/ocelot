"""Constructed conditional functions. No project code is executed."""
from __future__ import annotations

import argparse
import json
from contextlib import closing
from itertools import combinations, permutations, product
import operator
from pathlib import Path
import tempfile

from domains.function_site import render
from scripts.track_i_seed_lib import L
from substrate.world_adapter import WorldAdapter
from .binding_transfer import REPORT
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

OPS = (operator.eq, operator.gt, operator.ge, operator.lt, operator.le)
LITERALS = (-1, 0, 1)
GRID = (-5, -3, -2, -1, 0, 1, 2, 3, 5)


def expected(rule, args):
    yes, no, tests = rule
    values = args + LITERALS
    match = all(OPS[k](values[a], values[b]) for a, k, b in tests)
    return values[yes if match else no]


def select(arity):
    """Select distinct behaviours by a fixed digest, including unseen combinations."""
    operands = range(arity + len(LITERALS))
    tests = [(a, k, b) for a, b in combinations(operands, 2) if a < arity for k in range(len(OPS))]
    domain = list(product(GRID, repeat=arity))
    seen = {tuple((args + LITERALS)[i] for args in domain) for i in operands}
    for depth in (1, 2):
        rules = [(y, n, guard) for y, n in permutations(operands, 2) for guard in combinations(tests, depth)]
        count = 0
        for rule in sorted(rules, key=digest):
            behaviour = tuple(expected(rule, args) for args in domain)
            if behaviour in seen:
                continue
            seen.add(behaviour)
            if count == 8:
                continue  # exclude every one-comparison behaviour from the next group
            count += 1
            yield f"{arity}-{depth}-{count}", rule, domain
            if count == 8 and depth == 2:
                break


def teaching(key, rule, domain):
    # Give one input that distinguishes each arm. The agent sees only
    # ordinary labelled inputs. Fill out to six without ordering by output.
    ordered = sorted(domain, key=lambda a: digest([key, a]))
    selected = []
    for y, n in (rule[:2], rule[1::-1]):
        selected.append(next(a for a in ordered if (a + LITERALS)[y] == expected(rule, a)
                             and (a + LITERALS)[n] != expected(rule, a)))
    return sorted((selected + [a for a in ordered if a not in selected])[:6])


def row(names, point, rule):
    return {"inputs": dict(zip(names, point, strict=True)), "output": expected(rule, point)}


def check(source, rule, points):
    # Only emitted expressions from this closed synthetic experiment.
    env = {"__builtins__": {"max": max, "min": min}}
    try:
        exec(source, env)
        values = [env["choose"](*args) for args in points]
    except (KeyError, NameError, TypeError, SyntaxError):
        return "invalid"
    if any(type(v) is not int for v in values):
        return "noninteger"
    return "correct" if all(expected(rule, x) == v for x, v in zip(points, values)) else "wrong"


def direct(world, names, examples):
    guess = world.inner.evaluate({
        "type": "SynthEnumerate", "examples": L(examples), "max_size": 10, "max_candidates": 8000,
        "ops": L(["Eq", "Gt", "Gte", "Lt", "Lte", "IfThenElse"]), "consts": L(LITERALS),
        "saturate_k": 3, "field": "",
    }, {})
    if not guess["found"]:
        return "", guess["tested"]
    expr = render(world, json.loads(guess["term"]))
    return f"def choose({', '.join(names)}):\n    return {expr}\n", guess["tested"]


def run(key, rule, domain, mode, saved):
    names = list("xyz"[:len(domain[0])])
    shown = teaching(key, rule, domain)
    examples = [row(names, args, rule) for args in shown]
    # Always check the full grid, including labelled and questioned points.
    # Count supervision separately.
    target = dict(path="task.py", working=f"def choose({', '.join(names)}):\n    return 31\n")
    if mode == "direct":
        with closing(WorldAdapter(seeds=())) as world:
            source, tested = direct(world, names, examples)
        return [(check(source, rule, domain) if source else "withheld", tested)]
    budget = 16 if mode == "extended" else 4
    if mode == "random":
        reference = json.loads((REPORT / "conditional-orders.json").read_bytes())
        budget = min(4, len(reference["results"][key]) - 1)
        # With the exercise's consecutive constants, the graph takes
        # arity more integers on either side of the interval.
        width = len(names)
        grid = product(range(-width - 1, width + 2), repeat=width)
        order = sorted((x for x in grid if x not in shown), key=lambda x: digest([key, x]))
    extra = {} if mode == "arithmetic" else {"choices": list(LITERALS)}
    with closing(WorldAdapter(seeds=())) as world:
        answer = world.learn_function("choose", names, examples, **target, **extra)
        world.save(saved)
    stages = []
    for turn in range(budget + 1):
        draft = check(answer["source"], rule, domain) if answer["source"] else "withheld"
        question = answer.get("question")
        stages.append((draft, (answer["search"] or {}).get("tested"), answer["file_status"]))
        if mode == "arithmetic" or turn == budget:
            break
        if mode == "random":
            point = order[turn]
        elif not question:
            break
        else:
            require(not answer["patch"], "question accompanied by an edit")
            point = tuple(question["inputs"][name] for name in names)
        require(point not in shown, "repeated question")
        shown.append(point)
        with closing(WorldAdapter.load(saved)) as restored:
            answer = restored.challenge_function(answer["lesson_ids"][0], [row(names, point, rule)], **target)
            restored.save(saved)
    return stages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("direct", "arithmetic", "select", "random", "extended"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results, roster = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for arity in range(1, 4):
            for key, rule, domain in select(arity):
                roster[key] = (rule, teaching(key, rule, domain))
                results[key] = run(key, rule, domain, args.mode, Path(tmp) / key)
    print(write(args.output, {"mode": args.mode, "selection": digest(roster), "results": results}))


if __name__ == "__main__":
    main()
