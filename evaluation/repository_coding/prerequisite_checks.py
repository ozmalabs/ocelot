"""Replay closed cases. Count suggested instructions and try each on the unchanged source."""
import argparse
import ast
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, forward_history, forward_option, taught_words
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, tree


def library(folder):
    base = folder / "original"
    forward_history.teach(base, True)
    saved = folder / "lessons"
    with closing(WorldAdapter.load(base)) as world:
        for unit, rows in [(forward_option.DEFINE, forward_option.declarations()),
                           ("function_definition/parameters/default_parameter", taught_words.parameters())]:
            lesson = None
            for text, old, new in rows:
                taught = world.preview_working_edits("demo.py", new, parent=old, unit=unit,
                                                     lesson_id=lesson, instruction=text)
                lesson, = taught["lesson_ids"]
            require(taught["pattern"] == "supported", "missing supplier lesson")
        world.save(saved)
    return saved


def changes(source, words, world, path):
    query = world.preview_working_edits(path, source, instruction=words)
    counts = Counter()
    for q in query["questions"]:
        if "missing" not in q:
            continue
        counts["missing"] += 1
        counts["matches_value_word"] += int(q["missing"] == words.split()[1])
        for option in q["suggestions"]:
            counts["options"] += 1
            # This is a teacher-supplied type used to measure applicability.
            # It is not a claim about the desired interface.
            text = " ".join(t if t is not None else "Any" for t in option["words"])
            try:
                answer = world.preview_working_edits(path, source, instruction=text, lesson_id=option["lesson"])
            except ValueError:
                counts["rejected"] += 1
                continue
            if not answer["patch"]:
                continue
            counts["preview"] += 1
            generated = study.apply(dict(working=source, path=path), answer)
            parameters = [p.arg for n in ast.walk(tree(generated))
                          if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == q["subject"][1]
                          for p in n.args.kwonlyargs]
            require(q["missing"] in parameters, "preview did not introduce the required keyword")
            final = world.preview_working_edits(path, generated, instruction=words)
            if final["patch"]:
                counts["unblocked"] += 1
                tree(study.apply(dict(working=generated, path=path), final))
    return counts


def measure(folder, temp):
    manifest = json.loads((folder / "selection.json").read_bytes())
    saved = library(temp)
    counts, details = Counter(), {}
    for revision, entry in manifest["cases"].items():
        data = forward_history.read(folder, revision + ".json", entry["task"])
        with closing(WorldAdapter.load(saved)) as world:
            result = changes(data["working"], data["words"], world, data["path"])
            counts.update(result)
            if result["missing"]:
                counts["files_with_missing"] += 1
            details[revision] = result
    print(counts)
    return dict(selection=digest(manifest), files=len(details), totals=counts, cases=details)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(write(args.output, measure(args.folder, Path(tmp))))
