"""Generate a read-only dispatcher for print stations from a different schema."""
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")

SOURCE = '''import re


def capacity(*, places=2):
    if type(places) is not int or not 1 <= places <= 2:
        raise ValueError("capacity")
    return places


def verify(station_pin):
    if not re.fullmatch('[0-9a-f]{8}', station_pin):
        raise ValueError("revision")
    return station_pin


class Edition:
    pass
'''
FILE = "press/orders.py"
SOURCES = {FILE: SOURCE}
TICKET = "Rank dependency-ready orders across stations"
DETAIL = ("Rank by urgency rush routine default routine then station edition code "
          "for medium print phase waiting when stocked unless cancelled")
COMMAND = ("Schedule available and dispatch before Edition on stations needs signed places tickets using `"
           + DETAIL + "`")
CHECKS = """import pytest
from press.orders import capacity, verify


def test_limits():
    assert capacity() == 2
    assert verify('00000000') == '00000000'


def test_available():
    from press.orders import available

    stations = {'blue': 'a' * 8, 'red': 'b' * 8, 'green': 'c' * 8}
    needs = {'blue': (), 'red': ('blue',), 'green': ()}
    signed = {}
    assert available(stations, needs, signed) == ('blue', 'green')
    assert available(stations, needs, signed, places=1) == ('blue',)
    with pytest.raises(ValueError):
        available(stations, needs, signed, places=True)


def test_selection():
    from press.orders import dispatch

    stations = {'a': '1' * 8, 'b': '2' * 8, 'c': '3' * 8}
    needs = dict.fromkeys(stations, ())
    tickets = [dict(station=name, edition='first', code='b', medium='print', phase='waiting',
                    stocked=True, cancelled=False, urgency='routine') for name in stations]
    tickets[-1]['urgency'] = 'rush'
    tickets.append(dict(tickets[-1], code='a'))
    options = dict(stations=stations, needs=needs, places=2)
    before = dispatch(tickets, signed={}, **options)
    assert [row['station'] for row in before] == ['c', 'a']
    assert [row['code'] for row in before] == ['a', 'b']
"""
MORE = """import pytest
from press.orders import available, dispatch


def test_bad_graph_even_if_verified():
    stations = {'a': 'a' * 8, 'b': 'b' * 8, 'c': 'c' * 8}
    needs = {'a': (), 'b': ('c',), 'c': ('b',)}
    with pytest.raises(ValueError):
        available(stations, needs, dict(stations))
    with pytest.raises(ValueError):
        available(stations, dict(needs, b=('a',)), {'b': stations['b']})
    with pytest.raises(ValueError):
        available(stations, dict(needs, b=([],)), {})


def test_eligible():
    row = dict(station='a', edition='first', code='z', medium='print',
               phase='waiting', stocked=True, cancelled=False, urgency=None)
    tickets = [dict(row, code='a', cancelled=True), dict(row, code='b', stocked=1),
               dict(row, code='c', phase='active'), dict(row, code='d', medium='mail'),
               dict(row, code='e', urgency='unknown'), row]
    result = dispatch(tickets, stations={'a': 'a' * 8}, needs={'a': ()}, signed={})
    assert result == (row,)
    result[0]['code'] = 'other'
    assert row['code'] == 'z'
"""


def attrs(answer, kind):
    return [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == kind]


def test_scheduler_uses_local_capacity_and_pin_conventions(tmp_path):
    direct = coding.propose(COMMAND, SOURCES)
    assert direct["status"] == "proposed", direct.get("reason")
    revision, = direct["revisions"]
    files = {FILE: revision["updated"]}
    assert coding.propose(COMMAND, files)["status"] == "already_satisfied"
    assert coding.discover(TICKET, {**SOURCES, "demo.py": "class Other: pass\n"},
                           instructions=COMMAND)["patch"] == direct["patch"]
    assert len(attrs(direct, "CodeSchedulingStep")) == 20
    for proof in attrs(direct, "CodeSchedulingPolicy"):
        assert proof["capacity"] == "2" and proof["width"] == "8"
    tests, more = tmp_path / "test_orders.py", tmp_path / "test_other.py"
    tests.write_text(CHECKS)
    more.write_text(MORE)
    with pytest_checks(files, [tests, more]) as suite:
        result = suite.measure()
    assert len(result["passed"]) == 5 and not result["failed"], result


def repair(tmp_path, detail=DETAIL, tests=CHECKS, files=SOURCES, ticket=TICKET):
    file = tmp_path / "test_orders.py"
    file.write_text(tests)
    with pytest_checks(files, [file], records=True) as checks:
        return coding.repair(ticket + ("\n" + detail if detail else ""), files, checks=checks, budget=2)


