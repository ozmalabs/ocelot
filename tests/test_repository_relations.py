"""Repair expressions from related uses and protect callers from passing shortcuts."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="requires native editor, bubblewrap and system Python",
)


def repair(tmp_path, source, checks, ticket, *, filename="test_menu.py", extra=None, budget=6):
    file = tmp_path / filename
    file.write_text(checks)
    files = {"demo/menu.py": source, **(extra or {})}
    with pytest_checks(files, [file]) as suite:
        return coding.repair(ticket, files, checks=suite, budget=budget)


def attrs(answer, kind):
    return [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == kind]


def changed(answer, expected):
    assert answer["status"] == "proposed", answer.get("reason")
    assert answer["public_checks"] == "improved_twice"
    edit, = answer["revisions"]
    assert edit["path"] == "demo/menu.py"
    assert edit["updated"] == expected


BEFORE = "def valid(size, limit):\n    return size < limit\n"
TEST = """from demo.menu import valid

def test_more():
    assert valid(3, 1)

def test_less():
    assert not valid(1, 3)

def test_same():
    assert not valid(2, 2)
"""
HEADING = "Fix valid for large sizes (#42)\n\n"


@pytest.mark.parametrize("name", ["test_menu.py", "demo/tests/test_menu.py"])
def test_only_measured_history_entry_can_reference_a_separate_suite(tmp_path, name):
    result = repair(tmp_path, BEFORE, TEST, HEADING + "* Update " + name, budget=5)
    changed(result, BEFORE.replace("<", ">"))
    assert attrs(result, "CodeTestReference") == [dict(path="demo/menu.py", test=name)]


@pytest.mark.parametrize("ticket,filename,extra", [
    ("Fix large sizes\n* Update test_menu.py", "test_menu.py", {}),
    (HEADING + "Update test_menu.py", "test_menu.py", {}),
    (HEADING + "* Update test_menu.py", "test_food.py", {}),
    (HEADING + "* Update test_menu.py", "test_menu.py", {"other/menu.py": BEFORE}),
    (HEADING + "* Update other/tests/test_menu.py", "test_menu.py", {}),
    (HEADING + "* Update test_menu.py\nIn missing.py", "test_menu.py", {}),
])
def test_unknown_ambiguous_or_explicit_scopes_still_bind(tmp_path, ticket, filename, extra):
    result = repair(tmp_path, BEFORE, TEST, ticket, filename=filename, extra=extra)
    assert not result["patch"] and result["trials"] == 0


AVERAGE = """def average(scores=None):
    if scores is not None:
        value = sum(scores) / len(scores)
    else:
        scores = {name: 0 for name in ['a', 'b']}
        value = 0
    for key in scores:
        assert scores[key] >= 0
    return value
"""
AVERAGE_TEST = """from demo.menu import average

def test_strings():
    assert average({'a': 3, 'b': 7}) == 5

def test_other():
    assert average() == 0
"""


def test_use_values_in_an_average_when_both_branches_index_the_mapping(tmp_path):
    answer = repair(tmp_path, AVERAGE, AVERAGE_TEST, "Correct average")
    changed(answer, AVERAGE.replace("sum(scores)", "sum(scores.values())"))
    assert attrs(answer, "CodeRepairInvariant")[0]["rule"] == "sum_mapping_values"


EXCLUDE = """def select(exact=None, low=None, high=None):
    if exact is not None and any([low, high]):
        raise ValueError("choose a single style")
    return exact, low, high
"""
EXCLUDE_TEST = """import pytest
from demo.menu import select

def test_exclude():
    with pytest.raises(ValueError):
        select(1, high=0)

def test_none():
    assert select(1) == (1, None, None)
    assert select(low=0) == (None, 0, None)

def test_both():
    with pytest.raises(ValueError):
        select(1, low=2)
"""


def test_false_optional_arguments_are_provided(tmp_path):
    answer = repair(tmp_path, EXCLUDE, EXCLUDE_TEST, "Reject an exact size with zero upper bound")
    changed(answer, EXCLUDE.replace("[low, high]", "(low is not None, high is not None)"))
    assert attrs(answer, "CodeRepairInvariant")[0]["rule"] == "check_optional_group"


UPDATE = """class Ledger(dict):
    def has_item(self, sku):
        return sku in self
    def set_item(self, sku, **values):
        self[sku] = values

def highest(records, price):
    ledger = Ledger()
    for sku, row in records:
        value = row[price]
        if not ledger.has_item(sku):
            ledger.set_item(sku, price=value)
        else:
            best = max(value, ledger[sku][price])
            ledger.set_item(sku, price=best)
    return ledger
"""
UPDATE_TEST = """from demo.menu import highest

def test_custom_currency():
    assert highest([('a', {'eur': 9}), ('a', {'eur': 3})], 'eur') == {'a': {'price': 9}}

def test_normal():
    assert highest([('b', {'price': 3}), ('b', {'price': 8})], 'price') == {'b': {'price': 8}}
"""


def test_use_the_keyword_of_both_writers_for_an_internal_read(tmp_path):
    answer = repair(tmp_path, UPDATE, UPDATE_TEST, "Update the running price with a different input field")
    changed(answer, UPDATE.replace("ledger[sku][price]", 'ledger[sku]["price"]'))
    assert attrs(answer, "CodeRepairInvariant")[0]["rule"] == "read_stored_keyword"
    assert {n["role"] for n in attrs(answer, "CodeFlowEvidence")} >= {"tested keys", "initial writer", "update writer"}


PAIRS = """def visit(cells, row, apply):
    for column, value in cells[row].items():
        apply(row, column, value)

