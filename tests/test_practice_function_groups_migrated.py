"""All return sites must agree with one tested and verified version of the module."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains import function_practice
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as student:
        yield student


def projected(key):
    return f'[item["{key}"] for item in rows]'


def spec(name, keys="ab"):
    rows = [dict(inputs=dict(rows=[dict.fromkeys(keys, v)]), output=[v]) for v in ("x", "y")]
    return dict(name=name, parameters=["rows"], collection=dict(record="item"), examples=rows)


def module(*keys):
    pieces = []
    for i, key in enumerate(keys):
        expr = projected(key) if key else "[]"
        pieces.append(f"def show{i}(rows):\n    return {expr}  # keep {i}\n")
    return "\n".join(pieces)


def teach(world, accept, *, width=2, order=None, specs=None, calls=None, working=None, corrupt=None):
    if specs is None:
        specs = [spec(f"show{i}") for i in (order if order is not None else range(width))]
    source = module(*([None] * width)) if working is None else working

    def check(name, state):
        if calls is not None:
            calls.append(state)
        good = accept(state)
        report = dict(suite_sha256="f" * 64, sources={name: sha256(state.encode()).hexdigest()},
                      passed=["prior"] + (["join"] if good else []), failed=[] if good else ["join"])
        if corrupt:
            corrupt(report)
        return report

    return world.learn_functions(specs, path="shows.py", working=source, checker=check)


def retained(world):
    return [study.value for study in world.s.nodes("FunctionPractice") if world.s.node(study)["attrs"].get("current")]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_one_joint_repair_keeps_order_and_can_be_confirmed_individually_after_restart(world, tmp_path, order):
    calls = []
    goal = ("b", "a")
    solved = module(*goal)
    result = teach(world, lambda code: code == solved, calls=calls, order=order)
    assert result["status"] == "draft" and result["combinations"] == 4
    assert result["file_status"] == "preview"
    assert calls == calls[::-1] and len(calls) == 10 and calls[0] == module(None, None)
    assert set(calls[1:5]) == {module(a, b) for a in "ab" for b in "ab"}
    assert result["checks"]["runs"] == 10 and result["patch"].count("+++") == 1
    for i, key in enumerate(goal):
        assert f"+    return {projected(key)}  # keep {i}" in result["patch"]
    lessons = result["lesson_ids"]
    assert sorted(lessons) == sorted(retained(world)) and len(lessons) == 2
    assert [row["name"] for row in result["functions"]] == [f"show{i}" for i in order]
    world.save(tmp_path / "both")
    with closing(WorldAdapter.load(tmp_path / "both")) as student:
        for i, lesson in zip(order, lessons, strict=True):
            assert student.recall_function(lesson)["status"] == "need_confirmation"
            row = dict(a="x", b="y")
            challenge = [dict(inputs=dict(rows=[row]), output=[row[goal[i]]])]
            confirm = student.challenge_function(lesson, challenge)
            assert confirm["status"] == "confirmed" and not confirm["verification"]["failed"]
            recall = student.recall_function(lesson, path="read.py", working=module(None, None))
            assert recall["status"] == "recalled"
            assert f"+    return {projected(goal[i])}  # keep {i}" in recall["patch"]


def test_use_an_unchanged_companion_and_preserve_the_original_utf8_and_line_endings(world):
    def windows(*keys):
        return "\ufeff" + module(*keys).replace("\n", "\r\n")

    answer = teach(world, lambda source: source == windows("a", "b"), working=windows("a", "a"))
    assert answer["status"] == "draft" and len(answer["lesson_ids"]) == 2
    assert f"+    return {projected('b')}  # keep 1\r\n" in answer["patch"]
    assert not any(line[0] in "+-" and "keep 0" in line for line in answer["patch"].splitlines() if line)


def test_already_correct_examples_and_suite_preserve_the_exact_expression(world):
    existing = module("a", "b").replace('"', "'")
    answer = teach(world, lambda code: code in (existing, module("a", "b")), working=existing)
    assert all(not row["baseline"]["failed"] for row in answer["functions"])
    assert answer["file_status"] == "unchanged" and not answer["patch"]
    assert answer["status"] == "draft" and len(answer["lesson_ids"]) == 2


@pytest.mark.parametrize("fault", ["site", "summary"])
def test_change_after_testing_and_before_readback_invalidates_the_whole_selection(world, monkeypatch, fault):
    read = function_practice._read_program

    def alter(student, trial, site, *args, **options):
        if fault == "site":
            student.s.set_attr(trial, "site", dict(site.observation(), start=0))
        else:
            group, = student.s.nodes("FunctionGroup")
            summary = student.s.node(group)["attrs"]["checks"]
            student.s.set_attr(group, "checks", dict(summary, runs=1))
        read(student, trial, site, *args, **options)

    monkeypatch.setattr(function_practice, "_read_program", alter)
    result = teach(world, lambda code: code == module("a", "b"))
    assert result["file_status"] == "withheld" and result["status"] == "unverified"
    assert not retained(world) and not result["patch"] and not result["lesson_ids"]


def test_only_uncertain_members_ask_questions_without_committing_any_of_the_group(world):
    answer = teach(world, lambda source: source in (module("a", "b"), module("a", "a")))
    assert answer["status"] == "ambiguous" and not answer["patch"] and not answer["lesson_ids"]
    assert not answer["functions"][0]["question"] and answer["functions"][1]["question"]["behaviours"] == 2
    assert not retained(world)


@pytest.mark.parametrize(("keys", "count"), [("aba", 8), ("aabb", 16)])
def test_budget_applies_to_the_product_of_all_alternatives(world, keys, count):
    calls = []
    result = teach(world, lambda s: s == module(*keys), calls=calls, width=len(keys))
    assert result["combinations"] == count
    if count == 8:
        assert result["status"] == "draft" and len(calls) == 18 and len(retained(world)) == 3
    else:
        assert result["status"] == "too_many" and not calls and not result["patch"] and not retained(world)


def test_four_functions_can_fit_under_the_joint_limit(world):
    specs = [spec("show0")] + [spec(f"show{i}", "a") for i in range(1, 4)]
    goal = module("b", "a", "a", "a")
    result = teach(world, lambda source: source == goal, width=4, specs=specs)
    assert result["status"] == "draft" and result["combinations"] == 2 and len(retained(world)) == 4


@pytest.mark.parametrize("failure", ["empty", "contradiction", "no_data", "budget"])
def test_incomplete_sets_are_never_partially_checked(world, failure):
    calls = []
    specs = [spec("show0"), spec("show1")]
    rows = specs[1]["examples"]
    if failure == "empty":
        rows[1]["output"] = ["missing"]
    elif failure == "contradiction":
        rows[1]["inputs"] = rows[0]["inputs"]
    elif failure == "no_data":
        rows.pop()
    else:
        specs = [spec("show0", "abc"), spec("show1", "abc")]
    result = teach(world, lambda s: True, calls=calls, specs=specs)
    assert result["status"] == ("too_many" if failure == "budget" else "unresolved")
    assert not calls and not result["patch"] and not retained(world)


def test_checked_members_are_only_adopted_after_both_translations_survive(world, monkeypatch):
    read = function_practice._readback

    def change(student, text, name, *args, **options):
        if name == "show0":
            text = text.replace('item["a"]', 'item["b"]')
        return read(student, text, name, *args, **options)

    monkeypatch.setattr(function_practice, "_readback", change)
    trial = teach(world, lambda code: code == module("a", "a"))
    assert trial["checks"]["status"] == "selected" and trial["status"] == "unverified"
    assert not retained(world) and not trial["patch"] and not trial["lesson_ids"]


@pytest.mark.parametrize("fault", ["changed_labels", "suite", "unstable", "reordered"])
def test_modified_evidence_during_a_joint_measurement_blocks_both_publications(world, fault):
    calls = []

    def alter(report):
        if len(calls) != 2:
            return
        if fault == "changed_labels":
            node = world.s.nodes("FunctionTrial")[1]
            world.s.set_attr(node, "examples", [])
        if fault == "reordered":
            group, = world.s.nodes("FunctionGroup")
            world.s.set_attr(group, "members", world.s.node(group)["attrs"]["members"][::-1])
        if fault == "suite":
            report["suite_sha256"] = "0" * 64
        if fault == "unstable":
            report.update(passed=["prior", "join"], failed=[])

    res = teach(world, lambda code: code == module("b", "a"), calls=calls, corrupt=alter)
    assert res["status"] in ("stale", "inconsistent")
    assert not res["patch"] and not res["lesson_ids"] and not retained(world)


def test_interrupted_check_does_not_commit_a_partial_lesson(world):
    calls = []

    def broken(code):
        if len(calls) == 7:
            raise TimeoutError("interrupted")
        return True

    with pytest.raises(TimeoutError):
        teach(world, broken, calls=calls)
    world.s.tick(max_steps=1024)
    assert not retained(world)
    retry = teach(world, lambda code: code == module("a", "b"))
    assert retry["status"] == "draft" and len(retained(world)) == 2


@pytest.mark.parametrize("group", [
    [], [spec("show0")], [spec("show0"), spec("show0")], [spec(f"show{i}") for i in range(5)],
    [spec("show0"), dict(spec("show1"), observed=True)], [spec("show0"), dict(spec("show1"), collection=None)],
    [spec("show0"), dict(spec("show1"), parameters=["shelf"])],
])
def test_require_distinct_named_collection_functions_in_the_file(world, group):
    with pytest.raises(ValueError):
        teach(world, lambda code: True, specs=group)
    assert not world.s.nodes("FunctionGroup") and not world.s.nodes("FunctionTrial")


@pytest.mark.parametrize("rule", ["plan", "compare", "choose", "release", "remember"])
def test_no_python_path_around_missing_group_rules(world, rule):
    from substrate.boot_core import load_seeds_into

    load_seeds_into(world.s, world.agent, ("function_practice",))
    assert world.inner.remove_rule(world.inner.rule_names().index(f"function_group_{rule}"))
    with pytest.raises(function_practice.PracticeError):
        teach(world, lambda source: source == module("b", "a"))
    assert not retained(world)


def test_one_conflicting_suite_never_promotes_any_member(world):
    trial = teach(world, lambda code: False)
    assert trial["status"] == "conflict" and not trial["patch"] and not trial["lesson_ids"]
    assert not retained(world)


def test_staged_cli_test_sees_both_helpers_at_once_and_preserves_the_module(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    file = root / "shows.py"
    file.write_text(module("a", "b"))
    contract = tmp_path / "group.json"
    contract.write_text(json.dumps(dict(functions=[spec("show1"), spec("show0")])))
    suite = tmp_path / "test_shows.py"
    suite.write_text("""\
