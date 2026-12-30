"""Apply one scope label to an already sealed automatic comparison.

Run teacher separately. The two replays get only the observed files,
saved first replies and one bit per question. Both start from the
same saved graph. Score them with select_structure.grade.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .select_structure import MODES, roster

VIEWS = ("clarified", "reversed")


def question(reply):
    offered = [row for row in reply["questions"] if "unit_scope" in row] if reply.get("questions") else []
    if not offered:
        return None
    require(len(offered) == 1 and not reply["patch"] and not reply["lesson_ids"], "unbound scope question")
    require(reply["pattern"] == "ambiguous_unit" and set(offered[0]["unit_scope"]) == {"yes", "no"},
            "unexpected alternatives")
    return offered[0]


def cases(folder, first, manifest):
    require(manifest["views"] == ["auto"], "expect the automatic comparison only")
    for mode in MODES:
        inputs = folder / mode
        pin, files = roster(inputs, mode)
        receipts = manifest["runs"][mode]
        require(receipts["selection"] == pin and receipts["responses"].keys() == files.keys(), "changed roster")
        for key, row in files.items():
            item = units.checked(inputs / f"{key}.json", row["input"])
            result = units.checked(first / f"{mode}-{key}.auto", receipts["responses"][key]["auto"])
            yield mode, key, item, result, row


def label(item, edits, site):
    """Translate zero-based source byte spans to working line and byte column."""
    parent, working = (item[k].encode() for k in ("parent", "working"))
    require(working == units.replace(parent, edits[:2]), "changed teaching edits")
    for start, end, _ in edits[2:]:
        offset = start + sum(len(t.encode()) - (j - i) for i, j, t in edits[:2] if j <= start)
        require(working.startswith(parent[start:end], offset), "changed address")
        line = 1 + working.count(b"\n", 0, offset)
        column = offset - working.rfind(b"\n", 0, offset)
        if (line, column) == (site["line"], site["column"]):
            return "yes"
    return "no"


def teacher(folder, first, output):
    raw = (first / "submissions.json").read_bytes()
    labels = {}
    for mode, key, item, reply, row in cases(folder, first, json.loads(raw)):
        if site := question(reply):
            edits = units.checked(folder / mode / f"{key}.held", row["held"])
            labels[f"{mode}-{key}"] = label(item, edits, site)
    print(len(labels), "scope labels")
    print(write(output, dict(submissions=study.sha(raw), labels=labels)))


def replay(item, first, answer, folder):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as initial:
        repeat = initial.preview_working_edits(**item, unit="auto")
        require(repeat == first, "could not reproduce the sealed question")
        initial.save(folder / "question")
    replies = {}
    other = {"yes": "no", "no": "yes"}[answer]
    for view, choice in zip(VIEWS, (answer, other), strict=True):
        with closing(WorldAdapter.load(folder / "question")) as agent:
            try:
                result = agent.preview_working_edits(**item, unit="auto", scope_answer=(first["request_id"], choice))
            except ValueError as error:
                result = dict(status="refusal", reason=str(error), patch="")
            if result["status"] != "refusal":
                require(result["selection"]["answered"] == choice, "ignored label")
                require(result["unit"] == question(first)["unit_scope"][choice], "wrong scope")
            replies[view] = dict(result, scope_answer=choice)
    return replies


def worker():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    with TemporaryDirectory() as work:
        print(json.dumps(replay(**json.load(sys.stdin), folder=Path(work))))


def submit(folder, first, answers, output):
    raw = (first / "submissions.json").read_bytes()
    given = json.loads(answers.read_bytes())
    require(given["submissions"] == study.sha(raw), "changed first submission")
    labels = given["labels"]
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    seal = json.loads(raw)
    runs = {mode: dict(selection=seal["runs"][mode]["selection"], responses={}) for mode in MODES}
    for mode, key, item, reply, _ in cases(folder, first, seal):
        name = f"{mode}-{key}"
        if question(reply):
            payload = json.dumps(dict(item=item, first=reply, answer=labels.pop(name))).encode()
            proc = subprocess.run([sys.executable, "-m", __spec__.name, "worker"], input=payload, stdout=subprocess.PIPE)
            proc.check_returncode()
            replies = json.loads(proc.stdout)
            print(name[:19], *(replies[v]["status"] for v in VIEWS), flush=True)
        else:
            replies = {view: reply for view in VIEWS}
        runs[mode]["responses"][key] = {v: write(output / f"{name}.{v}", replies[v]) for v in VIEWS}
    require(not labels, "unexpected answers")
    print(write(output / "submissions.json", dict(views=VIEWS, runs=runs, first=study.sha(raw),
                                                  labels=study.sha(answers.read_bytes()))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("worker")
    for command in ("teacher", "submit"):
        action = sub.add_parser(command)
        action.add_argument("folder", type=Path)
        action.add_argument("first", type=Path)
        if command == "submit":
            action.add_argument("answers", type=Path)
        action.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.action == "teacher":
        teacher(args.folder, args.first, args.output)
    elif args.action == "submit":
        submit(args.folder, args.first, args.answers, args.output)
    else:
        worker()