def blocked(grid, i, j, reject):
    visit(grid, i, reject)
    if j in grid[i] and reject(grid, i, j):
        return True
    return False
"""
PAIRS_TEST = """from demo.menu import blocked

def reject(i, j, value):
    return value.get("blocked", False)

def test_blocked():
    assert blocked({2: {1: {"blocked": True}}}, 2, 1, reject)

def test_missing():
    assert not blocked({2: {}}, 2, 1, reject)

def test_available():
    assert not blocked({2: {1: {}}}, 2, 1, reject)
"""


def test_follow_an_operation_to_an_executed_callee(tmp_path):
    answer = repair(tmp_path, PAIRS, PAIRS_TEST, "Fix the lookup after traversal")
    changed(answer, PAIRS.replace("reject(grid, i, j)", "reject(i, j, grid[i][j])"))
    assert attrs(answer, "CodeRepairInvariant")[0]["rule"] == "restore_callback_arguments"
    assert {n["role"] for n in attrs(answer, "CodeFlowEvidence")} >= {"shared callback", "callback example"}


def test_an_unexecuted_forwarder_cannot_supply_an_example(tmp_path):
    program = PAIRS.replace("    visit(grid, i, reject)", "    if i < 0:\n        visit(grid, i, reject)")
    answer = repair(tmp_path, program, PAIRS_TEST, "Fix the lookup after traversal")
    assert all(n["rule"] != "restore_callback_arguments" for n in attrs(answer, "CodeRepairInvariant"))


STAGES = """def clear(order, level, checks):
    if level == 1:
        return checks.active(order)
    elif level == 2:
        return not checks.cancelled(order)
    return False
"""
STAGES_TEST = """from demo.menu import clear

class Policy:
    def active(self, order):
        return order[0]
    def cancelled(self, order):
        return order[1]

def test_missing():
    assert not clear((False, False), 2, Policy())

def test_blocked():
    assert not clear((True, True), 2, Policy())

def test_ready():
    assert clear((True, False), 2, Policy())
"""


def test_require_both_checks_in_the_next_branch(tmp_path):
    answer = repair(tmp_path, STAGES, STAGES_TEST, "Check both active and cancelled for level two")
    changed(answer, STAGES.replace("return not", "return checks.active(order) and not"))
    assert attrs(answer, "CodeRepairInvariant")[0]["value"] == "active cancelled"


def test_do_not_merge_unrequested_predicates(tmp_path):
    answer = repair(tmp_path, STAGES, STAGES_TEST, "Do not check both active and cancelled")
    assert not any(n["rule"] == "require_previous_predicate" for n in attrs(answer, "CodeRepairInvariant"))


CONSUME = """def labels(raw, forward, grouped):
    result = []
    if forward:
        labels = iter(raw)
        for item in labels:
            result.append(item)
    else:
        labels = iter(reversed(raw))
    if grouped:
        for item in labels:
            result.append((item,))
    else:
        for item in labels:
            result.append(item)  # unchanged fallback
    return result
"""
CONSUME_TEST = """from demo.menu import labels

def test_grouped_and_original():
    raw = 'ab'
    assert labels(raw, True, False) == ['a', 'b']
    assert labels(raw, True, True) == [('a',), ('b',)]

def test_reverse():
    assert labels('ab', False, False) == ['b', 'a']
    assert labels('ab', False, True) == [('b',), ('a',)]
"""


def test_defer_the_duplicate_consumer_until_after_the_dispatch(tmp_path):
    answer = repair(tmp_path, CONSUME, CONSUME_TEST, "Remove the premature consumption of labels")
    changed(answer, CONSUME.replace("        for item in labels:\n            result.append(item)\n", "", 1))
    assert attrs(answer, "CodeRepairInvariant")[0]["rule"] == "defer_duplicate_traversal"


PADDING = """class Matches:
    def __init__(self, values, more):
        parts = self.align(values, more)
        self.left, self.right, self.n = parts

    def align(self, values, more):
        left = list(values)
        right = list(values)
        n = len(left)
        if n < len(more):
            extra = [item for item in more[n:]]
            right = list(right) + extra
            left = list(left) + [set()] * len(extra)
        return left, right, n

    def ready(self):
        if len(self.left) > self.n:
            return False
        return True
"""
PADDING_TEST = """from demo.menu import Matches

def test_more():
    result = Matches([{'a'}], [{'a'}, {'b'}])
    assert result.ready()
    assert result.right == [{'a'}, {'b'}]

def test_empty():
    assert Matches([], []).ready()
"""


def test_unpacked_count_guard_points_back_to_the_padding_producer(tmp_path):
    result = repair(tmp_path, PADDING, PADDING_TEST, "Ignore empty padding in the count")
    changed(result, PADDING.replace("            left = list(left) + [set()] * len(extra)\n", ""))
    assert attrs(result, "CodeRepairInvariant")[0]["rule"] == "exclude_counted_padding"


def test_retain_padding_when_an_indexed_access_needs_the_tail(tmp_path):
    program = PADDING + "\n    def at(self, index):\n        return self.left[index]\n"
    result = repair(tmp_path, program, PADDING_TEST, "Ignore empty padding in the count")
    assert all(n["rule"] != "exclude_counted_padding" for n in attrs(result, "CodeRepairInvariant"))