import unittest
from shows import show0, show1


class Together(unittest.TestCase):
    def test_both(self):
        rows = [dict(a="x", b="y")]
        self.assertEqual((show0(rows), show1(rows)), (["y"], ["x"]))
""")
    state = tmp_path / "group"
    cli = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", file.name, "--explain", "--json"]

    def run(*options):
        return subprocess.run([*cli, *options], capture_output=True, text=True, timeout=60)

    assert run("--learn-function", contract).returncode != 0
    result = run("--learn-function", contract, "--test-edits", suite, "--save-session", state)
    assert result.returncode == 0, result.stderr
    assert "4 combinations" in result.stderr and "10 runs" in result.stderr
    reply = json.loads(result.stdout)
    assert reply["status"] == "draft" and reply["checks"]["status"] == "selected"
    assert file.read_text() == module("a", "b")
    assert f"+    return {projected('b')}  # keep 0" in reply["patch"]
    assert f"+    return {projected('a')}  # keep 1" in reply["patch"]
    lesson, _ = reply["lesson_ids"]
    evidence = tmp_path / "challenge.json"
    evidence.write_text(json.dumps(dict(examples=[dict(inputs=dict(rows=[dict(a="x", b="y")]), output=["x"])])))
    more = run("--load-session", state, "--lesson", str(lesson), "--learn-function", evidence)
    assert more.returncode == 0, more.stderr
    assert json.loads(more.stdout)["status"] == "confirmed" and file.read_text() == module("a", "b")
