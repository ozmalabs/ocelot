"""Checks of the opt-in JSONL repair boundary and its read-only observer."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import Observer, corpus_id, sha, unittest_checks
from scripts import ocelot_code as cli

SOURCE = "def permitted(points, minimum):\n    return points < minimum\n"
TESTS = """import unittest, os
from score import permitted

class Scores(unittest.TestCase):
    def test_above(self):
        self.assertTrue(permitted(4, 3))

    def test_equal(self):
        self.assertFalse(permitted(3, 3))

    def test_guest(self):
        with self.assertRaises(OSError):
            open('/src/score.py', 'wb')
        self.assertEqual(os.getcwd(), '/src')
        self.assertEqual(os.environ['HOME'], '/tmp')
        self.assertNotIn('OCELOT_SECRET_TEST_ENV', os.environ)

    @unittest.skip("no result")
    def test_skipped(self):
        pass

    def test_below(self):
        self.assertFalse(permitted(2, 3))
"""
INPUTS = {"score.py": SOURCE, "checks.py": TESTS}
CHECKS = ["checks.Scores.test_" + key for key in ("above", "equal", "below", "guest")]
TICKET = "Allow scores above the minimum."
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")


@native
@guest
def test_real_checks_are_exact_and_the_parent_is_immutable(monkeypatch):
    monkeypatch.setenv("OCELOT_SECRET_TEST_ENV", "hidden")
    with unittest_checks(INPUTS, CHECKS) as tests:
        result = coding.repair(TICKET, INPUTS, checks=tests)
        assert (tests.root / "score.py").read_text() == SOURCE
        assert (tests.root / "checks.py").read_text() == TESTS
    assert not tests.root.exists()
    assert result["status"] == "proposed", result.get("reason")
    assert result["corpus_sha256"] == corpus_id(INPUTS)
    assert result["public_checks"] == "improved_twice"
    assert result["trials"] == 3
    assert result["revisions"][0]["updated"] == SOURCE.replace("<", ">")
    trials = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRepairObservation"]
    assert [t["status"] for t in trials] == ["baseline", "regressed", "improved", "improved"]
    assert len({t["trial"] for t in trials}) == 4
    assert {t["suite_sha256"] for t in trials} == {tests.suite_sha256}
    graph = result["native_graph"]
    links = [edge["type"] for edge in graph["edges"]]
    assert links.count("public_observation") == 2 and links.count("at_site") >= 2
    assert links.count("regresses") == 1 and links.count("fixes") == 4
    proposal, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeProposal"]
    assert proposal["public_checks"] == "improved_twice"
    assert proposal["behavioral_checks"] == "unmeasured"  # independent assessment still outstanding
    site, = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairSite"]
    assert site["failing_checks"] == "2" and site["passing_checks"] == "1"
    assert not any(n["type"] == "CodeRepairCandidate" and n["attrs"]["path"] != "score.py"
                   for n in result["native_graph"]["nodes"])


def committed_inputs(repo):
    repo.mkdir()
    for path, text in INPUTS.items():
        (repo / path).write_text(text)
    for command in (["init", "-q"], ["add", "."],
                    ["-c", "user.name=fixture", "-c", "user.email=test@example.org",
                     "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", repo, *command], check=True)
    (repo / "checks.py").write_text("raise AssertionError('uncommitted')\n")


@native
@guest
def test_cli_uses_commit_only_and_evidence_can_be_reviewed(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    repo, session = tmp_path / "source", tmp_path / "answer.session"
    committed_inputs(repo)
    args = ["--root", str(repo), "--json", "--ticket", TICKET, "--repair", "--save-session", str(session),
            "--explain", "--trial-budget", "3"]
    for method in CHECKS:
        args.extend(["--repair-test", method])
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["status"] == "proposed" and result["lesson_ids"] == []
    assert "score.py" in captured.err and "operator" in captured.err
    assert captured.err.count("score.py:2  ") == result["trials"]
    assert "Parent had 2 passing and 2 failing checks" in captured.err
    assert "Regressed  checks.Scores.test_equal" in captured.err
    assert captured.err.index("candidate improved") < captured.err.index("confirmation improved")
    assert (repo / "score.py").read_text() == SOURCE
    assert "uncommitted" in (repo / "checks.py").read_text()
    assert result["corpus_sha256"] == corpus_id(INPUTS)
    revision, = result["revisions"]
    with closing(WorldAdapter.load(session)) as restored:
        assert len(list(restored.s.nodes("CodeRepairObservation"))) == 4
        with pytest.raises(ValueError, match="no reusable"):
            restored.replay_code_change(result["request_id"], INPUTS)
        common = {"suite_sha256": sha(b"separate"), "passed": ["old"], "failed": ["new"]}
        report = restored.record_code_checks(
            result["request_id"], parent={**common, "sources": {"score.py": revision["before"]}},
            candidate={**common, "sources": {"score.py": revision["after"]},
                       "passed": ["old", "new"], "failed": []},
        )
        assert report["status"] == "improved" and report["fixed"] == ["new"]


@native
@guest
def test_supply_tests_after_a_saved_refusal_and_keep_the_original_session(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "source"
    committed_inputs(repo)
    base = ["--root", str(repo), "--json", "--repair"]
    old, new = tmp_path / "question", tmp_path / "reply"
    assert cli.main([*base, "--ticket", TICKET, "--save-session", str(old)]) == 2
    original = old.read_bytes()
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "needs_clarification" and first["trials"] == 0
    reply = [*base, "--load-session", str(old), "--clarify", str(first["request_id"])]
    assert cli.main([*reply, "--detail", "Replace `points < minimum` with `points > minimum`."]) == 0
    unchecked = json.loads(capsys.readouterr().out)
    assert unchecked["public_checks"] == "unmeasured" and unchecked["clarifies"] == first["request_id"]
    args = [*reply, "--save-session", str(new)]
    for method in CHECKS:
        args.extend(["--repair-test", method])
    assert cli.main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["public_checks"] == "improved_twice" and result["patch"] == unchecked["patch"]
    assert old.read_bytes() == original
    with closing(WorldAdapter.load(new)) as restored:
        from substrate_rs import NodeID
        assert restored.inner.has_edge(NodeID(result["request_id"]), "clarifies", NodeID(first["request_id"]))
        assert len(list(restored.s.nodes("CodeRepairObservation"))) == 4
        with pytest.raises(ValueError, match="needs clarification"):
            restored.clarify_code_repair(result["request_id"], INPUTS, detail="one more change")
        with pytest.raises(ValueError, match="changed"):
            restored.clarify_code_repair(first["request_id"], {**INPUTS, "score.py": SOURCE + "\n"}, checks=object())
        with pytest.raises(ValueError, match="additional"):
            restored.clarify_code_repair(first["request_id"], INPUTS)


@native
def test_repair_detail_can_answer_a_search_but_cannot_replace_an_explicit_plan():
    from substrate.world_adapter import WorldAdapter

    detail = "Replace `points < minimum` with `points > minimum`."
    with closing(WorldAdapter(seeds=())) as agent:
        search = agent.discover_code_change(TICKET, INPUTS)
        changed = agent.clarify_code_repair(search["request_id"], INPUTS, detail=detail)
        assert changed["clarifies"] == search["request_id"]
        assert changed["status"] == "proposed" and changed["public_checks"] == "unmeasured"
        guided = agent.discover_code_change(TICKET, INPUTS, instructions="In missing.py\nApply rule in permitted.")
        assert guided["status"] == "needs_clarification"
        with pytest.raises(ValueError, match="explicit plan"):
            agent.clarify_code_repair(guided["request_id"], INPUTS, detail=detail)


@native
def test_no_execution_on_ticket_and_no_implicit_retry(monkeypatch):
    def unexpected(*args):
        raise AssertionError("unexpected guest operation")

    monkeypatch.setattr("domains.repository_checks.isolated", unexpected)
    sources = {**INPUTS, "no.py": "raise ImportError('do not execute')"}
    assert coding.repair(TICKET, sources)["status"] == "needs_clarification"
    result = coding.repair("Replace `points < minimum` with `points > minimum`.", sources)
    assert result["status"] == "proposed"
    assert result["public_checks"] == "unmeasured" and result["trials"] == 0
    assert coding.repair("Fix this\npython3 -m unittest checks.Scores", INPUTS)["trials"] == 0


@native
@guest
@pytest.mark.parametrize("test", ["test_skipped", "test_missing"])
def test_skipped_and_unknown_methods_are_not_a_pass(test):
    with unittest_checks(INPUTS, [f"checks.Scores.{test}"]) as tests:
        with pytest.raises(ValueError, match="parent check failed"):
            coding.repair(TICKET, INPUTS, checks=tests)


@pytest.mark.parametrize("tests", [[], CHECKS * 2, ["unknown.C.t"], ["../../x.C.t"], ["checks.Scores"]])
def test_bad_check_selection_fails_before_running(tests):
    with pytest.raises(ValueError):
        with unittest_checks(INPUTS, tests):
            pytest.fail("invalid request")


@pytest.mark.parametrize("args", [
    ["--ticket", TICKET, "--repair", "--instruction", "x"],
    ["--repair", "--instruction", "x"],
    ["--repair", "--ticket", TICKET, "--trial-budget", "2"],
    ["--ticket", TICKET, "--repair", "--repair-test-file", "extra.py"],
    ["--ticket", TICKET, "--repair-test", CHECKS[0]],
    ["--repair", "--ticket", TICKET, "--repair-test", CHECKS[0], "--trial-budget", "257"],
    ["--repair", "--ticket", TICKET, "--prepare"],
    ["--repair", "--ticket", TICKET, "--detail", "new"],
    ["--clarify", "1", "--repair", "--load-session", "any"],
    ["--clarify", "1", "--repair", "--detail", " ", "--load-session", "any"],
    ["--clarify", "1", "--repair", "--detail", "abc", "--load-session", "any", "--prepend"],
])
def test_cli_rejects_unrelated_modes(args):
    with pytest.raises(SystemExit) as e:
        cli.main(args)
    assert e.value.code == 2


def test_observer_verifies_suite_scope_and_bytes_before_execution():
    observer = Observer(INPUTS, b"proof", ["checks.py"])
    probe = dict(corpus_sha256=observer.corpus, suite_sha256=observer.suite_sha256, token="p")
    with pytest.raises(ValueError, match="different source"):
        observer({**probe, "suite_sha256": "no", "revision": None})
    for path in ("checks.py", "other.py", "score.py"):
        with pytest.raises(ValueError, match="outside|incorrect"):
            observer({**probe, "revision": dict(path=path, updated=SOURCE, before=sha(SOURCE.encode()), after="bad")})


@native
def test_callback_exception_does_not_leave_a_hung_native_process():
    with unittest_checks(INPUTS, CHECKS) as tests:
        def abort(revision):
            raise RuntimeError("observer stopped")

        tests.run = abort
        with pytest.raises(RuntimeError, match="observer stopped"):
            coding.repair(TICKET, INPUTS, checks=tests)


@native
@guest
def test_trace_finds_cross_module_option_without_an_instruction():
    sources = {
        "display/__init__.py": "",
        "display/encode.py": """def render(record, *, uppercase=False):
    return record.upper() if uppercase else record
