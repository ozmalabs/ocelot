"""Which other method bodies can a graph edit after one actual change? Offline, no code execution."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile
import warnings

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, syntax_units
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history, worked_inputs as worked
from .transfer.inputs import digest, git, version

BASE = "71788ef8"
LIMITS = {"one": 32, "two": 32, "many": 64}
UNITS = {"python": ("function_definition", "class_definition"),
         "javascript": ("function_declaration", "method_definition"),
         "rust": ("function_item",)}
# The two known guided cases bypass exclusions. Score them separately.
GUIDED = [
    ("ba41b2fc4d80959643e08b99b2216d0018dc3af2", "tests/test_infra_context.py"),
    ("0e4a7a4a758866db7a674e2f676d11ef8d0ba7a7", "tests/test_attention.py"),
]


def blob(repo, rev, path):
    entry = git(repo, "ls-tree", "-l", rev, "--", path).split()
    if (len(entry) != 5 or entry[0] not in {"100644", "100755"} or entry[1] != "blob"
            or int(entry[3]) > worked.MAX_SIZE or entry[4] != path):
        raise ValueError("size or mode")
    source = version(repo, rev, path)
    if "\x00" in source or "\r" in source or history.outside(source):
        raise ValueError("content")
    return source


def bodies(path, source, unit):
    return code.units(source, code.LANGUAGE[Path(path).suffix], unit)


def parts(path, before, after, unit):
    old, new = (bodies(path, s, unit) for s in (before, after))
    if len(old) != len(new) or not 2 <= len(old) <= 256:
        return None
    if any((a.prefix, a.ending) != (b.prefix, b.ending) for a, b in zip(old, new)):
        return None
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a.render(a.fields) != b.render(b.fields)]
    if not 1 <= len(changed) <= 64:
        return None
    first = changed[0]
    pair = [r.body(r.fields) for r in (old[first], new[first])]
    working = "".join(r.render(r.fields) for r in old[:first] + [new[first]] + old[first + 1:])
    current = bodies(path, working, unit)
    if body_text(current) != body_text(old[:first] + [new[first]] + old[first + 1:]):
        return None
    public = dict(path=path, unit=unit, parent=before, working=working)
    return dict(public=public, count=len(changed), size=len(old), example=digest(pair),
                teaching_bytes=len(pair[1].encode()))


def body_text(rows):
    return [r.body(r.fields) for r in rows]


def load(repo, entry):
    path = entry["path"]
    try:
        before = blob(repo, entry["parent"], path)
        after = blob(repo, entry["id"], path)
        units = [k + ".body/*" for k in UNITS[code.LANGUAGE[Path(path).suffix]]]
        variants = [parts(path, before, after, u) for u in units]
    except (ValueError, RecursionError):
        return "unavailable"
    # Prefer the view with the most work left. Resolve ties by unit order.
    valid = [v for v in variants if v]
    if not valid:
        return "unaligned"
    return max(valid, key=lambda v: v["count"]), after


def prepare(siblings, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    seen = history.prior(BASE)
    roster, private, counts = {}, {}, {}
    revisions, examples, files = set(), set(), set()
    for project, tip in sorted(TIPS.items()):
        repo = siblings / project
        stats = counts[project] = Counter()
        for entry in syntax_units.inventory(repo, tip, "history"):
            rev, path = entry["id"], entry["path"]
            if rev in seen or rev in revisions:
                stats["already_seen"] += 1
                continue
            item = load(repo, entry)
            if isinstance(item, str):
                stats[item] += 1
                continue
            info, after = item
            bucket = ("one", "two", "many")[min(3, info["count"]) - 1]
            if stats[bucket] >= LIMITS[bucket]:
                stats["quota"] += 1
                continue
            public = info.pop("public")
            hashes = {study.sha(text.encode()) for text in (public["parent"], public["working"], after)}
            if info["example"] in examples or files & hashes:
                stats["duplicate"] += 1
                continue
            revisions.add(rev)
            examples.add(info["example"])
            files.update(hashes)
            key = digest([rev, path])
            roster[key] = write(folder / (key + ".json"), public)
            private[key] = dict(project=project, revision=rev, path=digest(path), group=bucket,
                                held=write(folder / (key + ".held"), after), unit=public["unit"], **info)
            stats[bucket] += 1
        print(project, dict(stats), flush=True)
    pin = write(folder / "public.json", roster)
    print(write(folder / "selection.json", dict(public=pin, tips=TIPS, counts=counts, cases=private)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        prepare(args.siblings, args.folder)
