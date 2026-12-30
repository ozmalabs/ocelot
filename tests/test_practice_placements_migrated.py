"""Observe every placement the graph proposes. Never supply the target positions."""
from contextlib import closing
import hashlib
from itertools import combinations
import json
import shutil
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer, code_practice
from substrate.world_adapter import WorldAdapter


TEXT = "a = 3\nb = 3\nc = 3\n"
WORDS = "swap 3 for 6"
SINGLES = [(0,), (1,), (2,)]
PAIRS = list(combinations(range(3), 2))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                            unit="integer", instruction="swap 1 for 4")
        second = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                             lesson_id=first["lesson_ids"][0], instruction="swap 2 for 5")
        assert second["pattern"] == "supported"
        yield world


def report(path, text, results):
    return dict(sources={path: digest(text)}, suite_sha256=digest("unit"),
                passed=[name for name, ok in results.items() if ok],
                failed=[name for name, ok in results.items() if not ok])


def observe(calls, passing):
    def checker(path, text):
        changed = tuple(i for i, row in enumerate(text.splitlines()) if row.endswith("6"))
        calls.append(changed)
        return report(path, text, dict(goal=changed in passing, control=True))
    return checker


def ask(agent, checker, text=TEXT, **options):
    return agent.preview_working_edits("p.py", text, instruction=WORDS, checker=checker, **options)


@pytest.mark.parametrize("passing,verdict,expected", [
    ([()], "already_satisfied", []),
    ([(1,), (1, 2)], "selected", SINGLES),
    ([(2,), (0,)], "ambiguous", SINGLES),
    ([(0, 2)], "selected", SINGLES + PAIRS),
    ([(0, 2), (1, 2)], "ambiguous", SINGLES + PAIRS),
    ([(0, 1, 2)], "no_match", SINGLES + PAIRS),
    ([], "no_match", SINGLES + PAIRS),
])
def test_minimal_success_requires_a_complete_batch(agent, passing, verdict, expected):
    calls = []
    edit = ask(agent, observe(calls, passing))
    checks = edit["checks"]
    assert checks["status"] == verdict and checks["count"] == 3
    assert calls == [(), *expected]
    assert [tuple(s["line"] - 1 for s in t["sites"]) for t in checks["tested"]] == expected
    assert len(checks["matches"]) == len(set(expected).intersection(passing))
    if verdict == "selected":
        assert edit["changed"] == [i + 1 for i in passing[0]]
        assert [edit["changed_sites"]] == checks["matches"]
        assert edit["after"] == next(r["sha256"] for r in checks["tested"] if not r["failed"])
        assert edit["comparison"]["fixed"] == ["goal"] and edit["comparison"]["preserved"] == 1
    else:
        assert not edit["patch"] and edit["after"] == edit["before"] and "comparison" not in edit
        assert not agent.s.node(NodeID(edit["request_id"]))["attrs"].get("receipt")


def test_pair_interactions_are_measured_even_if_the_singles_look_right(agent):
    def checker(path, text):
        a, b, c = (line.endswith("6") for line in text.splitlines())
        return report(path, text, dict(left=a, right=b or (a and c), keep=not (a and b)))

    edit = ask(agent, checker)
    assert edit["changed"] == [1, 3]
    assert [t["failed"] for t in edit["checks"]["tested"]] == [
        ["right"], ["left"], ["left", "right"], ["keep"], [], ["left"]]
    assert edit["comparison"]["fixed"] == ["left", "right"]


@pytest.mark.parametrize("text,state", [
    ("a = 7\n", "no_alternative"),
    ("a = 3\nb = 6\n", "review_scope"),
    ("a = 3\n" * 11, "too_many"),
])
def test_stop_before_measuring_any_candidates(agent, text, state):
    calls = []
    held = ask(agent, observe(calls, [(0,)]), text)
    assert not held["patch"] and len(calls) == 1
    assert held["checks"]["status"] == state and not held["checks"]["tested"]


def test_exact_budget_includes_every_pair(agent):
    calls = []
    edit = ask(agent, observe(calls, [(8, 9)]), "a = 3\n" * 10)
    assert edit["changed"] == [9, 10] and len(calls) == len(set(calls)) == 56