""",
        "display/entry.py": """from .encode import render as write

def export(record, uppercase=False):
    return write(record)
""",
        "checks.py": """import unittest
from display.entry import export

class Regression(unittest.TestCase):
    def test_option(self):
        self.assertEqual(export("MiXeD", True), "MIXED")

    def test_default(self):
        self.assertEqual(export("MiXeD"), "MiXeD")
""",
    }
    methods = ["checks.Regression.test_option", "checks.Regression.test_default"]
    with unittest_checks(sources, methods) as tests:
        result = coding.repair("Case selection lost during export", sources, checks=tests)
    assert result["status"] == "proposed", result.get("reason")
    file, = result["revisions"]
    assert file["path"] == "display/entry.py"
    assert "return write(record, uppercase=uppercase)" in file["updated"]
    assert result["public_checks"] == "improved_twice"


@native
@guest
@pytest.mark.parametrize("source, expected, broken, stable", [
    ("def result(value):\n    return value or 99\n",
     "return value if value is not None else 99", "result(0), 0", "result(None), 99"),
    ("def result(value):\n    if not value:\n        return -1\n    return value\n",
     "if value is None:", "result(0), 0", "result(None), -1"),
    ("def result(value):\n    return value['label']\n",
     "return value.get('label')", "result({}), None", "result({'label': 'Ada'}), 'Ada'"),
    ("def result(value):\n    return dict(value)\n",
     "dict(value).items() if value is not None",
     "result({'spare': None, 'zero': 0}), {'zero': 0}",
     "result({'flag': False, 'empty': ''}), {'flag': False, 'empty': ''}"),
    ("import re\n\ndef result(value):\n    m = re.fullmatch('(?P<name>.+?)(?:=(?P<value>.*))?', value)\n"
     "    return m.groupdict()\n",
     "m.groupdict().items() if value is not None",
     "result('a'), {'name': 'a'}", "result('a='), {'name': 'a', 'value': ''}"),
])
def test_failing_observations_and_preserved_behavior(source, expected, broken, stable):
    checks = f"""from lib import result
