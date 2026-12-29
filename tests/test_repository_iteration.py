"""Follow an iteration protocol through imports. Edit just the failing caller."""
import hashlib
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="requires native editor, bubblewrap and system Python",
)

SUPPORT = '''\
from collections.abc import Mapping
import inspect as signatures

def pairs(rows):
    if isinstance(rows, Mapping):
        return rows.items()
    return enumerate(rows)

def width(action, limit):
    return min(len(signatures.signature(action).parameters), limit)

def send(action, *values, **options):
    available = len(values)
    wanted = options["size"] if "size" in options else width(action, available)
    end = min([available, wanted])
    return action(*values[:end])

def walk(rows, operation=None):
    if operation is None:
        op = str
        argc = 1
    else:
        op = signatures.unwrap(operation)
        argc = width(op, limit=3)
    entries = pairs(rows)
    for slot, row in entries:
        yield send(op, row, slot, rows, size=argc), row, slot, rows
'''

FOLD = '''\
from collections.abc import Mapping
from .stream import pairs as indexed

def compute(source, update, initial):
    stream = iter(indexed(source))
    total = initial
    for slot, row in stream:
        total = update(total, row, slot)
    return total

def backward(values, aggregate, seed):
    if isinstance(values, Mapping):
        values = dict(reversed(list(values.items())))
    else:
        values = list(values)[::-1]
    return compute(values, aggregate, seed)
'''
FOLD_TEST = '''\
    def test_mapping(self):
        fn = lambda log, value, key: log + [(value, key)]
        assert backward({"x": 2, "y": 2}, fn, []) == [(2, "y"), (2, "x")]
        assert backward([], fn, []) == []

    def test_order(self):
        fn = lambda log, value, key: log + [(value, key)]
        assert backward(iter(["a", "a", "b"]), fn, []) == [("b", 2), ("a", 1), ("a", 0)]
'''
PROJECT = '''\
from __future__ import annotations
import inspect
import typing as ty
from .stream import walk as mapped

V = ty.TypeVar("V")

@ty.overload
def accept(values: ty.Sequence[V], keep: ty.Callable[[V, int, ty.Sequence[V]], bool]) -> list[V]: ...
@ty.overload
def accept(values: ty.Sequence[V], keep: ty.Callable[[V, int], bool]) -> list[V]: ...
@ty.overload
def accept(values: ty.Sequence[V], keep: ty.Callable[[V], bool]) -> list[V]: ...
def accept(values, keep):
    kept = []
    for valid, value, _, _ in mapped(values, keep):
        if valid:
            kept.append(value)
    return kept

def flags(values: ty.Sequence[V], active: ty.Union[ty.Callable[[V], bool], None] = None):
    if active is not None:
        check = inspect.unwrap(active)
        output = [check(value) for value in values]
    else:
        output = values
    return output
'''
PLAIN = PROJECT.replace(
    "values: ty.Sequence[V], active: ty.Union[ty.Callable[[V], bool], None] = None", "values, active=None"
)
FLAG_TEST = '''\
    def test_unary(self):
        data = [1, 2, 3]
        assert flags(data) is data
        assert flags(data, lambda x: x % 2 == 1) == [True, False, True]
        assert accept(data, lambda x: x == 2) == [2]

    def test_positions(self):
        data = [8, 8, 8]
        assert flags(data, lambda x, slot: slot == 1) == [False, True, False]
        assert flags(data, lambda x, slot, parent: parent is data and slot == 2) == [False, False, True]
'''
INDEX_REQUEST = "Pass index and sequence to the callback."
FOLD_REQUEST = "Preserve original positions during reverse traversal."


def attempt(tmp_path, source=PROJECT, support=SUPPORT, ticket=INDEX_REQUEST, examples=FLAG_TEST):
    files = {"report/__init__.py": "", "report/stream.py": support, "report/render.py": source}
    case = tmp_path / "test_report.py"
    case.write_text("from unittest import TestCase\nfrom report.render import *\n\nclass Client(TestCase):\n"
                    + examples)
    with suite_checks(files, [case]) as checks:
        obs = checks.measure(trace=True)
        assert len(obs["failed"]) == len(obs["passed"]) == 1, obs
        return coding.repair(ticket, files, checks=checks, budget=4)


def solution(result, name, capsys):
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    graph = result["native_graph"]
    info, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeImportedIteration"]
    assert info["path"] == "report/stream.py" and info["symbol"] == name
    assert info["sha256"] == hashlib.sha256(SUPPORT.encode()).hexdigest()
    explain(graph)
    message = capsys.readouterr().err
    assert f"Reuse {name} from report/stream.py:" in message and "sequence positions" in message
    revision, = result["revisions"]
    assert revision["path"] == "report/render.py"
    return revision["updated"]


def test_preserve_the_original_key(tmp_path, capsys):
    proposed = attempt(tmp_path, FOLD, ticket=FOLD_REQUEST, examples=FOLD_TEST)
    revised = solution(proposed, "pairs", capsys)
    assert "    values = dict(reversed(list(indexed(values))))" in revised
    assert revised.split("def backward")[0] == FOLD.split("def backward")[0]


