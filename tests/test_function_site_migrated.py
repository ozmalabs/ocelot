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
    ("if end < cap or end == cap or end < 5: pass\n", 1),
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


def locate_request(**overrides):
    return dict(name="fits", predicate=True, parameters=["n"], choices=[4],
                path="limits.py", working="if n < 2: run()\nif n < 4: save()\n",
                observed=rows(lambda n: n < 4, values=[3, 4, 5]),
                examples=rows(lambda n: n <= 4, values=[3, 4, 5])) | overrides


def test_find_the_matching_condition_by_observed_behaviour_even_when_it_comes_second(agent, tmp_path):
    data = locate_request()
    reply = agent.learn_function(**data)
    first, second = [dict(line=n, column=4) for n in (1, 2)]
    assert reply["location"] == dict(index=1, status="matched", candidates=[first, second],
                                     matches=[second], existing=[], coverage=None)
    assert reply["file_status"] == "preview" and reply["baseline"]["failed"] == [1]
    assert reply["validation"]["count"] == 3
    path = tmp_path / data["path"]
    path.write_text(data["working"])
    apply_patch(tmp_path, reply["patch"])
    assert path.read_text() == "if n < 2: run()\nif n <= 4: save()\n"


@pytest.mark.parametrize(("changes", "reason"), [
    ({"working": "assert 4 > n\nassert n < 4\n"}, "ambiguous_condition"),
    ({"working": "assert n < 5\nassert n < 4\n"}, "possible_current_result"),
    ({"working": "assert n <= 4\n"}, "no_matching_condition"),
    ({"working": "assert call(n) < 4\nassert True\n"}, "no_matching_condition"),
    ({"working": "assert n != 1\nassert n < k\n"}, "no_matching_condition"),
    ({"working": "assert (n  # quantity\n        < 4)\n"}, "protected_condition"),
    ({"observed": rows(lambda n: n <= 4, values=[3, 4, 5])}, "need_failure"),
    ({"observed": rows(lambda n: n < 4, values=[4, 8])}, "ambiguous_condition"),
    ({"working": "assert n < 4\n", "observed": rows(lambda n: n < 4, values=[4, 8])}, "need_agreement"),
    ({"observed": rows(lambda n: n < 4, values=[3, 4]) + rows(lambda n: True, values=[4])},
     "contradictory_observations"),
    ({"examples": rows(lambda n: n <= 4, values=[3, 4]) + rows(lambda n: False, values=[4])},
     "contradictory_examples"),
])
def test_location_requires_a_unique_writable_site_and_positive_and_negative_evidence(agent, changes, reason):
    reply = agent.learn_function(**locate_request(**changes))
    assert reply["location"]["status"] == reply["status"] == reason
    assert reply["file_status"] == "withheld" and not reply["source"] and not reply["patch"]
    assert reply["site"] is None and not reply["search"] and not reply["question"]


def test_two_names_in_another_order_and_multibyte_prefixes(agent, tmp_path):
    data = labels()
    data["examples"].append(dict(inputs=dict(cap=9, end=9), output=True))
    data["observed"] = [*data["examples"][:2], dict(inputs=dict(cap=9, end=9), output=False)]
    text = ("\ufeffassert cap == end\r\n"
            "value = '✓' if cap > end else '€'\r\n"
            "assert cap >= 9\r\n")
    reply = agent.learn_function(**data, path="file.py", working=text)
    assert reply["location"]["matches"] == [dict(line=2, column=18)]
    assert reply["site"]["expression"] == "cap > end" and len(reply["location"]["candidates"]) == 2
    path = tmp_path / "file.py"
    path.write_bytes(text.encode())
    apply_patch(tmp_path, reply["patch"])
    assert path.read_bytes() == text.replace("cap > end", "end <= cap").encode()


