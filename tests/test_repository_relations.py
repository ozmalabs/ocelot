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


INDEXED = """from itertools import pairwise


def route(links, stops):
    if len(stops) == 0:
        return False
    if len(stops) == 1:
        return stops[0] in links
    return len(set(stops)) == len(stops) and all(b in links[a] for a, b in pairwise(stops))
"""
ROUTES = """from demo.menu import route


def test_routes():
    table = {1: [1, 2, 3], 2: [], 3: [2]}
    assert not route(table, [])
    assert route(table, [1])
    assert not route(table, [4])
    assert route(table, [1, 2])
    assert route(table, [1, 3, 2])
    assert not route(table, [1, 1])
    assert not route(table, [2, 1])


def test_missing():
    assert not route({2: []}, [1, 2])
    assert not route({1: [2]}, [1, 2])
"""
KEYS = "Reject a missing stop in route."


@pytest.mark.parametrize("iterate", ["pairwise(stops)", "zip(stops, stops[1:])"])
def test_infer_missing_key_membership_for_a_chain(tmp_path, iterate):
    answer = repair(tmp_path, INDEXED.replace("pairwise(stops)", iterate), ROUTES, KEYS)
    expected = INDEXED.split("    return len(set(")[0] + f"""    return (
        len(set(stops)) == len(stops)
        and all(a in links for a in stops)
        and all(b in links[a] for a, b in {iterate})
    )
"""
    changed(answer, expected)
    assert "and all(b in links[a] for a, b in " + iterate + ")" in answer["patch"]
    assert {n["role"] for n in attrs(answer, "CodeFlowEvidence")} >= {
        "singleton check", "membership", "indexed access", "distinct inputs"}
    assert answer["trials"] == 2


def test_lift_membership_to_direct_lookups_without_requiring_pairs(tmp_path):
    source = INDEXED.split("    return len(set(")[0] + "    return all(links[stop] for stop in stops)\n"
    tests = """from demo.menu import route


def test_missing():
    assert not route({'east': True}, ['west', 'east'])


def test_available():
    assert route({'east': True, 'west': True}, ['east', 'west'])
    assert not route({'east': False, 'west': True}, ['east', 'west'])
"""
    expected = source.split("    return all(")[0] + """    return (
        all(stop in links for stop in stops)
        and all(links[stop] for stop in stops)
    )
"""
    changed(repair(tmp_path, source, tests, KEYS), expected)


@pytest.mark.parametrize("old,new", [
    ("pairwise(stops)", "zip(stops, stops[1:3])"),
    ("return stops[0] in links", "return True"),
    ("return stops[0] in links", "return stops[-1] in links"),
    ("if len(stops) == 1:", "if len(stops) <= 1:"),
    ("for a, b", "for b, a"),
    ("if len(stops) == 0:", "links = dict(links)\n    if len(stops) == 0:"),
    ("len(set(stops))", "len(set(links))"),
    ("from itertools import pairwise", "from itertools import pairwise as pairs\npairwise = pairs"),
    ("def route(links, stops):", "def route(links, stops, all=all):"),
])
def test_decline_inconsistent_membership_proof(tmp_path, old, new):
    answer = repair(tmp_path, INDEXED.replace(old, new), ROUTES, KEYS)
    assert not any(n["operation"] == "check_indexed_inputs" for n in attrs(answer, "CodeRepairCandidate"))


def test_do_not_turn_an_explicit_request_to_raise_into_a_false_result(tmp_path):
    answer = repair(tmp_path, INDEXED, ROUTES, "Raise for an unknown stop in route.")
    assert not any(n["operation"] == "check_indexed_inputs" for n in attrs(answer, "CodeRepairCandidate"))


PAIR_COST = """def transit(city):
    size = len(city.stops())
    names = {position: name for position, name in enumerate(city.stops())}
    slots = {names[k]: k for k in range(size)}
    return {
        origin: {
            dest: city.fare(origin, dest).get("adult", None)
            for dest in [slots[v] for v in city.next_to(names[origin])]
        }
        for origin in range(size)
    }
"""

COST_CHECKS = """from demo.menu import transit


class Line:
    def __init__(self, names):
        self.names = names

    def stops(self):
        return self.names

    def next_to(self, origin):
        return [n for n in self.names if n != origin]

    def fare(self, origin, dest):
        if origin in self.names and dest in self.names:
            return {'adult': (origin, dest)}


def test_numbered():
    assert transit(Line([0, 1])) == {0: {1: (0, 1)}, 1: {0: (1, 0)}}


def test_letters():
    assert transit(Line(['K', 'B'])) == {0: {1: ('K', 'B')}, 1: {0: ('B', 'K')}}
"""


