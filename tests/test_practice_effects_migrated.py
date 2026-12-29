"""A function example can distinguish otherwise interchangeable edit locations."""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer, function_practice
from substrate.world_adapter import WorldAdapter


SOURCE = "def due(n):\n    return n * 3 + 3\n"
WORDS = "swap 3 for 6"


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                            unit="integer", instruction="swap 1 for 4")
        taught = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                             lesson_id=first["lesson_ids"][0], instruction="swap 2 for 5")
        assert taught["pattern"] == "supported"
        yield world


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def observation(source, pairs, **opts):
    spec = dict(name="due", parameters=["n"], examples=[dict(inputs={"n": x}, output=y) for x, y in pairs])
    return dict(sources={"p.py": digest(source)}, function={**spec, **opts})


def ask(agent, pairs, source=SOURCE, **options):
    report = observation(source, pairs, **options)
    return agent.preview_working_edits("p.py", source, instruction=WORDS, observations=report)


def test_choose_either_change_on_the_same_line_without_a_position(agent, tmp_path):
    assert not agent.preview_working_edits("p.py", SOURCE, instruction=WORDS)["patch"]
    first = ask(agent, [(1, 9)])
    assert first["effect"]["matches"] == [dict(line=2, column=c) for c in (16, 20)]
    assert not first["patch"] and not first.get("scope_options")
    assert first["questions"] == [dict(function="due", inputs={"n": 0}, outputs=[3, 6])]
    agent.save(tmp_path / "asked")
    for answer, col, formula in [(3, 16, "n * 6 + 3"), (6, 20, "n * 3 + 6")]:
        with closing(WorldAdapter.load(tmp_path / "asked")) as restored:
            edit = ask(restored, [(1, 9), (0, answer)])
            assert edit["effect"]["status"] == "selected"
            assert edit["effect"]["baseline"]["failed"] == ([0] if answer == 3 else [0, 1])
            assert edit["after"] == digest(SOURCE.replace("n * 3 + 3", formula))
            assert edit["changed_sites"] == edit["effect"]["matches"] == [dict(line=2, column=col)]
            assert not restored.preview_working_edits("p.py", SOURCE, instruction=WORDS)["patch"]


@pytest.mark.parametrize("formula,labels,status", [
    ("n * 3 + 3", [(1, 6)], "already_satisfied"),
    ("n + 3", [(1, 2)], "no_match"),
    ("n * 3 + 3", [(1, 9), (1, 8)], "no_match"),
    ("3 + n + 3", [(0, 9)], "ambiguous"),
    ("n + 7", [(1, 7)], "no_alternative"),
    ("n + 3 + 6", [(1, 13)], "review_scope"),
    ("n" + " + 3" * 17, [(0, 54)], "too_many"),
    ("n * 3", [(500000000, 0)], "outside_range"),
    ("n * 3 + 3", [(500000000, 1500000006)], "outside_range"),
    ("(n * 3) * 0", [(1000000000, 8)], "outside_range"),
])
def test_refuse_untested_ambiguous_and_unsafe_changes(agent, formula, labels, status):
    edit = ask(agent, labels, SOURCE.replace("n * 3 + 3", formula))
    assert edit["effect"]["status"] == status
    assert edit["status"] == ("no_change" if status == "already_satisfied" else "needs_clarification")
    assert not edit["patch"] and not edit["questions"] and edit["after"] == edit["before"]
    assert not agent.s.node(NodeID(edit["request_id"]))["attrs"].get("receipt")


def test_only_ask_about_a_fresh_safe_separating_input(agent):
    for probes in [[1], [500000000], [1, 500000000]]:
        held = ask(agent, [(1, 9)], probes=[{"n": n} for n in probes])
        assert held["effect"]["status"] == "ambiguous" and not held["patch"] and not held["questions"]
    data = ask(agent, [(1, 9)], probes=[dict(n=1), dict(n=10)])
    assert data["questions"] == [dict(function="due", inputs={"n": 10}, outputs=[36, 63])]
    multi = SOURCE.replace("n * 3 + 3", "3 * n * n + 3 * n + 3")
    choice = ask(agent, [(1, 12)], multi)
    question, = choice["questions"]
    assert len(question["outputs"]) == 3
    n = question["inputs"]["n"]
    assert question["outputs"] == sorted([6*n*n + 3*n + 3, 3*n*n + 6*n + 3, 3*n*n + 3*n + 6])


def test_compare_only_within_the_measured_return_and_preserve_other_bytes(agent):
    source = ("header = 3\r\ndef other(n): return n + 3\r\n"
              "def due(x, y):\r\n    \"π stays 3\"\r\n    return 3 * x + y * 3  # end\r\n")
    edit = ask(agent, [], source, parameters=["x", "y"], examples=[dict(inputs=dict(x=2, y=4), output=30)])
    expected = source.replace("y * 3", "y * 6")
    assert edit["effect"]["count"] == 2 and edit["changed"] == [5]
    assert edit["after"] == digest(expected)
    assert len(agent.s.nodes("BindingExample")) == 2
    assert not agent.s.nodes("FunctionPractice")


def test_an_independent_counterexample_still_withholds_a_unique_match(agent):
    edit = ask(agent, [(0, 6)])
    def check(stage, passed, failed):
        return dict(suite_sha256=digest("extra"), sources={"p.py": edit[stage]}, passed=passed, failed=failed)
    comparison = agent.record_code_checks(edit["request_id"], parent=check("before", ["keep"], ["due"]),
                                          candidate=check("after", ["due"], ["keep"]))
    assert comparison["status"] == "regressed"
    held = ask(agent, [(0, 6)])
    assert not held["patch"] and held["refutations"][0]["comparison_id"] == comparison["comparison_id"]


