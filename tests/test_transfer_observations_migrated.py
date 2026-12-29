"""Ordered readings can focus an instruction, but cannot authorise an unsupported edit."""
from contextlib import closing
import hashlib
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from domains import binding_transfer as learn
from scripts.gen_binding_transfer_seed import build_seed
from scripts.practice_observations import locate
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def row(label, parcel):
    return [("route", label), ("cargo", parcel)]


def teach(world):
    lesson = learn.practice(world, unit="shipment", instructed=True)
    for old, new, parcel in [("cold", "freeze", "peas"), ("hot", "oven", "oats")]:
        learn.observe(world, lesson, row(old, parcel), row(new, parcel), instruction=f"miv {old} dar {new}")
    return lesson


def run(name, labels, order=None):
    indexes = range(len(labels)) if order is None else order
    return dict(name=name, steps=[dict(site=i) if label == "?" else dict(site=i, expected=0, actual=int(label))
                                  for i, label in zip(indexes, labels, strict=True)])


def submit(agent, lesson, runs, **options):
    rows = [row("dry", parcel) for parcel in ("rice", "flour", "salt", "nuts")]
    return learn.request(agent, lesson, rows, instruction="miv dry dar store", runs=runs, **options)


def test_bisect_unknown_readings_in_execution_order_even_after_a_restart(world, tmp_path):
    lesson = teach(world)
    path = [2, 0, 3, 1]
    first = submit(world, lesson, [run("a", "???1", path)])
    ask = world.s.node(first)["attrs"]
    assert not ask["predictions"] and ask["outcome"] == "needs_clarification"
    assert ask["finding"] == dict(status="need_reading", sites=path, failed=["a"],
                                  question=dict(run="a", step=2, index=0))
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as agent:
        for label, pos in [("?0?1", 3), ("?1?1", 2)]:
            second = submit(agent, lesson, [run("a", label, path)])
            assert agent.s.node(second)["attrs"]["finding"]["question"]["index"] == pos
        third = submit(agent, lesson, [run("a", "?011", path)])
        assert agent.s.node(third)["attrs"]["predictions"] == [dict(index=3, output=row("store", "nuts"))]
        assert agent.s.node(first)["attrs"] == ask
        assert not agent.s.node(third)["attrs"]["basis"]
        # This observation supplies no general authority over later jobs.
        plain = submit(agent, lesson, None)
        assert not agent.s.node(plain)["attrs"]["predictions"]


def test_observation_intervals_match_all_possible_single_losses(world):
    # Compare against every possible first bad stage plus a no-loss case.
    # There is no dependency on the rule's interval implementation here.
    request = submit(world, teach(world), [run("a", "1")], steps=0)
    term = locate()
    for size in range(1, 7):
        for prefix in product("?01", repeat=size - 1):
            for end in "01":
                labels = "".join(prefix) + end
                possible = [i for i in range(size + 1)
                            if all(c == "?" or int(c) == (j >= i) for j, c in enumerate(labels))]
                world.s.set_attr(request, "runs", learn._runs([run("a", labels)], size, None))
                result = world.inner.evaluate(term, {"request": request})
                if not possible:
                    assert result["status"] == "recovered"
                elif possible == [size]:
                    assert result["status"] == "all_pass"
                else:
                    assert result["sites"] == possible
                    if len(possible) == 1:
                        assert result["status"] == "located"
                    else:
                        assert result["status"] == "need_reading"
                        i = result["question"]["index"]
                        assert labels[i] == "?"
                        assert abs(sum(p <= i for p in possible) - sum(p > i for p in possible)) <= 1


