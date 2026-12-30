"""One demonstrated file, a separately named target and one optional answer."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path
import tempfile

from . import directory_history as study
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, version


def chosen(key):
    rest = set(key["inputs"]) - set(key["goals"]) - set(key["other"])
    return sorted([min(key["goals"])] + ([min(rest)] if rest else []))


def select(folder, output):
    """Remove the grading information before requesting any predictions."""
    keys, tasks = (study.read(folder / name) for name in ("keys.json", "inputs.json"))
    output.mkdir(mode=0o700)
    examples = {}
    for name, key in keys.items():
        if key["part"] != "earlier":
            continue
        require(name == digest([key["project"], key["id"], key["demos"]]), "wrong key")
        require(study.sha((folder / name).read_bytes()) == tasks[name], "changed example")
        item = study.read(folder / name)
        if "exclude" in item:
            continue
        for path in key["demos"]:
            trial = dict(before={path: item["before"][path]}, after={path: item["after"][path]},
                         inputs={p: item["inputs"][p] for p in chosen(key)})
            index = digest([name, path])
            examples[index] = write(output / index, trial)
    print(write(output / "inputs.json", examples))


def exercise(item):
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "one"
        taught = study.isolated(state, "within", item["after"], before=item["before"])
        pages = {}
        if lessons := taught.get("lessons"):
            for path, text in item["inputs"].items():
                pages[path] = study.isolated(state, "within", {path: text}, lessons=lessons, trial=True)
        return dict(teaching=taught, pages=pages, text=study.literal(item))


def submit(folder, output):
    tasks = study.read(folder / "inputs.json")
    output.mkdir(mode=0o700)
    reports = {}
    for i, (name, fingerprint) in enumerate(tasks.items(), start=1):
        require(study.sha((folder / name).read_bytes()) == fingerprint, "changed input")
        reports[name] = write(output / name, exercise(study.read(folder / name)))
        print(f"{i}/{len(tasks)}", flush=True)
    print(write(output / "seal.json", dict(inputs=digest(tasks), reports=reports)))



def count(bucket, item, key, row, pair, desired):
    """Each demonstration has its own denominator, including the two-file comparison."""
    bucket["teaching"][row["teaching"].get("pattern", row["teaching"]["status"])] += 1
    target = min(key["goals"])
    require(not (row["pages"].keys() - set(item["inputs"])), "unexpected path")
    if row["teaching"].get("lessons"):
        require(row["pages"].keys() == item["inputs"].keys(), "missing prediction")
    for path, source in item["inputs"].items():
        old = study.sha(source.encode())
        goal = path == target
        require(not goal or old != desired, "unchanged edit")
        reply = row["pages"].get(path, {})
        result = reply.get("accepted", reply)
        inputs = bucket["target" if goal else "control"]
        inputs["requests"] += 1
        inputs["questions"] += reply.get("questions", 0)
        inputs["answers"] += int("accepted" in reply)
        inputs[reply.get("status", "no_lesson")] += 1
        for method, answers in [("text", row["text"].get("after", {})), ("pair", pair),
                                ("single", reply.get("after", {})), ("answered", result.get("after", {}))]:
            totals = bucket[method]
            predicted = answers.get(path, old)
            if goal:
                totals["targets"] += 1
                totals["exact" if predicted == desired else "miss" if predicted == old else "wrong"] += 1
            else:
                totals["controls"] += 1
                totals["unwanted"] += int(predicted != old)


def grade(siblings, history, paired, folder, output):
    tasks = study.read(folder / "inputs.json")
    seal = study.read(output / "seal.json")
    original = study.read(history / "inputs.json")
    two = study.read(paired / "seal.json")
    require(digest(original) == two["inputs"], "wrong directory comparison")
    require(digest(tasks) == seal["inputs"] and tasks.keys() == seal["reports"].keys(), "wrong seal")
    results = defaultdict(lambda: defaultdict(Counter))
    seen = set()
    for name, key in study.read(history / "keys.json").items():
        if key["part"] != "earlier":
            continue
        require(name == digest([key["project"], key["id"], key["demos"]]), "wrong key")
        require(study.sha((history / name).read_bytes()) == original[name], "changed source")
        group = study.read(history / name)
        if "exclude" in group:
            continue
        require(study.sha((paired / name).read_bytes()) == two["reports"][name], "changed comparison")
        pairs = study.predictions("within", study.read(paired / name)["within"], False)[0]
        desired = study.sha(version(siblings / key["project"], key["id"], min(key["goals"])).encode())
        header = group["before"][key["demos"][0]][:512].lower()
        marked = any(word in header for word in ("generated by", "auto-generated", "do not edit"))
        for path in key["demos"]:
            index = digest([name, path])
            require(study.sha((folder / index).read_bytes()) == tasks[index], "changed input")
            require(study.sha((output / index).read_bytes()) == seal["reports"][index], "changed prediction")
            item = study.read(folder / index)
            require(item == dict(before={path: group["before"][path]}, after={path: group["after"][path]},
                                 inputs={p: group["inputs"][p] for p in chosen(key)}), "wrong selection")
            count(results["marked" if marked else "unmarked"], item, key, study.read(output / index), pairs, desired)
            seen.add(index)
    require(seen == tasks.keys(), "unexpected demonstration")
    return dict(inputs=seal["inputs"], predictions=digest(seal), comparison=digest(two), results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    for op in (select, submit):
        cmd = sub.add_parser(op.__name__)
        cmd.add_argument("folder", type=Path)
        cmd.add_argument("output", type=Path)
    cmd = sub.add_parser("grade")
    for name in ("siblings", "history", "paired", "folder", "output", "report"):
        cmd.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.stage == "grade":
        report = grade(args.siblings, args.history, args.paired, args.folder, args.output)
        print(write(args.report, report))
    else:
        (select if args.stage == "select" else submit)(args.folder, args.output)


if __name__ == "__main__":
    main()
