"""Seal predictions from subject and eligible parent only, then score changed-file retrieval."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.discovery import input_hashes
from evaluation.repository_coding.locate import lexical
from evaluation.repository_coding.pilot.attempts import snapshot_id
from evaluation.repository_coding.run import digest, git, require, ROOT

EDITOR = "23c00e6c3584ed3319ca91f118fb3fd3b7479e75"
WINDOWS = {
    "ozma-sdk": ("cf589cb940175af46301443716ea4b60df357d7c", "2cbd663de9bc7a1fe59cf932258a979a23b4da38"),
    "ozma": ("d224dc25b242834d825f75dab96e9471c170145e", "ef19787cd1b5d00c309409eb37b5b234b74f9efa"),
}
SEALED = ROOT / "evaluation/reports/ocelot_coding_arrivals_20261226.json"


def subjects(siblings):
    for project, (base, tip) in WINDOWS.items():
        repo = siblings / project
        lines = git(repo, "log", "--first-parent", "--format=%H %P%x09%s", base + ".." + tip)
        for line in lines.decode().splitlines():
            ids, title = line.split("\t", 1)
            commit, parent, *others = ids.split()
            yield dict(repo=project, commit=commit, parent=parent, merge=bool(others), title=title)


def predict(siblings, task):
    repo = siblings / task["repo"]
    revision, files, _ = read_commit(repo, task["parent"], include_html=False)
    require(revision == task["parent"], "incorrect parent")
    result = coding.discover(task["title"], files)
    require(snapshot_id(files) == result["corpus_sha256"], "corpus mismatch")
    control, = lexical([task["title"]], files)
    return {**task, "n": len(files), "corpus_sha256": result["corpus_sha256"],
            "leads": [lead["path"] for lead in result["leads"]], "overlap": control,
            "status": result["status"], "reason": result.get("reason"), "patch": result["patch"]}


def seal(siblings):
    inputs = input_hashes()
    for path, sha in inputs.items():
        require(sha == digest(git(ROOT, "show", f"{EDITOR}:{path}")), f"build at {EDITOR}")
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(predict, siblings, t) for t in subjects(siblings)]
        cases = [job.result() for job in jobs]
    require(len(cases) == 19, "unexpected window")
    return {"schema": "ocelot.coding_arrivals.v1", "editor": EDITOR,
            "scope": "Whole eligible prior repository and subject only. No path hints or tests.",
            "inputs": inputs, "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "driver_sha256": digest(Path(__file__).read_bytes()), "cases": cases}


def is_test(path):
    return bool(re.search(r"(^|/)(tests?|__tests__|conformance)/|(^|/)test_|[._]test[.]", path.lower()))


def score(siblings):
    batch = json.loads(SEALED.read_bytes())
    rows = []
    for task, answer in zip(subjects(siblings), batch["cases"], strict=True):
        require(all(answer[k] == v for k, v in task.items()), "changed case")
        repo = siblings / task["repo"]
        _, files, _ = read_commit(repo, task["parent"], include_html=False)
        require(snapshot_id(files) == answer["corpus_sha256"], "changed corpus")
        names = git(repo, "diff", "--no-ext-diff", "--name-only", "--diff-filter=M", "-z",
                    task["parent"], task["commit"])
        targets = sorted(set(names.decode().split("\0")) & files.keys())
        row = {"commit": task["commit"]}
        for key, paths in (("eligible", targets), ("implementation", [p for p in targets if not is_test(p)])):
            row[key] = {"modified": paths, "overlap": answer["overlap"] in paths,
                        "rank": next((i for i, p in enumerate(answer["leads"], 1) if p in paths), None)}
        rows.append(row)
    return {"schema": "ocelot.coding_arrivals_locations.v1",
            "scope": "First relevant rank among ten leads. Existing eligible modified files only. "
                     "Implementation is a path proxy excluding conventional test and conformance paths.",
            "sealed_sha256": digest(SEALED.read_bytes()), "driver_sha256": digest(Path(__file__).read_bytes()),
            "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--score", action="store_true", help="use the committed first responses")
    args = parser.parse_args()
    result = (score if args.score else seal)(args.siblings.resolve())
    args.report.write_text(json.dumps(result, indent=2) + "\n")
