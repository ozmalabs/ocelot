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
