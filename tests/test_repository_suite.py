"""Explicit file-based unittest observation on disposable snapshots."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import SuiteChecks, suite_checks, unittest_checks, verify_proposal
from scripts import ocelot_code as cli


guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
SOURCE = "def within(n, limit):\n    return n < limit\n"
SOURCES = {"lib/gate.py": SOURCE}
BOUNDARY = """import unittest
from gate import within

class Boundary(unittest.TestCase):
    def test_equal(self):
        self.assertTrue(within(4, 4))

    def test_above(self):
        self.assertFalse(within(5, 4))
"""
SECOND = """from edge import Boundary
import unittest
from gate import within

class Mixin:
    def test_below(self):
        self.assertTrue(within(3, 4))

class More(Mixin, unittest.TestCase):
    pass
"""
NAMES = ["edge.Boundary.test_above", "edge.Boundary.test_equal", "other.More.test_below"]


@pytest.fixture
def modules(tmp_path):
    a, b = tmp_path / "edge.py", tmp_path / "other.py"
    a.write_text(BOUNDARY)
    b.write_text(SECOND)
    return [a, b]


def test_suite_pins_inputs_and_order_and_never_imports_in_the_host(modules):
    modules[0].write_text("raise AssertionError('must stay inside the guest')\n")
    with suite_checks(SOURCES, modules, python_root="lib") as first:
        assert first.names is None
        with suite_checks(SOURCES, modules[::-1], python_root="lib") as second:
            assert second.suite_sha256 != first.suite_sha256
        with suite_checks({"gate.py": SOURCE}, modules) as top:
            assert top.suite_sha256 != first.suite_sha256
        modules[0].write_text(BOUNDARY)
        assert (first.root / "edge.py").read_text().startswith("raise")
        with suite_checks(SOURCES, modules, python_root="lib") as edited:
            assert edited.suite_sha256 != first.suite_sha256
    assert not first.root.exists()


def test_selection_must_be_explicit_regular_unique_and_separate(modules, tmp_path):
    links = tmp_path / "alias.py"
    links.symlink_to(modules[0])
    for inputs in ([], [links], [modules[0], modules[0]], [tmp_path / "sys.py"],
                   [tmp_path / "__init__.py"], [tmp_path / "bad-name.py"], [tmp_path / "gate.py"]):
        with pytest.raises(ValueError), suite_checks(SOURCES, inputs, python_root="lib"):
            pytest.fail("unsafe selection")
    with pytest.raises(ValueError), unittest_checks(SOURCES, NAMES[:1], test_files=modules, python_root="lib"):
        pytest.fail("named method selection still requires every file to be used")


@guest
def test_same_outcomes_and_line_hits_as_named_checks_across_repeated_calls(modules):
    with suite_checks(SOURCES, modules, python_root="lib") as checks:
        parent = checks.run(None)
        assert checks.names == NAMES
        assert parent["failed"] == NAMES[1:2] and parent["passed"] == NAMES[::2]
        assert [(t["check"], t["path"], t["lines"]) for t in parent["traces"]] == [
            (key, "lib/gate.py", [2]) for key in NAMES]
        assert set(parent["diagnostics"]) == {NAMES[1]}
        revised = checks.run({"path": "lib/gate.py", "updated": SOURCE.replace("<", "<=")})
        assert revised == {"passed": NAMES, "failed": [], "diagnostics": {}, "traces": []}
    with unittest_checks(SOURCES, NAMES, test_files=modules, python_root="lib") as named:
        assert named.run(None) == parent


@guest
@pytest.mark.parametrize("fallback", [False, True])
def test_line_and_exception_locations_are_independent_for_each_method(modules, fallback):
    production = "def within(n, limit):\n    for i in range(n):\n        assert i < 2\n    return n < limit\n"
    if fallback:
        modules[0].write_text("import sys\nsys.monitoring = None\n" + BOUNDARY)
    with suite_checks({"gate.py": production}, modules) as checks:
        result = checks.run(None)
        assert result["failed"] == NAMES and not result["passed"]
        assert result["traces"] == [
            {"check": k, "path": "gate.py", "lines": [2, 3], "frames": [3]} for k in NAMES]
        assert all(v.startswith("AssertionError") for v in result["diagnostics"].values())


@guest
def test_module_and_class_fixtures_run_once_and_subtests_belong_to_the_method(modules):
    modules[0].write_text("""import unittest
