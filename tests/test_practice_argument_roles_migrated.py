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


def declaration(name, value, *, revised=False, parameter="self"):
    addition = ", *, verbose=False" if revised else ""
    return f"def {name}({parameter}{addition}):\n    return {value}\n"


def test_an_answer_about_an_input_cannot_change_which_operation_the_lesson_matches(world, tmp_path):
    def sources(state):
        return {f"{label}.py": declaration("inspect", value, revised=state)
                for label, value in [("one", 1), ("two", 2)]}

    lesson = world.preview_working_files(sources(True), parents=sources(False), unit="auto")
    args = dict(lesson_ids=lesson["lesson_ids"])
    other = {"other.py": declaration("reserve", 3)}
    skipped = world.preview_working_files(other, **args)
    assert not skipped["patch"] and not skipped["questions"]
    assert lesson["unit"] == "function_definition/parameters"
    candidate = {"input.py": declaration("inspect", 4, parameter="item"), **other}
    prompt = world.preview_working_files(candidate, **args)
    question, = prompt["questions"]
    assert [p["path"] for p in question["covers"]] == ["input.py"]
    accepted = world.answer_working_files(candidate, prompt["request_id"], "carry")
    assert accepted["changed"] == ["input.py:1"] and "inspect(item, *, verbose=False)" in accepted["patch"]
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as restarted:
        new = {"x.py": declaration("inspect", 9, parameter="record"),
               "y.py": declaration("deliver", 5, parameter="record"), **other}
        result = restarted.preview_working_files(new, **args)
        assert result["changed"] == ["x.py:1"] and not result["questions"]
        assert "inspect(record, *, verbose=False)" in result["patch"]


def test_demonstrations_can_show_that_the_operand_changes_across_operations(world):
    def sources(revised):
        return {name + ".py": declaration(name, i, revised=revised) for i, name in enumerate(("empty", "ready"))}

    lesson = world.preview_working_files(sources(True), parents=sources(False), unit="auto")
    result = world.preview_working_files({"third.py": declaration("present", 3)}, lesson_ids=lesson["lesson_ids"])
    assert result["changed"] == [1] and "present(self, *, verbose=False)" in result["patch"]


@pytest.mark.parametrize("extra", ["b", "b, c", "okay=True, key=data"])
def test_extend_one_operand_without_making_the_operator_variable(world, extra):
    def sources(after):
        tail = ", " + extra if after else ""
        return {k + ".py": f"{k} = emit(a{tail})\n" for k in ("slow", "fast")}

    taught = world.preview_working_files(sources(True), parents=sources(False), unit="auto")
    inputs = {"a.py": "one = send(a)\n", "b.py": "two = emit(a)\n", "c.py": "three = emit(task)\n"}
    reply = world.preview_working_files(inputs, lesson_ids=taught["lesson_ids"])
    assert reply["changed"] == ["b.py:1"]
    prompt, = reply["questions"]
    assert [i["path"] for i in prompt["covers"]] == ["c.py"]
    result = world.answer_working_files(inputs, reply["request_id"], "carry")
    assert sorted(result["changed"]) == ["b.py:1", "c.py:1"] and f"emit(task, {extra})" in result["patch"]


