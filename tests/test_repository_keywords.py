"""A rejected keyword needs a matching call boundary and a source contract."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

MODULE = """def wrap(rows):
    return take(rows)


def take(rows, *, limit=3):
    return rows[:limit]
"""
CLASS = """class Reader:
    def collect(self, rows):
        return self.take(rows)

    def take(self, rows, limit=3):
        return rows[:limit]
"""
ORDER = """def fits(a, b):
    return a <= b
"""
GROUPS = """def chunks(source, separator):
    group = []
    for token in source:
        if separator(token):
            yield group
            group = []
        else:
            group.append(token)
    yield group
"""
FACTORY = """def categories(labels):
    return set(labels)
"""
PAIRS = """from operator import gt, lt
from itertools import starmap

def in_order(pairs, reverse=False):
    violation = lt if reverse else gt
    return not any(starmap(violation, pairs))
"""
MERGE = """from functools import reduce

def combine_all(groups):
    return (reduce(set().union, group) for group in groups)
"""


def run(tmp_path, source, ticket, original, revised, observe=suite_checks, other="", budget=2):
    files = {"lib.py": source}
    suite = tmp_path / "test_caller.py"
    suite.write_text(f'''import unittest
from lib import *


class Client(unittest.TestCase):
    def test_existing(self):
        {original}

    def test_new(self):
        {revised}
{other}''')
    with observe(files, [suite]) as checks:
        parent = checks.measure(trace=True)
        assert parent["failed"] and "unexpected keyword argument" in str(parent["diagnostics"])
        return coding.repair(ticket, files, checks=checks, budget=budget)


@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_missing_keyword_can_follow_a_callee_default(tmp_path, capsys, observe):
    ticket = "Allow wrap to forward limit."
    assert not coding.repair(ticket, {"lib.py": MODULE})["patch"]
    answer = run(tmp_path, MODULE, ticket, "self.assertEqual(wrap('abcde'), 'abc')",
                 "self.assertEqual(wrap('abcde', limit=4), 'abcd')", observe)
    assert answer["status"] == "proposed", answer.get("reason")
    assert answer["trials"] == 2 and answer["public_checks"] == "improved_twice"
    assert "def wrap(rows, *, limit=3):" in answer["patch"] and "take(rows, limit=limit)" in answer["patch"]
    nodes = answer["native_graph"]["nodes"]
    site, = [n["attrs"] for n in nodes if n["type"] == "CodeCallSite"]
    assert site["failing_checks"] == "0" and site["passing_checks"] == "1"
    explain(answer["native_graph"])
    log = capsys.readouterr().err
    assert "rejected argument" in log and "callee default" in log and "pass keyword" in log
    assert "1 failing check." in log


@pytest.mark.parametrize("source, ticket, old, new, change", [
    (CLASS, "Add limit to Reader.collect", "Reader().collect('abcd') == 'abc'",
     "Reader().collect('abcd', limit=0) == ''", "self.take(rows, limit=limit)"),
    (ORDER, "Add strict to fits", "fits(4, 4)", "not fits(4, 4, strict=True)", "a < b if strict else a <= b"),
    (ORDER.replace("<=", "<"), "Support inclusive for fits", "not fits(4, 4)",
     "fits(4, 4, inclusive=True)", "a <= b if inclusive else a < b"),
    (GROUPS, "Add keep_delimiter to chunks", "list(chunks('a3', str.isdigit)) == [['a'], []]",
     "list(chunks('a3', str.isdigit, keep_delimiter=True)) == [['a'], ['3'], []]", "yield [token]"),
    (FACTORY, "Allow set_factory for categories", "categories('xx') == {'x'}",
     "categories('xx', set_factory=list) == ['x', 'x']", "return set_factory(labels)"),
    (MERGE, "Support base_set for combine_all",
     "list(combine_all([[{1}, {2}]])) == [{1, 2}]",
     "type(next(combine_all([[{1}, {2}]], base_set=frozenset))) is frozenset",
     "union = base_set().union"),
    (PAIRS, "Add strict to in_order", "in_order([(1, 1)]) and in_order([(2, 1)], True)",
     "not in_order([(1, 1)], strict=True) and in_order([(2, 1)], True, strict=True)",
     "(le if reverse else ge) if strict else"),
])
def test_confirm_effects_on_new_and_existing_callers(tmp_path, source, ticket, old, new, change):
    answer = run(tmp_path, source, ticket, "assert " + old, "assert " + new)
    assert answer["status"] == "proposed", answer.get("reason")
    assert change in answer["patch"]


@pytest.mark.parametrize("source, ticket, other", [
    (MODULE, "Do not add limit to wrap", ""),
    (MODULE, "Forward limit to another method", ""),
    (MODULE, "Allow wrap to forward 'limit'", "\n    def test_other(self):\n        wrap('x', other=6)\n"),
    (MODULE, "Allow wrap to forward limit", "\n    def test_other(self):\n        assert False\n"),
    (MODULE.replace("return take", "take(rows)\n    return take"), "Pass limit to wrap", ""),
    (MODULE.replace("limit=3", "limit=int('3')"), "Add limit to wrap", ""),
    (MODULE.replace("take(rows)", "take(rows, 3)").replace("*, limit", "limit"), "Add limit to wrap", ""),
    (MODULE.replace("take(rows)", "take(*(rows,))"), "Add limit to wrap", ""),
    (MODULE + "\nwrap = wrap\n", "Support limit for wrap", ""),
    (MODULE + "\ntake = take\n", "Support limit for wrap", ""),
    (MODULE + "\nclass Other:\n    def wrap(self):\n        pass\n", "Support limit for wrap", ""),
])
def test_rejected_keywords_cannot_name_unrequested_or_unbound_edits(tmp_path, source, ticket, other):
    reply = run(tmp_path, source, ticket, "self.assertEqual(wrap('abcde'), 'abc')",
                "self.assertEqual(wrap('abcde', limit=4), 'abcd')", other=other)
    assert not reply["patch"] and reply["status"] == "needs_clarification"


@pytest.mark.parametrize("source", [
    PAIRS + "\nle = 10\n",
    PAIRS.replace("reverse=False", "reverse=False, ge=True"),
    PAIRS.replace("from operator import gt, lt", "from operator import gt, lt, le"),
])
def test_companion_comparator_cannot_mask_another_binding(tmp_path, source):
    answer = run(tmp_path, source, "Add strict to in_order", "assert in_order([(1, 1)])",
                 "assert not in_order([(1, 1)], strict=True)")
    assert not answer["patch"]
