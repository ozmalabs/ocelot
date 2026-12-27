"""Replay the original instructed changes using all eligible files of each Git parent."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import discover
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.locate import CASES, OFFICE, PRIMARY, observation
from evaluation.repository_coding.run import CRATE, digest, git, require


def input_hashes():
    inputs = [Path(__file__), CASES, OFFICE, PRIMARY, ROOT / "domains/repository_coding.py",
              ROOT / "domains/repository_snapshot.py", Path(__file__).with_name("locate.py"),
              CRATE / "Cargo.lock", CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]
    return {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs}


def run(siblings):
    prior = json.loads(PRIMARY.read_bytes())
    expected = {c["commit"]: {c["path"]: c["output_sha256"]} for c in prior["cases"]}
    office = json.loads(OFFICE.read_bytes())
    expected[office["commit"]] = office["first_proposal"]
    rows = []
    for case in [*json.loads(CASES.read_bytes()), office]:
        repo, commit = siblings / case["repo"], case["commit"]
        parent = git(repo, "rev-parse", commit + "^").decode().strip()
        subject = git(repo, "show", "-s", "--format=%s", commit).decode().strip()
        _, sources, omitted = read_commit(repo, parent, include_html=False)
        lines = [line for line in case["instructions"] if not line.startswith("In ")]
        guidance = "\n".join(lines)
        result = discover(subject, sources, instructions=guidance)
        observed = observation(result, expected[commit], sources)
        if observed["reproduced"]:
            revised = {r["path"]: r["updated"] for r in result["revisions"] if "updated" in r}
            repeat = discover(subject, {**sources, **revised}, instructions=guidance)
            require(repeat["status"] == "already_satisfied", repeat["reason"])
            observed["idempotent"] = True
        rows.append({"case": case.get("case", "sdk-office"), "repo": case["repo"],
                     "commit": commit, "parent": parent, "ticket": subject, "guidance": lines,
                     "expected": expected[commit], "omitted": omitted, "outcome": observed,
                     **{k: result[k] for k in ("files", "bytes", "corpus_sha256")}})
    return {"schema": "ocelot.repository_discovery.v1",
            "scope": "Development cases with all explicit operations but no In <file> lines. "
                     "The subject supplies search terms. Reproduction requires the exact prior "
                     "output hashes. This is neither a new task sample nor a new behavioral run.",
            "inputs": input_hashes(), "cases": rows,
            "summary": dict(Counter("reproduced" if r["outcome"]["reproduced"]
                                    else r["outcome"]["status"] for r in rows))}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    result = run(args.siblings.resolve())
    args.report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(result["summary"])
