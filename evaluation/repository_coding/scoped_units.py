"""Offline selection of calls or records in files with unrelated changes."""
from __future__ import annotations

import argparse
from collections import Counter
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
    from contextlib import closing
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
    import json
    seal = (folder / "submissions.json").read_bytes()
    manifest = json.loads(seal)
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--answer", type=Path, metavar="SUBMISSIONS")
    args = parser.parse_args()
    if args.answer:
        follow(args.answer, args.output)
    else:
        select(args.siblings, args.output)
