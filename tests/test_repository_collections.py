"""Preserve keys, values and behavior across related methods."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks

pytestmark = pytest.mark.skipif(
    not coding._ENGINE.is_file() or not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
    reason="requires native editor, bubblewrap and system Python",
)


def repair(tmp_path, text, suite, request, budget=8):
    filename = tmp_path / "test_store.py"
    filename.write_text(suite)
    with pytest_checks({"support.py": text}, [filename]) as checks:
        return coding.repair(request, {"support.py": text}, checks=checks, budget=budget)


def candidates(result):
    return [n["attrs"]["operation"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRepairCandidate"]


def checked(result):
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    change, = result["revisions"]
    return change["updated"]


WRITE = """from collections import OrderedDict


class Recent:
    def __init__(self):
        self.tabs = OrderedDict()

    def __contains__(self, ref):
        return ref in self.tabs

    def __setitem__(self, identifier, caption):
        self.record(identifier, caption)

    def record(self, code, name):
        if self.tabs.get(code):
            self.tabs.move_to_end(code)
        else:
            self.tabs[code] = name
"""
UPDATE = "Update an existing entry and refresh it."
MOVED = WRITE.replace("if self.tabs.get(code):", "if self.tabs.get(code):\n            self.tabs[code] = name")
CORRECT = MOVED.replace("if self.tabs.get(code):", "if code in self.tabs:")
BASIC = """from support import Recent


def test_existing():
    book = Recent()
    book[3] = {initial}
    book[4] = 'bye'
    book[3] = 'new'
    assert list(book.tabs.items()) == [(4, 'bye'), (3, 'new')]


def test_first():
    book = Recent()
    book[4] = 'bye'
    assert list(book.tabs.items()) == [(4, 'bye')]
"""
EXERCISE = """from itertools import product
from support import Recent


class NoTruth:
    def __bool__(self):
        raise AssertionError('testing a stored value for truth')


def test_all_orders():
    marker = NoTruth()
    for keys in product(('next', 'prev', 'other'), repeat=4):
        for item in (0, None, False, [], {}, marker, 'next'):
            book = Recent()
            expected = []
            for i, key in enumerate(keys):
                name = item if i % 2 == 0 else 'prev'
                book[key] = name
                expected = [(k, v) for k, v in expected if k != key] + [(key, name)]
                assert list(book.tabs.items()) == expected
"""
FALSY = "Correctly handle false values in recorded tabs."


@pytest.mark.parametrize("source,initial,ticket", [(WRITE, "'old'", UPDATE), (MOVED, "False", FALSY)])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_update_key_and_order_by_consistent_argument_roles(tmp_path, source, initial, ticket, newline):
    result = repair(tmp_path, source.replace("\n", newline), BASIC.format(initial=initial), ticket)
    updated = checked(result)
    assert updated == CORRECT.replace("\n", newline)
    extra = tmp_path / "test_extra.py"
    extra.write_text(EXERCISE)
    with pytest_checks({"support.py": updated}, [extra]) as checks:
        assert checks.measure()["passed"] == ["test_extra.py::test_all_orders"]


@pytest.mark.parametrize("old,new,ticket", [
    ("ref in self.tabs", "ref not in self.tabs", UPDATE),
    ("record(identifier, caption)", "record(caption, identifier)", UPDATE),
    ("self.tabs[code] = name", "self.tabs[name] = code", UPDATE),
    ("OrderedDict()", "OrderedDict([])", UPDATE),
    ("move_to_end(code)", "move_to_end(name)", UPDATE),
    ("code", "code", "Do not update an existing entry"),
    ("code", "code", "Change how new tabs are added"),
])
def test_require_the_same_key_for_membership_write_and_update(tmp_path, old, new, ticket):
    result = repair(tmp_path, WRITE.replace(old, new), BASIC.format(initial="'old'"), ticket, budget=3)
    assert not {"update_existing_entry", "test_stored_key"}.intersection(candidates(result))
