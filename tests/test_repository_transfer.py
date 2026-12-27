"""Local controls for the fixed comparison. No network or benchmark checkout."""
from argparse import Namespace
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from evaluation.repository_coding.repair.fixtures import write
from evaluation.repository_coding.transfer import counterchecks, grade, prepare, seal
from evaluation.repository_coding.transfer.inputs import Case, digest, discover, executable, methods


LIB = "example/stock.py"
SOURCE = {LIB: "def eligible(items, limit):\n    return items < limit\n"}
FIXTURE = """import unittest
from example.stock import eligible

class Tests(unittest.TestCase):
    def test_limit(self):
        self.assertTrue(eligible(3, 3))

    def test_more(self):
        self.assertFalse(eligible(4, 3))

    def test_negative(self):
        self.assertFalse(eligible(0, -1))

    def test_zero(self):
        self.assertTrue(eligible(0, 3))

    def test_other(self):
        self.assertFalse(eligible(9, 3))
"""
PATH = "local_controls.py"
NAMES = methods(PATH, FIXTURE)
GUEST = pytest.mark.skipif(not (shutil.which("bwrap") and Path("/usr/bin/python3").exists()),
                           reason="needs the Linux observer")


def stock():
    reference = {LIB: SOURCE[LIB].replace("<", "<=")}
    return Case("Fix an order at the limit.", SOURCE, {PATH: FIXTURE}, NAMES, reference)


def test_exposure_preserves_a_hidden_method_and_prioritizes_near_controls():
    outcomes = {"a.A.unrelated": True, "b.B.fail": False, "b.B.sibling": True,
                "c.C.extra": False, "b.B.other": True, "d.D.hidden": True}
    small, wide = prepare.expose(outcomes)
    assert small == ["b.B.fail", "b.B.sibling", "b.B.other"]
    assert wide == [*small, "c.C.extra", "a.A.unrelated"]
    assert prepare.expose({"a": True}) == ([], [])
    assert prepare.expose({"x": False, "y": True}) == (["x"], ["x"])


def test_control_failures_cannot_be_hidden_by_broad_public_success():
    before = dict(limit=False, high=True, low=True)
    after = dict(limit=True, high=True, low=False)
    stats = grade.outcome(before, after, ["limit", "high"])
    assert stats["public_failures"] == 0 and stats["regressed"] == 1 and not stats["all_passed"]
    assert stats["fixed"] == 1 and stats["preserved"] == 1
    with pytest.raises(ValueError):
        grade.outcome(before, dict(limit=True, high=True), ["limit"])
    with pytest.raises(ValueError):
        grade.outcome(before, after, ["third"])


def test_syntax_equivalence_and_revised_source_bytes_are_different_checks():
    example = stock()
    code = SOURCE[LIB]
    with_doc = code.replace("    return", "    'extra documentation'\n    return")
    assert executable(with_doc) == executable(code)
    assert grade.agreement(SOURCE, {LIB: with_doc}) == "same_executable_syntax"
    assert grade.agreement(SOURCE, example.reference) == "different"
    assert grade.agreement(SOURCE, SOURCE) == "identical"
    with pytest.raises(ValueError):
        grade.patch(SOURCE, dict(status="needs_clarification", patch="X"))


@GUEST
def test_inventory_instantiates_a_mixin_under_the_concrete_case_only():
    contents = """import unittest
class Shared:
    def test_inherited(self):
        pass
class Real(Shared, unittest.TestCase):
    def test_method(self):
        pass
def load_tests(loader, suite, pattern):
    raise ValueError("inventory must not include doctests from revised code")
"""
    assert discover("control.py", {"control.py": contents}) == [
        "control.Real.test_inherited", "control.Real.test_method"]


