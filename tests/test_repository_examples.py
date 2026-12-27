"""A public observation is not a truth label for a new input."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id
from domains.repository_examples import ExampleChecks, example_checks, validate
from scripts import ocelot_code as cli


SOURCE = {"shop.py": "def allowed(count, supply):\n    return count < supply\n"}
TICKET = "The last stock item was unavailable."
LABELS = [{"args": [3, 3], "expected": True}, {"args": [4, 3], "expected": False}]
BASE = {"function": "shop.allowed", "examples": LABELS}
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")
guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")


def ask(config, sources=SOURCE, budget=32):
    with example_checks(sources, config) as checks:
        return coding.repair(TICKET, sources, checks=checks, budget=budget)


@guest
@native
def test_an_actual_disagreement_and_both_possible_answers():
    result = ask(dict(BASE, nearby=True))
    assert result["status"] == "needs_clarification" and not result["patch"]
    assert result["question"] == dict(function="shop.allowed", args=[2, 3])
    graph = result["native_graph"]
    nodes = [n["type"] for n in graph["nodes"]]
    assert "CodeProposal" not in nodes
    assert nodes.count("CodeBehaviorQuestion") == 1
    assert nodes.count("CodeRepairReproduction") == 2
    assert nodes.count("CodeBehaviorPrediction") == 4
    assert sum(e["type"] == "distinguishes" for e in graph["edges"]) == 2
    assert len({n["attrs"]["trial"] for n in graph["nodes"] if "trial" in n["attrs"]}) == result["trials"] + 1
    for expected, syntax in [(True, "<="), (False, "==")]:
        with_new = [*LABELS, {"args": [2, 3], "expected": expected}]
        response = ask(dict(BASE, examples=with_new, nearby=True))
        assert response["status"] == "proposed" and response["public_checks"] == "improved_twice"
        assert response["revisions"][0]["updated"] == SOURCE["shop.py"].replace("<", syntax)
        assert "question" not in response


@guest
@native
def test_only_use_permitted_inputs_and_repeat_the_selected_one_alone():
    result = ask(dict(BASE, questions=[[3, 3], [9, 0], [17, 24], [0, 11]]))
    assert result["question"]["args"] == [17, 24]
    phases = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeBehaviorPrediction"]
    assert [r["inputs"] for r in phases] == ["3", "3", "1", "1"]
    assert all("values" not in r for r in phases)
    for cfg in [BASE, dict(BASE, questions=[[8, 3], [3, 3]]), dict(BASE, questions=[["invalid", 8]])]:
        no_difference = ask(cfg)
        assert no_difference["status"] == "needs_clarification"
        assert not no_difference["patch"] and "question" not in no_difference
    short = ask(dict(BASE, nearby=True), budget=7)
    assert short["status"] == "needs_clarification" and "budget" in short["reason"]
    assert short["trials"] <= 7 and "question" not in short


@guest
@native
def test_observer_binds_mutable_input_and_rejects_unrequested_questions():
    config = deepcopy(dict(BASE, questions=[[5, 9]]))
    with example_checks(SOURCE, config) as checks:
        original = deepcopy(config)
        config["examples"].clear()
        checks.contract["questions"].clear()
        assert checks.contract == original
        with pytest.raises(ValueError, match="unpermitted"):
            checks.observe({"phase": "contrast", "questions": [[False, 9]]}, {})
        result = coding.repair(TICKET, SOURCE, checks=checks)
        assert result["question"]["args"] == [5, 9]


@guest
@native
def test_a_generated_pair_needs_permission_and_both_answers_are_possible(capsys):
    files = {"shop.py": "def allowed(rows):\n    return rows[0]['n'] < rows[-1]['n']\n"}
    x, y = {"m": 3, "n": 4}, {"m": 4, "n": 3}
    first = {"args": [[dict(x, old=1), dict(y, old=1)]], "expected": False}
    single = {"args": [[dict(y, new=2)]], "expected": True}
    question = [[dict(y, new=2), dict(x, new=2)]]
    cfg = dict(BASE, examples=[first, single], questions=[[[]]])
    refused = ask(cfg, files)
    assert refused["status"] == "needs_clarification" and "question" not in refused
    cfg["complete_pairs"] = True
    result = ask(cfg, files)
    assert result["question"] == {"function": "shop.allowed", "args": question}
    assert result["status"] == "needs_clarification" and not result["patch"]
    graph = result["native_graph"]
    nodes = {n["id"]: n for n in graph["nodes"]}
    edge, = [e for e in graph["edges"] if e["type"] == "derived_from"]
    assert nodes[edge["src"]]["type"] == "CodeBehaviorQuestion"
    origin = nodes[edge["tgt"]]
    assert origin["type"] == "CodeQuestionPattern"
    assert origin["attrs"] == dict(template="0", base="1", argument="0", fields='["m","n"]')
    calls = [n["attrs"]["inputs"] for n in nodes.values() if n["type"] == "CodeBehaviorPrediction"]
    assert calls == ["2", "2", "1", "1"]
    cli.explain(graph)
    assert 'Example 1 swaps fields ["m","n"]. Trying that swap in argument 1 of example 2.' in capsys.readouterr().err
    for answer, op in [(True, "<="), (False, "==")]:
        extra = {"args": question, "expected": answer}
        revised = ask(dict(cfg, examples=[first, single, extra]), files)
        assert revised["status"] == "proposed", revised.get("reason")
        assert revised["revisions"][0]["updated"] == files["shop.py"].replace("<", op)


def test_observer_rejects_an_unrelated_or_inexact_pair_before_execution(monkeypatch, tmp_path):
    a, b = {"left": 0, "right": 1}, {"left": 1, "right": 0}
    examples = [dict(args=[3, [a, b]], expected=0), dict(args=[3, [dict(a, count=1)]], expected=1)]
    cfg = dict(BASE, examples=examples, complete_pairs=True)
    row = [3, [dict(a, count=1), dict(b, count=1)]]
    source = dict(template=0, base=1, argument=1, fields=["left", "right"])
    checks = ExampleChecks(SOURCE, cfg, tmp_path)
    monkeypatch.setattr(checks, "_execute", lambda inputs, *args, **kwargs: inputs)

    def observe(args, sources):
        return checks.observe(dict(phase="contrast", questions=[args], pair_sources=sources), {})

    assert observe(row, {"0": source}) == {"function": "shop.allowed", "questions": [row]}
    for changed in [dict(template=True), dict(base=-1), dict(argument=0), dict(argument=None),
                    dict(fields=["left", "count"]), dict(fields=["right"]), dict(fields=[1, 0])]:
        with pytest.raises(ValueError, match="unpermitted"):
            observe(row, {"0": {**source, **changed}})
    for altered in [[4, row[1]], [3, [a, b]], [3, [*row[1], b]], [3, [row[1][0], dict(b, count=True)]],
                    [3, [row[1][0], dict(b, count=1, right=False)]]]:
        with pytest.raises(ValueError, match="unpermitted"):
            observe(altered, {"0": source})
    for sources in [{}, {"0": {}}, {"1": source}, None, []]:
        with pytest.raises(ValueError, match="unpermitted"):
            observe(row, sources)
    with example_checks(SOURCE, dict(cfg, complete_pairs=False)) as off:
        assert "complete_pairs" not in off.examples
        with pytest.raises(ValueError, match="unpermitted"):
            off.observe(dict(phase="repeat_contrast", questions=[row], pair_sources={"0": source}), {})


@guest
@native
def test_json_types_are_strict_and_non_json_return_is_a_failure():
    for value in ["0", "None", "()", "float('nan')", "'0'"]:
        files = {"shop.py": f"def allowed(count, supply):\n    return {value}\n"}
        result = ask(dict(BASE, examples=[LABELS[1]]), files)
        parent, = [n["attrs"] for n in result["native_graph"]["nodes"]
                   if n["type"] == "CodeRepairObservation" and n["attrs"]["phase"] == "parent"]
        assert parent["failed"] == "1"


@guest
@native
@pytest.mark.parametrize("root", [".", "client/python"])
def test_saved_question_can_be_answered_after_restart(tmp_path, capsys, root):
    src = tmp_path / "checkout"
    src.mkdir()
    target = src / root / "shop.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(SOURCE["shop.py"])
    files = {target.relative_to(src).as_posix(): SOURCE["shop.py"]}
    if root != ".":
        (src / "shop.py").write_text(SOURCE["shop.py"])
        files.update(SOURCE)
    for command in (["init", "-q"], ["add", "."], ["-c", "user.name=Example", "-c",
                    "user.email=example@example.invalid", "-c", "commit.gpgsign=false", "commit", "-qm", "parent"]):
        subprocess.run(["git", "-C", src, *command], check=True)
    config = tmp_path / "inputs.json"
    config.write_text(json.dumps(dict(BASE, questions=[[2, 3]])))
    state = tmp_path / "state"
    args = ["--root", str(src), "--repair", "--repair-examples", str(config), "--json"]
    scoped = [*args, "--python-root", root]
    assert cli.main([*scoped, "--ticket", TICKET, "--save-session", str(state), "--explain"]) == 2
    initial = state.read_bytes()
    out = capsys.readouterr()
    assert "repeat_contrast" in out.err
    first = json.loads(out.out)
    assert first["question"]["args"] == [2, 3]
    assert first["corpus_sha256"] == corpus_id(files)
    reply = [*scoped, "--load-session", str(state), "--clarify", str(first["request_id"])]
    original = config.read_bytes()
    assert cli.main([*reply, "--answer-json", "false"]) == 0
    alternate = json.loads(capsys.readouterr().out)
    assert "count == supply" in alternate["patch"]
    assert config.read_bytes() == original and state.read_bytes() == initial
    for bad in ["undefined", "0.5", '{"k": 0, "k": 1}', "[" * 1500 + "]" * 1500]:
        with pytest.raises(SystemExit):
            cli.main([*reply, "--answer-json", bad])
        capsys.readouterr()
    config.write_text(json.dumps(dict(BASE, examples=[*LABELS, {"args": [2, 3], "expected": True}])))
    with pytest.raises(SystemExit):
        cli.main([*reply, "--answer-json", "false"])
    assert "distinct arguments" in capsys.readouterr().err
    if root != ".":
        with pytest.raises(SystemExit):
            cli.main([*args, "--load-session", str(state), "--clarify", str(first["request_id"])])
        assert "keep the original Python import root" in capsys.readouterr().err
    assert cli.main([*scoped, "--load-session", str(state), "--clarify", str(first["request_id"]),
                     "--save-session", str(tmp_path / "new")]) == 0
    second = json.loads(capsys.readouterr().out)
    assert first["request_id"] == second["clarifies"]
    assert first["corpus_sha256"] == second["corpus_sha256"]
    assert second["revisions"][0]["path"] == target.relative_to(src).as_posix()
    assert second["public_checks"] == "improved_twice" and "count <= supply" in second["patch"]
    assert state.read_bytes() == initial
    assert not subprocess.check_output(["git", "-C", src, "status", "--porcelain"])


@guest
@native
def test_saved_inputs_are_checked_before_reexecuting(tmp_path, monkeypatch):
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world, example_checks(SOURCE, dict(BASE, nearby=True)) as checks:
        first = world.repair_code_change(TICKET, SOURCE, checks=checks)
        key = first["request_id"]
        monkeypatch.setattr(ExampleChecks, "observe", lambda *_: pytest.fail("unexpected execution"))
        for label in (None, False, 0, "unknown", [["left", "right"]]):
            original = checks.contract
            answered = coding.answer_example(world, key, original, label)
            assert answered["examples"] == [*LABELS, {"args": [2, 3], "expected": label}]
            assert original == dict(BASE, nearby=True)
        with pytest.raises(ValueError, match="invalid saved question"):
            coding.answer_example(world, key, dict(BASE, function="other.allowed"), True)
        with pytest.raises(ValueError, match="original trusted examples"):
            world.clarify_code_repair(key, SOURCE, detail="Run anyway")
        for labels in [LABELS, LABELS[:1], LABELS[::-1], [*LABELS, {"args": [2, 2], "expected": True}],
                       [dict(LABELS[0], expected=1), LABELS[1], {"args": [2, 3], "expected": True}]]:
            with example_checks(SOURCE, dict(BASE, examples=labels)) as new:
                with pytest.raises(ValueError):
                    world.clarify_code_repair(key, SOURCE, checks=new)


@guest
@native
def test_comparing_repairs_requires_a_free_slot_for_the_answer(tmp_path):
    from substrate.world_adapter import WorldAdapter

    labels = [dict(args=[n, 3], expected=n == 3) for n in range(3, 67)]
    full = dict(BASE, examples=labels, questions=[[2, 3]], nearby=True)
    result = ask(full)
    assert result["status"] == "needs_clarification" and "question" not in result and not result["patch"]
    assert "64 example slots" in result["reason"]
    assert not any(n["type"] in ("CodeBehaviorPrediction", "CodeRepairReproduction")
                   for n in result["native_graph"]["nodes"])

    room = dict(full, examples=labels[:-1])
    saved = tmp_path / "state"
    with closing(WorldAdapter(seeds=())) as world, example_checks(SOURCE, room) as checks:
        first = world.repair_code_change(TICKET, SOURCE, checks=checks)
        assert first["question"]["args"] == [2, 3]
        world.save(saved)
    with closing(WorldAdapter.load(saved)) as world:
        inputs = coding.answer_example(world, first["request_id"], room, True)
        assert len(inputs["examples"]) == 64
        with example_checks(SOURCE, inputs) as checks:
            final = world.clarify_code_repair(first["request_id"], SOURCE, checks=checks)
        assert final["status"] == "proposed" and "count <= supply" in final["patch"]


@guest
@native
def test_refusal_without_a_distinguishing_input_cannot_use_an_inline_answer():
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as world, example_checks(SOURCE, BASE) as checks:
        result = world.repair_code_change(TICKET, SOURCE, checks=checks)
        assert result["status"] == "needs_clarification" and "question" not in result
        with pytest.raises(ValueError, match="one saved question"):
            coding.answer_example(world, result["request_id"], BASE, True)


@pytest.mark.parametrize("args", [
    ["--ticket", TICKET, "--repair", "--repair-examples", "input.json"],
    ["--clarify", "42", "--repair", "--detail", "new detail"],
])
def test_an_answer_value_needs_a_saved_question_and_examples(args, capsys):
    with pytest.raises(SystemExit):
        cli.main([*args, "--answer-json", "null"])
    assert "--answer-json needs" in capsys.readouterr().err


@pytest.mark.parametrize("fields", [
    {"function": "__init__.f"}, {"function": "shop.exec()"}, {"function": "shop.__class__"},
    {"function": "shop..good"}, {"function": "os.getcwd"}, {"examples": []},
    {"examples": [LABELS[0], LABELS[0]]}, {"examples": [{"args": [], "expected": 1.25}]},
    {"examples": [{"args": [2**64], "expected": None}]}, {"questions": [[1]] * 33},
    {"questions": [None]}, {"nearby": 1}, {"questions": [["x" * 4097]]}, {"python": "anything"},
    {"complete_pairs": 1}, {"complete_pairs": "true"},
])
def test_reject_bad_contract_before_execution(fields):
    with pytest.raises(ValueError):
        validate({**BASE, **fields}, SOURCE)


@pytest.mark.parametrize("arg", [[], ["--repair-test", "x.Y.z", "--repair"], ["--repair", "--instruction", "x"]])
def test_examples_are_an_explicit_repair_mode(arg):
    with pytest.raises(SystemExit):
        cli.main(["--ticket", TICKET, "--repair-examples", "missing.json", *arg])


@native
@guest
@pytest.mark.parametrize("args,body,ticket,rows,old,new,role", [
    ("lo, hi", "return list(range(lo, hi, -1))", "In steps(), make the range stop inclusive.",
     [([4, 2], [4, 3, 2]), ([2, 4], [])], "hi, -1", "hi - 1, -1", "range_stop"),
    ("xs, last", "return xs[:last]", "Include the cut.",
     [([[4, 7, 3], 1], [4, 7]), ([[], 0], [])], ":last", ":last + 1", "slice_stop"),
    ("xs, pos", "return xs[pos:]", "Skip the marker.",
     [([[1, 2, 3], 1], [3]), ([[], 0], [])], "pos:", "pos + 1:", "slice_start"),
    ("items", "pairs = []\nfor j in range(len(items)):\n    pairs.append([items[j-1], items[j]])\nreturn pairs",
     "Use adjacent elements.", [([[8, 3, 4]], [[8, 3], [3, 4]]), ([[]], [])],
     "range(len", "range(1, len", "previous_index"),
    ("items", "if not items:\n    return []\nreturn steps(items) + [items[0]]", "Walk the sequence.",
     [([[2, 3, 8]], [8, 3, 2]), ([[]], [])], "return steps(items)", "return steps(items[1:])", "consumed_first"),
    ("items", "if not items:\n    return []\nreturn [items[-1]] + steps(items)", "Walk the sequence.",
     [([[2, 3, 8]], [8, 3, 2]), ([[]], [])], "+ steps(items)", "+ steps(items[:-1])", "consumed_last"),
    ("xs", "return next(xs)", "Accept lists.",
     [([[3, 2]], 3), ([[9]], 9)], "next(xs)", "next(iter(xs))", "first_item"),
    ("xs", "it = iter(xs)\nentry = next(it)\nif entry is None:\n    return 'empty'\nreturn entry",
     "Handle empty input.", [([[]], "empty"), ([[0]], 0)], "next(it)", "next(it, None)", "checked_sentinel"),
    ("ys", "out = []\nfor i in ys:\n    out.append(i)\nreturn out", "Return a flat list.",
     [([[[8, 4], [7]]], [8, 4, 7]), ([[]], [])], "append", "extend", "local_list"),
    ("ys", "out = []\nfor i in ys:\n    out.extend(i)\nreturn out", "Collect readings.",
     [([[6, 7]], [6, 7]), ([[]], [])], "extend", "append", "local_list"),
])
def test_sequence_repairs_are_bound_to_the_right_role(args, body, ticket, rows, old, new, role):
    src = f"def steps({args}):\n    " + body.replace("\n", "\n    ") + "\n"
    files = {"cart.py": src}
    contract = {"function": "cart.steps", "examples": [dict(args=x, expected=y) for x, y in rows]}
    with example_checks(files, contract) as obs:
        result = coding.repair(ticket, files, checks=obs)
    assert result["status"] == "proposed", result.get("reason")
    assert result["public_checks"] == "improved_twice"
    assert result["revisions"][0]["updated"] == src.replace(old, new)
    graph = result["native_graph"]
    chosen, = [e["tgt"] for e in graph["edges"] if e["type"] == "implements_repair"]
    proof, = [e["tgt"] for e in graph["edges"] if e["type"] == "uses_sequence" and e["src"] == chosen]
    facts, = [n for n in graph["nodes"] if n["id"] == proof]
    assert facts["attrs"]["role"] == role
