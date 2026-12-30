"""Which fields should remain whole? Reuse syntax_units' read-only fixtures.

Submit sees the parent and the working copy. Only the supplied condition
gets the grammar unit. The grader alone reads the held outputs, verifies
the submissions and applies the patches in disposable directories.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require

MODES = ("recorded", "constructed")
VIEWS = ("supplied", "auto", "within")


def answer(item, view, folder):
    from substrate.world_adapter import WorldAdapter
    try:
        with closing(WorldAdapter(seeds=())) as agent:
            if view != "within":
                return agent.preview_working_edits(**item, unit=view)
            reply = agent.preview_working_edits(**item, within=True)
            require(not reply["patch"], "patch before confirmation")
            sites = [f"{site['line']}:{site['column']}" for site in reply.get("windows", [])]
            if not sites:
                return reply
            lesson, = reply["lesson_ids"]
            agent.save(folder / "lesson")
        with closing(WorldAdapter.load(folder / "lesson")) as loaded:
            result = loaded.preview_working_edits(item["path"], item["working"], lesson_id=lesson,
                                                  within=True, target_sites=sites)
            result.update(selection=reply["selection"], approvals=sites)
            return result
    except ValueError as exc:
        return dict(status="refusal", reason=str(exc), patch="")


def worker():
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (60, 60))
    request = json.load(sys.stdin)
    with TemporaryDirectory() as work:
        result = answer(request["input"], request["view"], Path(work))
    print(json.dumps(result))


def predict(item, view):
    proc = subprocess.run([sys.executable, "-m", __spec__.name, "worker"],
                          input=json.dumps(dict(input=item, view=view)).encode(), stdout=subprocess.PIPE)
    if proc.returncode == -9:
        return dict(status="refusal", reason="worker killed", patch="")
    proc.check_returncode()
    return json.loads(proc.stdout)


def roster(folder, mode):
    raw = (study.REPORT / f"units-{mode}-selection.json").read_bytes()
    require(raw == (folder / "selection.json").read_bytes(), "changed selection")
    return study.sha(raw), json.loads(raw)["files"]


def submit(folder, output, views):
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    submissions = {}
    for mode in MODES:
        inputs = folder / mode
        pin, files = roster(inputs, mode)
        receipts = {}
        for i, (key, row) in enumerate(files.items(), 1):
            item = units.checked(inputs / f"{key}.json", row["input"])
            receipts[key] = {}
            for name in views:
                result = predict(item, row["unit"] if name == "supplied" else name)
                receipts[key][name] = write(output / f"{mode}-{key}.{name}", result)
                print(mode, i, name, result["status"], result.get("pattern"), result.get("unit"),
                      len(result.get("changed", [])), flush=True)
        submissions[mode] = dict(selection=pin, responses=receipts)
    print(write(output / "submissions.json", dict(views=views, runs=submissions)))


def grade(folder, output, report):
    raw = (output / "submissions.json").read_bytes()
    seal = json.loads(raw)
    summary = dict(submissions=study.sha(raw), views=seal["views"], runs={})
    if "first" in seal:
        summary.update(first=seal["first"], labels=seal["labels"])
    for mode in MODES:
        inputs = folder / mode
        pin, files = roster(inputs, mode)
        submitted = seal["runs"][mode]
        require(submitted["selection"] == pin and submitted["responses"].keys() == files.keys(), "missing inputs")
        counts, outcomes = {}, {}
        for key, row in files.items():
            item = units.checked(inputs / f"{key}.json", row["input"])
            edits = units.checked(inputs / f"{key}.held", row["held"])
            parent = item["parent"].encode()
            require(units.replace(parent, edits[:2]) == item["working"].encode(), "changed demonstrations")
            table = counts.setdefault(row["group"], {})
            outcomes[key] = {}
            for view in seal["views"]:
                reply = units.checked(output / f"{mode}-{key}.{view}", submitted["responses"][key][view])
                actual = study.apply(item, reply)
                status, correct = units.score(parent, actual, edits)
                require(status != "complete" or row["group"] != "control", "control credited")
                tally = table.setdefault(view, Counter())
                tally.update({status: 1, "files": 1, "remaining": len(edits) - 2, "correct": correct,
                              "refused": int(reply["status"] == "refusal"),
                              "approved": len(reply.get("approvals", [])), "questions": len(reply.get("questions", []))})
                outcomes[key][view] = [status, correct, reply.get("unit"), reply.get("pattern", reply["status"])]
                if "scope_answer" in reply:
                    choice = reply["scope_answer"]
                    require(choice in ("yes", "no"), "unexpected answer")
                    tally["answered_" + choice] += 1
                    outcomes[key][view].append(choice)
                if "field_answer" in reply:
                    choice = reply["field_answer"]
                    require(choice in ("carry", "fixed", "keep") and choice == view, "unexpected field answer")
                    tally["answered_" + choice] += 1
                    tally["answered_both"] += int("scope_answer" in reply)
                    outcomes[key][view].append(choice)
        summary["runs"][mode] = dict(selection=pin, counts=counts, outcomes=outcomes)
        print(mode, json.dumps(counts, sort_keys=True))
    print(write(report, summary))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("worker")
    for command in ("submit", "grade"):
        action = sub.add_parser(command)
        action.add_argument("folder", type=Path)
        action.add_argument("output", type=Path)
        if command == "submit":
            action.add_argument("--views", nargs="+", choices=VIEWS, default=VIEWS)
        else:
            action.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.action == "worker":
        worker()
    elif args.action == "submit":
        submit(args.folder, args.output, args.views)
    else:
        grade(args.folder, args.output, args.report)
