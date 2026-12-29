"""Teach three structural edits in the SDK parent and leave the calculation open."""

import argparse
import ast
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import indent

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .collection_examples import CASES, CONFIG, MODULE, PARAMS, REVISION, describe
from .repair.fixtures import write
from .run import environment, execute, git, require, unpack


PARENT = "fbb6cf4ba34d4e6c26c0127edd22d04372675aae"
BODY = "function_definition.body/*"


def setup(index):
    subj = ["case", "fixture"][index]
    args = ["bounds", "capacity"][index]
    prefix = f"def sample{index}({subj}):\n"
    start = (
        f"    {args} = Limits(16, 65536, 16, 65536)\n"
        f"    small, small_ends = {subj}._sparse_write_histories(4096, {args})\n"
    )
    config = f"    {subj}.q = replace({subj}.q, output=replace({subj}.q.output, layouts=('stream', 'grouped', 'paged')))\n"
    return prefix + start, prefix + config + start


def mixture(index):
    a, b, c, d = (["first", "later", "early", "late"], ["east", "west", "north", "south"])[index]
    dest = ["combined", "all_rows"][index]
    old = f"    {dest} = ({a}[0], {b}[1]), ({c}[0], {d}[1])\n"
    new = f"    {dest} = ({a}[0], {b}[1], {b}[2]), ({c}[0], {d}[1], {d}[2])\n"
    return old.lstrip(), new.lstrip()


def check(index, locals_shown=False):
    # Use the immediately following assignment to show where the loop belongs.
    a, b, c, d = (["first", "later", "early", "late"], ["east", "west", "north", "south"])[index]
    params = "self, limits, batch, ends" if locals_shown else "self"
    marker = indent(mixture(index)[0], "    ")
    prefix = f"def sample{index}({params}):\n"
    addition = (
        f"    for batch, ends in (({a}, {c}), ({b}, {d})):\n"
        "        for cap in dict.fromkeys(ends):\n"
        "            with self.subTest(alignments=tuple(h.alignment for h in batch), cap=cap):\n"
        "                report = self.check(batch=batch, cap=cap, limits=limits)\n"
        "                self.assertEqual(report.completing_layouts,\n"
        "                                 finished(self.q.output.layouts, ends, cap))\n"
    )
    return prefix + marker, prefix + addition + marker


def examples(locals_shown):
    for key, unit in (("setup", BODY), ("check", BODY), ("mixture", "assignment/*")):
        teach = dict(setup=setup, check=lambda i: check(i, locals_shown), mixture=mixture)[key]
        old, new = ("".join(parts) for parts in zip(teach(0), teach(1), strict=True))
        yield key, unit, old, new


def teach_and_review(folder, before, locals_shown):
    prior, current = None, before
    steps = {}
    for key, unit, old, new in examples(locals_shown):
        state = folder / key
        with closing(WorldAdapter.load(prior) if prior else WorldAdapter(seeds=())) as agent:
            lesson = agent.preview_working_edits(key + ".py", new, parent=old, unit=unit)
            require(lesson["pattern"] == "supported" and len(lesson["given"]) == 2, "expected two examples")
            agent.save(state)
        prior = state
        args = dict(lesson_id=lesson["lesson_ids"][0], within=unit == BODY)
        with closing(WorldAdapter.load(state)) as agent:
            reply = agent.preview_working_edits(MODULE, current, **args)
            prompt = dict(status=reply["status"], windows=reply.get("windows"), questions=reply["questions"])
            # The teacher explicitly confirms the test body in the parent
            # at line 289. Both insertions leave its start at line 289.
            if reply.get("windows"):
                require(reply["windows"][0]["line"] == 289, "unexpected location")
                reply = agent.preview_working_edits(MODULE, current, target_sites=["289:9"], **args)
                prompt["confirmed"] = "289:9"
            steps[key] = dict(
                first=prompt,
                example_bytes=len((old + new).encode()),
                result=reply["status"],
                patch=reply["patch"],
            )
            current = study.apply(dict(path=MODULE, working=current), reply)
    return steps, current


