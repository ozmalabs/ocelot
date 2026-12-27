"""Review the sealed sibling requests and select two supervised follow-ups."""
import argparse
from collections import Counter
import json
from pathlib import Path

from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..repair.grade import rank
from ..run import require
from . import grade, updates
from .inputs import git


def answers(root, path, ranges=updates.RANGES):
    data = json.loads(path.read_bytes())
    require(data["schema"] == "ocelot.transfer.update_answers.v1", "wrong answer format")
    folder = path.with_suffix(".private")
    rows = updates.history(root, ranges)
    require(len(rows) == len(data["cases"]), "incomplete answer set")
    held = []
    for row, result in zip(rows, data["cases"], strict=True):
        raw = (folder / (row["id"] + ".json")).read_bytes()
        item = json.loads(raw)
        meta, answer = item["inputs"], item["answer"]
        require(dict(meta, status=answer["status"], answer_sha256=sha(raw)) == result, "answer changed")
        require(all(meta[k] == v for k, v in row.items()), "different sibling history")
        ticket = updates.subject(root / row["project"], row["id"])
        require(meta["ticket_sha256"] == sha(ticket.encode()), "subject changed")
        require(updates.excluded(ticket) == (answer["status"] == "excluded"), "different subject eligibility")
        held.append((meta, answer))
    require(Counter(a["status"] for _, a in held) == data["totals"], "wrong answer counts")
    return held


def production(project, path):
    if project == "ozma-sdk":
        return ((path.startswith("python/ozma_sdk/") and path.endswith(".py"))
                or (path.startswith("rust/src/") and path.endswith(".rs")))
    return path.startswith("graph/studio/") and path.endswith((".mjs", ".js", ".html"))


def candidate(project, changes, modified, files):
    source = sorted(path for path in changes if production(project, path))
    tests = sorted(path for path in changes if path.startswith(
        ("conformance/", "rust/tests/", "python/tests/", "graph/tests/")))
    if (not 1 <= len(source) <= 2 or not tests or not set(source) <= modified.intersection(files)
            or any(changes[path] is None for path in source)):
        return None
    lines = sum(changes[path] for path in source)
    if not 1 <= lines <= 64:
        return None
    return dict(source=source, tests=tests, other=sorted(set(changes) - set(source) - set(tests)), lines=lines)


def diff(repo, meta):
    revisions = [meta["parent"], meta["id"]]
    modified = git(repo, "diff", "--no-renames", "--diff-filter=M", "--name-only", "-z", *revisions)
    changes = {}
    for entry in git(repo, "diff", "--numstat", "--no-renames", "-z", *revisions).split("\0"):
        if entry:
            added, removed, path = entry.split("\t", 2)
            changes[path] = None if "-" in (added, removed) else int(added) + int(removed)
    return changes, set(modified.split("\0")) - {""}


def measure(root, meta, answer):
    project = meta["project"]
    repo = root / project
    data = dict(project=project, id=meta["id"], status=answer["status"])
    if answer["status"] in ("excluded", "unavailable_parent"):
        return data, None
    files = updates.snapshot(repo, meta)
    require(len(files) == meta["files"] and corpus_id(files) == meta["corpus_sha256"], "source changed")
    if "engine" in answer:
        require(answer["corpus_sha256"] == meta["corpus_sha256"] and not answer["trials"], "wrong input or trial")
    changes, modified = diff(repo, meta)
    visible = files.keys() & changes.keys()
    source = {path for path in visible if production(project, path)}
    lead_paths = [item["path"] for item in answer.get("leads", [])]
    require(len(lead_paths) <= 10 and set(lead_paths) <= files.keys(), "unexpected search scope")
    data.update(changed=len(changes), visible=len(visible), production=len(source),
                rank=rank(answer, visible), production_rank=rank(answer, source))
    result = grade.patch(files, answer)
    if result:
        path = result["path"]
        data["proposed"] = dict(path=path, patch_sha256=sha(answer["patch"].encode()),
                                identical=path in modified and result["updated"] == git(
                                    repo, "cat-file", "blob", meta["id"] + ":" + path))
    return data, candidate(project, changes, modified, files)


def totals(rows):
    return dict(cases=len(rows), statuses=Counter(row["status"] for row in rows),
                visible=sum(bool(row.get("visible")) for row in rows),
                found=sum(bool(row.get("rank")) for row in rows),
                first=sum(row.get("rank") == 1 for row in rows),
                production=sum(bool(row.get("production")) for row in rows),
                production_found=sum(bool(row.get("production_rank")) for row in rows),
                production_first=sum(row.get("production_rank") == 1 for row in rows))


def review(root, path, ranges=updates.RANGES):
    held = answers(root, path, ranges)
    rows, chosen = [], {}
    for meta, answer in held:
        row, match = measure(root, meta, answer)
        row["eligible"] = match is not None
        rows.append(row)
        if match:
            # History is ordered from the oldest parent to the newest.
            chosen[meta["project"]] = dict(match, parent=meta["parent"], id=meta["id"])
    summary = {p: totals([r for r in rows if r["project"] == p]) for p in ranges}
    return dict(schema="ocelot.transfer.update_review.v1", answers_sha256=sha(path.read_bytes()),
                cases=rows, totals=summary, selected=chosen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--third", action="store_true", help="check the next 41 first-parent changes")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, review(args.siblings, args.answers, updates.THIRD if args.third else updates.RANGES)))


if __name__ == "__main__":
    main()
