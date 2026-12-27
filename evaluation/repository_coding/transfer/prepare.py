"""Preflight controls without submitting any answer or opening the exercises."""
from collections import Counter
import json
from pathlib import Path
import subprocess

from ..repair.fixtures import write
from .inputs import EXERCISES, ITERATORS, ORDER, PROGRAMS, candidates, digest, executable, exercise, library


def expose(outcomes):
    """Preserve at least one undisclosed method whenever possible."""
    failed = [k for k, passed in outcomes.items() if not passed]
    if not failed:
        return [], []
    owner = failed[0].rsplit(".", 1)[0]
    passed = sorted((k for k, ok in outcomes.items() if ok),
                    key=lambda k: k.rsplit(".", 1)[0] != owner)
    budget = max(1, len(outcomes) - 1)
    small = [failed[0], *passed[:2]][:budget]
    extended = [*small, *failed[1:3], *passed[2:5]][:budget]
    return small, extended


def controls(case):
    parent = case.measure(case.source)
    reference = case.measure(case.reference)
    if list(reference) != list(parent):
        raise ValueError("inventory mismatch")
    small, extended = expose(parent)
    return dict(**case.identity(), parent_sha256=digest(parent), reference_sha256=digest(reference),
                methods=len(parent), failing=len(parent) - sum(parent.values()),
                reference_failures=len(reference) - sum(reference.values()),
                public=small, extended=extended)


def check(repo, row, six):
    case = library(repo, row, six, reference=True)
    module = row["module"]
    if any(text != case.reference[k] for k, text in case.source.items() if k != module):
        return "other production changes"
    if executable(case.source[module]) == executable(case.reference[module]):
        return "non-executable"
    rec = controls(case)
    if rec["reference_failures"]:
        return "failed reference"
    if not rec["failing"]:
        return "no parent failure"
    if rec["methods"] - rec["failing"] < 3:
        return "insufficient parent passes"
    return {**row, **rec}


def choose(repo, six, *, previous=frozenset()):
    selected, skipped = [], []
    if six is not None and not six.is_file():
        raise ValueError("supply the six module")
    rows = candidates(repo)
    if {r["id"] for r in rows[:len(previous)]} != previous:
        raise ValueError("prior selection does not cover a complete prefix")
    for row in rows[len(previous):]:
        try:
            result = check(repo, row, six)
        except (ValueError, SyntaxError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            result = type(e).__name__
        if isinstance(result, str):
            skipped.append([row["id"], result])
            continue
        selected.append(result)
        if len(selected) == 10:
            break
    print(len(selected), "eligible changes", dict(Counter(r for _, r in skipped)))
    if len(selected) != 10:
        raise ValueError("insufficient reproducible changes")
    return selected, skipped


def prepare(repo, exercises, six, output):
    selected, skipped = choose(repo, six)
    tasks = []
    for name in PROGRAMS:
        try:
            rec = controls(exercise(exercises, name, reference=True))
        except (ValueError, SyntaxError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as e:
            rec = dict(unavailable=type(e).__name__)
        tasks.append({"id": name, **rec})
    print(len(tasks), "exercises,", sum(bool(r.get("public")) for r in tasks), "with an executable failure")
    value = dict(schema="ocelot.transfer.selection.v1", history=ITERATORS, suite=EXERCISES, order=ORDER,
                 excluded=skipped, library=selected, exercises=tasks)
    return write(output, value)


def read(path):
    record = json.loads(Path(path).read_bytes())
    if (record["schema"] != "ocelot.transfer.selection.v1" or record["history"] != ITERATORS
            or record["suite"] != EXERCISES or record["order"] != ORDER
            or len(record["library"]) != 10 or len({r["id"] for r in record["library"]}) != 10
            or tuple(r["id"] for r in record["exercises"]) != PROGRAMS):
        raise ValueError("unexpected comparison inventory")
    return record