from gate import within
events = []
def setUpModule():
    events.append("module")

class Checks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        events.append("class")

    def test_first(self):
        events.append("first")
        for n in [2, 3, 4]:
            with self.subTest(n=n):
                self.assertTrue(within(n, 2))

    def test_second(self):
        self.assertEqual(events, ["module", "class", "first"])
""")
    with suite_checks(SOURCES, modules[:1], python_root="lib") as checks:
        result = checks.run(None)
        assert result["passed"] == ["edge.Checks.test_second"]
        assert result["failed"] == ["edge.Checks.test_first"]
        assert len(result["diagnostics"]) == 1 and len(result["traces"]) == 1


@guest
@pytest.mark.parametrize("extra,message", [
    ("", "no local"),
    ("from unittest import TestCase\n", "no local"),
    (BOUNDARY + "\nload_tests = None\n", "load_tests"),
    (BOUNDARY + "\nAlias = Boundary\n", "distinct"),
    (BOUNDARY + "\ndef setUpModule(): raise RuntimeError()\n", "fixture"),
    (BOUNDARY + "\ndef tearDownModule(): raise RuntimeError()\n", "fixture"),
    (BOUNDARY + "\n    @unittest.skip('later')\n    def test_skip(self): pass\n", "normal"),
    (BOUNDARY + "\n    @unittest.expectedFailure\n    def test_x(self): self.fail()\n", "normal"),
    (BOUNDARY + "\n    @unittest.expectedFailure\n    def test_x(self): pass\n", "normal"),
    (BOUNDARY + "\nfor i in range(127): setattr(Boundary, 'test' + str(i), lambda s: None)\n", "128"),
])
def test_incomplete_or_ambiguous_collections_supply_no_evidence(modules, extra, message):
    modules[1].write_text(extra)
    with suite_checks(SOURCES, modules, python_root="lib") as checks, pytest.raises(ValueError, match=message):
        checks.run(None)


@guest
def test_candidate_cannot_change_the_selected_inventory(modules):
    modules[0].write_text(BOUNDARY + "\nif within(4, 4): del Boundary.test_equal\n")
    with suite_checks(SOURCES, modules, python_root="lib") as checks:
        assert checks.run(None)["failed"] == [NAMES[1]]
        changed = checks.run({"path": "lib/gate.py", "updated": SOURCE.replace("<", "<=")})
        assert changed["invalid"] and not changed["passed"] and not changed["failed"]
        assert checks.names == NAMES
        broken = checks.run({"path": "lib/gate.py", "updated": "syntax error"})
        assert broken["invalid"] and not broken["passed"]


@pytest.mark.parametrize("flags", [
    ["--repair-suite", "a.py", "--ticket", "task"],
    ["--repair", "--ticket", "task", "--repair-suite", "a.py", "--repair-test", "m.C.test"],
    ["--repair", "--ticket", "task", "--repair-suite", "a.py", "--repair-examples", "x.json"],
    ["--repair", "--ticket", "task", "--repair-suite", "a.py", "--repair-control", "m.C.test"],
    ["--repair", "--ticket", "task", "--repair-suite", "a.py", "--repair-test-file", "b.py"],
    ["--verify-suite", "a.py"],
    ["--verify-suite", "a.py", "--proposal-json", "p.json", "--verify-test", "m.C.test"],
    ["--verify-suite", "a.py", "--proposal-json", "p.json", "--verify-test-file", "b.py"],
    ["--verify-suite", "a.py", "--proposal-json", "p.json", "--verify-examples", "x.json"],
])
def test_file_selection_does_not_enable_unrequested_execution(flags):
    with pytest.raises(SystemExit) as exc:
        cli.main(flags)
    assert exc.value.code == 2


@guest
@native
def test_cli_repairs_a_commit_then_reloads_and_verifies_in_a_new_session(modules, tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "snapshot"
    gate = repo / "lib" / "gate.py"
    gate.parent.mkdir(parents=True)
    gate.write_text(SOURCE)
    for cmd in (["init", "-q"], ["add", "lib/gate.py"],
                ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *cmd], check=True)
    saved, verified, proposal = (tmp_path / n for n in ("saved", "verified", "proposal.json"))
    args = ["--root", str(repo), "--python-root", "lib", "--file", "lib/gate.py"]
    gate.write_text("raise AssertionError('local changes')\n")
    assert cli.main([*args, "--ticket", "Include the upper limit", "--repair", "--trial-budget", "8",
                     "--repair-suite", str(modules[0]), "--repair-suite", str(modules[1]), "--json",
                     "--explain", "--save-session", str(saved)]) == 0
    reply = capsys.readouterr()
    assert "Parent had 2 passing and 1 failing" in reply.err
    answer = json.loads(reply.out)
    assert answer["public_checks"] == "improved_twice"
    assert answer["revisions"][0]["updated"] == SOURCE.replace("<", "<=")
    assert answer["files"] == 1
    proposal.write_text(reply.out)
    original = saved.read_bytes()
    assert cli.main([*args, "--verify-suite", str(modules[0]), "--verify-suite", str(modules[1]),
                     "--load-session", str(saved), "--record-checks", str(answer["request_id"]),
                     "--proposal-json", str(proposal), "--save-session", str(verified)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["fixed"] == NAMES[1:2] and report["preserved"] == 2
    assert report["observations"]["candidate"]["passed"] == NAMES
    assert report["observations"]["parent"]["failed"] == NAMES[1:2]
    assert saved.read_bytes() == original and "local changes" in gate.read_text()
    with closing(WorldAdapter.load(verified)) as world:
        assert coding.activity(world)["reported_comparisons"]["improved"] == 1


@guest
@native
def test_review_pins_file_bytes_once_for_both_runs_and_rejects_inventory_drift(modules, monkeypatch):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world:
        answer = world.repair_code_change("Replace `n < limit` with `n <= limit`.", SOURCES)
        args = world, answer["request_id"], answer, SOURCES
        options = dict(suite_files=modules, python_root="lib")
        with pytest.raises(ValueError, match="either"):
            verify_proposal(*args, NAMES, **options)
        with pytest.raises(ValueError, match="either"):
            verify_proposal(*args, examples={}, **options)
        modules[0].write_text(BOUNDARY + "\nif within(4, 4): del Boundary.test_equal\n")
        with pytest.raises(ValueError, match="same checks"):
            verify_proposal(*args, **options)
        assert coding.activity(world)["without_reported_checks"] == 1
        modules[0].write_text(BOUNDARY)
        measure = SuiteChecks.measure

        def replace_file(self):
            result = measure(self)
            modules[0].write_text("raise RuntimeError('file replaced')\n")
            return result

        monkeypatch.setattr(SuiteChecks, "measure", replace_file)
        report = verify_proposal(*args, **options)
        assert report["status"] == "improved" and report["preserved"] == 2


@guest
def test_return_after_a_loop_with_and_without_break(tmp_path):
    source = """\
def collect(items):
    for other in [1]:
        items = list(reversed(items))
        if not items:
            break
    return items
"""
    tests = tmp_path / "test_return.py"
    tests.write_text("""\
from unittest import TestCase
from seq import collect

class Results(TestCase):
    def test_break(self):
        self.assertEqual(collect([]), [])

    def test_done(self):
        self.assertEqual(collect([1, 2]), [2, 1])

    def test_repeat(self):
        self.assertEqual(collect([3]), [3])

    def test_throw(self):
        with self.assertRaises(TypeError):
            collect(None)
""")
    files = {"seq.py": source}
    expected = {"test_break": [2, 3, 4, 5, 6], "test_done": [2, 3, 4, 6],
                "test_repeat": [2, 3, 4, 6], "test_throw": [2, 3]}
    names = ["test_return.Results." + case for case in expected]

    def visits(checks):
        row = checks.run(None)
        assert not row["failed"]
        return {v["check"].rsplit(".", 1)[-1]: v["lines"] for v in row["traces"] if v["path"] == "seq.py"}

    with suite_checks(files, [tests]) as monitored:
        assert visits(monitored) == expected
    with unittest_checks(files, names, test_files=[tests]) as named:
        assert visits(named) == expected
