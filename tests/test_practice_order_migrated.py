"""Order is a learned preference between lessons, always subject to fresh checks."""
from contextlib import closing
from hashlib import sha256
import json
import shutil
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from substrate.world_adapter import WorldAdapter


def digest(text):
    return sha256(text.encode()).hexdigest()


def teach(world, word):
    first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                        instruction=f"{word} 1 for 4")
    lesson, = first["lesson_ids"]
    second = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                         lesson_id=lesson, instruction=f"{word} 2 for 5")
    assert second["pattern"] == "supported"
    return lesson


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        teach(world, "provide")
        teach(world, "consume")
        yield world


def issue(world, b=3, *, reverse=False, reorder=True, joint=True, same=False, on_run=None):
    def program(x, y):
        return f"key = {x}\nused = {y}\n"

    calls = []

    def measure(path, code):
        calls.append(code)
        if on_run:
            on_run(len(calls))
        x, y = (int(line.split("= ")[1]) for line in code.splitlines())
        tests = dict(x=x == b + 3, y=y == b + 4)
        if joint:
            tests["x" if reverse else "y"] = all(tests.values())
        return dict(sources={path: digest(code)}, suite_sha256=digest(str((b, reverse, joint))),
                    passed=[k for k in tests if tests[k]], failed=[k for k in tests if not tests[k]])

    word = "provide" if same else "consume"
    steps = [f"{word} {b + 1} for {b + 4}", f"provide {b} for {b + 3}"]
    result = world.preview_edit_sequence(f"cost{b}.py", program(b, b + 1), steps, checker=measure, reorder=reorder)
    if result["patch"]:
        assert result["after"] == digest(program(b + 3, b + 4)) == digest(calls[-1])
        assert result["comparison"]["fixed"] == ["x", "y"]
    return result, len(calls)


def test_save_the_enabling_lesson_and_use_it_on_different_material(agent, tmp_path):
    initial, n = issue(agent)
    assert n == 7 and initial["order"] == [1, 0] and not initial["order_evidence"]
    second, first = initial["lesson_ids"]
    agent.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as world:
        strict, n = issue(world, 10, reorder=False)
        assert n == 2 and strict["pattern"] == "no_progress" and not strict["order_evidence"]
        new, n = issue(world, 10)
        assert n == 5 and [s["index"] for s in new["steps"]] == [1, 0]
        assert new["order_evidence"] == [dict(first=first, second=second, sequence_id=initial["request_id"],
                                               attempt=2, outcome="no_progress")]
        # Reverse the dependency. The hint wastes a measurement pair
        # but cannot license a bad edit or block the other order.
        flipped, n = issue(world, 20, reverse=True)
        assert n == 7 and flipped["order"] == [0, 1]
        assert [s["index"] for s in flipped["steps"]] == [1, 0, 1]
        assert flipped["order_evidence"] == new["order_evidence"]
        world.save(tmp_path / "conflict")
    with closing(WorldAdapter.load(tmp_path / "conflict")) as world:
        unknown, n = issue(world, 30)
        assert n == 7 and unknown["order"] == [1, 0] and not unknown["order_evidence"]


@pytest.mark.parametrize("case", ["ordinary", "same_practice", "changed_examples", "refuted",
                                  "missing_receipt", "altered_order", "history", "no_learning"])
def test_require_the_actual_transition_and_live_support(agent, case):
    if case == "no_learning":
        assert agent.inner.remove_rule(agent.inner.rule_names().index("binding_observe_order"))
    first, _ = issue(agent, joint=case != "ordinary", same=case == "same_practice")
    assert first["patch"]
    request = NodeID(first["request_id"])
    if case == "changed_examples":
        more = agent.preview_working_edits("third.py", "d = 45\n", parent="d = 42\n",
                                            instruction="provide 42 for 45", lesson_id=first["lesson_ids"][1])
        assert more["pattern"] == "supported"
    elif case == "refuted":
        def checks(key, ok):
            return dict(suite_sha256=digest("another suite"), sources={"cost3.py": first[key]},
                        passed=["extra"] if ok else [], failed=[] if ok else ["extra"])

        result = agent.record_code_checks(first["request_id"], parent=checks("before", True),
                                          candidate=checks("after", False))
        assert result["regressed"] == ["extra"]
    elif case == "missing_receipt":
        agent.s.set_attr(request, "receipt", None)
        agent.s.set_attr(request, "rendered", None)
    elif case == "altered_order":
        cue, = agent.s.node(request)["attrs"]["observed_order"]
        agent.s.set_attr(request, "observed_order", [dict(cue, attempt=0)])
    elif case == "history":
        agent.s.set_attr(request, "history", [])
    later, n = issue(agent, 10)
    assert n == 7 and later["order"] == [1, 0] and not later["order_evidence"]


def test_many_uses_of_a_lesson_cannot_identify_one_instruction(agent):
    first, _ = issue(agent)
    assert first["patch"]
    names = ["consume 11 for 14", "provide 10 for 13", "provide 12 for 15"]

    def measure(path, text):
        x, y, z = map(int, text.splitlines())
        checks = dict(x=x == 13, y=y == 14 and x == 13, z=z == 15)
        return dict(sources={path: digest(text)}, suite_sha256=digest("more"),
                    passed=[k for k in checks if checks[k]], failed=[k for k in checks if not checks[k]])

    edit = agent.preview_edit_sequence("more.py", "10\n11\n12\n", names, checker=measure, reorder=True)
    assert edit["after"] == digest("13\n14\n15\n") and not edit["order_evidence"]
    assert [s["index"] for s in edit["steps"]] == [0, 1, 0, 2]


def test_evidence_is_checked_again_before_confirming(agent):
    previous, _ = issue(agent)

    def withdraw(n):
        if n == 5:
            agent.s.set_attr(NodeID(previous["request_id"]), "observed_order", [])

    result, n = issue(agent, 20, on_run=withdraw)
    assert n == 5 and result["pattern"] == "unconfirmed"
    assert not result["patch"] and result["after"] == result["before"]


def test_the_adapter_does_not_replace_the_graph(agent):
    assert agent.inner.remove_rule(agent.inner.rule_names().index("binding_recall_order"))
    with pytest.raises(ValueError, match="graph did not finish"):
        issue(agent)
    assert issue(agent, 12, reorder=False, reverse=True)[0]["patch"]


@pytest.mark.skipif(not shutil.which("bwrap"), reason="requires disposable checks")
def test_explain_the_previous_evidence_at_the_cli(agent, tmp_path):
    initial, _ = issue(agent)
    root = tmp_path / "src"
    root.mkdir()
    source = root / "example.py"
    source.write_text("rate = 34\nfee = 35\n")
    tests = tmp_path / "test_fees.py"
    tests.write_text("import example, unittest\nclass Rates(unittest.TestCase):\n"
                     "    def test_rate(self): self.assertEqual(example.rate, 37)\n"
                     "    def test_combined(self): self.assertEqual(example.rate + example.fee, 75)\n")
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps(["consume 35 for 38", "provide 34 for 37"]))
    agent.save(tmp_path / "saved")
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", source.name,
                             "--load-session", tmp_path / "saved", "--sequence-edits", steps,
                             "--test-edits", tests, "--json", "--explain", "--allow-reordering"],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["order"] == [1, 0] and len(data["steps"]) == 2
    assert data["order_evidence"][0]["sequence_id"] == initial["request_id"]
    assert f"Sequence {initial['request_id']} suggests trying lesson" in result.stderr
    assert source.read_text() == "rate = 34\nfee = 35\n"
