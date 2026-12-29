"""Give one comparison to a second lesson in the same restored agent."""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from contextlib import closing
from itertools import combinations
import json
from pathlib import Path
import subprocess
import tempfile

from substrate.world_adapter import WorldAdapter
from .comparison_history import TIPS, comparison, digest, require, span, teach, write


def apply(root, source, patch):
    if not patch:
        return source
    path = root / "unit.py"
    path.write_bytes(source.encode())
    subprocess.run(["git", "apply", "--no-index", "-"], cwd=root, check=True,
                   input=patch.encode(), timeout=15)
    return path.read_bytes().decode()


def change(source, items):
    raw = source.encode()
    for item in sorted(items, key=lambda i: i["start"], reverse=True):
        raw = raw[:item["start"]] + item["desired"].encode() + raw[item["end"]:]
    return raw.decode()


def repeat(source, first):
    # Literal baseline. Touch only complete assertions of this operator
    # and right-hand integer. Ignore the expression being measured.
    old = source.encode()[first["start"]:first["end"]].decode()
    key = comparison(ast.parse(old, mode="eval").body)
    op, n = comparison(ast.parse(first["desired"], mode="eval").body)
    require(op == key[0], "operator change")
    edits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assert):
            try:
                if comparison(node.test) == key:
                    i, j = span(source, node.test.comparators[0])
                    edits.append(dict(start=i, end=j, desired=str(n)))
            except ValueError:
                continue
    return change(source, edits)


def review(question, items):
    options = question.get("options", {})
    if set(options) != {"keep", "use"} or not question.get("trial"):
        return None, None
    original = items[0]["before"]
    matches = []
    for item in items[1:]:
        old = original.encode()[item["start"]:item["end"]].decode()
        line = original.encode()[:item["start"]].count(b"\n") + 1
        column = item["start"] - original.encode().rfind(b"\n", 0, item["start"])
        if question["line"] == line and question.get("column", column) == column:
            matches.append((item, old))
    if not matches:
        return "keep", None
    if len(matches) == 1:
        item, old = matches[0]
        if options == dict(keep=old, use=item["desired"]):
            return "use", item
    return None, None


def trial(root, items, address, unit):
    first = items[0]
    before = first["before"]
    require(all(r["before"] == before for r in items) and len(items) <= 8, "unexpected file")
    expected = change(before, items)
    op, n = comparison(ast.parse(first["desired"], mode="eval").body)
    prompt = dict(name="fits", parameters=["reading"], predicate=True, threshold=True, examples=first["examples"])
    target = dict(path="unit.py", working=before, target_site=address)
    first_edit = teach(root, prompt, target, lambda p: op(p["reading"], n))
    working = apply(root, before, first_edit["patch"])
    require(working == first["isolated"] and not first_edit["answers"], "changed first edit")
    checkpoint = root / "study"
    with closing(WorldAdapter.load(checkpoint)) as agent:
        reply = agent.preview_working_edits("unit.py", working, parent=before, unit=unit)
        agent.save(checkpoint)
    question = next(iter(reply["questions"]), {})
    choice, supplied = review(question, items)
    question_id = digest(question) if question else None
    if choice:
        with closing(WorldAdapter.load(checkpoint)) as agent:
            reply = agent.answer_working_edit("unit.py", working, reply["request_id"], choice)
    actual = apply(root, working, reply["patch"])
    other = [r for r in items[1:] if r != supplied]
    reviewed = change(before, [first, supplied]) if supplied else working
    require(len(reviewed.encode()) == len(before.encode()), "shifted comparison")
    predictions = next((k for k in range(len(other) + 1) for subset in combinations(other, k)
                        if change(reviewed, subset) == actual), None)
    return dict(positions=len(items), labels=len(first["examples"]), question=question_id, approval=choice,
                predictions=predictions, remaining=len(other), all_selected=actual == expected,
                complete=digest(actual) == first["complete"], baseline=repeat(before, first) == expected,
                preview=digest(actual))


def run(folder, output, unit):
    data = json.loads((folder / "selection.json").read_bytes())
    require(data["tips"] == TIPS, "different histories")
    grouped = defaultdict(list)
    for key, row in data["cases"].items():
        item = json.loads((folder / f"{key}.json").read_bytes())
        require(row["content"] == digest(item), "changed input")
        if row["role"] == "assertion":
            grouped[row["revision"], row["file"]].append((row["address"], item))
    rows = []
    for (revision, path), group in sorted(grouped.items()):
        group.sort(key=lambda pair: pair[1]["start"])
        with tempfile.TemporaryDirectory() as tmp:
            result = trial(Path(tmp), [s for _, s in group], group[0][0], unit)
        rows.append(dict(revision=revision, file=path, **result))
        print(revision[:8], result["positions"], result["approval"], result["predictions"],
              result["all_selected"], result["complete"], result["baseline"])
    print(write(output, dict(selection=digest(data), unit=unit, results=rows)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--unit", default="comparison_operator")
    args = parser.parse_args()
    run(args.folder, args.output, args.unit)
