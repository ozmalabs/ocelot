"""Measure one answer and a full list of positions on the same frozen input batch."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from . import substitution_history as one, two_substitutions as two
from .forward_history import read
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


MODES = ("first", "guided")


def ask(folder, mode):
    selection = two.manifest(folder)
    rows = {}
    with TemporaryDirectory() as tmp:
        sessions = Path(tmp)
        training = two.teach(sessions)
        for key, entry in selection["cases"].items():
            data = read(folder / "inputs", key, entry["inputs"])
            counts = read(folder / "counts", key, entry["counts"]) if mode == "guided" else None
            rows[key] = two.try_edits(sessions, entry["language"], data, counts, phrase=True, trace=True)
    print(write(folder / f"{mode}-questions.json",
                dict(selection=digest(selection), training=digest(training), cases=rows)))


def first_answer(question, locations):
    """Simulate a teacher who knows the intended positions, in original source order."""
    offered = [(str(p["line"]), str(p["column"]) if "column" in p else "") for p in question["sites"]]
    for location in locations:
        line, _, column = location.partition(":")
        if (line, column) in offered:
            return [location]
        if (line, "") in offered:
            return [line]
    return []


def review_answer(row, sites):
    # Confirm only a specific candidate, never a location where the
    # proposed result already exists. The study uses one input file.
    holds = row.get("review", ())
    if len(holds) != 1 or len(holds[0]["candidates"]) != 1:
        return
    candidate, = holds[0]["candidates"]
    if set(candidate) != {"line", "column"}:
        return
    site = f"{candidate['line']}:{candidate['column']}"
    return site if site in sites else None


def compare(batch, previous, selection):
    require(batch["selection"] == previous["selection"] == digest(selection)
            and set(batch["cases"]) == set(selection["cases"]) == set(previous["cases"])
            and batch["training"] == digest(previous["training"]), "different questions or training")
    for key, row in batch["cases"].items():
        base = {k: v for k, v in row.items() if k not in ("question", "positions", "review")}
        require(base == previous["cases"][key]["phrase"], "initial measurements changed")
        question = row.get("question")
        require(bool(question) == (row["status"] == "ambiguous"), "missing or unexpected question")
        if question:
            require(question["total"] > 1 and all(0 < p["support"] < question["total"]
                                                  for p in question["sites"]), "uninformative address")


def score(row, parent, desired, expected):
    positions = set(row.get("positions", ()))
    missing, extra = len(expected - positions), len(positions - expected)
    outcome = two.result(parent, desired, row["after"])
    require((outcome == "exact") == (missing == extra == 0), "bytes and changed positions disagree")
    return dict(status=row["status"], runs=row["runs"], outcome=outcome, missing=missing, extra=extra,
                question=row.get("question"), **({"review": row["review"]} if row.get("review") else {}))


def answer(folder, previous):
    selection = two.manifest(folder)
    batches = {}
    for mode in MODES:
        batch = json.loads((folder / f"{mode}-questions.json").read_bytes())
        original = json.loads((previous / f"{mode}.json").read_bytes())
        compare(batch, original, selection)
        batches[mode] = batch

    # Only now read the original changes to simulate an instructor.
    rows = {}
    with TemporaryDirectory() as tmp:
        sessions = Path(tmp)
        training = digest(two.teach(sessions))
        require(all(batch["training"] == training for batch in batches.values()), "lessons changed")
        for key, entry in selection["cases"].items():
            data = read(folder / "inputs", key, entry["inputs"])
            counts = read(folder / "counts", key, entry["counts"])
            target = read(previous / "targets", key, entry["targets"])
            lang = entry["language"]
            require(digest(two.match(data["working"], target, lang)) == digest([data["words"], counts]),
                    "different task")
            sites = [loc for _, loc, _ in one.changes(data["working"], target, lang)]
            expected = set(sites)
            parent, desired = [two.study.sha(text.encode()) for text in (data["working"], target)]
            row = rows[key] = dict(project=entry["project"], exposure=entry["exposure"], sites=len(sites))
            for mode, batch in batches.items():
                before = batch["cases"][key]
                condition = row[mode] = dict(initial=score(before, parent, desired, expected))
                args = sessions, lang, data, counts if mode == "guided" else None
                if before.get("review"):
                    points, replies = [], []
                    current = before
                    # Up to one existing-result question per step.
                    for _ in range(2):
                        point = review_answer(current, expected)
                        if point is None or point in points:
                            break
                        points.append(point)
                        current = two.try_edits(*args, phrase=True, target_sites=points, trace=True)
                        repeat = two.try_edits(*args, phrase=True, target_sites=points, completed=target)
                        replies.append(dict(given=list(points), repeat=repeat["after"] != desired,
                                            **score(current, parent, desired, expected)))
                    condition["reviewed"] = replies
                if not (question := before.get("question")):
                    continue
                offered = dict(one=first_answer(question, sites), all=sites if len(sites) <= 6 else [])
                for label, points in offered.items():
                    if not points:
                        continue
                    reply = two.try_edits(*args, phrase=True, target_sites=points, trace=True)
                    require(reply.get("probes", reply["observations"]) == before["observations"],
                            "answer changed the measured alternatives")
                    repeat = two.try_edits(*args, phrase=True, target_sites=points, completed=target)
                    condition[label] = dict(given=points, repeat=repeat["after"] != desired,
                                            **score(reply, parent, desired, expected))
    print(write(folder / "answers.json", dict(selection=digest(selection), training=training,
                                               questions={m: digest(v) for m, v in batches.items()}, cases=rows)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--ask", choices=MODES)
    actions.add_argument("--answer", type=Path, metavar="PREVIOUS")
    args = parser.parse_args()
    if args.ask:
        ask(args.folder, args.ask)
    else:
        answer(args.folder, args.answer)


if __name__ == "__main__":
    main()