@pytest.mark.parametrize("runs,status", [
    ([run("a", "00")], "all_pass"),
    ([run("a", "1"), run("b", "01")], "incompatible_runs"),
    ([run("a", "10")], "recovered"),
    ([run("a", "1?1", [0, 1, 0])], "repeated_site"),
    ([run("a", "01"), run("b", "?0", [1, 2])], "protected_site"),
    ([run("a", "?1"), run("b", "0")], "need_reading"),
    ([run("a", "??1", [3, 2, 1]), run("b", "??1", [0, 1, 2])], "need_reading"),
    ([run("a", "?1"), run("b", "?1", [1, 2])], "located"),
])
def test_ordered_runs_narrow_the_loss_before_interpreting_supported_edits(world, runs, status):
    node = submit(world, teach(world), runs)
    data = world.s.node(node)["attrs"]
    assert data["finding"]["status"] == status
    if status == "located":
        assert data["predictions"] == [dict(index=1, output=row("store", "flour"))]
    else:
        assert not data["predictions"]
        assert data["outcome"] == ("no_change" if status == "all_pass" else "needs_clarification")


def test_must_not_blame_the_only_editable_site_when_other_stages_are_unknown(world):
    items = [row("other", "feed"), row("dry", "salt")]
    options = dict(instruction="miv dry dar store")
    lesson = teach(world)
    for labels in ["?1", "11"]:
        r = learn.request(world, lesson, items, **options, runs=[run("a", labels)])
        data = world.s.node(r)["attrs"]
        assert not data["predictions"] and data["outcome"] == "needs_clarification"
    assert world.s.node(r)["attrs"]["finding"]["sites"] == [0]
    matched = learn.request(world, lesson, items, **options, runs=[run("a", "01")])
    assert world.s.node(matched)["attrs"]["predictions"] == [dict(index=1, output=row("store", "salt"))]


@pytest.mark.parametrize("actual,expected", [(True, 1), (None, "null"), (False, "false"), (4, "4"), ("名", "台")])
def test_readings_keep_json_value_types(world, actual, expected):
    r = submit(world, teach(world), [dict(name="a", steps=[dict(site=1, actual=actual, expected=expected)])])
    assert world.s.node(r)["attrs"]["finding"]["status"] == "located"


@pytest.mark.parametrize("damage", ["rule", "runs", "missing", "site", "finding", "evidence", "lesson", "none"])
def test_reading_cannot_be_released_against_a_different_query(world, damage):
    lesson = teach(world)
    disabled = "binding_locate_loss" if damage == "rule" else "binding_predict"
    assert world.inner.remove_rule(world.inner.rule_names().index(disabled))
    request = submit(world, lesson, [run("a", "01")])
    data = world.s.node(request)["attrs"]
    assert data["status"] == "pending" and not data.get("predictions")
    if damage == "rule":
        assert not data.get("finding")
        return
    assert data["finding"]["sites"] == [1]
    if damage == "runs":
        world.s.set_attr(request, "runs", learn._runs([run("a", "11")], 4, None))
    if damage == "missing":
        world.s.set_attr(request, "runs", None)
    if damage == "site":
        world.s.set_attr(request, "cases", data["cases"][::-1])
    if damage == "finding":
        world.s.set_attr(request, "finding", dict(data["finding"], sites=[2]))
    if damage == "evidence":
        world.s.set_attr(request, "basis", None)
    if damage == "lesson":
        assert learn.withdraw(world, lesson, next(iter(world.s.neighbours(lesson, "binding_example"))))
    world.inner.add_rule(next(r for r in build_seed()["rules"] if r["name"] == disabled))
    world.s.tick(16)
    assert bool(world.s.node(request)["attrs"].get("predictions")) == (damage == "none")


def test_malformed_runs_are_rejected_before_submission(world):
    lesson = teach(world)
    valid = run("a", "1")
    bad = [[], {}, [None], [valid, valid], [valid] * 33, [run("a", "")], [run("a", "?")],
           [run("a", "0" * 65)], [run("", "1")], [run("a\nb", "1")], [run("a", "1", [4])],
           [run("a", "1", [-1])], [run("a", "1", [True])]]
    for values in [dict(unknown=3), dict(actual="missing"), dict(actual=[], expected=[]),
                   dict(actual=0, expected=1.0), dict(actual=0, expected=2**64),
                   dict(actual=0, expected="v" * 257)]:
        bad.append([dict(name="x", steps=[dict(site=0, **values)])])
    for runs in bad:
        with pytest.raises(ValueError):
            submit(world, lesson, runs)
    with pytest.raises(ValueError):
        submit(world, lesson, [valid], document={"targets": [1]})
    assert not world.s.nodes("BindingRequest")


