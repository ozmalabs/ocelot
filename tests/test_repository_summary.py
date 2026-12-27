"""Derive record properties on an unrelated factory and verify both sides in a guest."""
import json
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import sha, suite_checks
from evaluation.repository_coding.transfer import leaf_summary
from scripts.ocelot_code import explain

DISPATCH = """from dataclasses import dataclass

@dataclass(frozen=True)
class Delivery:
    requested: int
    category: str
    per_box: int
    trips: int


def schedule(n, category, capacity):
    if category == 'trial':
        demand = min(n, 5)
    else:
        demand = n
    base = capacity
    checks = 0
    for level in range(2):
        step = base * 2
        stops = set()
        if demand:
            stops.update(range(0, demand, step))
        checks += len(stops)
        for index in stops:
            load = min(step, demand - index)
            checks += load
        base = step
    return Delivery(n, category, capacity, checks)
"""
PLAN = "Summarize load over stops at step from base as boxes and items in schedule."


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_derive_counts_and_totals_from_the_stored_inputs(tmp_path, capsys):
    files = {"shipping.py": DISPATCH, "office.py": "from shipping import schedule\n"}
    ticket = "Give each delivery its box count and item total."
    candidate = coding.discover(ticket, files, instructions=PLAN)
    assert candidate["status"] == "proposed", candidate["reason"]
    revision, = candidate["revisions"]
    assert revision["path"] == "shipping.py"
    explain(candidate["native_graph"])
    trace = capsys.readouterr().err
    assert "Use base for step" in trace and "n = self.requested" in trace
    updated = {**files, "shipping.py": revision["updated"]}
    assert coding.discover(ticket, updated, instructions=PLAN)["status"] == "already_satisfied"
    tests = tmp_path / "test_shipping.py"
    tests.write_text("""from dataclasses import asdict, replace
import unittest

from shipping import Delivery, schedule

class Shipments(unittest.TestCase):
    def test_keep_position_and_higher_level_counts(self):
        self.assertEqual(schedule(8, "bulk", 3), Delivery(8, "bulk", 3, 19))
        self.assertEqual(list(asdict(schedule(8, "bulk", 3))), ["requested", "category", "per_box", "trips"])

    def test_recompute_without_changing_delivery(self):
        record = schedule(8, "bulk", 3)
        for row, expected in [(record, (3, 8)), (replace(record, category="trial"), (2, 5)),
                              (replace(record, requested=0), (0, 0)), (replace(record, per_box=2), (4, 8))]:
            self.assertEqual((row.boxes, row.items), expected)
        self.assertEqual(record.boxes, 3)
""")
    with suite_checks(files, [tests]) as checks:
        before, after = checks.measure(), checks.measure(revision)
    assert len(before["failed"]) == len(before["passed"]) == 1 and len(after["passed"]) == 2
    assert not after["failed"]
    for other in [DISPATCH, "def schedule(): pass\n"]:
        result = coding.discover(ticket, {**files, "other.py": other}, instructions=PLAN)
        assert result["status"] == "needs_clarification" and not result["patch"]


