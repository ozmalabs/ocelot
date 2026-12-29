"""Report extrema on an unrelated, non-monotone sequence with early refusal."""
from contextlib import closing
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks, verify_proposal
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires the native editor and bubblewrap")

BASIN = '''from dataclasses import dataclass


@dataclass(frozen=True)
class Reading:
    status: str
    depth: int  # depth before a rejected step

    @property
    def high(self):
        return self.depth > 8


def profile(history, limit):
    depth = history[0]
    first = None

    def result(status):
        return Reading(status, depth)

    for tick, change in enumerate(history[1:], 1):
        if depth > limit and first is None:
            first = result("before")
        updated = depth + change
        if updated > limit and first is None:
            first = result("update")
        depth = updated
    return first or result("done")
'''

FILES = {"pkg/basin.py": BASIN, "library.py": BASIN}
INSTRUCTION = "Track first maximum updated from depth as height and tick_index on Reading in profile"
TICKET = "Report the first peak and its position along the whole history"
CHECKS = '''import unittest
from basin import profile, Reading


class Water(unittest.TestCase):
    def test_reject(self):
        row = profile([4, 1, 8, -5], 7)
        self.assertEqual(row.depth, 5)
        self.assertEqual(row.status, "update")

    def test_peak(self):
        row = profile([4, 1, 8, -5], 3)
        self.assertEqual((row.depth, row.height, row.tick_index), (4, 13, 2))
'''
CHALLENGE = '''import unittest
from basin import profile, Reading


class Values(unittest.TestCase):
    def test_tie(self):
        self.assertEqual(profile([1, 9, -1, 1, -7], 60), Reading("done", 3, 10, 1))
        self.assertEqual(profile([7, -1, 1], 7), Reading("done", 7, 7, 0))

    def test_last_after_stop(self):
        self.assertEqual(profile([1, 3, 1, 2], 3), Reading("update", 1, 7, 3))

    def test_no_samples(self):
        self.assertEqual(profile([9], 9), Reading("done", 9, 9, 0))

    def test_old_constructor(self):
        old = Reading("before", 11)
        self.assertTrue(old.high)
        self.assertIsNone(old.height)
        self.assertIsNone(old.tick_index)
'''


def suite(tmp_path, body):
    path = tmp_path / "test_basin.py"
    path.write_text(body)
    return [path]


def updated(text=BASIN, instruction=INSTRUCTION):
    plan = coding.propose(instruction, {"pkg/basin.py": text})
    assert plan["status"] == "proposed", plan.get("reason")
    return plan["revisions"][0]["updated"]


