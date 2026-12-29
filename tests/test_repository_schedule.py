"""Generate a read-only dispatcher for print stations from a different schema."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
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
