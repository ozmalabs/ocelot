"""Observe a local branch in the disposable guest without exporting application values."""
from pathlib import Path
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import suite_checks
from domains.repository_pytest import pytest_checks

guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")


CODE = """\
def process(x, enabled, extra):
    if enabled:
        return x
    return None
"""
CHECKS = """\
import unittest
from lib import process


class Trap:
    def __bool__(self):
        raise AssertionError('unexpected truth test')

    def __repr__(self):
        raise AssertionError('unexpected representation')

    def __eq__(self, y):
        raise AssertionError('unexpected comparison')


class Process(unittest.TestCase):
    def test_mixed(self):
        for v in (None, False, True, -1.2, 0, 7, [], 'local data'):
            self.assertIs(process(v, True, Trap()), v)

    def test_disabled(self):
        self.assertIsNone(process(49, False, Trap()))
"""
QUERY = [{"path": "pkg/lib.py", "line": 2, "names": ["x", "enabled", "extra", "missing"]}]


def probe(checks, **updates):
    return {**dict(suite_sha256=checks.suite_sha256, corpus_sha256=checks.corpus, revision=None, token="x",
                   phase="conditions", watch=QUERY), **updates}


@guest
@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_guest_reports_only_requested_categories(tmp_path, observe):
    file = tmp_path / "test_demo.py"
    file.write_text(CHECKS)
    with observe({"pkg/lib.py": CODE}, [file], python_root="pkg", conditions=True) as checks:
        parent = checks.measure(trace=True)
        assert all("visits" not in t for t in parent["traces"])
        report = checks(probe(checks))
        assert not report["failed"] and report["passed"] == parent["passed"]
        traces = {t["check"].split("test_")[-1]: t["visits"] for t in report["traces"]}
        assert traces["mixed"] == [
            dict(line=2, after=3, shapes=[v, "yes", "other", "unbound"])
            for v in ("none", "no", "yes", "negative", "zero", "positive", "empty", "filled")]
        assert traces["disabled"] == [dict(line=2, after=4, shapes=["positive", "no", "other", "unbound"])]
        assert "local data" not in str(report)


@guest
@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_saturated_site_keeps_coverage_and_other_visits(tmp_path, observe):
    code = """\
from helper import identity
def process(i):
    if i:
        return i
    return identity(i)

def repeat(n):
    for i in range(n):
        process(i + 1)
    return process(0)
"""
    file = tmp_path / "test_loops.py"
    file.write_text("""\
import unittest
import lib

class Loops(unittest.TestCase):
    def test_many(self):
        self.assertEqual(lib.repeat(1000), 0)

    def test_one(self):
        self.assertEqual(lib.repeat(1), 0)
""")
    files = {"lib.py": code, "helper.py": "def identity(i):\n    return i\n"}
    watch = [dict(path="lib.py", line=3, names=["i"]), dict(path="lib.py", line=10, names=["n"])]
    with observe(files, [file], conditions=True) as checks:
        parent = checks.measure(trace=True)
        sample = checks.measure(trace=True, watch=watch)
    for trace in sample["traces"]:
        if trace["path"] == "lib.py":
            visits = trace.pop("visits")
            branch = [v for v in visits if v["line"] == 3]
            assert len(branch) == (9 if trace["check"].endswith("test_many") else 2)
            assert [v for v in visits if v["line"] == 10] == [dict(line=10, after=0, shapes=["positive"])]
        else:
            assert trace["path"] == "helper.py"
            assert "visits" not in trace
    assert sample == parent


def test_silent_guest_failure_reports_the_exit_code(tmp_path, monkeypatch):
    import subprocess
    file = tmp_path / "test_lib.py"
    file.write_text(CHECKS)
    with suite_checks({"lib.py": CODE}, [file], conditions=True) as checks:
        monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: subprocess.CompletedProcess([], 152))
        with pytest.raises(ValueError, match="guest exit 152"):
            checks.guest([], None)