@pytest.mark.parametrize("error", ["source", "original", "names", "suite", "withdraw", "exception"])
def test_an_interrupted_measurement_cannot_finish_on_a_future_tick(agent, error):
    calls = []
    run = observe(calls, [(0, 1)])

    def checker(path, text):
        observation = run(path, text)
        if error == "original":
            observation["sources"][path] = digest("unrelated")
        if len(calls) == 7:
            if error == "source":
                observation["sources"][path] = digest(TEXT)
            if error == "names":
                observation["passed"].remove("control")
            if error == "suite":
                observation["suite_sha256"] = digest("another suite")
            if error == "withdraw":
                lesson, = agent.s.nodes("BindingPractice")
                assert binding_transfer.withdraw(agent, lesson, agent.s.nodes("BindingExample")[-1])
            if error == "exception":
                raise ValueError("observer stopped")
        return observation

    with pytest.raises(ValueError):
        ask(agent, checker)
    assert len(calls) == (1 if error == "original" else 7)
    agent.s.tick(max_steps=1024)
    trial, = agent.s.nodes("BindingExperiment")
    assert agent.s.node(trial)["attrs"].get("readings") is None
    assert not any(agent.s.node(n)["attrs"].get("receipt") for n in agent.s.nodes("BindingRequest"))
    assert not agent.s.nodes("BindingCheck")
    if error != "withdraw":
        assert ask(agent, run)["changed"] == [1, 2]


@pytest.mark.parametrize("name", ["binding_plan_placements", "binding_check_placements",
                                  "binding_readback", "binding_assess", "binding_remember"])
def test_missing_rules_never_yield_an_unchecked_preview(agent, name):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(name))
    with pytest.raises(ValueError):
        ask(agent, observe([], [(0,)]), "a = 3\n")
    assert not agent.s.nodes("BindingCheck")


def test_independent_refutation_survives_a_new_passing_measurement(agent, tmp_path):
    proposal = ask(agent, observe([], [(1, 2)]))
    independent = dict(suite_sha256=digest("independent"), passed=[], failed=["critical"])
    before = dict(independent, sources={"p.py": proposal["before"]}, passed=["critical"], failed=[])
    after = dict(independent, sources={"p.py": proposal["after"]})
    bad = agent.record_code_checks(proposal["request_id"], parent=before, candidate=after)
    agent.save(tmp_path / "reviewed")
    with closing(WorldAdapter.load(tmp_path / "reviewed")) as restored:
        held = ask(restored, observe([], [(1, 2)]))
        assert not held["patch"] and held["pattern"] == "refuted"
        assert held["refutations"][0]["comparison_id"] == bad["comparison_id"]
        assert ask(restored, observe([], [(2,)]))["changed"] == [3]


def test_saved_callback_lesson_keeps_its_argument_and_context_after_restart(agent, tmp_path):
    old = "u=x=>{\n  send(x);\n};\nv=y=>{\n  return stop(y);\n};\n"
    new = old.replace("x=>{\n", "x=>{\n  if(!x)return;\n").replace("y=>{\n", "y=>{\n  if(!y)return;\n")
    first = agent.preview_working_edits("sample.mjs", new, parent=old, unit="arrow_function/*")
    code = "v=n=>{\n  submit(n);\n};\ny=t=>{\n  go(t);\n};\n"
    run = []

    def check(path, text):
        run.append(text)
        return report(path, text, dict(guard="if(!t)" in text, keep="if(!n)" not in text))

    agent.save(tmp_path / "demo")
    with closing(WorldAdapter.load(tmp_path / "demo")) as w:
        args = dict(path="js/other.mjs", working=code, lesson_id=first["lesson_ids"][0])
        assert not w.preview_working_edits(**args)["patch"]
        edit = w.preview_working_edits(**args, checker=check)
        assert len(run) == 3 and edit["changed"] == [4]
        assert edit["after"] == digest(code.replace("  go", "  if(!t)return;\n  go"))
        assert not w.preview_working_edits(**args)["patch"]


def test_no_target_or_second_source_can_slip_into_a_measured_request(agent):
    calls = []
    check = observe(calls, [])
    for options in [dict(target_sites=["1:5"]), dict(within=True), dict(observations={}), dict(parent=TEXT)]:
        with pytest.raises(ValueError):
            ask(agent, check, **options)
    with pytest.raises(ValueError):
        code_practice.preview_files(agent, {"p.py": TEXT, "q.py": TEXT}, checker=check, instruction=WORDS)
    assert not calls


def test_refuse_missing_duplicate_or_excessive_checks(agent):
    for failed in [[], ["x", "x"], [str(i) for i in range(129)]]:
        def invalid(path, text):
            return dict(report(path, text, {}), failed=failed)
        with pytest.raises(ValueError):
            ask(agent, invalid)


