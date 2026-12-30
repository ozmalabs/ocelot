"""Measure a demonstrated class field and wrapper on one historical Cattrs module."""
import argparse
import ast
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import attr

from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from ..binding_transfer import apply
from ..repair.fixtures import write
from ..run import require
from .inputs import digest, git, sha, version
from .keyword_history import BASIC, FACTORIES, MORE, teach
from .keyword_worker import Observer, attempt, outcomes


PARENT = "568cacffa19eee362234fc18d156687dce8740f9"
REVISION = "8ef75b6007a77cb7b8e05467b1f8d2573628a6f7"
MODULE = "cattr/gen.py"
FIELD, WRAPPER = "AttributeOverride", "override"
DEMOS = (("Box", "send", "active", "notes"), ("Batch", "paint", "locked", "title"))
PAIRS = (("Stock", "make", "ready", "group"), ("Tile", "draw", "open", "image"))
HEADER = "from typing import Optional\nimport attr\n\n"


def sources(repo):
    # Restrict the guest to the Python package and its one local dependency.
    names = git(repo, "ls-tree", "--name-only", "-r", PARENT, "src/cattr").splitlines()
    base = Path(attr.__file__).parent
    corpus = {name[4:]: version(repo, PARENT, name) for name in names if name.endswith(".py")}
    corpus.update({"attr/" + p.name: p.read_text() for p in base.glob("*.py")})
    return corpus


def examples(model, action, previous, word=None):
    field = f"    {word}: Optional[str] = attr.ib(default=None)\n" if word else ""
    parameter = f", {word}=None" if word else ""
    argument = f", {word}={word}" if word else ""
    return (f"@attr.s(slots=True, frozen=True)\nclass {model}(object):\n"
            f"    {previous}: Optional[bool] = attr.ib(default=None)\n{field}",
            f"def {action}({previous}=None{parameter}):\n"
            f"    return {model}({previous}={previous}{argument})\n")


def steps(model, action, word):
    return [f"field {model} {word}", f"extend {action} {word}"]


def phrase(model, action, word):
    return f"offer {word} in {model} via {action}"


def lessons(w):
    for i, unit in enumerate(("class_definition/*", "function_definition/*")):
        lesson = None
        for model, action, previous, word in DEMOS:
            reply = w.preview_working_edits(
                "lesson.py", examples(model, action, previous, word)[i],
                parent=examples(model, action, previous)[i], unit=unit,
                instruction=steps(model, action, word)[i], lesson_id=lesson)
            lesson, = reply["lesson_ids"]
        require(reply["pattern"] == "supported", "incomplete teaching")


def caller(module, action, previous, word):
    return f"""import unittest
from {module} import {action}


class Caller(unittest.TestCase):
    def test_plain(self):
        self.assertIsNone({action}().{previous})

    def test_name(self):
        self.assertEqual({action}({word}="label").{word}, "label")
"""


HELD = """from cattr import Converter

import attr
from cattr.gen import make_dict_structure_fn, make_dict_unstructure_fn


@attr.s
class Card:
    price: int = attr.ib()
    title: str = attr.ib()


class Conversion(unittest.TestCase):
    def test_default(self):
        encode = make_dict_unstructure_fn(Card, Converter())
        self.assertEqual(encode(Card(7, "ticket")), {"price": 7, "title": "ticket"})

    def test_encode(self):
        encode = make_dict_unstructure_fn(Card, Converter(), title=override(rename="caption"))
        self.assertEqual(encode(Card(7, "ticket")), {"price": 7, "caption": "ticket"})

    def test_decode(self):
        decode = make_dict_structure_fn(Card, Converter(), title=override(rename="caption"))
        self.assertEqual(decode({"price": 7, "caption": "ticket"}, Card), Card(7, "ticket"))
"""


def issue(w, snapshot, module, entry, instruction, *, demonstrate=False):
    source = snapshot[module]
    with suite_checks(snapshot, [entry]) as suite:
        checks = Observer(suite, source, module, 22)
        if demonstrate:
            r = w.preview_edit_sequence(module, source, steps(*instruction), checker=checks, together=True)
        else:
            r = w.preview_working_edits(module, source, instruction=phrase(*instruction), checker=checks)
    actual = apply(dict(path=module, working=source), r)
    report = dict(phrase=phrase(*instruction), before=sha(source.encode()), after=sha(actual.encode()),
                  status=r["status"], pattern=r["pattern"], checks=checks.trials,
                  steps=[step.get("instruction") for step in r.get("steps", [])])
    return actual, r["request_id"], report


