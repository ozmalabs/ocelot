"""Measure whether a saved observation helps with fresh inputs. Trusted Python and Node exercises only."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_checks import preview
from substrate.world_adapter import WorldAdapter
from . import checked_sequence as full, price_sequences as prices
from .guided_studio import PARENT, TARGET, digest, require, study, write
from .studio_placements import STOP, measure

SETUP = """
"use strict";
const canvas = {};
let stroke, last;
"""
TESTS = """
const pen = {pointerId:42, clientX:4, clientY:9};
const tap = {pointerId:11, clientX:4, clientY:33};
canvas.onpointerdown(pen);
canvas.onpointermove(pen);
const first = last;
canvas.onpointermove(tap);
console.log(JSON.stringify({
  registered: stroke.id === pen.pointerId,
  accepted: first === 9,
  ignored: last === 9,
}));
"""
SMALL = """canvas.onpointerdown=e=>{
  stroke={x:e.clientX,y:e.clientY,label:"start"};
};
canvas.onpointermove=e=>{
  if(!stroke)return;
  last=e.clientY;
};
""" + STOP + ";\n"


def train(session, learned, ids):
    observations = []

    def observe(name, version):
        require(name == "tutor.mjs" and full.strip(version) == SMALL, "unexpected tutor file")
        result = measure(name, version, SETUP, TESTS, 3)
        observations.append(result)
        return result

    with closing(WorldAdapter.load(session)) as agent:
        steps = [dict(lesson_id=ids[key]) for key in ["move", "remember"]]
        experience = agent.preview_edit_sequence("tutor.mjs", SMALL, steps, checker=observe, reorder=True)
        agent.save(learned)
    return experience, observations


def studio_trial(folder, studio):
    session, learned = folder / "taught", folder / "experience"
    available = full.teaching()
    lessons = {key: available[key] for key in full.PLAN}
    ids = full.teach(lessons, session)
    experience, observations = train(session, learned, ids)
    actual = study.apply(dict(path="tutor.mjs", working=SMALL), experience)
    require(actual != SMALL and experience["order"] == [1, 0], "no experience")
    parent = study.version(studio, PARENT, TARGET)
    order = full.CONTROLS["wrong_order"]
    cold, original = full.attempt(session, ids, order, parent, reorder=True)
    warm, transfer = full.attempt(learned, ids, order, parent, reorder=True)
    require(cold == warm and cold != parent, "the proposals differ or are missing")
    return dict(lessons=digest(lessons), parent=PARENT, path=TARGET, tutor=dict(id=experience["request_id"],
                code=experience["before"], after=experience["after"], runs=len(observations),
                order=experience["order"], observations=digest(observations)),
                original=original, transfer=transfer, saved=original["runs"] - transfer["runs"])


def teach(agent, word):
    first = agent.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                        unit="integer", instruction=f"{word} 1 for 4")
    agent.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                lesson_id=first["lesson_ids"][0], instruction=f"{word} 2 for 5")


def exercise(agent, folder, order, offset, reverse):
    base, other = offset, offset + 1
    left, right = base + 3, other + 4
    steps = [f"consume {other} for {right}", f"provide {base} for {left}"]
    if order:
        path = prices.FILE
        inputs = dict(rush=base, basic=base, heavy=other, light=other)
        program = prices.program(order, inputs)
        expected = prices.program(order, dict(inputs, rush=left, heavy=right))
        paid, fee = f"rush() == {left}", f"heavy() == {right}"
        tests = prices.suite(folder / "test_prices.py", (
            fee if reverse else paid, f"{paid} and {fee}", f"basic() == {base}", f"light() == {other}"))
    else:
        path = "stock.py"
        program = f"balance = {base}\norders = {other}\n"
        expected = f"balance = {left}\norders = {right}\n"
        tests = folder / "test_stock.py"
        tests.write_text("import unittest, stock\nclass Ledger(unittest.TestCase):\n"
                         f"    def test_total(self): self.assertEqual(stock.balance + stock.orders, {left + right})\n"
                         f"    def test_balance(self): self.assertEqual(stock.balance, {left})\n")
    edit = preview(agent, {path: program}, [tests], steps=steps, reorder=True)
    actual = study.apply(dict(path=path, working=program), edit)
    require(actual == expected, "unexpected proposal")
    runs = sum(1 + len(s["checks"]["tested"]) for s in edit["steps"]) + 1
    return dict(order=edit["order"], hints=edit["order_evidence"], runs=runs, attempts=len(edit["steps"]),
                before=edit["before"], after=edit["after"], suite=edit["steps"][0]["checks"]["suite_sha256"])


def python_trials(folder):
    with closing(WorldAdapter(seeds=())) as agent:
        for word in ("consume", "provide"):
            teach(agent, word)
        agent.save(folder / "fresh")
    with closing(WorldAdapter.load(folder / "fresh")) as agent:
        first = exercise(agent, folder, [], 3, False)
        agent.save(folder / "used")
    with closing(WorldAdapter.load(folder / "used")) as agent:
        opposite = exercise(agent, folder, list(prices.layouts())[0], 60, True)
        agent.save(folder / "both")
    results = []
    for relation in ("same", "opposite"):
        totals = {}
        rows = []
        for i, layout in enumerate(prices.layouts()):
            row = {}
            for condition in ("fresh", "used", "both"):
                with closing(WorldAdapter.load(folder / condition)) as agent:
                    record = exercise(agent, folder, layout, 10 + 5 * i, relation == "opposite")
                row[condition] = record
                totals[condition] = totals.get(condition, 0) + record["runs"]
            require(all(len({r[k] for r in row.values()}) == 1 for k in ("before", "after", "suite")),
                    "different problems or solutions")
            rows.append(row)
        print(relation, totals, flush=True)
        results.append(dict(relation=relation, layouts=len(rows), runs=totals, example=rows[0], evidence=digest(rows)))
    return dict(original=first, contradiction=opposite, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        studio = studio_trial(folder, args.studio)
        python = python_trials(folder)
    print(write(args.report, dict(studio=studio, python=python)))


if __name__ == "__main__":
    main()