def test_translate_both_parameters_of_a_peer_query(tmp_path):
    answer = repair(tmp_path, PAIR_COST, COST_CHECKS, "Pass names to fare in transit")
    changed(answer, PAIR_COST.replace("fare(origin, dest)", "fare(names[origin], names[dest])"))
    assert {fact["role"] for fact in attrs(answer, "CodeFlowEvidence")} >= {
        "domain size", "index to label", "label to index", "translated peer call", "position range"}
    assert len(attrs(answer, "CodeRepairUse")) >= 2


@pytest.mark.parametrize("old,new", [
    ("city.fare(origin, dest)", "city.fare(dest, origin)"),
    ("enumerate(city.stops())", "enumerate(list(city.stops()))"),
    ("names[k]: k", "names[k]: 0"),
    ("position: name", "name: position"),
    ("range(size)", "range(size + 0)"),
    ("return {", "names.update({})\n    return {"),
    ("slots = ", "names[0] = names[0]\n    slots = "),
    ("origin: {", "origin + 0: {"),
    ("transit(city)", "transit(city, range=range)"),
])
def test_require_a_corresponding_pair_of_mappings(tmp_path, old, new):
    answer = repair(tmp_path, PAIR_COST.replace(old, new), COST_CHECKS, "Pass names to fare in transit")
    assert not any(n["operation"] == "translate_index_arguments" for n in attrs(answer, "CodeRepairCandidate"))


def test_postprocessing_does_not_prevent_translation(tmp_path):
    source = PAIR_COST.replace("    return {", "    totals = {") + "    temp = [0]\n    del temp[0]\n    return totals\n"
    answer = repair(tmp_path, source, COST_CHECKS, "Provide labels to fare in transit.")
    changed(answer, source.replace("fare(origin, dest)", "fare(names[origin], names[dest])"))
    evidence, = [n for n in attrs(answer, "CodeRepairInvariant") if n["rule"] == "translate_index_arguments"]
    selection = source.encode()[int(evidence["anchor_byte"]):int(evidence["anchor_end_byte"])]
    assert selection == b"city.fare(origin, dest)"


def test_negated_request_is_not_permission_to_translate_keys(tmp_path):
    answer = repair(tmp_path, PAIR_COST, COST_CHECKS, "Avoid using labels in fare.")
    assert not any(n["operation"] == "translate_index_arguments" for n in attrs(answer, "CodeRepairCandidate"))


PAIR_ROWS = """from itertools import zip_longest


def badges(people, titles):
    pairs = zip_longest(people, titles, fillvalue='guest')
    return ((person.upper(), title) for person, title in pairs)
"""
PAIRED = """from demo.menu import badges


def test_long():
    assert list(badges(['amy'], ['buyer', 'worker'])) == [('AMY', 'buyer')]


def test_short():
    assert list(badges(['amy', 'ben'], ['buyer'])) == [('AMY', 'buyer'), ('BEN', 'guest')]
"""
LIMITED = PAIR_ROWS.replace(
    "    pairs = zip_longest(people, titles, fillvalue='guest')",
    "    _people = people\n    _titles_iter = iter(titles)\n"
    "    pairs = ((person, next(_titles_iter, 'guest')) for person in _people)",
)
LIMIT = "Prevent extra badges when titles outnumber people."


@pytest.mark.parametrize("prefix", ["", "import operator\n"])
def test_truncate_only_the_longer_stream(tmp_path, prefix, capsys):
    from scripts.ocelot_code import explain

    answer = repair(tmp_path, prefix + PAIR_ROWS, PAIRED, LIMIT)
    # Remove the exclusive import without dropping the other imports.
    expected = prefix + LIMITED.split("\n", 1)[1]
    changed(answer, expected)
    removed, = attrs(answer, "CodeRemovedImport")
    assert int(removed["start_byte"]) == len(prefix)
    explain(answer["native_graph"])
    assert "Remove the unused import" in capsys.readouterr().err
    extra = tmp_path / "test_consumer.py"
    extra.write_text("""from demo.menu import badges


def test_iterator():
    events = []
    def titles():
        events.append('first')
        yield 'buyer'
        raise RuntimeError('one entry too many')
    assert list(badges([], titles())) == []
    pairs = badges(iter(['ann']), titles())
    assert events == []
    assert list(pairs) == [('ANN', 'buyer')]
    assert events == ['first']
    assert list(badges((x for x in ['p', 'q']), iter([None]))) == [('P', None), ('Q', 'guest')]
""")
    with pytest_checks({"demo/menu.py": expected}, [extra]) as checks:
        result = checks.measure()
    assert len(result["passed"]) == 1 and not result["failed"]