import unittest

class Outcome(unittest.TestCase):
    def test_new(self):
        self.assertEqual({broken})

    def test_existing(self):
        self.assertEqual({stable})
"""
    inputs = {"lib.py": source, "checks.py": checks}
    with unittest_checks(inputs, ["checks.Outcome.test_new", "checks.Outcome.test_existing"]) as tests:
        result = coding.repair("The reported result is wrong", inputs, checks=tests)
    assert result["public_checks"] == "improved_twice", result.get("reason")
    assert expected in result["revisions"][0]["updated"]


@native
@guest
def test_challenge_a_passing_caller_change_with_the_callee_and_request_a_distinguishing_check():
    source = """class Record:
    def __init__(self, old, new):
        self.previous = old
        self.current = new

    def display(self):
        return self.previous

def result(x):
    return Record(0, x).display()
"""
    checks = """from lib import result, Record
import unittest

class Output(unittest.TestCase):
    def test_new(self):
        self.assertEqual(result(19), 19)

    def test_existing(self):
        self.assertEqual(result(0), 0)

    def test_method(self):
        self.assertEqual(Record(2, 7).display(), 7)

    def test_fields(self):
        self.assertEqual(Record(2, 7).previous, 2)
"""
    inputs = {"lib.py": source, "checks.py": checks}
    methods = ["checks.Output.test_" + method for method in ["new", "existing", "method", "fields"]]

    def answer(selected):
        with unittest_checks(inputs, selected) as tests:
            return coding.repair("The reported result is wrong", inputs, checks=tests)

    ambiguous = answer(methods[:2])
    assert ambiguous["status"] == "needs_clarification"
    assert "different sites" in ambiguous["reason"]
    assert "lib.py:7" in ambiguous["reason"] and "lib.py:10" in ambiguous["reason"]
    assert "reversing the two arguments" in ambiguous["reason"]
    assert len([e for e in ambiguous["native_graph"]["edges"] if e["type"] == "compares_repair"]) == 2
    assert not ambiguous["patch"]
    assert any(e["type"] == "challenged_by" for e in ambiguous["native_graph"]["edges"])
    resolved = answer(methods)
    assert resolved["public_checks"] == "improved_twice", resolved.get("reason")
    assert resolved["revisions"][0]["updated"] == source.replace("return self.previous", "return self.current")


@native
@guest
def test_symmetric_multiplication_keeps_rejecting_objects_without_the_marker():
    qty = """class Amount:
    scalable = True

    def __init__(self, value):
        self.value = getattr(value, 'value', value)

    def combine(self, factor):
        if not isinstance(factor, Amount):
            raise TypeError(factor)
        return self.value * factor.value

    def __mul__(self, other):
        return self.combine(other)
