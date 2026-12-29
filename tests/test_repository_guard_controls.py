"""A passing branch shortcut exposes a gap in the supplied examples."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

CATEGORIES = """def special(tag):
    return tag == 'k'
"""
TRAVERSAL = """def total(items, start):
    if not items:
        return start
    amount = start
    for x in items:
        amount += x
    return amount
"""
SEGMENTS = """def lookup(groups, index):
    if len(groups) == 1:
        return groups[0]
    else:
        return groups[index]
"""


def run(tmp_path, program, old, new, ticket="Correct the failing result.", extra=""):
    test = tmp_path / "test_client.py"
    test.write_text(f'''from unittest import TestCase
from subject import *


class Client(TestCase):
    def test_control(self):
        assert {old}

    def test_target(self):
        assert {new}
{extra}
''')
    files = {"subject.py": program}
    with suite_checks(files, [test]) as checks:
        return coding.repair(ticket, files, checks=checks, budget=48)


@pytest.mark.parametrize("program,control,failure,hint,witness", [
    (CATEGORIES, "special('k') and not special('b')", "special('q')", "outside the category", 2),
    (TRAVERSAL, "total([], 5) == 5", "total([1, 2], 3) == 3", "nonempty items", 5),
    (SEGMENTS, "lookup([3], 0) == 3", "lookup([3, 6], 1) == 3", "multi-item groups", 5),
])
def test_a_passing_shortcut_needs_a_distinguishing_example(tmp_path, capsys, program, control, failure,
                                                           hint, witness):
    reply = run(tmp_path, program, control, failure)
    assert reply["status"] == "needs_clarification" and not reply["patch"], reply.get("patch")
    assert hint in reply["reason"], reply["reason"]
    graph = reply["native_graph"]
    edges = graph["edges"]
    conflict, = [e["tgt"] for e in edges if e["type"] == "needs_control_for"]
    assert any(e["tgt"] == conflict and e["type"] == "exposes_gap" for e in edges)
    fact, = [n["attrs"] for n in graph["nodes"] if n["id"] == conflict]
    assert fact["witness"] == str(witness)
    explain(graph)
    assert "A passing edit conflicts" in capsys.readouterr().err


def test_an_explicit_lexical_contract_can_be_tested(tmp_path):
    reply = run(tmp_path, CATEGORIES, "special('k') and not special('b')", "special('q')",
                "Replace `tag == 'k'` with `tag >= 'k'`.")
    assert reply["status"] == "proposed" and "tag >= 'k'" in reply["patch"]
    assert reply["public_checks"] == "improved_twice"


def test_a_rejected_shortcut_alone_is_not_a_gap(tmp_path):
    other = """
    def test_sentinel(self):
        assert not special('p')
"""
    reply = run(tmp_path, CATEGORIES, "special('k') and not special('b')", "special('q')", extra=other)
    assert not reply["patch"]
    graph = reply["native_graph"]
    assert any(n["type"] == "CodeGuardConflict" for n in graph["nodes"])
    assert not any(e["type"] == "needs_control_for" for e in graph["edges"])


@pytest.mark.parametrize("producer, line", [("return list(tags)", 2),
                                             ("values = list(tags)\n    return values", 3)])
def test_changing_a_result_collection_needs_a_direct_contract(tmp_path, producer, line):
    program = f"""def expand(tags):
    {producer}

def distinct_count(tags):
    return len(expand(tags))
"""
    reply = run(tmp_path, program, "distinct_count('ab') == 2", "distinct_count('aba') == 2",
                "Do not count duplicate tags")
    assert reply["status"] == "needs_clarification" and not reply["patch"], reply["patch"]
    assert "result type, ordering" in reply["reason"]
    conflict, = [node["attrs"] for node in reply["native_graph"]["nodes"]
                 if node["type"] == "CodeGuardConflict"]
    assert conflict["subject"] == "expand" and conflict["witness"] == str(line)


@pytest.mark.parametrize("source,control,failing,hint", [
    ("def use(key, values):\n    return key not in values or values[key]\n",
     "use('x', {'x': True})", "use('x', {'x': False})", "missing key"),
    ("def use(key, table, accepts):\n    return key in table and accepts(key)\n",
     "use('x', {'x'}, bool)", "use('x', {'x'}, lambda arg: False)", "whether to call accepts"),
    ("""class Matches:
    choices = {0: True, 1: False, 2: True, 3: True}
    def __contains__(self, key):
        return self.choices[key]
""", "2 in Matches()", "1 in Matches()", "unshifted key"),
    ("""class Cart:
    def __init__(self):
        self.weight = 6
        self.limit = 3
    def fits(self, grams, quantity):
        if grams > self.weight:
            return False
        elif quantity > self.limit:
            return False
        return True
