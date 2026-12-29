"""Distinguish the positions of a repeated coefficient without giving a location."""
import argparse
import ast
from collections import Counter
from contextlib import closing
import hashlib
from itertools import product
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from .observed_transfers import checked, execute
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


PATH = "amount.py"


def teach(agent):
    lesson = None
    for value, target, prefix in [(1, 4, "x = "), (2, 5, "def f(): return ")]:
        taught = agent.preview_working_edits(
            "example.py", f"{prefix}{target}\n", parent=f"{prefix}{value}\n",
            instruction=f"swap {value} for {target}", lesson_id=lesson, unit="integer" if lesson is None else None)
        lesson, = taught["lesson_ids"]
    require(taught["pattern"] == "supported", "expected a taught edit")


def program(size, position):
    x, y = ("width", "height") if size % 2 else ("u", "v")
    old = 20 + size
    new = 50 + position
    terms = ["", x, y, f"{x}*{x}", f"{y}*{y}", f"{x}*{y}", f"{x}*{x}*{y}", f"{x}*{y}*{y}"]

    def source(changes):
        expr = " + ".join(str(new if i in changes else old) + ("*" + t if t else "")
                          for i, t in enumerate(terms[:size]))
        return (f"def amount({x}, {y}):\n    return {expr}\n\n"
                f"def untouched(): return {old}\n")

    src = source([])
    tokens = sorted(n.col_offset for n in ast.walk(ast.parse(src).body[0]) if isinstance(n, ast.Constant))
    points = list(product(range(-5, 6), repeat=2))
    driver = f"import json\nprint(json.dumps([[amount(a,b) for a,b in {points}],untouched()]))\n"
    return (src, source([position]), driver, f"swap {old} for {new}",
            f"2:{tokens[position]+1}", [x, y], points)


def one(session, size, position):
    source, expected, driver, instruction, location, names, points = program(size, position)
    before = execute("py", source, driver)
    wanted = execute("py", expected, driver)
    require(before[1] == wanted[1] and before[0] != wanted[0], "weak fixture")
    spec = dict(name="amount", parameters=names, examples=[])
    options = dict(path=PATH, working=source, instruction=instruction)
    info = dict(sources={PATH: hashlib.sha256(source.encode()).hexdigest()}, function=spec)
    answers = []
    inputs = dict.fromkeys(names, 1)
    with closing(WorldAdapter.load(session)) as agent:
        plain = agent.preview_working_edits(**options)
        for _ in range(size):
            point = tuple(inputs[n] for n in names)
            require(point not in answers and point in points, "question outside the test grid or repeated")
            answers.append(point)
            spec["examples"].append(dict(inputs=inputs, output=wanted[0][points.index(point)]))
            edit = agent.preview_working_edits(**options, observations=info)
            if len(answers) == 1:
                first = edit["effect"]
            if not edit["questions"]:
                break
            require(not edit["patch"], "preview before clarification")
            question, = edit["questions"]
            inputs = question["inputs"]
    with closing(WorldAdapter.load(session)) as agent:
        addressed = agent.preview_working_edits(**options, target_sites=[location])

    def grade(result):
        if not result["patch"]:
            return "withheld"
        after = checked(PATH, source, driver, result, expected, before)
        return "exact" if after == wanted else "wrong"

    return dict(size=size, position=position, plain=grade(plain), first=first["status"],
                first_matches=len(first["matches"]), responses=len(answers) - 1,
                asked=answers[1:], result=grade(edit), addressed=grade(addressed), checks=len(points) + 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    totals = Counter()
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        session = Path(tmp) / "taught"
        with closing(WorldAdapter(seeds=())) as agent:
            teach(agent)
            agent.save(session)
        for size in range(2, 9):
            for position in range(size):
                row = one(session, size, position)
                records.append(row)
                for field in ("plain", "first", "result", "addressed"):
                    totals[field + "_" + row[field]] += 1
                totals["answers"] += row["responses"]
                if row["result"] == "exact":
                    totals["checks"] += row["checks"]
            print(size, dict(totals), flush=True)
    print(write(args.output, dict(totals=totals, identity=digest(records), cases=records)))


if __name__ == "__main__":
    main()
