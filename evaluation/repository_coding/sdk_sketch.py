"""Teach three structural edits in the SDK parent and leave the calculation open."""

import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import indent

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .collection_examples import MODULE, REVISION
from .repair.fixtures import write
from .run import git, require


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


def run(sdk):
    require(git(sdk, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")
    before = git(sdk, "show", PARENT + ":" + MODULE).decode()
    results = {}
    for label, show in (("initial", False), ("with_locals", True)):
        with TemporaryDirectory() as tmp:
            steps, current = teach_and_review(Path(tmp), before, show)
            results[label] = dict(steps=steps, sketch=study.sha(current.encode()))
    return dict(parent=PARENT, revision=REVISION, path=MODULE, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, run(args.sdk)))