""", "not Cart().fits(7, 1) and not Cart().fits(2, 7)", "Cart().fits(4, 5)", "different from the limit"),
])
def test_collapsing_distinct_cases_with_a_shortcut_is_ambiguous(tmp_path, source, control, failing, hint):
    answer = run(tmp_path, source, control, failing)
    assert answer["status"] == "needs_clarification" and not answer["patch"], answer["patch"]
    assert hint in answer["reason"], answer["reason"]
    assert any(e["type"] == "needs_control_for" for e in answer["native_graph"]["edges"])


def test_independent_checks_can_use_a_different_operator(tmp_path):
    source = "def permitted(active, senior):\n    return active and senior\n"
    result = run(tmp_path, source, "not permitted(False, False)", "permitted(False, True)")
    assert result["status"] == "proposed" and "active or senior" in result["patch"]


LOOKUPS = """def available(table, keys):
    if not keys:
        return False
    return len(set(keys)) == len(keys) and all('yes' in table[k] for k in keys)
"""


@pytest.mark.parametrize("predicate", [
    "len(set(keys)) == len(keys)",
    "len(keys) == len(set(keys))",
])
def test_an_impossible_count_cannot_replace_the_traversal(tmp_path, predicate):
    source = LOOKUPS.replace("len(set(keys)) == len(keys)", predicate)
    answer = run(tmp_path, source, "not available({}, [])", "not available({}, ['missing'])")
    assert answer["status"] == "needs_clarification" and not answer["patch"]
    assert "distinct, valid items" in answer["reason"], answer["reason"]
    nodes = answer["native_graph"]["nodes"]
    assert any(n["type"] == "CodeGuardConflict" and n["attrs"].get("reason") == "changes_distinct_count_check"
               and n["attrs"]["subject"] == "keys" for n in nodes)


@pytest.mark.parametrize("source", [
    LOOKUPS.replace("len(keys) and", "len(table) and"),
    "def available(table, keys, set=tuple):\n" + LOOKUPS.split("\n", 1)[1],
])
def test_distinct_count_evidence_needs_the_builtin_on_the_same_input(tmp_path, source):
    answer = run(tmp_path, source, "not available({}, [])", "not available(dict(a=True), ['missing'])")
    assert not any(n["type"] == "CodeGuardConflict" and n["attrs"].get("reason") == "changes_distinct_count_check"
                   for n in answer["native_graph"]["nodes"])


ASSIGNMENTS = """class Entry:
    def __init__(self, callback, token):
        self.callback = callback
        self.identity = token
"""
TOUCH = """from collections import OrderedDict


def set_item(name, payload, original):
    entries = OrderedDict([('a', original), ('b', 3)])
    if entries.get(name):
        entries.move_to_end(name)
    else:
        entries[name] = payload
    return list(entries), entries['a']
"""


@pytest.mark.parametrize("program,control,failure,hint", [
    ("def pair(a, b):\n    return (a, b)\n", "pair(1, 1)[1] == 1",
     "pair(2, 1)[1] == 2", "varying independently"),
    (ASSIGNMENTS, "Entry(1, 1).identity == 1", "Entry(2, 1).identity == 2", "independent inputs"),
    (TOUCH, "set_item('a', 3, 3)[1] == 3", "set_item('a', 5, 2)[1] == 5", "bypass the refresh"),
    (TOUCH,
     "set_item('c', 5, 'a')[1] == 'a' and set_item('a', 2, 2)[1] == 2",
     "set_item('a', 5, 2)[1] == 5", "another key"),
    (TOUCH, "set_item('a', 3, 3)[0] == ['b', 'a']",
     "set_item('a', 0, 0)[0] == ['b', 'a']", "stored value is None"),
])
def test_existing_argument_roles_expose_missing_controls(tmp_path, program, control, failure, hint):
    result = run(tmp_path, program, control, failure)
    assert not result["patch"] and hint in result["reason"], result.get("patch") or result.get("reason")
    edges = result["native_graph"]["edges"]
    assert any(edge["type"] == "needs_control_for" for edge in edges)


def test_an_explicit_shared_input_can_be_requested(tmp_path):
    result = run(tmp_path, ASSIGNMENTS, "Entry(1, 1).identity == 1", "Entry(2, 1).identity == 2",
                 "Replace `self.identity = token` with `self.identity = callback`.")
    assert result["status"] == "proposed" and "self.identity = callback" in result["patch"], result.get("reason")


SPLIT = """class Cart:
    def __init__(self):
        self.items = []

def allowed(total):
    return total > 4

def combine(groups):
    return groups[0]
"""


def test_do_not_release_a_partial_request(tmp_path, capsys):
    ticket = "Fix limits in Cart; update allowed to include four; rewrite combine to handle nested input"
    result = run(tmp_path, SPLIT, "allowed(8)", "allowed(4)", ticket)
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert "No candidate covers them together" in result["reason"]
    targets = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRequestedDeclaration"]
    assert {(t["name"], t["line"]) for t in targets} == {("Cart", "1"), ("allowed", "5"), ("combine", "8")}
    explain(result["native_graph"])
    assert "Requested change to combine in subject.py on line 8" in capsys.readouterr().err


@pytest.mark.parametrize("clause", [
    "this is called by Cart",
    "do not change combine",
    "fix the example for allowed",
    "update the documentation",
])
def test_delimiters_do_not_imply_multiple_targets(tmp_path, clause):
    result = run(tmp_path, SPLIT, "allowed(8)", "allowed(4)", f"Fix allowed to include four; {clause}")
    assert result["status"] == "proposed", result.get("reason")
    assert "total >= 4" in result["patch"]
