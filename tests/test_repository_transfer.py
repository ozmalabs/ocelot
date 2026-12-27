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
from evaluation.repository_coding.transfer import counterchecks, followup, followup_review, grade, prepare, seal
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


def test_next_selection_excludes_the_complete_first_inventory(monkeypatch, tmp_path):
    prior = followup.previous()
    assert len(prior) == 20
    old = sorted(prior)
    fresh = [f"{n:040x}" for n in range(12)]
    rows = [dict(id=key) for key in [*old, *fresh]]
    monkeypatch.setattr(prepare, "candidates", lambda repo: rows)
    observed = []

    def screen(repo, row, six):
        observed.append(row["id"])
        return "failed reference" if row["id"] == fresh[2] else row

    monkeypatch.setattr(prepare, "check", screen)
    result, excluded = prepare.choose(None, None, previous=prior)
    assert observed == fresh[:11]
    assert [r["id"] for r in result] == fresh[:2] + fresh[3:11]
    assert excluded == [[fresh[2], "failed reference"]]
    rows[0], rows[-1] = rows[-1], rows[0]
    with pytest.raises(ValueError, match="complete prefix"):
        prepare.choose(None, None, previous=prior)
    altered = tmp_path / "selection.json"
    original = followup.PRIOR.parent / "holdout/selection.json"
    altered.write_bytes(original.read_bytes() + b" ")
    with pytest.raises(ValueError, match="selection changed"):
        followup.selected(altered)


def checked_records(name, selection, config, conditions, commits):
    root = followup.PRIOR.parent / name
    raw = (root / "submissions.json").read_bytes()
    manifest = json.loads(raw)
    report = json.loads((root / "grade.json").read_bytes())
    probes = json.loads((root / "probes.json").read_bytes())
    assert manifest["selection_sha256"] == config
    assert (manifest["budget"], manifest["seconds"]) == (seal.BUDGET, seal.SECONDS)
    assert {k: row["revision"] for k, row in manifest["editors"].items()} == commits
    assert report["submissions_sha256"] == probes["submissions_sha256"] == sha(raw)
    assert [r["id"] for r in selection["library"]] == [e["id"] for e in manifest["groups"]["library"]]
    assert manifest["groups"].keys() == report["groups"].keys()
    count = 0
    for group, data in report["groups"].items():
        entries = manifest["groups"][group]
        assert data["totals"] == grade.totals(entries, data["cases"])
        for entry, case in zip(entries, data["cases"], strict=True):
            assert entry["id"] == case["id"]
            assert entry["runs"].keys() == case["runs"].keys() == {
                mode + "_" + editor for mode, editor in conditions(group)}
            for key, trial in entry["runs"].items():
                assert trial["result"]["status"] == case["runs"][key]["status"]
                assert trial["result"].get("trials", 0) <= seal.BUDGET
                count += 1
            if group == "library":
                assert (entry["runs"]["public_current"]["result"]["suite_sha256"]
                        == entry["runs"]["public_baseline"]["result"]["suite_sha256"])
    return count, report["groups"], probes, manifest


def test_repeated_known_tasks_and_extra_checks_are_reported_separately():
    count, groups, probes, _ = checked_records(
        "development", seal.selected(followup.PRIOR), seal.SELECTION, seal.conditions,
        {"baseline": seal.BASE, "current": followup.CURRENT})
    assert count == 206
    for mode, passed, credited in (("ticket", 3, 2), ("public", 7, 5), ("extended", 7, 5), ("staged", 7, 5)):
        s = groups["library"]["totals"][mode + "_current"]
        assert (s["proposed"], s["all_passed"], s["credited"], s["regressed"]) == (passed, passed, credited, 0)
    assert groups["exercises"]["totals"]["public_current"]["regressed"] == 2
    assert groups["siblings"]["totals"]["ticket_current"]["needs_clarification"] == 8
    assert sum(len(c["reference"]) for c in probes["cases"]) == 36
    guided = [result for c in probes["cases"][:10] for result in c["candidates"].values()
              if "public_current" in result["conditions"]]
    assert len(guided) == 7 and sum(len(r["outcomes"]) for r in guided) == 17
    assert all(all(r["outcomes"].values()) for r in guided)


