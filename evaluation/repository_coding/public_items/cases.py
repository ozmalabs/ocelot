"""Stage next edits in real Rust crates. Keep the revised library out of every input."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from domains.repository_checks import corpus_id, sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..run import require
from ..transfer import sibling_history
from ..transfer.inputs import digest, git, version

BASE = "2e9506b38b361f707fea81d4ed09e0dd61ed14a5"
EARLIER = "0cb6e396bd92f181a2e2ee92acd60fb53b5c22c3461377ea73cabf08503449fa"
TIPS = {
    "ozagia": "1b954697225837a25aee27239e46eceafc8d1e99",
    "ozma": "2a2e877e8edba4709227b6e87e1311c10b6b91a5",
    "ozma-sdk": "f2a1d5615802fe67c6188db119092d7d4c4ddb9c",
    "ozmaos": "79a23f6cc4f7800079b5ab4be22eba131f2309a5",
    "ozmastudio": "ad76155ce4cff44302fac5e2946ccce6b2e59b67"
}
LABEL = r"[A-Za-z_]\w*"
GROUP = re.compile(
    rf"^pub[ \t]+use[ \t]+(?P<prefix>(?:self::|crate::)?)(?P<module>{LABEL})::"
    rf"(?P<items>{LABEL}|\{{\s*{LABEL}(?:\s*,\s*{LABEL})*\s*,?\s*\}})\s*;", re.ASCII | re.MULTILINE)
LIB = re.compile(r"(?:[A-Za-z0-9_+.-]+/)*src/lib\.rs")
FORMAT = "ocelot.rust.exports.selection.v1"


def changes(before, after):
    """Accept one name list with only additions, preserving every other byte."""
    if before == after:
        return None
    left = list(GROUP.finditer(before))
    right = list(GROUP.finditer(after))
    if len(left) != len(right):
        return None
    touched = [(a, b) for a, b in zip(left, right) if a[0] != b[0]]
    if len(touched) != 1:
        return None
    a, b = touched[0]
    if (a["prefix"] != b["prefix"] or a["module"] != b["module"]
            or before[:a.start()] != after[:b.start()] or before[a.end():] != after[b.end():]):
        return None
    old = re.findall(LABEL, a["items"], re.ASCII)
    new = re.findall(LABEL, b["items"], re.ASCII)
    added = sorted(set(new) - set(old))
    if (len(set(new)) != len(new) or not 1 <= len(added) <= 8 or "self" in old + new
            or [n for n in new if n not in added] != old):
        return None
    return a["module"], added


def members(repo, revision, path):
    folder = path.removesuffix("lib.rs")
    listing = git(repo, "ls-tree", "-r", "--name-only", revision, "--", folder)
    return [p for p in listing.splitlines()
            if p.startswith(folder) and p != path
            and re.fullmatch(rf"{LABEL}(?:/mod)?\.rs", p[len(folder):], re.ASCII)]


def sources(repo, row, paths):
    current = read_commit(repo, row["id"], paths)[1]
    path = row["path"]
    return {**current, path: version(repo, row["parent"], path)}


def inputs(repo, row, before, names, paths):
    files = sources(repo, row, paths)
    require(before == files[row["path"]], "wrong start library")
    title = git(repo, "show", "--no-patch", "--format=%s", row["id"]).strip()
    return {"sources": files, "subject": title, "names": "Re-export " + ", ".join(names) + "."}


def inventory(repo, tip, skip, counts):
    raw = git(repo, "log", "--first-parent", "-n", "2500", "--no-ext-diff", "--no-textconv", "--no-renames",
              "--diff-merges=first-parent", "--numstat", "--format=%x00%H%x00%P%x00%s%x00", tip)
    parts = raw.split("\0")[1:]
    require(len(parts) % 4 == 0, "unreadable history")
    jobs = []
    for offset in range(0, len(parts), 4):
        revision, parents, title, stat = parts[offset:offset + 4]
        if len(parents.split()) != 1 or revision in skip:
            counts["root_merge_or_seen"] += 1
            continue
        entries = [line.split("\t", 2) for line in stat.splitlines() if line]
        if sibling_history.outside(title) or any(sibling_history.outside(p) for _, _, p in entries):
            counts["topic"] += 1
            continue
        for add, sub, path in entries:
            if LIB.fullmatch(path) and add.isdigit() and sub.isdigit() and int(add) and int(sub):
                key = sha(f"ocelot-exports-1/{revision}/{path}".encode())
                jobs.append((key, dict(id=revision, parent=parents, path=path)))
    counts["library_candidates"] = len(jobs)
    return [r for _, r in sorted(jobs)]


def load_earlier(folder):
    earlier = json.loads((folder / "selection.json").read_bytes())
    require(digest(earlier) == EARLIER, "expected the 62 working files")
    return earlier


def select(siblings, earlier, output):
    previous = load_earlier(earlier)
    skip = sibling_history.prior(BASE) | {r["id"] for r in previous}
    used, names_seen = set(), set()
    selected, totals = [], {}
    private = output.with_suffix(".private")
    private.mkdir(exist_ok=False, mode=0o700)
    for project, tip in sorted(TIPS.items()):
        repo = siblings / project
        counts, paths = Counter(), Counter()
        taken = set()
        for row in inventory(repo, tip, skip, counts):
            if paths.total() >= 20:
                break
            commit, path = row["id"], row["path"]
            if commit in taken or paths[path] >= 4:
                counts["cap"] += 1
                continue
            before = version(repo, row["parent"], path)
            after = version(repo, commit, path)
            result = changes(before, after)
            if not result:
                counts["other_change"] += 1
                continue
            module, names = result
            key = sha(before.encode())
            if key in used or tuple(names) in names_seen:
                counts["repeated"] += 1
                continue
            files = members(repo, commit, path)
            prefix = path.removesuffix("lib.rs") + module
            if not {prefix + ".rs", prefix + "/mod.rs"}.intersection(files):
                counts["missing_provider"] += 1
                continue
            case = inputs(repo, row, before, names, files)
            payload = write(private / (commit + ".json"), case)
            selected.append(dict(row, project=project, input_sha256=payload, source_sha256=key,
                                 reference_sha256=sha(after.encode()), corpus_sha256=corpus_id(case["sources"])))
            names_seen.add(tuple(names))
            used.add(key)
            paths[path] += 1
            taken.add(commit)
        totals[project] = dict(counts, kept=paths.total())
        print(project, totals[project], flush=True)
    return write(output, dict(schema=FORMAT, base=BASE, tips=TIPS, earlier_sha256=EARLIER,
                              counts=totals, cases=selected))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("siblings", "earlier", "output"):
        parser.add_argument("--" + arg, required=True, type=Path)
    args = parser.parse_args()
    print(select(args.siblings, args.earlier, args.output))
