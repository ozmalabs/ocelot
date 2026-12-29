"""Show one edit, record the first question, then answer from a separate reference."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from . import binding_transfer as study, syntax_units as units
from .edit_questions import select
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, version
from .transfer.worked_inputs import pairs


def prepare(siblings, calls, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    roster = {}

    def save(key, group, item, target, unit=None):
        require(key not in roster, "duplicate exercise")
        roster[key] = dict(group=group, input=write(out / (key + ".json"), item),
                           held=write(out / (key + ".held"), target), unit=unit)

    controls = study.REPORT.parent / "ocelot_transfer_20261227/worked/controls.json"
    originals = json.loads((study.REPORT / "selection.json").read_bytes())["files"]
    for project, records in json.loads(controls.read_bytes())["projects"].items():
        originals.extend(dict(r, project=project, target_sha256=r["reference_sha256"], control=True)
                         for r in records["controls"])
    for row in originals:
        repo = siblings / row["project"]
        before, after = (version(repo, row[k], row["path"]) for k in ("parent", "id"))
        require(study.sha(after.encode()) == row["target_sha256"], "wrong revision")
        edits = pairs(before, after, (1,) if row.get("control") else study.SIZES, adjacent=True)
        require(edits, "no line demonstration")
        save(digest([row["id"], row["path"]]), "controls" if row.get("control") else "lines",
             dict(path=row["path"], parent=before, working=study.teach(before, edits[:1])), after)
    expected = study.REPORT / "units-constructed-selection.json"
    cases = units.checked(calls / "selection.json", study.sha(expected.read_bytes()))
    for key, info in cases["files"].items():
        item = units.checked(calls / (key + ".json"), info["input"])
        edits = units.checked(calls / (key + ".held"), info["held"])
        item["working"] = units.replace(item["parent"].encode(), edits[:1]).decode()
        save(key, "constructed", item, edits, info["unit"])
    print(write(out / "selection.json", roster))


def exercise(agent, item, unit):
    try:
        first = agent.preview_working_edits(**item, unit=unit)
    except ValueError:
        return {"status": "refusal", "patch": ""}
    require(not first["patch"], "premature change")
    return first


def ask(folder):
    from substrate.world_adapter import WorldAdapter

    raw = (folder / "selection.json").read_bytes()
    replies = {}
    for key, row in json.loads(raw).items():
        item = units.checked(folder / (key + ".json"), row["input"])
        with closing(WorldAdapter(seeds=())) as agent:
            first = exercise(agent, item, row["unit"])
        replies[key] = write(folder / (key + ".ask"), first)
    print(write(folder / "questions.json", dict(inputs=study.sha(raw), replies=replies)))


def trials(folder):
    questions = json.loads((folder / "questions.json").read_bytes())
    roster = units.checked(folder / "selection.json", questions["inputs"])
    require(questions["replies"].keys() == roster.keys(), "incomplete first attempt")
    for key, row in roster.items():
        item = units.checked(folder / (key + ".json"), row["input"])
        first = units.checked(folder / (key + ".ask"), questions["replies"][key])
        yield key, row, item, first


def decide(folder, key, row, item, question):
    held = units.checked(folder / (key + ".held"), row["held"])
    if row["unit"]:
        return select(item, row["unit"], question, held, given=1)
    i = question["line"] - 1
    expected = held.split("\n")[i]
    current = item["working"].split("\n")[i]
    require(current == item["parent"].split("\n")[i], "asked about a given edit")
    indent = current[:len(current) - len(current.lstrip(" "))]
    matches = [k for k, v in question["options"].items() if indent + v == expected]
    return (matches[0] if len(matches) == 1 else None), (i if current != expected else None)


def answer(folder):
    from substrate.world_adapter import WorldAdapter

    receipts = {}
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "request"
        for key, row, item, first in trials(folder):
            offered = [q for q in first.get("questions", ()) if q.get("trial")]
            if not offered:
                continue
            question, = offered
            label, position = decide(folder, key, row, item, question)
            receipt = receipts[key] = dict(choice=label, position=position)
            if not label:
                continue
            with closing(WorldAdapter(seeds=())) as agent:
                require(digest(exercise(agent, item, row["unit"])) == digest(first), "changed first response")
                agent.save(state)
            with closing(WorldAdapter.load(state)) as agent:
                try:
                    reply = agent.answer_working_edit(item["path"], item["working"], first["request_id"], label)
                except ValueError as error:
                    reply = dict(status="refusal", reason=str(error), patch="")
                receipt["result"] = write(folder / (key + ".answer"), reply)
    print(write(folder / "answers.json", dict(questions=study.sha((folder / "questions.json").read_bytes()),
                                             labels=receipts)))


def line_result(item, actual, target, approved, totals, kept=None):
    working = item["working"]
    example = pairs(item["parent"], working, (1,), adjacent=True)
    require(example, "expected one given line")
    baseline = study.literal(working, example)
    if approved is not None:
        expected = target.split("\n")[approved]
        proposed = actual.split("\n")[approved]
        require(proposed in {expected, working.split("\n")[approved]}, "changed the accepted answer")
        totals["applied"] += int(proposed == expected)

        def exclude(text):
            rows = text.split("\n")
            rows[approved] = expected
            return "\n".join(rows)

        working, actual, baseline = map(exclude, (working, actual, baseline))
    reviewed = pairs(item["parent"], working, (1, 2), adjacent=True)
    require(reviewed, "invalid reviewed example")
    repeated = study.literal(working, reviewed).split("\n")
    if kept is not None:
        repeated[kept] = working.split("\n")[kept]
    for name, result in (("literal_", baseline), ("reviewed_", "\n".join(repeated)), ("", actual)):
        status, remaining, correct, wrong = study.score(working, result, target, example)
        if not remaining and not wrong:
            status = "nothing_left"
        totals[name + "correct"] += correct
        totals[name + "unwanted"] += wrong
        totals[name + status] += 1
    return status, remaining, correct


def call_result(item, actual, edits, approved, totals):
    raw = item["parent"].encode()
    remaining = len(edits) - 1
    status, correct = units.score(raw, actual, edits, given=1)
    if approved is not None:
        # Check for the chosen replacement separately. Withholding it is
        # allowed, but giving it back cannot count towards transfer.
        ordered = list(edits)
        ordered.insert(1, ordered.pop(approved))
        check, extra = units.score(raw, actual, ordered, given=2)
        if check != "wrong":
            status, correct = check, extra
            totals["applied"] += 1
        remaining -= 1
    if status != "wrong" and remaining == correct:
        status = "complete" if correct else "nothing_left"
    totals["correct"] += correct
    totals[status] += 1
    return status, remaining, correct


def grade(folder):
    raw = (folder / "answers.json").read_bytes()
    answers = json.loads(raw)
    require(answers["questions"] == study.sha((folder / "questions.json").read_bytes()), "changed questions")
    summary, outcomes = {}, {}
    for key, row, item, first in trials(folder):
        totals = summary.setdefault(row["group"], Counter())
        totals["files"] += 1
        require(not first["patch"], "unreviewed change")
        result = first
        approved = kept = None
        offered = [q for q in first.get("questions", ()) if q.get("trial")]
        if offered:
            question, = offered
            totals["questions"] += 1
            label, position = decide(folder, key, row, item, question)
            receipt = answers["labels"].pop(key)
            require((label, position) == (receipt["choice"], receipt["position"]), "changed answer")
            totals[label or "abstain"] += 1
            if label:
                require((position is not None) == (label == "use"), "unexpected choice")
                result = units.checked(folder / (key + ".answer"), receipt["result"])
                approved = position
                if label == "keep" and not row["unit"]:
                    kept = question["line"] - 1
        actual = study.apply(item, result)
        target = units.checked(folder / (key + ".held"), row["held"])
        if row["unit"]:
            status, remaining, correct = call_result(item, actual, target, approved, totals)
        else:
            status, remaining, correct = line_result(item, actual, target, approved, totals, kept)
        totals["remaining"] += remaining
        outcomes[key] = [status, remaining, correct]
    require(not answers["labels"], "unasked answer")
    report = dict(questions=answers["questions"], answers=study.sha(raw), counts=summary, results=digest(outcomes))
    print(json.dumps(report["counts"], sort_keys=True))
    print(write(folder / "grade.json", report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["prepare", "ask", "answer", "grade"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--calls", type=Path)
    args = parser.parse_args()
    if args.step == "prepare":
        if not args.calls:
            parser.error("supply --calls from the constructed syntax exercises")
        prepare(args.siblings, args.calls, args.folder)
    elif args.step == "ask":
        ask(args.folder)
    elif args.step == "answer":
        answer(args.folder)
    else:
        grade(args.folder)
