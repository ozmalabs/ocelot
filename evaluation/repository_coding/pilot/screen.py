"""Mechanical sampling from Git parentage, file names, modes and diff counts only."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains.repository_snapshot import SUFFIXES
from evaluation.repository_coding.run import CASES, git

PILOT = Path(__file__).parent
EDITOR = "9da74ba9e7551941a6b39ee778629acd24cb50a3"
TIPS = {
    "ozmaos": "79a23f6cc4f7800079b5ab4be22eba131f2309a5",
    "ozma-sdk": "cf589cb940175af46301443716ea4b60df357d7c",
    "ozma": "d224dc25b242834d825f75dab96e9471c170145e",
    "ozmastudio": "834a5dec65bb94c05a197bf9c1f703c9d37eac40",
    "ozagia": "bf25ddf64aea08094f6cefee16b8e56e2c7d5b53",
}
CHECK = re.compile(r"(^|/)(tests?|specs?)/|(^|/)(test_|check_)|[._](test|spec)\.")
DOC = re.compile(r"[.](md|rst|adoc)$", re.I)


def seen():
    followup = ROOT / "evaluation/reports/ocelot_coding_followup_20261226.json"
    earlier = json.loads(CASES.read_bytes()) + json.loads(followup.read_bytes())["subjects"]
    earlier += [json.loads(CASES.with_name(name + ".json").read_bytes())
                for name in ("office", "lifetime")]
    return {row["commit"] for row in earlier}


def classify(repo, commit):
    args = ["diff-tree", "--no-commit-id", "-r", "--no-renames", "--no-ext-diff"]
    status = git(repo, *args, "--name-status", commit).decode().splitlines()
    modes = {path: mode for mode, path in (row.split("\t", 1) for row in status)}
    stats = git(repo, *args, "--numstat", commit).decode().splitlines()
    paths, tests, lines = [], [], 0
    for stat in stats:
        plus, minus, path = stat.split("\t", 2)
        if DOC.search(path):
            continue
        if not plus.isdigit() or not minus.isdigit():
            return "binary"
        if CHECK.search(path) and path.endswith((".py", ".js", ".mjs", ".cjs", ".rs", ".sh")):
            if modes[path] in ("A", "M") and int(plus):
                tests.append(path)
            continue
        if (modes[path] != "M" or not (path.endswith(SUFFIXES)
                                      or Path(path).name == "requirements.txt")):
            return "other_files_or_new_production"
        paths.append(path)
        lines += int(plus) + int(minus)
    if not tests or not paths:
        return "no_separate_check_or_change"
    if len(paths) > 2 or not 0 < lines <= 250:
        return "size"
    return {"tier": 1 if len(paths) == 1 and lines <= 100 else 2,
            "paths": paths, "lines": lines, "tests": tests}


def scan(repo, tip, total):
    excluded = seen()
    history = git(repo, "rev-list", "--first-parent", f"--max-count={total}", "--parents",
                  tip).decode().splitlines()
    for row in history:
        commit, *parents = row.split()
        record = {"commit": commit}
        if len(parents) != 1:
            record["skip"] = "merge_or_root"
        elif commit in excluded:
            record["skip"] = "earlier_evaluation"
        else:
            result = classify(repo, commit)
            if isinstance(result, str):
                record["skip"] = result
            else:
                record.update(parent=parents[0], **result)
        yield record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    results = {r: list(scan(args.siblings / r, tip, args.limit)) for r, tip in TIPS.items()}
    args.output.write_text(json.dumps(results, indent=2) + "\n")
