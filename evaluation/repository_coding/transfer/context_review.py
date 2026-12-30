"""Repeat a role study with a single unselective approval and no position hint."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter
from .. import binding_transfer, method_history
from ..repair.fixtures import write
from ..run import require
from . import role_history
from .inputs import digest, sha


def ask(model, path, source, phrase):
    parent = sha(source.encode())
    if model is None:
        return dict(status="no_lesson", sha256=parent)

    def result(reply):
        text = binding_transfer.apply(dict(path=path, working=source), reply)
        return dict(status=reply["status"], pattern=reply["pattern"], sha256=sha(text.encode()))

    with TemporaryDirectory() as work:
        pending = Path(work) / "pending"
        with closing(WorldAdapter.load(model)) as w:
            try:
                first = w.preview_working_edits(path, source, instruction=phrase)
            except ValueError:
                return dict(status="refusal", sha256=parent)
            opening = result(first)
            options = first.get("scope_options", {})
            if not options.get("context"):
                return opening
            require(not first["patch"] and first["status"] == "needs_clarification", "unexpected edit")
            choice, = options["groups"]
            require(choice["choice"] == "use" and len(choice["sites"]) == len(options["changes"]) == 1,
                    "expected one displayed change")
            w.save(pending)
        with closing(WorldAdapter.load(pending)) as w:
            reply = w.answer_working_edit(path, source, first["request_id"], "use")
            repeated = w.preview_working_edits(path, source, instruction=phrase)
            require(result(repeated) == opening and repeated.get("scope_options") == options, "approval persisted")
            return dict(**opening, review=dict(question=digest(options), **result(reply)))


def baseline(file, pin):
    book = json.loads(file.read_bytes())
    require(book["selection"] == pin and book["named"] and book["auto"] and not book["reverse"],
            "supply named first-order responses on this selection")
    original = [dict(index=r["index"], directed=r["directed"], repeat=r["repeat"])
                for g in book["groups"] for r in g["outcomes"]]
    return digest(book), original


def run(root, folder, reference, output):
    rows, _, groups, pin = role_history.inputs(folder, named=True)
    answers = []
    for group in groups:
        if not group["testing"]:
            continue
        with TemporaryDirectory() as work:
            model = Path(work) / "lesson"
            _, ready = role_history.teach(root, rows, group, model, auto=True, reverse=False)
            for i in group["testing"]:
                row = rows[i]
                query = dict(model=model if ready else None, path=row["path"], phrase=row["phrase"])
                pair = {}
                for key, version, expected in zip(("directed", "repeat"), ("parent", "id"), row["files"], strict=True):
                    source = method_history.blob(root / row["project"], row[version], row["path"])
                    require(sha(source.encode()) == expected, "changed file")
                    pair[key] = ask(source=source, **query)
                answers.append(dict(index=i, **pair))
    # The previous outcomes are used for compression only after every reply.
    prior, original = baseline(reference, pin)
    changes = [a for a, b in zip(answers, original, strict=True) if a != b]
    print(write(output, dict(selection=pin, previous=prior, cases=len(answers), complete=digest(answers), changes=changes)))


def grade(folder, reference, submissions, output):
    selection = json.loads((folder / "selection.json").read_bytes())
    pin = digest(selection)
    prior, original = baseline(reference, pin)
    book = json.loads(submissions.read_bytes())
    require(book["selection"] == pin and book["previous"] == prior, "changed inputs")
    keys = [i for g in selection["groups"] for i in g["testing"]]
    require([r["index"] for r in original] == keys and book["cases"] == len(keys), "incomplete sample")
    delta = {row["index"]: row for row in book["changes"]}
    require(len(delta) == len(book["changes"]) and set(delta) <= set(keys), "unexpected index")
    answers = [delta.get(r["index"], r) for r in original]
    require(book["complete"] == digest(answers), "changed responses")
    scores = {key: Counter() for key in ("first", "reviewed")}
    stats = Counter()
    for before, item in zip(original, answers, strict=True):
        row = selection["cases"][item["index"]]
        previous, revised = row["files"]
        for side in ("directed", "repeat"):
            start = {k: v for k, v in item[side].items() if k != "review"}
            stats[side + "_first_differences"] += int(before[side] != start)
            stats[side + "_replies"] += int("review" in item[side])
        query, control = item["directed"], item["repeat"]
        stats["completed_file_changes"] += int(control.get("review", control)["sha256"] != revised)
        for key, reply in (("first", query), ("reviewed", query.get("review", query))):
            observed = reply["sha256"]
            scores[key]["exact"] += int(observed == row["isolated"])
            scores[key]["whole"] += int(observed == revised)
            scores[key]["withheld"] += int(observed == previous)
            scores[key]["different"] += int(observed not in (previous, row["isolated"]))
    print(write(output, dict(answers=digest(book), cases=len(keys), scores=scores, checks=stats)))
    print(stats, scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("reference", type=Path)
    parser.add_argument("submissions", type=Path)
    parser.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.grade:
        grade(args.folder, args.reference, args.submissions, args.grade)
    else:
        run(args.root, args.folder, args.reference, args.submissions)
