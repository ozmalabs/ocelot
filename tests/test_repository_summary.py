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


TRAYS = """from dataclasses import dataclass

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
INTERVALS = "Summarize intervals of used over slots at stride from size as trays and pieces in pack."


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_interval_summary_matches_enumeration_with_points_duplicates_and_clipping(tmp_path, capsys):
    files = {"trays.py": TRAYS}
    answer = coding.discover("Add tray estimates", files, instructions=INTERVALS)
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


TRAY_TICKET = "Predict trays and pieces for a shipment."
COUNTS = """import unittest
from trays import Tray, pack


class Checks(unittest.TestCase):
    def check_shipment(self, n, expected):
        truck = pack(n, 3, 0, 3, 2)
        self.assertEqual((truck.trays, truck.pieces), expected)
        loads = [3, 3, n - 6] if n else []
        self.assertEqual((len(loads), sum(loads)), expected)

    def test_empty(self):
        self.check_shipment(0, (0, 0))

    def test_tail(self):
        self.check_shipment(8, (3, 8))

    def test_full(self):
        self.check_shipment(9, (3, 9))

    def test_original(self):
        self.assertEqual(Tray(0, 3, 0, 3, 2, 0), pack(0, 3, 0, 3, 2))
"""


def _summarize(tmp_path, *, example=COUNTS, source=TRAYS, ticket=TRAY_TICKET, records=True):
    test = tmp_path / "test_trays.py"
    test.write_text(example)
    files = {"src/trays.py": source, "src/other.py": "from trays import pack\n"}
    with suite_checks(files, [test], python_root="src", records=records) as checks:
        return coding.repair(ticket, files, checks=checks, budget=2)


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_infer_property_names_from_the_example_and_operands_from_the_factory(tmp_path, capsys, newline):
    source = TRAYS.replace("\n", newline)
    answer = _summarize(tmp_path, source=source)
    typed = coding.discover(TRAY_TICKET, {"src/trays.py": source}, instructions=INTERVALS)
    assert answer["status"] == "proposed", answer["reason"]
    assert answer["trials"] == 2 and answer["public_checks"] == "improved_twice"
    assert answer["revisions"] == typed["revisions"] and answer["patch"] == typed["patch"]
    nodes = answer["native_graph"]["nodes"]
    proof, = [n["attrs"] for n in nodes if n["type"] == "CodeRecordSummary"]
    assert proof["instruction"] == INTERVALS
    assert proof["record"] == "Tray" and proof["receiver"] == "truck"
    site, = [n["attrs"] for n in nodes if n["type"] == "CodeRepairSite"]
    assert site["failure_frames"] == "0" and site["failing_checks"] == "3"
    assert site["path"] == "src/trays.py" and "return Tray" in source.splitlines()[int(site["line"]) - 1]
    explain(answer["native_graph"])
    trace = capsys.readouterr().err
    assert "Lines 8 and 10 in test_trays.py" in trace and INTERVALS in trace
    assert "confirmation improved  (4 passed, 0 failed)" in trace and "Replacement" not in trace


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_withhold_an_unconfirmed_summary_even_if_two_cases_improve(tmp_path):
    answer = _summarize(tmp_path, example=COUNTS.replace("(3, 8)", "(4, 8)"))
    assert answer["status"] == "needs_clarification" and answer["trials"] == 1
    assert not answer["patch"] and not answer["revisions"]
    observations = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeRepairObservation"]
    assert [(n["passed"], n["failed"]) for n in observations] == [("1", "3"), ("3", "1")]


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_only_match_the_requested_effect_on_an_executed_unambiguous_factory(tmp_path):
    for changes in (
        {"ticket": "Add a description for trays."},
        {"ticket": "Do not predict trays and pieces."},
        {"ticket": "In other.py predict trays and pieces."},
        {"ticket": TRAY_TICKET + "\nReplace `size` with `base`."},
        {"example": COUNTS.replace("sum(loads)), expected", "sum(loads)), n")},
        {"example": COUNTS.replace("sum(loads)", "sum(other)")},
        {"example": COUNTS.replace("sum(loads)", "sum(x + 1 for x in loads)")},
        {"example": COUNTS.replace("sum(loads)", "sum(n for x in loads)")},
        {"example": COUNTS.replace("loads = ", "expected = tuple(expected)\n        loads = ")},
        {"example": COUNTS.replace("loads = ", "sum = len\n        loads = ")},
        {"example": COUNTS.replace("truck.pieces", "other.pieces")},
        {"example": COUNTS.replace("truck = pack", "truck = None\n        truck = pack")},
        {"example": COUNTS.replace("from trays import Tray, pack", "from trays import Tray\nfrom other import pack")},
        {"example": COUNTS.replace("self.check_shipment(8, (3, 8))",
                                   """raise AttributeError("'Tray' object has no attribute 'trays'")""")},
        {"example": COUNTS.replace("self.check_shipment(8, (3, 8))", "raise ValueError('other')")},
        {"source": TRAYS.replace("size = stride", "size = stride + 1")},
        {"source": TRAYS.replace("for slot in slots:", "for extra_slot in slots:\n            pass\n        for slot in slots:")},
    ):
        answer = _summarize(tmp_path, **changes)
        assert not answer["patch"] and not answer["revisions"], changes
        assert answer["trials"] == 0 and answer["status"] == "needs_clarification", changes
        assert "could not establish" not in answer["reason"], changes
    ordinary = _summarize(tmp_path, records=False)
    assert not ordinary["patch"] and not any(
        n["type"] == "CodeRecordSummary" for n in ordinary["native_graph"]["nodes"])


def test_the_example_replay_keeps_the_same_patch_and_the_withheld_controls():
    from evaluation.repository_coding.transfer import leaf_repair

    raw = leaf_summary.PROTOCOL.with_name("leaf-repair.json").read_bytes()
    assert sha(raw) == "0f2f29173badce3887f66f205fdf2ffe7c5a5c8bbb17d210fb42c86b14501f4e"
    record = json.loads(raw)
    guided = json.loads(leaf_summary.PROTOCOL.with_name("leaf-cost.json").read_bytes())
    assert record["guided_sha256"] == leaf_repair.GUIDED
    assert record["selection_sha256"] == leaf_summary.REVIEW
    assert record["id"] == leaf_summary.selection()["id"]
    assert sha(record["binding"]["instruction"].encode()) == guided["instruction_sha256"]
    assert record["wider"] == guided["candidate"]
    for key in ("patch_sha256", "production_sha256"):
        assert record[key] == guided[key]
    before, control = (record["controls"][k] for k in ("previous", "without_test_text"))
    assert before["engine_sha256"] == guided["engine_sha256"]
    assert control["engine_sha256"] == record["engine_sha256"]
    assert before["status"] == control["status"] == "needs_clarification"
    assert before["trials"] == 0 and control["trials"] == 1
    assert before["runs"][0] == control["runs"][0] == record["repair"]["runs"][0]
    assert record["repair"]["public_checks"] == "improved_twice" and record["repair"]["trials"] == 2
    assert record["verified"]["all_passed"] and record["verified"]["fixed"] == 4
    assert record["verified"]["preserved"] == 8 and not record["verified"]["regressed"]