def test_observations_need_validated_scope_and_explicit_permission(tmp_path):
    file = tmp_path / "test_demo.py"
    file.write_text(CHECKS)
    source = {"pkg/lib.py": CODE}
    with suite_checks(source, [file], python_root="pkg") as baseline:
        with pytest.raises(ValueError):
            baseline(probe(baseline))
    with suite_checks(source, [file], python_root="pkg", conditions=True) as checks:
        assert checks.suite_sha256 != baseline.suite_sha256
        for updates in [dict(only=[]), dict(phase="parent"), dict(trace_revision=True), dict(watch=[]),
                        dict(watch=None), dict(watch=QUERY*2)]:
            with pytest.raises(ValueError):
                checks(probe(checks, **updates))
        for change in [dict(path="lib.py"), dict(path="test_demo.py"), dict(line=True), dict(line=40),
                       dict(names=[]), dict(names=["user.x"]), dict(names=["v", "v"]), dict(hidden=True)]:
            with pytest.raises(ValueError):
                checks(probe(checks, watch=[{**QUERY[0], **change}]))
    with pytest.raises(ValueError):
        with suite_checks(source, [file], python_root="pkg", conditions=True, records=True):
            pytest.fail("mixed requests must be rejected")


GATE = """\
def eligible(active, paused):
    if active:
        return 'ready'
    return 'hold'
"""
SUITE = """\
import unittest
from lib import eligible


class Check(unittest.TestCase):
    def test_a(self):
        self.assertEqual(eligible(True, True), 'hold')

    def test_b(self):
        self.assertEqual(eligible(True, False), 'ready')

    def test_c(self):
        self.assertEqual(eligible(False, False), 'hold')
"""


def native_run(tmp_path, source=GATE, suite=SUITE, *, budget=10, observe=suite_checks, conditions=True):
    file = tmp_path / "test_guard.py"
    file.write_text(suite)
    files = {"pkg/lib.py": source}
    with observe(files, [file], python_root="pkg", conditions=conditions) as checks:
        return coding.repair("Hold back paused tasks", files, checks=checks, budget=budget)


def attrs(result, kind):
    return [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == kind]


@guest
@native
@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_contrast_guides_a_real_condition_without_releasing_the_override(tmp_path, observe, capsys):
    from scripts.ocelot_code import explain
    result = native_run(tmp_path, budget=4, observe=observe)
    assert result["status"] == "proposed", result.get("reason")
    file, = result["revisions"]
    assert file["updated"] == GATE.replace("if active:", "if active and not paused:")
    assert result["trials"] == 4
    assert result["public_checks"] == "improved_twice"
    assert attrs(result, "CodeConditionSample")[0]["visits"] == "3"
    contrast, = attrs(result, "CodeConditionTrial")
    assert contrast["fixed"] == contrast["regressed"] == "1"
    assert contrast["revision_sha256"] != file["after"]
    assert attrs(result, "CodeConditionPredicate") == [{"predicate": "not paused"}]
    assert all(n["operation"] != "force_branch" for n in attrs(result, "CodeRepairCandidate"))
    explain(result["native_graph"])
    details = capsys.readouterr().err
    assert "Diagnostic only" in details and "not paused" in details


@guest
@native
@pytest.mark.parametrize("argument, values, expected", [
    ("manual", ("True", "False", "False"), "or manual"),
    ("factor", ("0.2", "0", "-3"), "or factor > 0"),
    ("alias", ("''", "None", "None"), "or alias is not None"),
    ("selected", ("[]", "['a']", "['b']"), "or not selected"),
])
def test_opposite_branch_and_primitive_categories(tmp_path, argument, values, expected):
    source = GATE.replace("paused", argument)
    tests = SUITE.replace("False, False), 'hold'", f"False, {values[2]}), 'hold'")
    tests = tests.replace("True, False), 'ready'", f"False, {values[1]}), 'hold'")
    tests = tests.replace("True, True), 'hold'", f"False, {values[0]}), 'ready'")
    result = native_run(tmp_path, source, tests)
    assert result["status"] == "proposed", result.get("reason")
    assert result["revisions"][0]["updated"] == source.replace("if active:", f"if active {expected}:")