def test_imports_drive_a_question_then_a_checked_program(tmp_path, capsys):
    ask = repair(tmp_path, "")
    assert ask["status"] == "needs_clarification" and ask["trials"] == 0
    assert "available and dispatch" in ask["reason"], ask.get("reason")
    assert attrs(ask, "CodeSchedulingQuestion")
    answer = repair(tmp_path)
    assert answer["status"] == "proposed", answer.get("reason")
    assert answer["patch"] == coding.propose(COMMAND, SOURCES)["patch"]
    assert answer["public_checks"] == "improved_twice" and answer["trials"] == 2
    site, = attrs(answer, "CodeMissingImportSite")
    assert site["failing_checks"] == "2" and site["failure_frames"] == "0"
    assert {n["name"] for n in attrs(answer, "CodeSelectorImport")} == {"available", "dispatch"}
    assert not attrs(answer, "CodeRepairSite")
    edges = [e["type"] for e in answer["native_graph"]["edges"]]
    assert edges.count("reported_by") == 2
    assert edges.count("orders_selection") == edges.count("checked_against") == 2
    explain(answer["native_graph"])
    text = capsys.readouterr().err
    assert "2 failed imports" in text and "Rank by urgency" in text


def withheld(answer):
    assert answer["status"] == "needs_clarification", answer.get("reason")
    assert not answer["patch"] and not answer["revisions"]


@pytest.mark.parametrize("old,new", [
    ("available", "dispatch"),
    ("on stations", "on places"),
    ("signed", "chosen"),
    ("signed", "all"),
    ("before Edition", "before Other"),
    ("rush routine", "rush"),
    ("rush routine", "rush rush"),
    ("default routine", "default other"),
    ("default routine", "default routine now"),
    ("print phase", "print medium"),
    ("when stocked", "when edition"),
    ("unless cancelled", "unless __dict__"),
    ("unless cancelled", "unless enabled()"),
    ("unless cancelled", "unless cancelled then run"),
])
def test_conflicting_names_and_incomplete_policies(old, new):
    withheld(coding.propose(COMMAND.replace(old, new), SOURCES))


@pytest.mark.parametrize("edit", [
    "from tally import *",
    "from tally import total as len",
    "list = tuple",
    "re = elsewhere",
    "re.fullmatch = other",
    "del re.fullmatch",
    "def _eligible_available(): pass",
    "def available(): pass",
    "def dispatch(): pass",
    "def other(station_tip): return re.fullmatch('[0-9a-f]{6}', station_tip)",
    "__all__ = ['capacity']",
    "class Edition: pass",
    "def extra(places=7):\n    if type(places) is not int or not 1 <= places <= 7:\n        raise ValueError()",
])
def test_ambiguous_bindings(edit):
    withheld(coding.propose(COMMAND, {FILE: SOURCE.replace("class Edition", edit + "\n\nclass Edition")}))


@pytest.mark.parametrize("old,new", [
    ("import re", "import re as regex"),
    ("re.fullmatch", "re.match"),
    ("{8}", "{07}"),
    ("{8}", "+"),
    ("station_pin", "other"),
    ("places=2", "places=4"),
    ("places <= 2", "places < 3"),
    ("raise ValueError(\"capacity\")", "return 2"),
    ("class Edition", "@decorate\nclass Edition"),
    ("class Edition", "# attached\nclass Edition"),
])
def test_unsupported_local_conventions(old, new):
    source = SOURCE.replace(old, new)
    assert source != SOURCE
    withheld(coding.propose(COMMAND, {FILE: source}))


@pytest.mark.parametrize("ticket,detail", [
    ("Do not " + TICKET, DETAIL),
    ("Schedule updates", DETAIL),
    ("Launch dependency-ready orders", DETAIL),
    (TICKET, DETAIL + "\nAlso run them"),
    (TICKET, DETAIL.replace("station edition", "edition station")),
    (TICKET, DETAIL.replace("medium print", "medium digital")),
    (TICKET, DETAIL.replace("phase waiting", "phase done")),
    (TICKET, DETAIL.replace("when stocked unless cancelled", "when cancelled unless stocked")),
    (TICKET, DETAIL.replace("urgency", "unknown")),
    (TICKET, DETAIL.replace("rush routine default routine", "high low default low")),
])
def test_subject_and_schema_are_required_before_any_trial(tmp_path, ticket, detail):
    answer = repair(tmp_path, ticket=ticket, detail=detail)
    withheld(answer)
    assert answer["trials"] == 0


@pytest.mark.parametrize("old,new", [
    ("    from press.orders import dispatch", "    from press.orders import dispatch as pick"),
    ("    before = dispatch", "    dispatch = other\n    before = dispatch"),
    ("    before = dispatch", "    return\n    before = dispatch"),
    ("    tickets = [", "    dict = other\n    tickets = ["),
    ("    options = dict", "    options = dict(other=True)\n    options = dict"),
    ("code='b',", "edition_code='b',"),
    ("stocked=True", "stocked=False"),
    ("for name in stations", "for name in needs"),
    ("options = dict(stations=stations", "options = dict(stations=needs"),
    ("dispatch(tickets, signed={}, **options)", "pick(tickets, signed={}, **options)"),
])
def test_missing_or_ambiguous_import_evidence(tmp_path, old, new):
    checks = CHECKS.replace(old, new)
    assert checks != CHECKS
    answer = repair(tmp_path, tests=checks)
    withheld(answer)
    assert answer["trials"] == 0