@pytest.mark.parametrize("bad", [
    dict(observed=[]), dict(observed=rows(lambda n: 0)), dict(observed=rows(lambda n: False, arg="m")),
    dict(path=None, working=None), dict(target_site=1), dict(predicate=False, examples=rows(lambda n: 5)),
    dict(working="assert n < 3\n" * 129),
])
def test_one_bounded_file_is_required_for_observations(agent, bad):
    with pytest.raises(ValueError):
        agent.learn_function(**locate_request(**bad))
    assert not agent.s.nodes("FunctionPractice")


def test_readings_alone_cannot_select_a_site():
    from domains.function_practice import PracticeError
    with closing(WorldAdapter(seeds=("function_practice",))) as world:
        assert world.inner.remove_rule(world.inner.rule_names().index("function_locate"))
        with pytest.raises(PracticeError):
            world.learn_function(**locate_request())


def condition_with_question():
    return locate_request(working="if n > 2: run()\nif n == 4: save()\n",
                          observed=rows(lambda n: n == 4, values=[3, 5]),
                          examples=rows(lambda n: n <= 4, values=[3, 5]))


def test_cli_find_a_guard_reload_and_answer_the_intended_equality_case(tmp_path):
    data = condition_with_question()
    repo = tmp_path / "repo"
    repo.mkdir()
    file = repo / data.pop("path")
    text = data.pop("working")
    file.write_text(text)
    spec = tmp_path / "data"
    spec.write_text(json.dumps(data))

    def cli(*args, code=2):
        response = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", repo,
                                   "--file", file.name, "--explain", "--json", *args],
                                  cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=30, text=True)
        assert response.returncode == code, response.stderr
        return json.loads(response.stdout), response.stderr

    saved = tmp_path / "question"
    query, explanation = cli("--learn-function", spec, "--save-session", saved)
    assert "Observed results 2:4" in explanation and "What should fits return" in explanation
    assert not query["patch"] and query["question"]["inputs"] == {"n": 4}
    answer = ["--load-session", saved, "--answer-function", str(query["request_id"]), "true"]
    file.write_text(text + "# unrelated\n")
    changed, _ = cli(*answer)
    assert changed["status"] == "stale_question" and not changed["patch"]
    file.write_text(text)
    result, _ = cli(*answer, code=0)
    assert result["location"] == query["location"] and result["validation"]["count"] == 3
    assert file.read_text() == text
    apply_patch(repo, result["patch"])
    assert file.read_text() == text.replace("==", "<=")
    file.write_text(text * 2)
    duplicate, message = cli("--learn-function", spec)
    assert duplicate["status"] == "ambiguous_condition" and not duplicate["patch"]
    assert "Observed results 2:4 4:4" in message and "--target-site" in message


@pytest.mark.parametrize("fault", ["prior", "basis", "old", "expected", "new_doc", "ambiguous", "second_answer"])
def test_breaking_the_subject_of_a_condition_question_withholds_the_answer(agent, fault):
    from substrate_rs import NodeID

    data = condition_with_question()
    first = agent.learn_function(**data)
    request = first["request_id"]
    lesson = NodeID(first["lesson_ids"][0])
    target = dict(path=data["path"], working=data["working"])
    if fault == "prior":
        agent.s.set_attr(NodeID(request), "location", {})
    if fault == "basis":
        root = agent.s.node(NodeID(request))["attrs"]["readings"][0]["site_root"]
        child, = agent.s.neighbours(root, "child.b")
        agent.s.set_attr(child, "value", 4)
    if fault in {"old", "expected"}:
        comparison = agent.s.node(lesson)["attrs"]["comparison"]
        comparison["observed" if fault == "old" else "desired"][1]["output"] = True
        agent.s.set_attr(lesson, "comparison", comparison)
    if fault == "new_doc":
        target["path"] = "moved.py"
    if fault == "ambiguous":
        target["working"] += "if 4 == n: save()\n"
    if fault == "second_answer":
        assert agent.answer_function(request, False, **target)["patch"]
    rejected = agent.answer_function(request, True, **target)
    assert rejected["status"] in {"stale_question", "stale_trial"}
    assert not rejected["source"] and not rejected["patch"]