"""
    factor = """from qty import Amount

class Scale:
    def __mul__(self, right):
        if getattr(self, 'scalable', False) and getattr(right, 'scalable', False):
            return Amount(self) * Amount(right)
        raise TypeError(right)

class Factor(Scale):
    scalable = True
    value = 3
"""
    tests = """import unittest
from qty import Amount
from factors import Factor

class Multiply(unittest.TestCase):
    def test_product(self):
        self.assertEqual(Amount(4) * Factor(), 12)

    def test_other_order(self):
        self.assertEqual(Factor() * Amount(7), 21)

    def test_wrong_type(self):
        class Wrong:
            scalable = 'yes'
            value = 5
        with self.assertRaises(TypeError):
            Amount(8) * Wrong()
"""
    files = {"qty.py": qty, "factors.py": factor, "tests.py": tests}
    with unittest_checks(files, ["tests.Multiply.test_product"]) as checks:
        result = coding.repair("Amount * Factor should work in both orders.", files, checks=checks)
    assert result["public_checks"] == "improved_twice", result.get("reason")
    assert result["revisions"][0]["path"] == "qty.py"
    with unittest_checks(files, ["tests.Multiply.test_" + k for k in ("product", "other_order", "wrong_type")]) as all_tests:
        assert all_tests.measure()["failed"] == ["tests.Multiply.test_product"]
        assert not all_tests.measure(result["revisions"][0])["failed"]


@native
@guest
def test_numeric_ticket_examples_and_public_checks_both_have_a_veto(capsys):
    source = "def billed(boxes, price, damaged):\n    return boxes * price\n"
    issue = """Fix the adjustment.