def test_missing_second_selector(tmp_path):
    answer = repair(tmp_path, tests=CHECKS.split("def test_selection")[0])
    withheld(answer)
    assert answer["trials"] == 0


def test_preserve_crlf_and_refuse_partial_replay():
    original = SOURCE.replace("\n", "\r\n")
    answer = coding.propose(COMMAND, {FILE: original})
    revision, = answer["revisions"]
    updated = revision["updated"]
    assert "\n" not in updated.replace("\r\n", "")
    assert coding.propose(COMMAND, {FILE: updated})["status"] == "already_satisfied"
    for old, new in [
        ("if key in chosen:", "if False:"),
        ("visited != len", "visited > len"),
        ("dict(row)", "row"),
        ("places=2):\r\n    if type", "places=3):\r\n    if type"),
        ("def available(", "def missing("),
    ]:
        assert old in updated
        withheld(coding.propose(COMMAND, {FILE: updated.replace(old, new)}))
    withheld(coding.propose(COMMAND.replace("then station edition code", "then station code edition"),
                            {FILE: updated}))


DATE = "earliest print_by missing last then "
REJECT = " reject invalid and duplicate rows"
ORIGINAL = " return originals as list"
PREFER = DETAIL.replace("then ", "then " + DATE)


@pytest.mark.parametrize("bad", [
    "earliest stocked missing last then ",
    "earliest station missing last then ",
    "earliest _hidden missing last then ",
    "earliest print_by() missing last then ",
    "latest print_by missing last then ",
    "earliest print_by missing first then ",
])
def test_unsupported_date_field(bad):
    withheld(coding.propose(COMMAND.replace(DETAIL, PREFER.replace(DATE, bad)), SOURCES))


@pytest.mark.parametrize("date", [True, False])
@pytest.mark.parametrize("strict", [True, False])
@pytest.mark.parametrize("original", [True, False])
def test_policy_choices_are_independent(tmp_path, date, strict, original):
    detail = (PREFER if date else DETAIL) + (REJECT if strict else "") + (ORIGINAL if original else "")
    plan = COMMAND.replace(DETAIL, detail)
    answer = coding.propose(plan, SOURCES)
    revision, = answer["revisions"]
    files = {FILE: revision["updated"]}
    assert coding.propose(plan, files)["status"] == "already_satisfied"
    for use_date, reject, refs in ((not date, strict, original), (date, not strict, original), (date, strict, not original)):
        revised = (PREFER if use_date else DETAIL) + (REJECT if reject else "") + (ORIGINAL if refs else "")
        withheld(coding.propose(COMMAND.replace(DETAIL, revised), files))
    source = f"DATE={date}\nSTRICT={strict}\nORIGINAL={original}\n" + """import pytest
from press.orders import dispatch


def row(name, **changes):
    return dict(dict(station=name, edition='first', code='a', medium='print',
                     phase='waiting', stocked=True, cancelled=False, urgency='routine'), **changes)


def run(*tickets):
    stations = {key: key * 8 for key in 'abc'}
    return dispatch(tickets, stations=stations, needs=dict.fromkeys(stations, ()), signed={})


def test_ordering():
    a = row('a')
    b = row('b', print_by='2024-02-29')
    c = row('c', urgency='rush')
    chosen = run(a, b, c)
    assert (type(chosen) is list) == ORIGINAL
    assert chosen[0] == c and (chosen[0] is c) == ORIGINAL
    assert chosen[1] == (b if DATE else a)
    if DATE:
        early = row('c', print_by='2024-02-28')
        assert list(run(a, b, early)) == [early, b]


def test_validation():
    a = row('a')
    for v in [{}, None, dict(a, cancelled=True), row('other'), row('b', edition=' '),
              row('c', urgency='unknown', cancelled=True)]:
        if STRICT:
            with pytest.raises(ValueError):
                run(a, v)
        else:
            assert list(run(a, v)) == [a]
    for value in ['2023-02-29', '2024-W13-1', '20240229', '2099-12-32', {}, False]:
        invalid = row('b', print_by=value)
        if DATE and STRICT:
            with pytest.raises(ValueError):
                run(a, invalid)
        else:
            assert list(run(a, invalid)) == ([a] if DATE else [a, invalid])
"""
    test = tmp_path / "test_print.py"
    test.write_text(source)
    with pytest_checks(files, [test]) as checks:
        result = checks.measure()
    assert len(result["passed"]) == 2 and not result["failed"], result


def test_policy_options_survive_import_recovery(tmp_path):
    detail = PREFER + REJECT + ORIGINAL
    answer = repair(tmp_path, detail)
    assert answer["status"] == "proposed", answer.get("reason")
    assert answer["patch"] == coding.propose(COMMAND.replace(DETAIL, detail), SOURCES)["patch"]
    for proof in attrs(answer, "CodeSchedulingPolicy"):
        assert proof["date_field"] == "print_by"
        assert "Reject invalid" in proof["handling"] and "original rows" in proof["handling"]