@pytest.mark.parametrize("source", [PLAIN, PROJECT])
def test_reuse_an_existing_arity_adapter(tmp_path, capsys, source):
    revised = solution(attempt(tmp_path, source), "walk", capsys)
    assert "output = [result for result, _, _, _ in mapped(values, active)]" in revised
    before, after = revised.split("def flags")
    assert before == source.split("def flags")[0]
    assert "check = " not in after
    if source == PROJECT:
        assert "ty.Callable[[V, int, ty.Sequence[V]], bool]" in after
        assert "ty.Callable[[V, int], bool]" in after
        assert "ty.Callable[[V], bool]" in after
    else:
        assert "ty.Callable" not in after


@pytest.mark.parametrize("options", [
    dict(ticket="Never pass index and sequence to the callback."),
    dict(ticket="Investigate values in a list."),
    dict(source=PROJECT.replace("return output", "return output if active is None else check and output")),
    dict(source=PROJECT.replace("ty.Callable[[V, int]", "ty.Callable[[V, str]")),
    dict(source=PROJECT.replace("if valid:", "if value == 2:")),
    dict(support=SUPPORT.replace("row, slot, rows, size", "row, slot, list(rows), size")),
    dict(support=SUPPORT.replace("limit=3", "limit=2")),
    dict(support=SUPPORT.replace("values[:end]", "values[:1]")),
    dict(support=SUPPORT.replace("size=argc), row, slot, rows", "size=argc), row, rows, slot")),
    dict(source=FOLD, ticket=FOLD_REQUEST, examples=FOLD_TEST,
         support=SUPPORT.replace("enumerate(rows)", "enumerate(rows, 0)")),
])
def test_require_consistent_evidence(tmp_path, options):
    result = attempt(tmp_path, **options)
    assert not any(n["type"] == "CodeImportedIteration" for n in result["native_graph"]["nodes"])


KEYS = """\
from collections.abc import Mapping as Fields
from .stream import read, pairs

def matches(subject, expected):
    return includes(subject, expected)

def includes(record, wanted):
    if not isinstance(wanted, Fields):
        return record == wanted
    same = True
    for field, value in pairs(wanted):
        try:
            current = read(record, field)
        except (TypeError, ValueError):
            same = False
        else:
            same = current == value
        if not same:
            break
    return same
"""

READ = SUPPORT + """
ABSENT = object()
TYPES = (str, int)

def read(data, name):
    found = data.get(name, ABSENT)
    if found is ABSENT:
        found = data.get(int(name), ABSENT)
    return found
"""

LITERAL = "Require literal mapping keys in partial matches."
KEPT = "assert read({2: 'v'}, '2') == 'v'"
MATCH = """\
    def test_missing(self):
        assert not matches({2: "v"}, {"2": "v"})

    def test_lookup(self):
        """ + KEPT + "\n"
DIRECTION = """\
        assert matches({2: "v", 3: "more"}, {2: "v"})
        assert not matches({2: "v"}, {2: "v", 3: "more"})
"""


def test_distinguish_key_lookup_from_reversed_arguments(tmp_path, capsys):
    conflict = attempt(tmp_path, KEYS, READ, LITERAL, MATCH)
    assert conflict["status"] == "needs_clarification" and not conflict["patch"]
    assert "extra key" in conflict["reason"] and "report/render.py:5" in conflict["reason"]
    explain(conflict["native_graph"])
    note = capsys.readouterr().err
    assert "which direction" in note and "argument order" in note
    clarified = attempt(tmp_path, KEYS, READ, LITERAL, MATCH + DIRECTION)
    assert clarified["public_checks"] == "improved_twice", clarified.get("reason")
    revision, = clarified["revisions"]
    assert revision["path"] == "report/render.py"
    assert "if isinstance(record, Fields) and field not in record:" in revision["updated"]
    assert "return includes(subject, expected)" in revision["updated"]


@pytest.mark.parametrize("options", [
    dict(ticket="Do not require exact mapping keys."),
    dict(support=READ.replace("TYPES = (str, int)", "TYPES = (int, str)\n(int, _) = TYPES")),
    dict(support=READ.replace("data.get(int(name), ABSENT)", "data.get(2, ABSENT)")),
    dict(source=KEYS.replace("current == value", "current is not None")),
    dict(source=KEYS.replace("same = False", "same = True")),
    dict(source=KEYS.replace("read(record, field)", "read(record, str(field))")),
])
def test_no_key_guard_without_a_literal_mismatch_path(tmp_path, options):
    arguments = dict(source=KEYS, support=READ, ticket=LITERAL, examples=MATCH)
    result = attempt(tmp_path, **{**arguments, **options})
    assert not any(n["type"] == "CodeImportedIteration" for n in result["native_graph"]["nodes"])