@guest
@native
def test_instrumentation_does_not_run_without_mode_or_budget(tmp_path):
    for options in [dict(conditions=False), dict(budget=3)]:
        result = native_run(tmp_path, **options)
        assert not attrs(result, "CodeConditionSample")
        assert result["trials"] <= options.get("budget", 10)


@guest
@native
def test_one_result_cannot_label_many_or_uncontrolled_visits(tmp_path):
    for tests in [SUITE.replace("self.assertEqual(eligible(True, True)", "eligible(True, False)\n"
                                "        self.assertEqual(eligible(True, True)"),
                  SUITE.replace("True, False), 'ready'", "False, False), 'hold'")]:
        result = native_run(tmp_path, suite=tests)
        assert attrs(result, "CodeConditionSample")
        assert not attrs(result, "CodeConditionTrial")
        assert not attrs(result, "CodeConditionPredicate")


@guest
@native
def test_branch_that_cannot_explain_failure_supplies_no_condition(tmp_path):
    result = native_run(tmp_path, suite=SUITE.replace("True, True), 'hold'", "True, True), 'missing'"))
    assert attrs(result, "CodeConditionTrial")[0]["status"] == "incomplete"
    assert not attrs(result, "CodeConditionPredicate")
    assert not result["patch"]


@guest
@native
def test_tied_predicates_ask_for_one_control_and_survive_restart(tmp_path):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    source = GATE.replace("paused", "paused, late")
    tests = SUITE.replace("True, True)", "True, True, True)").replace(", False)", ", False, False)")
    cases = tmp_path / "test_gate.py"
    cases.write_text(tests)
    files = {"pkg/lib.py": source}
    checkpoint = tmp_path / "questions.save"
    with closing(WorldAdapter(seeds=())) as agent:
        with suite_checks(files, [cases], python_root="pkg", conditions=True) as checks:
            result = agent.repair_code_change("Fix status", files, checks=checks)
        assert result["status"] == "needs_clarification"
        assert not result["patch"]
        question, = attrs(result, "CodeConditionQuestion")
        assert {question["first"], question["second"]} == {"not paused", "not late"}
        assert "pkg/lib.py:2" in result["reason"]
        assert question["original"] == "true"
        agent.save(checkpoint)
    cases.write_text(tests + "\n    def test_late(self):\n        self.assertEqual(eligible(True, False, True), 'ready')\n")
    with closing(WorldAdapter.load(checkpoint)) as agent:
        with suite_checks(files, [cases], python_root="pkg", conditions=True) as checks:
            final = agent.clarify_code_repair(result["request_id"], files, checks=checks)
        assert final["clarifies"] == result["request_id"]
        assert final["revisions"][0]["updated"] == source.replace("if active:", "if active and not paused:")
        assert final["public_checks"] == "improved_twice"


@guest
@native
def test_cli_repair_and_independent_check_on_the_committed_sources(tmp_path, capsys):
    import json
    import subprocess
    from scripts import ocelot_code as cli

    repo = tmp_path / "repo"
    repo.mkdir()
    module = repo / "lib.py"
    module.write_text(GATE)
    tests = repo / "test_gate.py"
    tests.write_text(SUITE)
    for cmd in (["init", "-q"], ["add", "lib.py", "test_gate.py"],
                ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *cmd], check=True)
    saved, verified, proposal = (tmp_path / n for n in ("saved", "verified", "proposal.json"))
    base = ["--root", str(repo), "--file", "lib.py"]
    args = [*base, "--ticket", "Honor paused jobs", "--repair", "--repair-conditions", "--trial-budget", "4",
            "--tests-at", "HEAD", "--repair-suite", "test_gate.py", "--json", "--explain"]
    module.write_text("raise AssertionError('local edits')\n")
    assert cli.main([*args, "--save-session", str(saved)]) == 0
    reply = capsys.readouterr()
    proposal.write_text(reply.out)
    result = json.loads(reply.out)
    assert result["trials"] == 4 and "Diagnostic only" in reply.err
    fresh = tmp_path / "test_hold.py"
    fresh.write_text(SUITE + "\n    def test_both(self):\n        self.assertEqual(eligible(False, True), 'hold')\n")
    assert cli.main([*base, "--verify-suite", str(fresh), "--load-session", str(saved),
                     "--record-checks", str(result["request_id"]), "--proposal-json", str(proposal),
                     "--save-session", str(verified)]) == 0
    checked = json.loads(capsys.readouterr().out)
    assert checked["fixed"] == ["test_hold.Check.test_a"] and checked["preserved"] == 3
    assert "local edits" in module.read_text()
    with pytest.raises(SystemExit):
        cli.main([*args, "--repair-records"])