@pytest.mark.parametrize("fault", ["location", "readings", "child", "observed"])
def test_condition_evidence_is_rechecked_at_release(agent, monkeypatch, fault):
    from domains import function_practice

    read = function_practice._readback

    def altered(world, source, name, parameters):
        trials = world.s.nodes("FunctionTrial")
        if trials:
            trial, = trials
            attrs = world.s.node(trial)["attrs"]
            if fault == "location":
                world.s.set_attr(trial, "location", dict(attrs["location"], index=0))
            if fault == "readings":
                world.s.set_attr(trial, "readings", attrs["readings"][1:])
            if fault == "child":
                root = attrs["readings"][0]["site_root"]
                child, = world.s.neighbours(root, "child.b")
                world.s.set_attr(child, "value", 4)
            if fault == "observed":
                world.s.set_attr(attrs["study"], "comparison", None)
        return read(world, source, name, parameters)

    monkeypatch.setattr(function_practice, "_readback", altered)
    result = agent.learn_function(**locate_request())
    assert result["status"] == "stale_observation" and result["file_status"] == "withheld"
    assert not result["source"] and not result["patch"] and not result["question"]


@pytest.mark.parametrize("boundary", [-2**31 + 1, -5, 0, 8, 2**31 - 1])
def test_a_reversal_has_no_preserved_row_but_can_have_complete_evidence(agent, boundary):
    points = [x for x in (boundary - 1, boundary, boundary + 1) if abs(x) < 2**31]
    spec = locate_request(working=f"assert n != {boundary}\n", choices=[boundary],
                          observed=rows(lambda n: n != boundary, values=points),
                          examples=rows(lambda n: n == boundary, values=points))
    result = agent.learn_function(**spec)
    assert result["location"]["coverage"] == dict(covered=len(points), required=len(points),
                                                  extra_literal=False, complete=True)
    assert result["file_status"] == "preview" and not result["validation"]["failed"]


@pytest.mark.parametrize("points,choices,covered,required,extra", [
    ([-7, 2, 3, 50], [0], 2, 3, False),
    ([-7, 0, 3, 50], [-1, 0], 3, 4, False),
    ([-5, -4, -3], [-4], 3, 3, True),
    ([-5, -4, -3, 0, 1], [-4], 3, 3, True),
])
def test_a_missing_order_or_unlisted_literal_cannot_establish_a_reversal(
        agent, points, choices, covered, required, extra):
    result = agent.learn_function(**locate_request(
        working="if n == 0: pass\n", choices=choices, observed=rows(lambda n: n == 0, values=points),
        examples=rows(lambda n: n != 0, values=points)))
    assert result["location"]["coverage"] == dict(covered=covered, required=required,
                                                  extra_literal=extra, complete=False)
    assert not result["patch"] and result["status"] == "need_agreement"


@pytest.mark.parametrize("complete", [True, False])
def test_reversed_operand_order_uses_shared_values_and_requires_a_tie(agent, complete):
    measured = [(10, 5), (-5, 8), (6, 6)]
    intended = measured if complete else measured[:2] + [(7, 7)]
    result = agent.learn_function(
        "compare", ["u", "v"], [dict(inputs=dict(u=a, v=b), output=a >= b) for a, b in intended],
        observed=[dict(inputs=dict(u=a, v=b), output=b > a) for a, b in measured],
        predicate=True, path="a.py", working="while v > u: break\n")
    info = result["location"]["coverage"]
    assert info["complete"] is complete and info["required"] == 3 and info["covered"] == (3 if complete else 2)
    assert bool(result["patch"]) is complete


def test_coverage_of_all_thirteen_orders_establishes_the_opposite_of_a_conjunction(agent):
    from itertools import product

    observed = [dict(inputs=dict(x=a, y=b, z=c), output=a > b > c)
                for a, b, c in product([-6, 11, 12], repeat=3)]
    result = agent.learn_function("guard", ["x", "y", "z"], [dict(r, output=not r["output"]) for r in observed],
                                  observed=observed, predicate=True, path="a.py",
                                  working="assert x > y and y > z\n")
    assert result["location"]["coverage"] == dict(complete=True, covered=13, required=13, extra_literal=False)
    assert result["file_status"] == "preview" and " or " in result["patch"]