def complete(folder, current, gate):
    # The teacher addresses the placeholder with an exact byte position.
    site = dict(path=MODULE, working=current, target_site="301:38")
    with closing(WorldAdapter.load(folder / "mixture")) as agent:
        initial = agent.learn_function("finished", PARAMS, CASES[:2], collection=CONFIG, **site)
        require(initial["question"] and not initial["patch"], "expected a boundary question")
        agent.save(folder / "boundary")

    report = dict(initial=describe(initial), target_site=site["target_site"])
    require(initial["question"]["inputs"] == dict(CASES[0]["inputs"], cap=3), "review new question")
    versions = {}
    for label, answer in (("strict", []), ("inclusive", ["bay"])):
        with closing(WorldAdapter.load(folder / "boundary")) as agent:
            reply = agent.answer_function(initial["request_id"], answer, **site)
        require(reply["file_status"] == "preview" and reply["patch"], "missing expression")
        target = folder / MODULE
        target.write_text(current)
        execute(folder, {}, ["git", "apply", "--no-index", "-"], data=reply["patch"].encode())
        final = target.read_text()
        # Only run the historical test and the two reviewed variants.
        # This equality check is strictly after all teaching and prediction.
        reference = gate.replace("if end <= cap", "if end < cap") if label == "strict" else gate
        expected = reference.replace(
            "layouts, ends)\n                                           if end", "layouts, ends) if end"
        )
        require(final in (expected, reference), "the SDK preview needs independent review")
        report[label] = dict(
            answer=answer,
            result=describe(reply),
            patch=reply["patch"],
            same_syntax=ast.dump(ast.parse(final)) == ast.dump(ast.parse(gate)),
            same_bytes=final == gate,
            sha256=study.sha(final.encode()),
        )
        versions[label] = final
    return report, versions


def omissions(final, before):
    # Remove one taught change at a time from the checked result. Use
    # the old assignment from the parent for the shorter mixed batch.
    lines = final.splitlines(keepends=True)
    setup = next(i for i, line in enumerate(lines) if "layouts=('stream', 'grouped', 'paged')" in line)
    start = next(i for i in range(setup, len(lines)) if "for batch, ends in" in lines[i])
    end = next(i for i in range(start, len(lines)) if "mixed = " in lines[i])
    (old,) = (s for s in before.splitlines(keepends=True) if s.startswith("        mixed = "))
    return dict(
        without_setup="".join(lines[:setup] + lines[setup + 1 :]),
        without_check="".join(lines[:start] + lines[end:]),
        without_mixture="".join(lines[:end] + [old] + lines[end + 1 :]),
    )


def controls(folder, versions):
    env = environment(folder)
    env["PYTHONPATH"] = str(folder / "python")
    target = folder / MODULE
    outcomes = {}
    for label, code in versions.items():
        target.write_text(code)
        rc, log = execute(
            folder,
            env,
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(target.parent), "-p", target.name],
            allow_failure=True,
        )
        require("Ran 12 tests" in log and target.read_text() == code, log[-800:])
        failures, errors = log.count("FAIL: "), log.count("ERROR: ")
        require((rc == 0 and log.rstrip().endswith("OK")) or (rc == 1 and failures + errors), log[-800:])
        outcomes[label] = dict(
            status=rc, tests=12, failures=failures, errors=errors, sha256=study.sha(code.encode())
        )
    return outcomes


def run(sdk, check):
    require(git(sdk, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")
    before = git(sdk, "show", PARENT + ":" + MODULE).decode()
    results = {}
    for label, show in (("initial", False), ("with_locals", True)):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            steps, current = teach_and_review(folder, before, show)
            row = results[label] = dict(steps=steps, sketch=study.sha(current.encode()))
            if show:
                unpack(sdk, folder, REVISION, ["python/ozma_sdk", MODULE])
                original = (folder / MODULE).read_text()
                row["expression"], versions = complete(folder, current, original)
                if check:
                    versions.update(parent=before, historical=original)
                    versions.update(omissions(versions["inclusive"], before))
                    row["tests"] = controls(folder, versions)
    return dict(parent=PARENT, revision=REVISION, path=MODULE, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="execute the reviewed SDK variants")
    args = parser.parse_args()
    print(write(args.output, run(args.sdk, args.check)))
