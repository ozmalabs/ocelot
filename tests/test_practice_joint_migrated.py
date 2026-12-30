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


def ask(world, *, code=BASE, steps=STEPS, accept=exact, together=True, on_run=None, reorder=False, targets=()):
    calls = []

    def check(path, text):
        calls.append(text)
        row = report(path, digest(text), accept(text))
        if on_run:
            on_run(len(calls), row)
        return row

    return world.preview_edit_sequence("source.py", code, steps, checker=check, together=together,
                                       reorder=reorder, target_sites=targets), calls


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
        code, steps = "a = 3 + 7\n", [STEPS[0], "swap 3 for 8"]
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
    versions = Versions(raw)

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
    assert source.read_text() == BASE and tests.read_text() == text

    rejected = subprocess.run([*args, "--target-site", "3"], capture_output=True, text=True, timeout=90)
    assert rejected.returncode == 2 and "No passing combination includes" in rejected.stderr
    assert json.loads(rejected.stdout)["pattern"] == "target_mismatch"
    narrowed = subprocess.run([*args, "--target-site", "1:5"], capture_output=True, text=True, timeout=90)
    assert narrowed.returncode == 0 and json.loads(narrowed.stdout)["patch"] == reply["patch"]

    text = text.replace("source.c, 3", "source.b + source.c, 14")
    tests.write_text(text)
    repeated = subprocess.run(args, capture_output=True, text=True, timeout=90)
    assert repeated.returncode == 0, repeated.stderr
    reply = json.loads(repeated.stdout)
    assert reply["after"] == digest(TRIPLE) and reply["patch"] and "Tested 4 combinations" in repeated.stderr
    assert "Step 1 applied twice" in repeated.stderr and "Lines 1, 2" in repeated.stderr
    assert "test_hold" in repeated.stderr and "test_both" in repeated.stderr

    bad = subprocess.run([*args, "--allow-reordering"], capture_output=True, text=True, timeout=90)
    assert bad.returncode == 2 and "--check-together needs" in bad.stderr
    assert source.read_text() == BASE and tests.read_text() == text


TRIPLE = "a = 6\nb = 8\nc = 6\n"


def partials(world, *, code=BASE, steps=STEPS, requirements=None, on_run=None, targets=()):
    calls = []

    def check(path, text):
        calls.append(text)
        a, b, c = "a = 6" in text, "b = 8" in text, "c = 6" in text
        goals = requirements(a, b, c, text) if requirements else dict(first=a and b, last=c and b)
        tests = {"control": True, **goals}
        row = dict(sources={path: digest(text)}, suite_sha256=digest("two paths"),
                   passed=[k for k, v in tests.items() if v], failed=[k for k, v in tests.items() if not v])
        if on_run:
            on_run(len(calls), row)
        return row

    return world.preview_edit_sequence("source.py", code, steps, checker=check, together=True,
                                       target_sites=targets), calls


@pytest.mark.parametrize("reverse", [True, False])
def test_complementary_failures_can_justify_a_second_placement_after_restart(agent, reverse, tmp_path):
    agent.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as world:
        result, calls = partials(world, steps=STEPS[::-1] if reverse else STEPS)
        assert not world.s.nodes("BindingCheck")
    assert result["pattern"] == "preview" and result["after"] == digest(TRIPLE)
    assert result["changed"] == [1, 2, 3] and result["comparison"]["fixed"] == ["first", "last"]
    assert result["comparison"]["preserved"] == 1
    assert not result["order"] and not result["order_evidence"]
    assert calls.count(BASE) == 2 and calls[-2:] == [TRIPLE, TRIPLE]
    assert len(calls) == 10 and len(set(calls)) == 8
    trials = result["joint"]["tested"]
    assert [t["failed"] for t in trials] == [["last"], ["first"], ["first", "last"], []]
    assert [s["start"] for s in trials[2]["sites"]] == [1, 3]
    assert result["joint"]["repeat"] == dict(step=int(reverse), basis=[t["after"] for t in trials[:2]])
    assert [s["start"] for s in result["joint"]["selected"]] == ([2, 1, 3] if reverse else [1, 2, 3])


