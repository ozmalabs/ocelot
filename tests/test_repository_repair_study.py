"""Protocol tests use invented inputs only. No benchmark download or guest runtime."""
import json
from types import SimpleNamespace
import unittest

import pytest

from evaluation.repository_coding.repair import development, fixtures, grade, guest, seal, select_cases


def fake(n=1):
    return {
        "instance_id": f"django__django-{n}", "problem_statement": f"make sample {n} inclusive",
        "base_commit": f"{n:040x}",
        "patch": ("diff --git a/django/lib.py b/django/lib.py\n--- a/django/lib.py\n+++ b/django/lib.py\n"
                  "@@ -1 +1 @@\n-return a < b\n+return a <= b\n"),
        "test_patch": "diff --git a/tests/app/tests.py b/tests/app/tests.py\n",
        "FAIL_TO_PASS": ["edge"], "PASS_TO_PASS": ["inside", "outside"],
    }


def test_selection_is_deterministic_and_separates_editor_visible_files(tmp_path, monkeypatch):
    rows = [fake(n) for n in range(1, 21)]
    chosen, audit = select_cases.select(rows)
    assert select_cases.select(rows[::-1]) == (chosen, audit)
    assert len(chosen) == len(audit) == 10
    next_cases, log = select_cases.cohort(rows, 10)
    assert len(next_cases) == 10 and not any(case in chosen for case in next_cases)
    assert sum(item["reason"] == "previous_cohort" for item in log) == 10
    assert select_cases.cohort(rows[::-1], 10) == (next_cases, log)
    monkeypatch.setattr(select_cases, "rows", lambda _: rows)
    folder = tmp_path / "tickets"
    select_cases.prepare(None, folder)
    public = list(fixtures.public(folder))
    assert [row["id"] for row, _ in public] == [row["instance_id"] for row in chosen]
    assert [text for _, text in public] == [row["problem_statement"] for row in chosen]
    assert all(set(row) == {"id", "base", "issue_sha256"} for row, _ in public)
    with pytest.raises(ValueError, match="exposed sample"):
        development.exposed(folder)
    assert len(list(folder.iterdir())) == 11
    with pytest.raises(FileExistsError):
        select_cases.prepare(None, folder)
    next(folder.glob("*.txt")).write_text("changed")
    with pytest.raises(ValueError, match="ticket bytes"):
        list(fixtures.public(folder))


def test_replay_cannot_silently_relax_controls():
    sample = dict(id="sample", controls_valid=False, fail_to_pass=2, pass_to_pass=3, suite_sha256="b" * 64,
                  parent={"fixed": 1}, reference={"fixed": 2})
    development.verify_controls(sample, {**sample, "runs": {}})
    for key in sample:
        with pytest.raises(ValueError, match=key):
            development.verify_controls(sample, {**sample, key: "changed"})


def test_out_of_scope_entries_do_not_pass_selection():
    case = fake()
    assert select_cases.exclusion(case) is None
    for patch in [case["patch"] * 2, case["patch"] + "+second\n",
                  case["patch"].replace("django/lib", "django/contrib/admin/lib"),
                  case["patch"].replace("+return a <= b", "+# no change")]:
        assert select_cases.exclusion({**case, "patch": patch})
    for field, value in (("test_patch", case["test_patch"].replace("tests/app", "django/app")),
                         ("problem_statement", " "), ("FAIL_TO_PASS", []), ("PASS_TO_PASS", [])):
        assert select_cases.exclusion({**case, field: value})


def test_unique_discovery_includes_docstrings_and_rejects_alias_collisions():
    class Group(unittest.TestCase):
        def test_one(self):
            """An old test case."""

        def test_two(self):
            """Another test case."""

    one, two = Group("test_one"), Group("test_two")
    suite = unittest.TestSuite([unittest.TestSuite([two]), one])
    chosen, mapping = guest.requested(suite, ["An old test case.", str(two)])
    assert list(chosen) == [one, two]
    assert mapping == {one.id(): "An old test case.", two.id(): str(two)}
    with pytest.raises(ValueError, match="same check"):
        guest.requested(suite, ["An old test case.", one.id()])
    with pytest.raises(ValueError, match="matched 0"):
        guest.requested(suite, ["unknown"])
    with pytest.raises(ValueError, match="matched 2"):
        guest.requested(unittest.TestSuite([one, one]), [one.id()])


