"""Reveal the held-out lines only after all predictions have been archived."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from evaluation.repository_coding.pilot import transfer
from evaluation.repository_coding.run import digest, git, require

SEALED = ROOT / "evaluation/reports/ocelot_coding_transfer_20261226.json"


def sites(repo, trial):
    keys = trial["examples"] + [trial["target"]]
    paths = list(dict.fromkeys(key["path"] for key in keys))
    lookup = {(s.path, s.line): s for s in transfer.changes(repo, trial["parent"], trial["commit"], paths)}
    result = [lookup[key["path"], key["line"]] for key in keys]
    require([s.key() for s in result] == keys, "changed site")
    require(digest(transfer.instructions(*result[:2]).encode()) == trial["instructions_sha256"],
            "changed lesson")
    return result


def target(repo, trial, site):
    """Only apply the held-out hunk, leaving all other edits out."""
    parent = git(repo, "show", f"{trial['parent']}:{site.path}")
    child = git(repo, "show", f"{trial['commit']}:{site.path}")
    require(digest(parent) == trial["whole_file"]["input_sha256"], "changed file")
    rows = parent.splitlines(keepends=True)
    start = site.line - 1
    new = site.new_line - 1
    replaced = child.splitlines(keepends=True)[new:new + len(site.replacement)]
    require(b"".join(replaced).decode().splitlines() == site.replacement, "changed replacement")
    return b"".join(rows[:start] + replaced + rows[start + len(site.old):])


def score(repo, row):
    first, second, held = sites(repo, row)
    _, source = transfer.excerpt(held.lang, held.before)
    require(digest(source.encode()) == row["excerpt"]["input_sha256"], "changed excerpt")
    after = held.pair()["after"]
    expected = digest(transfer.excerpt(held.lang, after)[1].encode()) if after is not None else None
    whole = digest(target(repo, row, held))
    return {"repo": repo.name, "commit": row["commit"], "target": held.key(),
            "examples_in_target_file": sum(s.path == held.path for s in [first, second]),
            "expected_excerpt_sha256": expected, "expected_file_sha256": whole,
            "excerpt_exact": bool(expected and row["excerpt"]["prediction_sha256"] == expected),
            "whole_file_exact": row["whole_file"]["prediction_sha256"] == whole}


def run(siblings):
    batch = json.loads(SEALED.read_bytes())
    require(batch["driver_sha256"] == digest(Path(transfer.__file__).read_bytes()), "changed selection")
    return {"schema": "ocelot.coding_transfer_scores.v1",
            "sealed_sha256": digest(SEALED.read_bytes()), "driver_sha256": digest(Path(__file__).read_bytes()),
            "scope": "Exact held-out replacement in isolation and in the entire original file. "
                     "No deductions about behavioral correctness.",
            "trials": [score(siblings / name, row) for name, repo in batch["repositories"].items()
                       for row in repo["trials"]]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
