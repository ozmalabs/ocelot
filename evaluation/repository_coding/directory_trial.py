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



def continuation(path, original, preview):
    """Apply the sealed prediction first. Neither input contains the historical result."""
    from .binding_transfer import apply

    require(preview["after"].keys() == {path}, "wrong first patch")
    start = dict(preview, before=study.sha(original.encode()), after=preview["after"][path])
    working = apply(dict(path=path, working=original), start)
    return ask_about_rows(path, original, working)


def ask_about_rows(path, original, working):
    from contextlib import closing

    from substrate.world_adapter import WorldAdapter

    from .binding_transfer import apply

    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "question"
        with closing(WorldAdapter(seeds=())) as world:
            try:
                request = world.preview_working_edits(path, working, parent=original, follow_rows=True)
            except ValueError as exc:
                return dict(pattern="refused", reason=str(exc))
            result = dict(pattern=request["pattern"], questions=len(request["questions"]))
            require(not request["patch"] and request["before"] == request["after"] == study.sha(working.encode()),
                    "unconfirmed follow-up")
            if not request["questions"]:
                return result
            require(len(request["questions"]) == 1 and "use" in request["questions"][0]["options"],
                    "unexpected follow-up question")
            world.save(state)
        with closing(WorldAdapter.load(state)) as again:
            answer = again.answer_working_edit(path, working, request["request_id"], "use")
            require(answer["status"] == "preview" and answer["patch"], "no follow-up")
            final = apply(dict(path=path, working=working), answer)
            repeated = again.preview_working_edits(path, final, parent=original, follow_rows=True)
            return dict(result, evidence=request["correspondence"], patch=answer["patch"],
                        after={path: answer["after"]}, repeated=bool(repeated["patch"] or repeated["questions"]))


def patches(row):
    for path, reply in row["pages"].items():
        current = reply.get("accepted", reply)
        if current.get("patch"):
            yield path, current


def follow(folder, previous, output):
    """Try every nonempty sealed patch, including controls and complete predictions."""
    tasks = study.read(folder / "inputs.json")
    earlier = study.read(previous / "seal.json")
    require(digest(tasks) == earlier["inputs"] and tasks.keys() == earlier["reports"].keys(), "wrong seal")
    output.mkdir(mode=0o700)
    reports = {}
    for name, fingerprint in tasks.items():
        require(study.sha((folder / name).read_bytes()) == fingerprint, "changed input")
        require(study.sha((previous / name).read_bytes()) == earlier["reports"][name], "changed prediction")
        item, row = study.read(folder / name), study.read(previous / name)
        answers = {p: continuation(p, item["inputs"][p], result) for p, result in patches(row)}
        reports[name] = write(output / name, answers)
    print(write(output / "seal.json", dict(previous=digest(earlier), reports=reports)))


def count(bucket, item, key, row, pair, desired, following=None):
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
        methods = [("text", row["text"].get("after", {})), ("pair", pair),
                   ("single", reply.get("after", {})), ("answered", result.get("after", {}))]
        if following is not None:
            next_reply = following.get(path, {})
            methods.append(("continued", next_reply.get("after", result.get("after", {}))))
            if next_reply:
                sequence = bucket["follow_target" if goal else "follow_control"]
                sequence["attempts"] += 1
                sequence[next_reply["pattern"]] += 1
                sequence["questions"] += next_reply.get("questions", 0)
                sequence["answers"] += int("after" in next_reply)
                sequence["repeated"] += int(next_reply.get("repeated", False))
                if "evidence" in next_reply:
                    sequence[f"pairs_{next_reply['evidence']['pairs']}"] += 1
        for method, answers in methods:
            totals = bucket[method]
            predicted = answers.get(path, old)
            if goal:
                totals["targets"] += 1
                totals["exact" if predicted == desired else "miss" if predicted == old else "wrong"] += 1
            else:
                totals["controls"] += 1
                totals["unwanted"] += int(predicted != old)


def grade(siblings, history, paired, folder, output, *, rows=None):
    tasks = study.read(folder / "inputs.json")
    seal = study.read(output / "seal.json")
    original = study.read(history / "inputs.json")
    two = study.read(paired / "seal.json")
    require(digest(original) == two["inputs"], "wrong directory comparison")
    require(digest(tasks) == seal["inputs"] and tasks.keys() == seal["reports"].keys(), "wrong seal")
    if rows is not None:
        extra = study.read(rows / "seal.json")
        require(extra["previous"] == digest(seal) and extra["reports"].keys() == tasks.keys(),
                "wrong follow-up seal")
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
            row = study.read(output / index)
            following = None
            if rows is not None:
                require(study.sha((rows / index).read_bytes()) == extra["reports"][index], "changed follow-up")
                following = study.read(rows / index)
                require(following.keys() == dict(patches(row)).keys(), "missing or extra follow-up")
            count(results["marked" if marked else "unmarked"], item, key, row, pairs, desired, following)
            seen.add(index)
    require(seen == tasks.keys(), "unexpected demonstration")
    report = dict(inputs=seal["inputs"], predictions=digest(seal), comparison=digest(two), results=results)
    if rows is not None:
        report["follow"] = digest(extra)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    for op in (select, submit):
        cmd = sub.add_parser(op.__name__)
        cmd.add_argument("folder", type=Path)
        cmd.add_argument("output", type=Path)
    cmd = sub.add_parser("follow")
    for name in ("folder", "previous", "output"):
        cmd.add_argument(name, type=Path)
    cmd = sub.add_parser("grade")
    cmd.add_argument("--rows", type=Path)
    for name in ("siblings", "history", "paired", "folder", "output", "report"):
        cmd.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.stage == "grade":
        report = grade(args.siblings, args.history, args.paired, args.folder, args.output, rows=args.rows)
        print(write(args.report, report))
    elif args.stage == "follow":
        follow(args.folder, args.previous, args.output)
    else:
        (select if args.stage == "select" else submit)(args.folder, args.output)


if __name__ == "__main__":
    main()
