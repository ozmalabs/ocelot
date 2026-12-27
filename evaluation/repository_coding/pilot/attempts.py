"""Record proposals without reading solutions or running a sibling project."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.locate import lexical
from evaluation.repository_coding.pilot.screen import EDITOR, PILOT
from evaluation.repository_coding.run import digest, git, require

CONTRACTS = PILOT / "contracts.json"


def shortlist(sources, targets):
    """Same pool for both automatic methods. Only this condition knows the files."""
    def key(path):
        depth = max(len(Path(os.path.commonpath([t, path])).parts) for t in targets)
        return path not in targets, -depth, path
    compatible = [p for p in sources if Path(p).suffix in {Path(t).suffix for t in targets}]
    return {p: sources[p] for p in sorted(compatible, key=key)[:16]}


def snapshot_id(sources):
    import hashlib
    corpus = hashlib.sha256()
    for path, text in sorted(sources.items()):
        corpus.update(path.encode() + b"\0" + hashlib.sha256(text.encode()).digest())
    return corpus.hexdigest()


def run(sources, ticket, *, script=False, instructions=None):
    start = time.monotonic()
    calls = 1
    if script:
        name, = lexical([ticket], sources)
        if name:
            result = coding.propose(ticket, {name: sources[name]})
        else:
            result = {"status": "tie_or_no_overlap", "patch": "", "revisions": []}
            calls = 0
        leads = [name] if name else []
    else:
        result = coding.discover(ticket, sources, instructions=instructions)
        leads = [r["path"] for r in result["leads"]]
    elapsed = time.monotonic() - start
    require(elapsed <= 600, "trial exceeded ten minutes")
    if not script:
        require(result["corpus_sha256"] == snapshot_id(sources), "snapshot mismatch")
    changed = {}
    for rev in result["revisions"]:
        path = rev["path"]
        require(digest(sources[path].encode()) == rev["before"], "unexpected input")
        if "updated" in rev:
            require(digest(rev["updated"].encode()) == rev["after"], "unexpected change")
            changed[path] = rev["after"]
    require(bool(changed) == bool(result["patch"]), "patch mismatch")
    return {"status": result["status"], "reason": result.get("reason"), "leads": leads,
            "patch": result["patch"], "changed": changed, "native_calls": calls,
            "elapsed_ms": round(1000 * elapsed, 2)}


def first(case, siblings):
    repo = siblings / case["repo"]
    # The candidate sees the ticket and Git parent only. The changed paths
    # are consulted after both whole-repository calls have returned.
    parent, sources, omitted = read_commit(repo, case["parent"], include_html=False)
    require(parent == case["parent"], "unresolved parent")
    row = {"id": case["id"], "parent": parent, "files": len(sources), "omitted": omitted,
           "corpus_sha256": snapshot_id(sources), "ticket_sha256": digest(case["ticket"].encode())}
    for label in ("ocelot", "script"):
        row[label] = run(sources, case["ticket"], script=label == "script")
    targets = [path for path in case["paths"] if path in sources]
    require(targets, "no eligible path")
    pool = shortlist(sources, targets)
    row["outside_input"] = sorted(set(case["paths"]) - sources.keys())
    row["shortlist"] = list(pool)
    for label in ("ocelot", "script"):
        row[label + "_shortlist"] = run(pool, case["ticket"], script=label == "script")
    return row


def generate(siblings):
    tasks = json.loads(CONTRACTS.read_bytes())
    require(tasks["editor"] == EDITOR, "wrong editor")
    # Guard against accidentally measuring later improvements as the frozen version.
    for path in ("runners/coding", "domains/repository_coding.py", "domains/repository_snapshot.py",
                 "evaluation/repository_coding/locate.py"):
        require(not git(ROOT, "diff", EDITOR, "--", path), f"replay with editor at {EDITOR}")
    results = []
    for case in tasks["cases"]:
        results.append(first(case, siblings))
        print(case["id"], "recorded", flush=True)
    return {"schema": "ocelot.ticket_proposals.v1", "editor": EDITOR,
            "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "driver_sha256": digest(Path(__file__).read_bytes()),
            "contract_sha256": digest(CONTRACTS.read_bytes()),
            "scope": "Unassisted output, then same ticket on a supplied shortlist. "
                     "Elapsed generation includes the local subprocess. No project execution, "
                     "persistent state, solution feedback or interventions. Script uses the "
                     "unique maximum word overlap and the same underlying editor.",
            "cases": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    results = generate(args.siblings.resolve())
    args.report.write_text(json.dumps(results, indent=2) + "\n")
