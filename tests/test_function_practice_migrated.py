"""Behavioral and dependency checks for the graph's learned function vocabulary."""
from __future__ import annotations

from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.gen_function_practice_seed import OUT, build_seed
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
    assert seed == json.loads(OUT.read_text())
    assert not seed.get("nodes") and seed["depends_on"] == []
    assert {rule["name"] for rule in seed["rules"]} == {
        "function_collect", "function_search", "function_release"}
    for op in ("SynthEnumerate", "RewriteTreeNodes", "FromJsonString", "derived_ops"):
        assert op in str(seed)


def test_restore_and_compose_in_a_new_signature_with_the_same_budget(tmp_path, world):
    cold = world.learn_function("cold", ["v"], rows(bundle, arg="v"))
    assert cold["status"] == "unresolved" and not cold["source"]
    assert cold["search"]["tested"] == 8000 and cold["search"]["halt_reason"] == "budget"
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
        assert held["verification"] == {"count": 8, "failed": []}
        assert held["search"]["halt_reason"] == "verified" and held["search"]["tested"] == 0
        assert held["source"] == result["source"] and held["called"] == ["cost"]
        assert agent.s.tick(12) == 0


def test_challenge_revises_and_needs_new_evidence_before_reuse(world):
    first = world.learn_function("magnitude", ["x"], rows(abs, [1, 2, 3]))
    lesson, = first["lesson_ids"]
    assert first["search"]["term_str"] == "x"
    revised = world.challenge_function(lesson, rows(abs, [-1, -2]))
    assert revised["status"] == "revised" and not revised["reusable"]
    assert revised["verification"] == {"count": 5, "failed": [3, 4]}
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


@pytest.mark.parametrize("key", ["examples", "definition", "search", "removed"])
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
        assert "cost(cost(" in body["source"]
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
    observed = _readback(world, source, "g")
    term = {"type": "EvalSubgraph", "node": {"type": "Var", "name": "root"}}
    assert world.inner.evaluate(term, {"root": observed["read_root"], "y": 3}) == wanted


@pytest.mark.parametrize("source, reason", [
    ("def f(x): return f(x)\ndef g(y): return f(y)", "recursive"),
    ("def f(x): return x + 1\ndef g(y): return f(f(f(f(f(y)))))", "depth"),
    ("def g(y): return min(y, 2, key=str)", "unshadowed"),
    ("def min(x, y): return 3\ndef g(y): return min(y, 2)", "unshadowed"),
    ("def g(max): return max(1, 2)", "unshadowed"),
])
def test_reader_rejects_recursion_shadowed_extrema_and_overdeep_calls(world, source, reason):
    from domains.function_practice import _readback
    observed = _readback(world, source, "g")
    assert reason in observed["read_error"] and "read_root" not in observed


def test_no_promotion_if_the_read_back_program_cannot_be_verified(world, monkeypatch):
    from domains import function_practice as practice
    result = world.learn_function("cost", ["x"], rows(cost))
    lesson, = result["lesson_ids"]
    monkeypatch.setattr(practice, "_readback", lambda *args: {"read_error": "unavailable"})
    missing = world.challenge_function(lesson, rows(cost, [9]))
    assert missing["status"] == "unverified" and not missing["reusable"]

    def interrupted(agent, source, name):
        false = {"type": "Lit", "value": 4}
        return {"read_source": source, "read_root": agent.inner.add_term_subgraph(false),
                "expanded": json.dumps(false)}

    monkeypatch.setattr(practice, "_readback", interrupted)
    wrong = world.challenge_function(lesson, rows(cost, [10]))
    assert wrong["verification"]["failed"]
    assert not wrong["reusable"]
    assert not world.learn_function("bundle", ["v"], rows(bundle, arg="v"))["offered"]
