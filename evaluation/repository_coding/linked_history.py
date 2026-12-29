"""Apply the same six demonstrations across histories before grading any destinations."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from . import binding_transfer as study, branch_history, linked_edits, second_example, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, version

TIP = "da1aafca3ea072a372aea0c44c4f9b3bc1e7163e"


def cases(first, branch, repo):
    sources = json.loads((study.REPORT / "branch-history.json").read_bytes())
    original = json.loads((study.REPORT / "single-first.json").read_bytes())
    shown = tuple(linked_edits.EXAMPLES)
    for folder, record, group in [(first, original, "first"), (branch, sources, "branch")]:
        roster = units.checked(folder / "selection.json", record["selection"])
        for key, row in roster.items():
            if row["unit"] or sources["sources"].get(key, {}).get("revision", "").startswith(shown):
                continue
            item = units.checked(folder / (key + ".json"), row["input"])
            yield key, group, item, (folder / (key + ".held"), row["held"])

    span = study.TIPS["ozma"] + ".." + TIP
    rows, counts = study.worked.inventory(repo, span, set(), branch_history.SIZES, branches=True)
    require(sum(counts.values()) == 7, "changed Ozma history")
    for row in rows:
        result = study.worked.load(repo, row, branch_history.SIZES, adjacent=True)
        if isinstance(result, str):
            continue
        shown, expected = result
        parent = shown["source"]
        edit = (shown["line"], shown["old"], shown["new"])
        item = dict(path=row["path"], parent=parent, working=study.teach(parent, [edit]))
        yield digest([row["id"], row["path"]]), "later", item, (row["id"], expected)


def demonstrate(branch, state):
    from substrate.world_adapter import WorldAdapter

    manifest = json.loads((study.REPORT / "branch-history.json").read_bytes())
    roster = units.checked(branch / "selection.json", manifest["selection"])
    taught = {}
    with closing(WorldAdapter(seeds=())) as agent:
        for label, (_, _, text) in linked_edits.EXAMPLES.items():
            key, = [k for k, r in manifest["sources"].items() if r["revision"].startswith(label)]
            row = units.checked(branch / (key + ".json"), roster[key]["input"])
            old, new, flags = linked_edits.example(text)
            flags = list(map(str, flags))
            result = agent.preview_working_edits("sample" + Path(row["path"]).suffix, new, parent=old,
                                                 teach_pairs=[flags[1:3], flags[4:6]])
            require(result["pattern"] == "supported" and not result["patch"], "failed lesson")
            taught[result["lesson_ids"][0]] = label
        agent.save(state)
    return taught


def proposals(state, item, labels):
    from substrate.world_adapter import WorldAdapter

    edit, = study.worked.pairs(item["parent"], item["working"], (1,), adjacent=True)

    def query(sites):
        with closing(WorldAdapter.load(state)) as agent:
            try:
                return agent.preview_working_edits(**item, follow_site=str(edit[0]), target_sites=list(map(str, sites)))
            except ValueError:
                return {"status": "refusal", "patch": ""}

    asked = query([])
    require(not asked["patch"], "patch without a destination")
    sites = [p["line"] for q in asked.get("questions", []) for p in q.get("candidates", [])]
    answers = []
    for start in range(0, len(sites), 64):
        requested = sites[start:start + 64]
        reply = query(requested)
        require(set(reply.get("changed", [])) <= set(requested), "unrequested destination")
        answers.append(reply)
    return dict(asked=asked, matches=[labels[k] for k in asked.get("lesson_ids", [])], sites=sites, answers=answers)


def submit(folder, first, branch, repo):
    from substrate.world_adapter import WorldAdapter

    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    receipts, totals = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "agent"
        labels = demonstrate(branch, state)
        for key, group, item, _ in cases(first, branch, repo):
            result = proposals(state, item, labels)
            if group == "later":
                with closing(WorldAdapter(seeds=())) as agent:
                    result["single"] = second_example.exercise(agent, item, None)
            receipts[key] = write(folder / (key + ".json"), dict(input=digest(item), **result))
            count = totals.setdefault(group, Counter())
            count["files"] += 1
            count["matches"] += bool(result["matches"])
            count["questions"] += bool(result["sites"])
            count["sites"] += len(result["sites"])
            count["refused"] += result["asked"]["status"] == "refusal"
            count["single_questions"] += bool(result.get("single", {}).get("questions"))
    print(write(folder / "responses.json", receipts))
    print(write(folder / "summary.json", dict(tip=TIP, submissions=digest(receipts), counts=totals)))
    print(totals)


def grade(folder, first, branch, repo):
    pins = json.loads((folder / "responses.json").read_bytes())
    summary = json.loads((folder / "summary.json").read_bytes())
    require(summary["submissions"] == digest(pins) and summary["tip"] == TIP, "different submission")
    totals = {}
    for key, group, item, (source, expected) in cases(first, branch, repo):
        row = units.checked(folder / (key + ".json"), pins.pop(key))
        require(digest(item) == row["input"], "changed query")
        if group == "later":
            target = version(repo, source, item["path"])
            require(study.sha(target.encode()) == expected, "different Ozma revision")
        else:
            target = units.checked(source, expected)
        working = item["working"].split("\n")
        required = {i for i, (a, b) in enumerate(zip(working, target.split("\n"), strict=True), 1) if a != b}
        found, errors, seen = set(), set(), set()
        for reply in row["answers"]:
            output = study.apply(item, reply).split("\n")
            changed = {i for i, (a, b) in enumerate(zip(working, output, strict=True), 1) if a != b}
            require(not seen.intersection(changed) and changed <= set(row["sites"]), "bad patch scope")
            seen.update(changed)
            for i in changed:
                (found if output[i-1] == target.split("\n")[i-1] else errors).add(i)
        count = totals.setdefault(group + ("_changes" if required else "_controls"), Counter())
        count["files"] += 1
        count["matched"] += bool(row["matches"])
        count["remaining"] += len(required)
        count["offered"] += len(required.intersection(row["sites"]))
        count["extra_sites"] += len(set(row["sites"]).difference(required))
        count["correct"] += len(found)
        count["wrong"] += len(errors)
        count["complete"] += bool(required and found == required and not errors)
    require(not pins, "extra submissions")
    print(write(folder / "grade.json", dict(submissions=summary["submissions"], groups=totals)))
    print(totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("branch", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ozma", type=Path, default=Path("../ozma"))
    parser.add_argument("--grade", action="store_true")
    args = parser.parse_args()
    (grade if args.grade else submit)(args.output, args.first, args.branch, args.ozma)
