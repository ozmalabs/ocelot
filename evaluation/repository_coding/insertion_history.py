"""Give only the first insertion to the graph. Grade whole files and completed controls separately."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from . import directory_history as study
from .mixed_history import HUNK, OPTIONS
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, git, version

PRIOR = "4b60edc7ff28c6cb68ec8921da57963bf4da5126"
PARTS = ("earlier", "later")


def example(repo, parent, revision, path):
    for ref in (parent, revision):
        info = git(repo, "ls-tree", "-l", ref, "--", path).split()
        if (len(info) != 5 or info[0] not in {"100644", "100755"} or info[1] != "blob"
                or int(info[3]) > 262144 or info[4] != path):
            return "file"
    try:
        patch = git(repo, "diff", *OPTIONS, "--no-color", "--diff-algorithm=myers", "--no-indent-heuristic",
                    "--unified=0", "--inter-hunk-context=0", parent, revision, "--", path)
        original, goal = (version(repo, ref, path) for ref in (parent, revision))
    except UnicodeDecodeError:
        return "encoding"
    if any(study.history.outside(line) for line in patch.splitlines() if line.startswith(("+", "-"))):
        return "excluded"
    if "\0" in original + goal or "\r" in original + goal or not (original.endswith("\n") and goal.endswith("\n")):
        return "lines"
    spans = HUNK.findall(patch)
    if not spans or any(removed != "0" for _, removed, _, _ in spans):
        return "not_insertion"
    # Check that the hunks describe every byte before showing any example.
    contents = original.encode().splitlines(keepends=True)
    length = len(contents)
    target = goal.encode().splitlines(keepends=True)
    for i, (old, _, new, added) in enumerate(spans):
        start = int(new) - 1
        require(start == int(old) + len(contents) - length, "shifted insertion")
        contents[start:start] = target[start:start + int(added or "1")]
        if not i:
            working = b"".join(contents).decode()
    require(b"".join(contents) == goal.encode(), "incomplete reconstruction")
    return dict(path=path, original=original, working=working), len(spans)


def prepare(siblings, history, folder):
    seen = study.history.prior(PRIOR) | {row["id"] for row in study.read(history / "keys.json").values()}
    folder.mkdir(mode=0o700)
    totals, tasks, keys = defaultdict(Counter), {part: {} for part in PARTS}, {}
    unique = set()
    for project, tip in sorted(study.TIPS.items()):
        repo = siblings / project
        accepted = []
        for revision, parent, entries in study.changes(repo, tip):
            if revision in seen:
                continue
            for added, removed, path in entries:
                if removed != "0" or not added.isdigit() or not 1 <= int(added) <= 64 or not study.ordinary(path):
                    continue
                totals[project]["candidates"] += 1
                item = example(repo, parent, revision, path)
                if isinstance(item, str):
                    totals[project][item] += 1
                    continue
                data, hunks = item
                identity = digest([data["original"], data["working"]])
                if identity in unique:
                    totals[project]["duplicate"] += 1
                    continue
                unique.add(identity)
                key = digest([project, revision, path])
                totals[project]["included"] += 1
                accepted.append((key, revision))
                keys[key] = dict(project=project, revision=revision, parent=parent, path=path, hunks=hunks,
                                 input=write(folder / key, data))
        revisions = list(dict.fromkeys(revision for _, revision in accepted))
        later = set(revisions[:(len(revisions) + 2) // 3])
        for key, revision in accepted:
            part = "later" if revision in later else "earlier"
            keys[key]["part"] = part
            tasks[part][key] = keys[key]["input"]
        print(project, dict(totals[project]), flush=True)
    print(write(folder / "keys.json", dict(selection=totals, keys=keys, tips=study.TIPS)))
    for part, records in tasks.items():
        print(part, len(records), write(folder / f"{part}.json", records))


def ask_inside(path, original, working):
    """Independently try the existing within-unit comparison, without a grammar name or a site."""
    from contextlib import closing
    from tempfile import TemporaryDirectory

    from substrate.world_adapter import WorldAdapter

    with TemporaryDirectory() as temp:
        state = Path(temp) / "question"
        with closing(WorldAdapter(seeds=())) as world:
            try:
                first = world.preview_working_edits(path, working, parent=original, within=True)
            except ValueError as exc:
                return dict(pattern="refused", reason=str(exc))
            questions = first["questions"]
            result = dict(pattern=first["pattern"], questions=len(questions), accepted=False)
            if first["patch"]:
                return dict(result, automatic=True, patch=first["patch"], after={path: first["after"]})
            if len(questions) != 1 or not questions[0].get("trial") or "use" not in questions[0].get("options", {}):
                return result
            world.save(state)
        with closing(WorldAdapter.load(state)) as again:
            result["accepted"] = True
            try:
                second = again.answer_working_edit(path, working, first["request_id"], "use")
            except ValueError as exc:
                return dict(result, reason=str(exc))
            if second["patch"]:
                return dict(result, patch=second["patch"], after={path: second["after"]})
            return result


def submit(folder, part, output, *, within=False):
    """Fresh process and graph per input. No access to the scoring key is needed."""
    import json
    import subprocess
    import sys

    inputs = study.read(folder / f"{part}.json")
    output.mkdir(mode=0o700)
    records = {}
    operation = "insertion_history import ask_inside" if within else "directory_trial import ask_about_rows"
    code = (f"import json,sys;from evaluation.repository_coding.{operation} as ask;"
            "print(json.dumps(ask(**json.load(sys.stdin))))")
    for i, (key, fingerprint) in enumerate(inputs.items(), 1):
        raw = (folder / key).read_bytes()
        require(study.sha(raw) == fingerprint, "changed example")
        try:
            response = json.loads(subprocess.check_output([sys.executable, "-c", code], input=raw, timeout=60))
        except subprocess.TimeoutExpired:
            response = dict(pattern="timeout")
        records[key] = write(output / key, response)
        if i % 10 == 0:
            print(i, "/", len(inputs), flush=True)
    seal = dict(inputs=digest(inputs), records=records)
    if within:
        seal["within"] = True
    print(write(output / "seal.json", seal))


def check_response(item, reply, *, within=False):
    from .binding_transfer import apply

    first = item["working"]
    edited = bool(reply.get("patch"))
    if within:
        accepted, direct = reply.get("accepted", False), reply.get("automatic", False)
        require(not accepted or (not direct and reply.get("questions") == 1), "unexpected answer")
        require(edited == bool(reply.get("after")) and (direct == edited or accepted), "missing approval")
    else:
        require(edited == bool(reply.get("after")) == (reply["pattern"] == "review")
                and reply.get("questions", 0) == int(edited), "question and answer disagree")
    if not edited:
        return first
    path = item["path"]
    require(reply["after"].keys() == {path}, "unexpected destination")
    proposal = dict(patch=reply["patch"], before=study.sha(first.encode()), after=reply["after"][path],
                    status="preview")
    return apply(dict(path=path, working=first), proposal)


def grade(siblings, folder, part, output):
    manifest = study.read(folder / "keys.json")
    tasks = study.read(folder / f"{part}.json")
    seal = study.read(output / "seal.json")
    within = seal.get("within", False)
    require(manifest["tips"] == study.TIPS, "different project revisions")
    keys = {k: r for k, r in manifest["keys"].items() if r["part"] == part}
    require(tasks == {k: r["input"] for k, r in keys.items()}, "wrong partition")
    require(digest(tasks) == seal["inputs"] and tasks.keys() == seal["records"].keys(), "wrong seal")
    totals, projects, hunks, reasons = Counter(), defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for key, row in keys.items():
        repo = siblings / row["project"]
        require(key == digest([row["project"], row["revision"], row["path"]]), "changed key")
        require(study.sha((folder / key).read_bytes()) == tasks[key], "changed input")
        require(study.sha((output / key).read_bytes()) == seal["records"][key], "changed response")
        item = study.read(folder / key)
        require(git(repo, "rev-parse", row["revision"] + "^").strip() == row["parent"], "wrong parent")
        require((item, row["hunks"]) == example(repo, row["parent"], row["revision"], row["path"]),
                "wrong demonstration")
        reply = study.read(output / key)
        proposed = check_response(item, reply, within=within)
        goal = version(repo, row["revision"], row["path"])
        control = item["working"] == goal
        require(control == (row["hunks"] == 1), "bad control")
        changed = proposed != item["working"]
        if control:
            result = "unwanted" if changed else "unchanged"
        else:
            result = "exact" if proposed == goal else "wrong" if changed else "miss"
        kind = "controls" if control else "targets"
        label = "one" if control else "two" if row["hunks"] == 2 else "more"
        for scores in (totals, projects[row["project"]], hunks[label]):
            scores[kind] += 1
            scores[result] += 1
            scores["questions"] += reply.get("questions", 0)
            scores["accepted"] += int(reply.get("accepted", False) if within else changed)
            if within:
                scores["automatic"] += int(reply.get("automatic", False))
            scores["repeated"] += int(reply.get("repeated", False))
        reasons[kind][reply["pattern"]] += 1
    report = dict(part=part, inputs=seal["inputs"], predictions=digest(seal),
                  selection=study.sha((folder / "keys.json").read_bytes()), files=manifest["selection"],
                  totals=totals, projects=projects, hunks=hunks, reasons=reasons)
    if within:
        report["within"] = True
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="stage", required=True)
    build = sub.add_parser("prepare")
    for name in ("siblings", "history", "folder"):
        build.add_argument(name, type=Path)
    for method in ("submit", "grade"):
        cmd = sub.add_parser(method)
        if method == "grade":
            cmd.add_argument("siblings", type=Path)
        cmd.add_argument("folder", type=Path)
        cmd.add_argument("part", choices=PARTS)
        cmd.add_argument("output", type=Path)
        if method == "grade":
            cmd.add_argument("report", type=Path)
        else:
            cmd.add_argument("--within", action="store_true")
    args = parser.parse_args()
    if args.stage == "prepare":
        prepare(args.siblings, args.history, args.folder)
    elif args.stage == "submit":
        submit(args.folder, args.part, args.output, within=args.within)
    else:
        print(write(args.report, grade(args.siblings, args.folder, args.part, args.output)))


if __name__ == "__main__":
    main()