def test_final_forty_first_answers_and_supplementary_checks():
    path = followup.PRIOR.parent / "holdout/selection.json"
    rows = followup.selected(path)
    assert len(json.loads(path.read_bytes())["excluded"]) == 22
    assert sum(r["methods"] for r in rows["library"]) == 4698
    assert sum(r["failing"] for r in rows["library"]) == 12
    assert all(len(r["public"]) == 3 and not r["reference_failures"] for r in rows["library"])
    count, groups, probes, manifest = checked_records(
        "holdout", rows, followup.SELECTION, followup.conditions,
        {"baseline": followup.BASELINE, "current": followup.CURRENT})
    assert count == 40 and set(groups) == {"library"}
    assert probes["probes_sha256"] == sha((followup_review.PROBES + followup_review.EDGE).encode())
    assert sum(probes["parent"]["ordinary"].values()) == 1
    assert probes["reference"]["accepts_truncated_pools"]
    entry, = [e for e in manifest["groups"]["library"] if e["id"] == probes["id"]]
    for mode, editor in followup.conditions("library"):
        key = mode + "_" + editor
        s = groups["library"]["totals"][key]
        assert not s["regressed"] and not s["credited"] and not s["grade_unavailable"]
        assert s["cases"] == s["first_rank"] == 10
        if mode == "ticket":
            assert s["needs_clarification"] == 10
            continue
        assert s["proposed"] == s["all_passed"] == 1 and s["needs_clarification"] == 9
        answer = probes["candidates"][key]
        assert answer["patch_sha256"] == entry["runs"][key]["result"]["patch_sha256"]
        assert answer["ordinary"] == probes["reference"]["ordinary"]
        assert len(answer["ordinary"]) == 7 and all(answer["ordinary"].values())
        assert not answer["accepts_truncated_pools"]
    assert probes["candidates"]["public_current"] == probes["candidates"]["public_baseline"]


def test_removing_one_studio_effect_or_changing_an_sdk_expectation_is_detected():
    root = followup.PRIOR.parent
    sdk = json.loads((root / "sdk-test.json").read_bytes())
    studio = json.loads((root / "studio.json").read_bytes())
    data = json.loads((root / "effects.json").read_bytes())
    builds = json.loads((root / "holdout/submissions.json").read_bytes())["editors"]
    assert data["engine_sha256"] == builds["current"]["binary_sha256"]
    assert data["studio"]["browser_sha256"] == sha(
        Path(followup.__file__).with_name("scene_effects.mjs").read_bytes())
    for key, record in (("studio", studio), ("sdk", sdk)):
        for field in ("parent", "plan_sha256"):
            assert data[key][field] == record[field]
    assert data["studio"]["patch_sha256"] == studio["patch_sha256"]
    effects = {"workspace", "caption", "link", "help", "failure", "success"}
    page = data["studio"]["results"]
    assert set(page) == effects | {"proposal", "parent"}
    for variant, measured in page.items():
        assert set(measured) == effects
        assert {k for k, v in measured.items() if v} == (effects - {variant} if variant != "parent" else set())
    outcomes = data["sdk"]["results"]
    assert set(outcomes) == {"proposal", "read_bytes", "complete", "targets[-1].outcome",
                             "confirmed_bytes", "missing_bytes", "conflicting_bytes"}
    assert outcomes["proposal"] == dict(passed=8, failed=[], patch_sha256=sdk["patch_sha256"])
    assert len({row["patch_sha256"] for row in outcomes.values()}) == 7
    for name, outcome in outcomes.items():
        if name != "proposal":
            assert outcome["passed"] == 7
            assert outcome["failed"] == sdk["results"]["generated"]["rejected"]