@pytest.mark.skipif(not shutil.which("bwrap"), reason="local Python checks need bubblewrap")
@pytest.mark.parametrize("by_words", [True, False])
def test_cli_observes_disposable_versions_and_leaves_the_source_untouched(agent, tmp_path, by_words):
    root = tmp_path / "source"
    root.mkdir()
    code = "def a():return 3\ndef b():return 3\ndef c():return 3\n"
    (root / "bill.py").write_text(code)
    tests = tmp_path / "test_values.py"
    tests.write_text("import bill, unittest\nclass Values(unittest.TestCase):\n"
                     "    def test_a(self): self.assertEqual(bill.a(), 6)\n"
                     "    def test_b(self): self.assertEqual(bill.b(), 3)\n"
                     "    def test_c(self): self.assertEqual(bill.c(), 6)\n")
    if by_words:
        command = ["--ask-edit", WORDS]
    else:
        old = "def x():return 3\ndef y():return 3\n"
        demo = agent.preview_working_edits("example.py", old.replace("3", "6"), parent=old, unit="integer")
        command = ["--recall-edits", str(demo["lesson_ids"][0])]
    agent.save(tmp_path / "session")
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--load-session", tmp_path / "session",
                             "--root", root, "--file", "bill.py", *command, "--test-edits", tests,
                             "--save-session", tmp_path / "checked", "--json", "--explain"],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    edit = json.loads(result.stdout)
    assert edit["changed"] == [1, 3] and len(edit["checks"]["tested"]) == 6
    assert edit["comparison"]["preserved"] == 1 and len(edit["comparison"]["fixed"]) == 2
    assert (root / "bill.py").read_text() == code and list(root.iterdir()) == [root / "bill.py"]
    with closing(WorldAdapter.load(tmp_path / "checked")) as restored:
        check, = restored.s.nodes("BindingCheck")
        assert check.value == edit["comparison"]["comparison_id"]


FORM_OLD = "def a(x, y): return scale(2) + 5 + x + y\ndef b(x, y, z): return scale(2) + 5 + x + y + z\n"
FORM_NEW = FORM_OLD.replace("scale(2) + 5", "scale(5)")
BILLS = ("def scale(n): return n * 3\n"
         "def retail(n): return scale(2) + n + 10\n"
         "def existing(n): return scale(2) + n + 15\n"
         "def wholesale(n): return scale(2) + n + 7 + 8\n")


@pytest.fixture
def grouped():
    with closing(WorldAdapter(seeds=())) as world:
        demo = world.preview_working_edits("show.py", FORM_NEW, parent=FORM_OLD, within=True)
        lesson, = demo["lesson_ids"]
        yield world, dict(lesson_id=lesson, within=True)


def bill_checks(calls, passing, *, protected=()):
    def checker(path, text):
        changed = tuple(i for i, line in enumerate(text.splitlines(), 1) if "scale(n) +" in line)
        calls.append(changed)
        return report(path, text, dict(goal=changed in passing, control=not set(protected).intersection(changed)))
    return checker


@pytest.mark.parametrize("passing,protected,status,expected", [
    ([()], (), "already_satisfied", []),
    ([(4,)], (), "selected", [4]),
    ([(2,), (4,)], (), "ambiguous", []),
    ([(2, 3), (2, 4)], (3,), "selected", [2, 4]),
    ([(2, 3), (2, 4)], (), "ambiguous", []),
    ([(2, 3)], (3,), "no_match", []),
    ([(2, 3, 4)], (), "no_match", []),
])
def test_checks_can_select_complete_subtrees_without_teaching_an_answer(grouped, passing, protected, status, expected):
    world, opts = grouped
    calls = []
    checker = bill_checks(calls, passing, protected=protected)
    answer = world.preview_working_edits("bills.py", BILLS, **opts, checker=checker)
    assert answer["checks"]["status"] == status and answer["changed"] == expected
    assert bool(answer["patch"]) == bool(expected)
    assert [w["first"] for w in answer["windows"]] == expected
    assert calls[0] == () and len(calls) == (1 if () in passing else 4 if (4,) in passing else 7)
    if expected:
        chosen, = [item for item in answer["checks"]["tested"] if [s["line"] for s in item["sites"]] == expected]
        assert chosen["sha256"] == answer["after"] and answer["comparison"]["status"] == "improved"
    assert len(world.s.neighbours(NodeID(opts["lesson_id"]), "binding_example")) == 2
    pending = world.preview_working_edits("bills.py", BILLS, target_sites=["2:23"], **opts)
    assert not pending["patch"] and pending["questions"][0]["options"]["use"] == "scale(n)"