@pytest.mark.parametrize("additional", [
    "\n\ndef align(a, b): return zip_longest(a, b)\n",
    "\n__all__ = ['badges', 'zip_longest']\n",
    "\n\n# Keep the import for zip_longest.\n",
])
def test_retain_shared_or_exported_imports(tmp_path, additional):
    answer = repair(tmp_path, PAIR_ROWS + additional, PAIRED, LIMIT)
    changed(answer, LIMITED + additional)
    assert not attrs(answer, "CodeRemovedImport")


@pytest.mark.parametrize("before,after,ticket", [
    ("fillvalue='guest'", "fillvalue=str(2)", LIMIT),
    ("person.upper(), title", "person.upper(), 'x'", LIMIT),
    ("def badges(people, titles)", "def badges(people, titles, next=next)", LIMIT),
    ("    pairs =", "    _titles_iter = None\n    pairs =", LIMIT),
    ("    pairs =", "    pairs =", "Prevent extra badges when people outnumber titles."),
    ("    pairs =", "    pairs =", "Do not " + LIMIT),
])
def test_require_an_unambiguous_primary_stream(tmp_path, before, after, ticket):
    answer = repair(tmp_path, PAIR_ROWS.replace(before, after), PAIRED, ticket)
    assert not any(n["operation"] == "bound_parallel_items" for n in attrs(answer, "CodeRepairCandidate"))


def test_retain_a_name_used_by_an_importing_module(tmp_path):
    extra = {"demo/other.py": "from .menu import zip_longest\n"}
    answer = repair(tmp_path, PAIR_ROWS, PAIRED, LIMIT, extra=extra)
    changed(answer, LIMITED)
    assert not attrs(answer, "CodeRemovedImport")


PREFIX = """def route(text, lookup):
    tag = text.split(':')[0].lower()
    if tag == 'pack' and text.startswith('pack:/'):
        result = lookup(text.replace('pack:/', 'pack:local/', 1))
    else:
        result = lookup(text)
    return result
"""
PREFIX_CHECKS = """from demo.menu import route


def test_mixed():
    assert route('pAcK:/Big/pack:/Other', str) == 'pack:local/Big/pack:/Other'


def test_other():
    assert route('pack:/P', str) == 'pack:local/P'
    assert route('tool:/pack:/P', str) == 'tool:/pack:/P'
    assert route('PACK:Host/', str) == 'PACK:Host/'
"""
NORMALIZED = PREFIX.replace("text.startswith", "text.lower().startswith").replace(
    "text.replace('pack:/', 'pack:local/', 1)", "'pack:local/' + text[6:]",
)
ALLOW_PACK = "Allow mixed-case pack prefixes."


@pytest.mark.parametrize("before,after", [
    ("tag = text.split", "tag = text.split"),
    ("tag = text.split", "tag = None\n    if ':' in text:\n        tag = text.split"),
])
def test_normalize_a_checked_prefix_without_changing_the_suffix(tmp_path, before, after):
    answer = repair(tmp_path, PREFIX.replace(before, after), PREFIX_CHECKS, ALLOW_PACK)
    changed(answer, NORMALIZED.replace(before, after))
    proof, = [r for r in attrs(answer, "CodeRepairInvariant") if r["rule"] == "expand_normalized_prefix"]
    assert proof["value"] == "pack"


@pytest.mark.parametrize("old,new,ticket", [
    ("[0].lower()", "[0]", ALLOW_PACK),
    ("text.split(':')", "text.split('/')", ALLOW_PACK),
    ("    if tag", "    text = str(text)\n    if tag", ALLOW_PACK),
    ("'pack:/', 'pack:local/'", "'pack:', 'pack:local'", ALLOW_PACK),
    ("'pack:local/', 1", "'pack:local/', 2", ALLOW_PACK),
    ("lookup(text)\n", "lookup(text.strip())\n", ALLOW_PACK),
    ("pack", "pack", "Allow uppercase tool prefixes."),
    ("pack", "pack", "Do not allow mixed-case pack prefixes."),
])
def test_require_prefix_and_consumer_agreement(tmp_path, old, new, ticket):
    answer = repair(tmp_path, PREFIX.replace(old, new), PREFIX_CHECKS, ticket)
    assert not any(n["operation"] == "expand_normalized_prefix" for n in attrs(answer, "CodeRepairCandidate"))