@pytest.mark.parametrize("cause, verdict, runs", [
    ("smaller", "unnecessary", 9), ("tie", "ambiguous", 13), ("conflict", "no_match", 7),
    ("regression", "no_match", 9), ("no_gain", "no_match", 7),
])
def test_a_shared_site_alone_is_insufficient(agent, cause, verdict, runs):
    code = BASE + ("d = 3\n" if cause == "tie" else "")

    def requirements(a, b, c, text):
        if cause == "smaller":
            return dict(first=a, last=c)
        if cause == "tie":
            return dict(first=a and b, last=b and (c or "d = 6" in text))
        if cause == "conflict":
            return dict(first=a and b, last=b and c, still_missing=False)
        if cause == "regression":
            return dict(first=a and b, last=b and c, old_case=not (a and c))
        # Changing a and b clears the old failure. The other pair clears
        # nothing, and shares no remaining failure with the first.
        return dict(goal=a and b, hold=not (a and b and not c))

    answer, calls = partials(agent, code=code, requirements=requirements)
    assert answer["pattern"] == verdict and len(calls) == runs
    assert answer["after"] == digest(code) and not answer["patch"] and not answer["joint"]["selected"]


@pytest.mark.parametrize("fault", ["control", "source", "names", "suite", "repeat", "request", "missing",
                                   "earlier", "late_control", "late_request", "late_partial"])
def test_joint_repeat_requires_every_measurement_and_command_to_survive(agent, fault):
    def disturb(n, row):
        if n < 8:
            return
        node = agent.s.nodes("BindingSequence")[-1]
        attrs = agent.s.node(node)["attrs"]
        if n == 8 and fault == "control":
            row["suite_sha256"] = digest("another suite")
        if n == 9:
            if fault == "source":
                row["sources"] = {"source.py": digest("wrong source")}
            if fault == "names":
                row["passed"].remove("last")
            if fault == "suite":
                row["suite_sha256"] = digest("elsewhere")
            if fault in ("request", "missing"):
                command = attrs["command"]
                command["pairs"] = command["pairs"][::-1] if fault == "request" else command["pairs"][1:]
                agent.s.set_attr(node, "command", command)
            if fault == "earlier":
                readings = attrs["joint_readings"]
                readings[0]["report"].update(passed=["control"], failed=["first", "last"])
                agent.s.set_attr(node, "joint_readings", readings)
        if n == 10:
            if fault == "repeat":
                row.update(passed=["control", "first"], failed=["last"])
            if fault in ("late_partial", "late_control"):
                key = "joint_readings" if fault == "late_partial" else "additional_readings"
                readings = attrs[key]
                readings[0]["report"].update(passed=["first"], failed=["control", "last"])
                agent.s.set_attr(node, key, readings)
            if fault == "late_request":
                agent.s.set_attr(node, "additional_request", None)

    result, _ = partials(agent, on_run=disturb)
    assert result["pattern"] in ("changed_observations", "stale", "unconfirmed")
    assert result["after"] == digest(BASE) and not result["patch"] and not result["joint"]["selected"]


def test_rejected_repeat_applies_to_both_orders_of_the_same_meanings(agent, tmp_path):
    edit, _ = partials(agent)
    result = agent.record_code_checks(edit["request_id"], parent=report("source.py", digest(BASE), False),
                                      candidate=report("source.py", digest(TRIPLE), True, False))
    assert result["regressed"] == ["control"]
    agent.save(tmp_path / "review")
    with closing(WorldAdapter.load(tmp_path / "review")) as restored:
        for steps in (STEPS, STEPS[::-1]):
            held, _ = partials(restored, steps=steps)
            assert held["pattern"] == "refuted" and not held["patch"] and not held["joint"]["selected"]
            assert held["refutations"][0]["comparison_id"] == result["comparison_id"]
        different, _ = partials(restored, code=BASE + "\n")
        assert different["patch"] and different["after"] == digest(TRIPLE + "\n")


@pytest.mark.parametrize("size, verdict, versions", [(6, "no_match", 99), (7, "combination_limit", 49),
                                                       (10, "combination_limit", 100)])