@pytest.mark.parametrize("broken", ["structure", "suite", "evidence", "plan", "selection", "readback"])
def test_failed_group_trials_cannot_publish_or_resume(grouped, broken, monkeypatch):
    from dataclasses import replace

    world, opts = grouped
    split, calls = code_practice.units, []
    rules = dict(plan="binding_plan_placements", selection="binding_check_placements", readback="binding_readback")
    if broken in rules:
        assert world.inner.remove_rule(world.inner.rule_names().index(rules[broken]))

    def partial(text, language, unit, stage, **kwargs):
        rows = split(text, language, unit, stage, **kwargs)
        if broken == "structure" and stage == "proposal":
            return [replace(row, groups=()) for row in rows]
        return rows

    monkeypatch.setattr(code_practice, "units", partial)
    check = bill_checks(calls, [(2, 4)])

    def measure(path, text):
        result = check(path, text)
        if broken == "suite" and len(calls) == 4:
            result["suite_sha256"] = digest("other suite")
        if broken == "evidence" and len(calls) == 2:
            lesson = NodeID(opts["lesson_id"])
            binding_transfer.withdraw(world, lesson, next(iter(world.s.neighbours(lesson, "binding_example"))))
        return result

    with pytest.raises(ValueError):
        world.preview_working_edits("bills.py", BILLS, checker=measure, **opts)
    if broken == "structure":
        assert calls == [()]
    world.s.tick(max_steps=1024)
    assert not world.s.nodes("BindingCheck")


def test_a_single_demonstration_cannot_request_a_measured_guess(grouped):
    world, opts = grouped
    lesson = NodeID(opts["lesson_id"])
    binding_transfer.withdraw(world, lesson, next(iter(world.s.neighbours(lesson, "binding_example"))))
    calls = []
    reply = world.preview_working_edits("bills.py", BILLS, **opts, checker=bill_checks(calls, [(2,)]))
    assert not reply["patch"] and calls == [()]


@pytest.mark.skipif(not shutil.which("bwrap"), reason="local Python checks need bubblewrap")
def test_trusted_checks_can_choose_a_pair_inside_expressions_after_restart(grouped, tmp_path):
    world, opts = grouped
    root = tmp_path / "repo"
    root.mkdir()
    (root / "bills.py").write_text(BILLS)
    suite = tmp_path / "test_bills.py"
    suite.write_text("import unittest, bills\nclass Prices(unittest.TestCase):\n"
                     "    def test_retail(self): self.assertEqual(bills.retail(4), 22)\n"
                     "    def test_existing(self): self.assertEqual(bills.existing(4), 25)\n"
                     "    def test_wholesale(self): self.assertEqual(bills.wholesale(4), 27)\n")
    world.save(tmp_path / "saved")
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", "bills.py", "--within",
           "--load-session", tmp_path / "saved", "--recall-edits", str(opts["lesson_id"]), "--json"]
    result = subprocess.run([*cmd, "--test-edits", suite, "--save-session", tmp_path / "preview"],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    reply = json.loads(result.stdout)
    assert reply["changed"] == [2, 4] and len(reply["checks"]["tested"]) == 6
    assert (root / "bills.py").read_text() == BILLS
    with closing(WorldAdapter.load(tmp_path / "preview")) as saved:
        again = saved.preview_working_edits("bills.py", BILLS, **opts)
        assert [w["first"] for w in again["windows"]] == [2, 3, 4] and not again["patch"]


@pytest.mark.parametrize("impact,expected", [
    ("silent", [(3, 3)]), ("loss", []), ("interaction", []), ("switch", []),
])
def test_only_report_sites_with_no_contrast_in_any_available_comparison(grouped, impact, expected):
    world, opts = grouped
    observations = []

    def judge(path, text):
        lines = tuple(i for i, s in enumerate(text.splitlines(), 1) if "scale(n) +" in s)
        observations.append(lines)
        outcomes = dict(a=2 in lines, b=4 in lines, guard=True)
        if impact == "loss" and lines == (3,):
            outcomes["guard"] = False
        if impact == "interaction" and lines == (3, 4):
            outcomes["guard"] = False
        if impact == "switch" and lines == (2, 3):
            outcomes.update(a=False, b=True)
        return report(path, text, outcomes)

    result = world.preview_working_edits("bills.py", BILLS, **opts, checker=judge)
    assert result["changed"] == [2, 4] and len(observations) == 7
    alerts = result["checks"].get("unchanged_outcomes", [])
    assert [(a["site"]["line"], a["comparisons"]) for a in alerts] == expected
    request = world.s.node(NodeID(result["request_id"]))["attrs"]
    lines = request["document"]["lines"]
    assert [(lines[a["index"]], a["comparisons"]) for a in request["effect"]["unchanged_outcomes"]] == expected


def test_one_early_success_leaves_indistinguishable_sites_to_review(grouped):
    world, opts = grouped
    calls = []
    reply = world.preview_working_edits("bills.py", BILLS, **opts,
                                        checker=bill_checks(calls, [(2,)], protected=(3,)))
    assert reply["changed"] == [2] and calls == [(), (2,), (3,), (4,)]
    assert reply["checks"]["unchanged_outcomes"] == [dict(site=dict(line=4, column=26), comparisons=1)]
