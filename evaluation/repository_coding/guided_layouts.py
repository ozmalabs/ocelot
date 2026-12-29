"""Teach the inspected SDK test structure, then ask the graph to learn its missing condition."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from textwrap import indent

from . import binding_transfer as study
from .guided_ozma import cli, confirm_example, original
from .repair.fixtures import write
from .run import environment, execute, git, require, unpack

TIP = study.TIPS["ozma-sdk"]
PARENT = "fbb6cf4ba34d4e6c26c0127edd22d04372675aae"
SUITE = "conformance/suites/python/test_ozmapack_aligned_output.py"
UNIT = "function_definition.body/*"
BODY = "289:9"
CONDITION = "302"
CONFIG = "self.q = replace(self.q, output=replace(self.q.output, layouts=('stream', 'grouped', 'paged')))\n"


def example(action, name, key, a, b, c, d):
    # Both lessons are fully supervised. The teacher supplies the new
    # statements and indices. False is an unfilled boolean site.
    if action == "configure":
        args = "self"
        old = f"{key} = Limits({a}, {b}, {c}, {d})\n"
        new = CONFIG + old
    else:
        args = f"self, {a}, {b}, {c}, {d}, limits, batch, ends, end"
        old = f"{key} = ({a}[0], {b}[1]), ({c}[0], {d}[1])\n"
        new = f"""for batch, ends in (({a}, {c}), ({b}, {d})):
    for cap in dict.fromkeys(ends):
        with self.subTest(alignments=tuple(h.alignment for h in batch), cap=cap):
            report = self.check(batch=batch, cap=cap, limits=limits)
            self.assertEqual(report.completing_layouts,
                             tuple(layout for layout, end in zip(self.q.output.layouts, ends)
                                   if False))
{key} = ({a}[0], {b}[1], {b}[2]), ({c}[0], {d}[1], {d}[2])
"""
    header = f"class {name.capitalize()}:\n    check = mock\n    def {name}({args}):\n"
    return tuple(header + indent(body, "        ") for body in (old, new))


def teach(scratch, parent, single):
    work = scratch / "repo"
    pairs = {}
    for action, values in (("configure", ("1234", "5678")),
                           ("inspect", (("first", "second", "lefts", "rights"), ("u", "v", "x", "y")))):
        a = example(action, "alpha", "budget", *values[0])
        b = example(action, "beta", "bound", *values[1])
        pairs[action + ".py"] = a if single else (a[0] + b[0], a[1] + b[1])
    original(work, {SUITE: parent, **{file: pair[0] for file, pair in pairs.items()}})
    current = parent
    load = []
    steps = []
    for file, (old, new) in pairs.items():
        state = scratch / file.removesuffix(".py")
        (work / file).write_text(new)
        trained = cli(work, *load, "--learn-edits", "--file", file, "--unit", UNIT, "--save-session", state)
        require(len(trained["given"]) == (1 if single else 2) and not trained["patch"], "invalid training")
        load = ["--load-session", state]
        recall = ["--recall-edits", trained["lesson_ids"][0], "--file", SUITE, "--within"]
        question = cli(work, *load, *recall)
        require(question["windows"] and not question["patch"], "missing location question")
        if single:
            proposal, approved = confirm_example(work, SUITE, state, trained["lesson_ids"][0], BODY)
            load = ["--load-session", approved]
        else:
            proposal = cli(work, *load, *recall, "--target-site", BODY)
        require(proposal["patch"] and proposal["windows"] == question["windows"], "wrong location")
        current = study.apply(dict(path=SUITE, working=current), proposal)
        (work / SUITE).write_text(current)
        steps.append(dict(examples=len(trained["given"]), bytes=len((old + new).encode()),
                          lesson=file, method=trained["method"],
                          match=proposal["windows"], after=proposal["after"]))
    return work, load, current, steps


def condition(scratch, work, load, pending):
    spec = dict(predicate=True, name="fits", parameters=["end", "cap"], examples=[
        dict(inputs=dict(end=4096, cap=8192), output=True),
        dict(inputs=dict(end=8192, cap=4096), output=False)])
    inputs = scratch / "examples.json"
    inputs.write_text(json.dumps(spec))
    saved = scratch / "question"
    site = ["--file", SUITE, "--target-site", CONDITION]
    first = cli(work, *load, *site, "--learn-function", inputs, "--save-session", saved)
    q = first["question"]
    require(q and q["inputs"]["end"] == q["inputs"]["cap"] and not first["patch"], "expected a tie")
    replies = []
    for value in ("true", "false"):
        answer = cli(work, *site, "--load-session", saved, "--answer-function", first["request_id"], value)
        require(answer["file_status"] == "preview" and answer["site"]["sha256"] == study.sha(pending.encode()),
                "unexpected answer")
        require((work / SUITE).read_text() == pending, "preview changed the source")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / SUITE
            path.parent.mkdir(parents=True)
            path.write_text(pending)
            subprocess.run(["git", "apply", "--no-index", "-"], input=answer["patch"].encode(),
                           check=True, cwd=folder, timeout=10)
            replies.append(path.read_text())
    require(replies[0] != replies[1], "ignored distinction")
    return *replies, dict(given=spec["examples"], tie=q["inputs"], condition=int(CONDITION),
                          alternate_sha256=study.sha(replies[1].encode()))


# Test process only. Change one observed property without changing
# the row data. None of these results are sent to the agent.
PROBE = """\
import runpy
import sys
import unittest
sys.path.insert(0, "python")
from ozma_sdk.ozmapack_aligned_output import JointComparison
suite, variant, focus = sys.argv[1:]
original = JointComparison.completing_layouts.fget
if variant == "omit":
    JointComparison.completing_layouts = property(
        lambda report: tuple(x for x in original(report) if x != "grouped"))