@pytest.mark.parametrize("choice", [False, True])
def test_ask_about_the_missing_side_of_a_range_before_proposing_a_single_test(agent, tmp_path, choice):
    site = dict(path="a.py", working="def check(n): assert False\n", target_site=1)
    query = agent.learn_function("outside", ["n"], rows(lambda n: n < 0, values=[-4, 0, 1, 7]),
                                 choices=[0, 7], predicate=True, **site)
    assert query["file_status"] == "needs_clarification" and not query["patch"]
    assert query["question"]["inputs"] == {"n": 8} and query["question"]["behaviours"] == 2
    agent.save(tmp_path / "q")
    with closing(WorldAdapter.load(tmp_path / "q")) as reviewer:
        result = reviewer.answer_function(query["request_id"], choice, **site)
        assert not result["question"] and result["file_status"] == "preview"
        assert (" or " in result["patch"]) is choice
        path = tmp_path / "a.py"
        path.write_text(site["working"])
        apply_patch(tmp_path, result["patch"])
        functions = {}
        exec(path.read_text(), functions)
        for n in range(-12, 15):
            if n < 0 or (choice and n > 7):
                functions["check"](n)
            else:
                with pytest.raises(AssertionError):
                    functions["check"](n)
        again = reviewer.answer_function(query["request_id"], not choice, **site)
        assert again["status"] == "stale_question" and not again["patch"]


def test_find_a_disjunction_recheck_the_output_and_leave_an_already_correct_guard(agent):
    wanted = rows(lambda n: n < -4 or n >= 7, values=[-6, -4, 0, 7, 9])
    options = dict(working="if n < -4 or n > 7: go()\nif n < -4 and n > 7: stop()\n",
                   path="a.py", choices=[-4, 7], predicate=True)
    result = agent.learn_function("limit", ["n"], wanted, **options,
                                  observed=rows(lambda n: n < -4 or n > 7, values=[-6, -4, 0, 7, 9]))
    assert result["location"]["matches"] == [dict(line=1, column=4)]
    assert "+if n < -4 or n >= 7: go()" in result["patch"]
    assert result["baseline"]["failed"] == [3] and not result["validation"]["failed"]
    options["working"] = options["working"].replace("> 7", ">= 7", 1)
    stable = agent.learn_function("check", ["n"], wanted, **options, target_site=1)
    assert stable["file_status"] == "unchanged" and not stable["patch"]


@pytest.mark.parametrize("bad", ["n < 1 or helper()", "n + 1 < 4 or n < 0", "n > 0 or n < 4 and n > 7"])
def test_accepting_or_still_requires_two_plain_comparisons(agent, bad):
    with pytest.raises(ValueError):
        agent.learn_function("check", ["n"], rows(lambda n: n < 0), predicate=True,
                             path="a.py", working=f"if {bad}: pass\n", target_site=1)


# CPython 3.12 split checked and definitely initialised local reads.
local_positions = pytest.mark.skipif(
    sys.implementation.name != "cpython" or sys.version_info < (3, 12)
    or not any(first is not None for _, _, first, _ in square_plus_one.__code__.co_positions()),
    reason="requires CPython 3.12 or later with instruction ranges")