assert billed(2,5,1) == 9
assert billed(3,4,2) == 10
assert billed(1,7,0) == 7
assert billed(6,8,4) == 44
assert billed(0,8,2) == -2"""
    tests = """from cost import billed
import unittest

class Cost(unittest.TestCase):
    def test_adjustment(self):
        self.assertEqual(billed(7,9,1),62)

    def test_existing(self):
        self.assertEqual(billed(4,7,0),28)

    def test_counterexample(self):
        self.assertEqual(billed(2,8,9),16)
"""
    inputs = {"cost.py": source, "checks.py": tests}
    methods = ["checks.Cost.test_" + name for name in ("adjustment", "existing", "counterexample")]
    unchecked = coding.repair(issue, inputs)
    with unittest_checks(inputs, methods[:2]) as checks:
        answer = coding.repair(issue, inputs, checks=checks)
    assert unchecked["public_checks"] == "unmeasured" and unchecked["patch"] == answer["patch"]
    assert answer["public_checks"] == "improved_twice" and answer["trials"] == 2
    cli.explain(answer["native_graph"])
    output = capsys.readouterr().err
    assert "5 integer examples for billed in cost.py" in output
    assert output.count("Replacement  ") == 1 and " - damaged" in output
    with unittest_checks(inputs, methods) as checks:
        rejected = coding.repair(issue, inputs, checks=checks)
    assert rejected["status"] == "needs_clarification" and rejected["trials"] == 1
    assert not rejected["patch"]
    # A single operator change would pass the two public tests. The last
    # integer assertion contradicts that change and must stop it before use.
    inputs["cost.py"] = source.replace(" * price", " * price + damaged")
    wrong = issue.replace("== -2", "== -1")
    with unittest_checks(inputs, methods[:2]) as checks:
        result = coding.repair(wrong, inputs, checks=checks)
    assert not result["patch"] and result["trials"] == 0
    assert "disagrees" in result["reason"]


@native
@guest
def test_checked_scope_does_not_follow_an_unrelated_failing_test():
    sources = {**INPUTS, "score.py": SOURCE + "\ndef audit(x, y):\n    return x <= y\n"}
    with unittest_checks(sources, CHECKS) as checks:
        result = coding.repair("In audit(), make the limit inclusive.", sources, checks=checks)
    assert not result["patch"] and result["trials"] == 0
    assert "named function" in result["reason"]


@native
@guest
def test_answer_a_saved_repair_with_a_new_external_control(tmp_path, capsys):
    repo = tmp_path / "source"
    committed_inputs(repo)
    before = {p.name: p.read_bytes() for p in repo.glob("*.py")}
    session = tmp_path / "question"
    base = ["--root", str(repo), "--json", "--repair", "--repair-test", CHECKS[0]]
    assert cli.main([*base, "--ticket", TICKET, "--save-session", str(session)]) == 2
    initial = json.loads(capsys.readouterr().out)
    assert initial["status"] == "needs_clarification"
    checkpoint = session.read_bytes()
    control = tmp_path / "extra_cases.py"
    control.write_text("""import unittest
