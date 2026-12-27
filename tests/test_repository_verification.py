"""Check a reviewed repository proposal with tests that never took part in search."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import UnittestChecks, corpus_id, unittest_checks, verify_proposal
from domains.repository_examples import ExampleChecks, example_checks
from scripts import ocelot_code as cli

native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")

CHECKS = """import unittest
from limit import accepts

class Limit(unittest.TestCase):
    def test_edge(self):
        self.assertTrue(accepts(4, 4))

    def test_lower(self):
        self.assertTrue(accepts(3, 4))

    def test_higher(self):
        self.assertFalse(accepts(5, 4))
"""


def commit(repo, path="limit.py"):
    repo.mkdir()
    (repo / path).parent.mkdir(parents=True, exist_ok=True)
    (repo / path).write_text("def accepts(x, y):\n    return x < y\n")
    for cmd in (["init", "-q"], ["add", path],
                ["-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *cmd], check=True)


@native
@guest
def test_repair_cli_roots_imports_at_package_and_keeps_the_git_path(tmp_path, capsys):
    repo = tmp_path / "source"
    path = "packages/core/src/limit.py"
    commit(repo, path)
    external = tmp_path / "review.py"
    external.write_text(CHECKS)
    (repo / path).write_text("raise AssertionError('uncommitted')\n")
    assert cli.main(["--root", str(repo), "--python-root", "packages/core/src", "--file", path,
                     "--repair", "--ticket", "Keep the upper limit inclusive", "--json",
                     "--repair-test-file", str(external), "--repair-test", "review.Limit.test_edge",
                     "--repair-control", "review.Limit.test_lower",
                     "--repair-control", "review.Limit.test_higher"]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["public_checks"] == "improved_twice" and reply["files"] == 1
    assert reply["revisions"][0]["path"] == path
    assert (repo / path).read_text() == "raise AssertionError('uncommitted')\n"


@native
@guest
def test_nested_unit_checks_keep_git_paths_and_protect_the_selected_test(tmp_path):
    text = "def accepts(x, y):\n    return x < y\n"
    sources = {"src/limit.py": text, "src/checks.py": CHECKS, "src/docs.js": "void 0;",
               "src2/limit.py": text, "src2/checks.py": CHECKS, "limit.py": text}
    names = ["checks.Limit.test_" + k for k in ("edge", "lower", "higher")]
    with unittest_checks(sources, names[:1], controls=names[1:], python_root="src") as checks:
        assert {p.name for p in checks.root.iterdir()} == {"limit.py", "checks.py"}
        assert checks.protected == ("src/checks.py",)
        parent = checks.run(None)
        assert {trace["path"] for trace in parent["traces"]} == {"src/checks.py", "src/limit.py"}
        with pytest.raises(ValueError, match="outside"):
            checks.command({"path": "src2/limit.py", "updated": text})
        reply = coding.repair("Keep the upper limit inclusive", sources, checks=checks)
        assert reply["public_checks"] == "improved_twice"
        assert reply["revisions"][0]["path"] == "src/limit.py"
        assert reply["corpus_sha256"] == corpus_id(sources) and reply["files"] == len(sources)
        assert all(m["path"].startswith("src/") for m in reply["leads"])
        suite = checks.suite_sha256
    with unittest_checks(sources, names, python_root="src2") as other:
        assert suite != other.suite_sha256
    # An external test belongs to the observer. Its basename can occur
    # outside the import root without shadowing a staged module.
    extra = tmp_path / "extra.py"
    extra.write_text(CHECKS)
    with unittest_checks({**sources, "extra.py": "pass"}, ["extra.Limit.test_edge"],
                         test_files=[extra], python_root="src") as checks:
        assert {t["path"] for t in checks.run(None)["traces"]} == {"src/limit.py"}


@pytest.mark.parametrize("root", ["..", "src/../src", "src//pkg", "src/", "/src", ".GIT", "", "absent"])
def test_repair_rejects_invalid_or_empty_package_locations(root):
    sources = {"src/limit.py": "def f(): return 1", "src/review.py": CHECKS}
    with pytest.raises(ValueError, match="import root"), unittest_checks(
            sources, ["review.Limit.test_edge"], python_root=root):
        pytest.fail("invalid import location")
    with pytest.raises(ValueError, match="import root"), example_checks(
            sources, {"function": "limit.f", "examples": [{"args": [], "expected": 1}]}, python_root=root):
        pytest.fail("invalid import location")


@native
@guest
@pytest.mark.parametrize("operator,status,code", [("<=", "improved", 0), (">=", "regressed", 2)])
def test_review_compares_both_snapshots_and_saves_even_a_regression(tmp_path, capsys, operator, status, code):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "source"
    commit(repo)
    root = ["--root", str(repo)]
    original, verified = tmp_path / "original", tmp_path / "verified"
    ticket = f"Replace `x < y` with `x {operator} y`."
    assert cli.main([*root, "--ticket", ticket, "--json", "--repair", "--save-session", str(original)]) == 0
    answer = capsys.readouterr().out
    before = original.read_bytes()
    data = json.loads(answer)
    assert data["public_checks"] == "unmeasured" and "Limit.test_edge" not in answer
    proposal = tmp_path / "reviewed.json"
    proposal.write_text(answer)
    checks = tmp_path / "review.py"
    checks.write_text(CHECKS)
    methods = ["review.Limit.test_" + k for k in ("edge", "lower", "higher")]
    (repo / "limit.py").write_text("raise AssertionError('uncommitted')")
    args = [*root, "--load-session", str(original), "--record-checks", str(data["request_id"]),
            "--proposal-json", str(proposal), "--verify-test-file", str(checks),
            "--save-session", str(verified)]
    for name in methods:
        args.extend(["--verify-test", name])
    assert cli.main(args) == code
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == status and report["commit"] == data["commit"]
    assert report["fixed"] == methods[:1]
    assert report["regressed"] == ([] if code == 0 else sorted(methods[1:]))
    assert report["observations"]["parent"]["failed"] == methods[:1]
    assert report["observations"]["parent"]["suite_sha256"] == report["observations"]["candidate"]["suite_sha256"]
    with closing(WorldAdapter.load(verified)) as world:
        assert coding.activity(world)["reported_comparisons"][status] == 1
        repeated = world.record_code_checks(data["request_id"], **report["observations"])
        assert repeated["comparison_id"] == report["comparison_id"]
    assert original.read_bytes() == before
    assert (repo / "limit.py").read_text() == "raise AssertionError('uncommitted')"


def plan(world):
    source = "def review(row):\n    if row.get('ok') is False: return False\n    return True\n"
    inputs = {"src/ratings.py": source, "src/orders.py": source.replace("review", "order")}
    steps = ("In file declaring review.\nRequire explicit true for ok in review.\n"
             "In file declaring order.\nRequire explicit true for ok in order.")
    result = world.discover_code_change("Require explicit success", inputs, instructions=steps)
    assert result["status"] == "proposed" and len(result["revisions"]) == 2
    return inputs, result


@native
@guest
def test_guided_changes_are_executed_as_one_revision(tmp_path):
    from substrate.world_adapter import WorldAdapter

    cases = tmp_path / "both.py"
    cases.write_text("""import unittest