def test_historical_summary_is_bound_to_selection_and_observations():
    proposal = leaf_summary.PROTOCOL.with_name("leaf-proposal.json").read_bytes()
    assert sha(proposal) == "1766c9e6e95af6118ba55d136a3c53f35acf3cec628f4ae175890fb653062092"
    first = json.loads(proposal)
    row = leaf_summary.selection()
    assert first["id"] == row["id"] and first["parent"] == row["parent"]
    assert first["selection_sha256"] == leaf_summary.REVIEW
    assert first["instruction_sha256"] == sha(leaf_summary.PLAN.read_bytes()) and first["instruction_bytes"] == 119
    assert first["cases_sha256"] == sha(leaf_summary.CASES.read_bytes())
    assert first["second_pass"] == "already_satisfied" and first["saved"]["status"] == "improved"
    for key, preserved, fixed in [("saved", 12, 4), ("candidate", 36, 10)]:
        counts = first[key]["checks"]
        assert counts["methods"] == preserved + fixed and counts["preserved"] == preserved
        assert counts["fixed"] == len(counts["failed_before"]) == fixed
        assert counts["all_passed"] and not counts["failed_after"] and not counts["regressed"]
    raw = leaf_summary.PROTOCOL.with_name("leaf-reference.json").read_bytes()
    assert sha(raw) == "9451c7bf8c7b94e4dfd402e9d37fd15fd44c5cb246ddc31ab608d64453f71643"
    reviewed = json.loads(raw)
    assert reviewed["proposal_sha256"] == sha(proposal)
    assert reviewed["same_results"] and reviewed["reference"] == first["candidate"]
    assert not reviewed["identical"] and reviewed["reference_sha256"] != first["production_sha256"]


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_interval_summary_matches_enumeration_with_points_duplicates_and_clipping(tmp_path, capsys):
    source = """from dataclasses import dataclass

@dataclass(frozen=True)
class Tray:
    length: int
    unit: int
    first: int
    stop: int
    sample: int
    estimate: int


def pack(items, base, start, stop, extra):
    size = base
    work = 0
    for level in range(2):
        stride = size * 2
        slots = set()
        if items:
            slots.add(extra)
            slots.update(range(start, stop))
        for slot in slots:
            used = min(stride, items - slot * stride)
            work += used
        size = stride
    return Tray(items, base, start, stop, extra, work)
"""
    instruction = "Summarize intervals of used over slots at stride from size as trays and pieces in pack."
    files = {"trays.py": source}
    answer = coding.discover("Add tray estimates", files, instructions=instruction)
    assert answer["status"] == "proposed", answer["reason"]
    explain(answer["native_graph"])
    assert "Count range(start, stop) once." in capsys.readouterr().err
    change, = answer["revisions"]
    test = tmp_path / "test_trays.py"
    test.write_text("""from trays import Tray, pack
from itertools import product
import unittest


class Trays(unittest.TestCase):
    def test_enumerate(self):
        for n, unit, start, stop, extra in product([0, 1, 5, 9, 16], [1, 3, 2.5, 0, -1], [-1, 0, 2], [-1, 1, 4], [0, 2, 5]):
            record = pack(n, unit, start, stop, extra)
            slots = set(range(start, stop)) | {extra} if n else set()
            expected = len(slots), sum(min(unit, n-i*unit) for i in slots)
            self.assertEqual((record.trays, record.pieces), expected)

    def test_large_contiguous_span_and_duplicate_point(self):
        record = Tray(3 * 10**12 - 1, 3, 0, 10**12, 4, 0)
        self.assertEqual((record.trays, record.pieces), (10**12, 3 * 10**12 - 1))
""")
    with suite_checks(files, [test]) as observer:
        result = observer.measure(change)
    assert len(result["passed"]) == 2 and not result["failed"]


def test_allocation_comparison_keeps_the_same_answers_and_the_earlier_checks():
    from evaluation.repository_coding.transfer import leaf_cost

    raw = leaf_summary.PROTOCOL.with_name("leaf-cost.json").read_bytes()
    assert sha(raw) == "633753042041d786ea086c8f39c9f339b4f3e9bf356118cdf9bb1b43cc3cce6a"
    data = json.loads(raw)
    earlier = json.loads(leaf_summary.PROTOCOL.with_name("leaf-reference.json").read_bytes())
    assert data["review_sha256"] == leaf_cost.REVIEW
    assert data["probe_sha256"] == sha(leaf_cost.PROBE.read_bytes())
    assert data["instruction_sha256"] == sha(leaf_cost.INTERVALS.read_bytes())
    assert data["instruction_bytes"] == 132 and data["second_pass"] == "already_satisfied"
    assert data["candidate"] == earlier["reference"] and data["verified"]["status"] == "improved"
    assert data["production_sha256"] not in {earlier["reference_sha256"], earlier["production_sha256"]}
    samples = data["samples"]
    assert set(samples) == {"original", "intervals", "upstream"}
    assert len({r["results_sha256"] for r in samples.values()}) == 1
    for sample in samples.values():
        assert sample["geometries"] == 3204
        assert [r["reads"] for r in sample["costs"]] == [1, 17, 257, 2049]
        assert all(r["size"] == r["reads"] * 4096 for r in sample["costs"])
    assert samples["intervals"]["costs"][-1]["median_peak"] < samples["original"]["costs"][-1]["median_peak"]
