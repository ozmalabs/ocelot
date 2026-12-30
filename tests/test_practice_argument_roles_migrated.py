"""An inserted argument must not teach unrelated operations in one answer."""
from contextlib import closing

import pytest
from substrate_rs import NodeID

from domains import binding_transfer as learn
from domains.repository_checks import sha
from evaluation.repository_coding.working_files import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def example(lhs, target="sample", width="bound(n, quota - used)", *, revised=False,
            name="load", suffix="origin=origin", parameter="origin"):
    extra = ", " + suffix if revised else ""
    return (f"def inspect({parameter}):\n"
            f"    {lhs}, size = {name}({target}, {width}{extra})\n"
            f"    return {lhs}\n")


def lesson(world, unit, **options):
    def sources(revised):
        return {name + ".py": example(name, revised=revised, **options) for name in ("blue", "red")}

    return world.preview_working_files(sources(True), parents=sources(False), unit=unit)


def current_files():
    return {
        "unrelated.py": example("error", "status", "order", name="post"),
        "wrong.py": example("chart", "dataset", "bound(z, free)", name="plot"),
        "right.py": example("report", "file", "bound(maximum, free - in_use)"),
        "other.py": example("result", "line", "bound(maximum, free - in_use)", name="reader.load"),
    }


def test_approval_covers_only_the_demonstrated_operation(world):
    taught = lesson(world, "assignment/call/argument_list")
    current = current_files()
    proposal = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    question, = proposal["questions"]
    assert question["path"] == "right.py" and not proposal["patch"]
    assert [item["path"] for item in question["covers"]] == ["right.py"]
    result = world.answer_working_files(current, proposal["request_id"], "carry")
    expected = {**current, "right.py": example("report", "file", "bound(maximum, free - in_use)", revised=True)}
    assert result["changed"] == ["right.py:2"]
    assert apply(current, result) == {p: sha(s.encode()) for p, s in expected.items()}


def test_an_automatic_reading_can_ask_about_the_preserved_arguments(world, tmp_path):
    taught = lesson(world, "auto")
    assert taught["unit"] == "assignment/call/argument_list"
    assert taught["selection"]["refined"] == "assignment"
    lesson_id = NodeID(taught["lesson_ids"][0])
    assert world.s.neighbours(lesson_id, "binding_example")
    world.save(tmp_path / "learned")
    with closing(WorldAdapter.load(tmp_path / "learned")) as agent:
        current = current_files()
        proposal = agent.preview_working_files(current, lesson_ids=taught["lesson_ids"])
        question, = proposal["questions"]
        assert not proposal["patch"]
        assert question["path"] == "right.py"
        assert question["options"]["carry"].endswith("bound(maximum, free - in_use), origin=origin)")
        result = agent.answer_working_files(current, proposal["request_id"], "carry")
        assert result["changed"] == ["right.py:2"]
        retry = agent.preview_working_files({"fresh.py": example("out", "path", "clip(k)")},
                                            lesson_ids=taught["lesson_ids"])
        assert retry["changed"] == [2] and not retry["questions"]
        assert "load(path, clip(k), origin=origin)" in retry["patch"]


@pytest.mark.parametrize("unit", ["auto", "assignment/call/argument_list"])
@pytest.mark.parametrize("same", [True, False])
def test_value_of_new_keyword_has_to_be_in_the_same_scope(world, unit, same):
    taught = lesson(world, unit)
    args = () if same else ("file", "clip(x)")
    current = {"ok.py": example("ok", *args), "bad.py": example("bad", *args, parameter="folder")}
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    assert any(q["path"] == "bad.py" and q.get("exception") == "reserved" for q in result["questions"])
    if not same:
        q, = (q for q in result["questions"] if "options" in q)
        assert [p["path"] for p in q["covers"]] == ["ok.py"]
        result = world.answer_working_files(current, result["request_id"], "carry")
    assert result["changed"] == ["ok.py:2"]


def test_keyword_label_alone_is_not_a_new_local_read(world):
    taught = lesson(world, "auto", suffix="count=3", parameter="count")
    result = world.preview_working_files({"a.py": example("result", parameter="file")}, lesson_ids=taught["lesson_ids"])
    assert result["changed"] == [2] and "count=3)" in result["patch"]