def test_comparisons_fit_in_one_budget_or_stop_before_the_extra_batch(agent, size, verdict, versions):
    code = "".join(f"a{i} = 3\nb{i} = 7\n" for i in range(size))

    def requirements(a, b, c, text):
        first = sum(f"a{i} = 6" in text for i in range(size // 2))
        second = sum(f"a{i} = 6" in text for i in range(size // 2, size))
        enabled = " = 8" in text
        return dict(left=enabled and first and not second, right=enabled and second and not first)

    answer, calls = partials(agent, code=code, requirements=requirements)
    assert answer["pattern"] == verdict and not answer["patch"]
    assert len(calls) == 2 + size * 2 + versions
    assert len(answer["joint"]["tested"]) == versions and len(set(calls)) == len(calls) - 1


def test_render_three_ranges_and_reject_a_repeated_boundary():
    raw = "one\r\ntwo\r\nthree\r\nfour"
    versions = Versions(raw)

    def part(text):
        return dict(sha256=digest(text), span=versions.record(digest(text), text))

    start, middle, end = part("intro\r\n" + raw), part(raw.replace("two\r\n", "")), part(raw + "!")
    assert versions.render(dict(left=middle, right=end, extra=start)) == "intro\r\none\r\nthree\r\nfour!"
    with pytest.raises(ValueError, match="overlap"):
        versions.render(dict(left=middle, right=end, extra=middle))


@pytest.mark.parametrize("reverse", [False, True])
def test_two_disconnected_reasons_can_require_four_changes(agent, reverse):
    code = BASE + "d = 7\n"
    target = TRIPLE + "d = 8\n"
    steps = STEPS[::-1] if reverse else STEPS
    answer, calls = partials(agent, code=code, steps=steps,
                             requirements=lambda a, b, c, t: dict(first=a and b, last=c and "d = 8" in t))
    assert answer["pattern"] == "preview" and answer["after"] == digest(target)
    assert len(calls) == 18 and len(set(calls)) == 16 and calls.count(code) == 2 and calls[-2:] == [target, target]
    joint = answer["joint"]
    assert len(joint["tested"]) == 11 and all(r["failed"] for r in joint["tested"][:-1])
    assert {r["check"]: {s["start"] for s in r["sites"]} for r in joint["reasons"]} == {
        "first": {1, 2}, "last": {3, 4}}
    assert {s["start"]: s["step"] for s in joint["selected"]} == {
        n: (n - 1 + reverse) % 2 for n in range(1, 5)}


def test_single_repairs_explain_more_than_larger_repairs_containing_them(agent):
    answer, calls = partials(agent, code=BASE + "d = 7\n",
                             requirements=lambda a, b, c, t: dict(first=a, second=b, third=c, last="d = 8" in t))
    assert answer["pattern"] == "preview" and len(calls) == 18
    assert len(answer["joint"]["reasons"]) == 4
    assert all(len(reason["sites"]) == 1 for reason in answer["joint"]["reasons"])


@pytest.mark.parametrize("problem, expected, runs", [
    ("alternative", "no_match", 13), ("missing", "no_match", 10), ("loss", "no_match", 10),
    ("simpler", "unnecessary", 17), ("interaction", "no_match", 17),
])
def test_a_larger_set_needs_consistent_evidence_and_every_member(agent, problem, expected, runs):
    code = BASE + "d = 7\n" + ("e = 3\n" if problem == "alternative" else "")

    def needs(a, b, c, t):
        d = "d = 8" in t
        return dict(first=b and (a or "e = 6" in t),
                    last=(c and d) or (problem == "simpler" and a and b and c),
                    unavailable=problem != "missing",
                    preserved=not ((problem == "loss" and a and b) or
                                    (problem == "interaction" and a and b and c and d)))

    result, calls = partials(agent, code=code, requirements=needs)
    assert result["pattern"] == expected and len(calls) == runs
    assert not result["patch"] and not result["joint"]["selected"] and result["after"] == digest(code)


def test_unrelated_second_step_cannot_be_used_to_expand_the_first(agent):
    code = BASE + "d = 3\n"
    result, calls = partials(agent, code=code, requirements=lambda a, b, c, t: dict(a=a, c=c, d="d = 6" in t))
    assert result["pattern"] == "no_match" and len(calls) == 9 and not result["patch"]


@pytest.mark.parametrize("size, used", [(4, 7), (7, 6), (8, 6)])
def test_budget_includes_unrelated_pairs_before_ordering_any_more(agent, size, used):
    code = "".join(f"a{i} = 3\nb{i} = 7\n" for i in range(size))

    def needs(a, b, c, t):
        goals = {f"one{i}": f"a{i} = 6" in t for i in range(used - 3)}
        goals.update({f"two{i}": f"b{i} = 8" in t for i in range(3)})
        return goals

    result, calls = partials(agent, code=code, requirements=needs)
    first = size * size
    # Six sites need two sets of three within-step pairs, plus
    # all 42 subsets of size three and up.
    if used <= 6 and first + 48 <= 100:
        assert result["pattern"] == "preview" and len(calls) == 2 + size * 2 + first + 48 + 1
        assert len(result["joint"]["selected"]) == used and len(result["joint"]["tested"]) == first + 48
    else:
        assert result["pattern"] == "combination_limit" and len(calls) == 2 + size * 2 + first
        assert not result["patch"] and len(result["joint"]["tested"]) == first


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("effect", ["none", "single", "pair"])
def test_question_when_all_measured_neighbours_agree(agent, reverse, effect):
    def requirements(a, b, c, t):
        loss = c and (effect == "single" or (effect == "pair" and b))
        return dict(first=a and b, keep=not loss)

    result, calls = partials(agent, requirements=requirements, steps=STEPS[::-1] if reverse else STEPS)
    assert result["after"] == digest(TARGET) and len(calls) == 8
    questions = result["joint"].get("unchanged_outcomes", [])
    expected = dict(start=3, stop=4, index=2, step=int(reverse), comparisons=2)
    assert questions == ([expected] if effect == "none" else [])


@pytest.mark.parametrize("interaction", [False, True])
def test_a_difference_visible_only_in_a_triple_also_settles_the_question(agent, interaction):
    def requirements(a, b, c, text):
        d = "d = 6" in text
        return dict(first=b and (not a or c), last=a and b, kept=not (interaction and a and b and d))

    result, calls = partials(agent, code=BASE + "d = 3\n", requirements=requirements)
    assert len(calls) == 14 and result["after"] == digest(TRIPLE + "d = 3\n")
    expected = dict(start=4, stop=5, index=3, step=0, comparisons=4)
    assert result["joint"].get("unchanged_outcomes", []) == ([] if interaction else [expected])


@pytest.mark.parametrize("reverse", [True, False])
def test_separate_syntax_units_on_one_line_use_original_byte_offsets(agent, reverse, tmp_path):
    code = "# μ\nπ = total(3, 700)\n"
    expected = "# μ\nπ = total(6001, 8)\n"
    steps = ["swap 3 for 6001", "swap 700 for 8"]
    agent.save(tmp_path / "session")
    with closing(WorldAdapter.load(tmp_path / "session")) as world:
        result, calls = ask(world, code=code, steps=steps[::-1] if reverse else steps, accept=expected.__eq__)
    assert result["pattern"] == "preview" and len(calls) == 6 and calls[-2:] == [expected, expected]
    assert result["changed"] == [2] and result["after"] == digest(expected)
    sites = result["joint"]["selected"]
    assert [s["start"] for s in sites] == [2, 2]
    assert [s["column"] for s in sites] == ([15, 12] if reverse else [12, 15])


def test_same_line_alternative_can_disprove_apparent_unique_solution(agent):
    code = "a = 3 + 7\nb = 7\n"
    result, calls = ask(agent, code=code, accept=lambda text: "6" in text and "8" in text)
    assert result["pattern"] == "ambiguous" and not result["patch"]
    assert set(calls[-2:]) == {"a = 6 + 8\nb = 7\n", "a = 6 + 7\nb = 8\n"}
    assert len(calls) == 7 and not result["joint"]["selected"]
    chosen, _ = ask(agent, code=code, accept=lambda text: "6 + 8" in text)
    assert chosen["after"] == digest("a = 6 + 8\nb = 7\n")
    assert [s["column"] for s in chosen["joint"]["selected"]] == [5, 9]


def test_three_sites_can_share_one_line_and_still_require_each_other(agent):
    code = "a = 3; b = 7; c = 3\n"
    result, calls = partials(agent, code=code)
    assert len(calls) == 10 and calls[-2:] == ["a = 6; b = 8; c = 6\n"] * 2
    assert result["changed"] == [1]
    assert [s["column"] for s in result["joint"]["selected"]] == [5, 12, 19]


def test_never_shorten_the_observed_range_to_a_character_difference():
    source = "q = item(blue, 4)\r\n"
    versions = Versions(source)

    def part(text, extent):
        return dict(sha256=digest(text), span=versions.record(digest(text), text, extent))

    left = part(source.replace("blue", "blues"), (9, 13))
    overlapping = part(source.replace("blue", "glue"), (9, 13))
    right = part(source.replace("4", "167"), (15, 16))
    unlocated = part(source.replace("4", "8"), None)
    assert versions.render(dict(left=left, right=right)) == "q = item(blues, 167)\r\n"
    with pytest.raises(ValueError, match="overlap"):
        versions.render(dict(left=left, right=overlapping))
    with pytest.raises(ValueError, match="overlap"):
        versions.render(dict(left=left, right=unlocated))
    with pytest.raises(ValueError, match="syntax boundary"):
        part(source.replace("blue", "bowl"), (15, 16))
    with pytest.raises(ValueError, match="range changed"):
        versions.render(dict(left=dict(left, span=left["span"][:2]), right=right))


def either(text):
    return "6" in text and "8" in text


def test_ask_only_about_positions_that_distinguish_checked_versions(agent, tmp_path):
    tied, runs = ask(agent, accept=either)
    assert tied["pattern"] == "ambiguous" and not tied["patch"]
    assert tied["joint"]["question"] == dict(total=2, sites=[
        dict(line=line, column=5, support=1) for line in (1, 3)])
    agent.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as world:
        reply, rerun = ask(world, accept=either, targets=["1"])
        assert reply["after"] == digest(TARGET) and reply["patch"]
        assert rerun == [*runs, TARGET]
        assert "question" not in reply["joint"]
        # A location provided for one request proves no general rule.
        label = world.teach_edit_sequence(reply["request_id"], "remember that choice")
        assert label["status"] == "unconfirmed" and not label["examples"]
        again, _ = ask(world, accept=either)
        assert again["joint"] == tied["joint"] and not again["patch"]

        rejected = world.record_code_checks(reply["request_id"], parent=report("source.py", digest(BASE), False),
                                            candidate=report("source.py", digest(TARGET), True, False))
        assert rejected["regressed"] == ["control"]
        world.save(tmp_path / "reviewed")
    with closing(WorldAdapter.load(tmp_path / "reviewed")) as world:
        for accept, targets in ((exact, ()), (either, ["1:5"])):
            refused, _ = ask(world, accept=accept, steps=STEPS[::-1], targets=targets)
            assert refused["pattern"] == "refuted" and not refused["patch"]
        different, _ = ask(world, accept=either, targets=["3"])
        assert different["patch"] and different["after"] == digest("a = 3\nb = 8\nc = 6\n")


def test_columns_distinguish_syntax_units_in_utf8(agent):
    code = "é = 3 + 7 + 3\r\n"
    tied, _ = ask(agent, code=code, accept=either, targets=["1"])
    assert tied["joint"]["question"] == dict(total=2, sites=[
        dict(line=1, column=c, support=1) for c in (6, 14)])
    selected, _ = ask(agent, code=code, accept=either, targets=["1:10", "1:14"])
    assert selected["after"] == digest("é = 3 + 8 + 6\r\n")
    for points in (["1:5"], ["1:6", "1:14"]):
        held, _ = ask(agent, code=code, accept=either, targets=points)
        assert held["pattern"] == "target_mismatch" and not held["patch"]


def test_required_sites_cannot_override_the_checker(agent):
    for goal, points, state in ((exact, ["3"], "target_mismatch"), (either, ["99"], "target_mismatch"),
                                (either, ["2"], "ambiguous"), (lambda s: "6" in s, ["2"], "unnecessary"),
                                (lambda s: False, ["1"], "no_match")):
        result, _ = ask(agent, accept=goal, targets=points)
        assert result["pattern"] == state and not result["patch"] and not result["joint"]["selected"]
    smaller, _ = partials(agent, requirements=lambda a, b, c, _: dict(first=a, last=c), targets=["2"])
    assert smaller["pattern"] == "unnecessary" and not smaller["patch"]


def test_three_site_tie_requires_one_new_fact(agent):
    def requirements(a, b, c, text):
        return dict(first=a and b, last=b and (c or "d = 6" in text))

    opts = dict(code=BASE + "d = 3\n", requirements=requirements)
    tied, calls = partials(agent, **opts)
    assert tied["joint"]["question"] == dict(total=2, sites=[
        dict(line=n, column=5, support=1) for n in (3, 4)])
    selected, rerun = partials(agent, **opts, targets=["4"])
    assert selected["after"] == digest(TARGET + "d = 6\n")
    assert rerun == [*calls, TARGET + "d = 6\n"] and len(calls) == 13


@pytest.mark.parametrize("at_run", [1, 6, 8])
def test_recheck_the_target_positions_on_every_round(agent, at_run):
    def tamper(n, row):
        if n == at_run:
            request = agent.s.nodes("BindingSequence")[-1]
            agent.s.set_attr(request, "required_sites", [dict(path=None, line=2, column=None)])

    if at_run == 1:
        # The first placement rule already requires the original request.
        with pytest.raises(ValueError, match="did not finish checking the placements"):
            ask(agent, targets=["1"], accept=either, on_run=tamper)
        return
    held, _ = ask(agent, targets=["1"], accept=either, on_run=tamper)
    assert held["pattern"] in ("stale", "unconfirmed") and not held["patch"]


def test_invalid_or_unavailable_targets_are_refused_before_any_measurement(agent):
    def never(*args):
        pytest.fail("unexpected test execution")

    for invalid in ("1", None, [4], ["0"], ["source.py:1"], ["1:0"], ["2:3", "2"], ["3", "3"],
                    ["5:1", "5:1"], ["1", "2", "3", "4", "5", "6", "7"]):
        with pytest.raises(ValueError, match="target site"):
            ask(agent, targets=invalid, on_run=never)
    with pytest.raises(ValueError, match="only joint checks"):
        ask(agent, together=False, targets=["1"], on_run=never)
    with pytest.raises(ValueError, match="without supplied locations"):
        agent.preview_working_edits("source.py", BASE, instruction=STEPS[0], checker=never, target_sites=["1"])


def together_at_two_sites(a, b, c, text):
    return dict(enabled=b, both=a and c)


@pytest.mark.parametrize("reverse", [False, True])
def test_two_silent_placements_can_matter_only_together(agent, tmp_path, reverse):
    steps = STEPS[::-1] if reverse else STEPS
    agent.save(tmp_path / "original")
    with closing(WorldAdapter.load(tmp_path / "original")) as world:
        answer, calls = partials(world, steps=steps, requirements=together_at_two_sites)
        assert answer["after"] == digest(TRIPLE) and calls[-2:] == [TRIPLE, TRIPLE]
        assert len(calls) == 10 and len(set(calls)) == 8 and calls.count(BASE) == 2
        assert answer["joint"]["repeat"] == dict(step=int(reverse), persisted=["both"],
                                                   basis=[digest(TARGET), digest("a = 3\nb = 8\nc = 6\n")])
        tested = answer["joint"]["tested"]
        assert [r["failed"] for r in tested] == [["both"], ["both"], ["enabled"], []]
        assert {s["start"] for s in tested[2]["sites"]} == {1, 3}
        review = world.record_code_checks(answer["request_id"], parent=report("source.py", digest(BASE), False),
                                          candidate=report("source.py", digest(TRIPLE), True, False))
        assert review["regressed"] == ["control"]
        world.save(tmp_path / "rejected")
    with closing(WorldAdapter.load(tmp_path / "rejected")) as world:
        held, _ = partials(world, requirements=together_at_two_sites, steps=steps[::-1])
        assert held["pattern"] == "refuted" and not held["patch"]


@pytest.mark.parametrize("more,runs,pattern", [(3, 34, "preview"), (4, 15, "no_match")])
def test_bound_the_union_of_repeated_and_common_placements(agent, more, runs, pattern):
    code = BASE + "".join(f"p{i} = 3\n" for i in range(more))
    result, calls = partials(agent, code=code, requirements=together_at_two_sites)
    assert len(calls) == runs and result["pattern"] == pattern
    assert bool(result["patch"]) == (pattern == "preview")


@pytest.mark.parametrize("fault,runs,pattern", [
    ("no_independent_progress", 7, "no_match"), ("new_error", 7, "no_match"),
    ("control", 9, "unnecessary"), ("regression", 9, "no_match"), ("persistent", 9, "no_match"),
    ("tamper", 10, "unconfirmed"),
])
def test_only_complete_repeat_evidence_can_support_a_preview(agent, fault, runs, pattern):
    def requirements(a, b, c, text):
        enabled = (a and b) if fault == "no_independent_progress" else b
        if fault == "control":
            enabled = b or (a and c)
        clean = not ((fault == "regression" and a and b and c) or (fault == "new_error" and a and not c))
        return dict(enabled=enabled, both=a and c and fault != "persistent", clean=clean)

    def tamper(n, row):
        if n == 10 and fault == "tamper":
            request = agent.s.nodes("BindingSequence")[-1]
            command = agent.s.node(request)["attrs"]["command"]
            command["pair"]["persisted"] = []
            agent.s.set_attr(request, "command", command)

    result, calls = partials(agent, requirements=requirements, on_run=tamper)
    assert len(calls) == runs and result["pattern"] == pattern and not result["patch"]


def test_two_explanations_for_a_repeated_change_still_need_an_answer(agent):
    def count(a, b, c, text):
        return dict(enabled=b or "d = 8" in text, both=a and c)

    opts = dict(code=BASE + "d = 7\n", requirements=count)
    tied, calls = partials(agent, **opts)
    assert tied["pattern"] == "ambiguous" and not tied["patch"] and len(calls) == 13
    assert tied["joint"]["question"] == dict(total=2, sites=[dict(line=n, column=5, support=1) for n in (2, 4)])
    answer, repeated = partials(agent, **opts, targets=["4"])
    assert repeated == [*calls, "a = 6\nb = 7\nc = 6\nd = 8\n"]
    assert answer["after"] == digest(repeated[-1]) and answer["joint"]["repeat"]["persisted"] == ["both"]


def test_possible_existing_results_require_exact_addresses_for_both_lessons(agent, tmp_path):
    code = "é = 3\nb = 7\nc = 6\nd = 8\n"
    wanted = "é = 6\nb = 8\nc = 6\nd = 8\n"
    for targets in ([], ["1"], ["3:5"], ["1:5"], ["2:5"]):
        result, calls = ask(agent, code=code, accept=wanted.__eq__, targets=targets)
        assert calls == [code] and result["pattern"] == "review_scope" and not result["patch"]
        assert result["steps"][0]["questions"] == [
            dict(candidates=[dict(line=1, column=6)], possible_results=[dict(line=3, column=5)])]
    first, calls = ask(agent, code=code, accept=wanted.__eq__, targets=["1:6"])
    assert first["pattern"] == "review_scope" and len(calls) == 3 and not first["patch"]
    assert first["steps"][1]["questions"] == [
        dict(candidates=[dict(line=2, column=5)], possible_results=[dict(line=4, column=5)])]
    agent.save(tmp_path / "two_locations")

    with closing(WorldAdapter.load(tmp_path / "two_locations")) as world:
        targets = ["1:6", "2:5"]
        answer, calls = ask(world, code=code, accept=wanted.__eq__, targets=targets)
        assert answer["after"] == digest(wanted) and calls[-2:] == [wanted, wanted] and len(calls) == 6
        repeated, calls = ask(world, code=wanted, accept=wanted.__eq__, targets=targets)
        assert not repeated["patch"] and repeated["pattern"] == "already_satisfied" and calls == [wanted]
        failed, calls = ask(world, code=code, accept=lambda _: False, targets=targets)
        assert not failed["patch"] and failed["pattern"] == "no_match" and len(calls) == 5
        again, _ = ask(world, code=code, accept=wanted.__eq__)
        assert again["pattern"] == "review_scope" and not again["patch"]


def test_conflicting_target_answer_cannot_displace_an_existing_guard(agent):
    code = "a = 3\nb = 7\nc = 6\n"
    for together in (True, False):
        held, calls = ask(agent, code=code, together=together)
        assert held["pattern"] == "review_scope" and not held["patch"] and calls == [code]
    answer, calls = ask(agent, code=code, targets=["1:5"], accept=lambda t: t.startswith("a = 6\n"))
    assert answer["pattern"] == "unnecessary" and not answer["patch"] and len(calls) == 4

    def change(n, report):
        if n == 2:
            agent.s.set_attr(agent.s.nodes("BindingSequence")[-1], "required_sites", None)

    with pytest.raises(ValueError, match="incomplete test batch"):
        ask(agent, code=code, targets=["1:5"], on_run=change)


def teach_names(world):
    lesson = None
    for i, (old, new) in enumerate([("blue", "red"), ("top", "other")]):
        wrapper = "def f():\n    return {}\n" if i else "x = {}\n"
        reply = world.preview_working_edits(f"example{i}.py", wrapper.format(new), parent=wrapper.format(old),
                                            lesson_id=lesson, instruction=f"replace name {old} by {new}",
                                            unit="identifier")
        lesson, = reply["lesson_ids"]
    assert reply["pattern"] == "supported"


def test_a_binding_conflict_can_hide_the_intended_location_from_weak_checks(agent, tmp_path):
    teach_names(agent)
    code = ("import source\nclass Box:\n    def work(self):\n        return source.read_fn()\n\n"
            "backup = source.other()\n")
    steps = ["replace name source by self", "replace name read_fn by load"]

    def weak_check(text):
        return "self." in text and ".load(" in text

    # This is the wrong change. The check is unable to distinguish it.
    assert weak_check(code.replace("source.other()", "self.other()").replace("read_fn", "load"))
    agent.save(tmp_path / "names")
    with closing(WorldAdapter.load(tmp_path / "names")) as world:
        for targets in ([], ["4:23"], ["4:16"], ["6"]):
            result, calls = ask(world, code=code, steps=steps, targets=targets, accept=weak_check)
            assert result["pattern"] == "review_scope" and not result["patch"] and calls == [code]
            assert result["steps"][0]["questions"] == [
                dict(candidates=[dict(line=1, column=8), dict(line=6, column=10)]),
                dict(line=4, column=16, exception="reserved")]
        # A correct location for one step cannot approve another.
        held, _ = ask(world, code=code, steps=steps[::-1], targets=["4:23"], accept=weak_check)
        assert held["pattern"] == "review_scope" and not held["patch"]


def test_an_explicit_safe_candidate_must_still_pass(agent):
    teach_names(agent)
    code = ("import source\nimport target\nclass Box:\n    def work(self, target):\n        return source.read_fn()\n\n"
            "backup = source.other()\n")
    steps = ["replace name source by target", "replace name read_fn by load"]
    expected = code.replace("source.other()", "target.other()").replace("read_fn", "load")
    opts = dict(code=code, steps=steps, accept=expected.__eq__)
    held, _ = ask(agent, **opts)
    assert held["pattern"] == "review_scope" and not held["patch"]
    correct, calls = ask(agent, **opts, targets=["7:10"])
    assert correct["after"] == digest(expected) and calls[-2:] == [expected, expected]
    assert correct["steps"][0]["questions"] == [dict(line=5, column=16, exception="reserved")]
    wrong, _ = ask(agent, **opts, targets=["1:8"])
    assert wrong["pattern"] == "target_mismatch" and not wrong["patch"]


@pytest.mark.skipif(not (shutil.which("bwrap") and Path("/usr/bin/python3").exists()), reason="trusted Linux guest")
def test_cli_identifies_an_untested_occurrence_in_a_joint_edit(agent, tmp_path):
    teach_names(agent)
    repo = tmp_path / "repo"
    repo.mkdir()
    code = ("import source\nclass Box:\n    def work(self):\n        return source.read_fn()\n\n"
            "backup = source.other()\n")
    (repo / "source.py").write_text(code)
    (tmp_path / "steps").write_text(json.dumps(["replace name source by self", "replace name read_fn by load"]))
    tests = tmp_path / "test_example.py"
    tests.write_text("from pathlib import Path\nimport unittest\nclass Demo(unittest.TestCase):\n"
                     "    def test_name(self):\n        text = Path('source.py').read_text()\n"
                     "        self.assertIn('self.', text)\n        self.assertIn('.load(', text)\n")
    agent.save(tmp_path / "session")
    trial = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", repo, "--file", "source.py",
                            "--sequence-edits", tmp_path / "steps", "--load-session", tmp_path / "session",
                            "--test-edits", tests, "--check-together", "--explain", "--json"],
                           capture_output=True, text=True, timeout=90)
    assert trial.returncode == 2 and not json.loads(trial.stdout)["patch"]
    assert "local binding" in trial.stderr and "4:16" in trial.stderr
    assert "--target-site 4:16" not in trial.stderr and "--target-site 6:10" in trial.stderr
    assert (repo / "source.py").read_text() == code
