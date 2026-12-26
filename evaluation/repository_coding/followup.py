"""Score a subsequent time window, without reading any reference patch.

Only names of modified files, commit subjects and the parent file contents
are materialized. The changed source can include tests. No program, command
from a workflow or repository test is executed here.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains.repository_coding import propose
from evaluation.repository_coding.run import CRATE, digest, execute, git, require

WINDOWS = {
    "ozmaos": ("8d95c10e57d820b09014aa811e99421cb0cb479f", "79a23f6cc4f7800079b5ab4be22eba131f2309a5"),
    "ozma-sdk": ("ce9eed1aea5e63f32aa0b11e97949c0d1aed7953", "36e4bd0e80e4b9245e958d45482196eac08a3f0d"),
    "ozma": ("1a1d5e8b3b079071ab357f191fdfa26a7fd72b11", "61e05374f1446e22dd6a8429615dcc81fbae7972"),
    "ozmastudio": ("1339f1ea9933f5c8008a1cb6a7825788f81ac38c", "834a5dec65bb94c05a197bf9c1f703c9d37eac40"),
    "ozagia": ("565ac792d64429b9d354397b40c74664a2edf68d", "bf25ddf64aea08094f6cefee16b8e56e2c7d5b53"),
}
SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".rs", ".yaml", ".yml"}
# These instructions cover just the workflow trigger portion of two changes.
# The instructor saw file names, titles and parent files but no target diffs.
PROBES = (
    ("ozma", "983d3d80f5d0507ed107cc17b2e4ec85d9a321b1", ".github/workflows/android-e2e.yml",
     ["controller/requirements.txt", ".github/workflows/android-e2e.yml"]),
    ("ozma-sdk", WINDOWS["ozma-sdk"][1], ".github/workflows/live-projections.yml",
     [f"conformance/suites/python/test_{test}.py" for test in
      ("layout_preference", "linked_reading_denial", "writer_interrupted")]),
)


def parent_files(repo, commit):
    parent = git(repo, "rev-parse", commit + "^").decode().strip()
    names = git(repo, "diff", "--name-only", "-z", "--diff-filter=M", parent, commit)
    changed = [p.decode() for p in names.split(b"\0") if p]
    sources = {p: git(repo, "show", f"{parent}:{p}").decode()
               for p in changed if Path(p).suffix in SUFFIXES}
    return parent, changed, sources


def subject_trial(base, project, commit):
    repo = base / project
    parent, changed, sources = parent_files(repo, commit)
    title = git(repo, "show", "-s", "--format=%s", commit).decode().strip()
    result = propose(title, sources) if sources else {"status": "no_supported_modified_source"}
    return {
        "repo": project, "parent": parent, "commit": commit, "subject": title,
        "modified": changed, "inputs": {p: digest(text.encode()) for p, text in sources.items()},
        "status": result["status"], "reason": result.get("reason"),
        "patch_sha256": digest(result["patch"].encode()) if result.get("patch") else None,
    }


def watch_probe(repo, revision, path, paths):
    import yaml
    parent, _, sources = parent_files(repo, revision)
    original = sources[path]
    lines = [f'Watch "{p}" on push and pull_request.' for p in paths]
    result = propose("\n".join(lines), {path: original})
    require(result["status"] == "proposed", str(result["reason"]))
    revision_row, = result["revisions"]
    revised = revision_row["updated"]
    before, after = (yaml.load(s, Loader=yaml.BaseLoader) for s in (original, revised))
    checks = []
    for event in ("push", "pull_request"):
        triggers = after["on"][event]["paths"]
        for name in paths:
            require(name not in before["on"][event]["paths"] and triggers.count(name) == 1, name)
            triggers.remove(name)
            checks.append([event, name])
    require(before == after, "other workflow settings changed")
    require(propose("\n".join(lines), {path: revised})["status"] == "already_satisfied", path)
    return {
        "repo": repo.name, "parent": parent, "commit": revision, "path": path,
        "instructions": lines, "introduced": checks, "preserved_other_settings": True,
        "idempotent": True, "output_sha256": digest(revised.encode()),
    }


def run(siblings):
    rows = []
    for name, (start, end) in WINDOWS.items():
        revisions = git(siblings / name, "rev-list", "--reverse", "--first-parent",
                        start + ".." + end).decode().splitlines()
        rows.extend(subject_trial(siblings, name, commit) for commit in revisions)
    return {
        "schema": "ocelot.repository_followup.v1",
        "scope": "Every new first-parent commit from the second fetch. Give the subject and "
                 "all supported modified parent files. A commit can also require new files, "
                 "other languages or context beyond that provided. Workflow probes are partial.",
        "windows": WINDOWS,
        "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes())
                   for p in [Path(__file__), ROOT / "domains/repository_coding.py", CRATE / "Cargo.lock",
                             CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]},
        "summary": dict(Counter(r["status"] for r in rows)),
        "subjects": rows,
        "partial_probes": [watch_probe(siblings / repo, rev, path, paths)
                           for repo, rev, path, paths in PROBES],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    result = run(args.siblings.resolve())
    print(result["summary"])
    args.report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
