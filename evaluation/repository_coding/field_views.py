"""Revisit edited files using a specified or inferred syntax unit.

Submit sees the parent and the first edited method only. No historical
code is imported or executed. Grade compares complete files and, where
the same view still aligns, distinguishes approved from predicted edits.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile
import warnings

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, method_history as methods, syntax_units
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

VALUES = {"python": "assignment.right/*", "javascript": "variable_declarator.value/*",
          "rust": "let_declaration.value/*"}


def try_view(public, saved, *, auto=False):
    path, working, parent = (public[k] for k in ("path", "working", "parent"))
    unit = VALUES[code.LANGUAGE[Path(path).suffix]]
    details = {}
    if auto:
        # Only original bytes and a single working copy. Deliberately
        # ignore the selector employed when assembling the question.
        with closing(WorldAdapter(seeds=())) as world:
            inferred = world.preview_working_edits(path, working, parent=parent, unit="auto")
            require(not inferred["patch"], "patch without review")
            details["selection"] = inferred["selection"]
            unit = inferred.get("unit")
            if not unit:
                require(not inferred["lesson_ids"], "learned an unselected unit")
                return dict(status=inferred["pattern"], **details)
            world.save(saved)
    view = dict(public, unit=unit)
    # A single edited body can contain multiple demonstrations. Keep
    # the same one-example budget when changing the selected unit.
    try:
        taught = methods.compare(dict(view, working=parent), working)
    except (ValueError, RuntimeError):
        require(not auto, "inferred unit did not align")
        return dict(unit=unit, status="unaligned")
    if len(taught) != 1:
        require(not auto, "wrong example count")
        return dict(unit=unit, status="other_count", count=len(taught))
    with closing(WorldAdapter(seeds=())) as agent:
        explicit = agent.preview_working_edits(path, working, parent=parent, unit=unit)
        require(not explicit["patch"], "unexpected change after just one observation")
        if auto:
            for field in ("pattern", "questions", "given_sites", "changed_sites"):
                require(explicit[field] == inferred[field], "different response for the same named unit")
            start = inferred
        else:
            agent.save(saved)
            start = explicit
        result = dict(unit=unit, status="aligned", given=list(taught), options={}, **details)
        prompts = [p for p in start["questions"] if "options" in p]
        if not prompts:
            return result
        question, = prompts
        result.update(site=methods.address(question), word=bool(question.get("word")),
                      matched=[methods.address(a) for a in question["covers"]])
    # Never choose between alternatives using the later edit. Save the
    # consequence of each independently, including the negative answer.
    for choice in question["options"]:
        with closing(WorldAdapter.load(saved)) as agent:
            answer = agent.answer_working_edit(path, working, start["request_id"], choice)
            updated = study.apply(view, answer)
            changes = methods.compare(view, updated)
            require(set(changes) <= set(result["matched"]), "preview exceeded the question")
            result["options"][choice] = dict(preview=digest(updated), method=answer["method"], changes=changes)
    return result


def submit(folder, output, *, auto=False):
    index = (folder / "public.json").read_bytes()
    answers = {}
    for key, pin in json.loads(index).items():
        public = syntax_units.checked(folder / (key + ".json"), pin)
        with tempfile.TemporaryDirectory() as tmp:
            answers[key] = try_view(public, Path(tmp) / "session", auto=auto)
    print(write(output, dict(public=study.sha(index), answers=answers)))


def grade(folder, output, report):
    selection = (folder / "selection.json").read_bytes()
    index = json.loads(selection)
    roster = syntax_units.checked(folder / "public.json", index["public"])
    results = json.loads(output.read_bytes())
    require(results["public"] == index["public"] and results["answers"].keys() == roster.keys(), "bad inputs")
    totals = {k: Counter() for k in methods.LIMITS}
    choices = {}
    for key, pin in roster.items():
        response, info = results["answers"][key], index["cases"][key]
        tally = totals[info["group"]]
        tally[response["status"]] += 1
        if not response.get("options"):
            continue
        tally["questions"] += 1
        tally["word"] += int(response["word"])
        public = syntax_units.checked(folder / (key + ".json"), pin)
        held = syntax_units.checked(folder / (key + ".held"), info["held"])
        try:
            expected = methods.compare(dict(public, unit=response["unit"]), held)
        except (ValueError, RuntimeError):
            expected = None
        choices[key] = {}
        for label, option in response["options"].items():
            counts = choices[key][label] = dict(exact=digest(held) == option["preview"])
            if expected is None or label == "keep":
                continue
            site = response["site"]
            edits = option["changes"]
            confirmed = [dict(site=site, change=edits.get(site))]
            counts["scores"] = methods.score(expected, dict(matched=response["matched"],
                                                            approvals=confirmed, predictions=edits))
    print(dict(totals))
    print(write(report, dict(selection=study.sha(selection), answers=study.sha(output.read_bytes()),
                             totals=totals, choices=choices)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--submit", type=Path, required=True)
    parser.add_argument("--grade", type=Path)
    parser.add_argument("--auto", action="store_true", help="let the graph choose the unit for submission")
    args = parser.parse_args()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        if args.grade:
            grade(args.folder, args.submit, args.grade)
        else:
            submit(args.folder, args.submit, auto=args.auto)
