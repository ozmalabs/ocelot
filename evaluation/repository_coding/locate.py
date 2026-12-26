"""Measure assistance required on the pinned sibling changes.

The pool always contains the correct files. This measures selection from a
shortlist, not retrieval from an entire repository. No workspace code runs.
Both localization methods use exactly the same editor and instructions.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import propose
from evaluation.repository_coding.run import CASES, CRATE, digest, execute, git, require

REPORTS = ROOT / "evaluation" / "reports"
OFFICE = CASES.with_name("office.json")
PRIMARY = REPORTS / "ocelot_coding_ability_20261226.json"


def pool(repo, parent, targets):
    """Add same-extension files with the nearest common parent, then by path."""
    files = {}
    for row in git(repo, "ls-tree", "-rlz", parent).split(b"\0"):
        if not row:
            continue
        metadata, raw_name = row.split(b"\t", 1)
        mode, kind, _, size = metadata.split()
        name = raw_name.decode()
        if (kind == b"blob" and mode in (b"100644", b"100755")
                and 0 < int(size) <= 256_000 and re.fullmatch(r"[A-Za-z0-9_./+-]{1,512}", name)
                and Path(name).suffix in {Path(k).suffix for k in targets}):
            files[name] = int(size)
    require(set(targets) <= files.keys(), "target missing from eligible sources")

    def order(name):
        depth = max(len(Path(os.path.commonpath([key, name])).parts) for key in targets)
        return name not in targets, -depth, name

    return {name: git(repo, "show", f"{parent}:{name}").decode()
            for name in sorted(sorted(files, key=order)[:16])}


def lexical(lines, sources):
    """Independent, deterministic bag-of-words control. Do not break ties."""
    def words(text):
        return set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", text.casefold()))

    vocab = {path: words(text) for path, text in sources.items()}
    guesses = []
    for line in lines:
        query = words(line)
        scores = {name: len(query & tokens) for name, tokens in vocab.items()}
        top = max(scores.values())
        best = [path for path, score in scores.items() if top and score == top]
        guesses.append(best[0] if len(best) == 1 else None)
    return guesses


def observation(result, expected, sources):
    if result is None:
        return {"status": "tie_or_no_overlap", "reproduced": False}
    status = result["status"]
    if status != "proposed":
        return {"status": status, "reason": result.get("reason"), "reproduced": False}
    actual = {}
    for revision in result["revisions"]:
        name = revision["path"]
        require(digest(sources[name].encode()) == revision["before"], "mismatched base")
        if "updated" in revision:
            actual[name] = digest(revision["updated"].encode())
            require(actual[name] == revision["after"], "mismatched result")
    graph = result["native_graph"]
    paths = {n["id"]: n["attrs"]["path"] for n in graph["nodes"] if n["type"] == "CodeSource"}
    bindings = [paths[e["tgt"]] for e in sorted(graph["edges"], key=lambda e: e["src"])
                if e["type"] == "targets"]
    return {"status": status, "reproduced": actual == expected,
            "targets": bindings, "changed": actual}


def trial(siblings, case, expected):
    repo = siblings / case["repo"]
    subject = git(repo, "show", "-s", "--format=%s", case["commit"]).decode().strip()
    parent = git(repo, "rev-parse", case["commit"] + "^").decode().strip()
    sources = pool(repo, parent, expected)
    known = {k: sources[k] for k in expected}
    lines = [s for s in case["instructions"] if not s.startswith("In ")]
    guesses = lexical(lines, sources)
    text_result = None
    if all(guesses):
        instructions = "\n".join(f"In {name}\n{line}" for name, line in zip(guesses, lines))
        text_result = propose(instructions, sources)
    selection = "In matching file\n" + "\n".join(lines)
    result = propose(selection, sources)
    report = {
        "case": case.get("case", "sdk-office"), "repo": case["repo"], "parent": parent,
        "commit": case["commit"], "subject": subject, "instructions": lines,
        "pool": {name: digest(text.encode()) for name, text in sources.items()},
        "expected": expected,
        "subject_with_files": observation(propose(subject, known), expected, known),
        "named": observation(propose("\n".join(case["instructions"]), known), expected, known),
        "lexical": {"guesses": guesses, **observation(text_result, expected, sources)},
        "declarations": observation(result, expected, sources),
    }
    if report["declarations"]["reproduced"]:
        revised = {r["path"]: r.get("updated", sources[r["path"]]) for r in result["revisions"]}
        require(propose(selection, revised)["status"] == "already_satisfied", "not idempotent")
    return report


def summary(rows):
    return {
        method: dict(Counter("reproduced" if row[method]["reproduced"] else row[method]["status"]
                             for row in rows))
        for method in ("subject_with_files", "named", "lexical", "declarations")
    }


def run(siblings):
    prior = json.loads(PRIMARY.read_bytes())
    cases = json.loads(CASES.read_bytes())
    expected = {c["commit"]: {c["path"]: c["output_sha256"]} for c in prior["cases"]}
    office = json.loads(OFFICE.read_bytes())
    cases.append(office)
    expected[office["commit"]] = office["first_proposal"]
    rows = [trial(siblings, case, expected[case["commit"]]) for case in cases]
    inputs = [Path(__file__), CASES, OFFICE, PRIMARY, ROOT / "domains/repository_coding.py",
              CRATE / "Cargo.lock", CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]
    return {
        "schema": "ocelot.repository_localization.v1",
        "scope": "Retrospective selection from a supplied pool containing the targets. "
                 "Reproduction means the exact changed paths and output hashes of previously "
                 "tested edits. No additional behavior checks, independent tickets or model.",
        "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
        "summary": summary(rows), "cases": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    report = run(args.siblings.resolve())
    print(report["summary"])
    args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
