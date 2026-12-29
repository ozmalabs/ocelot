"""Offline selection of calls or records in files with unrelated changes."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path

from domains import code_practice as code
from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history, worked_inputs as worked
from .transfer.inputs import digest, git, version

RECORDS = {"python": "dictionary/pair", "javascript": "object/pair",
           "rust": "struct_expression/field_initializer_list"}


def source(repo, revision, path, language):
    info = git(repo, "ls-tree", "-l", revision, "--", path).split()
    if (len(info) != 5 or info[0] not in {"100644", "100755"} or info[1] != "blob"
            or int(info[3]) > worked.MAX_SIZE or info[4] != path):
        raise ValueError("size or mode")
    return code._tree(version(repo, revision, path), language, "inventory")


def scoped(old, new, kind):
    a, b = [list(code._selected(node, kind)) for node in (old, new)]
    if len(a) != len(b) or any(x.parent.type != y.parent.type for x, y in zip(a, b)):
        return []
    return [(x.start_byte, x.end_byte, y.text.decode()) for x, y in zip(a, b) if x.text != y.text]


def select(siblings, output):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    files = {"development": {}, "review": {}}
    for part in files:
        (output / part).mkdir(mode=0o700)
    prior = history.prior("c93f33fb")
    counts, seen = {}, set()
    for project, tip in sorted(study.TIPS.items()):
        repo = siblings / project
        tally = counts[project] = Counter()
        commits = set()
        for row in units.inventory(repo, tip, "recorded"):
            if min(tally["changed"], tally["control"]) >= 40:
                break
            rev, path = row["id"], row["path"]
            if rev in commits:
                continue
            language = code.LANGUAGE[Path(path).suffix]
            tally["inspected"] += 1
            try:
                raw, old = source(repo, row["parent"], path, language)
                updated, new = source(repo, rev, path, language)
            except ValueError:
                tally["unusable"] += 1
                continue
            views = (units.UNITS[language], RECORDS[language])
            for unit in sorted(views, key=lambda view: digest([row, view])):
                edits = scoped(old, new, unit.split("/")[0])
                if not 2 <= len(edits) <= 64:
                    continue
                if any(history.outside(s) or history.outside(raw[i:j].decode()) for i, j, s in edits):
                    continue
                working, expected = units.replace(raw, edits[:2]), units.replace(raw, edits)
                group = "control" if working == expected else "changed"
                pair = (study.sha(raw), study.sha(expected))
                if expected == updated or pair in seen or tally[group] >= 40:
                    continue
                try:
                    code._tree(working.decode(), language, "examples")
                    code._tree(expected.decode(), language, "target")
                except ValueError:
                    continue
                seen.add(pair)
                commits.add(rev)
                tally[group] += 1
                part = "review" if rev not in prior and digest(rev)[0] in "012345" else "development"
                pin = digest([project, row, unit])
                folder = output / part
                item = dict(path=path, parent=raw.decode(), working=working.decode())
                before = write(folder / f"{pin}.json", item)
                after = write(folder / f"{pin}.held", edits)
                files[part][pin] = dict(project=project, revision=rev, unit=unit, group=group,
                                        input=before, held=after, overlap=rev in prior)
                break
        print(project, dict(tally), flush=True)
    for part, entries in files.items():
        manifest = dict(mode=part, files=entries, counts=counts, tips=study.TIPS)
        print(part, len(entries), write(output / part / "selection.json", manifest))


def answer(item, entry, reply, edits, question, first):
    """Supply exactly one review label. The teacher alone sees the held edits."""
    from substrate.world_adapter import WorldAdapter

    def site(row):
        return f"{row.line}:{row.column}"

    def view(text):
        return code.units(text, language, entry["unit"])

    language = code.LANGUAGE[Path(item["path"]).suffix]
    shown = reply["given_sites"]
    rows = view(item["working"])
    order = [(x.line, x.column) for x in rows]
    given = [(x["line"], x["column"]) for x in shown]
    anchor = order.index((question["like"]["line"], question["like"]["column"]))
    point = ((next(x for x in order if x not in given)) if first else
             (question["line"], question["column"]))
    target = order.index(point)

    raw, tree = code._tree(item["parent"], language, "parent")
    nodes = list(code._selected(tree, entry["unit"].split("/")[0]))
    require(len(rows) == len(nodes), "changed observation boundaries")
    event = next((e for e in edits if e[0] == nodes[target].start_byte), None)
    args, count = dict(item), 2
    if event:
        count = 3
        edits = edits[:2] + [event] + [e for e in edits[2:] if e != event]
        args["working"] = units.replace(raw, edits[:count]).decode()
        marked = view(args["working"])
        args["teach_sites"] = [site(marked[i]) for i in (anchor, target)]
    elif sum(x.line == point[0] for x in rows) == 1:
        args["keep_lines"] = [point[0]]
    else:
        return "unaddressable", 0, len(edits) - count
    if count == len(edits) and event:
        return "finished_by_teacher", 0, 0
    with closing(WorldAdapter(seeds=())) as agent:
        try:
            proposal = agent.preview_working_edits(**args, unit=entry["unit"])
        except ValueError:
            return "refused", 0, len(edits) - count
    actual = study.apply(args, proposal)
    status, correct = units.score(raw, actual, edits, given=count)
    return status, correct, len(edits) - count


def follow(folder, output):
    seal = (folder / "submissions.json").read_bytes()
    manifest = json.loads(seal)
    require(not manifest.get("terminals"), "answer uses the original syntax view")
    data = units.checked(folder / "selection.json", manifest["selection"])
    results = {}
    for key, entry in data["files"].items():
        reply = units.checked(folder / f"{key}.syntax", manifest["responses"][key]["syntax"])
        questions = [q for q in reply.get("questions", []) if "like" in q]
        if not questions:
            continue
        item = units.checked(folder / f"{key}.json", entry["input"])
        edits = units.checked(folder / f"{key}.held", entry["held"])
        results[key] = dict(group=entry["group"], **{
            label: answer(item, entry, reply, edits, questions[0], label == "first")
            for label in ("first", "suggested")})
    print(write(output, dict(submissions=study.sha(seal), outcomes=results)))


def check_choice(agent, item, unit, edits, reply, question):
    """Score an answered question separately from the three-example exercise."""
    from tempfile import TemporaryDirectory
    from substrate.world_adapter import WorldAdapter
    from .edit_questions import select

    choice, target = select(item, unit, question, edits)
    if choice is None:
        return {"status": "no_answer"}
    with TemporaryDirectory() as tmp:
        saved = Path(tmp) / "session"
        agent.save(saved)
        with closing(WorldAdapter.load(saved)) as restored:
            try:
                result = restored.answer_working_edit(item["path"], item["working"], reply["request_id"], choice)
            except ValueError:
                return {"choice": choice, "status": "refusal"}
    after = study.apply(item, result)
    decision, correct = units.score(item["parent"].encode(), after, edits, given=3)
    before = {(p["line"], p["column"]) for p in reply["changed_sites"]}
    visible = {(p["line"], p["column"]) for p in result["changed_sites"]}
    taught = {(question["line"], question["column"])} if target is not None else set()
    if decision == "wrong":
        return {"choice": choice, "status": decision}
    require(len(visible) == correct and not before & taught, "ambiguous site count")
    return dict(choice=choice, status=decision, displayed=len(taught & visible), new=len(visible - before - taught),
                lost=len(before - visible), result=study.sha(after.encode()))


def third_example(folder, output):
    """Compare all vs last two lessons in the identical three-edit file."""
    from substrate.world_adapter import WorldAdapter
    pins, counts, results, choices = {}, {}, {}, {}
    for part in ("development", "review"):
        root = folder / part
        manifest = (root / "selection.json").read_bytes()
        pins[part] = study.sha(manifest)
        for key, entry in json.loads(manifest)["files"].items():
            if entry["group"] != "changed":
                continue
            require(key not in results, "repeated selection")
            item = units.checked(root / f"{key}.json", entry["input"])
            edits = units.checked(root / f"{key}.held", entry["held"])
            raw = item["parent"].encode()
            require(len(edits) >= 3 and units.replace(raw, edits[:2]) == item["working"].encode(),
                    "changed demonstrations")
            item["working"] = units.replace(raw, edits[:3]).decode()
            language = code.LANGUAGE[Path(item["path"]).suffix]
            kind = entry["unit"].split("/")[0]
            _, tree = code._tree(item["parent"], language, "original")
            indices = {n.start_byte: i for i, n in enumerate(code._selected(tree, kind))}
            group = "control" if len(edits) == 3 else "changed"
            scores = counts.setdefault(group, {})
            results[key] = dict(group=group, remaining=len(edits) - 3)
            for view, unit in (("syntax", entry["unit"]), ("tokens", kind + "/*")):
                for policy in ("all", "last"):
                    label = view + "_" + policy
                    with closing(WorldAdapter(seeds=())) as agent:
                        try:
                            rows = code.units(item["working"], language, unit)
                            require(len(rows) == len(indices), "different number of observations")
                            sites = [f"{r.line}:{r.column}" for r in
                                     (rows[indices[start]] for start, _, _ in edits[1:3])]
                            reply = agent.preview_working_edits(**item, unit=unit,
                                teach_sites=sites if policy == "last" else ())
                        except ValueError:
                            reply = dict(status="refusal", patch="")
                        for question in reply.get("questions", []):
                            if "options" in question:
                                choices.setdefault(key, {})[label] = check_choice(
                                    agent, item, unit, edits, reply, question)
                    actual = study.apply(item, reply)
                    decision, correct = units.score(raw, actual, edits, given=3)
                    scores.setdefault(label, Counter()).update({
                        decision: 1, "files": 1, "correct": correct, "remaining": len(edits) - 3,
                        "refusal": int(reply["status"] == "refusal"), "questions": len(reply.get("questions", ()))})
                    results[key][label] = [decision, correct, study.sha(actual.encode())]
    print(write(output, dict(selections=pins, counts=counts, outcomes=digest(results), choices=choices)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--answer", type=Path, metavar="SUBMISSIONS")
    mode.add_argument("--third", type=Path, metavar="SELECTION")
    args = parser.parse_args()
    if args.answer:
        follow(args.answer, args.output)
    elif args.third:
        third_example(args.third, args.output)
    else:
        select(args.siblings, args.output)
