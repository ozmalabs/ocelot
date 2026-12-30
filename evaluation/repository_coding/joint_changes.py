"""Two presentations of the same repair and a partial Studio change. Trusted fixtures only."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_checks import preview
from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from . import checked_sequence as full, price_sequences as prices
from .guided_studio import PARENT, TARGET, digest, require, study, write
from .studio_placements import PRESS, PRINT, measure
from .studio_sequence import MOVE, SCENE, SUITES


STEPS = ["swap 3 for 6", "call basic for rush"]
GOALS = (*prices.DEFAULT[:2], "partner() == 3")
ADDED = (*GOALS, "reseller() == 3")
CONDITIONS = dict(original=GOALS, missing=GOALS, required=ADDED,
                  ambiguous=(*prices.DEFAULT[:2], "min(partner(), reseller()) == 3"))
MODES = dict(strict={}, retry=dict(reorder=True), joint=dict(together=True))


def teach(folder):
    prices.teach(folder / "one")
    with closing(WorldAdapter.load(folder / "one")) as agent:
        first = agent.preview_working_edits("one.py", "base()\n", parent="top()\n",
                                            unit="call/*", instruction="call base for top")
        second = agent.preview_working_edits("two.py", "def f(): return floor()\n", parent="def f(): return fast()\n",
                                             lesson_id=first["lesson_ids"][0], instruction="call floor for fast")
        require(second["pattern"] == "supported", "unsupported lesson")
        agent.save(folder / "prices")


def report(edit):
    own = [len(step["checks"]["tested"]) for step in edit["steps"]]
    joint = edit.get("joint", {})
    tests = len(joint.get("tested", []))
    runs = sum(own) + len(own) + tests + int(bool(edit["comparison"]))
    return dict(status=edit["pattern"], runs=runs, singles_or_pairs=own, combinations=tests,
                selected=joint.get("selected"), changed=edit["changed"], before=edit["before"], after=edit["after"],
                questions=edit.get("call_review", {}).get("sites", []))


def fees(folder, mode, reverse, layout, condition):
    text = prices.program(layout, dict(rush=3, basic=3, heavy=7, light=7))
    if condition != "original":
        text += "def reseller(): return rush()\n"
    tests = prices.suite(folder / "test_charges.py", CONDITIONS[condition])
    steps = STEPS[::-1] if reverse else STEPS
    with closing(WorldAdapter.load(folder / "prices")) as agent:
        edit = preview(agent, {prices.FILE: text}, [tests], steps=steps, **MODES[mode])
    actual = study.apply(dict(path=prices.FILE, working=text), edit)
    row = report(edit)
    if not edit["patch"]:
        require(text == actual, "partial output")
        return row
    expected = text.replace("def rush(): return 3", "def rush(): return 6").replace(
        "def partner(): return rush()", "def partner(): return basic()")
    if condition == "required":
        expected = expected.replace("def reseller(): return rush()", "def reseller(): return basic()")
    # This task changes rush pricing and its partner exemption. Both
    # freight prices must remain at their initial value.
    review = (*prices.DEFAULT[:2], "heavy() == 7", "light() == 7", "partner() == basic()", "tax() == 1")
    if condition != "original":
        review += ("reseller() == 3",)
    with suite_checks({prices.FILE: actual}, [prices.suite(folder / "test_review.py", review)]) as runner:
        extra = runner.run(None)
    require("invalid" not in extra, "invalid check")
    row.update(matches=expected == actual, failed=extra["failed"])
    return row


def price_study(folder):
    teach(folder)
    summary = {}
    for condition in CONDITIONS:
        for mode in MODES if condition == "original" else ["joint"]:
            rows = [fees(folder, mode, flip, layout, condition) for layout in prices.layouts() for flip in (False, True)]
            label = f"{condition}_{mode}"
            summary[label] = dict(cases=len(rows), statuses=Counter(r["status"] for r in rows),
                                  runs=sum(r["runs"] for r in rows), matches=sum(r.get("matches", False) for r in rows),
                                  questions=sum(len(r["questions"]) for r in rows),
                                  accepted=sum(r.get("failed") == [] for r in rows), examples=rows[:2], evidence=digest(rows))
            print(label, dict(summary[label]["statuses"]), summary[label]["accepted"], flush=True)
    return summary


SCREEN = PRESS + MOVE[MOVE.index("for (const kind"):] + PRINT
EXTRA = PRESS + """
for (const id of [0, 2, 41, 108, 65536]) {
  check("alternate "+id, () => {
    edits = 0;
    camera.x = camera.y = 0;
    canvas.onpointerdown(event(id, 55));
    canvas.onpointermove(event(id+3, 61));
    if (edits !== 0 || camera.x !== 0) return false;
    canvas.onpointermove(event(id, 47));
    return edits === 1 && camera.x === -8;
  });
}
""" + PRINT


def studio_study(folder, studio):
    original = study.version(studio, PARENT, TARGET)
    available = full.teaching()
    lessons = {key: available[key] for key in ("move", "remember")}
    session = folder / "studio"
    ids = full.teach(lessons, session)
    rows, previews = {}, {}
    for order in [list(lessons), list(lessons)[::-1]]:
        for mode in MODES:
            runs = []

            def observe(path, source):
                require(path == TARGET and full.strip(source) == full.strip(original), "unexpected version")
                result = measure(path, source, SCENE, SCREEN, 4)
                runs.append(result)
                return result

            with closing(WorldAdapter.load(session)) as agent:
                steps = [dict(lesson_id=ids[name]) for name in order]
                edit = agent.preview_edit_sequence(TARGET, original, steps, checker=observe, **MODES[mode])
            row = report(edit)
            require(row["runs"] == len(runs), "incorrect observation count")
            actual = study.apply(dict(path=TARGET, working=original), edit)
            if edit["patch"]:
                previews[row["after"]] = actual
            else:
                require(original == actual, "partial result")
            label = f"{order[0]}_{mode}"
            rows[label] = dict(row, evidence=digest(runs))
            print(label, row["status"], row["runs"], flush=True)
    evaluated = {}
    for pin, code in dict(previews, parent=original).items():
        evaluated[pin] = {name: measure(TARGET, code, SCENE, events, size)["failed"]
                          for name, (events, size) in dict(SUITES, other_ids=(EXTRA, 6)).items()}
    return dict(parent=PARENT, file=TARGET, lessons=digest(lessons), trials=rows, failed=evaluated)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        observed = dict(studio=studio_study(folder, args.studio), prices=price_study(folder))
    print(write(args.report, observed))


if __name__ == "__main__":
    main()
