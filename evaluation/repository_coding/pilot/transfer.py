"""Select demonstration pairs from real changes, seal all third-site predictions, then score separately."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from evaluation.repository_coding.pilot.attempts import CONTRACTS
from evaluation.repository_coding.pilot.dependencies import EDITOR
from evaluation.repository_coding.pilot.screen import PILOT, TIPS, seen
from evaluation.repository_coding.run import digest, git, require

LANGUAGES = {".js": "javascript", ".mjs": "javascript", ".cjs": "javascript",
             ".py": "python", ".rs": "rust"}
CHANGE = ("--no-renames", "--no-ext-diff", "--no-textconv", "--diff-filter=M")
SKIP = re.compile(r"(^|/)(vendor|third[_-]party|node_modules|target|build|generated|dist|\.venv)(/|$)"
                  r"|[.](min|generated|bundle)[.]", re.I)
HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def excluded():
    ids = seen() | {c["commit"] for c in json.loads(CONTRACTS.read_bytes())["cases"]}
    for path in (PILOT.parent / "ci.json", ROOT / "evaluation/reports/ocelot_coding_android_20261226.json"):
        def visit(data):
            if isinstance(data, dict):
                for key, value in data.items():
                    if "commit" in key and isinstance(value, str):
                        ids.add(value)
                    visit(value)
            if isinstance(data, list):
                for item in data:
                    visit(item)
        visit(json.loads(path.read_bytes()))
    return ids


def dedent(lines, prefix):
    if not lines or not all(row.startswith(prefix) for row in lines):
        return None
    return "\n".join(row[len(prefix):] for row in lines)


@dataclass
class Site:
    path: str
    line: int
    old: list[str]
    prefix: str
    before: str
    # Deferred. The generator opens these fields on teaching sites only.
    replacement: list[str]
    new_line: int

    @property
    def lang(self):
        return LANGUAGES[Path(self.path).suffix]

    def key(self):
        return {"path": self.path, "line": self.line, "length": len(self.old),
                "before_sha256": digest(self.before.encode())}

    def pair(self):
        return {"before": self.before, "after": dedent(self.replacement, self.prefix)}


def changes(repo, parent, commit, paths):
    # Headings and ranges are used to separate hunks. Later site eligibility
    # depends on the old lines only. No selection by replacement shape or size.
    data = git(repo, "diff", "--no-color", "--unified=0", "--inter-hunk-context=0", *CHANGE,
               parent, commit, "--", *paths)
    for part in data.split(b"diff --git a/")[1:]:
        try:
            lines = part.decode().split("\n")
        except UnicodeDecodeError:
            continue
        path = lines[0].split(" b/")[0]
        if path not in paths:
            continue
        i = 1
        while i < len(lines):
            header = HEADER.match(lines[i])
            i += 1
            if not header:
                continue
            at, size, start, _ = header.groups()
            size = int(size or 1)
            minus, plus = [], []
            while i < len(lines) and not lines[i].startswith("@@ "):
                row = lines[i]
                if row.startswith("-"):
                    minus.append(row[1:].removesuffix("\r"))
                elif row.startswith("+"):
                    plus.append(row[1:].removesuffix("\r"))
                i += 1
            if not 1 <= size <= 16 or size != len(minus) or not all(row.strip() for row in minus):
                continue
            indent = minus[0][:len(minus[0]) - len(minus[0].lstrip())]
            before = dedent(minus, indent)
            if before:
                yield Site(path, int(at), minus, indent, before, plus, int(start))


def paths_for(repo, parent, commit, counts):
    stats = git(repo, "diff", "--numstat", *CHANGE, parent, commit, "--",
                *["*" + ext for ext in LANGUAGES]).decode().splitlines()
    eligible = {}
    for stat in stats:
        added, removed, name = stat.split("\t", 2)
        if added.isdigit() and removed.isdigit():
            eligible[name] = int(added), int(removed)
    if sum(x + y for x, y in eligible.values()) > 5000:
        counts["large_commit"] += 1
        return []
    paths = [p for p, (_, old) in eligible.items() if old and Path(p).suffix in LANGUAGES
             and not SKIP.search(p) and re.fullmatch(r"[a-zA-Z0-9_+./-]{1,512}", p)]
    if not paths:
        counts["no_eligible_deletions"] += 1
        return []
    request = "".join(f"{parent}:{p}\n" for p in paths).encode()
    sizes = subprocess.check_output(["git", "-C", repo, "cat-file", "--batch-check=%(objectsize)"],
                                    input=request, timeout=90).splitlines()
    return [p for p, n in zip(paths, sizes, strict=True) if n.isdigit() and int(n) <= 4194304]


def excerpt(language, text):
    if language == "rust":
        return "sample.rs", "fn sample() {\n" + text + "\n}\n"
    return ("sample.py" if language == "python" else "sample.js"), text + "\n"


def instructions(a, b):
    first, second = a.pair(), b.pair()
    if not first["after"] or not second["after"]:
        return None
    return coding.plan_text({"lessons": {"edit": {"language": a.lang, **first, "also": second}},
                             "steps": ["Adapt edit."]})


def learned(a, b, counts):
    command = instructions(a, b)
    if not command:
        counts["no_two_aligned_replacements"] += 1
        return None
    for site in (a, b):
        path, text = excerpt(site.lang, site.before)
        expected = excerpt(site.lang, site.pair()["after"])[1]
        trial = coding.propose(command, {path: text})
        if trial["status"] != "proposed":
            reason = trial.get("reason") or "no edit"
            kind = ("different_structure" if "second example" in reason else
                    "incomplete_syntax" if "syntax error" in reason else "other_refusal")
            counts[kind] += 1
            return None
        if trial["revisions"][0]["updated"] != expected:
            counts["training_mismatch"] += 1
            return None
    counts["admitted"] += 1
    return command


def predict(command, path, text):
    trial = coding.propose(command, {path: text})
    return {"status": trial["status"], "reason": trial.get("reason"),
            "input_sha256": digest(text.encode()),
            "prediction_sha256": (trial["revisions"][0]["after"] if trial["status"] == "proposed" else None)}


def collect(repo, tip):
    excluded_ids = excluded()
    counts = Counter()
    rows = []
    history = git(repo, "rev-list", "--first-parent", "--parents", tip).decode().splitlines()
    for row in history:
        counts["history"] += 1
        commit, *parents = row.split()
        if len(parents) != 1:
            counts["merge_or_root"] += 1
            continue
        if commit in excluded_ids:
            counts["earlier"] += 1
            continue
        parent, = parents
        paths = paths_for(repo, parent, commit, counts)
        if not paths:
            continue
        counts["screened_commits"] += 1
        groups = defaultdict(dict)
        for site in changes(repo, parent, commit, paths):
            counts["hunks"] += 1
            shape = " ".join(re.sub(r"[A-Za-z_][A-Za-z_0-9]*", "_", site.before).split())
            group = groups[site.lang, shape]
            if len(group) < 3:
                group.setdefault(site.before, site)
        chosen = False
        for sites in groups.values():
            if len(sites) != 3:
                continue
            counts["groups"] += 1
            first, second, holdout = sites.values()
            command = learned(first, second, counts)
            if not command or chosen or len(rows) == 5:
                continue
            chosen = True
            path, text = excerpt(holdout.lang, holdout.before)
            file = git(repo, "show", f"{parent}:{holdout.path}").decode()
            start = holdout.line - 1
            require(file.splitlines()[start:start + len(holdout.old)] == holdout.old, "parent mismatch")
            rows.append({"commit": commit, "parent": parent, "language": holdout.lang,
                         "examples": [first.key(), second.key()], "target": holdout.key(),
                         "instructions_sha256": digest(command.encode()),
                         "instruction_bytes": len(command.encode()), "excerpt": predict(command, path, text),
                         "whole_file": predict(command, holdout.path, file)})
    print(repo.name, dict(counts), "sealed", len(rows), flush=True)
    return {"tip": tip, "counts": counts, "trials": rows}


def select(siblings):
    for path in ("runners/coding", "domains/repository_coding.py"):
        require(not git(ROOT, "diff", EDITOR, "--", path), f"replay at {EDITOR}")
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {name: pool.submit(collect, siblings / name, tip) for name, tip in TIPS.items()}
        return {"schema": "ocelot.coding_transfer.v1", "editor": EDITOR,
                "engine_sha256": digest(coding._ENGINE.read_bytes()),
                "driver_sha256": digest(Path(__file__).read_bytes()),
                "scope": "Two distinct demonstration pairs in one real change, then one distinct "
                         "old snippet from that change. Predictions sealed before scoring.",
                "repositories": {name: job.result() for name, job in futures.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = select(args.siblings.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