@local_positions
@pytest.mark.parametrize("setup", [
    "cap = end + 5",
    "if end: cap = 3\n    else: cap = 5",
    "if end: return ''\n    else: cap = 5",
    "cap, unused = values()",
])
def test_introduce_a_local_at_one_exact_condition_after_restart(agent, tmp_path, setup):
    # The adapter may compile the text. Executing it would fail.
    before = ("\ufefffail_if_imported()\ndef f(end):\n    " + setup +
              "\n    return '✓' if False else 'no' if False else None  # keep").replace("\n", "\r\n")
    line = before.splitlines()[-1]
    column = len(line[:line.index("False")].encode()) + 1
    target = dict(path="example.py", working=before, target_site=f"{len(before.splitlines())}:{column}")
    reply = agent.learn_function(**labels(), **target)
    assert reply["question"] and not reply["patch"]
    cap = reply["site"]["inputs"][1]
    assert cap["name"] == "cap" and not cap["lexical"]
    assert cap["reads"] and set(cap["reads"]) <= {"LOAD_FAST", "LOAD_FAST_BORROW"}
    agent.save(tmp_path / "question")
    with closing(WorldAdapter.load(tmp_path / "question")) as restored:
        response = restored.answer_function(reply["request_id"], True, **target)
    assert response["file_status"] == "preview"
    path = tmp_path / "example.py"
    path.write_bytes(before.encode())
    apply_patch(tmp_path, response["patch"])
    assert path.read_bytes() == before.replace("False", "end <= cap", 1).encode()


@pytest.mark.parametrize("source", [
    "def f(end):\n    if end: cap = 3\n    if False: return",
    "def f(end):\n    cap = 3\n    del cap\n    if False: return",
    "def f(end):\n    cap = 3\n    while False:\n        del cap",
    "def f(end):\n    cap = 3\n    try: pass\n    except Exception as cap: pass\n    if False: return",
    "def f(end):\n    try: cap = value()\n    except Exception: pass\n    if False: return",
    "def f(end):\n    if False: return\n    cap = 1",
    "def f(end):\n    for cap in seq: pass\n    if False: return",
    "def f(end):\n    cap = 1\n    def other(): return cap\n    if False: return",
    "def f(end):\n    cap = 1\n    def other(end):\n        if False: return",
    "def f(end):\n    cap = 1\n    def other(end):\n        if False: return\n        cap = 2",
    "def f(end):\n    global cap\n    cap = 1\n    if False: return",
    "end, cap = 2, 3\nif False: pass",
    "def f(end):\n    cap = 5\n    return [end for end in seq if False for cap in seq]",
])
def test_no_new_unbound_nonlocal_or_module_input(agent, source):
    line = next(i for i, s in enumerate(source.splitlines(), 1) if "False" in s)
    with pytest.raises(ValueError, match="available at this condition"):
        agent.learn_function(**labels(), path="a.py", working=source, target_site=line)
    trial, = agent.s.nodes("FunctionTrial")
    state = agent.s.node(trial)["attrs"]
    assert state["status"] == "unavailable_input" and state["file_status"] == "withheld"
    assert not state["search"] and not state["question"] and not state["replacement"]


@local_positions
@pytest.mark.parametrize("prelude", [
    "def f(end, cap):\n    del end",
    "def f(end):\n    for cap in seq:\n        del cap",
])
def test_compiler_check_vetoes_even_an_enclosing_argument_or_loop_target(agent, prelude):
    source = prelude + "\n" + prelude.splitlines()[-1].split("del")[0] + "if False: pass"
    with pytest.raises(ValueError, match="available at this condition"):
        agent.learn_function(**labels(), path="a.py", working=source, target_site=len(source.splitlines()))
    trial, = agent.s.nodes("FunctionTrial")
    inputs = agent.s.node(trial)["attrs"]["site"]["inputs"]
    assert all(p["lexical"] for p in inputs)
    assert any("LOAD_FAST_CHECK" in p["reads"] for p in inputs)


@pytest.mark.parametrize("reads", [
    (), ("LOAD_FAST_CHECK",), ("LOAD_NAME",), ("LOAD_GLOBAL",), ("LOAD_DEREF",),
    ("LOAD_FAST", "LOAD_FAST_CHECK"), ("LOAD_FAST_BORROW", "unexpected"),
])
def test_unknown_or_conflicting_instruction_evidence_is_insufficient(agent, monkeypatch, reads):
    from domains import function_site
    monkeypatch.setattr(function_site, "_reads", lambda site, name: reads if name == "cap" else ())
    source = "def f(end):\n    cap = 5\n    if False: return"
    with pytest.raises(ValueError, match="available at this condition"):
        agent.learn_function(**labels(), path="a.py", working=source, target_site=3)


