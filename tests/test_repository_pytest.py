"""Pytest collection and measurement stay inside disposable observers."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains import repository_pytest as observer
from domains.repository_checks import suite_checks
from scripts import ocelot_code as cli

guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")
SOURCE = "def allowed(n, stop):\n    return n < stop\n"
FILES = {"lib/limits.py": SOURCE}
CASES = """import os
import pytest
from limits import allowed

@pytest.mark.parametrize("n, result", [(4, True), (5, False)], ids=["edge", "above"])
def test_boundary(n, result, tmp_path, monkeypatch):
    assert os.getenv("PYTEST_DISABLE_PLUGIN_AUTOLOAD") == "1"
    assert "OCELOT_HOST_ONLY" not in os.environ
    (tmp_path / "case").write_text(str(n))
    monkeypatch.setenv("N", (tmp_path / "case").read_text())
    assert allowed(int(os.environ["N"]), 4) is result
"""
CONTROL = """from limits import allowed

class TestControl:
    def test_lower(self, capsys):
        print("lower")
        assert capsys.readouterr().out == "lower\\n"
        assert allowed(3, 4)
"""
IDS = ["edge.py::test_boundary[edge]", "edge.py::test_boundary[above]", "review.py::TestControl::test_lower"]


@pytest.fixture
def modules(tmp_path):
    first, second = tmp_path / "edge.py", tmp_path / "review.py"
    first.write_text(CASES)
    second.write_text(CONTROL)
    return [first, second]


def test_runtime_is_frozen_separately_and_conflicts_are_rejected(monkeypatch, modules):
    runtime = observer.framework()
    assert "pytest/__init__.py" in runtime and "py.py" in runtime
    assert all(p.endswith(".py") for p in runtime)
    with observer.pytest_checks(FILES, modules, python_root="lib") as pytest_obs:
        assert pytest_obs.names is None
        assert not (pytest_obs.root / "pytest").exists()
        assert (pytest_obs.framework_dir / "pytest" / "__init__.py").is_file()
        checksum = pytest_obs.suite_sha256
    assert not pytest_obs.framework_dir.exists()
    with suite_checks(FILES, modules, python_root="lib") as unit:
        assert unit.suite_sha256 != checksum
    runtime["pytest/__init__.py"] += "\n"
    monkeypatch.setattr(observer, "framework", lambda: runtime)
    with observer.pytest_checks(FILES, modules, python_root="lib") as revised:
        assert revised.suite_sha256 != checksum
    for prefix in ["py.py", "pytest.py", "pluggy/__init__.py"]:
        with pytest.raises(ValueError, match="shadow"), observer.pytest_checks(
                {**FILES, "lib/" + prefix: ""}, modules, python_root="lib"):
            pytest.fail("conflicting runtime")
    runtime["../outside.py"] = ""
    with pytest.raises(ValueError, match="runtime path"), observer.pytest_checks(FILES, modules, python_root="lib"):
        pytest.fail("invalid runtime")


def test_missing_installation_does_not_trigger_a_download(monkeypatch):
    def missing(name):
        raise observer.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(observer.metadata, "distribution", missing)
    with pytest.raises(ValueError, match="install pytest"):
        observer.framework()


@guest
def test_observes_explicit_files_with_fixtures_and_parameter_ids(monkeypatch, modules):
    monkeypatch.setenv("OCELOT_HOST_ONLY", "value")
    files = {**FILES, "lib/conftest.py": "raise ValueError('project hooks')",
             "lib/test_unrequested.py": "raise ValueError('unsolicited collection')"}
    with observer.pytest_checks(files, modules, python_root="lib") as checks:
        parent = checks.run(None)
        assert checks.names == IDS
        assert parent["failed"] == IDS[:1] and parent["passed"] == IDS[1:]
        assert set(parent["diagnostics"]) == {IDS[0]}
        assert parent["diagnostics"][IDS[0]].startswith("AssertionError: ")
        assert parent["traces"] == [
            {"path": "lib/limits.py", "check": k, "lines": [2], "frames": []} for k in IDS]
        modules[0].unlink()
        changed = checks.run({"path": "lib/limits.py", "updated": SOURCE.replace("<", "<=")})
        assert changed == {"passed": IDS, "failed": [], "diagnostics": {}, "traces": []}


@guest
def test_failing_call_tracks_exception_frames(modules):
    with observer.pytest_checks({"limits.py": "def allowed(n, stop):\n    raise LookupError(n)\n"}, modules) as obs:
        parent = obs.run(None)
        assert parent["failed"] == IDS and not parent["passed"]
        assert all(row["frames"] == [2] for row in parent["traces"])
        assert parent["diagnostics"][IDS[0]] == "LookupError: 4"


@guest
@pytest.mark.parametrize("body", [
    "uncollected = 1",
    "raise RuntimeError('import')",
    "def test_missing(undeclared): pass",
    "def test_skipped(): pytest.skip()",
    "@pytest.mark.xfail\ndef test_expected(): assert False",
    "@pytest.mark.xfail\ndef test_unexpected(): pass",
    "@pytest.mark.xfail(strict=True)\ndef test_unexpected(): pass",
    "@pytest.fixture\ndef f():\n    yield\n    raise RuntimeError()\ndef test_t(f): pass",
    "@pytest.mark.parametrize('i', range(129))\ndef test_t(i): pass",
])
def test_incomplete_or_unsupported_runs_give_no_evidence(modules, body):
    modules[0].write_text("import pytest\n" + body + "\n")
    with observer.pytest_checks(FILES, modules, python_root="lib") as checks, pytest.raises(ValueError):
        checks.run(None)


@guest
def test_dropped_parameter_and_missing_fixture_cannot_justify_a_candidate(modules):
    modules[0].write_text("""from limits import allowed