from score import permitted

class Threshold(unittest.TestCase):
    def test_equal(self):
        private_input = 29
        self.assertFalse(permitted(private_input, private_input))
""")
    args = [*base, "--load-session", str(session), "--clarify", str(initial["request_id"]),
            "--repair-test-file", str(control), "--repair-test", "extra_cases.Threshold.test_equal",
            "--repair-test", CHECKS[2]]
    assert cli.main(args) == 0
    captured = capsys.readouterr().out
    answer = json.loads(captured)
    assert "private_input" not in captured and str(tmp_path) not in captured
    assert answer["corpus_sha256"] == initial["corpus_sha256"] == corpus_id(INPUTS)
    assert answer["public_checks"] == "improved_twice" and answer["clarifies"] == initial["request_id"]
    assert answer["revisions"][0]["updated"] == SOURCE.replace("<", ">")
    assert session.read_bytes() == checkpoint
    assert before == {p.name: p.read_bytes() for p in repo.glob("*.py")}


@guest
def test_extra_modules_are_pinned_per_suite_and_never_editable(tmp_path):
    check = tmp_path / "measure.py"
    check.write_text(TESTS)
    names = ["measure.Scores.test_above", CHECKS[1]]
    with unittest_checks(INPUTS, names, test_files=[check]) as original:
        check.write_text("raise AssertionError('changed after loading')")
        parent = original.measure(trace=True)
        assert parent["failed"] == names[:1] and parent["passed"] == names[1:]
        assert {row["path"] for row in parent["traces"]} <= set(INPUTS)
        assert original.protected == ("checks.py",)
        with unittest_checks(INPUTS, names, test_files=[check]) as altered:
            assert original.corpus == altered.corpus
            assert original.suite_sha256 != altered.suite_sha256
        with pytest.raises(ValueError, match="outside"):
            original({"corpus_sha256": original.corpus, "suite_sha256": original.suite_sha256,
                      "revision": {"path": "measure.py"}})


@pytest.mark.parametrize("filename, module", [
    ("score.py", "score"), ("json.py", "json"), ("unused.py", "different"),
    ("pkg.py", "pkg"), ("match.js", "match"), ("__init__.py", "__init__"),
])
def test_external_modules_cannot_shadow_or_enter_without_a_named_method(tmp_path, filename, module):
    extra = tmp_path / filename
    extra.write_text("raise AssertionError('unexpected import')")
    with pytest.raises(ValueError, match="test file"):
        with unittest_checks({**INPUTS, "pkg/thing.py": ""}, [module + ".Test.method"], test_files=[extra]):
            pytest.fail("unexpected module selection")


@native
@guest
def test_staged_validation_remembers_both_regressions_and_still_confirms_the_patch(tmp_path, capsys):
    source = SOURCE.replace("<", "!=")
    files = {**INPUTS, "score.py": source}
    with unittest_checks(files, CHECKS[2:3], controls=[CHECKS[0], CHECKS[1], CHECKS[3]]) as checks:
        result = coding.repair(TICKET, files, checks=checks)
    assert result["status"] == "proposed", result.get("reason")
    assert result["revisions"][0]["updated"] == SOURCE.replace("<", ">")
    graph = result["native_graph"]
    links = [e["type"] for e in graph["edges"]]
    assert links.count("promotes") == 2
    screens = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeScreenObservation"]
    assert int(screens[0]["passed"]) == 1
    assert all(int(r["failed"]) + int(r["passed"]) == 3 for r in screens[1:])
    assert len(screens) >= 2 and screens[0]["methods_sha256"] != screens[1]["methods_sha256"]
    full = [n["attrs"] for n in graph["nodes"] if n["type"] == "CodeRepairObservation"]
    assert [n["status"] for n in full] == ["baseline", "regressed", "improved", "improved"]
    assert all(int(r["failed"]) + int(r["passed"]) == 4 for r in full)
    assert len(screens) + len(full) - 1 == result["trials"]
    assert links.count("public_observation") == 2
    repo = tmp_path / "source"
    committed_inputs(repo)
    args = ["--root", str(repo), "--repair", "--ticket", TICKET, "--json", "--explain",
            "--repair-test", CHECKS[0]]
    for name in CHECKS[1:]:
        args.extend(["--repair-control", name])
    assert cli.main(args) == 0
    captured = capsys.readouterr()
    assert "screen failed" in captured.err and "confirmation improved" in captured.err
    assert json.loads(captured.out)["public_checks"] == "improved_twice"


def test_control_names_are_scoped_and_screening_is_explicit():
    with pytest.raises(SystemExit):
        cli.main(["--ticket", TICKET, "--repair", "--repair-control", CHECKS[0]])
    with pytest.raises(ValueError, match="initial method"), unittest_checks(INPUTS, [], controls=CHECKS):
        pass
    with pytest.raises(ValueError, match="distinct"), unittest_checks(INPUTS, CHECKS, controls=CHECKS):
        pass
    with unittest_checks(INPUTS, CHECKS[:1], controls=CHECKS[1:]) as checks:
        for phase, only in [
            ("screen", []), ("candidate", CHECKS[:1]), ("screen", CHECKS[1:]),
            ("screen", [CHECKS[0]] * 2), ("screen", CHECKS), ("screen", CHECKS[:1] + ["x.X.y"]),
        ]:
            with pytest.raises(ValueError, match="permitted subset"):
                checks.observe({"phase": phase, "only": only}, {"path": "score.py"})


@native
@guest
def test_repeated_readings_can_agree_after_both_drift(capsys):
    code = """def ensure(ok, message):
    if not ok:
        raise ValueError(message)