def test_a_changed_binding_observation_cannot_answer_an_earlier_question(agent, monkeypatch):
    from domains import function_site
    monkeypatch.setattr(function_site, "_reads", lambda *a: ("LOAD_FAST",))
    target = dict(path="a.py", working="def f(end):\n    cap = 5\n    if False: return", target_site=3)
    query = agent.learn_function(**labels(), **target)
    monkeypatch.setattr(function_site, "_reads", lambda *a: ())
    stale = agent.answer_function(query["request_id"], True, **target)
    assert stale["status"] == "stale_question" and not stale["patch"] and not stale["question"]
    monkeypatch.setattr(function_site, "_reads", lambda *a: ("LOAD_FAST",))
    assert agent.answer_function(query["request_id"], True, **target)["patch"]


def test_input_evidence_is_bound_to_the_explicit_site_until_release(agent, monkeypatch):
    from domains import function_practice, function_site
    monkeypatch.setattr(function_site, "_reads", lambda *a: ("LOAD_FAST",))
    read = function_practice._readback

    def altered(world, source, name, parameters):
        trials = world.s.nodes("FunctionTrial")
        if trials:
            trial, = trials
            site = world.s.node(trial)["attrs"]["site"]
            site["inputs"][1]["reads"] = []
            world.s.set_attr(trial, "site", site)
        return read(world, source, name, parameters)

    monkeypatch.setattr(function_practice, "_readback", altered)
    data = labels()
    data["examples"].append(dict(inputs=dict(end=4, cap=4), output=True))
    result = agent.learn_function(**data, path="a.py", working="def f(end):\n    cap = 5\n    if False: return",
                                  target_site=3)
    assert result["status"] == "stale_observation" and result["file_status"] == "withheld"
    assert not result["patch"] and not result["source"] and not result["question"]


def test_disabling_source_ranges_prevents_a_new_local_from_being_inferred():
    # A read elsewhere in the code object cannot witness a particular site.
    program = ("from domains.function_site import locate\n"
               "site = locate('a.py', 'def f(end):\\n    cap = 5\\n    if False: return cap\\n', "
               "'fits', ['end', 'cap'], predicate=True, target_site=3)\n"
               "print(site.inputs[1])\n")
    child = subprocess.run([sys.executable, "-X", "no_debug_ranges", "-c", program],
                           cwd=Path(__file__).resolve().parents[1], timeout=15, capture_output=True, check=True)
    assert child.stdout.strip() == b"('cap', False, ())"


def test_without_a_compileable_module_there_is_no_evidence_for_a_new_local(agent):
    source = "def f(end):\n    cap = 3\n    if False: return\nreturn 5"
    with pytest.raises(ValueError, match="available at this condition"):
        agent.learn_function(**labels(), path="a.py", working=source, target_site=3)


def threshold_request(working, predicate, values=(-4, 0, 2, 3, 4, 9), site=1):
    return dict(name="fits", parameters=["n"], predicate=True, threshold=True, path="sample.py",
                target_site=site, working=working, examples=rows(predicate, values=values))


