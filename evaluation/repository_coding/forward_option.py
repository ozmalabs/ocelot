"""An inspected Ozagia change and separate generated call tests. Never run sibling code."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from pathlib import Path
import subprocess
import sys
import tempfile

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import git, require
from .taught_words import keywords, teach

FILE = "src/ozagia/core/outcomes/gates.py"
REVISION = "16c7f952ea892df631f37429edced16e91bd7d33"
DEFINE = "function_definition/parameters/typed_default_parameter"
CALL = "call/argument_list/keyword_argument"
DECLARE = "allow decide_gate option precondition as Any"
FORWARD = "forward precondition to store.record_decision"


def declarations():
    for name, params, annotation, body, new, kind in [
        ("schedule", "job, *, job_id: str = None", "str", "return str(job_id)", "priority", "int"),
        ("suggest", "word, index, choices, *, span: int = None, size: int = None", "bool", "return False",
         "source", "str"),
    ]:
        before = f"def {name}({params}) -> {annotation}:\n    {body}\n"
        yield (f"allow {name} option {new} as {kind}", before,
               before.replace(") ->", f",\n                {new}: {kind} = None) ->"))


def calls(vary=True):
    for key, target, content in [
        ("limit", "storage.get", "key, scope=scope"),
        ("encoding", "codec.read", "stream, length, header=meta, strict=True" if vary else "stream, header=meta"),
    ]:
        before = f"def demo({key}):\n    result = {target}(\n        {content})\n    return result\n"
        yield f"forward {key} to {target}", before, before.replace(content, f"{content}, {key}={key}")


def guided(repo, scratch, *, combined=False):
    revision = git(repo, "rev-parse", REVISION + "^").decode().strip()
    start = study.version(repo, revision, FILE)
    state, reports = [], []
    for unit, examples in [(DEFINE, list(declarations())), (CALL, list(calls()))]:
        stage = scratch / unit.split("/")[0]
        stage.mkdir()
        original(stage, {f"{i}.py": old for i, (_, old, _) in enumerate(examples)})
        state, summary = teach(stage, state, "auto" if combined else unit, ".py", examples)
        reports.append(summary)
    dest = stage / FILE
    dest.parent.mkdir(parents=True, exist_ok=True)

    def ask(before, words, *extra):
        dest.write_text(before)
        reply = cli(stage, "--file", FILE, *state, "--ask-edit", words, *extra)
        require(dest.read_bytes() == before.encode(), "CLI wrote to the input")
        updated = study.apply(dict(working=before, path=FILE), reply)
        data = dict(request=words, pattern=reply["pattern"], status=reply["status"], changed=reply["changed"],
                    result=reply["after"], exceptions=[q["exception"] for q in reply["questions"] if "exception" in q])
        return updated, data

    too_soon, control = ask(start, FORWARD)
    middle, first = ask(start, DECLARE)
    final, second = ask(middle, FORWARD)
    repeat, repeated = ask(final, FORWARD)
    unchanged, again = ask(final, DECLARE)
    require(too_soon == start and final == repeat == unchanged, "changed a control")
    joint = {}
    if combined:
        candidate, trial = ask(start, FORWARD, "--supply-edit", DECLARE)
        require(candidate == final != start, "joint and separate previews differ")
        for source, answer in [(start, DECLARE.replace("precondition", "other")), (candidate, DECLARE)]:
            result, _ = ask(source, FORWARD, "--supply-edit", answer)
            require(result == source, "changed a joint control")
        joint = dict(combined=trial, controls=2)
    expected = study.version(repo, REVISION, FILE)
    old = start.splitlines(keepends=True)
    new = expected.splitlines(keepends=True)
    require(old[430] == new[430] and old[513] == new[518] and old[514] != new[519], "unexpected reference")
    old[514] = new[519]
    old[431:432] = new[431:433]
    return dict(path=FILE, revision=REVISION, parent=revision, lessons=reports, attempts=[control, first, second],
                repeats=[repeated, again], both_edits=final == "".join(old), complete=final == expected, **joint)


def constructed(folder, vary, *, mixed=False, combined=False):
    folder.mkdir()
    checkpoint = folder / "agent"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = None
        for words, old, new in calls(vary):
            if mixed and lesson is None:
                # A separate replay changes only whitespace in one pair.
                old, new = (s.replace("(\n        ", "(") for s in (old, new))
            result = world.preview_working_edits("demo.py", new, parent=old, lesson_id=lesson,
                                                 unit=("auto" if combined else CALL) if lesson is None else None,
                                                 instruction=words)
            lesson, = result["lesson_ids"]
        if combined:
            supplier = None
            for cue, old, new in keywords():
                declaration = world.preview_working_edits("teach.py", new, parent=old, instruction=cue,
                                                         unit="auto" if supplier is None else None,
                                                         lesson_id=supplier)
                supplier, = declaration["lesson_ids"]
            require(declaration["pattern"] == "supported", "no supplier")
        world.save(checkpoint)
    counts = Counter()
    programs = []
    with closing(WorldAdapter.load(checkpoint)) as agent:
        for width in range(1, 7):
            for nkeys in range(4):
                for style, gap in [("same", "\n        "), ("inline", "")]:
                    key = f"tag_{width}_{nkeys}"
                    args = ", ".join([*(f"v{i}" for i in range(width)),
                                      *(f"c{i}=w{i}" for i in range(nkeys))])
                    source = (f"def test({key}):\n    result = service.emit({gap}{args})\n"
                              "    return result\n")
                    target = source.replace(f"emit({gap}{args})", f"emit({gap}{args}, {key}={key})")
                    words = f"forward {key} to service.emit"
                    if combined:
                        offer = f"give test keyword {key} default None"
                        source = source.replace(f"test({key})", "test(base)")
                        target = target.replace(f"test({key})", f"test(base, *, {key}=None)")
                    controls = [
                        ("positive", source), ("missing", source.replace(f"test({key})", "test()")),
                        ("repeat", target), ("different", target.replace(f"{key}={key}", f"{key}=False")),
                        ("other", source.replace("service.emit", "queue.emit")),
                    ]
                    if combined:
                        controls[1] = ("other_owner", source.replace("def test", "def draw"))
                    for option, text in controls:
                        if combined:
                            reply = agent.preview_dependent_edit("calls.py", text, instruction=words, supply=offer)
                        else:
                            reply = agent.preview_working_edits("calls.py", text, instruction=words)
                        counts[option] += 1
                        if not reply["patch"]:
                            continue
                        actual = study.apply(dict(working=text, path="calls.py"), reply)
                        if option != "positive" or actual != target:
                            counts["wrong_" + option] += 1
                            continue
                        counts["exact_" + style] += 1
                        # Execute only independently checked, generated test fixtures.
                        expected = {**{f"c{i}": 10 + i for i in range(nkeys)}, key: "supplied"}
                        args_out = tuple(i * 3 for i in range(width))
                        if combined:
                            omitted = {**expected, key: None}
                            programs.append(actual + f"assert test(1) == ({args_out!r}, {omitted!r})\n"
                                            f"assert test(1, {key}='supplied') == ({args_out!r}, {expected!r})\n"
                                            "try: test(1, 'positional')\nexcept TypeError: pass\n"
                                            "else: raise AssertionError\n")
                        else:
                            programs.append(actual + f"assert test('supplied') == ({args_out!r}, {expected!r})\n")
    if programs:
        helper = "from types import SimpleNamespace\nservice = SimpleNamespace(emit=lambda *a, **kw: (a, kw))\n"
        helper += "v0, v1, v2, v3, v4, v5 = 0, 3, 6, 9, 12, 15\nw0, w1, w2 = 10, 11, 12\n"
        subprocess.run([sys.executable, "-I", "-S", "-"], input=(helper + "".join(programs)).encode(),
                       cwd=folder, check=True, timeout=20)
    return dict(training=result["pattern"], counts=counts, executed=len(programs))


def run(repo, *, combined=False):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        if combined:
            return dict(guided=guided(repo, base, combined=True),
                        generated=constructed(base / "joint", True, mixed=True, combined=True))
        return dict(guided=guided(repo, base), same_width=constructed(base / "aligned", False),
                    varying_width=constructed(base / "varying", True),
                    varied_spacing=constructed(base / "spacing", True, mixed=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--combined", action="store_true", help="Teach both scopes automatically and join the edits")
    args = parser.parse_args()
    print(write(args.output, run(args.ozagia.resolve(), combined=args.combined)))
