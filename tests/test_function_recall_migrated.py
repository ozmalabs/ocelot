"""Confirmed functions transfer without fresh examples, search or promotion."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import function_practice
from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def example(labels, ends, limit, kept):
    return dict(inputs=dict(labels=list(labels), ends=ends, limit=limit), output=list(kept))


SPEC = dict(name="select", parameters=["labels", "ends", "limit"],
            collection=dict(fields=[["item", "text"], ["end", "integer"]], zipped=True, tuple=True),
            examples=[example("xyz", [1, 5, 8], 4, "x"), example("pqr", [12, -1, 2], 3, "qr")])
EQUAL = example("aabc", [3, 4, 1, 3], 3, "abc")
OTHER = example("rs", [2, 1], 1, "s")
INPUT = "select(view.names, ends, maximum)"
OUTPUT = "tuple(item for item, end in zip(view.names, ends) if end <= maximum)"
FILE = f"def draw(view, ends, maximum):\n    return view.format({INPUT})  # keep\n"
TARGET = dict(path="panel.py", working=FILE, target_site=2)


def confirmed(agent):
    question = agent.learn_function(**SPEC, probes=[EQUAL["inputs"]])
    key, = question["lesson_ids"]
    assert question["question"]["inputs"] == EQUAL["inputs"]
    draft = agent.answer_function(question["request_id"], EQUAL["output"])
    assert draft["status"] == "draft"
    done = agent.challenge_function(key, [OTHER])
    assert done["status"] == "confirmed" and done["search"]["tested"] == 14
    return key, NodeID(done["request_id"])


def test_saved_expression_applies_at_new_sites_without_search_or_promotion(world, tmp_path):
    key, current = confirmed(world)
    world.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as again:
        for rule in ("function_search", "function_project"):
            assert again.inner.remove_rule(again.inner.rule_names().index(rule))
        evidence = again.s.node(current)["attrs"]
        for opts, wanted in [(TARGET, FILE.replace(INPUT, OUTPUT)),
                             (dict(TARGET, working="def f(xs, ys, n):\n    return select(xs, ys, n)\n"),
                              "def f(xs, ys, n):\n    return tuple(item for item, end in zip(xs, ys) if end <= n)\n")]:
            reply = again.recall_function(key, **opts)
            assert reply["status"] == "recalled" and reply["file_status"] == "preview"
            assert reply["search"]["tested"] == 0 and not reply["reusable"]
            assert reply["verification"] == evidence["validation"] == reply["validation"]
            assert reply["source"] == evidence["source"] and reply["previous_request"] == current.value
            path = tmp_path / opts["path"]
            path.write_text(opts["working"])
            subprocess.run(["git", "apply", "--no-index", "-"], input=reply["patch"].encode(),
                           cwd=tmp_path, check=True, timeout=10)
            assert path.read_text() == wanted
            assert checked_values(again, reply["request_id"], [
                ((["a", "a", "x", "b"], [0, -1, 1], 0), ("a", "a")), (([], [0], 9), ())])
            assert again.s.node(NodeID(key))["attrs"]["current"] == current
            assert again.s.node(current)["attrs"] == evidence
            trial = again.s.node(NodeID(reply["request_id"]))["attrs"]
            assert trial["new"] == [] and trial["previous"] == current
        assert again.s.tick(8) == 0
        again.save(tmp_path / "repeated")
    with closing(WorldAdapter.load(tmp_path / "repeated")) as reloaded:
        assert reloaded.s.node(NodeID(key))["attrs"]["current"] == current
        assert reloaded.recall_function(key)["status"] == "recalled"


def test_recall_cannot_answer_a_question_confirm_a_draft_or_overrule_a_counterexample(world):
    pending = world.learn_function(**SPEC, probes=[EQUAL["inputs"]])
    key, = pending["lesson_ids"]
    reply = world.recall_function(key, **TARGET)
    assert reply["status"] == "need_confirmation" and not reply["source"] and not reply["patch"]
    assert world.answer_function(pending["request_id"], EQUAL["output"])["status"] == "draft"
    draft = world.recall_function(key, **TARGET)
    assert draft["status"] == "need_confirmation" and not draft["patch"]
    # The open question survived and a distinct observation is still required.
    assert world.challenge_function(key, [EQUAL])["status"] == "need_new_input"
    assert world.challenge_function(key, [OTHER])["status"] == "confirmed"
    assert world.recall_function(key, **TARGET)["patch"]
    assert world.challenge_function(key, [dict(EQUAL, output=[])])["status"] == "contradictory_examples"
    revoked = world.recall_function(key, **TARGET)
    assert revoked["status"] == "contradictory_examples" and not revoked["patch"] and not revoked["source"]


@pytest.mark.parametrize("changed", ["examples", "search", "expanded", "source", "validation", "verification",
                                     "question", "projection", "collection", "read_root", "withdrawn"])
def test_damaged_prior_never_licenses_an_edit(world, changed):
    key, trial = confirmed(world)
    if changed == "withdrawn":
        assert world.s.remove_edge(NodeID(key), "function_trial", trial)
    else:
        world.s.set_attr(trial, changed, {} if changed == "question" else None)
    reply = world.recall_function(key, **TARGET)
    assert reply["status"] == "stale_trial" and not reply["patch"] and not reply["source"]


@pytest.mark.parametrize("rule", ["function_collect", "function_recall", "function_write", "function_release"])
def test_recall_requires_the_graph_at_every_stage(world, rule):
    key, _ = confirmed(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(function_practice.PracticeError):
        world.recall_function(key, **TARGET)


def test_recheck_confirmation_after_readback(world, monkeypatch):
    key, current = confirmed(world)
    original = function_practice._readback

    def change_during_read(*args, **opts):
        data = original(*args, **opts)
        world.s.set_attr(current, "examples", [])
        return data

    monkeypatch.setattr(function_practice, "_readback", change_during_read)
    pending = world.recall_function(key, **TARGET)
    assert pending["status"] == "stale_trial" and not pending["patch"] and not pending["source"]
    assert world.s.node(NodeID(key))["attrs"]["current"] == current


def test_reparse_the_actual_operands_and_check_lexical_bindings_again(world, monkeypatch):
    from domains import function_site

    key, _ = confirmed(world)
    with pytest.raises(function_practice.PracticeError, match="local inputs"):
        world.recall_function(key, **dict(TARGET, working=FILE.replace("ends, maximum)", "ends, missing)", 1)))
    original = function_site._abstract

    def different(*args):
        return original(*args).replace(" <= ", " < ")

    monkeypatch.setattr(function_site, "_abstract", different)
    broken = world.recall_function(key, **TARGET)
    assert broken["file_status"] == "render_mismatch" and not broken["patch"]
    failed = world.s.node(NodeID(broken["request_id"]))["attrs"]
    assert failed["expanded"] and failed["inline_term"] != failed["expanded"]


def numbers(fn, values):
    return [dict(inputs={"x": x}, output=fn(x)) for x in values]


def test_retiring_a_helper_disables_the_dependent_program(world):
    def confirm(name, fn):
        draft = world.learn_function(name, ["x"], numbers(fn, [-4, -2, 0, 1, 3, 7]))
        key, = draft["lesson_ids"]
        assert world.challenge_function(key, numbers(fn, [-5, 6]))["status"] == "confirmed"
        return key

    first = confirm("cost", lambda x: x * x + 1)
    second = confirm("total", lambda x: (x * x + 1) ** 2)
    target = dict(path="bill.py", working="def total(x):\n    return x\n")
    assert world.inner.remove_rule(world.inner.rule_names().index("function_search"))
    preview = world.recall_function(second, **target)
    assert preview["status"] == "recalled" and preview["search"]["tested"] == 0
    assert preview["called"] == ["cost"] and preview["patch"] and "cost" not in preview["patch"]
    assert checked_values(world, preview["request_id"], [(9, 82 * 82)])
    source = "def cost(x):\n    return 1 + x * x\n"
    unchanged = world.recall_function(first, path="helper.py", working=source)
    assert unchanged["file_status"] == "unchanged" and not unchanged["patch"]
    prior = world.s.node(NodeID(first))["attrs"]["current"]
    assert world.s.remove_edge(NodeID(first), "function_trial", prior)
    denied = world.recall_function(second, **target)
    assert denied["status"] == "need_confirmation" and not denied["patch"]


def test_plain_predicate_applies_to_another_guard_but_measurements_are_local(world):
    def cases(*values):
        return [dict(inputs=dict(end=x, cap=y), output=x <= y) for x, y in values]

    a = world.learn_function("fits", ["end", "cap"], cases((3, 2), (1, 2), (3, 3)), predicate=True)
    key, = a["lesson_ids"]
    assert world.challenge_function(key, cases((-3, 1)))["status"] == "confirmed"
    source = "def gate(end, cap):\n    if end < cap:\n        return True\n"
    guard = world.recall_function(key, path="tier.py", working=source, target_site=2)
    assert guard["status"] == "recalled" and "+    if end <= cap:" in guard["patch"]
    with pytest.raises(function_practice.PracticeError, match="available"):
        world.recall_function(key, path="tier.py", working=source.replace("end, cap", "val, cap")
                              .replace("end < cap", "2 < cap"), target_site=2)
    measured = world.learn_function("small", ["x"], numbers(lambda x: x <= 1, [-1, 1, 2, 3]),
                                    predicate=True, threshold=True)
    k, = measured["lesson_ids"]
    assert world.challenge_function(k, numbers(lambda x: x <= 1, [4]))["status"] == "confirmed"
    result = world.recall_function(k, path="meters.py", working="if load_size() < 8: skip()\n", target_site=1)
    assert result["status"] == "need_fresh_observations" and not result["patch"] and not result["source"]


def test_cli_use_after_restart_preserves_the_file_and_the_lesson(world, tmp_path):
    key, _ = confirmed(world)
    current = tmp_path / "session"
    world.save(current)
    root = tmp_path / "code"
    root.mkdir()
    source = root / TARGET["path"]
    source.write_text(FILE)
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(root), "--file", source.name,
            "--target-site", "2", "--recall-function", str(key), "--json"]

    def run(*options):
        return subprocess.run([*args, *map(str, options)], capture_output=True, timeout=25,
                              cwd=Path(__file__).resolve().parents[1])

    assert run().returncode == 2
    assert run("--load-session", current, "--lesson", key).returncode == 2
    assert run("--load-session", current, "--apply").returncode == 2
    for _ in range(2):
        result = run("--load-session", current)
        assert result.returncode == 0, result.stderr
        reply = json.loads(result.stdout)
        assert reply["status"] == "recalled" and reply["search"]["tested"] == 0
        assert OUTPUT in reply["patch"] and source.read_text() == FILE
    with pytest.raises(ValueError, match="world-local"):
        world.recall_function(True)
    with closing(WorldAdapter(seeds=())) as other, pytest.raises(ValueError, match="unknown"):
        other.recall_function(key)


def test_a_use_owns_its_site_and_references_the_checked_body_without_becoming_evidence(world, tmp_path):
    key, current = confirmed(world)
    source = world.s.node(current)["attrs"]
    nodes, edges = world.s.node_count(), world.s.edge_count()
    out = world.recall_function(key, **TARGET)
    assert out["status"] == "recalled"
    assert world.s.node_count() == nodes + 1 and world.s.edge_count() == edges + 1
    usage = NodeID(out["request_id"])
    trial = world.s.node(usage)["attrs"]
    assert trial["previous"] == current and trial["read_root"] == source["read_root"]
    for name in ("examples", "probes", "projection", "location_proof", "definition", "draft",
                 "read_source", "expanded", "inline", "inline_term", "rendered"):
        assert trial.get(name) is None
    assert trial["site"] == out["site"] and trial["replacement"] == OUTPUT
    assert trial["source"] == source["source"] and not trial["seal"] and not trial["collection_stamp"]
    world.save(tmp_path / "used")
    with closing(WorldAdapter.load(tmp_path / "used")) as again:
        assert again.s.node(usage)["attrs"] == trial
        again.s.set_attr(NodeID(key), "current", usage)
        assert again.recall_function(key, **TARGET)["status"] == "stale_trial"
        assert again.challenge_function(key, [example("q", [8], 10, "q")])["status"] == "stale_trial"


def test_a_different_fresh_formal_reading_cannot_borrow_the_old_program(world, monkeypatch):
    key, current = confirmed(world)
    original = function_practice._readback

    def drift(*args, **opts):
        info = original(*args, **opts)
        assert "read_root" not in info
        info["expanded"] = info["expanded"].replace('"Lte"', '"Lt"')
        return info

    monkeypatch.setattr(function_practice, "_readback", drift)
    answer = world.recall_function(key, **TARGET)
    assert answer["status"] == "stale_trial" and not answer["patch"] and not answer["source"]
    assert world.s.node(NodeID(answer["request_id"]))["attrs"]["read_root"] is None
    assert world.s.node(NodeID(key))["attrs"]["current"] == current