@guest
@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_relative_order_is_bounded_and_skips_custom_comparisons(tmp_path, observe):
    program = "def report(a, b, c, d, e, f):\n    return 'done'\n"
    suite = tmp_path / "test_observe.py"
    suite.write_text("""import unittest
from lib import report

class Strange(int):
    def __hash__(self):
        raise AssertionError('unexpected hash')
    def __lt__(self, other):
        raise AssertionError('unexpected comparison')
    def __eq__(self, other):
        raise AssertionError('unexpected equality')

class Order(unittest.TestCase):
    def test_order(self):
        self.assertEqual(report(79486, -80.3, 79486.0, Strange(4), False, float('nan')), 'done')
""")
    with observe({"pkg/lib.py": program}, [suite], python_root="pkg", conditions=True) as checks:
        row = checks(probe(checks, watch=[dict(path="pkg/lib.py", line=2, names=list("abcdef"))]))
    assert not row["failed"]
    assert "79486" not in str(row)
    trace, = row["traces"]
    assert trace["visits"] == [dict(line=2, after=0, ranks=[1, 0, 1, None, None, None],
                                    shapes=["positive", "negative", "positive", "other", "no", "other"])]


def examples(names, rows):
    source = GATE.replace("paused", ", ".join(names))
    cases = SUITE.split("    def test_a", 1)[0]
    for i, (values, outcome) in enumerate(rows):
        cases += f"    def test_{i}(self):\n        self.assertEqual(eligible{values}, '{outcome}')\n"
    return source, cases


@guest
@native
@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_compare_two_observed_arguments_including_equal_values(tmp_path, observe):
    rows = [((True, 70, 40), "hold"), ((True, 30, 40), "ready"), ((False, 1, 3), "hold"),
            ((True, 100, 100.0), "ready")]
    source, tests = examples(["amount", "budget"], rows)
    result = native_run(tmp_path, source, tests, budget=4, observe=observe)
    assert result["status"] == "proposed", result.get("reason")
    assert result["revisions"][0]["updated"] == source.replace("if active:", "if active and amount <= budget:")
    assert "ranks" not in str(result["native_graph"])
    assert len(attrs(result, "CodeConditionTrial")) == 1


@guest
@native
def test_equal_values_distinguish_two_competing_comparisons(tmp_path):
    rows = [((True, 78, 40), "hold"), ((True, 38, 40), "ready")]
    answer = native_run(tmp_path, *examples(["amount", "budget"], rows))
    assert not answer["patch"]
    question, = attrs(answer, "CodeConditionQuestion")
    assert {question["first"], question["second"]} == {"amount < budget", "amount <= budget"}


@guest
@native
@pytest.mark.parametrize("old, operator, condition", [
    (True, "and", "(not hidden and published)"),
    (False, "or", "(not hidden and published)"),
])
def test_boolean_factors_both_have_distinguishing_evidence(tmp_path, old, operator, condition):
    rows = [((old, h, p), "ready" if not h and p else "hold") for h in (True, False) for p in (True, False)]
    source, tests = examples(["hidden", "published"], rows)
    result = native_run(tmp_path, source, tests, budget=4)
    assert result["status"] == "proposed", result.get("reason")
    revised = source.replace("if active:", f"if active {operator} {condition}:")
    assert result["revisions"][0]["updated"] == revised
