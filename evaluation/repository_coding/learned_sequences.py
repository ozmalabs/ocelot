"""Compare the same graph with explicit steps and with one demonstrated instruction."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_checks import preview
from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from . import checked_sequence as full, joint_changes as joint, price_sequences as prices
from .guided_studio import PARENT, TARGET, checks, digest, require, study, write
from .studio_placements import STOP, measure
from .studio_sequence import SCENE, SUITES


def instruction(special, normal, old, new):
    return f"raise {special} from {old} to {new} keeping {normal}"


def exercise(folder, world, layout, args, mode, condition):
    special, normal, old, new = args
    base = prices.program(layout, dict(rush=old, basic=old, heavy=51, light=51))
    text = base.replace("rush", special).replace("basic", normal)
    goals = (f"{special}() == {new}", f"{normal}() == {old}", f"partner() == {old}")
    if condition != "original":
        text += f"def reseller(): return {special}()\n"
    if condition == "required":
        goals += (f"reseller() == {old}",)
    tests = prices.suite(folder / "test_goal.py", goals)
    phrase = instruction(*args)
    steps = [f"swap {old} for {new}", f"call {normal} for {special}"]
    options = dict(steps=steps, together=True) if mode == "explicit" else dict(ask_sequence=phrase)
    edit = preview(world, {prices.FILE: text}, [tests], **options)
    row = joint.report(edit)
    row.update(phrase=phrase, expanded=edit.get("routine", {}).get("instructions"))
    if not edit["patch"]:
        require(row["before"] == row["after"], "partial output")
        return edit, row
    actual = study.apply(dict(path=prices.FILE, working=text), edit)
    expected = text.replace(f"def {special}(): return {old}", f"def {special}(): return {new}").replace(
        f"def partner(): return {special}()", f"def partner(): return {normal}()")
    if condition == "required":
        expected = expected.replace(f"def reseller(): return {special}()", f"def reseller(): return {normal}()")
    extra = (f"{special}() == {new}", f"{normal}() == {old}", f"partner() == {normal}()",
             "heavy() == light() == 51", "tax() == 1")
    if condition != "original":
        extra += (f"reseller() == {old}",)
    with suite_checks({prices.FILE: actual}, [prices.suite(folder / "test_review.py", extra)]) as runner:
        review = runner.run(None)
    require("invalid" not in review, "invalid review")
    row.update(exact=actual == expected, failed=review["failed"], expansion_matches=steps == row["expanded"])
    return edit, row


def train(folder):
    joint.teach(folder)
    records = []
    rid = None
    with closing(WorldAdapter.load(folder / "prices")) as world:
        examples = [("rush", "basic", 3, 6), ("priority", "standard", 5, 8)]
        for layout, args in zip(prices.layouts(), examples):
            edit, row = exercise(folder, world, layout, args, "explicit", "original")
            require(row.get("exact") and row["failed"] == [], "demonstration failed")
            taught = world.teach_edit_sequence(edit["request_id"], instruction(*args), routine_id=rid)
            records.append(dict(label=taught, observation=row))
            rid = taught["routine_id"]
        world.save(folder / "learned")
    return records


def price_study(folder):
    lessons = train(folder)
    summary, outputs = {}, {}
    for condition in ("original", "omitted", "required"):
        for mode in ("cold", "explicit", "learned"):
            rows = []
            for i, layout in enumerate(prices.layouts()):
                args = (f"express{i}", f"regular{i}", 11 + i, 28 + i)
                with closing(WorldAdapter.load(folder / ("prices" if mode == "cold" else "learned"))) as world:
                    _, row = exercise(folder, world, layout, args, mode, condition)
                rows.append(row)
            if mode == "explicit":
                outputs[condition] = [r["after"] for r in rows]
            label = f"{condition}_{mode}"
            summary[label] = dict(status=Counter(r["status"] for r in rows), cases=len(rows),
                                  runs=sum(r["runs"] for r in rows), asked=sum(len(r["questions"]) for r in rows),
                                  exact=sum(r.get("exact", False) for r in rows),
                                  expansions=sum(r.get("expansion_matches", False) for r in rows),
                                  passed=sum(r.get("failed") == [] for r in rows), sample=rows[0], evidence=digest(rows))
            if mode == "learned":
                summary[label]["same_output"] = sum(r["after"] == x for r, x in zip(rows, outputs[condition], strict=True))
            print(label, summary[label]["status"], summary[label]["passed"], flush=True)
    return dict(taught=lessons, trials=summary)


PAD = """canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId);
  drag={x:e.clientX,y:e.clientY,tool:"pen"};
};
canvas.onpointermove=e=>{
  if(!drag)return;
  editedView();
  camera.x=e.clientX-drag.x;
};
canvas.onpointercancel=()=>{
  drag=undefined;
};
canvas.onpointerup=e=>{
  drag=undefined;
};
""" + STOP + ";\n"
MAP = """canvas.onpointerdown=e=>{
  drag={x:e.clientX,y:e.clientY,center:camera.x,pan:true};
  canvas.setPointerCapture(e.pointerId);
};
canvas.onpointerup=e=>{
  draw();
  drag=undefined;
};
canvas.onpointermove=e=>{
  if(!drag)return;
  editedView();
  camera.x=drag.center+(e.clientX-drag.x);
};
canvas.onpointercancel=()=>{
  drag=undefined;
  draw();
};
""" + STOP + ";\n"
LABEL = "respect the active pointer"


def studio_trial(world, path, before, steps, *, ordinary=False):
    runs = []

    def observe(name, source):
        require(name == path and full.strip(source) == full.strip(before), "unreviewed version")
        result = measure(name, source, SCENE, *SUITES["guard"])
        runs.append(result)
        return result

    if ordinary:
        edit = world.preview_working_edits(path, before, instruction=LABEL, checker=observe)
        require(edit.get("utterance_id") and edit["method"] == "sequence", "unrecognised Studio instruction")
    elif steps is None:
        edit = world.preview_taught_edits(path, before, LABEL, checker=observe)
    else:
        edit = world.preview_edit_sequence(path, before, steps, checker=observe)
    actual = study.apply(dict(path=path, working=before), edit) if edit["patch"] else before
    require(study.sha(actual.encode()) == edit["after"], "file mismatch")
    row = joint.report(edit)
    require(len(runs) == row["runs"], "inconsistent run count")
    row.update(order=edit["order"], comparison=edit["comparison"], observations=digest(runs),
               routine=edit.get("routine"), lessons=edit["lesson_ids"])
    return edit, actual, row


def studio_study(folder, studio, browser):
    parent = study.version(studio, PARENT, TARGET)
    available = full.teaching()
    lessons = {k: available[k] for k in full.PLAN}
    ids = full.teach(lessons, folder / "steps")
    steps = [dict(lesson_id=ids[key]) for key in full.PLAN]
    rid = None
    taught = []
    with closing(WorldAdapter.load(folder / "steps")) as world:
        for name, source in [("pad", PAD), ("map", MAP)]:
            edit, _, row = studio_trial(world, name + ".mjs", source, steps)
            print("Studio", name, row["status"], row["runs"], flush=True)
            lesson = world.teach_edit_sequence(edit["request_id"], LABEL, routine_id=rid)
            taught.append(dict(source=name, lesson=lesson, trial=row))
            rid = lesson["routine_id"]
        world.save(folder / "named")
    trials, outputs = {}, {}
    for mode in ("cold", "explicit", "learned"):
        with closing(WorldAdapter.load(folder / ("steps" if mode == "cold" else "named"))) as world:
            given = steps if mode == "explicit" else None
            _, outputs[mode], trials[mode] = studio_trial(world, TARGET, parent, given)
        print("Studio", mode, trials[mode]["status"], trials[mode]["runs"], flush=True)
    proposed = outputs["learned"]
    # Repeat from the very same saved world without identifying the type
    # of lesson. Check every observation, including the order of test runs.
    with closing(WorldAdapter.load(folder / "named")) as world:
        _, ordinary, row = studio_trial(world, TARGET, parent, None, ordinary=True)
    require(ordinary == proposed and row == trials["learned"], "general instruction changed the Studio result")
    print("Studio ordinary", row["status"], row["runs"], flush=True)
    record = dict(phrase=LABEL, parent=PARENT, file=TARGET, lessons=digest(lessons), examples=taught, trials=trials,
                  same_output=proposed == outputs["explicit"])
    if proposed != parent:
        record["removed"] = full.controls(proposed)
        record["other_ids"] = measure(TARGET, proposed, SCENE, joint.EXTRA, 6)["failed"]
        if browser:
            record["independent"] = checks(studio, proposed.encode())
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--browser", action="store_true", help="also test the trusted Studio archive and proposal")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        result = dict(prices=price_study(folder), studio=studio_study(folder, args.studio, args.browser))
    print(write(args.report, result))


if __name__ == "__main__":
    main()