def course(base, corpus):
    snapshot = {k: v for k, v in corpus.items() if k.startswith("attr/")}
    entry, history = base / "test_example.py", []
    with closing(WorldAdapter(seeds=())) as w:
        lessons(w)
        w.save(base / "separate")
        routine = None
        for model, action, previous, word in PAIRS:
            snapshot["sample.py"] = HEADER + "\n\n".join(examples(model, action, previous))
            entry.write_text(caller("sample", action, previous, word))
            label = model, action, word
            actual, request, record = issue(w, snapshot, "sample.py", entry, label, demonstrate=True)
            require(actual == HEADER + "\n\n".join(examples(model, action, previous, word)), "bad training edit")
            reply = w.teach_edit_sequence(request, phrase(*label), routine_id=routine)
            history.append(dict(record, learning=reply["pattern"]))
            routine = reply["routine_id"]
        require(reply["pattern"] == "supported", "sequence learning failed")
        w.save(base / "together")
    return history


def substitute(source, other, *definitions):
    # Fixture construction only. Never supply reference bytes for a requested definition.
    def extract(text, name):
        node, = [n for n in ast.parse(text).body if getattr(n, "name", None) == name]
        return ast.get_source_segment(text, node)

    for name in definitions:
        old = extract(source, name)
        require(source.count(old) == 1, "ambiguous definition")
        source = source.replace(old, extract(other, name))
    return source


def run(repo):
    corpus = sources(repo)
    old = corpus[MODULE]
    visible = caller("cattr.gen", WRAPPER, "omit_if_default", "rename")
    label = FIELD, WRAPPER, "rename"
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        taught = course(base, corpus)
        test, all_checks = base / "test_wrapper.py", base / "test_conversion.py"
        test.write_text(visible)
        all_checks.write_text(visible + "\n" + HELD)
        state = base / "options"
        teach(state, lessons=BASIC + MORE, factories=FACTORIES, ordinary="equal")
        missing, absent = attempt(corpus, test, state, module=MODULE, budget=22)
        require(missing == old, "unexpected success without the constructor")

        def request(group, text, entry):
            with closing(WorldAdapter.load(base / group)) as w:
                actual, _, record = issue(w, {**corpus, MODULE: text}, MODULE, entry, label)
            return actual, record

        unrelated, unknown = request("separate", old, test)
        require(unrelated == old, "untrained instruction changed the file")
        changed, paired = request("together", old, test)
        refused, full = request("together", old, all_checks)
        require(refused == old, "accepted an incomplete change")

        reference = version(repo, REVISION, "src/" + MODULE)
        require(changed == substitute(old, reference, FIELD, WRAPPER) and changed != reference,
                "expected exactly two changed declarations")
        only_field = substitute(old, reference, FIELD)
        only_wrapper = substitute(old, reference, WRAPPER)
        second, supplied = attempt({**corpus, MODULE: only_field}, test, state, module=MODULE, budget=22)
        require(second == changed, "unexpected result when supplying only the class field")
        remaining = substitute(reference, old, FIELD, WRAPPER)
        final, assisted = request("together", remaining, all_checks)
        require(final == reference, "did not recover the two missing definitions")
        versions = dict(parent=old, field=only_field, wrapper=only_wrapper, pair=changed, supplied=remaining, final=final)
        controls = {k: outcomes({**corpus, MODULE: text}, all_checks) for k, text in versions.items()}
        require([len(controls[k]["passed"]) for k in versions] == [2, 2, 1, 3, 1, 5]
                and all(len(c["failed"]) + len(c["passed"]) == 5 for c in controls.values()),
                "the caller checks changed")
        require(controls["pair"]["failed"] == ["test_conversion.Conversion.test_decode",
                                               "test_conversion.Conversion.test_encode"],
                "expected both conversions to need other changes")
        require(not unknown["checks"] and unknown["pattern"] == "unknown_instruction",
                "the control should not find the phrase")
        require(paired["steps"] == full["steps"] == assisted["steps"] == steps(*label),
                "the routine did not bind the three names")
        for request, order in ((paired, ("parent", "field", "parent", "wrapper", "pair", "pair")),
                               (full, ("parent", "field", "parent", "wrapper", "pair"))):
            require([row["sources"][MODULE] for row in request["checks"]] ==
                    [sha(versions[k].encode()) for k in order], "wrong combinations")
        require([row["sources"][MODULE] for row in assisted["checks"][-2:]] == [sha(final.encode())] * 2,
                "the exact recovered file must pass twice")
        return dict(parent=PARENT, revision=REVISION, module=MODULE, package=digest(corpus),
                    visible=sha(test.read_bytes()), expanded=sha(all_checks.read_bytes()), teaching=taught,
                    ordinary=dict(absent=absent, supplied=supplied), control=unknown, joint=paired, strict=full,
                    conversion_supplied=assisted, versions={k: sha(v.encode()) for k, v in versions.items()},
                    checks=controls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, run(args.repo)))
