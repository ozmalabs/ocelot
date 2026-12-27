"""Supplying trusted tests and letting the editor inspect them are separate choices."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, suite_checks
from domains.repository_pytest import pytest_checks
from scripts import ocelot_code as cli

guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")

SOURCE = """def accept(item):
    if (item['group'] != 'park'
            or item.get('shape') != 'circle'
            or item.get('size') != 7):
        raise ValueError('bad map key')
    return item
"""
SOURCES = {"src/legend.py": SOURCE}
SAMPLE = "point = {'group': 'park', 'shape': 'square', 'size': 7}\n"
TESTS = """import unittest
from legend import accept
# arbitrary fixture comments stay out of the graph
""" + SAMPLE + """
class Legend(unittest.TestCase):
    def test_current(self):
        self.assertEqual(accept(point), point)

    def test_wrong_shape(self):
        with self.assertRaisesRegex(ValueError, 'bad map key'):
            accept(dict(point, shape='triangle'))
"""


@pytest.fixture
def cases(tmp_path):
    file = tmp_path / "test_legend.py"
    file.write_text(TESTS)
    return file


@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_reading_examples_is_explicit_and_pins_the_same_bytes_as_execution(cases, observe):
    with observe(SOURCES, [cases], python_root="src") as checks:
        assert checks.records is None
        digest = checks.suite_sha256
    with pytest.raises(ValueError, match="boolean"), observe(SOURCES, [cases], python_root="src", records="no"):
        pytest.fail("ambiguous opt-in")
    with observe(SOURCES, [cases], python_root="src", records=True) as checks:
        cases.write_text("raise AssertionError()\n")
        assert checks.suite_sha256 == digest
        assert checks.records == {cases.name: TESTS}
        assert (checks.root / cases.name).read_text() == TESTS
        with pytest.raises(TypeError):
            checks.records[cases.name] = ""


@pytest.mark.parametrize("options", [
    [],
    ["--repair-test", "t.C.test_point"],
    ["--repair-examples", "examples.json"],
    ["--load-session", "history", "--repair-from", "1", "--repair-suite", "t.py"],
    ["--load-session", "history", "--repair-from", "1", "--repair-pytest", "t.py"],
])
def test_reading_examples_requires_a_full_file_suite(options, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["--ticket", "Match current keys", "--repair", "--repair-records", *options])
    assert error.value.code == 2
    assert "--repair-records needs" in capsys.readouterr().err


@native
@guest
def test_conflicting_file_can_only_withhold_the_change(cases, tmp_path):
    competing = tmp_path / "test_control.py"
    competing.write_text(TESTS.replace("square", "circle").replace("accept(point)", "dict(point)"))
    with suite_checks(SOURCES, [cases, competing], python_root="src", records=True) as checks:
        result = coding.repair("Match current keys", SOURCES, checks=checks)
        assert result["status"] == "needs_clarification" and result["trials"] == 0
        assert not result["revisions"] and not result["patch"]


@native
@guest
@pytest.mark.parametrize("style", ["suite", "pytest"])
@pytest.mark.parametrize("tracked", [False, True])
def test_record_edit_explains_one_replacement_and_survives_review(cases, tmp_path, capsys, style, tracked):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "work"
    source = repo / "src/legend.py"
    source.parent.mkdir(parents=True)
    source.write_text(SOURCE)

    def git(*cmd):
        return subprocess.check_output(
            ["git", "-C", repo, "-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
             "-c", "commit.gpgsign=false", *cmd], text=True).strip()

    git("init", "-q")
    suite = source.with_name(cases.name)
    if tracked:
        suite.write_text("raise AssertionError('old tests')\n")
    git("add", "src")
    git("commit", "-qm", "parent")
    parent = git("rev-parse", "HEAD")
    common = ["--root", str(repo), "--python-root", "src"]
    selected = str(cases)
    if tracked:
        suite.write_text(TESTS)
        source.write_text("raise AssertionError('wrong source revision')\n")
        git("commit", "-qam", "changed")
        child = git("rev-parse", "HEAD")
        suite.write_text("raise AssertionError('working directory tests')\n")
        common += ["--tests-at", child]
        selected = "src/" + suite.name
    initial = source.read_bytes()
    saved, reply, review = (tmp_path / name for name in ("saved", "reply.json", "review"))
    assert cli.main([*common, "--revision", parent, "--ticket", "Match current keys", "--repair",
                     f"--repair-{style}", selected, "--repair-records", "--trial-budget", "2", "--save-session", str(saved),
                     "--json", "--explain"]) == 0
    raw = capsys.readouterr()
    assert "Compare item.shape with test_legend.py:4" in raw.err
    assert "arbitrary fixture comments" not in raw.out
    answer = json.loads(raw.out)
    assert answer["commit"] == parent and answer["corpus_sha256"] == corpus_id(SOURCES)
    if tracked:
        assert answer["test_commit"] == child and answer["separated_tests"] == answer["test_files"] == [selected]
    else:
        assert "test_commit" not in answer
    assert answer["status"] == "proposed" and answer["public_checks"] == "improved_twice"
    assert answer["trials"] == 2 and answer["files"] == 1
    assert answer["revisions"][0]["updated"] == SOURCE.replace("circle", "square")
    goal, = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeRepairGoal"]
    assert goal["records_sha256"] == corpus_id({cases.name: TESTS})
    reply.write_text(raw.out)
    assert cli.main([*common, f"--verify-{style}", selected, "--load-session", str(saved),
                     "--proposal-json", str(reply), "--record-checks", str(answer["request_id"]),
                     "--save-session", str(review)]) == 0
    checked = json.loads(capsys.readouterr().out)
    if tracked:
        assert checked["test_commit"] == child and checked["separated_tests"] == [selected]
        assert "working directory tests" in suite.read_text()
    assert checked["status"] == "improved" and checked["preserved"] == 1
    assert len(checked["fixed"]) == 1 and checked["fixed"][0].endswith("test_current")
    assert source.read_bytes() == initial and cases.read_text() == TESTS
    with closing(WorldAdapter.load(review)) as world:
        assert coding.activity(world)["reported_comparisons"]["improved"] == 1
