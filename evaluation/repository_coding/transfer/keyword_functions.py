"""Teach from two complete, unequal functions extracted from real commits."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter
from ..binding_transfer import apply
from ..repair.fixtures import write
from . import keyword_worker as worker
from .inputs import sha, version
from .keyword_history import functions


SECOND = ("d941ea7da7d74578ca351666ba6ecf122fd65dbe", "f69c6db6454339ff6999620d8931f31b3762d7c3",
          "src/ozagia/integrations/ozma/ocelot.py", "investigate", "pass sources")
FIRST = (worker.PARENT, worker.REVISION, "src/" + worker.MODULE, "dispatch_once", "pass baseline_ref")
MODULE = "printing.py"
CODE = '''def display(text, *, offset=0, copies=1):
    label = text.strip()
    return stamp(label, offset=offset, copies=copies, mark="+")


def stamp(label, *, offset, copies, mark, indent=1):
    return " " * (indent + offset) + mark + label * copies
'''
SUITE = """import unittest
from printing import display


class Display(unittest.TestCase):
    def test_old(self):
        self.assertEqual(display(" a ", copies=3), " +aaa")

    def test_indent(self):
        self.assertEqual(display(" b ", offset=1, copies=2, indent=3), "    +bb")
"""
EXTRA = """
    def test_zero(self):
        self.assertEqual(display("Q", indent=0), "+Q")
"""


def extract(source, name):
    node = functions(source)[name]
    return "".join(source.splitlines(keepends=True)[node.lineno - 1:node.end_lineno])


def teach(repo, state, order):
    records, lesson = [], None
    with closing(WorldAdapter(seeds=())) as w:
        for parent, revision, path, name, instruction in order:
            old, new = [extract(version(repo, commit, path), name) for commit in (parent, revision)]
            answer = w.preview_working_edits(path, new, parent=old, instruction=instruction, lesson_id=lesson,
                                             within=True, unit="function_definition/*")
            lesson, = answer["lesson_ids"]
            records.append(dict(parent=parent, revision=revision, path=path, name=name, instruction=instruction,
                                before=sha(old.encode()), after=sha(new.encode()), status=answer["pattern"]))
        w.save(state)
    return records


def committed(repo, state, order):
    records, lesson = [], None
    for parent, revision, path, name, instruction in order:
        start = WorldAdapter(seeds=()) if not records else WorldAdapter.load(state)
        with closing(start) as w:
            answer = w.learn_committed_edit(repo, revision, path, name, instruction, lesson_id=lesson)
            receipt = answer["example"]
            assert receipt["parent"] == parent and receipt["commit"] == revision
            assert len(w.s.nodes("BindingExample")) == len(records) + 1 and not answer["patch"]
            lesson, = answer["lesson_ids"]
            records.append(dict(parent=parent, revision=revision, path=path, name=name,
                                before=receipt["before"], after=receipt["after"], instruction=instruction,
                                unit=receipt["unit"], original=receipt["original"], revised=receipt["revised"],
                                status=answer["pattern"]))
            w.save(state)
    return records


def run(repo, output, reverse=False, history=False):
    with TemporaryDirectory() as tmp:
        state, entry = Path(tmp) / "learned", Path(tmp) / "test_display.py"
        teach_examples = committed if history else teach
        training = teach_examples(repo, state, (SECOND, FIRST) if reverse else (FIRST, SECOND))
        entry.write_text(SUITE)
        original = {MODULE: CODE}
        changed, request = worker.attempt(original, entry, state, module=MODULE)
        with closing(WorldAdapter.load(state)) as w:
            explicit = w.preview_working_edits(MODULE, CODE, instruction="pass indent", within=True)
            named = apply(dict(path=MODULE, working=CODE), explicit)
            at_site = w.preview_working_edits(MODULE, CODE, instruction="pass indent", within=True,
                                              target_sites=["1"])
            directed = apply(dict(path=MODULE, working=CODE), at_site)
        entry.write_text(SUITE + EXTRA)
        display = dict(call=request, named=sha(named.encode()), named_status=explicit["pattern"],
                       prompt=explicit.get("questions"), directed=sha(directed.encode()),
                       directed_status=at_site["status"], confirmed=worker.outcomes({MODULE: directed}, entry),
                       original=worker.outcomes(original, entry), inferred=worker.outcomes({MODULE: changed}, entry),
                       instructed=worker.outcomes({MODULE: named}, entry))

        # Supply the first historical example in place. The second
        # function from this same commit has not been demonstrated.
        snapshot = worker.sources(repo)
        entry = Path(tmp) / "test_worker.py"
        source = snapshot[worker.MODULE]
        actual = version(repo, worker.REVISION, FIRST[2])
        snapshot[worker.MODULE] = source.replace(extract(source, FIRST[3]), extract(actual, FIRST[3]), 1)
        entry.write_text(worker.SETUP + worker.DISPATCH + worker.RUN)
        result, request = worker.attempt(snapshot, entry, state)
        entry.write_text(worker.SETUP + worker.DISPATCH + worker.RUN + worker.EXTRA)
        response = worker.outcomes({**snapshot, worker.MODULE: result}, entry)
        outcome = dict(call=request, controls=response, identical=actual == result, reference=sha(actual.encode()))
        print(write(output, dict(training=training, display=display, worker=outcome)))
        print([r["status"] for r in training], display["call"]["status"], display["named_status"], outcome["identical"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--history", action="store_true", help="use complete revisions and restart between examples")
    args = parser.parse_args()
    run(args.repo, args.output, args.reverse, args.history)