def test_sibling_alignment_mutation_is_one_shared_formula_with_two_rebindings():
    from evaluation.repository_coding.transfer import alignment as a

    root = followup.PRIOR.parent
    data = json.loads((root / "alignment.json").read_bytes())
    builds = json.loads((root / "holdout/submissions.json").read_bytes())["editors"]
    assert data["engine_sha256"] == builds["current"]["binary_sha256"]
    assert data["source"] == list(a.SDK) and data["target"] == list(a.OZAGIA)
    assert data["lesson_sha256"] == sha(a.LESSON.encode())
    assert data["request_sha256"] == sha(a.REQUEST.encode())
    assert data["source_checks_sha256"] == sha(a.suite(a.PUBLIC, a.SDK))
    assert data["public_sha256"] == sha(a.suite(a.PUBLIC, a.OZAGIA))
    assert data["independent_sha256"] == sha(a.suite(a.INDEPENDENT, a.OZAGIA))
    counts = data["inventory"]
    assert {project: r["commit"] for project, r in counts.items()} == a.TIPS
    assert [sum(r[key] for r in counts.values()) for key in
            ("python", "parse_errors", "functions", "simple_returns", "operator_only", "small_constants", "plain")
            ] == [2049, 0, 28159, 1919, 13, 10, 2]
    assert {project for project, r in counts.items() if r["plain"]} == {"ozma-sdk", "ozagia"}
    assert data["verified"] == {"status": "improved", "fixed": [a.METHODS[0]], "preserved": 2}
    assert data["initial_bytes"] < data["saved_bytes"]
    assert set(data["cases"]) == {"shared", "renamed"}
    patches = set()
    for runs in data["cases"].values():
        before, after = runs["ordinary"], runs["selected"]
        assert before["status"] == "needs_clarification" and before["prior_records"] == 0
        assert before["corpus_sha256"] == after["corpus_sha256"]
        assert after["prior_records"] == 1 and after["status"] == "proposed"
        assert after["public_checks"] == "improved_twice" and after["identical"]
        assert after["verification"] == {"status": "improved", "fixed": [a.HELD[0]], "preserved": 1}
        assert after["trials"] == 2 < before["trials"]
        patches.add(after["patch_sha256"])
    assert len(patches) == 2


def test_selected_documented_formulas_are_measured_against_ordinary_search():
    root = followup.PRIOR.parent
    original = json.loads((root / "documented-before.json").read_bytes())
    revised = json.loads((root / "documented-after.json").read_bytes())
    builds = json.loads((root / "holdout/submissions.json").read_bytes())["editors"]
    assert original["engine_sha256"] == builds["current"]["binary_sha256"] != revised["engine_sha256"]
    assert original["cases"].keys() == revised["cases"].keys() == {"parts", "bandwidth"}
    for name, old in original["cases"].items():
        new = revised["cases"][name]
        assert old["ordinary"] == old["selected"] == new["ordinary"]
        assert {k: v for k, v in old.items() if k != "selected"} == {
            k: v for k, v in new.items() if k != "selected"}
        result = new["selected"]
        assert result["prior"] == 1 and result["operation"] == "verified_expression"
        assert result["trials"] == 2 and result["public_checks"] == "improved_twice"
        assert result["grid"] and result["preserved_header"] and result["same_syntax"] and result["identical"]
    assert revised["cases"]["parts"]["ordinary"]["status"] == "needs_clarification"
    ordinary = revised["cases"]["bandwidth"]["ordinary"]
    assert ordinary["operation"] == "operator" and ordinary["grid"] and ordinary["trials"] == 5
    assert ordinary["patch_sha256"] == revised["cases"]["bandwidth"]["selected"]["patch_sha256"]


def test_package_repair_compares_the_same_scoped_snapshot_with_either_kind_of_evidence():
    from evaluation.repository_coding.transfer import alignment as study, packages

    record = json.loads((followup.PRIOR.parent / "packages.json").read_bytes())
    assert record["schema"] == "ocelot.transfer.package.v1"
    assert record["lesson_sha256"] == sha(study.LESSON.encode())
    assert record["request_sha256"] == sha(study.REQUEST.encode())
    for project, pin, files, modules in (("source", study.SDK, 986, 284), ("target", study.OZAGIA, 1992, 812)):
        snapshot = record[project]
        assert (snapshot["revision"], snapshot["path"]) == pin[1:]
        assert (snapshot["import_root"], snapshot["module"]) == packages.api(pin)
        assert (snapshot["files"], snapshot["python"]) == (files, modules)
        assert snapshot["labels_sha256"] == digest(packages.contract(pin))
        assert snapshot["committed_sha256"] != snapshot["modified_sha256"]
        assert snapshot["original"] == "no failing public check on this snapshot"
    source = record["source"]["verification"]
    assert source["identical"] and source["status"] == "improved"
    assert source["fixed"] == ["example_0"] and source["preserved"] == 2
    module = record["target"]["module"]
    for field, content in (("tests_sha256", study.PUBLIC), ("independent_sha256", study.INDEPENDENT)):
        assert record[field] == sha(content.replace("from ozmapack_disk import", f"from {module} import").encode())
    cases = record["cases"]
    assert set(cases) == {"examples", "unittest"}
    assert len({pair["ordinary"]["suite_sha256"] for pair in cases.values()}) == 2
    for pair in cases.values():
        before, after = pair["ordinary"], pair["selected"]
        assert before["suite_sha256"] == after["suite_sha256"]
        assert before["prior"] == 0 and before["status"] == "needs_clarification"
        assert "verification" not in before and before["trials"] == 11
        assert after["prior"] == 1 and after["status"] == "proposed"
        assert after["public_checks"] == "improved_twice" and after["trials"] == 2
        check = after["verification"]
        assert check == cases["examples"]["selected"]["verification"]
        assert check["identical"] and check["status"] == "improved"
        assert check["fixed"] == study.HELD[:1] and check["preserved"] == 1


