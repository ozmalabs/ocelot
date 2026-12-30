"""Apply one scope label to an already sealed automatic comparison.

Run teacher separately. The two replays get only the observed files,
saved first replies and one bit per question. Both start from the
same saved graph. Score them with select_structure.grade.

The optional fields step starts at the clarified reply. It tries each
of the three offered responses separately with no further teacher data.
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
FIELDS = ("carry", "fixed", "keep")


def question(reply):
    offered = [row for row in reply["questions"] if "unit_scope" in row] if reply.get("questions") else []
    if not offered:
        return None
    require(len(offered) == 1 and not reply["patch"] and not reply["lesson_ids"], "unbound scope question")
    require(reply["pattern"] == "ambiguous_unit" and set(offered[0]["unit_scope"]) == {"yes", "no"},
            "unexpected alternatives")
    return offered[0]


def cases(folder, first, manifest, *, fields=False):
    require(manifest["views"] == (list(VIEWS) if fields else ["auto"]), "unexpected earlier comparison")
    view = "clarified" if fields else "auto"
    for mode in MODES:
        inputs = folder / mode
        pin, files = roster(inputs, mode)
        receipts = manifest["runs"][mode]
        require(receipts["selection"] == pin and receipts["responses"].keys() == files.keys(), "changed roster")
        for key, row in files.items():
            item = units.checked(inputs / f"{key}.json", row["input"])
            result = units.checked(first / f"{mode}-{key}.{view}", receipts["responses"][key][view])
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


def field_question(reply):
    offered = [q for q in reply.get("questions", []) if set(q.get("options", {})) == set(FIELDS)]
    if not offered:
        return False
    require(len(offered) == 1 and len(reply["lesson_ids"]) == 1, "unbound field question")
    return True


def follow(item, first, folder):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as original:
        reply = original.preview_working_edits(**item, unit="auto")
        if "scope_answer" in first:
            require(question(reply), "missing scope question")
        else:
            require(reply == first, "changed field question")
        original.save(folder / "first")
    state = folder / "first"
    if "scope_answer" in first:
        choice = first["scope_answer"]
        with closing(WorldAdapter.load(state)) as restored:
            response = restored.preview_working_edits(**item, unit="auto", scope_answer=(reply["request_id"], choice))
            require(dict(response, scope_answer=choice) == first, "changed question after a scope answer")
            state = folder / "second"
            restored.save(state)
    replies = {}
    for answer in FIELDS:
        with closing(WorldAdapter.load(state)) as agent:
            try:
                result = agent.answer_working_edit(item["path"], item["working"], first["request_id"], answer)
            except ValueError as error:
                result = dict(status="refusal", reason=str(error), patch="")
            replies[answer] = dict(result, field_answer=answer)
            if "scope_answer" in first:
                replies[answer]["scope_answer"] = first["scope_answer"]
    return replies


def worker():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
    with TemporaryDirectory() as work:
        payload = json.load(sys.stdin)
        run = follow if payload.pop("fields", False) else replay
        print(json.dumps(run(**payload, folder=Path(work))))


def submit(folder, first, answers, output, *, fields=False):
    raw = (first / "submissions.json").read_bytes()
    seal = json.loads(raw)
    if fields:
        labels, digest, views = {}, seal["labels"], FIELDS
    else:
        data = answers.read_bytes()
        given = json.loads(data)
        require(given["submissions"] == study.sha(raw), "changed first submission")
        labels, digest, views = given["labels"], study.sha(data), VIEWS
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    runs = {mode: dict(selection=seal["runs"][mode]["selection"], responses={}) for mode in MODES}
    ask = field_question if fields else question
    for mode, key, item, reply, _ in cases(folder, first, seal, fields=fields):
        name = f"{mode}-{key}"
        if ask(reply):
            instruction = dict(fields=True) if fields else dict(answer=labels.pop(name))
            payload = json.dumps(dict(item=item, first=reply, **instruction)).encode()
            proc = subprocess.run([sys.executable, "-m", __spec__.name, "worker"], input=payload, stdout=subprocess.PIPE)
            proc.check_returncode()
            replies = json.loads(proc.stdout)
            print(name[:19], *(replies[v]["status"] for v in views), flush=True)
        else:
            replies = {view: reply for view in views}
        runs[mode]["responses"][key] = {v: write(output / f"{name}.{v}", replies[v]) for v in views}
    require(not labels, "unexpected answers")
    print(write(output / "submissions.json", dict(views=views, runs=runs, first=study.sha(raw), labels=digest)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("worker")
    for command in ("teacher", "submit", "fields"):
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
    elif args.action == "fields":
        submit(args.folder, args.first, None, args.output, fields=True)
    else:
        worker()
