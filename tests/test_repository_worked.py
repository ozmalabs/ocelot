"""Check syntax transfer separately from whole-file historical reproduction."""
import json
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import sha, suite_checks
from evaluation.repository_coding.transfer import worked_inputs as inputs
from scripts.ocelot_code import explain

REPORTS = Path(__file__).resolve().parents[1] / "evaluation/reports/ocelot_transfer_20261227/worked"


def test_worked_inputs_and_splits():
    raw = (REPORTS / "selection.json").read_bytes()
    assert sha(raw) == "934d1fade4ce37274ab870dd2a4eddb7c53aaba2a2a3390c5fa14cf8d72a5183"
    data = json.loads(raw)
    assert data["base"] == inputs.BASE and data["order"] == inputs.ORDER
    assert set(data["projects"]) == set(inputs.TIPS)
    cases = []
    development = 0
    for name, project in data["projects"].items():
        assert 0 < sum(project["entries"].values()) <= data["window"] == inputs.WINDOW
        assert project["tip"] == inputs.TIPS[name]
        rows = project["development"] + project["review"]
        assert len(project["development"]) == len(rows) // 3
        assert project["files"] == len(rows) + sum(project["exclusions"].values())
        assert len(rows) == len({row["path"] for row in rows}) <= inputs.LIMIT
        assert rows == sorted(rows, key=inputs.order)
        assert all(inputs.CODE.fullmatch(row["path"]) for row in rows)
        cases.extend(rows)
        development += len(project["development"])
    assert (development, len(cases)-development) == (17, 38)
    for field in ("pair_sha256", "source_sha256", "id", "input_sha256"):
        assert len({r[field] for r in cases}) == len(cases)


def test_two_nonadjacent_line_replacements_are_required():
    original = "  first()\n  hold()\n  third()\n"
    updated = original.replace("()", "(3)")
    assert not inputs.pairs(original, updated)
    assert not inputs.pairs(original, original.replace("first", "foo"))
    new = updated.replace("hold(3)", "hold()")
    assert inputs.pairs(original, new) == [(1, "first()", "first(3)"), (3, "third()", "third(3)")]
    for invalid in ("  # first", " first", "  `first`", "  \n   first"):
        assert not inputs.pairs(original, new.replace("  first", invalid))


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_replay_ticks_both_calls_and_keeps_the_other_queue(tmp_path, capsys):
    code = """def submit(value, *, urgent=False):
    return value, urgent


def first(item):
    return submit(item)


def second(entry):
    return submit(entry)


def other(entry):
    return submit(entry, urgent=False)
"""
    files = {"lib/queues.py": code, "lib/stub.py": "def log(value): return value\n"}
    change = "In lib/queues.py\nRepeat line 6 from `return submit(item)` to `return submit(item, urgent=True)`."
    result = coding.discover("Make both submissions urgent.", files, instructions=change)
    assert result["status"] == "proposed", result["reason"]
    revision, = result["revisions"]
    assert revision["path"] == "lib/queues.py"
    assert "submit(entry, urgent=True)" in revision["updated"]
    explain(result["native_graph"])
    trace = capsys.readouterr().err
    assert "matches lines 6, 10" in trace and "Carry the bindings for item" in trace
    test = tmp_path / "test_queues.py"
    test.write_text("""import unittest
import queues


class Orders(unittest.TestCase):
    def test_one(self):
        self.assertEqual(queues.first(1), (1, True))

    def test_two(self):
        self.assertEqual(queues.second(2), (2, True))

    def test_old(self):
        self.assertEqual(queues.other(3), (3, False))
""")
    with suite_checks(files, [test], python_root="lib") as observer:
        before = observer.measure()
        after = observer.measure(revision)
    assert len(before["failed"]) == 2 and len(before["passed"]) == 1
    assert not after["failed"] and len(after["passed"]) == 3


def test_scoring_excludes_the_supplied_line_and_counts_errors():
    from evaluation.repository_coding.transfer import worked_grade as grade

    case = dict(source="say(1)\nprint(1)\nsay(1)\nwait()\n", line=1, old="say(1)", new="say(2)")
    target = "say(2)\nprint(1)\nsay(2)\nwait()\n"
    assert grade.compare(case, target, grade.literal(case, True)) == {
        "grade": "complete", "required": 1, "located": 1, "correct": 1, "extra": 0, "missed": 0, "incorrect": 0}
    assert grade.compare(case, target, grade.literal(case, False)) == {
        "grade": "wrong", "required": 1, "located": 1, "correct": 1, "extra": 1, "missed": 0, "incorrect": 0}
    assert grade.compare(case, target, target.replace("say(2)\nwait", "say(3)\nwait"))["incorrect"] == 1
    assert grade.compare(case, target, case["source"].replace("1", "2", 1))["grade"] == "abstained"
    assert grade.compare(case, target, None)["missed"] == 1
    assert grade.compare(case, target.replace("wait()", "end()"), target)["grade"] == "partial"
    assert grade.literal(dict(case, new="say(12)"), False) is None
    assert grade.core("héllo()", "héllo(1)") == ("", "1")


@pytest.mark.parametrize("part", ("development", "review"))
def test_frozen_experiment_retains_scores_and_wrong_proposals(part):
    from evaluation.repository_coding.transfer import worked, worked_grade

    inputs = json.loads((REPORTS / "selection.json").read_bytes())
    submitted = (REPORTS / f"{part}.json").read_bytes()
    answer = json.loads(submitted)
    graded = (REPORTS / f"{part}-grade.json").read_bytes()
    report = json.loads(graded)
    assert answer["selection_sha256"] == report["selection_sha256"] == worked.SELECTION
    assert answer["seconds"] == worked.SECONDS and report["answers_sha256"] == sha(submitted)
    assert answer["engine_sha256"] == "772a747cc4a390f9d7cb11cda9363be1d1c419d7a6933d676863d2e0727bfed0"
    if part == "review":
        assert sha(graded) == "6d9922f8ca8d115ae713328c9b3891994c496aa683a6b20cded302a13cb26bdb"
    expected = [r for project in inputs["projects"].values() for r in project[part]]
    for original, user, grade in zip(expected, answer["cases"], report["cases"], strict=True):
        assert original["id"] == user["id"] == grade["id"] and original["test"] == grade["test"]
        assert user["input_sha256"] == original["input_sha256"]
        assert (user["status"] == "proposed") == bool(grade["production_sha256"])
        assert (original["reference_sha256"] == grade["production_sha256"]) == (grade["editor"]["grade"] == "complete")
        for name in worked_grade.METHODS:
            score = grade[name]
            assert score["grade"] in worked_grade.GRADES
            assert score["located"] == score["correct"] + score["incorrect"]
            assert score["required"] == score["located"] + score["missed"] == grade["editor"]["required"]
            assert (score["grade"] == "wrong") == bool(score["incorrect"] + score["extra"])
    for group, totals in report["totals"].items():
        rows = [r for r in report["cases"] if {"all": True, "other": not r["test"], "tests": r["test"],
                                              "common": r["common"]}[group]]
        assert totals == {name: worked_grade.totals(rows, name) for name in worked_grade.METHODS}