def test_short_sdk_insertions_rebind_the_sites_and_survive_unrelated_rounding_changes():
    from evaluation.repository_coding.transfer import overhead as study

    record = json.loads((followup.PRIOR.parent / "overhead.json").read_bytes())
    assert record["schema"] == "ocelot.transfer.insertions.v1"
    assert (record["parent"], record["reference"], record["path"]) == (study.PARENT, study.REFERENCE, study.TARGET)
    assert record["files"] == 623 and record["ticket_status"] == "needs_clarification"
    assert len({record["corpus_sha256"], *record["variant_sha256"].values()}) == 3
    assert record["extra_sha256"] == sha(study.EXTRA.encode())
    methods = set(record["methods"])
    assert len(methods) == 19 and set(record["excluded"]) == study.EXCLUDED
    assert not methods & study.EXCLUDED and set(study.LIMITS) | {study.ADDED} <= methods
    blocks, insertions = (record["plans"][key] for key in ("blocks", "insertions"))
    assert blocks["bytes"] == 949 and insertions["bytes"] == 293
    for plan, body in ((blocks, study.plan(True)), (insertions, study.plan())):
        assert plan["bytes"] == len(body.encode()) and plan["instructions_sha256"] == sha(body.encode())
    assert blocks["original"] == insertions["original"] and blocks["renamed"] == insertions["renamed"]
    assert blocks["recalculated"]["status"] == "needs_clarification"
    assert "sequence for total" in blocks["recalculated"]["reason"]
    cases = [insertions[k] for k in ("original", "renamed", "recalculated")]
    assert len({r["patch_sha256"] for r in cases}) == len({r["suite_sha256"] for r in cases}) == 3
    for case in cases:
        assert case["identical"] and case["second"] == "already_satisfied"
        assert case["fixed"] == [study.LIMITS[0], study.ADDED] and case["preserved"] == 17
    omitted = record["omitted"]
    assert set(omitted) == {"call", "term", "item"}
    assert len({record["expected_sha256"], *(row["source_sha256"] for row in omitted.values())}) == 4
    for key, row in omitted.items():
        assert row["passed"] == 17
        assert row["failed"] == [study.LIMITS[-1 if key == "call" else 0], study.ADDED]


def test_sibling_condition_adds_one_alternative_and_the_question_eliminates_the_wrong_one():
    from evaluation.repository_coding.transfer import portfolio as study

    before, after = (json.loads((followup.PRIOR.parent / f"portfolio-{r}.json").read_bytes())
                     for r in ("before", "after"))
    def common(data):
        return {k: v for k, v in data.items() if k not in ("first", "answered", "engine_sha256")}

    assert common(before) == common(after) and before["engine_sha256"] != after["engine_sha256"]
    assert after["schema"] == "ocelot.transfer.portfolio.v1"
    assert (after["parent"], after["reference"], after["path"]) == (study.PARENT, study.REVISION, study.TARGET)
    assert after["plain"] == "needs_clarification" and after["files"] == 1311
    assert after["harness_sha256"] == sha(study.HARNESS.encode())
    assert after["methods"] == study.NAMES and len(study.NAMES) == 8
    for key in ("first", "answered"):
        old, current = before[key], after[key]
        assert old["contract_sha256"] == current["contract_sha256"] == digest(study.contract(key == "answered"))
        assert old["suite_sha256"] == current["suite_sha256"]
        assert old["status"] == "needs_clarification" and "question" not in old
        assert old["candidates"] == 103 and current["candidates"] == 104
        witness, = current["conditions"]
        assert (witness["path"], witness["line"], witness["function"]) == (study.TARGET, "314", "_critical_path")
        assert witness["collection"] == "edges" and witness["fields"] == "from,to"
    assert before["first"]["predictions"] == 2 and before["first"]["trials"] == 6
    assert before["answered"]["trials"] == 31
    first, result = after["first"], after["answered"]
    assert first["status"] == "needs_clarification" and first["trials"] == 8
    assert first["predictions"] == 4 and first["reproduced"] == 2
    assert first["question"] == {"function": study.FUNCTION, "args": study.contract(True)["examples"][-1]["args"]}
    assert result["status"] == "proposed" and result["trials"] == 3 and result["public_checks"] == "improved_twice"
    verified = result["verification"]
    assert verified["identical"] and verified["status"] == "improved" and verified["path"] == study.TARGET
    assert not verified["regressed"] and verified["preserved"] == 6
    assert verified["fixed"] == after["original_failures"] == [study.NAMES[4], study.NAMES[5]]