@pytest.mark.parametrize("fault", [None, "mixture", "no_peer", "omitted", "no_cue", "indices", "tie", "depth", "path"])
def test_refine_a_board_reading_only_if_the_evidence_stays_intact(world, fault):
    def board(name, pattern):
        return [("location", name), ("route", "west"), ("lights", pattern)]

    old = [board(n, "A") for n in ("F", "G")]
    new = [board(n, "ABC") for n in ("F", "G")]
    spans = {"board/*": [(0, 3), (3, 6)]}
    view = learn.compare_ranges(world, old[0] + old[1], new[0] + new[1], original=spans, revised=spans,
                                structures=True)

    def read(variants):
        world.s.set_attr(view, "observations", [dict(unit="board/*", variants=variants)])
        world.s.tick()
        return world.s.node(view)["attrs"]["selection"]

    root = [dict(index=i, before=left, after=right, named=[0, 1, 2]) for i, (left, right) in enumerate(zip(old, new))]
    question = read([dict(unit="board", depth=0, pairs=root, opened=[])])
    assert question["status"] == "inspect_children"
    pairs = []
    for i, row in enumerate(old):
        before = row[:2] + [("lamp", "A")]
        after = before + [("lamp", "B"), ("lamp", "C")]
        if fault == "mixture":
            after[-1] = ("gate", "C")
        if fault == "no_peer":
            before[-1] = after[2] = ("signal", "A")
        if fault == "omitted":
            after.pop()
        names = [0, 2] if fault == "no_cue" else [0, 1, 2]
        pairs.append(dict(index=i + int(fault == "indices"), before=before, after=after,
                          named=names, result_named=names + list(range(3, len(after)))))
    path = ["lights"] * (3 if fault == "depth" else 1)
    cases = [dict(unit="board/" + "/".join(path), pairs=pairs, depth=len(path), opened=path)]
    if fault == "path":
        cases[0]["unit"] = "route/field"
    if fault == "tie":
        cases.append(dict(cases[0], unit="board/bulbs", opened=["bulbs"]))
    result = read(cases)
    assert result["status"] == "selected"
    assert result["unit"] == ("board" if fault else "board/lights")


@pytest.mark.parametrize("local", [True, False])
def test_cli_names_covered_sites_and_can_preview_without_changing_memory(world, tmp_path, capsys, local):
    import json
    from scripts import ocelot_code

    taught = lesson(world, "auto", parameter="origin, sample" if local else "origin")
    root = tmp_path / "files"
    root.mkdir()
    for p in ("blue", "green"):
        (root / f"{p}.py").write_text(example(p + "1", p, parameter="origin"))
    saved, pending = tmp_path / "agent", tmp_path / "review"
    world.save(saved)
    common = ["--root", str(root), "--file", "blue.py", "--file", "green.py", "--json"]
    args = common + ["--load-session", str(saved), "--save-session", str(pending), "--explain",
                     "--recall-edits", str(taught["lesson_ids"][0])]
    assert ocelot_code.main(args) == 2
    stdout, text = capsys.readouterr()
    prompt = json.loads(stdout)
    assert not prompt["patch"] and len(prompt["questions"]) == 1
    assert "blue.py:2:5 green.py:2:5" in text and "other files" in text
    assert ("fixed copies" in text) is (not local)
    initial = pending.read_bytes()
    args = common + ["--load-session", str(pending), "--answer-edit", str(prompt["request_id"]), "carry"]
    assert ocelot_code.main(args) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["changed"] == ["blue.py:2", "green.py:2"]
    assert pending.read_bytes() == initial
    assert ocelot_code.main(args) == 0
    assert json.loads(capsys.readouterr().out)["patch"] == reply["patch"]


@pytest.mark.parametrize("ext,line,extra", [
    ("js", "const result = run(path);\n", ", flags, mode"),
    ("js", "result = store.run(path);\n", ", flags"),
    ("js", "function run(path) { return result; }\n", ", mode = false"),
    ("sh", "result=$(run path)\n", " --verbose"),
])
def test_the_same_evidence_distinguishes_other_operations_in_two_more_grammars(world, tmp_path, ext, line, extra):
    def source(label, argument="path", operation="run", *, revised=False):
        return line.replace("result", label).replace("run", operation).replace("path", argument + (extra if revised else ""))

    def pairs(revised):
        return {n + "." + ext: source(n, revised=revised) for n in ("left", "right")}

    lesson = world.preview_working_files(pairs(True), parents=pairs(False), unit="auto")
    args = dict(lesson_ids=lesson["lesson_ids"])
    current = {"other." + ext: source("y", operation="read"), "use." + ext: source("x", "arg")}
    question = world.preview_working_files(current, **args)
    prompt, = question["questions"]
    assert not question["patch"] and [site["path"] for site in prompt["covers"]] == ["use." + ext]
    world.answer_working_files(current, question["request_id"], "carry")
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as restored:
        path = "new." + ext
        fresh = {path: source("again", "value"), "also." + ext: source("b", "value", "read")}
        reply = restored.preview_working_files(fresh, **args)
        assert not reply["questions"] and reply["changed"] == [path + ":1"]
        expected = {**fresh, path: source("again", "value", revised=True)}
        assert apply(fresh, reply) == {p: sha(s.encode()) for p, s in expected.items()}