def test_no_fixed_value_from_an_unavailable_local(world, tmp_path):
    taught = lesson(world, "auto", parameter="origin, sample")
    current = {"a.py": example("result", "file", parameter="origin, file")}
    proposal = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    question, = proposal["questions"]
    assert set(question["options"]) == {"carry", "keep"}
    world.save(tmp_path / "agent")
    with closing(WorldAdapter.load(tmp_path / "agent")) as restored:
        with pytest.raises(ValueError, match="no longer current"):
            restored.answer_working_files(current, proposal["request_id"], "fixed")
        answer = restored.answer_working_files(current, proposal["request_id"], "carry")
        assert "load(file," in answer["patch"] and "origin=origin" in answer["patch"]


def test_a_fixed_answer_keeps_both_scope_obligations(world, tmp_path):
    taught = lesson(world, "auto", parameter="origin, sample")
    current = {"a.py": example("result", "file", parameter="origin, sample, file")}
    proposal = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    answer = world.answer_working_files(current, proposal["request_id"], "fixed")
    assert "load(sample," in answer["patch"]
    world.save(tmp_path / "agent")
    with closing(WorldAdapter.load(tmp_path / "agent")) as restored:
        files = {p + ".py": example("out", "second", parameter=params)
                 for p, params in [("both", "origin, sample"), ("old", "sample"), ("new", "origin")]}
        reply = restored.preview_working_files(files, lesson_ids=taught["lesson_ids"])
        assert reply["changed"] == ["both.py:2"]
        assert sorted(q["path"] for q in reply["questions"] if q.get("exception") == "reserved") == [
            "new.py", "old.py"]


def test_a_question_covers_every_use_of_its_fixed_value(world):
    taught = lesson(world, "auto", target="sample.path", parameter="origin, sample")
    files = {"a.py": example("first", "x.path", "clip(n)", parameter="origin, x, sample"),
             "b.py": example("second", "y.path", parameter="origin, y")}
    result = world.preview_working_files(files, lesson_ids=taught["lesson_ids"])
    q, = result["questions"]
    assert [item["path"] for item in q["covers"]] == ["a.py", "b.py"]
    assert "fixed" not in q["options"]
    assert world.answer_working_files(files, result["request_id"], "carry")["changed"] == ["a.py:2", "b.py:2"]


def test_earlier_reading_survives_exhausting_the_optional_budget(world, monkeypatch):
    from domains import code_practice

    original = code_practice._chains
    calls = []

    def many(*nodes, max_depth):
        calls.append(max_depth)
        if max_depth == 2:
            return [()] * (2048 // len(nodes))
        return original(*nodes, max_depth=max_depth)

    monkeypatch.setattr(code_practice, "_chains", many)
    taught = lesson(world, "auto")
    assert 2 in calls and taught["unit"] == "assignment"
    assert not world.preview_working_files(current_files(), lesson_ids=taught["lesson_ids"])["changed"]
    current = {"thin.py": example("out", parameter="other")}
    proposal = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    assert not proposal["patch"] and proposal["questions"][0]["exception"] == "reserved"


def test_no_reader_in_the_adapter_if_the_graph_rule_is_missing(world):
    learn.practice(world)
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_refine_projection"))
    with pytest.raises(ValueError, match="did not finish comparing"):
        lesson(world, "auto")


@pytest.mark.parametrize("names", [((1, ("name",)),), ((0, ("",)),), ((0, ("x",)), (0, ("y",))),
                                   ((True, ("x",)),), ((0, "word"),)])
def test_reject_malformed_readings(world, names):
    record = [("lamp", "red")]
    with pytest.raises(ValueError):
        learn.observe(world, learn.practice(world), record, record, field_names=names)


def test_a_signal_extension_leaves_another_channel_alone(world):
    def signal(label, channel="port", first="amber", second="blue"):
        return [("station", label), ("channel", channel), ("light", first), ("light", second)]

    practice = learn.practice(world, unit="signal")
    for label in ("jetty", "tower"):
        row = signal(label)
        learn.observe(world, practice, row, row + [("light", "white")])
    readings = [signal("pier", "starboard"), signal("quay", first="red"), signal("headland")]
    request = learn.request(world, practice, readings)
    answer = world.s.node(request)["attrs"]
    assert answer["predictions"] == [{"index": 2, "output": readings[2] + [("light", "white")]}]
    assert answer["question"]["covers"] == [1]
    pattern, = world.s.neighbours(practice, "has_binding_pattern")
    assert world.s.node(pattern)["attrs"]["relation"]["extension"]["roles"] == {"light"}