def test_cycle_question_needs_one_generated_input_and_no_supplied_choices():
    from evaluation.repository_coding.transfer import portfolio as study

    def report(suffix):
        path = followup.PRIOR.parent / f"portfolio-{suffix}.json"
        return json.loads(path.read_bytes())

    baseline, comparison = report("after"), report("inputs")
    assert comparison["schema"] == "ocelot.transfer.portfolio_inputs.v1" and comparison["budget"] == study.BUDGET == 32
    for k, value in baseline.items():
        if k not in ("schema", "first", "answered", "engine_sha256"):
            assert comparison[k] == value
    cases = comparison["cases"]
    counts = {"none": [], "nearby": [16, 16], "supplied": [2, 2, 1, 1], "complete_pairs": [1, 1, 1, 1]}
    assert set(cases) == set(counts)
    for mode, case in cases.items():
        for stage in ("first", "answered"):
            inputs = study.contract(stage == "answered", mode=mode)
            assert inputs["examples"] == study.contract(stage == "answered")["examples"]
            assert ("questions" in inputs) == (mode == "supplied")
            assert case[stage]["contract_sha256"] == digest(inputs)
            assert case[stage]["candidates"] == 104
            assert case[stage]["conditions"] == baseline[stage]["conditions"]
        first, answered = case["first"], case["answered"]
        assert first["status"] == "needs_clarification" and first["input_counts"] == counts[mode]
        assert first["predictions"] == len(counts[mode])
        assert first["trials"] == 2 + first["reproduced"] + first["predictions"]
        if mode in ("supplied", "complete_pairs"):
            assert first["question"] == baseline["first"]["question"] and first["reproduced"] == 2
        else:
            assert "question" not in first
        if mode == "complete_pairs":
            assert first["patterns"] == [dict(template="0", base="1", argument="1", fields='["from","to"]')]
        else:
            assert not first["patterns"]
        assert not answered["input_counts"] and not answered["patterns"]
        assert answered["status"] == "proposed" and answered["trials"] == 3
        assert answered["verification"] == baseline["answered"]["verification"]


def test_latest_checks_remain_bound_to_references_and_detect_changed_results(tmp_path):
    from evaluation.repository_coding.transfer import compare

    record = json.loads(compare.VALIDATION.read_bytes())
    rows = record["comparisons"]
    assert set(rows) == {"initial", "followup", "guided_sdk", "sdk-test", "studio", "effects", "alignment",
                         "replay", "remaining", "goals", "guard_repair", "reuse"}
    source = json.loads((compare.VALIDATION.parent / "documented-after.json").read_bytes())
    assert record["tools"]["debug_editor_sha256"] == source["engine_sha256"]
    for name, row in rows.items():
        assert row["equal"] and len(row["rerun_sha256"]) == 64
        compare.check(row)
        if name in ("initial", "followup"):
            changed = row["candidate_count_changes"]
            assert len(changed) == 5 and all(c["mode"] == "assisted" and c["before"] != c["after"] for c in changed)
    assert rows["sdk-test"]["snapshots"]["after"] - rows["sdk-test"]["snapshots"]["before"] == 4
    path = tmp_path / "local.json"
    for name in ("studio", "sdk-test"):
        row = rows[name]
        result = json.loads((compare.REPORTS / row["reference"]).read_bytes())
        assert result["patch_sha256"] == record["previews"][name]
        result["engine_sha256"] = "1" * 64
        path.write_text(json.dumps(result))
        compare.check(row, path)
        result["patch_sha256"] = "0" * 64
        path.write_text(json.dumps(result))
        with pytest.raises(ValueError, match="outcome differs"):
            compare.check(row, path)
