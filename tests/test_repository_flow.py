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


STREAMS = """from itertools import chain

def merge(*streams):
    items = []
    if not streams:
        return []
    elif len(streams) == 1:
        source = streams[0]
    else:
        source = chain(streams)
    for x in source:
        items.append(x)
    return items
"""

PARTITION = """def split(source, limit):
    if limit == 0:
        yield [source]
        return
    piece = []
    for token in source:
        if token == ',':
            yield piece
            piece = []
        else:
            piece.append(token)
    yield piece
"""

RANGE = """def limit(amount):
    if amount <= 2 or amount >= 8:
        raise ValueError('need 2 < amount <= 8')
    return amount
"""

ADJUST = """def translate(offset, gaps):
    position = offset
    for lo, hi in gaps:
        if position < lo:
            break
        position -= hi - lo
    return position
"""

COORDINATE = """class Labels:
    def __init__(self, count):
        self.count = count

    def __len__(self):
        return self.count

    def __getitem__(self, number):
        if number >= self.count:
            raise IndexError(number)
        return f'row{number}'
"""

VIEW = """from itertools import islice


class Visible:
    def __init__(self):
        self.slots = [4, None, 6, 7]

    def __iter__(self):
        return (slot for slot in self.slots if slot is not None)

    def __len__(self):
        return sum(1 for _ in self)

    def _position(self, number):
        if number < 0:
            number += len(self)
        result = number
        for hole in [1]:
            if result >= hole:
                result += 1
        return result

    def window(self, lo, hi):
        if lo is not None:
            lo = self._position(lo)
        if hi is not None:
            hi = self._position(hi)
        return islice(self, lo, hi)
"""

SEGMENTS = """class Chapters(list):
    def __init__(self):
        self.parts = [[2, 3], [4, 5]]

    def locate(self, index):
        if index < 0:
            index += sum(map(len, self.parts))
        pos = index
        for k, part in enumerate(self.parts):
            if pos < len(part):
                break
            pos -= len(part)
        if pos < 0:
            return None, None
        return k, pos

    def insert(self, index, value):
        k, pos = self.locate(index)
        if k is None:
            raise IndexError()
        self.parts[k].insert(pos, value)
"""


@pytest.mark.parametrize("source, ticket, old, new, rule", [
    (STREAMS, "Flatten multiple streams", "assert merge('abc') == ['a', 'b', 'c']",
     "assert merge(['ab'], ['cd']) == ['ab', 'cd']", "flatten_one_level"),
    (PARTITION, "Avoid a nested group when the limit is zero",
     "assert list(split('a,b', 1)) == [['a'], ['b']]",
     "assert list(split(iter('a,b'), 0)) == [['a', ',', 'b']]", "materialize_unsplit_input"),
    (RANGE, "Correct the interval in the error message", "assert limit(3) == 3",
     "with self.assertRaisesRegex(ValueError, 'need 2 < amount < 8'):\n    limit(8)",
     "describe_accepted_interval"),
    (ADJUST, "Locate the offset after two gaps",
     "assert translate(2, [(0, 2), (5, 7)]) == 0",
     "assert translate(10, [(0, 5), (6, 9)]) == 2", "compare_original_coordinate"),
    (COORDINATE, "Handle negative indexing",
     "assert Labels(6)[2] == 'row2'\nwith self.assertRaises(IndexError):\n    Labels(3)[3]",
     "assert Labels(3)[-1] == 'row2'\nwith self.assertRaises(IndexError):\n    Labels(3)[-4]",
     "normalize_negative_subscript"),
    (VIEW, "Keep slice bounds in visible positions",
     "assert list(Visible().window(None, None)) == [4, 6, 7]",
     "assert list(Visible().window(1, 2)) == [6]\nassert list(Visible().window(-99, -1)) == [4, 6]",
     "slice_visible_elements"),
    (SEGMENTS, "Clamp insert before the beginning",
     "c = Chapters()\nc.insert(3, 0)\nassert c.parts == [[2, 3], [4, 0, 5]]",
     "c = Chapters()\nc.insert(-8, 1)\nassert c.parts == [[1, 2, 3], [4, 5]]",
     "insert_at_beginning"),
])
def test_follow_sequence_and_interval_roles(tmp_path, source, ticket, old, new, rule):
    result = evaluate(tmp_path, source, ticket, old, new, budget=10)
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    graph = result["native_graph"]
    assert any(n["attrs"].get("rule") == rule for n in graph["nodes"])


TAGS = """def tag(key):
    if not key:
        return 'none'
    elif key[0] == 'B' or key.startswith('id'):
        return 'important'
    else:
        return 'normal'
"""
TYPES = """def archived(path):
    if path.endswith('.tar'):
        return True
    else:
        return False
"""
DROP = """def clean(label):
    if not label:
        return label
    elif not label.startswith('_'):
        return label
    else:
        return label[1:]
"""


