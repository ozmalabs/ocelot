"""Replay mixed exercises with at most one reviewed answer on each file.

The teacher can see the completed edits. Only a choice from the observed
alternatives can be sent to the agent, after reloading its saved state.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from domains import code_practice as code
from . import binding_transfer as study, mixed_examples as mixed, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


def roster(folder, method):
    seal = json.loads((folder / method / "submissions.json").read_bytes())
    data = units.checked(folder / "selection.json", seal["selection"])
    for key, record in data["files"].items():
        for task, pin in record["inputs"].items():
            name = f"{key}.{task}"
            item = units.checked(folder / name, pin)
            reply = units.checked(folder / method / name, seal["responses"][name])
            yield name, item, record, reply


def select(item, unit, question, edits, *, given=3):
    """Independent teacher. Identify the call by ordinal in the unedited file."""
    lang = code.LANGUAGE[Path(item["path"]).suffix]
    rows = code.units(item["working"], lang, unit)
    raw, root = code._tree(item["parent"], lang, "parent")
    nodes = list(code._selected(root, unit.split("/")[0]))
    require(len(rows) == len(nodes), "changed observation boundaries")
    index, = [i for i, r in enumerate(rows) if (r.line, r.column) == (question["line"], question["column"])]
    node = nodes[index]
    target = next((i for i, e in enumerate(edits) if e[0] == node.start_byte), None)
    require(target is None or target >= given, "asked about a demonstration")
    expected = raw[node.start_byte:node.end_byte].decode() if target is None else edits[target][2]
    choices = [key for key, value in question["options"].items() if value == expected]
    return (choices[0] if len(choices) == 1 else None), target


def targets(folder, name, item, record, teacher):
    key, task = name.split(".")
    edits = units.checked(folder / f"{key}.held", record["held"])[task]
    if task == "rotate" and teacher != "carry":
        raw, root = code._tree(item["parent"], code.LANGUAGE[Path(item["path"]).suffix], "parent")
        nodes = list(code._selected(root, record["unit"].split("/")[0]))
        require(mixed.rotations(raw, nodes)[2][task] == list(map(tuple, edits)), "different exercise")
        return mixed.rotations(raw, nodes, teacher)[2][task]
    return edits


def review(folder, teacher):
    labels = {}
    for name, item, record, reply in roster(folder, "ask"):
        for question in reply.get("questions", []):
            if "options" in question:
                edits = targets(folder, name, item, record, teacher)
                choice, _ = select(item, record["unit"], question, edits)
                require(name not in labels, "more than one question")
                labels[name] = choice
    print(write(folder / "labels.json", labels))


def respond(folder):
    """Repeat the saved submission with no access to the expected edits."""
    from substrate.world_adapter import WorldAdapter

    labels = json.loads((folder / "labels.json").read_bytes())
    dest = folder / "answered"
    dest.mkdir(mode=0o700)
    replies = {}
    for name, item, record, reply in roster(folder, "ask"):
        if not labels.get(name):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world"
            with closing(WorldAdapter(seeds=())) as agent:
                initial = agent.preview_working_edits(**item, unit=record["unit"])
                require(digest(initial) == digest(reply), "different question")
                agent.save(path)
            with closing(WorldAdapter.load(path)) as agent:
                try:
                    result = agent.answer_working_edit(item["path"], item["working"], reply["request_id"], labels[name])
                except ValueError as exc:
                    result = dict(status="refusal", reason=str(exc), patch="")
                replies[name] = write(dest / name, result)
    print(write(dest / "submissions.json", replies))


def grade(folder, teacher):
    def load(path):
        return json.loads((folder / path).read_bytes())

    def points(response):
        return {(p["line"], p["column"]) for p in response.get("changed_sites", [])}

    labels = load("labels.json")
    answers = load("answered/submissions.json")
    previous = load("after/submissions.json")
    initial = load("ask/submissions.json")
    require(initial["selection"] == previous["selection"], "different selection")
    results, counts = {}, {}
    for name, item, record, reply in roster(folder, "ask"):
        task = name.split(".")[1]
        edits = targets(folder, name, item, record, teacher)
        stats = counts.setdefault(task, Counter())
        raw = item["parent"].encode()
        require(units.replace(raw, edits[:3]) == item["working"].encode(), "changed demonstrations")
        baseline = units.checked(folder / "after" / name, previous["responses"][name])
        require(reply["patch"] == baseline["patch"], "changed a patch before the answer")
        before, total = units.score(raw, study.apply(item, reply), edits, given=3)
        old = points(reply)
        require(len(old) == total and before != "wrong", "check baseline")
        answered = reply
        labelled = set()
        for q in reply.get("questions", []):
            if "options" not in q:
                continue
            choice, target = select(item, record["unit"], q, edits)
            require(labels[name] == choice, "wrong teacher")
            stats[choice or "unanswerable"] += 1
            if choice:
                answered = units.checked(folder / "answered" / name, answers[name])
                if target is not None:
                    labelled.add((q["line"], q["column"]))
                if answered["status"] != "refusal":
                    point = answered["answered_site"]
                    require((q["line"], q["column"], choice) ==
                            (point["line"], point["column"], answered["choice"]), "changed question")
        require(not old & labelled, "teacher answered an already correct prediction")
        actual = study.apply(item, answered)
        after, correct = units.score(raw, actual, edits, given=3)
        new = points(answered) if after != "wrong" else set()
        require(len(new) == correct, "wrong edit count")
        gains, losses = len(new - old - labelled), len(old - new)
        if after == "complete" and labelled and not gains:
            after = "finished_by_teacher"
        stats.update(dict(files=1, remaining=len(edits) - 3, initial=total,
                          answered_sites=len(labelled), shown_in_patch=len(labelled & new),
                          additional=gains, lost=losses, independent=len(new - labelled),
                          refused=int(answered["status"] == "refusal")))
        stats["initial_" + before] += 1
        stats[after] += 1
        results[name] = [before, after, gains, losses, study.sha(actual.encode())]
    require(set(answers) == {k for k, v in labels.items() if v is not None}, "wrong answer set")
    print(write(folder / "comparison.json", dict(
        submissions={m: study.sha((folder / m / "submissions.json").read_bytes())
                     for m in ("ask", "answered", "after")},
        selection=initial["selection"], seed=initial["seed"], previous=previous["seed"],
        teacher=teacher, counts=counts, labels=study.sha((folder / "labels.json").read_bytes()), outcomes=digest(results))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("ask", "review", "respond", "grade"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--teacher", choices=("carry", "fixed", "keep"), default="carry")
    args = parser.parse_args()
    if args.teacher != "carry" and args.operation not in ("review", "grade"):
        parser.error("only the reviewer and scorer can see the intended result")
    if args.operation == "ask":
        mixed.submit(args.folder, "ask")
    elif args.operation == "review":
        review(args.folder, args.teacher)
    elif args.operation == "respond":
        respond(args.folder)
    else:
        grade(args.folder, args.teacher)
