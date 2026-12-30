"""Behavioral and dependency checks for the graph's learned function vocabulary."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.gen_function_practice_seed import OUT, build_seed, seed_text
from substrate.boot_core import CORE_SEEDS
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID
from substrate_rs._native import InadmissibleEdge

TRAIN = (-4, -2, 0, 1, 3, 7)


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def cost(x):
    return x * x + 1


def bundle(v):
    return cost(v) ** 2


def rows(fn, values=TRAIN, arg="x"):
    return [{"inputs": {arg: x}, "output": fn(x)} for x in values]


def admitted(agent, fn=cost, name="cost"):
    draft = agent.learn_function(name, ["x"], rows(fn))
    assert draft["status"] == "draft" and not draft["reusable"]
    lesson, = draft["lesson_ids"]
    checked = agent.challenge_function(lesson, rows(fn, [-5, 6]))
    assert checked["status"] == "confirmed" and checked["reusable"]
    return lesson, checked


def exercise(reply, fn, cases):
    # The fixtures define all names and inputs. No repository code runs.
    ns = {"__builtins__": {"min": min, "max": max}}
    exec(reply["source"], ns)
    for args in cases:
        assert ns[reply["name"]](*args) == fn(*args)


def test_seed_only_composes_existing_engine_operations():
    seed = build_seed()
    text = OUT.read_text(encoding="utf-8")
    assert seed == json.loads(text)
    assert seed_text(seed) == text
    assert not seed.get("nodes") and seed["depends_on"] == []
    assert {rule["name"] for rule in seed["rules"]} == {
        "function_record_shape", "function_locate", "function_collect", "function_search", "function_project",
        "function_compare", "function_recall", "function_write", "function_release", "function_group_plan",
        "function_group_compare", "function_group_choose", "function_group_release", "function_group_remember"}
    for op in ("SynthEnumerate", "RewriteTreeNodes", "FromJsonString", "derived_ops"):
        assert op in str(seed)


def test_restore_and_compose_in_a_new_signature_with_the_same_budget(tmp_path, world):
    cold = world.learn_function("cold", ["v"], rows(bundle, arg="v"))
    assert cold["status"] == "unresolved" and not cold["source"]
    receipt = cold["search"]
    assert receipt["halt_reason"] == "budget" and receipt["probe"] and receipt["reserve"]
    assert receipt["probe"] + receipt["reserve"] == receipt["tested"]
    assert receipt["tested"] + receipt["projected"] <= 8000
    raw = world.learn_function("cost", ["x"], rows(cost))
    lesson, = raw["lesson_ids"]
    p = tmp_path / "acquisition"
    world.save(p)
    with closing(WorldAdapter.load(p)) as agent:
        assert not agent.learn_function("early", ["v"], rows(bundle, arg="v"))["offered"]
        repeated = agent.challenge_function(lesson, rows(cost))
        assert repeated["status"] == "need_new_input" and not repeated["reusable"]
        confirmed = agent.challenge_function(lesson, rows(cost, [5, 6]))
        assert confirmed["status"] == "confirmed" and confirmed["reusable"]
        agent.save(p)
    with closing(WorldAdapter.load(p)) as agent:
        result = agent.learn_function("bundle", ["v"], rows(bundle, arg="v"))
        assert result["offered"] == result["called"] == ["cost"]
        assert result["search"]["tested"] < cold["search"]["tested"]
        assert not result["reusable"]
        exercise(result, bundle, [(x,) for x in range(-111, 112)])
        trial = agent.s.node(NodeID(result["request_id"]))["attrs"]
        assert trial["used"] == [NodeID(confirmed["request_id"])]
        held = agent.challenge_function(result["lesson_ids"][0], rows(bundle, [5, 6], "v"))
        assert held["status"] == "confirmed" and held["reusable"]
        assert held["verification"] == {"count": 8, "failed": [], "outside_range": []}
        assert held["search"]["halt_reason"] == "verified" and held["search"]["tested"] == 0
        assert held["source"] == result["source"] and held["called"] == ["cost"]
        assert agent.s.tick(12) == 0


def test_challenge_revises_and_needs_new_evidence_before_reuse(world):
    first = world.learn_function("magnitude", ["x"], rows(abs, [1, 2, 3]))
    lesson, = first["lesson_ids"]
    assert first["search"]["term_str"] == "x"
    revised = world.challenge_function(lesson, rows(abs, [-1, -2]))
    assert revised["status"] == "revised" and not revised["reusable"]
    assert revised["verification"] == {"count": 5, "failed": [3, 4], "outside_range": []}
    assert revised["search"]["tested"] > 0
    exercise(revised, abs, [(v,) for v in (-7, 0, 13)])
    assert world.challenge_function(lesson, rows(abs, [-1]))["status"] == "need_new_input"
    assert world.challenge_function(lesson, rows(abs, [0]))["reusable"]
    conflict = world.challenge_function(lesson, rows(lambda _: 13, [-1]))
    assert conflict["status"] == "contradictory_examples" and not conflict["source"]
    assert world.learn_function("charge", ["x"], rows(cost))["offered"] == []
    assert world.s.node(NodeID(first["request_id"]))["attrs"]["source"] == first["source"]


def test_unrelated_operator_not_emitted_and_shadowing_is_avoided(world):
    admitted(world, abs, "magnitude")
    other = world.learn_function("amount", ["v"], rows(cost, arg="v"))
    assert other["offered"] == ["magnitude"] and other["called"] == []
    assert "magnitude" not in other["source"]
    shadowed = world.learn_function("amount_two", ["magnitude"], rows(cost, arg="magnitude"))
    assert not shadowed["offered"]
    exercise(shadowed, cost, [(9,), (-10,)])
    second = world.learn_function("magnitude", ["x"], rows(cost))
    assert second["status"] == "name_in_use" and not second["source"]


@pytest.mark.parametrize("key", ["examples", "definition", "search", "read_root", "expanded", "removed"])
def test_mutated_or_detached_evidence_disables_future_reuse(world, key):
    lesson, reply = admitted(world)
    record = NodeID(reply["request_id"])
    if key == "removed":
        assert world.s.remove_edge(NodeID(lesson), "function_trial", record)
    else:
        world.s.set_attr(record, key, None)
    stale = world.challenge_function(lesson, rows(cost, [10]))
    assert stale["status"] == "stale_trial" and not stale["source"]
    response = world.learn_function("bundle", ["v"], rows(bundle, arg="v"))
    assert not response["offered"] and not response["source"]


def test_no_cross_agent_lesson_or_trial(world):
    lesson, _ = admitted(world)
    study = NodeID(lesson)
    other = world.s.add_node("Agent", {})
    trial = world.s.add_node("FunctionTrial", {"owner": other})
    with pytest.raises(InadmissibleEdge):
        world.s.add_edge(other, "practises_function", study)
    with pytest.raises(InadmissibleEdge):
        world.s.add_edge(study, "function_trial", trial)
    for invalid in [True, -1, 2**33, other.value]:
        with pytest.raises(ValueError):
            world.challenge_function(invalid, rows(cost))


@pytest.mark.parametrize("name,args,examples", [
    ("x) or True", ["x"], rows(cost)), ("max", ["x"], rows(cost)),
    ("simple", ["def"], rows(cost)), ("simple", ["x", "x"], rows(cost)),
    ("simple", [], []), ("simple", ["x"], []), ("simple", ["x"], None),
    ("simple", ["x"], rows(cost, arg="y")),
    ("simple", ["x"], [{"inputs": {"x": True}, "output": 1}]),
    ("simple", ["x"], rows(lambda x: x, [2**40])),
    ("simple", ["x"], rows(cost, range(129))),
])
def test_reject_malformed_observations_before_adding_any_practice(world, name, args, examples):
    with pytest.raises(ValueError):
        world.learn_function(name, args, examples)
    assert not world.s.nodes("FunctionPractice")


@pytest.mark.parametrize("seeds", [CORE_SEEDS, CORE_SEEDS + ("dual_process_core",)])
def test_ternary_and_binary_examples_in_ordinary_profiles(seeds):
    with closing(WorldAdapter(seeds=seeds)) as agent:
        triples = [(0, 0, 0), (1, 3, 5), (-4, 6, -9), (5, -3, 3), (1, 7, -4)]
        pairs = [(x, y) for x, y, _ in triples]
        for name, args, data, fn in [("volume", ["a", "b", "c"], triples, lambda a, b, c: a * b * c),
                                     ("net", ["a", "b"], pairs, lambda a, b: a - b)]:
            samples = [{"inputs": dict(zip(args, p)), "output": fn(*p)} for p in data]
            result = agent.learn_function(name, args, samples)
            assert result["status"] == "draft"
            exercise(result, fn, [tuple(2 * x - 1 for x in p) for p in data])


def test_cli_three_processes_and_no_separate_editor(tmp_path):
    root = tmp_path / "sources"
    root.mkdir()
    one, two = tmp_path / "one", tmp_path / "two"

    def run(obj, *args):
        path = tmp_path / "examples.json"
        path.write_text(json.dumps(obj))
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(root), "--json",
                   "--learn-function", str(path), *map(str, args)]
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[1],
                                capture_output=True, timeout=25)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    draft = run(dict(name="cost", parameters=["x"], examples=rows(cost)), "--save-session", one)
    studied = run(dict(examples=rows(cost, [9, 11])), "--load-session", one,
                  "--lesson", draft["lesson_ids"][0], "--save-session", two)
    assert studied["reusable"] and two.stat().st_mode & 0o777 == 0o600
    response = run(dict(name="bundle", parameters=["v"], examples=rows(bundle, arg="v")),
                   "--load-session", two)
    exercise(response, bundle, [(13,), (-21,)])
    assert not list(root.iterdir())


def test_third_generation_uses_a_checked_body_and_retires_with_its_dependency(world, tmp_path):
    start, _ = admitted(world)
    prior, _ = admitted(world, bundle, "bundle")
    p = tmp_path / "second"
    world.save(p)

    def parcel(v):
        return bundle(v) * 2

    with closing(WorldAdapter.load(p)) as agent:
        result = agent.learn_function("parcel", ["units"], rows(parcel, arg="units"))
        assert result["offered"] == ["cost", "bundle"]
        assert result["called"] == ["bundle"]
        assert result["source"].count("def ") == 3
        exercise(result, parcel, [(x,) for x in range(-30, 31)])
        old = agent.s.node(NodeID(prior))["attrs"]["current"]
        body = agent.s.node(old)["attrs"]
        assert "Call" not in body["expanded"]
        assert body["called"] == ["cost"] and body["definition"].count("cost(") >= 2
        exercise({"source": body["source"], "name": "bundle"}, bundle, [(9,), (-15,)])
        assert agent.challenge_function(start, rows(lambda x: 0, [3]))["status"] == "contradictory_examples"
        again = agent.learn_function("fee", ["units"], rows(parcel, arg="units"))
        assert not again["source"] and not again["offered"]


@pytest.mark.parametrize("source, wanted", [
    ("def f(x): return x + 1\ndef g(y): return f(f(y))", 5),
    ("def f(x): return x + 1\ndef g(y): return f(f(f(f(y))))", 7),
    ("def g(y): return min(max(y, 2), 5)", 3),
])
def test_reader_allows_nested_call_arguments_and_integer_extrema(world, source, wanted):
    from domains.function_practice import _readback
    observed = _readback(world, source, "g", ["y"])
    term = {"type": "EvalSubgraph", "node": {"type": "Var", "name": "root"}}
    from scripts.track_i_seed_lib import L, Let
    bound = Let("__arg0", L(3), term)
    assert world.inner.evaluate(bound, {"root": observed["read_root"]}) == wanted


@pytest.mark.parametrize("source, reason", [
    ("def f(x): return f(x)\ndef g(y): return f(y)", "recursive"),
    ("def f(x): return x + 1\ndef g(y): return f(f(f(f(f(y)))))", "depth"),
    ("def g(y): return min(y, 2, key=str)", "unshadowed"),
    ("def min(x, y): return 3\ndef g(y): return min(y, 2)", "unshadowed"),
    ("def g(max): return max(1, 2)", "unshadowed"),
])
def test_reader_rejects_recursion_shadowed_extrema_and_overdeep_calls(world, source, reason):
    from domains.function_practice import _readback
    observed = _readback(world, source, "g", ["y"])
    assert reason in observed["read_error"] and "read_root" not in observed


def test_no_promotion_if_the_read_back_program_cannot_be_verified(world, monkeypatch):
    from domains import function_practice as practice
    result = world.learn_function("cost", ["x"], rows(cost))
    lesson, = result["lesson_ids"]
    monkeypatch.setattr(practice, "_readback", lambda *args: {"read_error": "unavailable"})
    missing = world.challenge_function(lesson, rows(cost, [9]))
    assert missing["status"] == "unverified" and not missing["reusable"]

    def interrupted(agent, source, name, parameters):
        false = {"type": "Lit", "value": 4}
        return {"read_source": source, "read_root": agent.inner.add_term_subgraph(false),
                "expanded": json.dumps(false)}

    monkeypatch.setattr(practice, "_readback", interrupted)
    wrong = world.challenge_function(lesson, rows(cost, [10]))
    assert wrong["validation"]["failed"]
    assert wrong["status"] == "unverified" and not wrong["source"]
    assert not wrong["reusable"]
    assert not world.learn_function("bundle", ["v"], rows(bundle, arg="v"))["offered"]


def test_two_argument_reuse_tracks_the_role_of_each_argument_after_restart(world, tmp_path):
    inputs = [(-6, 4), (0, -3), (2, 2), (1, 4), (4, 1), (3, -2), (0, -1), (5, 3)]
    checks = [(-8, 1), (7, 5), (9, 6)]

    def pairs(names, fn, cases=inputs):
        return [{"inputs": dict(zip(names, p, strict=True)), "output": fn(*p)} for p in cases]

    def balance(z, a):
        return z * z - a

    def scaled(first, second):
        return first * balance(second, first)

    old = ["z", "a"]
    lesson, = world.learn_function("balance", old, pairs(old, balance))["lesson_ids"]
    assert world.challenge_function(lesson, pairs(old, balance, checks))["reusable"]
    path = tmp_path / "relations"
    world.save(path)
    with closing(WorldAdapter.load(path)) as agent:
        args = ["first", "second"]
        answer = agent.learn_function("scaled", args, pairs(args, scaled))
        json.dumps(answer)
        assert answer["called"] == ["balance"]
        search = answer["search"]
        assert search["projected"] == 15  # eleven distinct arithmetic forms plus four ordered calls
        assert search["probe"] == search["tested"] and not search["reserve"]
        assert search["columns"] == [{"helper": "balance", "name": "balance(second, first)"}]
        assert agent.challenge_function(answer["lesson_ids"][0], pairs(args, scaled, checks))["reusable"]
        exercise(answer, scaled, [(x, y) for x in range(-7, 8) for y in range(-7, 8)])


def test_reuse_depends_on_the_read_back_body_even_when_one_column_was_sufficient(world):
    def area(x):
        return x * x

    _, result = admitted(world, area, "square")
    assert result["search"]["size"] == 1
    assert result["verification"]["failed"] == []
    assert result["reusable"]
    for name, fn in [("identity", lambda x: x), ("constant", lambda x: 3)]:
        trial = world.learn_function(name, ["x"], rows(fn))
        answer = world.challenge_function(trial["lesson_ids"][0], rows(fn, [9]))
        assert answer["status"] == "confirmed" and not answer["reusable"]


def test_cost_of_a_mixed_library_includes_all_the_columns_and_both_attempts(world):
    admitted(world, cost, "cost")
    admitted(world, abs, "magnitude")
    unknown = world.learn_function("unknown", ["x"], rows(lambda x: x**7))
    search = unknown["search"]
    assert unknown["status"] == "unresolved" and not unknown["source"]
    assert search["projected"] == 5
    assert search["probe"] + search["reserve"] == search["tested"]
    assert 0 < search["tested"] + search["projected"] <= 8000
    assert not search["columns"]


def test_check_more_than_one_lesson_and_trim_impossible_operands(world):
    admitted(world, cost, "cost")
    admitted(world, abs, "magnitude")

    def due(a, b):
        return cost(a) + abs(b)

    pairs = [(1, 2), (-5, -3), (-6, 1), (3, 4), (0, -5), (2, -1), (8, 0)]
    def samples(cases):
        return [{"inputs": {"qty": a, "tip": b}, "output": due(a, b)} for a, b in cases]

    draft = world.learn_function("due", ["qty", "tip"], samples(pairs))
    assert draft["called"] == ["cost", "magnitude"]
    receipt = draft["search"]
    assert 0 < receipt["compatible"] < receipt["screened"] == receipt["projected"]
    assert receipt["tested"] + receipt["projected"] + 6 * receipt["screened"] <= 8000
    exercise(draft, due, [(x, y) for x in range(-20, 20) for y in range(-20, 20)])
    checked = world.challenge_function(draft["lesson_ids"][0], samples([(0, 8), (-4, -6)]))
    assert checked["reusable"] and checked["called"] == draft["called"]
    assert checked["verification"] == {"count": 9, "failed": [], "outside_range": []}


def test_changed_subexpression_disables_the_saved_program(world):
    lesson, result = admitted(world)
    trial = world.s.node(NodeID(result["request_id"]))["attrs"]
    root = trial["read_root"]
    children = world.inner.evaluate({"type": "ReachableFrom", "node": {"type": "Var", "name": "root"}},
                                    {"root": root})
    literal, = [n for n in children if world.s.node(n)["type"] == "Term.Lit"]
    world.s.set_attr(literal, "value", 4)
    assert not world.learn_function("amount", ["x"], rows(bundle))["offered"]
    assert world.challenge_function(lesson, rows(cost, [8]))["status"] == "stale_trial"


def test_range_check_rejects_wrapped_matches(world, monkeypatch):
    from domains import function_practice as practice
    read = practice._readback

    def overflowing(agent, source, name, parameters):
        data = read(agent, "def area(x): return (x*x)*(x*x)", name, parameters)
        return dict(data, read_source=source)

    monkeypatch.setattr(practice, "_readback", overflowing)
    # At 2**16 the fourth power wraps to zero in a 64-bit calculation.
    answer = world.learn_function("area", ["x"], rows(lambda x: 0, [0, 2**16]))
    assert answer["validation"] == {"count": 2, "failed": [1], "outside_range": [1]}
    assert answer["status"] == "unverified" and not answer["source"]

def test_distinguishing_input_becomes_evidence_only_when_answered(world, tmp_path):
    source = "def size(n):\n    return 0\n"
    target = dict(path="sizes.py", working=source)
    initial = rows(abs, [1, 2, 4], arg="n")
    first = world.learn_function("size", ["n"], initial, **target)
    question = first["question"]
    assert first["file_status"] == "needs_clarification" and not first["patch"]
    assert question["inputs"] == {"n": -2} and question["draft"] == -2
    assert dict(question["answers"]) == {-2: 1, -1: 1, 0: 1, 1: 1, 2: 1}
    assert question["behaviours"] == 5 and question["agreeing_pairs"] == 5 and question["probes"] == 4
    attrs = world.s.node(NodeID(first["request_id"]))["attrs"]
    assert attrs["examples"] == initial and attrs["question"] == question
    world.save(tmp_path / "s")
    with closing(WorldAdapter.load(tmp_path / "s")) as restored:
        updated = restored.challenge_function(first["lesson_ids"][0], rows(abs, [-2], arg="n"), **target)
        assert updated["status"] == "revised" and updated["verification"]["failed"] == [3]
        assert updated["validation"]["count"] == 4
        exercise(updated, abs, [(i,) for i in range(-8, 9)])


def test_agreeing_on_a_new_input_does_not_resolve_a_known_disagreement(world):
    def positive(x):
        return max(x, x*x)

    # On a diagonal, doubling either argument and adding them agree.
    def data(values):
        return [{"inputs": {"x": x, "y": x}, "output": 2*x} for x in values]

    lesson = world.learn_function("double", ["x", "y"], data([-4, 3]))
    checked = world.challenge_function(lesson["lesson_ids"][0], data([11]))
    assert checked["status"] == "confirmed" and not checked["reusable"]
    example = checked["question"]["inputs"]
    assert example["x"] != example["y"]
    assert "double" not in world.learn_function("other", ["x"], rows(positive))["offered"]
    answered = dict(inputs=example, output=example["x"] + example["y"])
    response = world.challenge_function(lesson["lesson_ids"][0], [answered])
    assert response["validation"]["failed"] == []
    exercise(response, lambda x, y: x + y, [(-3, 4), (7, 0)])


def test_no_probe_on_a_conflict_or_an_exhausted_grid(world):
    inputs = [{"x": i} for i in range(-2, 3)]
    initial = world.learn_function("f", ["x"], rows(lambda x: x, range(-2, 3)), probes=inputs)
    assert initial["question"] is None
    conflict = world.challenge_function(initial["lesson_ids"][0], rows(lambda x: 9, [1]))
    assert conflict["status"] == "contradictory_examples"
    assert not conflict["source"] and conflict["question"] is None
    duplicate = world.learn_function("g", ["x"], rows(abs, [1, 1]))
    assert duplicate["status"] == "need_distinct_examples" and duplicate["question"] is None


def test_cli_reports_the_input_and_withholds_an_ambiguous_edit(tmp_path):
    folder = tmp_path / "code"
    folder.mkdir()
    working = "def size(n): return 0\n"
    (folder / "size.py").write_text(working)
    examples = tmp_path / "examples.json"
    examples.write_text(json.dumps(dict(name="size", parameters=["n"], examples=rows(abs, [1, 2, 4], "n"))))
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(folder), "--file", "size.py",
           "--learn-function", str(examples), "--save-session", str(tmp_path / "state"), "--explain"]
    result = subprocess.run(cmd, cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=25)
    assert result.returncode == 2 and not result.stdout
    assert b'What should size return for {"n": -2}?' in result.stderr
    assert b"5 distinct behaviours" in result.stderr
    assert (tmp_path / "state").is_file() and (folder / "size.py").read_text() == working

@pytest.mark.parametrize("params, examples, target", [
    (["n"], [(0,), (1,), (-2,)], lambda n: n**3),
    (["x", "y", "z"], [(1, 2, 2), (-1, 3, 3), (2, 1, 1), (0, 0, -1)], lambda x, y, z: x + min(y, z)),
])
def test_a_two_operation_alternative_can_block_a_wrong_preview(world, params, examples, target):
    data = [{"inputs": dict(zip(params, args)), "output": target(*args)} for args in examples]
    working = f"def price({', '.join(params)}): return 0\n"
    result = world.learn_function("price", params, data, path="a.py", working=working)
    question = result["question"]
    assert result["file_status"] == "needs_clarification" and not result["patch"]
    assert question["inputs"] not in [r["inputs"] for r in data]
    choices = dict(question["answers"])
    assert target(**question["inputs"]) in choices and question["draft"] in choices
    assert len(choices) > 1 and sum(choices.values()) == question["behaviours"]
    assert sum(size**2 for size in choices.values()) == question["agreeing_pairs"]

def test_outside_the_small_grid_two_behaviours_diverge(world):
    observed = [-2, -1, 0, 1, 2]
    result = world.learn_function("size", ["x"], rows(abs, observed))
    question = result["question"]
    assert abs(question["inputs"]["x"]) == 4
    assert {2, 4} <= set(dict(question["answers"]))
    lesson, = result["lesson_ids"]
    changed = world.challenge_function(lesson, rows(abs, [question["inputs"]["x"]]))
    exercise(changed, abs, [(n,) for n in range(-7, 8)])


def test_allowed_inputs_are_unlabelled_and_retained_across_turns(world, tmp_path):
    probes = [{"x": n} for n in (1, -17, 0)]
    trial = world.learn_function("score", ["x"], rows(abs, [1, 4]), probes=probes)
    assert trial["question"]["inputs"] == {"x": -17}
    assert trial["question"]["probes"] == 2
    assert trial["validation"]["count"] == 2
    world.save(tmp_path / "s")
    lesson, = trial["lesson_ids"]
    with closing(WorldAdapter.load(tmp_path / "s")) as agent:
        same = agent.challenge_function(lesson, rows(abs, [6]))
        assert same["question"]["inputs"] == {"x": -17}
        assert not same["reusable"]
        agent.s.set_attr(NodeID(lesson), "probes", [{"x": 1}])
        assert agent.challenge_function(lesson, rows(abs, [-17]))["status"] == "stale_trial"


@pytest.mark.parametrize("probes", [[], {}, [1], [{"n": -1}], [{"x": True}], [{"x": 2**31}],
                                    [{"x": 1, "output": 1}], [{"x": 1}, {"x": 1}],
                                    [{"x": i} for i in range(129)]])
def test_invalid_probe_sets_cannot_become_labels(world, probes):
    with pytest.raises(ValueError, match="probe"):
        world.learn_function("size", ["x"], rows(abs, [1, 3]), probes=probes)
    assert not world.s.nodes("FunctionPractice")


def test_boolean_agreement_with_numeric_examples_cannot_validate_a_program(world, monkeypatch):
    from domains import function_practice as practice
    read = practice._readback

    def changed_type(agent, source, name, parameters):
        data = read(agent, "def pick(x): return x > 0", name, parameters)
        return dict(data, read_source=source)

    monkeypatch.setattr(practice, "_readback", changed_type)
    result = world.learn_function("pick", ["x"], rows(lambda x: x, [0, 1]))
    assert result["status"] == "unverified" and not result["source"]
    assert result["validation"]["failed"] == [0, 1]


@pytest.mark.parametrize("literals", [[1, 1], [True], [1.0], [0, 1, 2, 3], [2**31], "123"])
def test_reject_invalid_selector_literals_before_collecting(world, literals):
    with pytest.raises(ValueError, match="distinct integer"):
        world.learn_function("clip", ["x"], rows(cost), choices=literals)
    assert not world.s.nodes("FunctionPractice")


def test_an_unobserved_threshold_comes_from_the_vocabulary(world, tmp_path):
    original = {"path": "rates.py", "working": "def rate(x): return 0\n"}
    examples = rows(lambda x: x if x < 100 else 20, [10, 61, 101, 250])
    first = world.learn_function("rate", ["x"], examples, choices=[20, 100], **original)
    assert first["file_status"] == "needs_clarification" and not first["patch"]
    assert first["question"]["inputs"] == {"x": 100}
    assert dict(first["question"]["answers"]) == {20: 1, 100: 1}
    state = tmp_path / "question"
    world.save(state)
    for answer in (20, 100):
        with closing(WorldAdapter.load(state)) as restored:
            known = rows(lambda x: answer, [100])
            reply = restored.challenge_function(first["lesson_ids"][0], known, **original)
            assert reply["file_status"] == "preview" and not reply["question"]
            def expected(x):
                return answer if x == 100 else x if x < 100 else 20
            exercise(reply, expected, [(x,) for x in range(-5, 301)])
    # An answer outside the current hypotheses is still evidence.
    rejected = world.challenge_function(first["lesson_ids"][0], rows(lambda x: -3, [100]), **original)
    assert rejected["status"] == "unresolved" and not rejected["source"] and not rejected["patch"]


def test_representatives_cover_ties_and_each_possible_order_relative_to_the_literals(world):
    from itertools import combinations, product
    from scripts.gen_function_practice_seed import representatives

    def patterns(values, boundaries, arity):
        return {tuple((a > b) - (a < b) for a, b in combinations(point + boundaries, 2))
                for point in product(values, repeat=arity)}

    for literals in [(), (5,), (4, -4, 0), (3, 2, -1), (-8, 7)]:
        for count in (1, 2, 3):
            trial = world.s.add_node("FunctionTrial", dict(parameters=list("xyz"[:count]), choices=list(literals)))
            samples = world.inner.evaluate(representatives(), {"trial": trial})
            assert patterns(samples, literals, count) == patterns(range(-12, 13), literals, count)
    limit = 2**31 - 1
    world.s.set_attr(trial, "choices", [-limit, 0, limit])
    choices = world.inner.evaluate(representatives(), {"trial": trial})
    assert min(choices) == -limit and max(choices) == limit
    assert len(choices) == 9


def test_request_bound_answer_never_labels_a_different_question(world):
    d = world.learn_function("cost", ["x"], rows(abs, [1, 2, 4]))
    assert d["question"] and d["question"]["inputs"] == {"x": -2}
    updated = world.answer_function(d["request_id"], 2)
    assert not updated["validation"]["failed"]
    trial = world.s.node(world.s.nodes("FunctionTrial")[-1])["attrs"]
    assert trial["examples"][-1] == {"inputs": {"x": -2}, "output": 2}
    obsolete = world.answer_function(d["request_id"], 9)
    assert obsolete["status"] == "stale_question" and not obsolete["source"]
    assert world.s.node(world.s.nodes("FunctionPractice")[0])["attrs"]["current"].value == updated["request_id"]
    for bad in (True, "2", 2**31, None):
        with pytest.raises(ValueError, match="integer answer"):
            world.answer_function(updated["request_id"], bad)
    with pytest.raises(ValueError, match="unknown"):
        world.answer_function(d["lesson_ids"][0], 0)


def test_answer_function_relies_on_the_saved_input_and_accepts_an_unlisted_label(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    module = root / "rates.py"
    module.write_text("def rate(x): return 0\n")
    spec = tmp_path / "examples.json"
    spec.write_text(json.dumps(dict(name="rate", parameters=["x"], choices=[20, 100],
                                    examples=rows(lambda x: x if x < 100 else 20, [10, 61, 101, 250]))))
    first, second = tmp_path / "first", tmp_path / "second"

    def reply(*args, status=0):
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", str(root),
                                 "--file", module.name, "--json", "--explain", *map(str, args)],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=30)
        assert result.returncode == status, result.stderr
        return json.loads(result.stdout), result.stderr

    one, err = reply("--learn-function", spec, "--save-session", first, status=2)
    request = one["request_id"]
    assert one["question"]["inputs"] == {"x": 100}
    assert f"--answer-function {request} VALUE".encode() in err
    two, _ = reply("--load-session", first, "--answer-function", request, 100, "--save-session", second)
    assert two["file_status"] == "preview" and "x <= 100" in two["patch"]
    assert two["validation"]["count"] == 5
    missing, _ = reply("--load-session", second, "--answer-function", two["request_id"], 7, status=2)
    assert missing["status"] == "no_question" and not missing["patch"]
    stale, _ = reply("--load-session", second, "--answer-function", request, 20, status=2)
    assert stale["status"] == "stale_question" and not stale["patch"]
    none, _ = reply("--load-session", first, "--answer-function", request, -3, status=2)
    assert none["status"] == "unresolved" and not none["patch"]
    assert module.read_text() == "def rate(x): return 0\n"


@pytest.mark.parametrize("entry", [["-m", "scripts.ocelot_code"], ["scripts/ocelot_code.py"]])
def test_cli_prefers_checkout_engine_when_an_old_installation_is_visible(tmp_path, entry):
    import os
    old = tmp_path / "other"
    old.mkdir()
    (old / "substrate_rs.py").write_text('raise RuntimeError("loaded the other checkout")\n')
    cases = tmp_path / "inputs.json"
    cases.write_text(json.dumps(dict(name="area", parameters=["x"], examples=rows(cost))))
    result = subprocess.run([sys.executable, *entry, "--root", str(tmp_path), "--json",
                             "--learn-function", str(cases)], env={**os.environ, "PYTHONPATH": str(old)},
                            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["validation"]["failed"] == []


@pytest.mark.parametrize("choose", [True, False])
def test_predicate_question_uses_the_same_boundary_and_distinct_truth_labels(world, tmp_path, choose):
    examples = [dict(inputs=dict(length=4, capacity=9), output=True),
                dict(inputs=dict(length=9, capacity=4), output=False)]
    first = world.learn_function("fits", ["length", "capacity"], examples, predicate=True)
    assert first["status"] == "draft"
    # Six comparisons and both connectives for the fifteen pairs.
    assert first["search"]["guards"] == 6 and first["search"]["tested"] == 6 + 2 * 15
    question = first["question"]
    assert question["inputs"]["length"] == question["inputs"]["capacity"] in (4, 9)
    assert question["behaviours"] == 2
    assert {type(v) for v, _ in question["answers"]} == {bool}
    world.save(tmp_path / "prompt")
    with closing(WorldAdapter.load(tmp_path / "prompt")) as agent:
        for wrong in (0, 1, None, "true"):
            with pytest.raises(ValueError, match="boolean"):
                agent.answer_function(first["request_id"], wrong)
        answered = agent.answer_function(first["request_id"], choose)
        assert answered["question"] is None and not answered["validation"]["failed"]
        assert not answered["reusable"]
        scope = {}
        exec(answered["source"], scope)
        for x in (-2000, 0, 31, 2**31 - 1):
            for y in (-2000, 1, 31, 2**31 - 1):
                assert scope["fits"](x, y) is (x <= y if choose else x < y)
        old = agent.answer_function(first["request_id"], not choose)
        assert old["status"] == "stale_question" and not old["source"]
        # A boolean helper must not enter an arithmetic search, even
        # after a second independent check of its expression.
        lesson, = answered["lesson_ids"]
        check = agent.challenge_function(lesson, [dict(inputs=dict(length=5, capacity=5), output=choose)])
        assert check["status"] == "confirmed" and not check["reusable"]
        assert not agent.learn_function("next", ["x"], rows(cost))["offered"]


@pytest.mark.parametrize("op", ["<", "<=", ">", ">=", "==", "!="])
def test_single_comparison_predicates_return_booleans_on_both_sides_and_at_a_tie(world, op):
    import operator
    test = {"<": operator.lt, "<=": operator.le, ">": operator.gt,
            ">=": operator.ge, "==": operator.eq, "!=": operator.ne}[op]
    answer = world.learn_function("filtering", ["x"], rows(lambda x: test(x, 31), [3, 31, 90]),
                                  choices=[31], predicate=True)
    assert answer["question"] is None and answer["search"]["term_str"] == f"x {op} 31"
    ns = {}
    exec(answer["source"], ns)
    assert all(ns["filtering"](x) is test(x, 31) for x in range(-8, 108))


def test_distinguishing_predicate_examples_recover_a_conjunction(world):
    def test(x):
        return x > -8 and x != 21

    result = world.learn_function("admit", ["x"], rows(test, [-10, -8, -7, 21, 25]),
                                  choices=[-8, 21], predicate=True)
    assert not result["question"] and " and " in result["source"]
    exercise(result, test, ((x,) for x in range(-100, 100)))
    flipped = world.challenge_function(result["lesson_ids"][0], rows(lambda x: False, [-7]))
    assert flipped["status"] == "contradictory_examples" and not flipped["source"]


@pytest.mark.parametrize("changes", [dict(predicate=1), dict(probes=[{"x": 8}]),
                                     dict(examples=rows(lambda x: 1)), dict(choices=[True])])
def test_predicate_has_a_typed_signature_and_complete_grid(world, changes):
    kwargs = dict(predicate=True, choices=[0], examples=rows(lambda x: x <= 0))
    with pytest.raises(ValueError):
        world.learn_function("check", ["x"], **(kwargs | changes))


@pytest.mark.parametrize("rule", ["function_collect", "function_search", "function_write", "function_release"])
def test_a_missing_graph_phase_cannot_produce_a_predicate_from_the_adapter(rule):
    from domains.function_practice import PracticeError
    with closing(WorldAdapter(seeds=("function_practice",))) as agent:
        assert agent.inner.remove_rule(agent.inner.rule_names().index(rule))
        with pytest.raises(PracticeError):
            agent.learn_function("admit", ["x"], rows(lambda x: x <= 3, [1, 3, 8]), choices=[3],
                                 predicate=True, path="a.py", working="if x < 3: pass\n", target_site=1)


def test_a_prior_boolean_trial_cannot_be_reinterpreted_as_an_integer_trial(world):
    reply = world.learn_function("fit", ["x"], rows(lambda x: x <= 3, [1, 3, 8]), choices=[3], predicate=True)
    study, = reply["lesson_ids"]
    world.s.set_attr(NodeID(study), "predicate", False)
    revised = world.challenge_function(study, rows(lambda x: int(x <= 3), [7, 9]))
    assert revised["status"] == "stale_trial" and not revised["source"]


def test_one_witness_for_every_order_and_tie_is_the_original_first_probe(world):
    from itertools import combinations, product
    from scripts.gen_function_practice_seed import probe_grid, representatives

    limit = 2**31 - 1
    for boundaries in [(), (7,), (-3, 7), (7, -3, 17), (2, 1, 3), (-limit, 0, limit), (limit - 1, limit)]:
        for arity in (1, 2, 3):
            keys = list("xyz"[:arity])
            trial = world.s.add_node("FunctionTrial", dict(parameters=keys, choices=list(boundaries)))
            frame = {"trial": trial}
            values = world.inner.evaluate(representatives(), frame)
            grid = world.inner.evaluate(probe_grid(), frame)
            # Independent truth table of every pairwise comparison, including ties.
            first = {}
            for row in product(values, repeat=arity):
                signature = tuple((a > b) - (a < b) for a, b in combinations(row + boundaries, 2))
                first.setdefault(signature, row)
            assert [tuple(row[k] for k in keys) for row in grid] == list(first.values())
    arithmetic = world.s.add_node("FunctionTrial", dict(parameters=["x", "y", "z"]))
    assert len(world.inner.evaluate(probe_grid(), {"trial": arithmetic})) == 7**3


def test_three_parameters_and_literals_preserve_the_full_grid_split(world):
    from itertools import combinations, product
    import operator

    initial = [dict(inputs=dict(x=-6, y=-4, z=17), output=True),
               dict(inputs=dict(x=9, y=2, z=-3), output=False)]
    result = world.learn_function("fits", ["x", "y", "z"], initial, predicate=True, choices=[-3, 7, 17])
    q = result["question"]
    # Independent truth tables on the full Cartesian product, including
    # noncanonical witnesses. Bits 0 and 1 are the two observations and
    # bit 2 is the input Ocelot actually chose for its question.
    literals = (-3, 7, 17)
    grid = [-12, -10, -5, -3, 1, 2, 5, 7, 9, 10, 11, 17, 20, 21, 24]
    inputs = [tuple(p["inputs"][k] for k in "xyz") for p in (*initial, q)] + list(product(grid, repeat=3))
    cases = [p + literals for p in inputs]
    tests = [sum(1 << i for i, values in enumerate(cases) if op(values[a], values[b]))
             for a, b in combinations(range(6), 2) if a < 3
             for op in (operator.eq, operator.ne, operator.lt, operator.gt, operator.le, operator.ge)]
    old = [*tests, *(a & b for a, b in combinations(tests, 2))]
    programs = old + [a | b for a, b in combinations(tests, 2)]
    assert len({t for t in old if t & 3 == 1}) == 414
    matches = [t for t in programs if t & 3 == 1]
    outcomes = set(matches)
    assert result["search"]["tested"] == len(programs) == 5184
    assert result["search"]["matches"] == len(matches)
    assert q["behaviours"] == len(outcomes) == 834 and q["probes"] == 535
    assert q["inputs"] == dict(x=-6, y=-3, z=-6)
    split = sum(bool(t & 4) for t in outcomes)
    assert q["answers"] == [(False, len(outcomes) - split), (True, split)] == [(False, 417), (True, 417)]


def test_threshold_representatives_preserve_every_disagreement():
    # For labels covering both outcomes in [-2, 2], a consistent single
    # comparison cannot place its literal outside that interval.
    import itertools
    import operator

    sample = range(-2, 3)
    witnesses = range(-3, 4)
    ops = (operator.eq, operator.ne, operator.lt, operator.le, operator.gt, operator.ge)
    candidates = {(tuple(op(v, n) for v in sample), tuple(op(v, n) for v in witnesses))
                  for op in ops for n in sample}
    counts = [0, 0, 0]
    for labels in itertools.product((True, False, None), repeat=5):
        if not {True, False} <= set(labels):
            continue
        observations = [dict(inputs=dict(x=x), output=y) for x, y in zip(sample, labels) if y is not None]
        consistent = {values for predictions, values in candidates
                      if all(y is None or y is v for y, v in zip(labels, predictions))}
        counts[min(2, len(consistent))] += 1
        with closing(WorldAdapter(seeds=())) as agent:
            r = agent.learn_function("fits", ["x"], observations, predicate=True, threshold=True)
        assert r["search"]["tested"] == 6 * len(r["cuts"]) <= 18
        if not consistent:
            assert r["status"] == "unresolved" and not r["source"] and not r["question"]
            continue
        scope = {"__builtins__": {}}
        exec(r["source"], scope)
        assert tuple(scope["fits"](x) for x in witnesses) in consistent
        if len(consistent) == 1:
            assert not r["question"]
        else:
            point = r["question"]["inputs"]["x"]
            assert point in witnesses
            assert {values[point + 3] for values in consistent} == {False, True}
            assert all(row["inputs"]["x"] != point for row in observations)
    assert all(counts) and sum(counts) == 180


@pytest.mark.parametrize("k", [2 - 2**31, 3 - 2**31, -1931, 0, 27, 2**31 - 2, 2**31 - 1])
@pytest.mark.parametrize("ascending", [True, False])
def test_bisect_an_unknown_integer_cut_across_the_signed_domain(world, k, ascending):
    limit = 2**31 - 1
    boundary = k
    def accepts(x):
        return (x >= boundary) is ascending
    used = {-limit, limit}
    reply = world.learn_function("fits", ["x"], rows(accepts, sorted(used)), predicate=True, threshold=True)
    assert reply["cuts"] == [-limit, 0, limit] and reply["question"]["inputs"] == {"x": 0}
    while reply["question"]:
        x = reply["question"]["inputs"]["x"]
        assert x not in used and abs(x) <= limit and len(used) < 2 + 34
        used.add(x)
        reply = world.answer_function(reply["request_id"], accepts(x))
    assert reply["validation"]["count"] == len(used)
    cases = used | {x for x in range(boundary - 3, boundary + 4) if abs(x) <= limit}
    exercise(reply, accepts, [(x,) for x in cases])


def test_a_missing_truth_value_can_be_added_but_never_assumed(world):
    first = world.learn_function("fits", ["x"], rows(lambda x: False), predicate=True, threshold=True)
    assert first["status"] == "need_both_outputs" and not first["question"] and not first["source"]
    next_step = world.challenge_function(first["lesson_ids"][0], rows(lambda x: True, [2]))
    assert next_step["source"].endswith("return x == 2\n") and not next_step["question"]
    conflict = world.challenge_function(first["lesson_ids"][0], rows(lambda x: True, [3]))
    assert conflict["status"] == "contradictory_examples" and not conflict["source"]


@pytest.mark.parametrize("extra", [
    dict(threshold="yes"), dict(predicate=False), dict(choices=[]), dict(probes=[{"x": 5}]),
    dict(observed=rows(lambda x: x == 2)), dict(parameters=["x", "y"]),
    dict(path="file.py", working="def fits(x): return x < 3\n"),
])
def test_the_measured_comparison_has_one_input_and_no_supplied_choices(world, extra):
    params = dict(name="fits", parameters=["x"], examples=rows(lambda x: x < 3), predicate=True, threshold=True)
    with pytest.raises(ValueError):
        world.learn_function(**(params | extra))
