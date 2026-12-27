"""Allocate paired developer sessions and tabulate completed timing sheets.

This offline evaluation instrument does not run the editor or measure people.
Provide opaque task fingerprints for previously unseen, matched conditions.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import re

from .fixtures import write
from .select_cases import sha

PHASES = ("reading", "clarifying", "editing", "waiting", "checking", "reviewing", "correcting", "cleanup")
FINAL = {"accepted", "unresolved", "regression"}
FIRST = {"accepted", "wrong", "regression", "withheld", "unavailable"}


def allocate(tasks, seed, mode, editor_sha256):
    if (not isinstance(tasks, list) or len(tasks) != 10
            or any(not isinstance(t, str) or not re.fullmatch("[a-f0-9]{64}", t) for t in tasks)
            or len(set(tasks)) != len(tasks)):
        raise ValueError("supply ten distinct SHA-256 task fingerprints")
    if not re.fullmatch("[a-f0-9]{64}", editor_sha256) or mode not in {"ticket", "assisted"}:
        raise ValueError("supply one editor digest and one condition")
    order = sorted(tasks)
    rng = random.Random(seed)
    rng.shuffle(order)
    # In each block of two tasks each developer works once with and once
    # without the tool. Each ticket has a different person in each arm.
    rows = []
    for i, task in enumerate(order):
        if i % 2 == 0:
            first = rng.randrange(2)
        for j, person in enumerate("AB"):
            condition = mode if (j + i) % 2 == first else "manual"
            rows.append(dict(person=person, position=i + 1, task=task, condition=condition))
    return dict(seed=seed, mode=mode, editor_sha256=editor_sha256, assignments=rows)


def blank_sheet(plan, digest):
    return dict(plan_sha256=digest, sessions=[
        dict(**row, start=None, finish=None, seconds=dict.fromkeys(PHASES),
             first="manual" if row["condition"] == "manual" else None, final=None)
        for row in plan["assignments"]
    ])


def score(plan, digest, sheet):
    assignments = plan["assignments"]
    tasks = [row["task"] for row in assignments if row["person"] == "A"]
    mode = plan["mode"]
    if (allocate(tasks, plan["seed"], mode, plan["editor_sha256"]) != plan
            or sheet["plan_sha256"] != digest or len(sheet["sessions"]) != len(assignments)):
        raise ValueError("wrong allocation or incomplete timing sheet")
    ends = {"A": 0, "B": 0}
    totals = {key: dict(seconds=0, phases=Counter(), first=Counter(), final=Counter())
              for key in ("manual", mode)}
    paired = {task: {} for task in tasks}
    for assignment, row in zip(assignments, sheet["sessions"], strict=True):
        person = assignment["person"]
        arm = assignment["condition"]
        if any(row.get(k) != v for k, v in assignment.items()):
            raise ValueError("session order, task or assignment changed")
        if row["final"] not in FINAL or row["first"] not in ({"manual"} if arm == "manual" else FIRST):
            raise ValueError("missing or invalid outcome")
        start, finish, values = row["start"], row["finish"], row["seconds"]
        if (set(values) != set(PHASES)
                or any(type(t) is not int or t < 0 for t in [start, finish, *values.values()])
                or start < ends[person] or finish <= start or sum(values.values()) != finish - start):
            raise ValueError("use non-overlapping sessions and account for every elapsed second")
        ends[person] = finish
        paired[assignment["task"]][arm] = finish - start
        total = totals[arm]
        total["seconds"] += finish - start
        total["phases"].update(values)
        total["first"].update([row["first"]])
        total["final"].update([row["final"]])
    complete = all(t["final"]["accepted"] == len(tasks) for t in totals.values())
    return dict(plan_sha256=digest, totals=totals, comparable_completion=complete,
                paired_seconds=paired, manual_minus_tool_seconds=(
                    totals["manual"]["seconds"] - totals[mode]["seconds"] if complete else None))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    assign = commands.add_parser("allocate")
    assign.add_argument("--tasks", type=Path, required=True)
    assign.add_argument("--seed", type=int, required=True)
    assign.add_argument("--mode", choices=("ticket", "assisted"), required=True)
    assign.add_argument("--editor", type=Path, required=True)
    collect = commands.add_parser("score")
    collect.add_argument("--output", type=Path, required=True)
    for cmd in (assign, collect):
        cmd.add_argument("--plan", type=Path, required=True)
        cmd.add_argument("--sheet", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "allocate":
        tasks = json.loads(args.tasks.read_bytes())
        plan = allocate(tasks, args.seed, args.mode, sha(args.editor.read_bytes()))
        digest = write(args.plan, plan)
        write(args.sheet, blank_sheet(plan, digest))
    else:
        data = args.plan.read_bytes()
        write(args.output, score(json.loads(data), sha(data), json.loads(args.sheet.read_bytes())))


if __name__ == "__main__":
    main()