def monitor(feed):
    probe = feed.sensor

    def sample():
        if probe is not None:
            ensure(probe.measure() == probe.generation, 'sensor changed')
        return feed.name

    start = sample()
    feed.tick()
    ensure(sample() == start, 'name changed')
    return start
"""
    tests = """from monitor import monitor
import unittest

class Feed(unittest.TestCase):
    name = 'station'
    generation = 5
    stale = False
    def setUp(self):
        self.sensor = self
    def measure(self):
        return self.generation - int(self.stale)
    def tick(self):
        pass
    def test_change(self):
        self.tick = lambda: setattr(self, 'generation', 8)
        with self.assertRaisesRegex(ValueError, 'sensor changed'):
            monitor(self)
    def test_poll(self):
        self.assertEqual(monitor(self), 'station')
    def test_offline(self):
        self.sensor = None
        self.assertEqual(monitor(self), 'station')
    def test_stale(self):
        self.stale = True
        with self.assertRaisesRegex(ValueError, 'sensor changed'):
            monitor(self)
"""
    files = {"monitor.py": code, "checks.py": tests}
    ticket = "Reject a generation change while monitoring a feed."
    ids = ["checks.Feed.test_" + x for x in ("change", "poll", "offline", "stale")]
    with unittest_checks(files, ids) as checks:
        answer = coding.repair(ticket, files, checks=checks)
    assert answer["public_checks"] == "improved_twice", answer.get("reason")
    revision, = answer["revisions"]
    assert revision["updated"] == code.replace(
        "    probe = feed.sensor\n",
        "    probe = feed.sensor\n    start_generation = probe.generation if probe is not None else None\n",
    ).replace("== probe.generation,", "== probe.generation == start_generation,")
    graph = answer["native_graph"]
    assert [n["attrs"]["value"] for n in graph["nodes"] if n["type"] == "CodeRepairInvariant"] == [
        "start_generation"]
    assert sum(e["type"] == "binds_use" for e in graph["edges"]) == 2
    cli.explain(graph)
    assert "Capture start_generation in monitor.py" in capsys.readouterr().err
    revised = {**files, revision["path"]: revision["updated"]}
    with unittest_checks(revised, ids) as checks:
        second = coding.repair(ticket, revised, checks=checks)
    assert second["reason"] == "no failing public check on this snapshot"
    assert not second["patch"] and not second["trials"]


@native
@guest
def test_combine_two_covered_endpoints_and_recheck_the_whole(tmp_path, capsys):
    from domains.repository_checks import suite_checks, verify_proposal
    from substrate.world_adapter import WorldAdapter

    source = ("def open_from(now, start):\n    return now > start\n\n\n"
              "def open_until(now, end):\n    return now < end\n")
    sources = {"window.py": source}
    suite = tmp_path / "test_window.py"
    suite.write_text("""from unittest import TestCase