@pytest.mark.parametrize("left", ["read()", "box[read()]", "meter.value", "amount"])
@pytest.mark.parametrize("op", ["==", "!=", "<", "<=", ">", ">="])
def test_one_integer_reading_one_evaluation_for_every_operator(agent, tmp_path, left, op):
    import operator
    accepts = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
               ">": operator.gt, ">=": operator.ge}[op]
    source = f"\ufeff# ✓\r\ndef f():\r\n    return '✓' if ({left})  {op}\t(-5) else 'no'  # untouched"
    trial = threshold_request(source, lambda n: accepts(n, 3), site=3)
    answer = agent.learn_function(**trial)
    assert answer["file_status"] == "preview" and not answer["question"]
    assert answer["search"]["term_str"] == f"n {op} 3"
    path = tmp_path / "sample.py"
    path.write_bytes(source.encode())
    apply_patch(tmp_path, answer["patch"])
    assert path.read_bytes() == source.replace("(-5)", "(3)").encode()
    calls = []
    def read():
        calls.append("read")
        return x
    class Meter:
        value = property(lambda self: read())
    env = {"__builtins__": {}, "read": read, "box": {}, "meter": Meter()}
    exec(path.read_bytes(), env)
    for x in (-9, -5, -1, 2, 3, 4, 42):
        calls.clear()
        env["amount"] = env["box"][x] = x
        assert env["f"]() == ("✓" if accepts(x, 3) else "no")
        assert calls == ([] if left == "amount" else ["read"])
    repeat = agent.learn_function(**(trial | dict(name="again", working=path.read_bytes().decode())))
    assert repeat["file_status"] == "unchanged" and not repeat["patch"]


def test_a_measurement_and_its_question_stay_with_the_original_file(agent, tmp_path):
    source = "def fits(packet):\n    return True if packet.length() < 3 else False\n"
    first = threshold_request(source, lambda n: n <= 4, values=[-1, 3, 5, 9], site=2)
    trial = agent.learn_function(**first)
    assert trial["question"]["inputs"] == {"n": 4} and not trial["patch"]
    assert trial["site"]["measurement"] == "packet.length() < 3"
    agent.save(tmp_path / "snapshot")
    with closing(WorldAdapter.load(tmp_path / "snapshot")) as other:
        def answer(body):
            return other.answer_function(trial["request_id"], True, path="sample.py", target_site=2, working=body)
        wrong = answer(source.replace("length", "height"))
        assert wrong["status"] == "stale_question" and not wrong["patch"]
        corrected = answer(source)
        assert corrected["cuts"] == [4, 5] and corrected["file_status"] == "preview"
        assert "+    return True if packet.length() < 5 else False" in corrected["patch"]
        assert not answer(source)["patch"]


@pytest.mark.parametrize("body", [
    "read() == None", "read() is 5", "read() == True", "read() < limit", "read() < 1.5",
    "a < b < 4", "read() < 3 or read() > 4", "3 < read()", "read() > 2147483648",
    "3 < 5", "False", "read() < n", "read() == -True", "read() == (1 + 2)",
    "read()  # keep\n    < 4",
])
def test_refuse_unmeasured_or_unsupported_comparisons(agent, body):
    with pytest.raises(ValueError):
        agent.learn_function(**threshold_request("assert (" + body + ")\n", lambda n: n == 3))


def test_measured_site_will_not_duplicate_or_replace_the_left_side():
    from domains.function_site import locate
    site = locate("f.py", "assert len(items) < 3\n", "small", ["n"],
                  predicate=True, threshold=True, target_site=1)
    for bad in ("n < 3 or n > 9", "k >= 3", "n > 3 < n", "0 < n", "call(n)", "n < 2147483648"):
        with pytest.raises(ValueError):
            site.patch(bad)


def test_preserve_a_multiline_call_and_change_the_operator_and_bound(agent, tmp_path):
    before = "assert (read('n',\n             key=3) != 10)\n"
    trial = threshold_request(before, lambda n: n >= 3, site=1)
    answer = agent.learn_function(**trial)
    assert answer["file_status"] == "preview"
    path = tmp_path / "sample.py"
    path.write_bytes(before.encode())
    apply_patch(tmp_path, answer["patch"])
    assert path.read_text() in [before.replace("!= 10", s) for s in ("> 2", ">= 3")]


