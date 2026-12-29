"""Development replays. Answer once per lesson and score only undisclosed edits."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile

from . import binding_transfer as study, other_paths
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, version


def demonstrations(siblings, original):
    selection = (study.REPORT / "selection.json").read_bytes()
    roster, answers, counts = [], [], Counter()
    for entry in json.loads(selection)["files"]:
        inputs = []
        repo = siblings / entry["project"]
        for item, control in other_paths.roster(repo, entry, counts):
            pin = digest([entry["id"], item, control])
            raw = (original / (pin + ".json")).read_bytes()
            roster.append(pin)
            answers.append(study.sha(raw))
            inputs.append((pin, item, control, json.loads(raw)))
        question = next(((pin, item, reply["questions"][0]["line"])
                         for pin, item, _, reply in inputs if reply.get("questions")), None)
        if question:
            yield entry, repo, question, inputs
    seal = dict(selection=study.sha(selection), roster=digest(roster),
                answers=digest(answers), counts=counts)
    require(seal == json.loads((original / "seal.json").read_bytes()), "changed submissions")


def answer(repo, entry, question, checkpoint, lesson):
    from substrate.world_adapter import WorldAdapter

    pin, item, line = question
    working = item["working"]
    shown = working.split("\n")
    # Read only the answer to the chosen question into the demonstration.
    row = version(repo, entry["id"], item["path"]).split("\n")[line - 1]
    changed = row != shown[line - 1]
    shown[line - 1] = row
    example = (dict(path=item["path"], parent=working, working="\n".join(shown))
               if changed else dict(item, keep_lines=[line]))
    receipt = dict(asked=pin, line=line, changed=changed, evidence=digest(example))
    with closing(WorldAdapter.load(checkpoint)) as agent:
        try:
            taught = agent.preview_working_edits(**example, lesson_id=lesson)
        except ValueError:
            return None, dict(receipt, status="refusal")
        agent.save(checkpoint)
    return taught, dict(receipt, status=taught["pattern"])


def choose(repo, entry, question, checkpoint, lesson, inputs, reviewer):
    """Teacher supplies one displayed label. The agent never receives the held line."""
    from substrate.world_adapter import WorldAdapter

    pin, item, line = question
    previous, = [reply for key, _, _, reply in inputs if key == pin]
    with closing(WorldAdapter.load(checkpoint)) as agent:
        reply = agent.preview_working_edits(**item, lesson_id=lesson)
        require(digest(reply["questions"]) == digest(previous["questions"]), "question changed")
        agent.save(checkpoint)
    options = reply["questions"][0].get("options", {})
    source = item["working"].split("\n")[line - 1]
    target = version(repo, entry["id"], item["path"]).split("\n")[line - 1]
    prefix = source[:len(source) - len(source.lstrip(" \t"))]
    ending = "\r" if source.endswith("\r") else ""
    matches = [label for label, body in options.items() if prefix + body + ending == target]
    receipt = dict(asked=pin, line=line, changed=source != target, evidence=digest(options), reviewer=reviewer)
    if len(matches) != 1 or set(options) != {"use", "keep"}:
        return None, dict(receipt, status="abstained")
    label, = matches if reviewer == "matching" else set(options) - set(matches)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        taught = agent.answer_working_edit(**item, request_id=reply["request_id"], choice=label)
        require(taught["answered_site"] == {"line": line} and taught["choice"] == label, "different answer")
        agent.save(checkpoint)
    return taught, dict(receipt, choice=label, status=taught["pattern"])


def submit(siblings, folder, original, output, reviewer=None):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    responses, corrections = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        checkpoint = Path(tmp) / "world"
        for entry, repo, question, inputs in demonstrations(siblings, original):
            teaching = study.case(folder, entry)
            first = other_paths.teach(teaching, checkpoint)
            require(first is not None, "question without lesson")
            lesson, = first["lesson_ids"]
            if reviewer:
                taught, receipt = choose(repo, entry, question, checkpoint, lesson, inputs, reviewer)
            else:
                taught, receipt = answer(repo, entry, question, checkpoint, lesson)
            corrections[entry["id"]] = receipt
            for pin, item, _, previous in inputs:
                if pin == question[0]:
                    continue
                # Even an unusable answer counts. Retain the old prediction in that case.
                reply = previous if taught is None else other_paths.submit(item, checkpoint, taught)
                responses[pin] = write(output / f"{pin}.json", reply)
    raw = (original / "seal.json").read_bytes()
    print(write(output / "answers.json",
                dict(original=study.sha(raw), corrections=corrections, replies=responses)))


def grade(siblings, original, output):
    seal = json.loads((output / "answers.json").read_bytes())
    require(seal["original"] == study.sha((original / "seal.json").read_bytes()), "changed origin")
    scores, sites, submissions, observed = {}, Counter(), {}, set()
    for entry, repo, question, inputs in demonstrations(siblings, original):
        receipt = seal["corrections"][entry["id"]]
        observed.add(entry["id"])
        require((receipt["asked"], receipt["line"]) == (question[0], question[2]), "wrong question")
        sites["edits" if receipt["changed"] else "protected"] += 1
        sites[receipt["status"]] += 1
        if "choice" in receipt:
            sites[receipt["choice"]] += 1
        sites["no_other_path"] += int(len(inputs) == 1)
        for pin, item, control, previous in inputs:
            if pin == question[0]:
                continue
            raw = (output / f"{pin}.json").read_bytes()
            submissions[pin] = study.sha(raw)
            target = version(repo, entry["id"], item["path"])
            require((item["working"] == target) == control, "changed roster")
            group = scores.setdefault("control" if control else "changed", {})
            for phase, reply in (("before", previous), ("after", json.loads(raw))):
                actual = study.apply(item, reply)
                status, todo, right, wrong = study.score(item["working"], actual, target, ())
                counts = group.setdefault(phase, Counter())
                counts.update({status: 1, "files": 1, "remaining": todo, "correct_lines": right,
                               "wrong_lines": wrong, "questions": len(reply.get("questions", ()))})
    require(set(seal["corrections"]) == observed and submissions == seal["replies"], "changed groups")
    print(write(output / "result.json", dict(summary=scores, questions=sites, seal=seal)))


def same_file(siblings, folder, original, output):
    """Answer the first question. Count only undisclosed rows after a restart."""
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    raw = (original / "first.json").read_bytes()
    seal = json.loads(raw)
    selection = (study.REPORT / "selection.json").read_bytes()
    require(study.sha(selection) == seal["selection"], "unexpected selection")
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        state = Path(tmp) / "checkpoint"
        for entry in json.loads(selection)["files"]:
            key = entry["id"]
            saved = (original / (key + ".json")).read_bytes()
            require(study.sha(saved) == seal["responses"][key], "changed proposal")
            initial = json.loads(saved)
            if not initial.get("questions"):
                continue
            example = study.case(folder, entry)
            fresh = other_paths.teach(example, state)
            require(fresh and digest(fresh["questions"]) == digest(initial["questions"]),
                    "question not reproduced")
            repo = siblings / entry["project"]
            line = initial["questions"][0]["line"]
            item = {"path": example["path"], "working": example["working"]}
            response, receipt = answer(repo, entry, (key, item, line), state, fresh["lesson_ids"][0])
            if response is None:
                results[key] = dict(answer=receipt, outcome="refused")
                continue
            target = version(repo, key, entry["path"])
            require(study.sha(target.encode()) == entry["target_sha256"], "changed target")
            rows = item["working"].split("\n")
            rows[line - 1] = target.split("\n")[line - 1]
            item["working"] = "\n".join(rows)
            restored = other_paths.submit(item, state, response)
            require(restored.get("reused") and restored["patch"] == response["patch"], "restart changed edit")
            demo = [(i, None, None) for i in [*initial["given"], line]]
            actual = study.apply(item, restored)
            outcome, todo, right, wrong = study.score(item["working"], actual, target, demo)
            results[key] = dict(answer=receipt, outcome=outcome, remaining=todo, correct=right,
                                wrong=wrong, patch=study.sha(restored["patch"].encode()))
    print(write(output / "result.json", dict(original=study.sha(raw), answers=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="two-edit demonstration inputs")
    parser.add_argument("original", type=Path, help="other_paths submissions, or binding_transfer for --same-file")
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--output", type=Path, required=True)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--grade", action="store_true")
    operation.add_argument("--same-file", action="store_true")
    operation.add_argument("--reviewer", choices=["matching", "opposite"],
                           help="submit a displayed response instead of the full line")
    args = parser.parse_args()
    if args.same_file:
        same_file(args.siblings, args.folder, args.original, args.output)
    elif args.grade:
        grade(args.siblings, args.original, args.output)
    else:
        submit(args.siblings, args.folder, args.original, args.output, args.reviewer)
