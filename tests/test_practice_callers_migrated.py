"""Questions about missing caller observations from explicitly supplied trusted tests."""
from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import practice_callers, practice_checks
from substrate.world_adapter import WorldAdapter


pytestmark = pytest.mark.skipif(not (shutil.which("bwrap") and Path("/usr/bin/python3").exists()),
                                reason="requires disposable Python suites")
BASE = "def rush(): return 3\ndef basic(): return 3\ndef freight(): return 7\n"
CALL = "def partner(): return rush()\n"
STEP = "swap 3 for 6"
EDIT = dict(caller="partner", target="rush", line=4, column=23)


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                            instruction="swap 1 for 4")
        world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                    lesson_id=first["lesson_ids"][0], instruction="swap 2 for 5")
        yield world


def suite(folder, *, many=False, extra=""):
    path = folder / "test_charges.py"
    tests = ("from fees import *\nimport unittest\nclass Charges(unittest.TestCase):\n"
             "    def test_fast(self): self.assertEqual(rush(), 6)\n"
             "    def test_slow(self): self.assertEqual(basic(), 3)\n")
    if many:
        tests += "    def test_freight(self): self.assertEqual(freight(), 8)\n"
    if extra:
        tests += f"    def test_other(self): {extra}\n"
    path.write_text(tests)
    return [path]


def try_edit(world, folder, caller=CALL, many=False, extra=""):
    options = dict(steps=[STEP, "swap 7 for 8"]) if many else dict(instruction=STEP)
    return practice_checks.preview(world, {"fees.py": BASE + caller}, suite(folder, many=many, extra=extra), **options)


@pytest.mark.parametrize("many", [False, True])
def test_call_question_is_advisory_and_persisted(agent, tmp_path, many):
    result = try_edit(agent, tmp_path, many=many)
    review = result["call_review"]
    assert review["status"] == "observed" and review["sites"] == [EDIT]
    assert result["patch"] and result["status"] == "preview"
    agent.save(tmp_path / "first")
    with closing(WorldAdapter.load(tmp_path / "first")) as restored:
        attrs = restored.s.node(NodeID(review["review_id"]))["attrs"]
        assert attrs["request"] == NodeID(result["request_id"]) and attrs["result"]["sites"] == [EDIT]
        supported = try_edit(restored, tmp_path, many=many, extra="self.assertEqual(partner(), 6)")
        assert supported["patch"] == result["patch"] and not supported["call_review"]["sites"]
        rejected = try_edit(restored, tmp_path, many=many, extra="self.assertEqual(partner(), 3)")
        assert not rejected["patch"] and "call_review" not in rejected


@pytest.mark.parametrize("caller", [
    "def partner(): return basic()\n",
    "def partner(rush): return rush()\n",
    "def partner(table): return table.rush()\n",
    "def partner():\n    rush = basic\n    return rush()\n",
    "def partner(): return (lambda rush: rush())(basic)\n",
    "def partner(): return [rush() for rush in (basic,)]\n",
    "def partner():\n    def nested(rush): return rush()\n    return nested(basic)\n",
    "def partner(): return rush()\ndef partner(): return basic()\n",
    "def partner(): return rush()\nrush_copy = rush\n" + "def partner(): return rush()\n",
])
def test_unrelated_or_unresolved_names_are_not_gaps(agent, tmp_path, caller):
    result = try_edit(agent, tmp_path, caller)
    assert result["patch"] and not result["call_review"]["sites"]


@pytest.mark.parametrize("many", [False, True])
@pytest.mark.parametrize("extra", ["partner()", "self.assertGreater(partner(), 0)"])
def test_covered_line_is_not_a_claim_about_what_was_asserted(agent, tmp_path, many, extra):
    # An executed call and a passing assertion can both miss a price change.
    result = try_edit(agent, tmp_path, many=many, extra=extra)
    assert result["patch"] and not result["call_review"]["sites"]
    assert result["call_review"]["passing_only"] == [
        dict(EDIT, checks=["test_charges.Charges.test_other"])]


@pytest.mark.parametrize("extra", [
    "self.assertEqual(partner(), 6)",
    "partner(); self.assertEqual(rush(), 6)",
    "partner()\n    def test_updated(self): self.assertEqual(partner(), 6)",
])
def test_a_repaired_method_on_the_same_line_removes_the_passing_only_question(agent, tmp_path, extra):
    # A separate failing assertion in the same method remains a blind spot.
    result = try_edit(agent, tmp_path, extra=extra)
    assert result["patch"] and not result["call_review"]["sites"]
    assert not result["call_review"]["passing_only"]


def test_supply_the_names_of_all_passing_methods_only_once(agent, tmp_path):
    extra = "partner(); partner()\n    def test_a(self): partner()"
    result = try_edit(agent, tmp_path, extra=extra)
    assert result["call_review"]["passing_only"] == [
        dict(EDIT, checks=["test_charges.Charges.test_a", "test_charges.Charges.test_other"])]


def test_the_call_line_can_be_missing_inside_an_executed_function(agent, tmp_path):
    caller = "def partner(member=False):\n    if member:\n        return rush()\n    return basic()\n"
    result = try_edit(agent, tmp_path, caller, extra="self.assertEqual(partner(), 3)")
    assert result["call_review"]["sites"] == [dict(EDIT, line=6, column=16)]
    exercised = try_edit(agent, tmp_path, caller, extra="self.assertEqual(partner(True), 6)")
    assert not exercised["call_review"]["sites"]


@pytest.mark.parametrize("many", [False, True])
@pytest.mark.parametrize("fault", ["source", "revision", "receipt", "suite", "candidate"])
def test_questions_must_describe_the_same_experiment(agent, tmp_path, many, fault):
    result = try_edit(agent, tmp_path, many=many)
    request = NodeID(result["request_id"])
    review = agent.s.node(NodeID(result["call_review"]["review_id"]))["attrs"]
    observation = review["observation"]
    before = BASE + CALL
    after = before.replace("3", "6", 1)
    if many:
        after = after.replace("7", "8")
    if fault == "source":
        before += "# changed\n"
    elif fault == "revision":
        after += "# changed\n"
    elif fault == "suite":
        observation = dict(observation, suite_sha256="0" * 64)
    elif fault == "candidate":
        if many:
            agent.s.set_attr(request, "confirmation", None)
        else:
            attrs = agent.s.node(request)["attrs"]
            agent.s.set_attr(request, "effect", dict(attrs["effect"], candidate=None))
    elif fault == "receipt":
        agent.s.set_attr(request, "receipt", ["invalid"])
    with pytest.raises(ValueError, match="verify the call"):
        practice_callers.inspect(agent, request, "fees.py", before, after, observation, review["traces"])


def test_questions_need_the_graph_rule(agent, tmp_path):
    assert agent.inner.remove_rule(agent.inner.rule_names().index("binding_check_callers"))
    with pytest.raises(ValueError, match="verify the call"):
        try_edit(agent, tmp_path)


def test_cli_names_the_untested_call_without_running_it(agent, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    path = root / "fees.py"
    source = BASE + "def partner():\n    raise AssertionError('do not call')\n    return rush()\n"
    path.write_text(source)
    agent.save(tmp_path / "session")
    tests, = suite(tmp_path)
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", "fees.py",
                             "--load-session", tmp_path / "session", "--ask-edit", STEP, "--test-edits", tests,
                             "--explain", "--json"], capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["patch"] and data["call_review"]["sites"] == [dict(EDIT, line=6, column=12)]
    assert "line 6 in partner()" in result.stderr and "call to rush()" in result.stderr
    assert path.read_text() == source