def test_recover_from_failure_then_check_distinct_values_after_restart(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    paths = suite(tmp_path, CHECKS)
    state = tmp_path / "world"
    with closing(WorldAdapter(seeds=())) as agent:
        with suite_checks(FILES, paths, records=True, python_root="pkg") as checks:
            answer = agent.repair_code_change(TICKET, FILES, checks=checks, budget=2)
        assert answer["status"] == "proposed", answer.get("reason")
        assert answer["trials"] == 2 and answer["public_checks"] == "improved_twice"
        revision, = answer["revisions"]
        assert revision["path"] == "pkg/basin.py"
        assert revision["updated"] == updated()
        assert coding.propose(INSTRUCTION, {"basin.py": updated()})["status"] == "already_satisfied"
        graph = answer["native_graph"]
        assert sum(e["type"] == "checked_against" for e in graph["edges"]) == 2
        assert sum(n["type"] == "CodeExtremum" for n in graph["nodes"]) == 2
        explain(graph)
        report = capsys.readouterr().err
        assert INSTRUCTION in report and "test_basin.py" in report and "limit" in report
        agent.save(state)
    with closing(WorldAdapter.load(state)) as agent:
        checked = verify_proposal(agent, answer["request_id"], answer, FILES, python_root="pkg",
                                  suite_files=suite(tmp_path, CHALLENGE))
    assert checked["status"] == "improved" and len(checked["fixed"]) == 4


@pytest.mark.parametrize("tie,order,expected", [
    ("first", "maximum", "(5, 2)"), ("first", "minimum", "(-1, 1)"),
    ("last", "maximum", "(5, 4)"), ("last", "minimum", "(-1, 5)"),
])
def test_alternate_policies_and_single_evaluation(tmp_path, tie, order, expected):
    code = BASIN.replace("updated = depth + change", "updated = change(depth)")
    command = INSTRUCTION.replace("first maximum", f"{tie} {order}")
    text = updated(code.replace("\n", "\r\n"), command)
    assert text.count("change(depth)") == 1 and not "\n" in text.replace("\r\n", "")
    extra = '''import unittest
from basin import profile


class Check(unittest.TestCase):
    def test_extreme(self):
        calls = []
        def change(n):
            def step(previous):
                calls.append(n)
                return previous + n
            return step
        row = profile([2, change(-3), change(6), change(-2), change(2), change(-6)], 10)
        self.assertEqual(calls, [-3, 6, -2, 2, -6])
        self.assertEqual((row.height, row.tick_index), ''' + expected + ''')
'''
    with suite_checks({"basin.py": text}, suite(tmp_path, extra)) as checks:
        assert checks.measure()["failed"] == []


@pytest.mark.parametrize("old,new", [
    ("history[1:], 1", "history[1:], 0"),
    ("updated = depth + change", "if change:\n            updated = depth + change"),
    ("updated = depth + change", "if change:\n            continue\n        updated = depth + change"),
    ("updated = depth + change", "updated = depth + change\n        tick += 1"),
    ("updated = depth + change", "updated = depth + change\n        updated += 1"),
    ("    @property", "    def __post_init__(self):\n        return None\n\n    @property"),
    ("status: str", "status: str\n    height: int"),
    ("depth: int", "depth: float"),
    ("first = None", "first = None\n    height = depth"),
    ('first = result("update")', "first = 1"),
    ("return first or", "return limit or"),
    ("depth = updated", "depth = updated\n        return first"),
    ("depth = updated", "depth = updated\n        replace = 4"),
])
def test_reject_incomplete_traversals_and_conflicting_records(old, new):
    result = coding.propose(INSTRUCTION, {"basin.py": BASIN.replace(old, new)})
    assert result["status"] == "needs_clarification" and not result["patch"], result.get("patch")


@pytest.mark.parametrize("before,after", [
    ("if updated > height:", "if updated >= height:"),
    ("tick_index = tick", "tick_index = 0"),
    ("height = depth", "height = limit"),
    ("height=height", "height=limit"),
    ("tick_index: int | None = None", "tick_index: int | None = 1"),
    ("dataclass, replace", "dataclass"),
])
def test_replay_requires_the_exact_calculation(before, after):
    installed = updated()
    assert before in installed
    result = coding.propose(INSTRUCTION, {"basin.py": installed.replace(before, after)})
    assert result["status"] == "needs_clarification" and not result["patch"]


@pytest.mark.parametrize("request_text,records", [
    (TICKET, False), ("Report the peak", True), ("Do not report the first peak", True),
    ("Report the first and last maximum", True),
])
def test_missing_permission_or_policy(tmp_path, request_text, records):
    with suite_checks(FILES, suite(tmp_path, CHECKS), records=records, python_root="pkg") as checks:
        result = coding.repair(request_text, FILES, checks=checks, budget=2)
    assert result["status"] == "needs_clarification" and not result["patch"]


def test_a_second_number_is_insufficient_to_infer_a_position(tmp_path):
    cases = suite(tmp_path, CHECKS.replace("tick_index", "rounds"))
    with suite_checks(FILES, cases, records=True, python_root="pkg") as checks:
        answer = coding.repair(TICKET, FILES, checks=checks, budget=2)
    assert answer["status"] == "needs_clarification" and answer["trials"] == 0


def test_discover_requires_both_the_record_and_the_factory():
    files = {"a.py": BASIN, "b.py": "def profile(): pass\n", "c.py": "class Reading: pass\n"}
    result = coding.discover(TICKET, files, instructions=INSTRUCTION)
    assert result["status"] == "proposed", result.get("reason")
    assert [r["path"] for r in result["revisions"]] == ["a.py"]
    files["d.py"] = "class Reading: pass\n\ndef profile(): pass\n"
    conflict = coding.discover(TICKET, files, instructions=INSTRUCTION)
    assert conflict["status"] == "needs_clarification" and "ambiguous" in conflict["reason"]
