"""Try one demonstrated edit, one judged question and one independent input per exercise."""
import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import tempfile

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .instructed_units import exercises
from .repair.fixtures import write
from .run import require


def shown(path, source, question, unit):
    """Restore exactly the option presented at the displayed byte coordinate."""
    language = code.LANGUAGE[Path(path).suffix]
    rows = code.units(source, language, unit)
    index, = [i for i, row in enumerate(rows) if (row.line, row.column) == (question["line"], question["column"])]
    original = rows[index]
    require(question["options"]["keep"] == original.body(original.fields), "wrong original at displayed site")
    return "".join(row.prefix + question["options"]["use"] + row.ending if i == index else row.render(row.fields)
                   for i, row in enumerate(rows))


def attempt(folder, path, demos, instruction, source, expected):
    (cue, old, new), (next_cue, before, after) = demos
    saved = folder / "first"
    with closing(WorldAdapter(seeds=())) as world:
        first = world.preview_working_edits(path, new, parent=old, unit="auto", instruction=cue)
        lesson, = first["lesson_ids"]
        world.save(saved)
    report = dict(unit=first["unit"], supplied=len(new.encode()), reviewed=len(after.encode()))
    with closing(WorldAdapter.load(saved)) as world:
        query = world.preview_working_edits(path, before, lesson_id=lesson, instruction=next_cue)
        initial = world.preview_working_edits(path, source, instruction=instruction)
        require(not query["patch"] and not initial["patch"], "unapproved suggestion escaped")
        if not query["questions"]:
            return dict(**report, question="absent")
        question, = query["questions"]
        if shown(path, before, question, first["unit"]) != after:
            return dict(**report, question="different")
        world.save(folder / "question")
    with closing(WorldAdapter.load(folder / "question")) as world:
        answer = world.answer_working_edit(path, before, query["request_id"], "use")
        require(study.apply(dict(path=path, working=before), answer) == after, "approval and preview differ")
        world.save(folder / "answer")
    with closing(WorldAdapter.load(folder / "answer")) as world:
        reply = world.preview_working_edits(path, source, instruction=instruction)
        actual = study.apply(dict(path=path, working=source), reply)
        repeat = world.preview_working_edits(path, expected, instruction=instruction)
        different = world.preview_working_edits(path, source, instruction="unknown " + instruction)
    status = "exact" if actual == expected else "withheld" if actual == source else "wrong"
    return dict(**report, question="exact", third=status, repeat=bool(repeat["patch"]), unknown=bool(different["patch"]))


def run():
    results = {}
    for path, _, pairs, *query in exercises():
        with tempfile.TemporaryDirectory() as tmp:
            results[path] = attempt(Path(tmp), path, pairs, *query)
    for field in ("question", "third"):
        print(field, Counter(result.get(field) for result in results.values()))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, run()))