from window import open_from, open_until


class Endpoints(TestCase):
    def test_early(self):
        self.assertFalse(open_from(1, 2))
        self.assertTrue(open_from(3, 2))

    def test_late(self):
        self.assertTrue(open_until(1, 2))
        self.assertFalse(open_until(3, 2))

    def test_first(self):
        self.assertTrue(open_from(8, 8))

    def test_last(self):
        self.assertTrue(open_until(9, 9))
""")
    saved = tmp_path / "agent"
    with closing(WorldAdapter(seeds=())) as world, suite_checks(sources, [suite]) as checks:
        ticket = "Include both endpoints of the window"
        first = world.repair_code_change(ticket, sources, checks=checks, budget=3)
        assert first["status"] == "needs_clarification" and not first["patch"]
        result = world.clarify_code_repair(first["request_id"], sources, checks=checks, budget=4)
        assert result["status"] == "proposed", result.get("reason")
        assert result["trials"] == 4
        assert result["revisions"][0]["updated"] == source.replace(" > ", " >= ").replace(" < ", " <= ")
        world.save(saved)
    cli.explain(result["native_graph"])
    trace = capsys.readouterr().err
    assert trace.count("candidate incomplete") == 2
    assert "combine_repairs  confirmation improved" in trace
    assert "Line 2  operator  '>='" in trace and "Line 6  operator  '<='" in trace
    suite.write_text(suite.read_text() + """
    def test_same_window(self):
        for n in range(-3, 4):
            self.assertIs(open_from(n, 0) and open_until(n, 0), n == 0)
""")
    with closing(WorldAdapter.load(saved)) as world:
        checked = verify_proposal(world, result["request_id"], result, sources, suite_files=[suite])
        assert checked["status"] == "improved" and len(checked["observations"]["candidate"]["passed"]) == 5
        assert not any(n["type"] == "CodeRepairPattern" for n in result["native_graph"]["nodes"])
