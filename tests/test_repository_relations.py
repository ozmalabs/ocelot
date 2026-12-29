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