@GUEST
@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_one_measured_answer_is_sealed_and_preserves_unseen_results(tmp_path):
    case = stock()
    row = {"id": "a" * 40, **prepare.controls(case)}
    assert row["failing"] == 1 and row["methods"] == 5 and not row["reference_failures"]
    prior = case.measure(SOURCE)
    for mode in ("public", "extended", "staged"):
        attempt = seal.attempt(Namespace(), row, mode, coding._ENGINE, case.ticket, case.source, case)
        summary = seal.summary(attempt)
        answer = attempt["answer"]
        assert summary["status"] == "proposed", answer.get("reason")
        assert summary["trials"] == sum(summary["executions"].values())
        assert answer["corpus_sha256"] == corpus_id(SOURCE)
        assert FIXTURE not in json.dumps(answer)
        revision = grade.patch(SOURCE, answer)
        assert revision["updated"] == case.reference[LIB]
        observed = case.measure({LIB: revision["updated"]})
        outcome = grade.outcome(prior, observed, row["public"] if mode == "public" else row["extended"])
        assert outcome["all_passed"] and outcome["fixed"] == 1 and outcome["unseen"] > 0
        altered = dict(answer, patch=answer["patch"].replace("<= limit", "== limit"))
        with pytest.raises((ValueError, subprocess.CalledProcessError)):
            grade.patch(SOURCE, altered)
        key = mode + "_current"
        file = tmp_path / (row["id"] + "." + key + ".json")
        entry = dict(id=row["id"], runs={key: dict(result=summary, sealed_sha256=write(file, attempt))})
        assert seal.read_private(tmp_path, entry, key) == attempt
        file.write_bytes(file.read_bytes() + b" ")
        with pytest.raises(ValueError, match="changed"):
            seal.read_private(tmp_path, entry, key)
        entry["runs"][key].update(sealed_sha256=sha(file.read_bytes()), result={})
        with pytest.raises(ValueError, match="summary"):
            seal.read_private(tmp_path, entry, key)
    assert digest(prior) == row["parent_sha256"]


def test_extra_body_comparison_only_ignores_trailing_metadata():
    code = "def f():\n    return 'x'\n"
    assert counterchecks.body(code + "'task description'\n") == counterchecks.body(code)
    for changed in (code.replace("'x'", "'y'"), "'docs'\n" + code, code + "print('x')\n"):
        assert counterchecks.body(code) != counterchecks.body(changed)


def test_first_transfer_outcomes_are_recomputable_without_private_sources():
    root = Path(__file__).resolve().parents[1] / "evaluation/reports/ocelot_transfer_20261227"
    selection = seal.selected(root / "selection.json")
    assert sum(c["methods"] for c in selection["library"]) == 3521
    attempts = (root / "submissions.json").read_bytes()
    submitted = json.loads(attempts)
    assert submitted["selection_sha256"] == seal.SELECTION
    assert submitted["editors"]["current"]["revision"].startswith("031edfe7")
    scores = json.loads((root / "grade.json").read_bytes())
    review = json.loads((root / "probes.json").read_bytes())
    assert scores["submissions_sha256"] == review["submissions_sha256"] == sha(attempts)
    count = 0
    for group, data in scores["groups"].items():
        trials = submitted["groups"][group]
        assert [a["id"] for a in trials] == [c["id"] for c in data["cases"]]
        assert data["totals"] == grade.totals(trials, data["cases"])
        for attempt in trials:
            assert set(attempt["runs"]) == {m + "_" + e for m, e in seal.conditions(group)}
            count += len(attempt["runs"])
    assert count == 206
    lib = scores["groups"]["library"]["totals"]
    assert lib["ticket_current"].get("proposed", 0) == 0
    assert lib["extended_current"]["all_passed"] == 2 and lib["extended_current"]["credited"] == 0
    assert sum(len(c["reference"]) for c in review["cases"]) == 36
    assert all(all(c["reference"].values()) for c in review["cases"])
    for prefix in ("de5ba0e9", "7de169f7"):
        case, = (c for c in review["cases"] if c["id"].startswith(prefix))
        candidate, = case["candidates"].values()
        assert grade.outcome(case["parent"], candidate["outcomes"], [])["regressed"] > 0


def test_supervised_plans_remain_bound_to_different_evidence():
    directory = Path(__file__).resolve().parents[1] / "evaluation"
    def recorded(name, plan):
        data = json.loads((directory / f"reports/ocelot_transfer_20261227/{name}.json").read_bytes())
        spec = (directory / f"repository_coding/transfer/{plan}.json").read_bytes()
        assert data["plan_sha256"] == sha(spec)
        assert data["instructions_bytes"] == len(coding.plan_text(json.loads(spec)).encode())
        assert data["second"] == "already_satisfied"
        return data
    sdk = recorded("sdk-test", "sdk-test")
    assert len(sdk["control"]) == 6 and all(sdk["control"].values()) and sdk["repeated"]
    assert sdk["results"]["prior"]["rejected"] == []
    assert len({r["alternate_sha256"] for r in sdk["results"].values()}) == 1
    for key in ["generated", "upstream"]:
        r = sdk["results"][key]
        assert r["passed"] == 8 and len(r["rejected"]) == 1 and r["alternate_passed"] == 7
    studio = recorded("studio", "studio-scenes")
    assert len(studio["refused"]) == 6 and all(studio["refused"].values())
    assert len(studio["exact_production_files"]) == 2
    outcome = studio["results"]
    assert outcome["parent_rejects_missing_feedback"] and all(outcome["proposal"].values())
    assert outcome["proposal"] == outcome["reference"]
    assert (outcome["unit_pass"], outcome["unit_fail"], outcome["unit_skipped"]) == (141, 0, 5)
