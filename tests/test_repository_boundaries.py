"""Repairs which need more than a single traced Python statement."""

from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = [
    pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding"),
    pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                       reason="requires bubblewrap and system python3"),
]

STAMPS = """import re
ITEM_TAG_RE = re.compile(r'^[A-Z]+$')
LOT_TAG_RE = re.compile(r'^q[0-9]+$')
ANY_RE = re.compile(r'^[a-z]')

def label(s):
    return ITEM_TAG_RE.match(s)

def batch(name):
    return LOT_TAG_RE.match(name)

def first(s):
    return ANY_RE.match(s)
"""
PRINT = """PAGE_LABELS = (
    '猫犬',
    '丘山  ',
    '池水',
)
COUNTRY_NAMES = ('AU', 'HK  ', 'US')

def at_width(columns):
    if columns >= max(map(len, PAGE_LABELS)):
        return PAGE_LABELS
    return ()
"""
TAGS = r"""from stamps import batch, first

def test_unknown():
    assert not batch('q833\n')

def test_inside():
    assert batch('q11')
    assert first('network')
"""
ROWS = """from sheets import PAGE_LABELS, at_width

def test_page_labels_are_aligned():
    sizes = list(map(len, PAGE_LABELS))
    assert len(set(sizes)) == 1, f'All rows must have equal lengths, got: {sizes}'

def test_short():
    assert at_width(1) == ()
"""


@pytest.mark.parametrize("topic,source,tests,exact,proof", [
    ("stamps: tags must match in full", "stamps", TAGS, STAMPS.replace("TAG_RE.match", "TAG_RE.fullmatch"),
     ("Require full matches for TAG patterns", "ITEM_TAG_RE on line 7, reached by a failing test no",
      "LOT_TAG_RE on line 10, reached by a failing test yes")),
    ("Align the page labels", "sheets", ROWS, PRINT.replace("丘山  ", "丘山"),
     ("reported lengths 2,4,2 for PAGE_LABELS", "Trim row 2 by 2 trailing spaces")),
])
def test_explain_check_and_repeat_without_reading_test_records(tmp_path, capsys, topic, source, tests, exact, proof):
    files = {"src/sheets.py": PRINT, "src/stamps.py": STAMPS}
    target = f"src/{source}.py"
    suite = tmp_path / "test_print.py"
    suite.write_text(tests)
    with pytest_checks(files, [suite], python_root="src") as checks:
        proposal = coding.repair(topic, files, checks=checks, budget=2)
    assert proposal["public_checks"] == "improved_twice" and proposal["trials"] == 2
    revision, = proposal["revisions"]
    assert revision["path"] == target and revision["updated"] == exact
    explain(proposal["native_graph"])
    message = capsys.readouterr().err
    for line in proof:
        assert line in message
    assert "confirmation improved" in message
    with pytest_checks(files | {target: exact}, [suite], python_root="src") as checks:
        second = coding.repair(topic, files | {target: exact}, checks=checks, budget=2)
    assert second["status"] == "needs_clarification" and second["trials"] == 0 and not second["patch"]
    with pytest_checks(files, [suite], python_root="src", records=True) as checks:
        other = coding.repair(topic, files, checks=checks, budget=2)
    assert other["status"] == "needs_clarification" and other["trials"] == 0 and not other["patch"]


def test_call_words_in_a_different_module_round_trip_as_data(tmp_path, capsys):
    files = {"cards.py": """def display(*, heading, detail):
    return heading, detail


def banner():
    return display(
        heading='old headline',
        detail=("another " "message"))
""", "demo.py": "def banner():\n    return 'unchanged'\n"}
    heading = r"""Nico's "café" in C:\menu"""
    detail = "Select a course.  Your choice will be held for fifteen minutes while you order."
    request = (f'Set heading on display in banner to `{heading}`.\n'
               f'Set detail on display in banner to "{detail}".')
    result = coding.discover(request, files)
    assert result["status"] == "proposed"
    revision, = result["revisions"]
    assert revision["path"] == "cards.py" and "detail=(" in revision["updated"]
    assert all(len(line) <= 80 for line in revision["updated"].splitlines())
    explain(result["native_graph"])
    text = capsys.readouterr().err
    assert "banner calls display with heading on line 7  [1 literal segment, replace]" in text
    assert "detail on line 8  [2 literal segments, replace]" in text
    test = tmp_path / "test_cards.py"
    test.write_text("from cards import banner, display\n\n"
                    f"def test_banner():\n    assert banner() == {(heading, detail)!r}\n\n"
                    "def test_custom():\n    assert display(heading='x', detail='y') == ('x', 'y')\n")
    with pytest_checks(files, [test]) as checks:
        before = checks.measure()
        after = checks.measure(revision)
    assert before["failed"] == ["test_cards.py::test_banner"] and len(before["passed"]) == 1
    assert not after["failed"] and len(after["passed"]) == 2
    again = coding.discover(request, files | {"cards.py": revision["updated"]})
    assert again["status"] == "already_satisfied" and not again["patch"]