import pytest

@pytest.mark.parametrize("n", [3] if allowed(4, 4) else [3, 4])
def test_cut(n):
    assert allowed(n, 4)
""")
    with observer.pytest_checks(FILES, modules, python_root="lib") as checks:
        assert checks.run(None)["failed"] == ["edge.py::test_cut[4]"]
        result = checks.run({"path": "lib/limits.py", "updated": SOURCE.replace("<", "<=")})
        assert result["invalid"] and result["passed"] == result["failed"] == []
        assert checks.run({"path": "lib/limits.py", "updated": ""})["invalid"]


@pytest.mark.parametrize("flags", [
    ["--repair-pytest", "a.py", "--ticket", "task"],
    ["--repair", "--ticket", "task", "--repair-pytest", "a.py", "--repair-suite", "b.py"],
    ["--repair", "--ticket", "task", "--repair-pytest", "a.py", "--repair-test", "a.B.test"],
    ["--repair", "--ticket", "task", "--repair-pytest", "a.py", "--repair-control", "a.B.test"],
    ["--verify-pytest", "a.py", "--proposal-json", "p", "--verify-test", "a.B.test"],
    ["--verify-pytest", "a.py", "--proposal-json", "p", "--verify-suite", "b.py"],
    ["--verify-pytest", "a.py", "--proposal-json", "p", "--verify-test-file", "b.py"],
    ["--verify-pytest", "a.py", "--record-checks", "1", "--load-session", "s", "--save-session", "v"],
])
def test_requires_explicit_unmixed_selection(flags):
    with pytest.raises(SystemExit) as exc:
        cli.main(flags)
    assert exc.value.code == 2


@guest
@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
def test_saved_proposal_is_reviewed_again_with_all_pytest_cases(tmp_path, modules, capsys, monkeypatch):
    root = tmp_path / "repo"
    tracked = root / "lib/limits.py"
    tracked.parent.mkdir(parents=True)
    tracked.write_text(SOURCE)
    for args in (["init", "-q"], ["add", "lib/limits.py"],
                 ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                  "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", root, *args], check=True)
    old, new, answer = (tmp_path / name for name in ("original", "verified", "answer.json"))
    base = ["--root", str(root), "--python-root", "lib"]
    assert cli.main([*base, "--ticket", "Include the upper limit", "--repair", "--trial-budget", "8",
                     "--repair-pytest", str(modules[0]), "--repair-pytest", str(modules[1]),
                     "--save-session", str(old), "--json"]) == 0
    answer.write_text(capsys.readouterr().out)
    result = json.loads(answer.read_bytes())
    assert result["public_checks"] == "improved_twice"
    assert result["revisions"][0]["updated"] == SOURCE.replace("<", "<=")
    install = observer.framework
    calls = []

    def runtime():
        calls.append("installed")
        return install()

    monkeypatch.setattr(observer, "framework", runtime)
    assert cli.main([*base, "--record-checks", str(result["request_id"]), "--load-session", str(old),
                     "--proposal-json", str(answer), "--verify-pytest", str(modules[0]),
                     "--verify-pytest", str(modules[1]), "--save-session", str(new)]) == 0
    comparison = json.loads(capsys.readouterr().out)
    assert comparison["fixed"] == IDS[:1] and comparison["preserved"] == 2
    assert comparison["observations"]["candidate"]["passed"] == IDS
    assert calls == ["installed"] and new.is_file() and tracked.read_text() == SOURCE
