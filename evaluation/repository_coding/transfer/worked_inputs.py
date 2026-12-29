"""Prepare a single worked line per file. Keep later answers out of the editor inputs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import sibling_history as history, supervision, updates, worked
from .inputs import digest, git, version

BASE = "718da96cd6ec98a0a82ebfbdc066caa345a8726e"
CONTROL_BASE = "ed9609197353d3cc6c4281c6c2667f0b42ee946f"
REPEATED = range(2, 11)
TIPS = history.TIPS | {name: value[1] for name, value in updates.THIRD.items()}
ORDER = "ocelot-repeat-1/"
CODE = re.compile(r"[0-9a-zA-Z_.+/\-]+\.(py|rs|m?js)")
TEST = re.compile(r"(?:^|[/._-])(?:tests?|specs?|conformance)[/._-]", re.I)
WINDOW = 1500
LIMIT = 60
MAX_SIZE = 192 * 1024


def order(row):
    return sha((ORDER + row["id"] + "/" + row["path"]).encode())


def inventory(repo, tip, seen, sizes=REPEATED, *, window=WINDOW, branches=False):
    walk = [] if branches else ["--first-parent", "-n", str(window)]
    if branches:
        seen = seen.union(git(repo, "rev-list", "--first-parent", tip).splitlines())
    raw = git(repo, "log", *walk, "--no-ext-diff", "--no-textconv",
              "--no-renames", "--diff-merges=first-parent", "--numstat", "--format=%x00%H%x00%P%x00%s%x00", tip)
    parts = raw.split("\0")[1:]
    require(len(parts) % 4 == 0, "unreadable Git history")
    counts, candidates = Counter(), []
    for i in range(0, len(parts), 4):
        revision, parents, title, stat = parts[i:i + 4]
        if len(parents.split()) != 1:
            counts["root_or_merge"] += 1
        elif revision in seen:
            counts["earlier_reference"] += 1
        else:
            entries = [line.split("\t", 2) for line in stat.splitlines() if line]
            if history.outside(title) or any(history.outside(path) for _, _, path in entries):
                counts["excluded_topic"] += 1
                continue
            paths = [path for add, sub, path in entries if CODE.fullmatch(path) and add == sub
                     and add.isdigit() and int(add) in sizes and not {".ozagia", ".git"} & set(path.split("/"))]
            counts["candidate" if paths else "other_size_or_type"] += 1
            candidates.extend(dict(id=revision, parent=parents, path=path) for path in paths)
    return sorted(candidates, key=order), dict(counts)


def pairs(before, after, sizes=REPEATED, *, adjacent=False):
    if any("\r" in text or "\0" in text for text in (before, after)):
        return None
    old, new = before.split("\n"), after.split("\n")
    if len(old) != len(new):
        return None
    edits = []
    for pos, (left, right) in enumerate(zip(old, new, strict=True), 1):
        if left == right:
            continue
        if not adjacent and edits and pos == edits[-1][0] + 1:
            return None
        words = left.lstrip(" "), right.lstrip(" ")
        if (words[0] == words[1] or len(left) - len(words[0]) != len(right) - len(words[1])
                or any(not s or s.rstrip() != s or s.startswith(("#", "//", "/*", "* ", "*/"))
                       or "`" in s or not s.isprintable() for s in words)
                or max(len(left.encode()), len(right.encode())) > 240):
            return None
        edits.append((pos, *words))
    return edits if len(edits) in sizes else None


def load(repo, row, sizes=REPEATED, *, adjacent=False):
    path = row["path"]
    for commit in (row["parent"], row["id"]):
        fields = git(repo, "ls-tree", "-l", commit, "--", path).split()
        if (len(fields) != 5 or fields[0] not in {"100644", "100755"}
                or fields[1] != "blob" or int(fields[3]) > MAX_SIZE or fields[4] != path):
            return "size_or_mode"
    try:
        before, after = [version(repo, row[key], path) for key in ("parent", "id")]
    except UnicodeDecodeError:
        return "non_utf8"
    edits = pairs(before, after, sizes, adjacent=adjacent)
    if not edits:
        return "line_shape"
    if any(history.outside(line) for _, old, new in edits for line in (old, new)):
        return "excluded_lines"
    line, old, new = edits[0]
    return dict(line=line, old=old, new=new, path=path, source=before), sha(after.encode())


def select(siblings, output, *, controls=False):
    private = output.with_suffix(".private")
    require(not output.exists(), "choose a fresh destination")
    private.mkdir(mode=0o700, parents=True, exist_ok=False)
    base, cap, sizes = (CONTROL_BASE, 25, (1,)) if controls else (BASE, LIMIT, REPEATED)
    seen = history.prior(base)
    records, parents, examples = {}, set(), set()
    excluded = {name: set() for name in TIPS}
    if controls:
        previous = (supervision.REPORTS / "worked" / "selection.json").read_bytes()
        require(sha(previous) == worked.SELECTION, "changed worked examples")
        for name, group in json.loads(previous)["projects"].items():
            for row in group["development"] + group["review"]:
                excluded[name].add(row["path"])
                parents.add(row["source_sha256"])
                examples.add(row["pair_sha256"])
    for name, tip in sorted(TIPS.items()):
        repo = siblings / name
        rows, counts = inventory(repo, tip, seen, sizes)
        selected, files, commits = [], excluded[name], set()
        attempts = Counter()
        for row in rows:
            if len(selected) == cap:
                attempts["after_cap"] += 1
                continue
            if row["path"] in files or row["id"] in commits:
                attempts["repeated_path_or_commit"] += 1
                continue
            candidate = load(repo, row, sizes)
            if isinstance(candidate, str):
                attempts[candidate] += 1
                continue
            request, expected = candidate
            parent = sha(request["source"].encode())
            example = digest([request["old"], request["new"]])
            if parent in parents or example in examples:
                attempts["repeated_content_or_example"] += 1
                continue
            parents.add(parent)
            examples.add(example)
            files.add(row["path"])
            commits.add(row["id"])
            file = write(private / (row["id"] + ".json"), request)
            selected.append(dict(**row, test=bool(TEST.search(row["path"])), source_sha256=parent,
                                 pair_sha256=example, reference_sha256=expected, input_sha256=file))
        records[name] = dict(tip=tip, entries=counts, files=len(rows), exclusions=dict(attempts))
        if controls:
            records[name]["controls"] = selected
            print(name, len(rows), "candidates,", len(selected), "controls", flush=True)
        else:
            boundary = len(selected) // 3
            records[name].update(development=selected[:boundary], review=selected[boundary:])
            print(name, len(rows), "candidates,", boundary, "development,", len(selected)-boundary, "review", flush=True)
    label = "worked_controls" if controls else "worked_inputs"
    return write(output, dict(schema=f"ocelot.transfer.{label}.v1", base=base, order=ORDER, window=WINDOW,
                              cap=cap, previous_sha256=digest(sorted(seen)), projects=records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--controls", action="store_true", help="select files with exactly one changed line")
    args = parser.parse_args()
    print(select(args.siblings, args.output, controls=args.controls))
