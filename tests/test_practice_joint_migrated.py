"""Two supervised changes can require one another even when neither improves the suite."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from domains.practice_joint import Versions
from substrate.world_adapter import WorldAdapter


BASE = "a = 3\nb = 7\nc = 3\n"
TARGET = "a = 6\nb = 8\nc = 3\n"
STEPS = ["swap 3 for 6", "swap 7 for 8"]


def digest(code):
    return sha256(code.encode()).hexdigest()


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        lesson = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                             instruction="swap 1 for 4")
        second = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                             lesson_id=lesson["lesson_ids"][0], instruction="swap 2 for 5")
        assert second["pattern"] == "supported"
        yield world


def report(path, pin, goal, control=True):
    tests = dict(goal=goal, control=control)
    return dict(sources={path: pin}, suite_sha256=digest("test values"),
                passed=[k for k in tests if tests[k]], failed=[k for k in tests if not tests[k]])


def exact(code):
    return code == TARGET


def ask(world, *, code=BASE, steps=STEPS, accept=exact, together=True, on_run=None, reorder=False):
    calls = []

    def check(path, text):
        calls.append(text)
        row = report(path, digest(text), accept(text))
        if on_run:
            on_run(len(calls), row)
        return row

    return world.preview_edit_sequence("source.py", code, steps, checker=check, together=together, reorder=reorder), calls


@pytest.mark.parametrize("reverse", [True, False])
def test_two_edits_needed_to_produce_any_observable_improvement(agent, reverse):
    steps = STEPS[::-1] if reverse else STEPS
    for reorder in (False, True):
        stalled, _ = ask(agent, steps=steps, together=False, reorder=reorder)
        assert not stalled["patch"] and stalled["pattern"] == ("blocked" if reorder else "no_progress")

    result, calls = ask(agent, steps=steps)
    assert result["status"] == "preview" and result["after"] == digest(TARGET)
    assert len(calls) == 8 and calls.count(BASE) == 2 and calls.count(TARGET) == 2 and calls[-1] == TARGET
    assert not result["order"] and not result["order_evidence"]
    assert result["comparison"]["fixed"] == ["goal"] and result["comparison"]["preserved"] == 1
    assert result["changed"] == [1, 2] and len(result["joint"]["tested"]) == 2
    assert [s["start"] for s in result["joint"]["selected"]] == ([2, 1] if reverse else [1, 2])
    assert all(s["before"] == s["after"] == digest(BASE) and s["checks"]["status"] == "sampled"
               for s in result["steps"])
    assert not agent.s.nodes("BindingCheck")


@pytest.mark.parametrize("cause", ["redundant", "ambiguous", "overlap", "unavailable", "already", "missing"])
def test_a_plausible_pair_is_not_enough(agent, cause):
    code, steps, goal = BASE, STEPS, exact
    if cause == "redundant":
        def goal(x):
            return "6" in x
    if cause == "ambiguous":
        def goal(x):
            return "6" in x and "8" in x
    if cause == "overlap":
        code = "a = 3 + 7\n"
    if cause == "unavailable":
        steps = ["swap 2 for 5", STEPS[1]]
    if cause == "already":
        def goal(_):
            return True
    if cause == "missing":
        def goal(_):
            return False
    expected = dict(redundant=("unnecessary", 5), ambiguous=("ambiguous", 7), overlap=("overlap", 4),
                    unavailable=("no_alternative", 1), already=("already_satisfied", 1), missing=("no_match", 7))
    result, calls = ask(agent, code=code, steps=steps, accept=goal)
    assert (result["pattern"], len(calls)) == expected[cause]
    assert not result["patch"] and not result["joint"]["selected"] and result["after"] == digest(code)


def test_every_cross_product_member_is_measured_but_the_size_is_bounded(agent):
    source = "a = 3\n" * 10 + "b = 7\n" * 10
    answer = source.replace("3", "6", 1).replace("7", "8", 1)
    result, calls = ask(agent, code=source, accept=lambda text: text == answer)
    assert result["after"] == digest(answer) and len(calls) == 123
    assert len(set(calls[-101:-1])) == len(result["joint"]["tested"]) == 100
    blocked, calls = ask(agent, code=source + "z = 3\n")
    assert not blocked["patch"] and blocked["pattern"] == "too_many" and len(calls) == 1


@pytest.mark.parametrize("fault", ["names", "suite", "source", "changed_parent", "diagnosis", "history",
                                   "losing_trial", "sample", "lesson", "confirmation"])
def test_evidence_cannot_change_during_combination(agent, fault):
    def disturb(n, row):
        request = agent.s.nodes("BindingSequence")[-1]
        attrs = agent.s.node(request)["attrs"]
        if n == 4 and fault == "changed_parent":
            row["passed"] = []
            row["failed"].append("control")
        if n == 6:
            if fault == "names":
                row["passed"] = ["wrong"]
            elif fault == "suite":
                row["suite_sha256"] = digest("different")
            elif fault == "source":
                row["sources"] = {"source.py": digest("unrelated")}
            elif fault == "history":
                agent.s.set_attr(request, "history", attrs["history"][::-1])
        if n == 8:
            if fault == "diagnosis":
                row.update(passed=["goal"], failed=["control"])
            elif fault == "confirmation":
                row["sources"] = {"source.py": digest("late")}
            elif fault == "losing_trial":
                readings = attrs["joint_readings"]
                readings[1]["report"].update(passed=[], failed=["control", "goal"])
                agent.s.set_attr(request, "joint_readings", readings)
            elif fault == "sample":
                node = attrs["history"][0]["request"]
                effect = agent.s.node(node)["attrs"]["effect"]
                effect["tested"][0]["failed"] = []
                agent.s.set_attr(node, "effect", effect)
            elif fault == "lesson":
                node = agent.s.nodes("BindingExample")[0]
                agent.s.set_attr(node, "before", [])

    result, _ = ask(agent, on_run=disturb)
    assert result["pattern"] in ("stale", "changed_observations", "unconfirmed")
    assert not result["patch"] and not result["changed"] and result["after"] == digest(BASE)


def test_a_rejected_pair_cannot_escape_review_by_permuting_the_inputs(agent, tmp_path):
    edit, _ = ask(agent)
    parent = report("source.py", edit["before"], False)
    candidate = report("source.py", edit["after"], True, False)
    result = agent.record_code_checks(edit["request_id"], parent=parent, candidate=candidate)
    assert result["regressed"] == ["control"]
    assert len(agent.s.nodes("BindingCheck")) == 1
    agent.save(tmp_path / "challenged")
    with closing(WorldAdapter.load(tmp_path / "challenged")) as restored:
        for steps in (STEPS, STEPS[::-1]):
            held, _ = ask(restored, steps=steps)
            assert held["pattern"] == "refuted" and not held["patch"] and not held["joint"]["selected"]
            assert held["refutations"][0]["comparison_id"] == result["comparison_id"]
        similar, _ = ask(restored, code=BASE + "\n", accept=lambda text: text == TARGET + "\n")
        assert similar["patch"]


@pytest.mark.parametrize("name", ["binding_plan_placements", "binding_test_joint", "binding_confirm_sequence"])
def test_no_adapter_selection_when_a_rule_is_missing(agent, name):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(name))
    with pytest.raises(ValueError):
        ask(agent)


def test_wrong_modes_and_unknown_instructions_never_execute_an_observation(agent):
    for opts in [dict(steps=STEPS * 2), dict(together=1), dict(reorder=True)]:
        with pytest.raises(ValueError, match="joint checks"):
            ask(agent, **opts)
    unknown, calls = ask(agent, steps=[STEPS[0], "skip this"])
    assert not calls and unknown["pattern"] == "unknown_instruction"


def test_render_the_graphs_disjoint_ranges_without_changing_line_endings():
    raw = "one\r\ntwo\r\nthree\r\nfour"
    inserted = "intro\r\n" + raw
    removed = "one\r\ntwo\r\nfour"
    versions = Versions(raw, None)

    def pin(code):
        return dict(sha256=digest(code), span=versions.record(digest(code), code))

    a, b = pin(inserted), pin(removed)
    for x, y in [(a, b), (b, a)]:
        assert versions.render(dict(left=x, right=y)) == "intro\r\n" + removed
    with pytest.raises(ValueError, match="source range"):
        versions.render(dict(left=dict(a, span=[1, 2]), right=b))


@pytest.mark.skipif(not (shutil.which("bwrap") and Path("/usr/bin/python3").exists()), reason="trusted Linux guest")
def test_joint_cli_uses_real_tests_and_keeps_both_sources_on_disk_unchanged(agent, tmp_path):
    repo = tmp_path / "demo"
    repo.mkdir()
    source = repo / "source.py"
    source.write_text(BASE)
    script = tmp_path / "steps.json"
    script.write_text(json.dumps(STEPS))
    tests = tmp_path / "test_demo.py"
    text = ("import unittest, source\nclass Demo(unittest.TestCase):\n"
            "    def test_both(self): self.assertEqual(source.a + source.b, 14)\n"
            "    def test_hold(self): self.assertEqual(source.c, 3)\n")
    tests.write_text(text)
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", repo, "--file", source.name,
            "--sequence-edits", script, "--load-session", tmp_path / "session", "--test-edits", tests,
            "--explain", "--json", "--check-together"]
    agent.save(tmp_path / "session")
    trial = subprocess.run(args, capture_output=True, text=True, timeout=90)
    assert trial.returncode == 0, trial.stderr
    reply = json.loads(trial.stdout)
    assert reply["after"] == digest(TARGET) and reply["patch"] and "Tested 2 combinations" in trial.stderr
    assert not reply["call_review"]["sites"]
    bad = subprocess.run([*args, "--allow-reordering"], capture_output=True, text=True, timeout=90)
    assert bad.returncode == 2 and "--check-together needs" in bad.stderr
    assert source.read_text() == BASE and tests.read_text() == text
