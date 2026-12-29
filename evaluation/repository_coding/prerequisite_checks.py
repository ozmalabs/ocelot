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


def examples(parameters):
    if parameters:
        yield "function_definition.parameters/default_parameter", taught_words.keywords()
        yield "function_definition.parameters/typed_default_parameter", forward_option.declarations()
    else:
        yield forward_option.DEFINE, forward_option.declarations()
        yield "function_definition/parameters/default_parameter", taught_words.parameters()


def library(folder, parameters=False):
    base = folder / "original"
    forward_history.teach(base, True)
    saved = folder / "lessons"
    with closing(WorldAdapter.load(base)) as world:
        for unit, rows in examples(parameters):
            lesson = None
            for text, old, new in rows:
                taught = world.preview_working_edits("demo.py", new, parent=old, unit=unit,
                                                     lesson_id=lesson, instruction=text)
                lesson, = taught["lesson_ids"]
            require(taught["pattern"] == "supported", "missing supplier lesson")
        world.save(saved)
    return saved


def signatures(root, owner=()):
    # Match by the full chain of lexical scopes, reject duplicate definitions.
    if isinstance(root, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        owner += ((type(root).__name__, root.name),)
        if not isinstance(root, ast.ClassDef):
            yield owner, root
    for child in ast.iter_child_nodes(root):
        yield from signatures(child, owner)


def declaration(before, generated):
    old, candidate = tree(before), tree(generated)
    changed = [(path, previous, current) for (path, previous), (name, current) in
               zip(signatures(old), signatures(candidate), strict=True)
               if path != name or ast.dump(previous.args) != ast.dump(current.args)]
    (path, previous, current), = changed
    require(sum(p == path for p, _ in signatures(candidate)) == 1, "ambiguous declaration")
    result = current.args
    current.args = previous.args
    require(ast.dump(old) == ast.dump(candidate), "first preview changed more than the parameters")
    return path, previous.args, result


def grade(counts, trials, held):
    # References are opened only after both previews. A matching call
    # with a different parameter list is a useful diagnostic, not a fix.
    reference = list(signatures(tree(held["complete"])))
    expected = ast.dump(tree(held["isolated"]))
    for path, previous, result, actual in trials:
        params = [n.args for key, n in reference if key == path]
        correct = len(params) == 1 and ast.dump(result) == ast.dump(params[0])
        counts["matching_parameters"] += correct
        if actual is None:
            continue
        combined = tree(actual)
        counts["matching_file_tree"] += ast.dump(combined) == ast.dump(tree(held["complete"]))
        counts["exact_file"] += actual == held["complete"]
        function, = [n for key, n in signatures(combined) if key == path]
        require(ast.dump(function.args) == ast.dump(result), "second preview changed the new declaration")
        function.args = previous
        call = ast.dump(combined) == expected
        counts["matching_call"] += call
        counts["matching_both"] += call and correct


def changes(source, words, world, path, *, combined=False):
    query = world.preview_working_edits(path, source, instruction=words)
    counts, trials = Counter(), []
    for q in query["questions"]:
        if "missing" not in q:
            continue
        counts["missing"] += 1
        counts["matches_value_word"] += int(q["missing"] == words.split()[1])
        for option in q["suggestions"]:
            counts["options"] += 1
            # Uniform supplied answers. No access to the historical answer.
            fill = "None" if option["words"][0] == "give" else "Any"
            text = " ".join(t if t is not None else fill for t in option["words"])
            try:
                answer = world.preview_working_edits(path, source, instruction=text, lesson_id=option["lesson"])
            except ValueError:
                counts["rejected"] += 1
                continue
            if not answer["patch"]:
                continue
            counts["preview"] += 1
            generated = study.apply(dict(working=source, path=path), answer)
            scope, previous, args = declaration(source, generated)
            require(scope[-1][1] == q["subject"][1] and
                    q["missing"] in [p.arg for p in args.args + args.kwonlyargs],
                    "preview did not introduce the requested parameter")
            if q["missing"] not in [p.arg for p in args.kwonlyargs]:
                counts["positional"] += 1
            final = world.preview_working_edits(path, generated, instruction=words)
            actual = None
            if final["patch"]:
                counts["unblocked"] += 1
                actual = study.apply(dict(working=generated, path=path), final)
                tree(actual)
            if combined:
                arguments = dict(instruction=words, supply=text)
                result = world.preview_dependent_edit(path, source, **arguments)
                observed = study.apply(dict(working=source, path=path), result)
                require(observed == (source if actual is None else actual), "combined result differs")
                if actual is None:
                    counts["withheld_both"] += 1
                    require(not result["patch"], "partial result")
                    # Ask separately about each reported site. These additional
                    # previews are never graded as first or unassisted answers.
                    site = f"{q['line']}:{q['column']}"
                    chosen = world.preview_dependent_edit(path, source, target_sites=[site], **arguments)
                    if chosen["patch"]:
                        counts["preview_with_site"] += 1
                        tree(study.apply(dict(working=source, path=path), chosen))
                else:
                    counts["combined"] += 1
                    require(result["steps"][0]["after"] == answer["after"], "different intermediate source")
                    repeat = world.preview_dependent_edit(path, observed, **arguments)
                    require(not repeat["patch"], "combined edit recurred")
                    counts["unchanged_repeat"] += 1
            trials.append((scope, previous, args, actual))
    return counts, trials


def compare_copies(folder, manifest, details):
    # Selection deduplicated exact bytes. A different generated comment
    # or whitespace is enough to conceal a shared implementation.
    families = {}
    for revision, entry in manifest["cases"].items():
        source = forward_history.read(folder, revision + ".json", entry["task"])
        held = forward_history.read(folder, revision + ".held", entry["reference"])
        key = digest([ast.dump(tree(t)) for t in (source["working"], held["isolated"], held["complete"])])
        families.setdefault(key, []).append(revision)
    return dict(distinct_triples=len(families), copies=[ids for ids in families.values() if len(ids) > 1],
                distinct_matching_both=sum(any(details[i]["matching_both"] for i in ids)
                                           for ids in families.values()))


def measure(folder, temp, parameters=False, *, combined=False):
    manifest = json.loads((folder / "selection.json").read_bytes())
    saved = library(temp, parameters)
    counts, details = Counter(), {}
    for revision, entry in manifest["cases"].items():
        data = forward_history.read(folder, revision + ".json", entry["task"])
        with closing(WorldAdapter.load(saved)) as world:
            result, trials = changes(data["working"], data["words"], world, data["path"], combined=combined)
        if parameters and trials:
            grade(result, trials, forward_history.read(folder, revision + ".held", entry["reference"]))
            result["files_with_preview"] = 1
            result["files_matching_both"] = int(result["matching_both"] > 0)
        counts.update(result)
        if result["missing"]:
            counts["files_with_missing"] += 1
        details[revision] = result
    report = dict(selection=digest(manifest), files=len(details), totals=counts, cases=details)
    if parameters:
        report["syntax"] = compare_copies(folder, manifest, details)
        print(report["syntax"])
    print(counts)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--parameters", action="store_true", help="Teach a narrower field and compare to history")
    parser.add_argument("--combined", action="store_true", help="Compare a single preview with the two staged edits")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(write(args.output, measure(args.folder, Path(tmp), args.parameters or args.combined, combined=args.combined)))
