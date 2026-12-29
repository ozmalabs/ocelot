"""How many wrong drafts does one extra external label resolve? Generated fixtures only."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from itertools import product
from pathlib import Path
import subprocess
import tempfile

from substrate.world_adapter import WorldAdapter
from .function_practice import rows
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

# No target name reaches the graph. All rows in a group deliberately
# leave alternatives. Include some targets outside the probe language.
GROUPS = {
    "positive": ([(1,), (2,), (4,)], [lambda x: x, abs, lambda x: max(x, 0), lambda x: max(x, 1)]),
    "negative": ([(-1,), (-2,), (-4,)], [lambda x: -x, abs, lambda x: max(-x, 0)]),
    "switch": ([(0,), (1,)], [lambda x: x, lambda x: x*x, lambda x: min(1, x), lambda x: x*x*x]),
    "unit": ([(-1,), (1,)], [lambda x: 1, lambda x: x*x, abs]),
    "equal": ([(1, 1), (-1, -1), (3, 3)], [lambda x, y: x, lambda x, y: y, min, max]),
    "double": ([(1, 1), (2, 2), (-3, -3)],
               [lambda x, y: x+x, lambda x, y: x+y, lambda x, y: y+y]),
    "order": ([(1, 4), (-2, 3), (-4, -1)], [lambda x, y: x, min]),
    "mirrored": ([(1, -1), (-3, 3), (2, -2)],
                 [lambda x, y: -x, lambda x, y: y, lambda x, y: (x+y) + y]),
    "zero": ([(0, 2), (0, -1), (0, 5)], [lambda x, y: 0, lambda x, y: x, lambda x, y: x*y]),
    "missing": ([(-4, 0), (3, 0), (1, 0)], [lambda x, y: x, lambda x, y: x+y, lambda x, y: x-y]),
    "roles": ([(1, 2, 2), (-1, 3, 3), (2, 1, 1)],
              [lambda x, y, z: x+y, lambda x, y, z: x+z, lambda x, y, z: x+min(y, z)]),
    "bounds": ([(-4, 1, 2), (3, 4, 7), (-1, 0, 1)],
               [lambda x, y, z: y, lambda x, y, z: max(x, y), lambda x, y, z: min(y, z)]),
}
BROAD = [(-4, 0, -1), (0, -3, 2), (1, -2, -4), (-1, 2, 3), (2, 4, -2), (3, 1, 0), (4, 3, 1)]


def check(root, working, trial, target, given, independent):
    def grade(code):
        if not code:
            return "withheld"
        namespace = {"__builtins__": {"min": min, "max": max}}
        exec(code, namespace)
        require(all(namespace["total"](*x) == target(*x) for x in given), "example failed")
        return "passed" if all(namespace["total"](*x) == target(*x) for x in independent) else "wrong"

    file = root / "example.py"
    mode = trial["file_status"]
    emitted = ""
    if trial["patch"]:
        require(mode == "preview", "unexpected preview")
        file.write_text(working)
        subprocess.run(["git", "apply", "-"], input=trial["patch"].encode(), cwd=root, check=True)
        emitted = file.read_text()
    elif mode == "unchanged" and not trial.get("question"):
        emitted = working
    if trial.get("question"):
        require(not trial["patch"] and not trial["reusable"], "released despite disagreement")
    return dict(draft=grade(trial["source"]), released=grade(emitted), question=bool(trial.get("question")),
                patch=bool(trial["patch"]), source=digest(trial["source"]))


def compare(root, name, examples, target):
    arity = len(examples[0])
    params = list("xyz"[:arity])
    grid = list(product((0, -1, 1, -2, 2), repeat=arity))
    probes = [p for p in grid if p not in examples]
    held = sorted(set(product(range(-5, 6), repeat=arity)) - set(grid) - set(examples))
    working = f"def total({', '.join(params)}):\n    return 0\n"
    destination = dict(path="example.py", working=working)
    state = root / "world"
    with closing(WorldAdapter(seeds=())) as agent:
        allowed = [dict(zip(params, p, strict=True)) for p in grid]
        first = agent.learn_function("total", params, rows(params, target, examples),
                                     probes=allowed, **destination)
        agent.save(state)
    question = first.get("question")
    selected = tuple(question["inputs"][k] for k in params) if question else None
    require(selected is None or selected in probes, "unavailable probe")
    policies = dict(initial=None, fixed=probes[0], random=min(probes, key=lambda p: digest([name, p])),
                    active=selected)
    detail = {}
    for condition, probe in policies.items():
        trial, given = first, examples
        if probe is not None:
            with closing(WorldAdapter.load(state)) as agent:
                trial = agent.challenge_function(first["lesson_ids"][0], rows(params, target, [probe]),
                                                 **destination)
            given = examples + [probe]
        detail[condition] = dict(probe=probe, **check(root, working, trial, target, given, held))
    return detail


def run():
    details, summary = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        for group, (examples, targets) in GROUPS.items():
            require(all(len({fn(*p) for fn in targets}) == 1 for p in examples), "different evidence")
            for kind, given in [("ambiguous", examples),
                                ("broader", [row[:len(examples[0])] for row in BROAD])]:
                choices = set()
                for i, fn in enumerate(targets):
                    output = compare(Path(tmp), group, given, fn)
                    choices.add(output["active"]["probe"])
                    details[f"{kind}/{group}/{i}"] = output
                    for mode, trial in output.items():
                        totals = summary.setdefault(kind, {}).setdefault(mode, Counter())
                        totals.update({"tasks": 1, "labels": int(trial["probe"] is not None),
                                       "questions": int(trial["question"]), "patches": int(trial["patch"]),
                                       "draft_" + trial["draft"]: 1, "released_" + trial["released"]: 1})
                if kind == "ambiguous":
                    require(len(choices) == 1, "identical instructions produced different probes")
    return dict(summary=summary, tasks=digest(details))


def follow_ups():
    """Development replay. Give random selection as many labels as active selection used."""
    summary, results = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for group, (given, functions) in GROUPS.items():
            arity = len(given[0])
            names = list("xyz"[:arity])
            pool = set(product((0, -1, 1, -2, 2, -4, 4), repeat=arity)) - set(given)
            order = sorted(pool, key=lambda p: digest([group, p]))
            independent = set(product(range(-7, 8), repeat=arity)) - pool - set(given)
            working = f"def total({', '.join(names)}):\n    return 0\n"
            dest = dict(path="example.py", working=working)
            start = root / "start"
            with closing(WorldAdapter(seeds=())) as agent:
                first = agent.learn_function("total", names, rows(names, functions[0], given), **dest)
                agent.save(start)
            for i, target in enumerate(functions):
                require(rows(names, target, given) == rows(names, functions[0], given), "changed labels")
                budget = 6
                for policy in ("active", "random"):
                    state, trial, asked = start, first, []
                    for step in range(budget):
                        if policy == "active":
                            if not trial["question"]:
                                break
                            inputs = trial["question"]["inputs"]
                            point = tuple(inputs[k] for k in names)
                        else:
                            point = order[step]
                        require(point in pool and point not in asked, "asked about a labelled example")
                        asked.append(point)
                        with closing(WorldAdapter.load(state)) as agent:
                            trial = agent.challenge_function(first["lesson_ids"][0],
                                                             rows(names, target, [point]), **dest)
                            state = root / "continue"
                            agent.save(state)
                    budget = len(asked)
                    detail = check(root, working, trial, target, given + asked, independent)
                    results[f"{group}/{i}/{policy}"] = dict(asked=asked, **detail)
                    stats = summary.setdefault(policy, Counter())
                    stats.update({"tasks": 1, "labels": len(asked), f"used_{len(asked)}": 1,
                                  "draft_" + detail["draft"]: 1, "released_" + detail["released"]: 1,
                                  "questions": int(detail["question"]), "patches": int(detail["patch"])})
    return dict(summary=summary, tasks=digest(results))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--follow-up", action="store_true", help="continue for up to six labels")
    args = cli.parse_args()
    require(not args.output.exists(), "choose a fresh path")
    print(write(args.output, follow_ups() if args.follow_up else run()))