def test_cli_can_teach_a_comparison_without_supplying_literal_choices(tmp_path):
    root = tmp_path / "fixture"
    root.mkdir()
    path = root / "sample.py"
    path.write_text("assert read() < 4\n")
    data = dict(name="fits", parameters=["n"], predicate=True, threshold=True,
                examples=rows(lambda n: n < 7, values=[-1, 5, 7, 9]))
    session, inputs = tmp_path / "lesson", tmp_path / "labels.json"
    inputs.write_text(json.dumps(data))

    def cli(*args, code):
        call = subprocess.run([sys.executable, "-m", "scripts.ocelot_code",
                               "--root", str(root), "--file", path.name, "--target-site", "1",
                               "--explain", "--json", *map(str, args)], capture_output=True,
                              cwd=Path(__file__).resolve().parents[1], timeout=30)
        assert call.returncode == code, call.stderr
        assert path.read_text() == "assert read() < 4\n"
        return json.loads(call.stdout), call.stderr

    question, output = cli("--learn-function", inputs, "--save-session", session, code=2)
    assert b"representative" in output and not question["patch"]
    assert question["question"]["inputs"] == {"n": 6}
    for outcome, new_limit in (("true", 7), ("false", 6)):
        reply, _ = cli("--load-session", session, "--answer-function",
                       question["request_id"], outcome, code=0)
        assert f"+assert read() < {new_limit}" in reply["patch"]


@pytest.mark.parametrize("field", ["cuts", "examples", "selection", "inline"])
def test_the_preview_rechecks_measurement_evidence_on_readback(agent, monkeypatch, field):
    from domains import function_practice
    read = function_practice._readback

    def tamper(world, source, name, parameters):
        for trial in world.s.nodes("FunctionTrial"):
            world.s.set_attr(trial, field, None)
        return read(world, source, name, parameters)

    monkeypatch.setattr(function_practice, "_readback", tamper)
    answer = agent.learn_function(**threshold_request("if len(rows) == 3: pass", lambda n: n == 4))
    assert answer["status"] == "stale_observation"
    assert not answer["patch"] and not answer["question"] and not answer["source"]


@pytest.mark.parametrize("start", [-2147483644, -33, 0, 6, 2147483647])
@pytest.mark.parametrize("old_op", ["<", "!="])
def test_a_near_change_can_be_confirmed_by_two_adjacent_observations(agent, start, old_op):
    source = f"assert read() {old_op} {start}"
    values = sorted({1 - 2**31, start, 2**31 - 1})
    first = threshold_request(source, lambda n: n < start - 1, values=values)
    result = agent.learn_function(**first)
    for value, label in ((start - 1, False), (start - 2, True)):
        assert result["question"]["inputs"] == {"n": value} and not result["patch"]
        result = agent.answer_function(result["request_id"], label,
                                       path="sample.py", working=source, target_site=1)
    assert result["file_status"] == "preview" and not result["question"]
    assert f"+assert read() < {start - 1}" in result["patch"] or f"+assert read() <= {start - 2}" in result["patch"]


@pytest.mark.parametrize("start", [1 - 2**31, -1024, 0, 10000])
def test_a_distant_change_still_bisects_after_the_local_probes(agent, start):
    source = f"assert meter.total <= {start}"
    limit, bound = 2**31 - 1, 999999999
    values = sorted({-limit, start, limit})
    result = agent.learn_function(**threshold_request(source, lambda n: n <= bound, values=values))
    for step in range(36):
        if not result["question"]:
            break
        n = result["question"]["inputs"]["n"]
        if step < 2:
            assert n == start + step + 1
        else:
            assert n == result["cuts"][1]
        assert n not in values and abs(n) <= limit
        values.append(n)
        result = agent.answer_function(result["request_id"], n <= bound,
                                       path="sample.py", working=source, target_site=1)
    assert not result["question"] and f"+assert meter.total <= {bound}" in result["patch"]


def test_no_measurement_is_repeated_just_because_it_was_near_the_old_boundary(agent):
    trial = threshold_request("if value >= 0: go()", lambda n: n != 9, values=[-3, 1, 9, 10])
    answer = agent.learn_function(**trial)
    assert not answer["question"] and "+if value != 9: go()" in answer["patch"]
