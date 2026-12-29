"""Test a saved practice on another file. Only grade reads the other file's answer."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from . import binding_transfer as study
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, git, version
from .transfer import worked_inputs as worked


def roster(repo, entry, counts):
    parent, key, lesson = (entry[k] for k in ("parent", "id", "path"))
    directory = Path(lesson).parent.parts

    def proximity(path):
        shared = 0
        for a, b in zip(directory, Path(path).parent.parts):
            if a != b:
                break
            shared += 1
        return -shared, worked.order({"id": key, "path": path})

    stats = git(repo, "diff-tree", "-r", "--no-renames", "--no-ext-diff", "--no-textconv",
                "--numstat", parent, key)
    changed = {p: (a, b) for a, b, p in (line.split("\t", 2) for line in stats.splitlines())}
    names = git(repo, "ls-tree", "-r", "--name-only", parent).splitlines()
    suffix = Path(lesson).suffix
    eligible = [p for p in names if p != lesson and p.endswith(suffix) and worked.CODE.fullmatch(p)
                and not {".ozagia", ".git"} & set(p.split("/")) and not worked.history.outside(p)]
    control = False
    for path in sorted(eligible, key=lambda p: (p not in changed, proximity(p))):
        unchanged = path not in changed
        if unchanged and control:
            break
        if not unchanged:
            a, b = changed[path]
            if a != b or not a.isdigit() or not 1 <= int(a) <= 64:
                counts["other_diff_size"] += 1
                continue
        meta = git(repo, "ls-tree", "-l", parent, "--", path).split()
        if (len(meta) != 5 or meta[0] not in {"100644", "100755"} or meta[1] != "blob"
                or int(meta[3]) > worked.MAX_SIZE):
            counts["size_or_mode"] += 1
            continue
        try:
            source = version(repo, parent, path)
        except UnicodeDecodeError:
            counts["encoding"] += 1
            continue
        if "\0" in source:
            counts["binary"] += 1
            continue
        control = unchanged
        counts["control" if unchanged else "changed"] += 1
        yield {"path": path, "working": source}, unchanged
    if not control:
        counts["no_control"] += 1


def teach(item, checkpoint):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as agent:
        try:
            reply = agent.preview_working_edits(**item)
        except ValueError:
            return None
        agent.save(checkpoint)
    return reply


def submit(item, checkpoint, taught):
    from substrate.world_adapter import WorldAdapter
    from substrate_rs import NodeID

    if taught is None:
        return {"status": "refusal", "reason": "teaching input or proposal", "patch": ""}
    lesson, = taught["lesson_ids"]
    with closing(WorldAdapter.load(checkpoint)) as agent:
        try:
            reply = agent.preview_working_edits(**item, lesson_id=lesson)
        except ValueError as exc:
            return {"status": "refusal", "reason": str(exc), "patch": ""}
        old, new = (agent.s.neighbours(NodeID(r["request_id"]), "used_binding_pattern")
                    for r in (taught, reply))
        reply["reused"] = len(old) == 1 and old == new
        return reply


def run(siblings, folder, output, grade):
    selection = (study.REPORT / "selection.json").read_bytes()
    counts, inputs, replies, projects = Counter(), [], [], {}
    if not grade:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as tmp:
        checkpoint = Path(tmp) / "world"
        for number, entry in enumerate(json.loads(selection)["files"], 1):
            name, key = entry["project"], entry["id"]
            repo = siblings / name
            lesson = study.case(folder, entry)
            if grade:
                pair = worked.pairs(lesson["parent"], lesson["working"], (2,), adjacent=True)
            else:
                taught = teach(lesson, checkpoint)
            observed = set()
            for item, control in roster(repo, entry, counts):
                pin = digest([key, item, control])
                inputs.append(pin)
                file = output / f"{pin}.json"
                if not grade:
                    replies.append(write(file, submit(item, checkpoint, taught)))
                    continue
                raw = file.read_bytes()
                replies.append(study.sha(raw))
                proposal = json.loads(raw)
                expected = version(repo, key, item["path"])
                require((expected == item["working"]) == control, "bad control")
                group = projects.setdefault(name, {}).setdefault("control" if control else "changed",
                                                                 Counter())
                if control not in observed:
                    group["commits"] += 1
                    observed.add(control)
                group["files"] += 1
                group["refused"] += proposal["status"] == "refusal"
                group["reused"] += bool(proposal.get("reused"))
                group["questions"] += len(proposal.get("questions", []))
                reference = study.literal(item["working"], [(0, a, b) for _, a, b in pair])
                for method, result in [("agent", study.apply(item, proposal)), ("literal", reference)]:
                    status, todo, right, wrong = study.score(item["working"], result, expected, ())
                    group[f"{method}_{status}"] += 1
                    group[f"{method}_right"] += right
                    group[f"{method}_wrong_lines"] += wrong
                    if (control, method, status) not in observed:
                        group[f"{method}_{status}_commits"] += 1
                        observed.add((control, method, status))
                    if method == "agent":
                        group["remaining"] += todo
            print(number, name, len(inputs), flush=True)
    seal = dict(selection=study.sha(selection), roster=digest(inputs), answers=digest(replies),
                counts=counts)
    if grade:
        require(seal == json.loads((output / "seal.json").read_bytes()), "changed run")
        print(write(output / "result.json", dict(seal=seal, projects=projects)))
    else:
        print(write(output / "seal.json", seal))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="the two-edit demonstration inputs")
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--grade", action="store_true")
    args = parser.parse_args()
    run(args.siblings, args.folder, args.output, args.grade)