from ratings import review
from orders import order

class Both(unittest.TestCase):
    def test_empty(self):
        self.assertEqual((review({}), order({})), (False, False))

    def test_success(self):
        self.assertEqual((review({'ok': True}), order({'ok': True})), (True, True))
""")
    with closing(WorldAdapter(seeds=())) as world:
        sources, result = plan(world)
        args = (world, result["request_id"], result, sources, ["both.Both.test_empty", "both.Both.test_success"])
        report = verify_proposal(*args, test_files=[cases], python_root="src")
        assert report["fixed"] == ["both.Both.test_empty"] and report["preserved"] == 1
        assert set(report["observations"]["candidate"]["sources"]) == set(sources)
        with pytest.raises(ValueError, match="selected check module"):
            verify_proposal(world, result["request_id"], result, sources,
                            ["orders.Both.test_change"], python_root="src")


@native
@guest
def test_review_examples_pin_labels_and_ignore_unlabelled_questions(monkeypatch):
    from substrate.world_adapter import WorldAdapter

    contract = {"function": "ratings.review", "examples": [
        {"args": [{}], "expected": False}, {"args": [{"ok": True}], "expected": True},
    ]}
    calls = []
    measure = ExampleChecks.measure

    def observe(self):
        calls.append(self.contract)
        # Alter the caller's input between runs. Neither observer may
        # depend on this mutable copy once verification has started.
        contract["examples"][0]["expected"] = True
        return measure(self)

    monkeypatch.setattr(ExampleChecks, "measure", observe)
    with closing(WorldAdapter(seeds=())) as world:
        sources, result = plan(world)
        args = (world, result["request_id"], result, sources)
        with pytest.raises(ValueError, match="either"):
            verify_proposal(*args, ["both.Both.test_empty"], examples=contract, python_root="src")
        with pytest.raises(ValueError, match="either"):
            verify_proposal(*args, test_files=["extra.py"], examples=contract, python_root="src")
        with pytest.raises(ValueError, match="local module"):
            verify_proposal(*args, examples=contract)
        assert not calls
        report = verify_proposal(*args, examples={**contract, "questions": [[None]], "nearby": True},
                                 python_root="src")
        assert report["status"] == "improved" and report["preserved"] == 1
        assert report["fixed"] == ["example_0"]
        assert len(calls) == 2 and calls[0] == calls[1]
        assert calls[0].keys() == {"function", "examples"} and calls[0]["examples"][0]["expected"] is False
        assert set(report["observations"]["candidate"]["sources"]) == set(sources)
        contract["examples"][0]["expected"] = False
        again = verify_proposal(*args, examples=contract, python_root="src")
        assert again["comparison_id"] == report["comparison_id"]
        changed = verify_proposal(*args, examples=contract, python_root="src")
        assert changed["status"] == "regressed"
        assert changed["observations"]["parent"]["suite_sha256"] != report["observations"]["parent"]["suite_sha256"]


@native
@guest
def test_example_review_refuses_incomplete_execution_without_saving_a_receipt(monkeypatch):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world:
        sources, answer = plan(world)
        contract = {"function": "ratings.review", "examples": [{"args": [{}], "expected": False}]}
        results = iter([{"passed": [], "failed": ["example_0"]}, {"passed": [], "failed": []}])
        monkeypatch.setattr(ExampleChecks, "measure", lambda self: next(results))
        with pytest.raises(ValueError, match="incomplete verification"):
            verify_proposal(world, answer["request_id"], answer, sources, examples=contract, python_root="src")
        assert coding.activity(world)["without_reported_checks"] == 1


@native
def test_mismatched_bytes_or_inputs_never_get_as_far_as_a_test(monkeypatch):
    from substrate.world_adapter import WorldAdapter

    def unexpected(*args, **kwargs):
        pytest.fail("a mismatched proposal was executed")

    monkeypatch.setattr(UnittestChecks, "measure", unexpected)
    with closing(WorldAdapter(seeds=())) as world:
        sources, answer = plan(world)
        one, two = answer["revisions"]
        changes = [
            {"request_id": answer["request_id"] + 1},
            {"status": "needs_clarification"},
            {"patch": answer["patch"] + " "},
            {"corpus_sha256": "a" * 64},
            {"revisions": [one]},
            {"revisions": [one, one]},
            {"revisions": [one, dict(two, after="a" * 64)]},
            {"revisions": [dict(one, updated=one["updated"] + "# changed"), two]},
        ]
        for change in changes:
            with pytest.raises(ValueError):
                verify_proposal(world, answer["request_id"], {**answer, **change}, sources, ["x.T.m"])
        for root in ("../elsewhere", "wrong", "/tmp", "src/.."):
            with pytest.raises(ValueError, match="import root"):
                verify_proposal(world, answer["request_id"], answer, sources, ["x.T.m"], python_root=root)
        with pytest.raises(ValueError, match="snapshot"):
            verify_proposal(world, answer["request_id"], answer, {**sources, "extra.py": ""}, ["x.T.m"])
        assert coding.activity(world)["without_reported_checks"] == 1


@pytest.mark.parametrize("args", [
    ["--proposal-json", "answer.json"],
    ["--verify-test", "sample.T.test"],
    ["--verify-examples", "examples.json"],
    ["--proposal-json", "answer.json", "--verify-examples", "examples.json", "--verify-test", "a.B.c"],
    ["--proposal-json", "answer.json", "--verify-examples", "examples.json", "--verify-test-file", "extra.py"],
    ["--proposal-json", "answer.json", "--verify-examples", "examples.json", "--observations", "observed.json"],
    ["--verify-test-file", "sample.py"],
    ["--python-root", "src"],
    ["--proposal-json", "answer.json", "--observations", "checks.json", "--verify-test", "a.B.c"],
])
def test_verification_is_separate_from_proposing_and_importing_results(args):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--record-checks", "1", "--load-session", "old", "--save-session", "new", *args])
    assert exc.value.code == 2
