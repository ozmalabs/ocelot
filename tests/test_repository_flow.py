"""Require a failing path plus an independent relation in the program."""
from textwrap import indent
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

CURSOR = """class Screen:
    def __init__(self, text):
        self.text = text
        self.column = None

    def backspace(self):
        if self.column is None:
            self.column = len(self.text)
        self.column -= 1

    def move(self, target):
        self.column = target

    def back(self, steps):
        offset = len(self.text)
        self.move(offset - steps)
"""

CYCLE = """def states(update, value):
    while True:
        yield value
        value = update(value)
"""

GROUPS = """def runs(values, boundary, stop):
    last = []
    remainder = iter(values)
    for value in remainder:
        last.append(value)
        if value == boundary:
            yield last
            if stop:
                yield list(remainder)
                return
            last = []
    if last:
        yield last
"""

PAIR = """def associate(names, values):
    labels = list(names)
    data = tuple(values)
    if len(names) != len(values):
        raise ValueError("different sizes")
    return dict(zip(labels, data))
"""

RELEASE = """from collections import deque


def every_second(values):
    pending = deque(values)
    for offset in range(len(pending)):
        first = pending.popleft()
        if offset % 2 == 0:
            yield first
"""


def evaluate(tmp_path, source, ticket, old, new, observe=suite_checks, budget=5):
    tests = tmp_path / "test_client.py"
    tests.write_text(f'''import unittest
from itertools import islice
import weakref
from subject import *


class Client(unittest.TestCase):
    def test_kept(self):
{indent(old, "        ")}

    def test_issue(self):
{indent(new, "        ")}
''')
    files = {"subject.py": source}
    with observe(files, [tests]) as checks:
        before = checks.measure(trace=True)
        assert len(before["passed"]) == len(before["failed"]) == 1, before
        return coding.repair(ticket, files, checks=checks, budget=budget)


@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_failure_in_an_advance_does_not_hide_consumer_exceptions(tmp_path, observe, capsys):
    answer = evaluate(tmp_path, CYCLE, "End the state sequence on exhaustion.",
                      """stream = states(lambda x: x + 1, 3)
assert list(islice(stream, 3)) == [3, 4, 5]
with self.assertRaisesRegex(RuntimeError, "StopIteration"):
    stream.throw(StopIteration("outer"))
stream = states(lambda x: {}[x], 3)
next(stream)
with self.assertRaises(KeyError):
    next(stream)""",
                      """items = iter([4, 6])
assert list(states(lambda x: next(items), 1)) == [1, 4, 6]""", observe)
    assert answer["status"] == "proposed", answer.get("reason")
    assert "except StopIteration:" in answer["patch"]
    assert "+        yield value" not in answer["patch"]
    explain(answer["native_graph"])
    assert "yield before advance" in capsys.readouterr().err


@pytest.mark.parametrize("source, ticket, old, new, rule, witness, replacement", [
    (CURSOR, "Relative motion uses the wrong offset.",
     """s = Screen('laptop')
s.back(1)
assert s.column == 5""",
     """s = Screen('laptop')
s.move(4)
s.back(2)
assert s.column == 2
s.back(1)
assert s.column == 1""", "reuse_stored_position", "existing initialization", "self.move(self.column - steps)"),
    (GROUPS, "Omit the extra empty run.",
     """assert list(runs('x-y-', '-', False)) == [['x', '-'], ['y', '-']]
assert list(runs('x-y-', '-', True)) == [['x', '-'], ['y', '-']]""",
     """self.assertEqual(list(runs('x-', '-', True)), [['x', '-']])""",
     "omit_empty_remainder", "guard on normal exit", "last = list(remainder)"),
    (PAIR, "Handle parallel input streams.",
     """assert associate(['x'], [1]) == {'x': 1}
with self.assertRaises(ValueError):
    associate(['x'], [])""",
     """assert associate(iter('uv'), iter([5, 8])) == {'u': 5, 'v': 8}""",
     "compare_materialized_lengths", "paired use", "if len(labels) != len(data):"),
    (RELEASE, "Reduce memory retention while yielding.",
     "assert list(every_second('abcdefg')) == list('aceg')",
     """class Sample: pass
first = Sample()
ref = weakref.ref(first)
rows = every_second(iter([first, Sample(), Sample()]))
del first
assert next(rows) is ref()
assert ref() is None""",
     "release_before_suspension", "conditional yield", "yield pending.popleft()"),
])
def test_derive_from_uses(tmp_path, source, ticket, old, new, rule, witness, replacement):
    result = evaluate(tmp_path, source, ticket, old, new)
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    nodes = result["native_graph"]["nodes"]
    assert any(n["type"] == "CodeRepairInvariant" and n["attrs"]["rule"] == rule for n in nodes)
    assert any(n["type"] == "CodeFlowEvidence" and n["attrs"]["role"] == witness for n in nodes)
    assert replacement in result["patch"]


def test_unrelated_error_does_not_license_an_exhaustion_handler(tmp_path):
    reply = evaluate(tmp_path, CYCLE, "Generator should handle StopIteration.",
                     "assert next(states(abs, -3)) == -3", "list(states(lambda x: {}[x], 1))", budget=2)
    assert not reply["patch"]
    assert not any(n["type"] == "CodeFlowEvidence" for n in reply["native_graph"]["nodes"])