def test_patch_must_apply_to_the_returned_bytes(tmp_path):
    path = "django/lib.py"
    old, new = "return a < b\n", "return a <= b\n"
    revision = dict(path=path, before=fixtures.sha(old.encode()), after=fixtures.sha(new.encode()), updated=new)
    diff = fake()["patch"].split("\n", 1)[1]
    answer = dict(status="proposed", patch=diff, revisions=[revision])
    assert grade.proposal({path: old}, answer, tmp_path) == revision
    with pytest.raises(ValueError, match="displayed"):
        grade.proposal({path: old}, {**answer, "patch": diff.replace("<=", ">")}, tmp_path)
    with pytest.raises(ValueError, match="refusal"):
        grade.proposal({path: old}, {**answer, "status": "needs_clarification"}, tmp_path)


def test_hidden_controls_and_a_complete_inventory_are_required():
    case = fake()
    data = dict(passed=["inside", "outside", "edge"], failed=[], skipped=[],
                methods={key: key for key in ("inside", "outside", "edge")})
    tests = SimpleNamespace(measure=lambda _: data)
    good, _ = grade.measure(tests, case)
    assert grade.valid(good, case, False) and not grade.valid(good, case, True)
    data.update(passed=["inside", "outside"], failed=["edge"])
    before, _ = grade.measure(tests, case)
    assert grade.valid(before, case, True) and not grade.valid(before, case, False)
    for counts in ({"passed": ["edge", "inside"], "failed": ["outside"]},
                   {"passed": ["edge", "inside"], "failed": [], "skipped": ["outside"]}):
        data.update(counts)
        measured, _ = grade.measure(tests, case)
        assert not grade.valid(measured, case, False)


def test_sealed_first_answer_cannot_be_replaced_or_reused_on_other_inputs(tmp_path):
    row = {"id": "example", "base": "f" * 40}
    config = {"mode": "ticket"}
    result = dict(milliseconds=1, answer={"status": "needs_clarification"})
    saved = dict(input=row, runs={"ticket": result}, config_sha256=seal.hashed(config))
    path = tmp_path / "example.json"
    digest = fixtures.write(path, saved)
    snapshot = {"input": row, "record_sha256": digest, "results": {"ticket": seal.summarize(result)}}
    fixtures.write(tmp_path / "seal.json", dict(config=config, cases=[snapshot]))
    assert seal.sealed(tmp_path, "ticket", [row])[1][row["id"]] == saved
    with pytest.raises(ValueError, match="wrong input"):
        seal.sealed(tmp_path, "assisted", [row])
    with pytest.raises(FileExistsError):
        fixtures.write(path, saved)
    path.write_text(json.dumps({**saved, "runs": {}}))
    with pytest.raises(ValueError, match="changed"):
        seal.sealed(tmp_path, "ticket", [row])


def test_a_subtest_error_belongs_to_its_method_and_ambiguous_passes_require_every_method():
    class Group(unittest.TestCase):
        def test_one(self):
            """A repeated description."""
            with self.subTest(column=1):
                self.fail("inside")

        def test_two(self):
            """A repeated description."""

    one, two = Group("test_one"), Group("test_two")
    outcome = unittest.TestResult()
    one.run(outcome)
    assert outcome.testsRun == 1 and not outcome.wasSuccessful()
    assert guest.method_id(outcome.failures[0][0]) == one.id()
    suite = unittest.TestSuite([one, two])
    with pytest.raises(ValueError, match="matched 2"):
        guest.requested(suite, ["A repeated description."])
    chosen, mapping = guest.requested(suite, ["A repeated description."], all_descriptions=True)
    assert list(chosen) == [one, two]
    assert set(mapping) == {one.id(), two.id()}