def test_validate_the_function_contract_and_its_files(agent):
    valid = observation(SOURCE, [(0, 6)])
    fn = valid["function"]
    for bad in [None, {}, dict(fn, other="value"), dict(fn, name="missing"), dict(fn, examples=[]),
                dict(fn, parameters=["m"]), dict(fn, parameters=[]), dict(fn, parameters=["n", "n"]),
                dict(fn, examples=[dict(inputs=dict(n=True), output=0)]), dict(fn, probes=[{}])]:
        with pytest.raises(ValueError):
            agent.preview_working_edits("p.py", SOURCE, instruction=WORDS, observations=dict(valid, function=bad))
    for bad in [dict(valid, runs=[]), dict(valid, sources={"p.py": "0" * 64})]:
        with pytest.raises(ValueError):
            agent.preview_working_edits("p.py", SOURCE, instruction=WORDS, observations=bad)
    with pytest.raises(ValueError):
        agent.preview_working_edits("p.py", SOURCE, instruction=WORDS, observations=valid, target_sites=["2:16"])
    with pytest.raises(ValueError):
        ask(agent, [(0, 6)], SOURCE.replace("n * 3", "call(n)"))
    assert not agent.s.nodes("BindingExperiment")


@pytest.mark.parametrize("name", ["binding_plan_effect", "binding_test_effect", "binding_readback"])
def test_an_unavailable_rule_cannot_fall_back_to_an_unchecked_prediction(agent, name):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(name))
    with pytest.raises(ValueError):
        ask(agent, [(0, 6)], SOURCE.replace("n * 3 + 3", "3 + n"))


def test_a_different_rendering_cannot_be_substituted_after_checking(agent, monkeypatch):
    read = function_practice.read_alternative

    def wrong(*args):
        return dict(read(*args), sha256=digest("somewhere else"))

    monkeypatch.setattr(function_practice, "read_alternative", wrong)
    with pytest.raises(ValueError, match="confirm the rendered edit"):
        ask(agent, [(0, 6)])
    assert not any(agent.s.node(r)["attrs"].get("receipt") for r in agent.s.nodes("BindingRequest"))


def test_switch_an_operation_without_touching_the_other_call(agent):
    lesson = None
    for old, new, args in [("diff", "blend", "x, y"), ("keep", "mean", "m, n")]:
        result = agent.preview_working_edits(
            "training.py", f"def start(): return {new}({args})\n", parent=f"def start(): return {old}({args})\n",
            unit="call" if lesson is None else None, instruction=f"shift {old} to {new}", lesson_id=lesson)
        lesson, = result["lesson_ids"]
    source = "def due(a,b): return min(a, b) * 2 + min(b, a)\n"
    report = observation(source, [], parameters=["a", "b"], examples=[dict(inputs=dict(a=2, b=3), output=7)])
    edit = agent.preview_working_edits("p.py", source, instruction="shift min to max", observations=report)
    assert edit["effect"]["count"] == 2
    assert edit["after"] == digest(source.replace("min(b", "max(b"))
    assert "+def due(a,b): return min(a, b) * 2 + max(b, a)" in edit["patch"]


@pytest.mark.parametrize("mutation", ["withdraw", "replace_labels", "remove_plan"])
def test_recheck_support_after_reading_the_possible_edits(agent, monkeypatch, mutation):
    read = function_practice.read_alternative

    def interrupt(*args):
        monkeypatch.setattr(function_practice, "read_alternative", read)
        trial, = agent.s.nodes("BindingExperiment")
        if mutation == "withdraw":
            practice, = agent.s.nodes("BindingPractice")
            binding_transfer.withdraw(agent, practice, agent.s.nodes("BindingExample")[0])
        elif mutation == "replace_labels":
            agent.s.set_attr(trial, "examples", [dict(inputs=dict(n=0), output=3)])
        else:
            agent.s.set_attr(trial, "plan", None)
        return read(*args)

    monkeypatch.setattr(function_practice, "read_alternative", interrupt)
    with pytest.raises(ValueError):
        ask(agent, [(1, 9), (0, 6)])
    assert not any(agent.s.node(r)["attrs"].get("receipt") for r in agent.s.nodes("BindingRequest"))


def test_cli_asks_about_a_value_and_reads_the_same_lesson_after_a_restart(agent, tmp_path):
    agent.save(tmp_path / "taught")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "p.py").write_text(SOURCE)

    def run(start, end, examples, status):
        file = tmp_path / "examples.json"
        file.write_text(json.dumps(observation(SOURCE, examples)))
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", "p.py",
                   "--load-session", tmp_path / start, "--save-session", tmp_path / end,
                   "--ask-edit", WORDS, "--observations", file, "--explain", "--json"]
        output = subprocess.run(command, timeout=30, capture_output=True, text=True,
                                cwd=Path(__file__).resolve().parents[1])
        assert output.returncode == status, output
        assert (root / "p.py").read_text() == SOURCE
        return json.loads(output.stdout), output.stderr

    first, question = run("taught", "asked", [(1, 9)], 2)
    assert "What should due(n=0) return?" in question and not first["patch"]
    second, reply = run("asked", "answered", [(1, 9), (0, 6)], 0)
    assert "2 alternatives checked" in reply
    assert second["lesson_ids"] == first["lesson_ids"] and second["effect"]["status"] == "selected"
    assert second["changed_sites"] == [dict(line=2, column=20)] and "+    return n * 3 + 6" in second["patch"]
