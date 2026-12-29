"""Offline selection of calls or records in files with unrelated changes."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from domains import code_practice as code
from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    select(args.siblings, args.output)