def test_empty_module_pseudo_line_is_not_evidence():
    from domains.repository_checks import observed_lines

    def trace(path, lines):
        return dict(path=path, lines=lines, frames=[])

    original = [trace("a.py", [1]), trace("b.py", [1]), trace("a.py", [2]), trace("unknown.py", [1])]
    assert observed_lines({"a.py": "", "b.py": "\n"}, original) == original[1:]


def paired_sessions():
    from evaluation.repository_coding.repair import timing

    tasks = [f"{n:064x}" for n in range(10)]
    plan = timing.allocate(tasks, 157, "ticket", "a" * 64)
    assert timing.allocate(tasks[::-1], 157, "ticket", "a" * 64) == plan
    digest = seal.hashed(plan)
    sheet = timing.blank_sheet(plan, digest)
    for row in sheet["sessions"]:
        start = (row["position"] - 1) * 100
        tool = row["condition"] == "ticket"
        durations = dict.fromkeys(timing.PHASES, 2 if tool else 3)
        row.update(start=start, finish=start + sum(durations.values()), seconds=durations,
                   first="withheld" if tool else "manual", final="accepted")
    return plan, digest, sheet


def test_timing_counts_refusals_and_requires_matching_completion():
    from evaluation.repository_coding.repair import timing

    plan, digest, sheet = paired_sessions()
    for i in range(0, 20, 4):
        block = sheet["sessions"][i:i + 4]
        assert {(r["person"], r["condition"]) for r in block} == {
            (p, arm) for p in "AB" for arm in ("manual", "ticket")}
        assert block[0]["task"] == block[1]["task"] != block[2]["task"] == block[3]["task"]
    data = timing.score(plan, digest, sheet)
    assert data["totals"]["ticket"]["first"]["withheld"] == 10
    assert data["manual_minus_tool_seconds"] == 10 * len(timing.PHASES)
    for outcome in ("regression", "unresolved"):
        sheet["sessions"][3]["final"] = outcome
        report = timing.score(plan, digest, sheet)
        assert not report["comparable_completion"] and report["manual_minus_tool_seconds"] is None
        assert report["paired_seconds"] == data["paired_seconds"]


def test_timing_rejects_lost_reordered_parallel_and_unaccounted_work():
    from evaluation.repository_coding.repair import timing

    for invalid in ("missing", "renamed", "overlap", "omitted time", "unreviewed", "other plan", "reassigned"):
        plan, digest, sheet = paired_sessions()
        first = sheet["sessions"][0]
        if invalid == "missing":
            sheet["sessions"].pop()
        elif invalid == "renamed":
            first["task"] = "different"
        elif invalid == "overlap":
            sheet["sessions"][2].update(start=first["start"], finish=first["finish"], seconds=first["seconds"])
        elif invalid == "omitted time":
            first["seconds"]["waiting"] = 0
        elif invalid == "unreviewed":
            first["final"] = None
        elif invalid == "other plan":
            digest = "0" * 64
        elif invalid == "reassigned":
            plan["assignments"][0]["condition"] = "unknown"
        with pytest.raises(ValueError):
            timing.score(plan, digest, sheet)


def test_supplementary_label_needs_a_unique_changed_test(tmp_path):
    from evaluation.repository_coding.repair.compatibility import changed_test

    path = tmp_path / "tests/demo/test_basic.py"
    path.parent.mkdir(parents=True)
    path.write_text("class Cases:\n    def test_alpha(self):\n        assert True\n"
                    "    def test_beta(self):\n        assert False\n")
    patch = ("+++ b/tests/demo/test_basic.py\n@@ -2,3 +2,3 @@\n     def test_alpha(self):\n"
             "-        pass\n+        assert True\n     def test_beta(self):\n")
    assert changed_test(tmp_path, patch) == "demo.test_basic.Cases.test_alpha"
    with pytest.raises(ValueError, match="unique owner"):
        changed_test(tmp_path, patch + "+        assert False\n")
    with pytest.raises(ValueError, match="single patched"):
        changed_test(tmp_path, patch + patch)