def teach_calls(agent):
    lesson = None
    for start, end, arg, name, flag in [("init(", ");", "s", "fetch", "limit"),
                                        ("const fn = ", ";", "input", "post", "tag")]:
        old = f"{start}{arg} => {name}({arg}){end}\n"
        new = f"{start}({arg}, {flag}) => {name}({arg}, {flag}){end}\n"
        result = agent.preview_working_edits("train.js", new, parent=old, lesson_id=lesson,
                                             instruction=f"carry {flag} into {name}",
                                             unit="arrow_function/*" if lesson is None else None)
        lesson, = result["lesson_ids"]
    assert result["pattern"] == "supported"
    return lesson


STAGES = ("const east = count => notify(count);\n"
          "const west = body => notify(body);\n"
          "const join = ticket => notify(ticket);\n")
INSTRUCTION = "carry alert into notify"


def sources_for(sources, *runs):
    return dict(sources={p: hashlib.sha256(s.encode()).hexdigest() for p, s in sources.items()}, runs=list(runs))


def test_multifile_readings_use_exact_positions_and_protect_other_sites(world):
    teach_calls(world)
    files = {"a.js": STAGES, "b.js": STAGES}
    opts = dict(instruction=INSTRUCTION)

    def read(*runs):
        return world.preview_working_files(files, observations=sources_for(files, *runs), **opts)

    first = run("a", "?1", ["a.js:1", "b.js:1:14"])
    second = run("b", "?1", ["b.js:2", "b.js:1"])
    answer = read(first, second)
    assert answer["changed"] == ["b.js:1"]
    assert answer["files"][0]["after"] == answer["files"][0]["before"]
    assert "a.js" not in answer["patch"] and "+const east = (count, alert) => notify(count, alert);" in answer["patch"]
    protected = read(first, second, run("ok", "0", ["b.js:1"]))
    assert not protected["patch"] and protected["finding"]["status"] == "protected_site"
    correct = read(run("ok", "00", ["a.js:2", "a.js:3"]))
    assert not correct["patch"] and correct["status"] == "no_change"
    with pytest.raises(ValueError):
        read(run("missing", "1", ["a.js:2:22"]))
    with pytest.raises(ValueError):
        read(run("missing_path", "1", ["1:14"]))


def test_observations_cannot_bypass_missing_evidence_or_existing_protections(world):
    lesson = teach_calls(world)
    subject = {"app.js": STAGES}
    observed = sources_for(subject, run("a", "1", ["1"]))
    inputs = dict(instruction=INSTRUCTION, observations=observed, lesson_id=lesson)
    with pytest.raises(ValueError, match="every working file"):
        world.preview_working_files({"app.js": STAGES + "\n"}, **inputs)
    with pytest.raises(ValueError, match="every working file"):
        world.preview_working_files(subject | {"more.js": STAGES}, **inputs)
    for extra in [dict(parents=subject), dict(target_sites=["2"]), dict(instruction=None)]:
        with pytest.raises(ValueError):
            world.preview_working_files(subject, **(inputs | extra))
    for invalid in [{}, {"sources": {}, "runs": None}, {**observed, "override": True}]:
        with pytest.raises(ValueError):
            world.preview_working_files(subject, **(inputs | dict(observations=invalid)))
    protected = world.preview_working_files(subject, **inputs, keep_lines=[1])
    assert not protected["patch"] and protected["finding"]["status"] == "located"
    assert not world.preview_working_files(subject, **inputs)["patch"]


def test_observation_cannot_authorise_a_declaration_or_an_unsupported_site(world):
    teach_calls(world)
    for src in ["const east = a => other(a);\n", "const east = a => notify(a, alert);\n"]:
        reply = world.preview_working_edits(
            "app.js", src, instruction=INSTRUCTION,
            observations=sources_for({"app.js": src}, run("miss", "1", ["1"])))
        assert not reply["patch"] and reply["finding"]["status"] == "located"

    from evaluation.repository_coding.declaration_review import teach as teach_rename

    teach_rename(world)
    src = "class Box:\n    def test_open(self):\n        return 1\n"
    observation = sources_for({"box.py": src}, run("name", "1", ["2:9"]))
    result = world.preview_working_edits("box.py", src, instruction="rename test_open as test_lid",
                                         observations=observation)
    assert result["finding"]["status"] == "located" and not result["patch"]


