"""Exercise working-file observations, graph-selected edits and independent application."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from substrate.world_adapter import WorldAdapter


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        yield world


def rows(fn, arg="n", values=(-4, -1, 0, 1, 2, 5)):
    return [{"inputs": {arg: x}, "output": fn(x)} for x in values]


def apply_patch(root, patch):
    for flags in (["--check"], []):
        subprocess.run(["git", "apply", *flags, "-"], input=patch.encode(), cwd=root, check=True)


def square_plus_one(x):
    return x * x + 1


def product(y):
    return square_plus_one(y) ** 2


def test_read_confirm_and_reuse_a_file_across_three_processes(tmp_path):
    directory = tmp_path / "source"
    directory.mkdir()
    first = directory / "price.py"
    # A file read never imports or executes its other statements.
    before = "raise RuntimeError('no imports')\n\ndef price(n):\n    return 1 + n * n\n".encode()
    first.write_bytes(before)
    second = directory / "invoice.py"
    original = ("\ufeff# €\r\nprice = 'unchanged'\r\n\r\ndef invoice(q: int, /) -> int:\r\n"
                "    \"\"\"Bill.\"\"\"\r\n    return q  # preserve").encode()
    second.write_bytes(original)

    def command(obj, *more):
        labels = tmp_path / "labels.json"
        labels.write_text(json.dumps(obj))
        result = subprocess.run(
            [sys.executable, "-m", "scripts.ocelot_code", "--root", str(directory),
             "--learn-function", str(labels), "--json", *map(str, more)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=25)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    one, two = tmp_path / "one", tmp_path / "two"
    given = dict(name="price", parameters=["n"], examples=rows(square_plus_one))
    seen = command(given, "--file", first.name, "--save-session", one)
    assert seen["file_status"] == "unchanged" and not seen["patch"]
    assert seen["search"]["halt_reason"] == "observed" and seen["search"]["tested"] == 0
    assert not seen["reusable"] and seen["baseline"]["failed"] == []
    check = command(dict(examples=rows(square_plus_one, values=[3, 7])),
                    "--load-session", one, "--lesson", seen["lesson_ids"][0], "--save-session", two)
    assert check["verification"]["count"] == 8 and check["reusable"]
    request = dict(name="invoice", parameters=["q"], examples=rows(product, "q"))
    cold = WorldAdapter(seeds=())
    with closing(cold):
        assert not cold.learn_function(**request)["source"]
    answer = command(request, "--file", second.name, "--load-session", two)
    assert answer["file_status"] == "preview" and answer["called"] == ["price"]
    assert answer["baseline"]["failed"] == list(range(6))
    assert answer["validation"]["failed"] == []
    assert answer["site"]["sha256"] == hashlib.sha256(original).hexdigest()
    assert original[answer["site"]["start"]:answer["site"]["end"]] == b"q"
    assert first.read_bytes() == before and second.read_bytes() == original
    apply_patch(directory, answer["patch"])
    result = second.read_bytes()
    assert result.startswith(original.split(b"return q")[0] + b"return ")
    assert result.endswith(b"  # preserve") and b"price(" not in result
    ns = {}
    exec(compile(result, second.name, "exec"), ns)
    assert ns["price"] == "unchanged"
    assert all(ns["invoice"](v) == product(v) for v in range(-100, 101))


@pytest.mark.parametrize(("function", "expression"), [
    (lambda n: max(n, 0), "n * n"), (lambda n: min(n, 1), "n - 1"),
    (abs, "min(n, -n)"), (square_plus_one, "max(n, 1)"),
])
def test_inline_min_max_and_negative_operands(agent, tmp_path, function, expression):
    source = f"def price(n):\n    return {expression}\n"
    answer = agent.learn_function("price", ["n"], rows(function), path="rate.py", working=source)
    assert answer["file_status"] == "preview"
    path = tmp_path / "rate.py"
    path.write_text(source)
    apply_patch(tmp_path, answer["patch"])
    ns = {}
    exec(path.read_text(), ns)
    assert all(ns["price"](n) == function(n) for n in range(-25, 25))


@pytest.mark.parametrize("source", [
    "def price(x): return x",
    "def price(n=0): return n",
    "def price(*n): return 0",
    "def price(n, **kw): return n",
    "def price(n): return n\ndef price(n): return 1",
    "def price(n): return n\nprice = 1",
    "def price(n): return n\nif flag: price = 1",
    "def price(n): return n\ndef bind(x=(max := none)): pass",
    "def price(n): return n\n@(price := factory())\ndef tax(): pass",
    "def price(n): return n\nclass Tariff((min := object)): pass",
    "def price(n): return n\ncache = lambda x=(price := None): x",
    "def price(n): return n\nfrom rates import f as max",
    "from rates import *\ndef price(n): return n",
    "def price(n): n += 1; return n",
    "@discount\ndef price(n): return n",
    "def price(n): return n / 3",
    "def price(n): return (n # keep\n + 4)",
    "def price(n): return other(n)",
    "def price(n): return min(n, cap)",
    "def price(n): return True",
    "def price(n): return max(n, n, key=int)",
    "def price(n): return min",
    "def price(n): return",
    "async def price(n): return n",
    "def price(:",
])
def test_refuse_ambiguous_or_unrepresentable_sites_before_recording(agent, source):
    with pytest.raises(ValueError):
        agent.learn_function("price", ["n"], rows(abs), path="rate.py", working=source)
    assert not agent.s.nodes("FunctionPractice")


@pytest.mark.parametrize("path", ["rate.js", "/rate.py", "../rate.py", "a\nb.py", ".git/rate.py"])
def test_reject_invalid_patch_headers(agent, path):
    with pytest.raises(ValueError):
        agent.learn_function("price", ["n"], rows(abs), path=path, working="def price(n): return 0")


def test_rendering_mismatch_withholds_the_whole_edit(agent, monkeypatch):
    from domains import function_site
    monkeypatch.setattr(function_site, "render", lambda *_: "n")
    reply = agent.learn_function("price", ["n"], rows(square_plus_one), path="fee.py",
                                 working="def price(n): return 1")
    assert reply["validation"]["failed"] == []
    assert reply["file_status"] == "render_mismatch" and not reply["patch"]


def test_new_counterexample_uses_the_current_file_and_every_old_observation(agent):
    source = "def price(n): return n\n"
    trial = agent.learn_function("price", ["n"], rows(abs, values=[1, 2, 3]),
                                 path="price.py", working=source)
    assert trial["file_status"] == "unchanged" and not trial["patch"]
    lesson, = trial["lesson_ids"]
    current = "# different snapshot\n" + source
    revised = agent.challenge_function(lesson, rows(abs, values=[-2, -3]),
                                       path="price.py", working=current)
    assert revised["status"] == "revised" and revised["file_status"] == "preview"
    assert revised["baseline"]["failed"] == revised["verification"]["failed"] == [3, 4]
    assert revised["validation"]["count"] == 5
    assert revised["site"]["line"] == 2 and "different snapshot" in revised["patch"]
    conflict = agent.challenge_function(lesson, rows(lambda x: x, values=[-2]),
                                        path="price.py", working=source)
    assert conflict["file_status"] == "withheld" and not conflict["patch"]


def test_unsafe_intermediate_does_not_justify_changing_the_file(agent):
    result = agent.learn_function("price", ["n"], rows(lambda n: 0, values=[0, 2**16]),
                                  path="price.py", working="def price(n): return (n*n)*(n*n)")
    assert result["file_status"] == "outside_range" and not result["patch"]


def bounded(n, cap):
    return n if 0 < n < cap else 0


def exercise_pairs(fn, names, points):
    return [{"inputs": dict(zip(names, point, strict=True)), "output": fn(*point)} for point in points]


def test_conditional_becomes_a_helper_after_readback_and_retires_after_correction(agent, tmp_path):
    from itertools import product
    inputs = [-2, 0, 1, 3, 4]
    given = exercise_pairs(bounded, ["n", "cap"], product(inputs, repeat=2))
    first = agent.learn_function("within", ["n", "cap"], given, choices=[0])
    assert not first["question"] and not first["reusable"] and " and " in first["source"]
    lesson, = first["lesson_ids"]
    extra = exercise_pairs(bounded, ["n", "cap"], [(5, 11), (-9, 4)])
    checked = agent.challenge_function(lesson, extra)
    assert checked["status"] == "confirmed" and checked["reusable"]
    state = tmp_path / "learned"
    agent.save(state)
    with closing(WorldAdapter.load(state)) as restored:
        path = tmp_path / "fee.py"
        path.write_bytes(b"def fee(units,n,edge): return 0  # preserve\n")
        points = product([-1, 2, 3], inputs, [-1, 0, 1, 2, 4])
        def cost(units, n, edge):
            return units * bounded(n, edge)
        names = ["units", "n", "edge"]
        data = exercise_pairs(cost, names, points)
        priced = restored.learn_function("fee", names, data, path=path.name, working=path.read_text())
        assert priced["called"] == ["within"] and priced["file_status"] == "preview"
        assert not priced["validation"]["failed"] and priced["validation"]["count"] == 75
        apply_patch(tmp_path, priced["patch"])
        assert b"# preserve" in path.read_bytes() and b"within" not in path.read_bytes()
        env = {"__builtins__": {}}
        exec(path.read_text(), env)
        for args in product(range(-6, 7), repeat=3):
            assert type(env["fee"](*args)) is int and env["fee"](*args) == cost(*args)
        changed = restored.challenge_function(lesson, [dict(inputs={"n": 5, "cap": 11}, output=0)])
        assert changed["status"] == "contradictory_examples"
        assert not restored.learn_function("other", names, data)["offered"]


def test_can_read_an_existing_chained_condition_and_edit_a_boundary(agent):
    from itertools import product
    given = exercise_pairs(bounded, ["n", "cap"], product([-2, 0, 1, 3, 4], repeat=2))
    source = "def within(n, cap): return n if 0 < n < cap else 0\n"
    keep = agent.learn_function("within", ["n", "cap"], given, choices=[0],
                                path="selection.py", working=source)
    assert keep["file_status"] == "unchanged" and not keep["baseline"]["failed"]
    with closing(WorldAdapter(seeds=())) as fresh:
        change = fresh.learn_function("within", ["n", "cap"], given, choices=[0], path="selection.py",
                                      working=source.replace("< cap", "<= cap"))
        assert change["file_status"] == "preview" and change["baseline"]["failed"]
        assert not change["validation"]["failed"] and " and " in change["patch"]


def labels():
    return dict(name="fits", predicate=True, parameters=["end", "cap"],
                examples=[dict(inputs=dict(cap=12, end=3), output=True),
                          dict(inputs=dict(cap=4, end=9), output=False)])


def test_learn_a_comprehension_filter_over_a_loop_and_answer_after_restart(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    source = ("\ufeffdef table(ends, caps):\r\n    for cap in caps:\r\n"
              "        yield ['✓' for end in ends if False]  # result")
    path = root / "module.py"
    path.write_bytes(source.encode())
    specification = tmp_path / "inputs.json"
    specification.write_text(json.dumps(labels()))
    saved = tmp_path / "saved"

    def cli(*args, code=0):
        child = subprocess.run(
            [sys.executable, "-m", "scripts.ocelot_code", "--root", str(root), "--file", path.name,
             "--json", "--explain", *map(str, args)],
            cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=30)
        assert child.returncode == code, child.stderr
        return json.loads(child.stdout), child.stderr

    query, err = cli("--learn-function", specification, "--save-session", saved,
                     "--target-site", "3", code=2)
    assert query["file_status"] == "needs_clarification" and not query["patch"]
    assert query["baseline"]["failed"] == [0] and b"[false, true]" in err
    assert query["site"]["start"] == source.encode().index(b"False")
    byte = source.splitlines()[2].encode().index(b"False") + 1
    assert query["site"]["column"] == byte
    response, _ = cli("--load-session", saved, "--answer-function", query["request_id"], "true",
                      "--target-site", f"3:{byte}")
    assert path.read_bytes() == source.encode() and response["file_status"] == "preview"
    apply_patch(root, response["patch"])
    actual = path.read_bytes()
    assert actual == source.replace("False", "end <= cap").encode()
    scope = {}
    exec(actual, scope)
    assert list(scope["table"]([11, 12, 23], [11, 21, 23])) == [["✓"], ["✓", "✓"], ["✓"] * 3]
    stale, _ = cli("--load-session", saved, "--answer-function", query["request_id"], "false",
                   "--target-site", 3, code=2)
    assert stale["status"] == "stale_question" and not stale["patch"]


@pytest.mark.parametrize("moved", ["path", "line", "working", "omitted"])
def test_boolean_answer_needs_its_original_condition(agent, moved):
    target = dict(path="a.py", target_site=2, working="def f(end, cap):\n    assert False\n    assert False\n")
    first = agent.learn_function(**labels(), **target)
    other = {"path": dict(target, path="b.py"), "line": dict(target, target_site=3),
             "working": dict(target, working=target["working"] + "# note\n"), "omitted": {}}[moved]
    stale = agent.answer_function(first["request_id"], True, **other)
    assert stale["status"] == "stale_question" and not stale["source"]
    fixed = agent.answer_function(first["request_id"], True, **target)
    assert fixed["file_status"] == "preview" and "+    assert end <= cap" in fixed["patch"]


@pytest.mark.parametrize("body", [
    "if end > cap: return 3", "while end > cap: return 2",
    "return 3 if end > cap else 1", "assert end > cap",
    "return [1 for end in seq if end > cap]",
    "return [1 for cap in seq for end in seq if end > cap]",
    "match seq:\n        case _ if end > cap: return",
])
def test_only_a_complete_guard_is_edited(agent, body):
    source = "def f(end, cap, seq):\n    " + body + "\n"
    target = dict(path="f.py", target_site=len(source.splitlines()), working=source)
    data = labels()
    data["examples"].append(dict(inputs=dict(cap=9, end=9), output=True))
    reply = agent.learn_function(**data, **target)
    assert reply["file_status"] == "preview" and "end <= cap" in reply["patch"]
    more = [dict(inputs=dict(cap=3, end=2), output=True)]
    target["working"] = source.replace("end > cap", "end <= cap")
    same = agent.challenge_function(reply["lesson_ids"][0], more, **target)
    assert same["file_status"] == "unchanged" and not same["patch"]


@pytest.mark.parametrize("source,site", [
    ("if False: pass\n", "1"),
    ("if end < cap: pass\n", "1:5"),
    ("if run(end) < cap: pass\n", 1),
    ("if end < cap or end == cap: pass\n", 1),
    ("if 1 < end < cap: pass\n", 1),
    ("if end <= cap: pass\n", "0"),
    ("if end <= cap: pass\n", True),
    ("assert (end  # metres\n        < cap)\n", 1),
    ("def f(end, cap): return False\n", 1),
    ("def f(end):\n    return [end for end in seq if False for cap in seq]\n", 2),
    ("def f(end, cap):\n    assert False if False else True\n", 2),
    ("def f(end):\n    for cap in seq: pass\n    else: assert False\n", 3),
])
def test_unavailable_names_ambiguous_conditions_and_side_effects_are_refused(agent, source, site):
    with pytest.raises(ValueError):
        agent.learn_function(**labels(), path="a.py", working=source, target_site=site)


def test_boolean_return_can_be_taught_without_a_location(agent):
    data = labels()
    data["examples"].append(dict(inputs=dict(cap=9, end=9), output=False))
    result = agent.learn_function(**data, path="fit.py", working="def fits(end, cap): return True\n")
    assert result["file_status"] == "preview" and "+def fits(end, cap): return end < cap" in result["patch"]
