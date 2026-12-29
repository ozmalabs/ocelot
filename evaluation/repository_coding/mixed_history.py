"""Unbalanced Git diffs. Study isolated line replacements separately from other work."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer import worked_inputs as worked
from .transfer.inputs import digest, git, version

TIPS = study.TIPS | {"ozma": "da1aafca3ea072a372aea0c44c4f9b3bc1e7163e"}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
OPTIONS = ("--no-ext-diff", "--no-textconv", "--no-renames")
BASE = "c23e6973"


def inventory(repo, tip, seen):
    # A cold history walk can exceed the short per-blob timeout.
    args = ["git", "--no-replace-objects", "-C", repo, "log", "--first-parent",
            "--diff-merges=first-parent", *OPTIONS, "--numstat", "--format=%x00%H%x00%P%x00%s%x00", tip]
    raw = subprocess.check_output(args, timeout=600).decode()
    parts = raw.split("\0")[1:]
    require(len(parts) % 4 == 0, "unreadable Git history")
    rows = []
    for i in range(0, len(parts), 4):
        key, parent, title, stat = parts[i:i + 4]
        if len(parent.split()) != 1 or key in seen or worked.history.outside(title):
            continue
        entries = [line.split("\t", 2) for line in stat.splitlines() if line]
        if any(worked.history.outside(path) for _, _, path in entries):
            continue
        for a, b, path in entries:
            if (a != b and all(n.isdigit() and 1 <= int(n) <= 256 for n in (a, b))
                    and worked.CODE.fullmatch(path) and not {".ozagia", ".git"} & set(path.split("/"))):
                rows.append(dict(id=key, parent=parent, path=path))
    return sorted(rows, key=worked.order)


def replacements(repo, entry):
    patch = git(repo, "diff", *OPTIONS, "--no-color", "--diff-algorithm=myers", "--no-indent-heuristic",
                "--unified=0", "--inter-hunk-context=0", entry["parent"], entry["id"], "--", entry["path"])
    if any(worked.history.outside(line) for line in patch.splitlines() if line.startswith(("+", "-"))):
        return "excluded_lines"
    edits = []
    for old, removed, new, added in HUNK.findall(patch):
        n, m = int(removed or "1"), int(added or "1")
        if min(n, m) == 0:
            continue
        if n != 1 or m != 1:
            return "larger_replacement"
        edits.append((int(old), int(new)))
    return edits if 1 <= len(edits) <= 64 else "count"


def load(repo, entry):
    pairs = replacements(repo, entry)
    if isinstance(pairs, str):
        return pairs
    path = entry["path"]
    revisions = entry["parent"], entry["id"]
    for key in revisions:
        info = git(repo, "ls-tree", "-l", key, "--", path).split()
        if (len(info) != 5 or info[0] not in {"100644", "100755"} or info[1] != "blob"
                or int(info[3]) > worked.MAX_SIZE or info[4] != path):
            return "size_or_mode"
    before, after = [version(repo, rev, path) for rev in revisions]
    if any("\0" in src or "\r" in src for src in (before, after)):
        return "line_endings"
    left, right = before.split("\n"), after.split("\n")
    edits = []
    for old, new in pairs:
        pair = worked.pairs(left[old - 1], right[new - 1], (1,))
        if not pair:
            return "line_shape"
        edits.append((old, *pair[0][1:]))
    return before, after, edits


def exclude(folder, record, files, examples, paths):
    expected = json.loads((study.REPORT / record).read_bytes())["selection"]
    for key, row in units.checked(folder / "selection.json", expected).items():
        if row["unit"]:
            continue
        item = units.checked(folder / (key + ".json"), row["input"])
        target = units.checked(folder / (key + ".held"), row["held"])
        first, = worked.pairs(item["parent"], item["working"], (1,))
        files.update(study.sha(s.encode()) for s in (item["parent"], target))
        examples.add(digest(first[1:]))
        paths.add(item["path"])


def prepare(siblings, earlier, other, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    paths, files, examples = set(), set(), set()
    exclude(earlier, "single-first.json", files, examples, paths)
    exclude(other, "branch-history.json", files, examples, paths)
    # Additional revisions already exposed by the experimental branch
    # or the block inventory. Pin their IDs to keep that branch optional.
    extras = json.loads((study.REPORT / "mixed-excluded.json").read_bytes())
    seen = worked.history.prior(BASE) | set(extras)
    roster, counts, sources = {}, {}, {}
    for project, tip in sorted(TIPS.items()):
        repo = siblings / project
        totals = counts[project] = Counter()
        used = set()
        for entry in inventory(repo, tip, seen):
            rev, path = entry["id"], entry["path"]
            totals["candidates"] += 1
            if rev in used:
                totals["repeated_commit"] += 1
                continue
            try:
                result = load(repo, entry)
            except UnicodeDecodeError:
                totals["encoding"] += 1
                continue
            if isinstance(result, str):
                totals[result] += 1
                continue
            before, after, edits = result
            expected = study.teach(before, edits)
            versions = {study.sha(s.encode()) for s in (before, expected, after)}
            example = digest(edits[0][1:])
            if versions & files or example in examples:
                totals["duplicate"] += 1
                continue
            key = digest([rev, path])
            group = "lines" if len(edits) > 1 else "controls"
            item = dict(path=path, parent=before, working=study.teach(before, edits[:1]))
            roster[key] = dict(group=group, unit=None, input=write(out / (key + ".json"), item),
                               held=write(out / (key + ".held"), expected))
            sources[key] = dict(project=project, revision=rev, path=digest(path),
                                seen_path=path in paths, group=group, lines=len(edits))
            totals[group] += 1
            files.update(versions)
            examples.add(example)
            paths.add(path)
            used.add(rev)
        print(project, dict(totals), flush=True)
    pin = write(out / "selection.json", roster)
    print(write(out / "history.json", dict(selection=pin, tips=TIPS, counts=counts, sources=sources)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("earlier", type=Path)
    parser.add_argument("other", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    prepare(args.siblings, args.earlier, args.other, args.out)