@pytest.mark.parametrize("source,ticket,control,target,rule", [
    (TAGS, "Mark labels starting with 'D'. Add 'D' to the rule.",
     "assert tag('id42') == tag('B') == 'important'\nassert tag('Cat') == tag('E') == 'normal'",
     "assert tag('Dusk') == 'important'", "extend_affix_case"),
    (TYPES, "Include the suffix '.zip'. Add '.zip' to the archive type.",
     "assert archived('a.tar') and not archived('a.zip.tmp')",
     "assert archived('b.zip')", "extend_affix_case"),
    (DROP, "Keep labels beginning with '__' unchanged",
     "assert clean('_abc') == clean('abc') == 'abc'",
     "assert clean('__doc__') == '__doc__'", "preserve_affix"),
])
def test_join_a_quoted_affix_to_an_existing_branch(tmp_path, source, ticket, control, target, rule):
    result = evaluate(tmp_path, source, ticket, control, target)
    assert result["status"] == "proposed", result.get("reason")
    assert any(n["attrs"].get("rule") == rule for n in result["native_graph"]["nodes"])


ERASE = """def unpack(slots):
    return list(slots)


def remove(records: list[str], slots: list[int]):
    positions = unpack(slots)
    for i in sorted(positions, reverse=True):
        try:
            del records[i]
        except IndexError:
            pass
    return records
"""


def test_only_remove_requested_positions_once(tmp_path):
    checks = """assert remove(list('abcd'), [1, 3, 88]) == ['a', 'c']
assert unpack([0, 0, 1]) == [0, 0, 1]"""
    change = evaluate(tmp_path, ERASE, "Delete repeated positions only once", checks,
                      "assert remove(list('abcd'), [1, 1]) == list('acd')")
    assert change["status"] == "proposed", change.get("reason")
    assert "sorted(set(positions)" in change["patch"] and "return set(" not in change["patch"]
    updated = change["revisions"][0]["updated"]
    checked = evaluate(tmp_path, updated, "Resolve negative positions before removal", checks,
                       """assert remove(list('abcd'), [-7, -1, -3, 1]) == ['a', 'c']
assert remove(list('abcd'), [3, -1]) == ['a', 'b', 'c']
assert remove([], [-1, 1]) == []""")
    assert checked["status"] == "proposed", checked.get("reason")
    assert any(n["attrs"].get("rule") == "original_removal_positions"
               for n in checked["native_graph"]["nodes"])


SEARCH = """def find(names, target):
    pos = len(names) - 1
    while pos:
        if names[pos] == target:
            return pos
        pos -= 1
    return -1
"""
SLICE = """def select(values, at, stop=None):
    if stop is None:
        stop = at + 1 if at >= 0 else len(values) + at + 1
    return values[at:stop]
"""
SCORE = """def order(left, right):
    return (left > right) - (left < right)
"""
AVERAGE = """def average(scores):
    return sum(scores) / len(scores)
"""
CLEAN = """def digit(symbol):
    return ' ' if symbol.upper() == symbol.lower() else symbol
"""


@pytest.mark.parametrize("source,ticket,control,target,rule", [
    (SEARCH, "Include index zero when searching backwards", "assert find('abcb', 'b') == 3",
     "assert find('abc', 'a') == 0\nassert find('abc', 'z') == -1", "bounded_backward_search"),
    (SLICE, "Return an empty slice before the first item",
     "assert select('ABC', -1) == 'C'\nassert select('ABC', 0, -1) == 'AB'",
     "assert select('ABC', -5) == ''", "clamp_computed_stop"),
    (SCORE, "Normalize comparisons in a comparator", "assert order(1, 1) == 0",
     """class Result:
    def __lt__(self, other):
        return ['earlier']
    def __gt__(self, other):
        return []
assert order(Result(), None) == -1""", "subtract_logical_results"),
    (AVERAGE, "Return NaN for the average of empty sequences", "assert average([2, 4]) == 3",
     "from math import isnan\nassert isnan(average([]))", "empty_mean_is_nan"),
    (CLEAN, "Keep alphanumeric symbols when stripping punctuation",
     "assert digit('@') == ' '\nassert digit('a') == 'a'",
     "assert digit('8') == '8'\nassert digit('語') == '語'", "keep_alphanumeric"),
])
def test_repair_by_observed_boundary(tmp_path, source, ticket, control, target, rule):
    answer = evaluate(tmp_path, source, ticket, control, target, budget=7)
    assert answer["status"] == "proposed", answer.get("reason")
    assert any(n["attrs"].get("rule") == rule for n in answer["native_graph"]["nodes"])
