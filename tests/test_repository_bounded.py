"""Check a renamed workload and a different ordering of the source read arguments."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from scripts.ocelot_code import explain

ROOT = Path(__file__).resolve().parents[1] / "runners/coding/tests/fixtures"
SHAPES = """
def check(ok, message):
    if not ok:
        raise ValueError(message)


def survey(store, limit, *, precise=False):
    store.scans.append((limit, precise))
    check(limit >= 3, 'inspection cap')
    return True, 3


def fits(raw, spare, reason):
    check(len(raw) <= spare, reason)
"""

SUITE = """from unittest import TestCase
from thumbnails import Thumbnails


class Images:
    def __init__(self):
        self.local = True
        self.scans = []
        self.loaded = []

    def load(self, layer, key, weight, *, check_size=None):
        data = ['a', 'b'] if layer else bytes(weight)
        if check_size:
            check_size(data)
        self.loaded.append(layer)
        return data


class Checks(TestCase):
    def setUp(self):
        self.store = Images()
        self.job = Thumbnails(self.store)

    def test_original(self):
        self.assertEqual(self.job.enroll('one', 7, detailed=True), (2, bytes(7)))
        self.assertEqual(self.store.scans, [(6, False)])

    def test_read_example(self):
        self.assertEqual(self.job.show(2), ['a', 'b'])
        with self.assertRaisesRegex(ValueError, 'too many preview tiles'):
            self.job.show(1)

    def test_exact_then_repeat(self):
        self.assertEqual(self.job.reserve('one', 7, detailed=True, tiles=5, bytes_left=7), (2, bytes(7)))
        self.assertEqual(self.store.scans, [(5, True)])
        with self.assertRaisesRegex(ValueError, 'already enrolled'):
            self.job.reserve('one', 7, detailed=True, tiles=5, bytes_left=7)
        self.assertEqual(self.store.loaded, [1, 0])

    def test_insufficient_for_branch(self):
        with self.assertRaisesRegex(ValueError, 'tile allowance'):
            self.job.reserve('one', 7, detailed=True, tiles=4, bytes_left=7)
        self.assertEqual(self.store.loaded, [])
        self.assertEqual(self.job.sizes, [])

    def test_insufficient_for_leaf(self):
        with self.assertRaisesRegex(ValueError, 'pixel allowance'):
            self.job.reserve('one', 7, tiles=2, bytes_left=6)
        self.assertEqual(self.store.loaded, [1])
        self.assertEqual(self.job.sizes, [])

    def test_keep_inspection_ceiling(self):
        self.job.reserve('one', 0, detailed=True, tiles=500, bytes_left=0)
        self.assertEqual(self.store.scans, [(6, True)])

    def test_cap_before_reads(self):
        with self.assertRaisesRegex(ValueError, 'inspection cap'):
            self.job.reserve('one', 7, detailed=True, tiles=2, bytes_left=70)
        self.assertEqual(self.store.loaded, [])

    def test_bad_limit_and_external_store(self):
        with self.assertRaisesRegex(ValueError, 'bad allowance'):
            self.job.reserve('one', 2, tiles=True, bytes_left=3)
        self.store.local = False
        with self.assertRaisesRegex(ValueError, 'local image required'):
            self.job.reserve('one', 2, tiles=2, bytes_left=3)
        self.assertEqual(self.store.loaded, [])

    def test_diagnostics_reuse_existing_checks_in_order(self):
        self.job.sizes.append("one")
        with self.assertRaisesRegex(ValueError, "bad allowance"):
            self.job.reserve("one", 7, detailed=True, tiles=None, bytes_left=7)
        self.assertEqual(self.store.scans, [])
        with self.assertRaisesRegex(ValueError, "inspection cap"):
            self.job.reserve("one", 7, detailed=True, tiles=1, bytes_left=7)
        with self.assertRaisesRegex(ValueError, "already enrolled"):
            self.job.reserve("one", 7, detailed=True, tiles=5, bytes_left=7)
        self.assertEqual(self.store.loaded, [])

    def test_multiple_leaves_consume_the_same_allowance(self):
        # A second leaf must be charged against the remaining bytes.
        with self.assertRaisesRegex(ValueError, "pixel allowance"):
            self.job.reserve("two+mask", 3, tiles=2, bytes_left=5)
        self.assertEqual(self.store.loaded, [1, 0])
        self.assertEqual(self.job.reserve("two+mask", 3, tiles=2, bytes_left=6), (2, bytes(3)))
"""


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_budget_on_an_unrelated_reader(tmp_path, capsys):
    files = {"src/thumbnails.py": (ROOT / "thumbnails.py").read_text(), "src/shapes.py": SHAPES,
             "src/card.py": "def enroll(name):\n    return name\n"}
    text = (ROOT / "thumbnails.txt").read_text()
    answer = coding.discover("Bound tile loading.", files, instructions=text)
    assert answer["status"] == "proposed", answer["reason"]
    revision, = answer["revisions"]
    assert revision["path"] == "src/thumbnails.py"
    again = coding.discover(text, files | {revision["path"]: revision["updated"]})
    assert again["status"] == "already_satisfied" and not again["patch"]
    suite = tmp_path / "test_gallery.py"
    suite.write_text(SUITE)
    with suite_checks(files, [suite], python_root="src") as checks:
        parent = checks.measure()
        after = checks.measure(revision)
    assert len(parent["passed"]) == 2 and len(parent["failed"]) == 8
    assert len(after["passed"]) == 10 and not after["failed"], after
    explain(answer["native_graph"])
    trace = capsys.readouterr().err
    assert "show.gather" in trace and "self.store.load" in trace
    assert "survey" in trace and "ceiling 6" in trace
    assert "Thumbnails.reserve" in trace and "3 read sites" in trace