def test_cli_asks_for_a_reading_instead_of_a_target_then_restores_and_tests_the_proposal(world, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("needs Node to check the transfer")
    driver = """
function notify(packet, alert = packet.note) { return alert }
let alert = true;
let readings = [];
for (let step of [join, east, west]) {
  alert = step({note: step === east ? false : alert}, alert);
  readings.push(alert);
}
console.log(JSON.stringify([readings, join({note:false}, true), west({note:false}, true)]))
"""
    teach_calls(world)
    session = tmp_path / "start"
    world.save(session)
    root = tmp_path / "repo"
    root.mkdir()
    src = root / "app.js"
    src.write_text(STAGES)

    def measure():
        result = subprocess.run([node, "-"], input=src.read_text() + driver, text=True, capture_output=True,
                                cwd=tmp_path, timeout=10, check=True)
        return json.loads(result.stdout)

    before = measure()
    assert before == [[True, False, False], False, False]
    record = tmp_path / "runs.json"
    steps = [dict(site=s) for s in ("3", "1", "2")]
    for i in [2, 1, 0]:
        steps[i].update(expected=True, actual=before[0][i])
        record.write_text(json.dumps(sources_for({"app.js": STAGES}, dict(name="queue", steps=steps))))
        saved = tmp_path / f"after-{i}"
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(root), "--file", "app.js",
                   "--ask-edit", INSTRUCTION, "--observations", str(record), "--load-session", str(session),
                   "--save-session", str(saved), "--json", "--explain"]
        response = subprocess.run(command, capture_output=True, text=True, timeout=30,
                                  cwd=Path(__file__).resolve().parents[1])
        assert response.returncode == (2 if i else 0), response.stderr
        data = json.loads(response.stdout)
        if i:
            assert not data["patch"] and data["questions"][0]["step"] == i
            assert "Supply expected and actual" in response.stderr
        assert src.read_text() == STAGES
        session = saved
    assert data["changed"] == [1] and data["finding"]["status"] == "located"
    for opts, expected in [([], [[True] * 3, False, False]), (["-R"], before)]:
        subprocess.run(["git", "apply", "--no-index", *opts, "-"], input=data["patch"].encode(), cwd=root,
                       check=True, timeout=10)
        assert measure() == expected
    assert src.read_text() == STAGES


@pytest.mark.parametrize("path,unit,before,after,target,revised", [
    ("a.js", "arrow_function/*", "x => f(x)", "(x, key) => f(x, key)",
     "item => read(item)", "(item, value) => read(item, value)"),
    ("a.py", "lambda/*", "lambda x: f(x)", "lambda x, key: f(x, key)",
     "lambda item: read(item)", "lambda item, value: read(item, value)"),
])
def test_auto_keeps_both_uses_of_a_new_word_visible(world, path, unit, before, after, target, revised):
    first = world.preview_working_edits(path, f"wrap({after})\n", parent=f"wrap({before})\n", unit="auto",
                                         instruction="send key to f")
    assert first["unit"] == unit
    lesson, = first["lesson_ids"]
    example = after.replace("key", "rows").replace("f(", "g(").replace("x", "other")
    old = before.replace("f(", "g(").replace("x", "other")
    shown = world.preview_working_edits(path, f"each({example})\n", parent=f"each({old})\n", lesson_id=lesson,
                                         instruction="send rows to g")
    assert shown["pattern"] == "supported"
    working = f"first({target})\nsecond({target})\n"
    report = sources_for({path: working}, run("result", "01", ["2", "1"]))
    reply = world.preview_working_edits(path, working, instruction="send value to read", observations=report)
    assert reply["changed"] == [1] and f"+first({revised})" in reply["patch"]
    assert not world.preview_working_edits(path, working, instruction="send value to read")["patch"]