elif variant == "reverse":
    JointComparison.completing_layouts = property(lambda report: original(report)[::-1])
case = runpy.run_path(suite)["AlignedOutputs"]
tests = (unittest.TestSuite([case("test_sparse_write_widget_revert_and_measured_catalogs")])
         if focus else unittest.defaultTestLoader.loadTestsFromTestCase(case))
results = unittest.TextTestRunner().run(tests)
if results.errors or results.testsRun != (1 if focus else 12) or results.skipped:
    sys.exit(2)
print("failures", len(results.failures))
sys.exit(int(bool(results.failures)))
"""


def verify(repo, scratch, parent, pending, alternate, actual):
    root = scratch / "checks"
    root.mkdir()
    unpack(repo, root, PARENT, ["python/ozma_sdk", SUITE])
    env = environment(root)

    def run_test(source, change="", *, fails=False):
        (root / SUITE).write_text(source)
        cmd = [sys.executable, "-IB", "-c", PROBE, SUITE, change, "only" if change else ""]
        rc, log = execute(root, env, cmd, allow_failure=True)
        require(rc == int(fails) and ("AssertionError" in log if fails else "\nOK" in log), log[-1100:])
        return int(log.strip().splitlines()[-1].split()[-1])

    # Keep the expanded inputs and mixed batch but remove the seven
    # new loop lines, independently of the edit learner.
    lines = actual.splitlines(keepends=True)
    require(lines[295].lstrip().startswith("for batch, ends") and lines[302].lstrip().startswith("mixed ="),
            "unexpected region")
    no_loop = "".join(lines[:295] + lines[302:])
    counts = dict(parent=run_test(parent), pending=run_test(pending, fails=True),
                  excluded_tie=run_test(alternate, fails=True), preview=run_test(actual),
                  without_loop=run_test(no_loop))
    regressions = {change: dict(parent=run_test(parent, change), without_loop=run_test(no_loop, change),
                                preview=run_test(actual, change, fails=True)) for change in ("omit", "reverse")}
    return dict(suite_tests=12, failed_assertions=counts, focused_mutations=regressions)


def run(repo, output, check, single):
    require(git(repo, "rev-parse", TIP + "^").decode().strip() == PARENT, "unexpected parent")
    before = study.version(repo, PARENT, SUITE)
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        work, load, pending, steps = teach(scratch, before, single)
        actual, alternate, observation = condition(scratch, work, load, pending)
        require(actual == study.version(repo, TIP, SUITE), "wrong generated test")
        report = dict(parent=PARENT, commit=TIP, path=SUITE, unit=UNIT, confirmations=2,
                      steps=steps, predicate=observation, exact=True, sha256=study.sha(actual.encode()))
        if single:
            report.update(approved_examples=len(steps))
        if check:
            report["checks"] = verify(repo, scratch, before, pending, alternate, actual)
        print(write(output, report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--sdk", type=Path, default=Path("../ozma-sdk"))
    parser.add_argument("--check", action="store_true", help="exercise the pinned SDK in disposable copies")
    parser.add_argument("--single", action="store_true", help="teach one edit and confirm a second for each step")
    args = parser.parse_args()
    run(args.sdk, args.output, args.check, args.single)
