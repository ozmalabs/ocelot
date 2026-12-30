"""Measure two learned changes and a separately demonstrated support function."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from ..binding_transfer import apply
from ..repair.fixtures import write
from ..run import require
from .inputs import digest, sha, version
from .keyword_constructor import substitute
from .keyword_worker import Observer, attempt, outcomes
from .parameter_defaults import BASE, SDK, SUITE, sdk_sources


MODULE = "ozma_sdk/ozmapack_dependencies.py"
COURSE = (("pack", "boxes", "weight", "carry", ""), ("book", "tickets", "capacity", "emit", "market, "))
PAIR = ("limit owner_limit", "bound owner_limit")
HELPER = """def _owner_limit(value):
    _require(type(value) is int and 1 <= value <= 1152, 'invalid owner limit')
    return value


"""

# These checks invoke the public behaviour of each changed function
# separately. They work before the rest of the SDK can import the helper.
BOUNDARIES = """import unittest
from types import SimpleNamespace
from ozma_sdk import ozmapack_dependencies as dep


class Boundary(unittest.TestCase):
    def test_range(self):
        for bad in (True, False, 1.0, 0, -1, 1153):
            with self.subTest(value=bad), self.assertRaisesRegex(ValueError, "invalid owner limit"):
                dep._owner_limit(bad)
        self.assertEqual(dep._owner_limit(1), 1)
        self.assertEqual(dep._owner_limit(1152), 1152)

    def test_use(self):
        for bad in (True, 0, 1153):
            with self.subTest(value=bad), self.assertRaisesRegex(ValueError, "invalid owner limit"):
                dep._dependencies(None, [None], 1, 1, 1, (1, 1, 1), owner_limit=bad)

    def test_original(self):
        with self.assertRaisesRegex(ValueError, "invalid pin count"):
            dep._large_inventory(SimpleNamespace(id='demo'), 'demo', [None] * 129, 1, 1, 1)

    def test_forward(self):
        for limit in (1, 1152):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "invalid pin count"):
                dep._large_inventory(SimpleNamespace(id='demo'), 'demo', [None] * (limit + 1),
                                     1, 1, 1, owner_limit=limit)
"""


def teach(state, *, reverse=False, equal=False):
    with closing(WorldAdapter(seeds=())) as w:
        for verb in ("limit", "bound"):
            lesson = None
            for fn, prev, option, call, lead in reversed(COURSE) if reverse else COURSE:
                def source(revised):
                    prefix = "" if equal else lead
                    signature = f", *, {option}=128" if revised else ""
                    if verb == "limit":
                        arg = f", {option}={option}" if revised else ""
                        return (f"def relay_{fn}({prefix}item, {prev}=None{signature}):\n"
                                f"    return {call}({prefix}item, {prev}{arg})\n")
                    limit = f"_owner_limit({option})" if revised else "128"
                    return (f"def {fn}({prefix}{prev}, {call}=None{signature}):\n"
                            f"    if 1 <= len({prev}) <= {limit}:\n        return {call}\n"
                            f"    def more():\n        return {prev}\n    return more()\n")

                result = w.preview_working_edits(
                    "sample.py", source(True), parent=source(False), unit="function_definition/*",
                    within=True, instruction=f"{verb} {option}", lesson_id=lesson)
                lesson, = result["lesson_ids"]
            require(result["pattern"] == "supported", "incomplete lesson")
        w.save(state)


def teach_helper(state, folder, reverse):
    with closing(WorldAdapter.load(state)) as w:
        lesson = None
        examples = (("foo", ""), ("bar", ", two"))
        for name, extra in reversed(examples) if reverse else examples:
            left = f"def dependencies_large({name}):\n    return _large_inventory({name})\n\n\n"
            right = f"def _large_inventory({name}{extra}):\n    return check({name}{extra})\n"
            result = w.preview_working_edits("sample.py", left + HELPER + right, parent=left + right,
                                             unit="module/*", lesson_id=lesson)
            lesson, = result["lesson_ids"]
        require(result["pattern"] == "supported", "incomplete helper lesson")
        w.save(folder)
        return dict(lesson_id=lesson)


def sequence(snapshot, entry, state, steps, **mode):
    original = snapshot[MODULE]
    with closing(WorldAdapter.load(state)) as w, suite_checks(snapshot, [entry]) as suite:
        checker = Observer(suite, original, MODULE, 24)
        result = w.preview_edit_sequence(MODULE, original, list(steps), checker=checker, **mode)
        change = apply(dict(path=MODULE, working=original), result)
        record = dict(status=result["status"], pattern=result["pattern"], before=sha(original.encode()),
                      after=sha(change.encode()), readings=digest(checker.trials),
                      runs=len(checker.trials), failures=[len(t["failed"]) for t in checker.trials],
                      sources=[t["sources"][MODULE] for t in checker.trials])
    return change, record


def run(repo, *, reverse=False, equal=False):
    files = sdk_sources(repo)
    prior = sdk_sources(repo, BASE)
    target = files[MODULE]
    names = ("_large_inventory", "_dependencies")
    both = substitute(target, prior[MODULE], *names)
    require(both != target and both.replace(HELPER, "") == prior[MODULE], "unexpected dependency changes")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        entry, test = root / SUITE, root / "test_boundary.py"
        test.write_text(BOUNDARIES)
        entry.write_text(version(repo, SDK, "conformance/suites/python/" + SUITE))
        state, complete = root / "lessons", root / "complete"
        teach(state, reverse=reverse, equal=equal)
        helper = teach_helper(state, complete, reverse)
        reference = outcomes(files, entry)
        require(len(reference["passed"]) == 7 and not reference["failed"], "changed SDK controls")
        start = outcomes(prior, test)
        require(len(start["failed"]) == 3 and len(start["passed"]) == 1, "changed boundary controls")
        results = {}

        def save(key, answer):
            text, record = answer
            checks = outcomes({**prior, MODULE: text}, test)
            # The revised SDK imports the helper at collection. Do not
            # substitute a passing implementation when that import is absent.
            upstream = outcomes({**files, MODULE: text}, entry) if HELPER in text else None
            results[key] = dict(record=record, exact=text == target, boundaries=checks, upstream=upstream)

        for name in names:
            gap = substitute(target, prior[MODULE], name)
            save(name, attempt({**files, MODULE: gap}, entry, state, module=MODULE, budget=6))

        supplied = {**files, MODULE: both}
        save("follow", attempt(supplied, entry, state, module=MODULE, follow=True, budget=16))
        save("pair", sequence(supplied, entry, state, PAIR, together=True))
        save("swapped", sequence(supplied, entry, state, PAIR[::-1], together=True))
        save("missing_helper", sequence(prior, test, state, PAIR, together=True))
        save("three", sequence(prior, test, complete, [helper, *reversed(PAIR)]))
        save("retry", sequence(prior, test, complete, [*PAIR, helper], reorder=True))
    return dict(parent=BASE, revision=SDK, module=MODULE, files=digest(files), parents=digest(prior),
                before=sha(prior[MODULE].encode()), after=sha(target.encode()), helper=sha(HELPER.encode()),
                suite=sha(version(repo, SDK, "conformance/suites/python/" + SUITE).encode()),
                boundaries=sha(BOUNDARIES.encode()), initial=start, reference=reference, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true", help="reverse the teaching examples")
    parser.add_argument("--equal", action="store_true", help="omit the added argument in the longer examples")
    args = parser.parse_args()
    print(write(args.output, run(args.repo, reverse=args.reverse, equal=args.equal)))
