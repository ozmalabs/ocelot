"""A working edit is evidence. Only the graph proposes further changes."""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from domains import code_practice
from scripts import ocelot_code
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def apply(tmp_path, reply, parent):
    """Independent Git application to the working version, including final newline handling."""
    file = tmp_path / reply["path"]
    file.write_bytes(parent.encode())
    assert hashlib.sha256(file.read_bytes()).hexdigest() == reply["before"]
    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"],
                   cwd=tmp_path, input=reply["patch"].encode(), check=True)
    assert hashlib.sha256(file.read_bytes()).hexdigest() == reply["after"]
    return file.read_bytes().decode()


def test_transfer_moves_and_duplicates_values_in_working_code(world, tmp_path, without_repository_editor):
    parent = """def collect(a, b, c):
    queue(a, b)
    queue(b, c)
    queue(c, a)
"""
    working = parent.replace("queue(a, b)", "emit(b, a, b)").replace("queue(b, c)", "emit(c, b, c)")
    response = code_practice.preview(world, "work.py", working, parent=parent)
    assert response["status"] == "preview"
    assert response["given"] == [2, 3] and response["changed"] == [4]
    new = apply(tmp_path, response, working)
    assert new == working.replace("queue(c, a)", "emit(a, c, a)")
    # This fixture is authored here. No repository source runs.
    calls = []
    env = {"emit": lambda *args: calls.append(args)}
    exec(new, env)
    for a, b, c in [(8, 0, -2), (None, "x", "y"), ("same", "same", "same")]:
        calls.clear()
        env["collect"](a, b, c)
        assert calls == [(b, a, b), (c, b, c), (a, c, a)]


@pytest.mark.parametrize("suffix,end", [(".py", ""), (".js", ";"), (".mjs", ";"), (".cjs", ";")])
@pytest.mark.parametrize("eol", ["\n", "\r\n"])
def test_lossless_rows_and_contrast(world, tmp_path, suffix, end, eol):
    statements = ["send(a, a)", "send(b, b)", "send(left, right)", 's = "send(x, x)"',
                  "", "send(π, π)"]
    parent = eol.join(x + end if x else "" for x in statements)
    working = parent.replace("send(a, a)", "use(a)").replace("send(b, b)", "use(b)")
    result = code_practice.preview(world, "work" + suffix, working, parent=parent)
    assert result["questions"] == [{"line": 3, "alternatives": [["left", "right"]]}]
    assert result["changed"] == [6]
    assert apply(tmp_path, result, working) == working.replace("send(π, π)", "use(π)")


def test_repeated_site_changes_do_not_justify_varying_an_argument(world):
    parent = "f(x)\nf(x)\nf(y)\nf(z)\n"
    for given, why in [
        ("g(x)\nf(x)", "need_distinct_examples"),
        ("g(x)\ng(x)", "supported"),  # exact recall only, never g(y) or g(z)
        ("g(x)\nh(x)", "contradictory_examples"),
    ]:
        result = code_practice.preview(world, "input.py", given + "\nf(y)\nf(z)\n", parent=parent)
        assert result["pattern"] == why and not result["patch"]
        assert result["status"] == ("no_change" if why == "supported" else "needs_clarification")
    with pytest.raises(ValueError, match="working replacements"):
        code_practice.preview(world, "input.py", parent, parent=parent)


@pytest.mark.parametrize("working", ["f(x)\n", "f(x)\nf(y)\nf(z)\n", "f(:\nf(y)\n",
                                     "f(x)\r\nf(y)\n", "f(x)\n\n"])
def test_reject_unaligned_or_invalid_inputs_before_practice(world, working):
    with pytest.raises(ValueError):
        code_practice.preview(world, "input.py", working, parent="f(x)\nf(y)\n")
    assert not world.s.nodes("BindingExample")


def cli(root, *args, code=0):
    invocation = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(root), "--json", *args]
    result = subprocess.run(invocation, cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert result.returncode == code, result.stderr
    return json.loads(result.stdout)


def test_teach_clarify_and_recall_cross_process(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    file = root / "first.py"
    file.write_text("f(x, x)\nf(y, y)\nf(u, v)\n")
    subprocess.run(["git", "add", "first.py"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.test",
                    "commit", "-qm", "initial"], cwd=root, check=True)
    working = "g(x)\ng(y)\nf(u, v)\n"
    file.write_text(working)
    first_path, second_path = tmp_path / "one", tmp_path / "two"
    first = cli(root, "--file", "first.py", "--learn-edits", "--save-session", str(first_path), code=2)
    lesson = str(first["lesson_ids"][0])
    assert file.read_text() == working and first["questions"][0]["line"] == 3
    assert first_path.stat().st_mode & 0o777 == 0o600
    file.write_text(working.replace("f(u, v)", "g(v)"))
    learned = cli(root, "--file", "first.py", "--learn-edits", "--lesson", lesson,
                  "--load-session", str(first_path), "--save-session", str(second_path))
    assert learned["status"] == "no_change"
    fresh = root / "new.py"
    fresh.write_text("f(one, two)\n")
    answer = cli(root, "--file", "new.py", "--recall-edits", lesson, "--load-session", str(second_path))
    assert "+g(two)" in answer["patch"] and fresh.read_text() == "f(one, two)\n"
    withheld = cli(root, "--file", "new.py", "--recall-edits", lesson,
                   "--load-session", str(first_path), code=2)
    assert not withheld["patch"] and withheld["questions"][0]["line"] == 1


@pytest.mark.parametrize("flags", [
    ["--apply"], ["--prepare"], ["--instruction", "something"], ["--ticket", "anything"],
    ["--lesson", "10"], ["--file", "two.py"], ["--repair"], ["--recall-edits", "10"],
])
def test_working_examples_cannot_apply_or_mix_commands(flags):
    with pytest.raises(SystemExit) as error:
        ocelot_code.main(["--learn-edits", "--file", "one.py", *flags])
    assert error.value.code == 2


def test_rename_inside_different_shapes_preserves_strings_and_comments(tmp_path, world):
    before = """class Sample:
    pass

pack = [Sample]
item = Sample()
message = "Sample"
# Sample is still the public label.
"""
    working = before.replace("class Sample", "class Reading").replace("[Sample]", "[Reading]")
    result = code_practice.preview(world, "sensors.py", working, parent=before)
    assert result["method"] == "span"
    assert result["changed"] == [5]
    assert apply(tmp_path, result, working) == working.replace("item = Sample()", "item = Reading()")


def test_same_return_different_surroundings_ask_then_learn(tmp_path, world):
    source = """class Order:
    def quote(self):
        return estimate()
    def total(self):
        return estimate()
"""
    reply = world.preview_working_edits("billing.py", source.replace("estimate", "price"),
                                        parent=source)
    assert reply["method"] == "recall"
    lesson, = reply["lesson_ids"]
    snapshot = tmp_path / "world"
    world.save(snapshot)
    other = """def retail():
    return estimate()
def free():
    return estimate()
def wholesale():
    return estimate(order)
"""
    with closing(WorldAdapter.load(snapshot)) as restored:
        result = restored.preview_working_edits("wholesale.py", other, lesson_id=lesson)
        assert result["status"] == "needs_clarification" and not result["patch"]
        question, = result["questions"]
        assert question["line"] == 2 and question["covers"] == [2, 4]
        assert (6, "class_definition") in question["missing_roles"]
        json.dumps(result)
        confirmed = other.replace("return estimate()", "return price()", 1)
        response = restored.preview_working_edits("wholesale.py", confirmed,
                                                   parent=other, lesson_id=lesson)
        assert response["changed"] == [4]
        assert apply(tmp_path, response, confirmed) == other.replace("estimate()", "price()")


def test_recall_respects_adjacent_evidence_and_asks_once(world):
    source = """open_file()
mode = "binary"
open_file()
mode = "binary"
open_file()
mode = "text"
open_file()
mode = "text"
"""
    result = world.preview_working_edits("read.py", source.replace("open_file", "read_bytes", 2),
                                         parent=source)
    # Both demonstrated rows are followed by binary mode. Withhold a
    # superficially identical change in two different surroundings.
    assert result["status"] == "needs_clarification" and not result["patch"]
    question, = result["questions"]
    assert question["covers"] == [5, 7]
    assert question["missing_roles"] == [(1, 'below mode = "binary"')]


@pytest.mark.parametrize("lines", [[0], [-1], [True], [5], [1], [3], [4] * 65])
def test_invalid_keep_has_no_side_effects(world, lines):
    with pytest.raises(ValueError, match="unchanged lines"):
        world.preview_working_edits("demo.py", "g(a)\ng(b)\n\nf(c)\n",
                                    parent="f(a)\nf(b)\n\nf(c)\n", keep_lines=lines)
    assert not world.s.nodes("BindingPractice")


def test_contextual_exception_survives_cli_reload_on_another_path(tmp_path):
    root = tmp_path / "code"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    source = root / "unit.py"
    text = """def run():
    tick()
    red()
    tick()
    blue()
    tick()
    stop()
    tick()
    green()
"""
    source.write_text(text)
    subprocess.run(["git", "add", "unit.py"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.test",
                    "commit", "-qm", "initial"], cwd=root, check=True)
    working = text.replace("tick()", "update()", 2)
    source.write_text(working)
    # The two neighbours of line 6 differ from the positive sites.
    # Both occur again around the same call on an independent path.
    session = tmp_path / "one"
    reply = cli(root, "--file", "unit.py", "--learn-edits", "--keep-line", "6",
                "--save-session", str(session))
    assert reply["kept"] == [6] and reply["changed"] == [8]
    lesson, = reply["lesson_ids"]
    (root / "other.py").write_text(working)
    answer = cli(root, "--file", "other.py", "--recall-edits", str(lesson),
                 "--load-session", str(session))
    assert not answer["kept"] and answer["changed"] == [8]
    assert source.read_text() == working
    with pytest.raises(SystemExit):
        ocelot_code.main(["--file", "unit.py", "--keep-line", "6", "--repeat-edit"])


def test_archive_keeps_the_evidence_and_source_pin_without_a_copy_of_every_row(world, tmp_path):
    from substrate_rs import NodeID

    distant = "record_not_needed_to_replay_the_lesson"
    text = f"f(x)\nf(y)\nf(z)\n\n{distant} = 0\n"
    working = text.replace("f(", "g(", 2)
    reply = world.preview_working_edits("sample.py", working, parent=text)
    request = NodeID(reply["request_id"])
    attrs = world.s.node(request)["attrs"]
    assert attrs["archived"] is True and not any(attrs[k] for k in ("cases", "contexts", "answers"))
    assert attrs["document"] == {"path": "sample.py", "given": [1, 2], "kept": [],
                                 "lines": [3, 5], "sha256": reply["before"]}
    assert attrs["predictions"][0]["index"] == 0
    path = tmp_path / "world"
    world.save(path)
    assert distant.encode() not in path.read_bytes()
    with closing(WorldAdapter.load(path)) as restored:
        assert restored.s.node(request)["attrs"] == attrs
        answer = restored.preview_working_edits("fresh.py", "f(q)\n", lesson_id=reply["lesson_ids"][0])
        assert "+g(q)" in answer["patch"]
        assert restored.s.neighbours(request, "used_binding_pattern") == restored.s.nodes("BindingPattern")


def test_pending_document_can_finish_after_reload(world, tmp_path):
    from domains import binding_transfer as learn

    def row(*values):
        return [("field", i) for i in values]

    lesson = learn.practice(world)
    for x in (1, 2):
        learn.observe(world, lesson, row(x), row(x, x))
    request = learn.request(world, lesson, [row(3)], document={"path": "table"}, steps=0)
    path = tmp_path / "work"
    world.save(path)
    with closing(WorldAdapter.load(path)) as agent:
        assert agent.s.node(request)["attrs"]["cases"] == [row(3)]
        agent.s.tick(32)
        result = agent.s.node(request)["attrs"]
        assert result["archived"] and not result["cases"]
        assert result["predictions"] == [{"index": 0, "output": row(3, 3)}]
        assert agent.s.tick(32) == 0


@pytest.mark.parametrize(("file", "unit", "prefix", "suffix"), [
    ("module.py", "call/argument_list", "", ""),
    ("module.js", "call_expression/arguments", "function fn() {\n", "}\n"),
    ("module.rs", "call_expression/arguments", "fn test() {\n", "}\n"),
])
def test_named_units_move_subtrees_on_the_same_line_after_reload(world, tmp_path, file, unit, prefix, suffix):
    first = prefix + "send(x, y); send(a, b);\n" + suffix
    taught = world.preview_working_edits(file, first.replace("send(x, y)", "push(y, x)").replace(
        "send(a, b)", "push(b, a)"), parent=first, unit=unit)
    assert taught["pattern"] == "supported"
    assert len(taught["given"]) == 1 and len(taught["given_sites"]) == 2
    lesson, = taught["lesson_ids"]
    world.save(tmp_path / "saved")
    second = prefix + 'report(a, b); send(user.key, options("z", 3)); send(π, 4);\n' + suffix
    wanted = prefix + 'report(a, b); push(options("z", 3), user.key); push(4, π);\n' + suffix
    with closing(WorldAdapter.load(tmp_path / "saved")) as agent:
        result = agent.preview_working_edits("new_" + file, second, lesson_id=lesson)
        assert result["unit"] == unit
        assert result["status"] == "preview" and result["changed"] == taught["given"]
        assert [s["column"] for s in result["changed_sites"]] == [15, 48]
        assert apply(tmp_path, result, second) == wanted
        with pytest.raises(ValueError, match="recorded"):
            agent.preview_working_edits(file, second, lesson_id=lesson, unit="other")


def test_one_syntax_unit_can_span_lines_and_keep_the_sites_own_spacing(world, tmp_path):
    before = "send(x, y)\nsend(a,\n     b)\nresult = send(user.key,\n   options(2)) # unchanged\n"
    working = before.replace("send(x, y)", "push(y, x)").replace("send(a,\n     b)", "push(b,\n     a)")
    result = world.preview_working_edits("demo.py", working, parent=before, unit="call/argument_list")
    assert result["given"] == [1, 2]
    assert result["changed_sites"] == [{"line": 4, "column": 10}]
    actual = apply(tmp_path, result, working)
    assert actual == working.replace("send(user.key,\n   options(2))", "push(options(2),\n   user.key)")
    # Execute only this controlled test fixture and observe every argument.
    seen = []
    ns = dict(x=1, y=2, a=3, b=4, user=type("User", (), {"key": 5})(), options=lambda v: v * 3,
              push=lambda *pair: seen.append(pair))
    exec(actual, ns)
    assert seen == [(2, 1), (4, 3), (6, 5)]


def test_requested_unit_has_to_account_for_every_edited_byte(world):
    before = "k = send(1, 2)\n"
    for working in ("z = post(2, 1)\n", "k = value\n", "k = post(2, 1)\n# extra\n"):
        with pytest.raises(ValueError, match="syntax"):
            world.preview_working_edits("a.py", working, parent=before, unit="call/argument_list")
    for unit in ("", "absent", "call/not_a_child_kind", "call//identifier"):
        with pytest.raises(ValueError):
            world.preview_working_edits("a.py", "k = post(2, 1)\n", parent=before, unit=unit)
    assert not world.s.nodes("BindingPractice")


def test_syntax_changes_only_the_outermost_named_region(world, tmp_path):
    parent = "old(a)\nold(z)\n"
    working = parent.replace("old", "new")
    lesson, = world.preview_working_edits("demo.py", working, parent=parent,
                                          unit="call/argument_list")["lesson_ids"]
    source = 'same(old(x))\n# old(a)\n"old(b)"\nold(value.attr)\n'
    result = world.preview_working_edits("demo.py", source, lesson_id=lesson)
    assert result["changed"] == [4]
    assert apply(tmp_path, result, source) == source.replace("old(value", "new(value")
    held = world.preview_working_edits("demo.py", source, lesson_id=lesson, keep_lines=[4])
    assert not held["patch"]


def test_cli_retains_the_named_unit_without_a_new_instruction(tmp_path):
    folder = tmp_path / "src"
    folder.mkdir()

    def run(*args):
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", str(folder),
                                 "--json", *map(str, args)], cwd=ROOT, capture_output=True, timeout=25)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout)

    file, state = folder / "a.py", tmp_path / "world"
    file.write_text("send(x, y)\nsend(a, b)\n")
    for command in (["init", "-q"], ["add", file.name],
                    ["-c", "user.email=t@example.org", "-c", "user.name=T", "commit", "-qm", "Fixture"]):
        subprocess.run(["git", *command], cwd=folder, check=True)
    file.write_text("push(y, x)\npush(b, a)\n")
    answer = run("--file", file.name, "--learn-edits", "--unit", "call/argument_list",
                 "--save-session", state)
    target = folder / "b.py"
    target.write_text("value = send(user[0], opts(2))\n")
    new = run("--file", target.name, "--load-session", state, "--recall-edits", answer["lesson_ids"][0])
    assert "+value = push(opts(2), user[0])" in new["patch"]
    assert target.read_text() == "value = send(user[0], opts(2))\n"

def test_a_named_unit_moves_whole_arguments_without_shared_spelling(world, tmp_path):
    source = 'visit(info.name, box(1))\nvisit(info.age, box(2))\n'
    working = 'show(box(1), info.name)\nshow(box(2), info.age)\n'
    rest = 'visit(π, 42)\nvisit(π, 42, 0)\ndisplay(π, 42)\n'
    reply = world.preview_working_edits("demo.py", working + rest, parent=source + rest,
                                        unit="call/argument_list")
    assert reply["changed"] == [3]
    assert apply(tmp_path, reply, working + rest) == working + rest.replace("visit(π, 42)", "show(42, π)")

def test_frame_keeps_the_insides_of_a_changed_expression_after_reload(world, tmp_path):
    source = 'draw(point("a", 12)).open()\ndraw(point("b", 12)).open()\n'
    working = source.replace(")).open", "), snap=True).show")
    result = world.preview_working_edits("a.py", working, parent=source, unit="call/argument_list")
    assert result["method"] == "frame" and result["pattern"] == "supported"
    world.save(tmp_path / "state")
    lesson, = result["lesson_ids"]
    other = ('tile = draw(point("π", 51)).open() # here\n'
             'erase(point("π", 51)).open()\ndraw(path("π", 51)).open()\n'
             'draw(point("b", 12), snap=True).show()\ndraw(point("x", 1)).open(2)\n')
    with closing(WorldAdapter.load(tmp_path / "state")) as agent:
        reply = agent.preview_working_edits("b.py", other, lesson_id=lesson)
        assert reply["changed"] == [1]
        actual = apply(tmp_path, reply, other)
        assert actual == other.replace("51)).open() # here", "51), snap=True).show() # here")
        assert not agent.preview_working_edits("b.py", actual, lesson_id=lesson)["patch"]

@pytest.mark.parametrize("keep", [False, True])
def test_identical_input_in_a_new_context_gets_one_question_per_role(world, tmp_path, keep):
    source = "".join(f"setup()\ntick()\n{name}()\n" for name in ("a", "b", "c", "d"))
    working = source.replace("tick()", "run()", 2)
    first = world.preview_working_edits("a.py", working, parent=source)
    assert first["status"] == "needs_clarification" and not first["patch"]
    assert first["questions"] == [{"line": 8, "new_roles": [(1, "below c()")], "covers": [8, 11],
                                   "options": {"use": "run()", "keep": "tick()"}}]
    lesson, = first["lesson_ids"]
    world.save(tmp_path / "original")
    with closing(WorldAdapter.load(tmp_path / "original")) as agent:
        if keep:
            answered = working
            result = agent.preview_working_edits("a.py", answered, lesson_id=lesson, keep_lines=[8])
        else:
            answered = working.replace("tick()", "run()", 1)
            result = agent.preview_working_edits("a.py", answered, parent=working, lesson_id=lesson)
        assert result["changed"] == [11] and not result["questions"]
        agent.save(tmp_path / "answered")
    with closing(WorldAdapter.load(tmp_path / "answered")) as agent:
        again = agent.preview_working_edits("b.py", answered, lesson_id=lesson)
        assert again["changed"] == [11] and not again["questions"]
        assert apply(tmp_path, again, answered) == answered.replace("tick()\nd()", "run()\nd()")


@pytest.mark.parametrize("choice", ["use", "keep"])
@pytest.mark.parametrize("suffix", ["py", "js"])
def test_repeated_fragments_in_other_functions_need_evidence(world, tmp_path, choice, suffix):
    def section(name, copies):
        if suffix == "py":
            return f"def {name}():\n" + "    (api\n     .read(\n         data))\n" * copies
        return f"function {name}() {{\n" + "    api\n     .read(\n         data);\n" * copies + "}\n"

    # Every call has identical adjacent lines and ancestry kinds.
    path = "one." + suffix
    text = section("main", 3) + section("fallback", 2) + section("later", 1)
    working = text.replace(".read(", ".fetch(", 1)
    sites = [i for i, row in enumerate(text.splitlines(), 1) if ".read(" in row]
    first = world.preview_working_edits(path, working, parent=text)
    assert not first["patch"] and first["questions"][0]["line"] == sites[1]
    second = world.answer_working_edit(path, working, first["request_id"], "use")
    assert second["changed"] == sites[1:3]
    question, = second["questions"]
    assert question["line"] == sites[3]
    assert any(role[1] == "main" for _, role in question["missing_roles"])
    assert apply(tmp_path, second, working) == text.replace(".read(", ".fetch(", 3)
    world.save(tmp_path / "review")

    with closing(WorldAdapter.load(tmp_path / "review")) as agent:
        result = agent.answer_working_edit(path, working, second["request_id"], choice)
        last = 5 if choice == "use" else 3
        assert result["changed"] == sites[1:last]
        assert result["questions"][0]["line"] == sites[-1]
        assert apply(tmp_path, result, working) == text.replace(".read(", ".fetch(", last)


@pytest.mark.parametrize("separator", ["", "\n"])
def test_a_shared_declaration_does_not_erase_other_uncertainty(world, tmp_path, separator):
    def section(name, method="fetch"):
        return f"class {name}:\n{separator}    def {method}(self):\n        return self.data\n"

    text = section("Box") + section("File") + section("Store") + section("Table", "load")
    working = text.replace("fetch(self)", "fetch(self, fresh=False)", 2)
    result = world.preview_working_edits("records.py", working, parent=text)
    if not separator:
        # Adjacent text also varies. Its independent constraint survives.
        question, = result["questions"]
        assert not result["patch"] and question["new_roles"] == [(0, "above class Store:")]
        result = world.answer_working_edit("records.py", working, result["request_id"], "use")
    assert result["changed"] == [11 if separator else 8] and not result["questions"]
    assert apply(tmp_path, result, working) == text.replace("fetch(self)", "fetch(self, fresh=False)")


def test_same_method_name_alone_cannot_cross_a_consistent_class_boundary(world, tmp_path):
    def section(name):
        return f"class {name}:\n    def flush(self):\n" + "        begin()\n        send()\n        end()\n" * 3

    text = section("Fast") + section("Slow")
    working = text.replace("send()", "post()", 2)
    result = world.preview_working_edits("records.py", working, parent=text)
    assert result["changed"] == [10]
    assert apply(tmp_path, result, working) == text.replace("send()", "post()", 3)
    question, = result["questions"]
    assert question["covers"] == [15, 18, 21]
    assert [role for _, role in question["missing_roles"]] == [("class_definition", "Fast")]


def test_neighbouring_fields_anchor_an_edit_within_a_name(world, tmp_path):
    original = "set_zone(job_north, 0)\nset_zone(job_south, 0)\n"
    teaching = original.replace("job_", "cold_job_")
    rest = ("set_zone(job_east, 0)\nset_zone(route_north, 0)\n"
            "set_zone(job_west, 1)\nset_zone(cold_job_east, 0)\n")
    result = world.preview_working_edits("lab.py", teaching + rest, parent=original + rest)
    assert result["changed"] == [3]
    assert apply(tmp_path, result, teaching + rest) == (teaching + rest).replace("(job_east", "(cold_job_east")

def test_two_operator_choices_survive_reload_and_leave_unrelated_comparisons_alone(world, tmp_path):
    before = "if mark(a) == North: pass\nif mark(b) != South: pass\n"
    after = before.replace("==", "is").replace("!=", "is not")
    response = world.preview_working_edits("one.py", after, parent=before,
                                           unit="comparison_operator/call/argument_list")
    assert response["method"] == "choice" and response["pattern"] == "supported"
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as agent:
        text = ("match = mark(x) == West and mark(call(3)) != East\n"
                "keep = other(z) == South or mark(y) >= West\n")
        reply = agent.preview_working_edits("two.py", text, lesson_id=response["lesson_ids"][0])
        assert len(reply["changed_sites"]) == 2
        actual = apply(tmp_path, reply, text)
        assert actual == text.replace("== West", "is West").replace("!= East", "is not East")
        assert not agent.preview_working_edits("two.py", actual, lesson_id=response["lesson_ids"][0])["patch"]


def teach_calls(world, name, action, *, unit="call/argument_list"):
    before = f"{name}(a, b)\n{name}(c, d)\n"
    after = f"{action}(b, a)\n{action}(d, c)\n"
    return world.preview_working_edits("sample.py", after, parent=before, unit=unit)["lesson_ids"][0]


def test_one_review_can_disagree_and_change_another_call_on_the_same_line(world, tmp_path):
    lessons = [teach_calls(world, "put", "send"), teach_calls(world, "put", "post"),
               teach_calls(world, "add", "push")]
    session = tmp_path / "practices"
    world.save(session)
    root = tmp_path / "source"
    root.mkdir()
    working = "π = put(x, y), add(one, two)\n"
    (root / "new.py").write_text(working, encoding="utf-8")
    args = ["--file", "new.py", "--load-session", str(session)]
    for lesson in lessons:
        args.extend(["--recall-edits", str(lesson)])
    response = cli(root, *args)
    assert response["method"] == "agreement"
    assert response["lesson_ids"] == lessons and response["changed"] == [1]
    assert (root / "new.py").read_text(encoding="utf-8") == working
    assert apply(tmp_path, response, working) == "π = put(x, y), push(two, one)\n"
    issue, = response["questions"]
    assert (issue["line"], issue["column"]) == (1, 6)
    assert {c["lesson"]: c["output"] for c in issue["claims"]} == {
        lessons[0]: "send(y, x)", lessons[1]: "post(y, x)"}
    approved = cli(root, *args[:6], *args[-2:])
    assert not approved["questions"]
    assert apply(tmp_path, approved, working) == "π = send(y, x), push(two, one)\n"


def test_line_review_and_call_review_must_use_separate_inputs(world):
    lessons = [teach_calls(world, "put", "send"), teach_calls(world, "add", "push", unit=None)]
    new = "put(x, y)\n"
    for flags, reason in [
        (dict(lesson_ids=lessons), "syntax unit"),
        (dict(lesson_ids=lessons[:1] * 2), "distinct"),
        (dict(lesson_ids=lessons, parent="put(a, b)\n"), "one practice"),
        (dict(lesson_ids=lessons, keep_lines=[1]), "one practice"),
    ]:
        with pytest.raises(ValueError, match=reason):
            world.preview_working_edits("new.py", new, **flags)
    assert not world.s.nodes("BindingReview")


def test_independent_functions_observe_the_same_inputs_in_a_joint_review(world, tmp_path):
    lessons = [teach_calls(world, "wrap", "tag"), teach_calls(world, "combine", "gather")]
    target = """def evaluate(x, y):
    return wrap(x, y), combine(y, x), ignore(x, y)
"""
    response = world.preview_working_edits("check.py", target, lesson_ids=lessons)
    source = apply(tmp_path, response, target)
    assert not response["questions"] and len(response["changed_sites"]) == 2
    # Execute only the controlled fixture in this test. No project imports.
    namespace = {"__builtins__": {}, "tag": lambda a, b: a - b, "gather": lambda a, b: (a, b),
                 "ignore": lambda a, b: b}
    exec(source, namespace)
    for x in range(-6, 7):
        for y in range(-6, 7):
            assert namespace["evaluate"](x, y) == (y - x, (x, y), y)


def test_distinct_working_edits_can_teach_separate_lessons_across_restart(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    file = root / "target.py"
    before = "log(a)\nmove(a, b)\nmove(p, q)\nmove(x, y)\n"
    file.write_text(before)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", file.name], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.test",
                    "commit", "-qm", "fixture"], cwd=root, check=True)
    work = before.replace("log(a)", "emit(a, 1)").replace("move(a, b)", "save(a, b)")
    file.write_text(work)
    flags = ["--learn-edits", "--file", file.name, "--unit", "call/argument_list"]
    one, two = str(tmp_path / "one"), str(tmp_path / "two")
    initial = cli(root, *flags, "--save-session", one, code=2)
    assert not initial["patch"]
    assert initial["questions"] == [{"line": 3, "column": 1, "like": {"line": 2, "column": 1}, "similar": 2}]
    answer = work.replace("move(p, q)", "save(p, q)")
    file.write_text(answer)
    choice = cli(root, *flags, "--load-session", one, "--save-session", two,
                 "--teach-site", "2:1", "--teach-site", "3")
    assert choice["given"] == [2, 3] and choice["other_sites"] == [{"line": 1, "column": 1}]
    assert choice["changed"] == [4] and file.read_text() == answer
    assert apply(tmp_path, choice, answer) == answer.replace("move(x, y)", "save(x, y)")
    with closing(WorldAdapter.load(Path(two))) as restored:
        studies = restored.s.nodes("BindingPractice")
        assert len(studies) == 2 and [x.value for x in studies] == initial["lesson_ids"] + choice["lesson_ids"]
        assert [len(restored.s.neighbours(item, "binding_example")) for item in studies] == [2, 2]


def test_filtering_teaching_sites_never_edits_excluded_changes(world):
    source = "a(x), a(y), a(z), b(one)\na(q)\n"
    working = "b(x), b(y), a(z), a(one)\na(q)\n"
    unit = "call/argument_list"
    for sites in (["1"], ["1:4"], ["1:1", "1:1"], ["2"], ["one"], ["-1:0"]):
        with pytest.raises(ValueError, match="teaching site"):
            world.preview_working_edits("next.py", working, parent=source, unit=unit, teach_sites=sites)
    assert not world.s.nodes("BindingPractice")
    reply = world.preview_working_edits("next.py", working, parent=source, unit=unit,
                                        teach_sites=["1:1", "1:7"])
    assert reply["other_sites"] == [{"line": 1, "column": 19}]
    assert reply["changed_sites"] == [{"line": 1, "column": 13}, {"line": 2, "column": 1}]
    assert "b(one)" not in reply["patch"]


def test_terminal_view_reindents_only_the_inserted_separators(world, tmp_path):
    before = ('a = {\n    "name": 2,\n}\nif w:\n    b = {\n        "name": f(1),\n    }\n'
              '    if p:\n        c = {\n            "name": x,\n        }\n').replace("\n", "\r\n")
    working = before.replace('    "name": 2', '    "last": 5,\r\n    "name": 2').replace(
        '        "name": f', '        "last": 5,\r\n        "name": f')
    result = world.preview_working_edits("demo.py", working, parent=before, unit="dictionary/*")
    assert result["changed_sites"] == [{"line": 11, "column": 13}]
    assert apply(tmp_path, result, working) == working.replace('"name": x', '"last": 5,\r\n            "name": x')


def test_terminal_view_round_trips_multiline_tokens_and_mixed_white_space():
    text = 'if α:\n\tβ = call(\n\t\t"""α\n\t\tβ\nγ""", # note\n\n\t  nested(3)\n\t)\n'
    node, = code_practice.units(text, "python", "call/*")
    assert node.render(node.fields) == text
    assert node.indent == "\t"
    assert ("python/call/*/string_content", "α\n\t\tβ\nγ") in node.fields
    assert ("python/call/*/gap", "\n\n\t  ") in node.fields
    assert ("python/call/*/relative_gap", "\n\t") in node.fields
    for invalid in ("*", "call/**", "call/*/identifier", "call/argument_list/*"):
        with pytest.raises(ValueError):
            code_practice.units(text, "python", invalid)


def test_fragment_needs_evidence_for_transfer_outside_its_only_named_container(world, tmp_path):
    before = ('def first(tag):\n    send(1, "old")\n    post("old", x)\n    give("old")\n'
              'def second(tag=None):\n    read("old")\n    hook(x, "old")\n')
    working = before.replace('"old"', 'tag', 2)
    first = world.preview_working_edits("a.py", working, parent=before, unit="call/*")
    assert first["changed"] == [4]
    question, = first["questions"]
    assert question["line"] == 6 and question["covers"] == [6, 7]
    assert question["missing_roles"] == ["function_definition first"]
    more = working.replace('read("old")', 'read(tag)')
    result = world.preview_working_edits("a.py", more, parent=working, lesson_id=first["lesson_ids"][0])
    assert result["changed"] == [4, 7]
    assert apply(tmp_path, result, more) == more.replace('"old"', "tag")


@pytest.mark.parametrize(("file", "unit", "prefix", "suffix", "comment"), [
    ("module.py", "call/*", "", "", "#"),
    ("module.js", "call_expression/*", "function fn() {\n", "}\n", "//"),
    ("module.rs", "call_expression/*", "fn test() {\n", "}\n", "//"),
])
def test_terminal_repeat_survives_reload_without_rewriting_quoted_text(
        world, tmp_path, file, unit, prefix, suffix, comment):
    source = prefix + 'one(legacy(a));\ntwo(legacy(a), legacy(a));\n' + suffix
    working = source.replace("legacy(a)", "fresh(a)")
    first = world.preview_working_edits(file, working, parent=source, unit=unit)
    assert first["method"] == "repeat" and not first["patch"]
    world.save(tmp_path / "saved")
    untouched = (' "legacy(a)", legacy(b)); ' + comment + ' legacy(a)\n'
                 'other(fresh(a), legacy(a));\n')
    next_calls = 'outer(legacy(a), legacy(a), nested(legacy(a)),'
    second = prefix + next_calls + untouched + suffix
    with closing(WorldAdapter.load(tmp_path / "saved")) as agent:
        result = agent.preview_working_edits("next_" + file, second, lesson_ids=first["lesson_ids"])
        assert len(result["changed_sites"]) == 1
        actual = apply(tmp_path, result, second)
        assert actual == prefix + next_calls.replace("legacy(a)", "fresh(a)") + untouched + suffix
        assert not agent.preview_working_edits("again_" + file, actual, lesson_ids=first["lesson_ids"])["patch"]


@pytest.mark.parametrize("value", ["1", "2"])
def test_group_insertion_handles_shared_opening_tokens_and_rejects_an_existing_key(world, tmp_path, value):
    source = 'one = {"schema": 1, "id": a}\ntwo = {"schema": 1, "id": b}\n'
    inserted = '{"mode": ' + value + ', "schema"'
    first = world.preview_working_edits("source.py", source.replace('{"schema"', inserted),
                                        parent=source, unit="dictionary/*")
    assert first["method"] == "insert"
    world.save(tmp_path / "lesson")
    other = ('three = {"schema": 1, "id": data.id, "more": [1, 2]}\n'
             'extra = {"schema": 1, "mode": 3}\nwrong = {"schema": 2, "id": c}\n'
             'existing = {"mode": 3, "schema": 1, "id": a}\n')
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        preview = agent.preview_working_edits("other.py", other, lesson_ids=first["lesson_ids"])
        assert preview["changed"] == [1]
        actual = apply(tmp_path, preview, other)
        assert actual == other.replace('{"schema"', inserted, 1)
        assert not agent.preview_working_edits("other.py", actual, lesson_ids=first["lesson_ids"])["patch"]


def test_grouping_is_visible_on_new_files_and_in_a_joint_review(world, tmp_path):
    before = "log(a)\nship(x)\nship(y)\nship(z)\n"
    after = "log(a, True)\npack(x)\npack(y)\nship(z)\n"
    result = world.preview_working_edits("a.py", after, parent=before, unit="call/argument_list")
    assert result["grouping"] == {
        "used": ["a.py:call/argument_list:2", "a.py:call/argument_list:3"],
        "other": ["a.py:call/argument_list:1"], "original": "inconsistent_layout"}
    assert apply(tmp_path, result, after) == after.replace("ship(z)", "pack(z)")
    first, = result["lesson_ids"]
    second = teach_calls(world, "put", "send")
    world.save(tmp_path / "combined")
    with closing(WorldAdapter.load(tmp_path / "combined")) as agent:
        source = "put(a, b)\nship(customer.id)\nlog(b)\n"
        joint = agent.preview_working_edits("new.py", source, lesson_ids=[first, second])
        assert joint["groupings"] == [{"lesson": first, **result["grouping"]}]
        assert apply(tmp_path, joint, source) == "send(b, a)\npack(customer.id)\nlog(b)\n"


def test_answer_edit_in_a_different_process_without_reteaching_working_changes(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    file = root / "outbox.py"
    first, second = str(tmp_path / "first"), str(tmp_path / "second")
    initial = ("a=old(1); b=post(1, a, 2); c=post(1, b, 2)\n"
               "ω=post(4, c, 2); δ=post(1, d, 5); q=post(7, e, 9)\n")
    file.write_text(initial)
    for command in (["init", "-q"], ["add", file.name],
                    ["-c", "user.email=t@example.org", "-c", "user.name=T", "commit", "-qm", "Fixture"]):
        subprocess.run(["git", *command], cwd=root, check=True)
    edit = "a=new(1); b=mail(2, 1, a); c=mail(2, 1, b)\n"
    working = edit + initial.splitlines(keepends=True)[1]
    file.write_text(working)
    question = cli(root, "--learn-edits", "--unit", "call/argument_list", "--file", file.name,
                   "--teach-site", "1:13", "--teach-site", "1:30", "--save-session", first, code=2)
    sites = [{"line": 2, "column": col} for col in (4, 22, 39)]
    options = {"carry": "mail(9, 7, e)", "fixed": "mail(2, 1, e)", "keep": "post(7, e, 9)"}
    assert not question["patch"] and question["questions"] == [{**sites[2], "options": options, "covers": sites}]
    flags = ["--file", file.name, "--load-session", first, "--answer-edit", str(question["request_id"])]
    reply = cli(root, *flags, "carry", "--save-session", second)
    assert reply["changed_sites"] == sites and reply["answered_site"] == sites[2]
    assert reply["given_sites"] == question["given_sites"] and reply["other_sites"] == [{"line": 1, "column": 3}]
    assert reply["choice"] == "carry" and not reply["questions"]
    assert apply(tmp_path, reply, working) == edit + "ω=mail(2, 4, c); δ=mail(5, 1, d); q=mail(9, 7, e)\n"
    fixed = cli(root, *flags, "fixed")
    assert apply(tmp_path, fixed, working) == edit + "ω=mail(2, 1, c); δ=mail(2, 1, d); q=mail(2, 1, e)\n"
    held = cli(root, *flags, "keep", code=2)
    assert not held["patch"] and held["answered_site"] == sites[2]
    assert sites[2] not in held["questions"][0]["covers"] and held["questions"][0]["line"] == 2
    fresh = root / "new.py"
    fresh.write_text("post(3, extra(), 8)\n")
    recall = cli(root, "--file", fresh.name, "--load-session", second, "--recall-edits", str(reply["lesson_ids"][0]))
    assert apply(tmp_path, recall, fresh.read_text()) == "mail(8, 3, extra())\n"
    assert file.read_text() == working and fresh.read_text() == "post(3, extra(), 8)\n"


def test_edit_answer_rejects_a_different_snapshot_prior_request_or_lesson(world):
    before = "place(a, 0)\nplace(b, 0)\nplace(c, 1)\n"
    work = before.replace("place", "book", 2)
    reply = world.preview_working_edits("x.py", work, parent=before, unit="call/argument_list")
    req = reply["request_id"]
    for path, source, target, label in [
            ("y.py", work, req, "carry"), ("x.py", work + "\n", req, "carry"),
            ("x.py", work, reply["lesson_ids"][0], "fixed"), ("x.py", work, -1, "fixed"),
            ("x.py", work, req, "guess")]:
        with pytest.raises(ValueError):
            world.answer_working_edit(path, source, target, label)
    assert len(world.s.nodes("BindingExample")) == 2
    assert world.answer_working_edit("x.py", work, req, "fixed")["changed"] == [3]
    with pytest.raises(ValueError, match="no longer current"):
        world.answer_working_edit("x.py", work, req, "carry")
    assert len(world.s.nodes("BindingExample")) == 3


@pytest.mark.parametrize("args", [[], ["--load-session", "s", "--keep-line", "3"],
                                  ["--load-session", "s", "--unit", "call"],
                                  ["--load-session", "s", "--lesson", "4"]])
def test_edit_answer_needs_one_unmodified_saved_context(args, capsys):
    with pytest.raises(SystemExit):
        ocelot_code.main(["--file", "x.py", "--answer-edit", "1", "fixed", *args])
    assert "--answer-edit REQUEST CHOICE needs --load-session" in capsys.readouterr().err


@pytest.mark.parametrize(("file", "unit", "ending"), [
    ("items.py", "call/*", ""), ("items.js", "call_expression/*", ";")])
def test_extend_a_group_only_before_one_demonstrated_continuation(world, tmp_path, file, unit, ending):
    sep = ending + "\n"
    old = sep.join(["queue.box.first(a)", "queue.box.second(b, other)", ""])
    edited = old.replace("queue.box.", "queue.box.wrap().read().")
    first = world.preview_working_edits(file, edited, parent=old, unit=unit)
    assert first["pattern"] == "supported" and first["method"] == "span"
    world.save(tmp_path / "practice")
    with closing(WorldAdapter.load(tmp_path / "practice")) as agent:
        lesson, = first["lesson_ids"]
        other = sep.join(["queue.box.send()", "queue.box.part.offer(1)", "queue.box.test().last()",
                          "queue.box.wrap()", "queue.box.read(3)", "other.box.send(a, b)",
                          "queue.box.close(a, b, c)", "queue.box.wrap().read().send()", ""])
        reply = agent.preview_working_edits(file, other, lesson_id=lesson)
        assert reply["changed"] == [1, 7]
        actual = apply(tmp_path, reply, other)
        assert actual == other.replace("queue.box.send()", "queue.box.wrap().read().send()").replace(
            "queue.box.close(", "queue.box.wrap().read().close(")
        assert not agent.preview_working_edits(file, actual, lesson_id=lesson)["patch"]


def test_a_target_is_a_limit_on_this_request_including_questions_and_restarts(world, tmp_path):
    from substrate_rs import NodeID

    source = "post(a, 0)\npost(b, 0)\nπ=post(c, 1); post(d, 2)\npost(e, 3)\n"
    working = source.replace("post", "deliver", 2)
    unit = "call/argument_list"
    for targets in (["1"], ["3"], ["3:3"], ["4", "4"], ["0:0"], ["missing"]):
        with pytest.raises(ValueError, match="target site"):
            world.preview_working_edits("demo.py", working, parent=source, unit=unit, target_sites=targets)
    assert not world.s.nodes("BindingPractice")
    first = world.preview_working_edits("demo.py", working, parent=source, unit=unit,
                                        target_sites=["3:4", "4"])
    target = [{"line": 3, "column": 4}, {"line": 4, "column": 1}]
    assert first["target_sites"] == first["questions"][0]["covers"] == target
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        result = agent.answer_working_edit("demo.py", working, first["request_id"], "carry")
        assert result["target_sites"] == result["changed_sites"] == target
        request = agent.s.node(NodeID(result["request_id"]))["attrs"]
        assert [p["index"] for p in request["predictions"]] == request["document"]["targets"] == [0, 2]
        assert apply(tmp_path, result, working) == working.replace("post(c", "deliver(c").replace("post(e", "deliver(e")
        lesson, = first["lesson_ids"]
        later = agent.preview_working_edits("other.py", "post(d, 2)\n", lesson_id=lesson)
        assert later["changed"] == [1] and "target_sites" not in later


def test_target_selection_cannot_override_protection_or_disagreement(world):
    lessons = [teach_calls(world, "move", name) for name in ("send", "post")]
    place = dict(path="a.py", working="move(x, y)\nmove(p, q)\n", target_sites=["2"])
    reply = world.preview_working_edits(**place, lesson_id=lessons[0])
    assert reply["changed"] == [2]
    conflict = world.preview_working_edits(**place, lesson_ids=lessons)
    assert not conflict["patch"] and [q["line"] for q in conflict["questions"]] == [2]
    protected = world.preview_working_edits(**place, lesson_id=lessons[0], keep_lines=[2])
    assert not protected["patch"]


def test_native_guard_copies_the_new_parameter_and_preserves_the_body_after_reload(world, tmp_path):
    parent = "def one(price):\n    return price * 2\n\ndef two(count):\n    x = count + 3\n    return x\n"
    working = parent.replace("    return price", "    if price < 0:\n        return 0\n    return price")
    working = working.replace("    x =", "    if count < 0:\n        return 0\n    x =")
    source = "def three(n):\n    v = 100 + n\n    return v\n\ndef skip(age):\n    return age\n"
    initial = world.preview_working_edits("a.py", working, parent=parent, unit="function_definition/*")
    lesson, = initial["lesson_ids"]
    first = world.preview_working_edits("b.py", source, lesson_id=lesson)
    candidates = [{"line": 1, "column": 1}, {"line": 5, "column": 1}]
    assert not first["patch"] and first["questions"] == [{"candidates": candidates}]
    root = tmp_path / "repository"
    root.mkdir()
    file = root / "b.py"
    file.write_text(source)
    state = tmp_path / "session"
    world.save(state)
    result = cli(root, "--file", "b.py", "--recall-edits", str(lesson), "--load-session", str(state),
                 "--target-site", "1:1")
    assert result["target_sites"] == result["changed_sites"] == candidates[:1]
    actual = apply(tmp_path, result, source)
    assert actual == source.replace("    v =", "    if n < 0:\n        return 0\n    v =")
    assert file.read_text() == source
    # This controlled fixture is the only source executed here.
    env = {}
    exec(actual, env)
    for n in range(-20, 21):
        assert env["three"](n) == (0 if n < 0 else n + 100)
        assert env["skip"](n) == n
    assert not world.preview_working_edits("again.py", actual, lesson_id=lesson, target_sites=["1"])["patch"]


def test_event_guard_respects_distinct_roles_and_existing_checks(world, tmp_path):
    parent = "a=event=>{\n  return run(event);\n};\nb=pt=>{\n  if(ok) next(pt);\n};\n"
    working = parent
    for name in ("event", "pt"):
        working = working.replace(name + "=>{\n", name + "=>{\n  if(last!=="+name+".id)return;\n")
    lesson, = world.preview_working_edits("input.js", working, parent=parent, unit="arrow_function/*")["lesson_ids"]
    current = "a=e=>{\n  draw(e);\n};\nb=q=>{\n  if(other!==q.id)return;\n  send(q);\n};\nc=()=>{\n  reset();\n};\n"
    reply = world.preview_working_edits("target.js", current, lesson_id=lesson, target_sites=["1", "4", "8"])
    assert reply["changed"] == [1]
    result = apply(tmp_path, reply, current)
    assert result == current.replace("  draw(e)", "  if(last!==e.id)return;\n  draw(e)")
    assert not world.preview_working_edits("target.js", result, lesson_id=lesson, target_sites=["1"])["patch"]


@pytest.mark.parametrize("choice", ["use", "keep"])
def test_saved_context_answer_keeps_its_site_and_working_examples(world, tmp_path, choice):
    source = "".join(f"setup()\r\ntick()\r\n{name}()\r\n" for name in ("a", "b", "c", "d"))
    source += "tick()\r\n"
    current = source.replace("tick()", "run()", 2).removesuffix("tick()\r\n") + "stop()\r\n"
    initial = world.preview_working_edits("a.py", current, parent=source, teach_sites=["2", "5"],
                                          target_sites=["8", "11"])
    assert initial["questions"][0]["options"] == {"use": "run()", "keep": "tick()"}
    root = tmp_path / "repo"
    root.mkdir()
    file = root / "a.py"
    file.write_bytes(current.encode())
    first, second = tmp_path / "asked", tmp_path / "answered"
    world.save(first)
    request = initial["request_id"]
    with pytest.raises(ValueError, match="contents"):
        world.answer_working_edit("a.py", current + "\n", request, choice)
    reply = cli(root, "--file", "a.py", "--load-session", first,
                "--answer-edit", str(request), choice, "--save-session", second)
    assert reply["given"] == [2, 5] and reply["other_sites"] == [{"line": 13}]
    assert reply["target_sites"] == [{"line": 8}, {"line": 11}]
    assert reply["answered_site"] == {"line": 8} and reply["choice"] == choice
    assert reply["changed"] == ([8, 11] if choice == "use" else [11])
    expected = current.replace("tick()\r\nd()", "run()\r\nd()")
    if choice == "use":
        expected = expected.replace("tick()", "run()")
    assert apply(tmp_path, reply, current) == expected and file.read_bytes() == current.encode()
    with closing(WorldAdapter.load(second)) as restored:
        lesson, = initial["lesson_ids"]
        again = restored.preview_working_edits("b.py", current, lesson_id=lesson)
        assert again["changed"] == reply["changed"] and not again["questions"]
        kind = "BindingExample" if choice == "use" else "BindingExclusion"
        assert "a.py:8" in [restored.s.node(n)["attrs"]["site"] for n in restored.s.nodes(kind)]


@pytest.mark.parametrize("unit", [None, "call/*", "call/argument_list"])
def test_missing_roles_display_the_choice_and_transfer_to_another_file(world, tmp_path, unit):
    original = "def a():\n    tick()\n    tick()\n"
    lesson, = world.preview_working_edits("first.py", original.replace("tick", "run"),
                                          parent=original, unit=unit)["lesson_ids"]
    new = "tick()\ntick()\n"
    query = world.preview_working_edits("b.py", new, lesson_id=lesson)
    question, = query["questions"]
    assert question["options"] == {"use": "run()", "keep": "tick()"}
    assert question["missing_roles"] and not query["patch"]
    result = world.answer_working_edit("b.py", new, query["request_id"], "use")
    assert result["changed"] == [1, 2]
    assert apply(tmp_path, result, new) == "run()\nrun()\n"
    follow = world.preview_working_edits("c.py", new, lesson_id=lesson)
    assert follow["changed"] == [1, 2] and not follow["questions"]


def apply_files(root, reply, originals):
    assert [x["path"] for x in reply["files"]] == list(originals)
    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=root,
                   input=reply["patch"].encode(), timeout=20, check=True)
    actual = {path: (root / path).read_bytes().decode() for path in originals}
    for info in reply["files"]:
        name = info["path"]
        assert info["before"] == hashlib.sha256(originals[name].encode()).hexdigest()
        assert info["after"] == hashlib.sha256(actual[name].encode()).hexdigest()
    return actual


@pytest.mark.parametrize("unit", [None, "call/*"])
def test_one_question_across_files_and_one_cli_patch_after_restart(tmp_path, unit):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    template = "def example():\n    tick()\n"
    originals = {"one/a.py": template, "two/a.py": template, "empty.py": "",
                 "next/a.py": "tick()\r\n", "last.py": "tick()"}
    flags = []
    for name, text in originals.items():
        file = root / name
        file.parent.mkdir(exist_ok=True)
        file.write_bytes(text.encode())
        flags.extend(("--file", name))
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=test@example.org",
                    "-c", "commit.gpgSign=false", "commit", "-qm", "before"], cwd=root, check=True)
    current = dict(originals)
    for name in ("one/a.py", "two/a.py"):
        current[name] = template.replace("tick", "run")
        (root / name).write_bytes(current[name].encode())
    first, second = tmp_path / "asked", tmp_path / "answered"
    extra = ["--unit", unit] if unit else []
    query = cli(root, *flags, "--learn-edits", *extra, "--save-session", first, code=2)
    assert not query["patch"] and query["given"] == ["one/a.py:2", "two/a.py:2"]
    question, = query["questions"]
    assert question["path"] == "next/a.py" and question["line"] == 1
    assert question["covers"] == ["next/a.py:1", "last.py:1"]
    assert question["options"] == {"use": "run()", "keep": "tick()"}
    answer = cli(root, *flags, "--load-session", first, "--answer-edit", str(query["request_id"]), "use",
                 "--save-session", second)
    assert answer["changed"] == ["next/a.py:1", "last.py:1"]
    assert answer["answered_site"] == answer["changed_sites"][0] and not answer["questions"]
    assert all((root / name).read_bytes() == text.encode() for name, text in current.items())
    with closing(WorldAdapter.load(second)) as agent:
        observations = [agent.s.node(ex)["attrs"] for ex in agent.s.nodes("BindingExample")]
        assert {o["source"] for o in observations} == {"one/a.py", "two/a.py", "next/a.py"}
        expected = "next/a.py:call/*:1" if unit else "next/a.py:1"
        assert expected in {o["site"] for o in observations}
        follow = agent.preview_working_edits("later.py", "tick()\n", lesson_id=query["lesson_ids"][0])
        assert follow["changed"] == [1]
    assert apply_files(root, answer, current) == {k: v.replace("tick", "run") for k, v in current.items()}


def test_saved_answer_requires_every_file_in_the_same_order(world):
    old = "def first():\n    tick()\n    tick()\n"
    lesson, = world.preview_working_edits("first.py", old.replace("tick", "run"), parent=old)["lesson_ids"]
    current = {"first/a.py": "tick()\n", "last/a.py": "tick()\n", "blank.py": ""}
    initial = world.preview_working_files(current, lesson_id=lesson)
    assert len(initial["questions"]) == 1 and not initial["patch"]
    request = initial["request_id"]
    for revised in ({**current, "last/a.py": "tick(3)\n"}, dict(reversed(current.items())),
                    {"first/a.py": current["first/a.py"]}, {**current, "spare.py": ""}):
        with pytest.raises(ValueError, match="contents"):
            world.answer_working_files(revised, request, "use")
    assert len(world.s.nodes("BindingExample")) == 2
    result = world.answer_working_files(current, request, "use")
    assert result["changed"] == ["first/a.py:1", "last/a.py:1"]


def test_named_working_positions_and_a_changed_argument_bound_to_the_right_file(world, tmp_path):
    old = {"a.py": "log(a)\nsend(a, 0)\n", "b.py": "send(b, 0)\n", "c.py": "send(x, 1); send(y, 2)\n",
           "d.py": "send(z, 3)\n"}
    current = dict(old)
    current.update({"a.py": "note(a)\npost(0, a)\n", "b.py": "post(0, b)\n"})
    flags = dict(parents=old, unit="call/argument_list", teach_sites=["a.py:2", "b.py:1"],
                 target_sites=["c.py:1:13", "d.py:1"])
    first = world.preview_working_files(current, **flags)
    assert first["other_sites"] == [{"path": "a.py", "line": 1, "column": 1}]
    question, = first["questions"]
    assert question["options"] == {"carry": "post(2, y)", "fixed": "post(0, y)", "keep": "send(y, 2)"}
    assert question["covers"] == first["target_sites"]
    result = world.answer_working_files(current, first["request_id"], "carry")
    assert result["changed_sites"] == question["covers"]
    assert result["other_sites"] == first["other_sites"]
    assert result["answered_site"] == {"path": "c.py", "line": 1, "column": 13}
    for path, text in current.items():
        (tmp_path / path).write_bytes(text.encode())
    assert apply_files(tmp_path, result, current) == {
        **current, "c.py": "send(x, 1); post(2, y)\n", "d.py": "post(3, z)\n"}


def test_reject_unaddressable_sites_and_separate_independent_boundaries(world):
    old = {"one.py": "f(a)\n", "two.py": "f(b)\n"}
    with pytest.raises(ValueError, match="original paths"):
        world.preview_working_files({"one.py": "g(a)\n"}, parents=old)
    for unit, match in [(None, "lines"), ("call/*", "number of syntax units")]:
        with pytest.raises(ValueError, match=match):
            world.preview_working_files({"one.py": "", "two.py": "g(a)\ng(b)\n"}, parents=old, unit=unit)
    for source in ({}, {f"a{n}.py": "" for n in range(17)}, {"a.py": "", "../two.py": ""},
                   {"one.py": "a()\n", "two.py": "b("}):
        with pytest.raises(ValueError):
            world.preview_working_files(source, parents=source)
    current = {"one.py": "g(a)\n", "two.py": "f(b)\n"}
    for option in (dict(keep_lines=[1]), dict(keep_lines=["one.py:1"]), dict(teach_sites=["1"]),
                   dict(target_sites=["1"]), dict(target_sites=["absent.py:1"]),
                   dict(target_sites=["two.py:1", "two.py:1:1"])):
        with pytest.raises(ValueError):
            world.preview_working_files(current, parents=old, **option)
    assert not world.s.nodes("BindingPractice")


def test_protected_working_line_and_disagreement_across_two_files(world):
    before = "f(a)\nf(b)\n"
    lessons = [world.preview_working_edits("ref.py", before.replace("f(", name + "("), parent=before,
                                          unit="call/*")["lesson_ids"][0] for name in ("g", "h")]
    sources = {"a.py": "f(c)\n", "b.py": "f(d)\n"}
    dispute = world.preview_working_files(sources, lesson_ids=lessons)
    assert not dispute["patch"]
    assert [q["path"] for q in dispute["questions"]] == list(sources)
    for question in dispute["questions"]:
        assert {claim["lesson"] for claim in question["claims"]} == set(lessons)
    safe = world.preview_working_files(sources, lesson_id=lessons[0], keep_lines=["b.py:1"])
    assert safe["changed"] == ["a.py:1"] and "b.py" not in safe["patch"]
    assert safe["kept"] == ["b.py:1"]


@pytest.mark.parametrize("unit", [None, "call/argument_list"])
def test_one_working_change_and_one_choice_can_teach_across_two_restarts(tmp_path, unit):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    originals = {"old.py": "f(1, 2)\n", "next.py": "f(3, 4)\nf(5, 6)\nf(7, 8)\n"}
    for path, data in originals.items():
        (root / path).write_text(data)
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=test@example.org",
                    "-c", "commit.gpgSign=false", "commit", "-qm", "before"], cwd=root, check=True)
    current = {**originals, "old.py": "g(2, 1)\n"}
    (root / "old.py").write_text(current["old.py"])
    first, second = tmp_path / "one", tmp_path / "two"
    files = ["--file", "old.py", "--file", "next.py"]
    extra = ["--unit", unit] if unit else []
    initial = cli(root, *files, "--learn-edits", *extra, "--target-site", "next.py:2",
                  "--target-site", "next.py:3", "--save-session", first, code=2)
    assert initial["given"] == ["old.py:1"] and not initial["patch"]
    question, = initial["questions"]
    assert question["trial"] and question["path"] == "next.py" and question["line"] == 2
    assert question["options"] == {"use": "g(6, 5)", "keep": "f(5, 6)"}
    assert question["covers"] == initial["target_sites"]
    approved = cli(root, *files, "--load-session", first, "--answer-edit", str(initial["request_id"]),
                   "use", "--save-session", second)
    assert approved["answered_site"] == approved["changed_sites"][0]
    assert approved["changed"] == ["next.py:2", "next.py:3"]
    (root / "later.py").write_text("f(9, 10)\n")
    preview = cli(root, "--file", "later.py", "--load-session", second, "--recall-edits",
                  str(initial["lesson_ids"][0]))
    assert "+g(10, 9)" in preview["patch"]
    assert (root / "later.py").read_text() == "f(9, 10)\n"
    assert apply_files(root, approved, current) == {**current, "next.py": "f(3, 4)\ng(6, 5)\ng(8, 7)\n"}


def test_rename_across_layouts_respects_both_local_bindings_and_behaviour(world, tmp_path):
    source = (
        'class Figure:\n'
        '    pass\n'
        '\n'
        'items: list[Figure] = []\n'
        'thing = Figure()\n'
        '\n'
        'def label(Figure):\n'
        '    return Figure + 1\n'
        '\n'
        'word = "Figure"\n'
    )
    working = source.replace("class Figure:", "class Subject:")
    initial = world.preview_working_edits("x.py", working, parent=source)
    assert not initial["patch"]
    question, *rest = initial["questions"]
    assert question["moved"] and question["options"]["use"] == "items: list[Subject] = []"
    assert question["covers"] == [{"line": 4}, {"line": 5}]
    assert rest == [{"line": i, "exception": "reserved"} for i in (7, 8)]
    reply = world.answer_working_edit("x.py", working, initial["request_id"], "use")
    assert reply["changed"] == [4, 5] and reply["questions"] == rest
    actual = apply(tmp_path, reply, working)
    assert actual == source.replace("Figure", "Subject", 3)
    world.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as restored:
        later = restored.preview_working_edits("y.py", source, lesson_id=reply["lesson_ids"][0])
        assert later["changed"] == [1, 4, 5] and later["questions"] == rest
        assert apply(tmp_path, later, source) == actual

        capture = "def capture(Subject):\n    return Figure()\n"
        blocked = restored.preview_working_edits("z.py", capture, lesson_id=reply["lesson_ids"][0])
        assert not blocked["patch"] and blocked["questions"] == [{"line": 2, "exception": "reserved"}]

    # Exercise the generated code. A blind rename would break the keyword call.
    checks = ('assert type(thing) is Subject\n'
              'assert label(Figure=41) == 42 and word == "Figure"\n')
    subprocess.run([sys.executable, "-I", "-c", actual + checks], timeout=10, check=True)


def test_enclosing_python_symbols_include_local_assignments_and_closures():
    source = ("def parent():\n    value = 3\n    def child():\n        return value\n    return child\n"
              "def other(value):\n    return value\n")
    rows = code_practice.lines(source, "python")
    assert rows[3].reserved == {"value", "child"} and rows[6].reserved == {"value"}
    assert not code_practice.lines("let a = 3;\n", "javascript")[0].reserved


def test_many_local_names_do_not_invalidate_a_saved_question_or_justify_losing_a_local_call(world, tmp_path):
    source = ("def outer(alpha, beta, gamma, delta, epsilon, zeta, eta, theta, iota, kappa):\n"
              "    before(alpha, beta)\n    before(gamma, delta)\n    before(iota, kappa)\n")
    working = source.replace("before(alpha, beta)", "after(beta, alpha)")
    unit = "call/argument_list"
    query = world.preview_working_edits("batch.py", working, parent=source, unit=unit)
    assert query["questions"][0]["options"]["use"] == "after(delta, gamma)"
    world.save(tmp_path / "several")
    with closing(WorldAdapter.load(tmp_path / "several")) as saved:
        result = saved.answer_working_edit("batch.py", working, query["request_id"], "use")
        assert result["changed"] == [3, 4] and "+    after(kappa, iota)" in result["patch"]
    for name in ("before", "after"):
        original, revised = [text.replace("def outer(", f"def outer({name}, ") for text in (source, working)]
        held = world.preview_working_edits("other.py", revised, parent=original, unit=unit)
        assert not held["patch"] and held["questions"]
        assert all(q.get("exception") == "reserved" for q in held["questions"])


def test_a_new_option_needs_a_different_change_at_its_destination(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    old = ("def send(parcel):\n    return post(parcel)\n"
           "def wrap(box):\n    return deliver(box)\n")
    app = ("def display(view, fast=False):\n    return view, fast\n"
           "def run(view):\n    return display(view)\n"
           "def other(view):\n    return display(view)\n")
    (root / "examples.py").write_text(old)
    (root / "app.py").write_text(app)
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=test@example.org",
                    "-c", "commit.gpgSign=false", "commit", "-qm", "before"], cwd=root, check=True)
    training = ("def send(parcel, silent=False):\n    return post(parcel, silent=silent)\n"
                "def wrap(box, fragile=False):\n    return deliver(box, fragile=fragile)\n")
    (root / "examples.py").write_text(training)
    state = tmp_path / "taught"
    first = cli(root, "--file", "examples.py", "--learn-edits", "--teach-pair", "1", "2",
                "--teach-pair", "3", "4", "--save-session", state)
    assert first["method"] == "linked" and not first["patch"]
    assert first["teach_pairs"] == [["examples.py:1", "examples.py:2"], ["examples.py:3", "examples.py:4"]]
    lesson, = first["lesson_ids"]
    with closing(WorldAdapter.load(state)) as agent:
        assert len(agent.s.nodes("BindingExample")) == 2
    current = app.replace("def run(view)", "def run(view, fast=False)")
    (root / "app.py").write_text(current)
    opts = ["--file", "app.py", "--load-session", state, "--learn-edits",
            "--lesson", str(lesson), "--follow-site", "3"]
    ask_first = cli(root, *opts, code=2)
    assert ask_first["questions"] == [{"candidates": [{"line": 4}, {"line": 6}]}]
    assert not ask_first["patch"] and ask_first["given"] == [3]
    reply = cli(root, *opts, "--target-site", "4")
    assert reply["changed"] == [4] and reply["follow_site"] == "app.py:3"
    automatic = ["--file", "app.py", "--load-session", state, "--learn-edits", "--follow-site", "3"]
    candidates = cli(root, *automatic, code=2)
    assert candidates["questions"] == ask_first["questions"] and candidates["lesson_ids"] == [lesson]
    session = tmp_path / "reuse"
    recalled = cli(root, *automatic, "--target-site", "4", "--save-session", session)
    assert recalled["patch"] == reply["patch"] and recalled["lesson_ids"] == [lesson]
    with closing(WorldAdapter.load(session)) as agent:
        assert len(agent.s.nodes("BindingPractice")) == 1 and len(agent.s.nodes("BindingExample")) == 2
    assert (root / "app.py").read_text() == current
    patched = apply(tmp_path, reply, current)
    assert patched == current.replace("display(view)", "display(view, fast=fast)", 1)
    checks = ('assert run(7) == other(7) == (7, False)\n'
              'assert run(7, fast=True) == (7, True)\n')
    for source, code in [(current, 1), (patched, 0)]:
        result = subprocess.run([sys.executable, "-I", "-c", source + checks], timeout=10, capture_output=True)
        assert result.returncode == code, result.stderr
        if code:
            assert b"AssertionError" in result.stderr
    (root / "app.py").write_text(patched)
    repeated = cli(root, *opts, code=2)
    assert not repeated["patch"] and repeated["other_sites"] == [{"line": 4}]
    assert repeated["questions"] == [{"candidates": [{"line": 6}]}]


def test_linked_changes_preserve_direction_across_paths_and_protect_a_second_target(world, tmp_path):
    old = {"output.js": "out(a)\nout(b)\nout(c)\nout(d)\n",
           "input.js": "route(a)\nroute(b)\nroute(c)\n"}
    working = {"output.js": "out(a, x)\nout(b, y)\nout(c)\nout(d)\n",
               "input.js": "route(a, x)\nroute(b, y)\nroute(c, z)\n"}
    opts = dict(parents=old, teach_pairs=[("input.js:1", "output.js:1"), ("input.js:2", "output.js:2")],
                follow_site="input.js:3", target_sites=["output.js:3"])
    reply = world.preview_working_files(working, **opts)
    assert reply["changed"] == ["output.js:3"] and not reply["questions"]
    for path, text in working.items():
        (tmp_path / path).write_text(text)
    assert apply_files(tmp_path, reply, working) == {**working, "output.js": working["output.js"].replace(
        "out(c)", "out(c, z)")}
    wrong_direction = world.preview_working_files(working, **{**opts, "teach_pairs": [
        ("output.js:1", "input.js:1"), ("output.js:2", "input.js:2")]})
    assert not wrong_direction["patch"] and wrong_direction["pattern"] == "unmatched_change"
    other = world.preview_working_files(working, **{**opts, "target_sites": ["output.js:4"]})
    assert not other["patch"]


def test_pair_and_trigger_coordinates_are_disjoint_and_lesson_modes_cannot_mix(world):
    old = "f(a)\nf(b)\ng(c)\ng(d)\n"
    working = "f(a, p)\nf(b, q)\ng(c, p)\ng(d)\n"
    for opts in (dict(teach_pairs=[("1", "1")]), dict(teach_pairs=[("1", "3")], follow_site="1"),
                 dict(teach_pairs=[("3", "4")]), dict(teach_pairs=[("2", "3")], follow_site="4"),
                 dict(follow_site="1", keep_lines=[4]), dict(teach_pairs=[("1", "3")], teach_sites=["1"]),
                 dict(teach_pairs=[("1", "3")], target_sites=["4"])):
        with pytest.raises(ValueError):
            world.preview_working_edits("one.py", working, parent=old, **opts)
    miss = world.preview_working_edits("one.py", working, parent=old, follow_site="1")
    assert miss["pattern"] == "no_matching_lesson" and not miss["patch"] and not miss["lesson_ids"]
    assert not world.s.nodes("BindingPractice")
    regular = world.preview_working_edits("one.py", working, parent=old)
    paired = world.preview_working_edits("one.py", working, parent=old, teach_pairs=[("1", "3")])
    assert paired["pattern"] == "need_distinct_examples"
    with pytest.raises(ValueError, match="paired lesson"):
        world.preview_working_edits("one.py", working, lesson_id=paired["lesson_ids"][0])
    with pytest.raises(ValueError, match="paired lesson"):
        world.preview_working_edits("one.py", working, parent=old, follow_site="2", lesson_id=regular["lesson_ids"][0])


def test_linked_values_cross_syntax_roles_only_when_the_new_fields_round_trip(world):
    old = ('read("one")\nsend(1)\nread("two")\nsend(2)\nread("three")\nsend(3)\n')
    current = ('read("one", "here")\nsend(1, here)\nread("two", "there")\nsend(2, there)\n'
               'read("three", "everywhere")\nsend(3)\n')
    args = dict(parent=old, teach_pairs=[("1", "2"), ("3", "4")], follow_site="5", target_sites=["6"])
    result = world.preview_working_edits("name.py", current, **args)
    assert result["changed"] == [6] and "+send(3, everywhere)" in result["patch"]
    # A sum would still parse in the argument but it is not an identifier.
    with pytest.raises(ValueError, match="syntax boundary"):
        world.preview_working_edits("sum.py", current.replace("everywhere", "a + b"), **args)


def test_paired_js_does_not_guess_unseen_fixed_names(world):
    src = "route(a)\nout(a)\nroute(b)\nout(b)\nmove(c)\nsave(c)\n"
    current = "route(a, x)\nout(a, x)\nroute(b, y)\nout(b, y)\nmove(c, z)\nsave(c)\n"
    args = dict(parent=src, teach_pairs=[("1", "2"), ("3", "4")], follow_site="5", target_sites=["6"])
    answer = world.preview_working_edits("a.js", current, **args)
    assert not answer["patch"] and answer["pattern"] == "unmatched_change"
    args["parent"] = src.replace("move(", "route(")
    reply = world.preview_working_edits("a.js", current.replace("move(", "route("), **args)
    assert reply["pattern"] == "supported" and not reply["patch"]


def test_recalled_follow_up_edits_can_agree_on_a_site_and_disagree_on_a_patch(world):
    old = "start(a)\nfinish(a)\nstart(b)\nfinish(b)\n"
    training = "start(a, red)\nfinish(a, red)\nstart(b, blue)\nfinish(b, blue)\n"
    ids = []
    for name in ("", "tone="):
        example = training.replace("finish(a, ", "finish(a, " + name).replace("finish(b, ", "finish(b, " + name)
        lesson = world.preview_working_edits("pair.py", example, parent=old, teach_pairs=[("1", "2"), ("3", "4")])
        ids.extend(lesson["lesson_ids"])
    case = dict(path="apply.py", working="start(c, grey)\nfinish(c)\nfinish(d)\n",
                parent="start(c)\nfinish(c)\nfinish(d)\n", follow_site="1")
    assert world.preview_working_edits(**case)["questions"] == [{"candidates": [{"line": 2}]}]
    disputed = world.preview_working_edits(**case, target_sites=["2"])
    assert disputed["lesson_ids"] == ids and not disputed["patch"]
    question, = disputed["questions"]
    assert question["line"] == 2
    assert {claim["lesson"]: claim["output"] for claim in question["claims"]} == {
        ids[0]: "finish(c, grey)", ids[1]: "finish(c, tone=grey)"}
    chosen = world.preview_working_edits(**case, target_sites=["2"], lesson_id=ids[1])
    assert chosen["changed"] == [2] and "+finish(c, tone=grey)" in chosen["patch"]


def show_join(world):
    parent = ("('Cat',)\n('Cat', 'walnut oak')\n('Dog',)\n('Dog', 'iron lead')\n")
    changed = ("('Cat', 'elm')\n('Cat', 'walnut oak elm')\n('Dog', 'zinc')\n('Dog', 'iron lead zinc')\n")
    return world.preview_working_edits("sample.py", changed, parent=parent, unit="tuple/*",
                                       teach_pairs=[("1", "2"), ("3", "4")])


def test_supplied_value_extends_the_named_record_and_preserves_its_neighbours(world, tmp_path):
    example = show_join(world)
    rows = "days = [('Wed', 'pink red'), ('Sat', 'yellow tan')]\n"
    original = {"keys.py": "('Sat',)\n", "index.py": rows}
    sources = {**original, "keys.py": "('Sat', 'café')\n"}
    args = dict(unit="tuple/*", parents=original, follow_site="keys.py:1")
    result = world.preview_working_files(sources, **args)
    assert result["lesson_ids"] == example["lesson_ids"] and not result["patch"]
    column = rows.index("('Sat'") + 1
    assert result["questions"] == [{"candidates": [dict(path="index.py", line=1, column=column)]}]
    wrong = world.preview_working_files(sources, **args, target_sites=["index.py:1:9"])
    assert not wrong["patch"]
    preview = world.preview_working_files(sources, **args, target_sites=[f"index.py:1:{column}"])
    for path, value in sources.items():
        (tmp_path / path).write_text(value)
    assert apply_files(tmp_path, preview, sources) == {**sources, "index.py": rows.replace("tan", "tan café")}


def test_a_supplied_label_cannot_close_a_quoted_target_field(world):
    old = '("Cat",)\n(\'Cat\', \'oak\')\n("Dog",)\n(\'Dog\', \'iron\')\n'
    changed = '("Cat", "elm")\n(\'Cat\', \'oak elm\')\n("Dog", "zinc")\n(\'Dog\', \'iron zinc\')\n'
    known = world.preview_working_edits("words.py", changed, parent=old, unit="tuple/*",
                                        teach_pairs=[("1", "2"), ("3", "4")])
    assert known["pattern"] == "supported"
    instructions = dict(parent='("Sat",)\n(\'Sat\', \'yellow tan\')\n',
                        unit="tuple/*", follow_site="1", target_sites=["2"])

    def preview(label):
        return world.preview_working_edits("words.py", f'("Sat", "{label}")\n(\'Sat\', \'yellow tan\')\n',
                                           **instructions)

    assert preview("pink")["changed"] == [2]
    for label in ("can't", "a' + 'b"):
        with pytest.raises(ValueError, match="proposal"):
            preview(label)


def test_changed_keys_find_two_rows_in_another_file_after_restart(world, tmp_path):
    import ast

    lesson = show_join(world)
    checkpoint = tmp_path / "labels"
    world.save(checkpoint)
    root = tmp_path / "repo"
    root.mkdir()
    before = "('Wed',)\n('Sat',)\n"
    table = "[('Sat', 'green'),\n ('Thu', 'blue'),\n ('Wed', 'pink')]\n"
    (root / "list.py").write_text(before)
    (root / "days.py").write_text(table)
    for args in [["init", "-q"], ["add", "."], ["commit", "-qm", "sample"]]:
        subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.org",
                        "-c", "commit.gpgSign=false", *args], cwd=root, check=True)
    opts = ["--learn-edits", "--file", "list.py", "--file", "days.py", "--unit", "tuple/*",
            "--follow-keys", "--load-session", checkpoint]

    (root / "list.py").write_text("('Wed', 'plum')\n('Fri', 'mint')\n")
    miss = cli(root, *opts, code=2)
    assert not miss["patch"] and miss["pattern"] == "unresolved_changes"
    assert miss["links"][1]["reason"] == "no_matching_lesson"

    wanted = "('Wed', 'plum')\n('Sat', 'mint')\n"
    (root / "list.py").write_text(wanted)
    saved = tmp_path / "result"
    result = cli(root, *opts, "--save-session", saved)
    assert result["changed"] == ["days.py:3", "days.py:1"]
    assert result["method"] == "keyed" and result["lesson_ids"] == lesson["lesson_ids"]
    assert [(entry["source"]["line"], entry["sites"][0]["line"]) for entry in result["links"]] == [(1, 3), (2, 1)]
    assert (root / "days.py").read_text() == table
    actual = apply_files(root, result, {"list.py": wanted, "days.py": table})
    assert ast.literal_eval(actual["days.py"]) == [("Sat", "green mint"), ("Thu", "blue"), ("Wed", "pink plum")]
    assert actual["list.py"] == wanted
    with closing(WorldAdapter.load(saved)) as restored:
        batch, = restored.s.nodes("BindingBatch")
        assert restored.s.node(batch)["attrs"]["outcome"] == "preview"
        assert len(restored.s.neighbours(batch, "checks_binding")) == 2


def test_key_search_refuses_implicit_teaching_and_an_ambiguous_row(world):
    lesson, = show_join(world)["lesson_ids"]
    source = "('Wed',)\n('Sat',)\n('Wed', 'pink')\n('Thu', 'brown')\n('Sat', 'green')\n('Wed', 'red')\n"
    work = source.replace("('Wed',)", "('Wed', 'sun')").replace("('Sat',)", "('Sat', 'snow')")
    args = dict(parent=source, unit="tuple/*", follow_keys=True)
    result = world.preview_working_edits("new.py", work, **args)
    assert not result["patch"] and result["links"][0]["reason"] == "multiple_destinations"
    assert result["links"][1]["reason"] == "ready"
    for extra in [dict(lesson_id=lesson), dict(lesson_ids=[lesson]), dict(keep_lines=[3]), dict(target_sites=["3"]),
                  dict(follow_site="1"), dict(teach_pairs=[("1", "2")]), dict(teach_sites=["1"])]:
        with pytest.raises(ValueError):
            world.preview_working_edits("new.py", work, **args, **extra)
    assert len(world.s.nodes("BindingExample")) == 2


def taught_sequence(world):
    old = "def one():\n    request(a)\n    flush(b)\ndef two():\n    request(c)\n    flush(d)\n"
    new = "def one():\n    send(b, a)\ndef two():\n    send(d, c)\n"
    return world.preview_working_edits("example.py", new, parent=old, unit="block/*")["lesson_ids"][0]


def test_a_short_lesson_replaces_exactly_two_sibling_statements_in_a_larger_body(world, tmp_path):
    lesson = taught_sequence(world)
    state = tmp_path / "sequence"
    world.save(state)
    work = tmp_path / "app"
    work.mkdir()
    target = ("def run(p, q):\n    begin()\n    request(p)\n    flush(q)\n    end()\n"
              "def skip(p):\n    begin()\n    request(p)\n    end()\n")
    (work / "app.py").write_text(target)
    opts = ["--file", "app.py", "--load-session", state, "--recall-edits", str(lesson)]
    assert not cli(work, *opts)["patch"]
    prompt = cli(work, *opts, "--within", code=2)
    assert prompt["windows"] == [dict(line=2, column=5, first=3, last=4)]
    assert prompt["questions"] == [{"candidates": [{"line": 2, "column": 5}]}] and not prompt["patch"]
    assert not cli(work, *opts, "--within", "--target-site", "7")["patch"]
    preview = cli(work, *opts, "--within", "--target-site", "2:5")
    assert preview["changed"] == [2] and preview["windows"] == prompt["windows"]
    assert (work / "app.py").read_text() == target
    generated = apply(tmp_path, preview, target)
    assert generated == target.replace("request(p)\n    flush(q)", "send(q, p)")
    (work / "app.py").write_text(generated)
    assert not cli(work, *opts, "--within")["windows"]
    checks = """
trace = []
def request(x): trace.append(('request', x))
def flush(y): trace.append(('flush', y))
def send(y, x): trace.append(('send', y, x))
def begin(): trace.append('open')
def end(): trace.append('close')
run(11, 3)
skip(8)
assert trace == ['open', ('send', 3, 11), 'close', 'open', ('request', 8), 'close']
"""
    for script, expected in [(target, 1), (generated, 0)]:
        result = subprocess.run([sys.executable, "-I", "-c", script + checks], capture_output=True, timeout=10)
        assert result.returncode == expected
        if expected:
            assert b"AssertionError" in result.stderr


def test_confirming_a_block_cannot_cross_a_statement_or_resolve_two_matches(world):
    lesson = taught_sequence(world)
    args = dict(within=True, lesson_id=lesson, target_sites=["2"])

    def preview(body):
        return world.preview_working_edits("batch.py", "def f():\n" + body, **args)

    nested = preview("    if active:\n        request(k)\n        flush(l)\n    end()\n")
    crossing = preview("    if active:\n        request(k)\n    flush(l)\n    end()\n")
    overlapping = preview("    request(k)\n    flush(l)\n    request(x)\n    flush(y)\n")
    exists = preview("    request(k)\n    flush(l)\n    send(l, k)\n")
    for result in (nested, crossing, overlapping, exists):
        assert not result["patch"]
    assert len(overlapping["questions"][0]["sites"]) == 2
    assert preview("    request(k)\n    flush(l)\n    end()\n")["patch"]
    assert preview("    start()\n    request(k)\n    flush(l)\n")["patch"]


def test_a_block_replacement_preserves_local_roles_and_future_uses(world):
    lesson = taught_sequence(world)
    args = dict(within=True, lesson_id=lesson, target_sites=["2"])
    local = world.preview_working_edits("app.py", "def f(send):\n    start()\n    request(k)\n    flush(l)\n", **args)
    assert not local["patch"] and local["questions"][0]["exception"] == "reserved"

    original = "def a():\n    tmp = read(x)\n    store(tmp)\ndef b():\n    tmp = read(y)\n    store(tmp)\n"
    changed = "def a():\n    write(x)\ndef b():\n    write(y)\n"
    given = world.preview_working_edits("store.py", changed, parent=original, unit="block/*")
    args["lesson_id"], = given["lesson_ids"]
    start = "def record():\n    tmp = read(z)\n    store(tmp)\n"
    used = world.preview_working_edits("next.py", start + "    return tmp\n", **args)
    assert not used["patch"] and used["questions"][0]["exception"] == "reserved"
    free = world.preview_working_edits("next.py", start + "    return 2\n", **args)
    assert free["patch"]


def test_inner_search_requires_one_recalled_terminal_lesson_and_verifies_the_result_groups(world, monkeypatch):
    from domains import binding_transfer
    lesson = taught_sequence(world)
    src = "def work():\n    request(x)\n    flush(y)\n    finish()\n"
    parent = src.replace("work", "done")
    single = world.preview_working_edits("work.py", src, parent=parent, within=True)
    assert single["status"] == "needs_clarification" and single["pattern"] == "need_unit"
    assert not single["lesson_ids"] and not single["patch"]
    for opts in [dict(parent=parent, unit="function_definition"), dict(lesson_id=lesson, keep_lines=[2]),
                 dict(lesson_ids=[lesson, taught_sequence(world)])]:
        with pytest.raises(ValueError, match="terminal"):
            world.preview_working_edits("work.py", src, within=True, **opts)
    original = binding_transfer.request

    def distorted(*args, **kwargs):
        req = original(*args, **kwargs)
        windows = world.s.node(req)["attrs"]["windows"]
        windows[0]["window"]["groups"] = []
        world.s.set_attr(req, "windows", windows)
        return req

    monkeypatch.setattr(binding_transfer, "request", distorted)
    with pytest.raises(ValueError, match="surrounding groups"):
        world.preview_working_edits("work.py", src, within=True, lesson_id=lesson, target_sites=["2"])


def test_the_question_uses_the_widest_part_common_to_a_call_and_a_loop(world, tmp_path):
    source = ("assert measure(report.lines) >= required\n"
              "assert len(items) + measure(report.lines) < budget\n"
              "for line in report.lines:\n    write(line)\n"
              "for item in other.lines:\n    skip(item)\n")
    edited = source.replace("report.lines", "report.rows", 1)
    first = world.preview_working_edits("doc.py", edited, parent=source)
    assert not first["patch"]
    # The second line has two possible explanations. Line 3 can
    # distinguish the attribute from the whole measure(...) call.
    assert first["questions"] == [
        dict(line=3, group="attribute", trial=True, covers=[{"line": 2}, {"line": 3}],
             options={"use": "for line in report.rows:", "keep": "for line in report.lines:"})]
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as saved:
        answer = saved.answer_working_edit("doc.py", edited, first["request_id"], "use")
        saved.save(tmp_path / "confirmed")
    assert apply(tmp_path, answer, edited) == source.replace("report.lines", "report.rows")
    with closing(WorldAdapter.load(tmp_path / "confirmed")) as taught:
        target = "other = report.lines + inventory.lines\n"
        reply = taught.preview_working_edits("other.py", target, lesson_id=first["lesson_ids"][0])
        assert apply(tmp_path, reply, target) == "other = report.rows + inventory.lines\n"


def test_question_prefers_a_complete_pair_over_a_different_key_at_the_same_offset(world, tmp_path):
    source = '{"count": 2}\n{"other": 2, "count": 2}\n{"count": 2, "y":4}\n{"y": 2}\n'
    edited = source.replace("2", "3", 1)
    prompt = world.preview_working_edits("doc.py", edited, parent=source)
    question, = prompt["questions"]
    assert question["group"] == "pair" and question["covers"] == [{"line": 2}, {"line": 3}]
    assert question["options"]["use"] == '{"other": 2, "count": 3}'
    answer = world.answer_working_edit("doc.py", edited, prompt["request_id"], "use")
    assert apply(tmp_path, answer, edited) == source.replace('"count": 2', '"count": 3')


def test_a_longer_call_cannot_take_a_local_name_from_the_recipient(world, tmp_path):
    source = "result = [price(x)]\ncall(price(x), 1)\nother(price(x))\n"
    edited = source.replace("price(x)", "price(x, fee)", 1)
    first = world.preview_working_edits("doc.py", edited, parent=source)
    assert first["questions"][0]["group"] == "call"
    answer = world.answer_working_edit("doc.py", edited, first["request_id"], "use")
    assert apply(tmp_path, answer, edited) == source.replace("price(x)", "price(x, fee)")
    code = "def f(x, fee):\n    use(price(x),1)\n"
    query = world.preview_working_edits("bill.py", code, lesson_id=first["lesson_ids"][0])
    assert not query["patch"] and query["questions"] == [{"line": 2, "exception": "reserved"}]
    source = "def first(x):\n    price(x)\n" + code
    reply = world.preview_working_edits("join.py", source.replace("price(x)", "price(x, fee)", 1), parent=source)
    assert not reply["patch"] and reply["questions"] == [{"line": 4, "exception": "reserved"}]


def test_grouped_edit_must_survive_precedence_at_teaching_and_recall(world, tmp_path):
    before = "basis = a * b\nconsume(a * b)\nwrap(1, a * b)\n"
    edited = before.replace("*", "+", 1)
    bad = "left = 5 - a * b\n"
    good = "right = 5 - (a * b)\n"
    with pytest.raises(ValueError, match="lost its named group"):
        world.preview_working_edits("bad.py", edited.splitlines(True)[0] + bad,
                                    parent=before.splitlines(True)[0] + bad)

    def teach(name):
        prompt = world.preview_working_edits(name, edited, parent=before)
        assert prompt["questions"][0]["group"] == "binary_operator"
        answer = world.answer_working_edit(name, edited, prompt["request_id"], "use")
        assert answer["changed"] == [2, 3]
        return answer["lesson_ids"][0]

    a = teach("one.py")
    b = teach("two.py")
    for selection in ({"lesson_id": a}, {"lesson_ids": [a, b]}):
        # After the spelling change, 5 - a + b would be (5 - a) + b.
        with pytest.raises(ValueError, match="lost its named group"):
            world.preview_working_edits("math.py", bad, **selection)
        proposal = world.preview_working_edits("math.py", good, **selection)
        assert apply(tmp_path, proposal, good) == "right = 5 - (a + b)\n"


@pytest.mark.parametrize("old,new", [("lib.parse", "read"), ("read", "lib.parse")])
def test_change_the_function_only_in_call_position_after_restart(world, tmp_path, old, new):
    source = (f"def collect(x, y):\n    first = {old}(x)\n    second = {old}(y)\n"
              f"    return first + second + sum([{old}(x, y)])\n"
              f"stored = {old}\n# {old}(z)\ntext = '{old}(z)'\n")
    working = source.replace(old, new, 1)
    path = "table.py"
    first = world.preview_working_edits(path, working, parent=source)
    assert not first["patch"]
    trial, = first["questions"]
    assert trial["group"] == "call.function" and trial["covers"] == [{"line": 3}, {"line": 4}]
    world.save(tmp_path / "review")
    with closing(WorldAdapter.load(tmp_path / "review")) as reviewing:
        lesson, = first["lesson_ids"]
        result = reviewing.answer_working_edit(path, working, first["request_id"], "use")
        assert result["changed"] == [3, 4] and not result["questions"]
        actual = apply(tmp_path, result, working)
        assert actual == source.replace(old, new, 3)
        # Exercise the authored fixture independently of the graph.
        a, b = (lambda *items: sum(items) + 1), (lambda *items: sum(items) - 1)
        from types import SimpleNamespace
        scope = {"lib": SimpleNamespace(parse=a), "read": b}
        exec(actual, scope)
        assert scope["stored"] is (b if old == "read" else a)
        assert scope["collect"](2, 5) == (17 if new == "lib.parse" else 11)
        reviewing.save(tmp_path / "approved")
    with closing(WorldAdapter.load(tmp_path / "approved")) as restored:
        other = f"out = convert({old}(page, name, bias=2))\nexternal = {old}\n"
        proposal = restored.preview_working_edits("more.py", other, lesson_id=lesson)
        assert proposal["changed"] == [1]
        assert apply(tmp_path, proposal, other) == other.replace(old, new, 1)
        for binding in ("lib", "read"):
            shadow = f"def wrapper({binding}):\n    return {old}(1)\n"
            blocked = restored.preview_working_edits("other.py", shadow, lesson_id=lesson)
            assert not blocked["patch"] and blocked["questions"] == [{"line": 2, "exception": "reserved"}]
        twice = f"both = ({old}(x), {old}(y))\n"
        ambiguous = restored.preview_working_edits("next.py", twice, lesson_id=lesson)
        assert not ambiguous["patch"] and len(ambiguous["questions"][0]["sites"]) == 2


def test_the_replacement_must_fill_the_same_field_on_both_sides_of_an_edit(world):
    text = "x + a\nuse(y + a)\nappend(4, z + a)\n"
    edited = text.replace("a", "b * c", 1)
    # In x + b * c the right operand is b * c. In x * b * c it is c.
    invalid = "use(x * a)\n"
    with pytest.raises(ValueError, match="lost its named group"):
        world.preview_working_edits("study.py", "x + b * c\n" + invalid, parent="x + a\n" + invalid)
    query = world.preview_working_edits("study.py", edited, parent=text)
    assert query["questions"][0]["group"] == "binary_operator.right"
    answer = world.answer_working_edit("study.py", edited, query["request_id"], "use")
    assert answer["changed"] == [2, 3]
    with pytest.raises(ValueError, match="lost its named group"):
        world.preview_working_edits("later.py", invalid, lesson_id=answer["lesson_ids"][0])


@pytest.mark.parametrize("path", ["app.py", "app.js"])
@pytest.mark.parametrize("second", ["b = lib.parse(y)", "handle(lib.parse(y))"])
def test_two_demonstrations_support_a_complete_field_only(world, tmp_path, path, second):
    shown = f"a = lib.parse(x)\n{second}\n"
    free = "process(lib.parse(s, t))\n"
    other = "callback = lib.parse\nkeep(lib.parse)\nextra.lib.parse(z)\n"
    original = shown + free + other
    working = shown.replace("lib.parse", "read") + free + other
    answer = world.preview_working_edits(path, working, parent=original)
    assert answer["method"] == "span" and answer["changed"] == [3]
    assert apply(tmp_path, answer, working) == working.replace("lib.parse", "read", 1)
    world.save(tmp_path / "session")
    with closing(WorldAdapter.load(tmp_path / "session")) as agent:
        future = "print(lib.parse(run(k)))\n" + other
        result = agent.preview_working_edits(path, future, lesson_id=answer["lesson_ids"][0])
        assert result["changed"] == [1]


@pytest.mark.parametrize("second", [
    "callback = lib.parse", "cb = (lib.parse)", "handle(fn=lib.parse)", "b = other.lib.parse(y)",
])
def test_disagreement_about_an_enclosing_field_cannot_fall_back_to_a_text_edit(world, second):
    shown = f"a = lib.parse(x)\n{second}\n"
    more = "use(lib.parse(s, t))\nextra.lib.parse(z)\n"
    answer = world.preview_working_edits("app.py", shown.replace("lib.parse", "read") + more,
                                         parent=shown + more)
    assert not answer["patch"] and answer["pattern"] == "need_common_role"
    assert answer["status"] == "needs_clarification"


def test_select_disjoint_fields_including_calls_inside_other_arguments():
    text = "π = render(pkg.make(a),read(b), maker()())\n"
    rows = code_practice.units(text, "python", "call.function")
    assert [(r.column, "".join(value for _, value in r.fields)) for r in rows] == [
        (6, "render"), (13, "pkg.make"), (25, "read"), (34, "maker()")]
    assert "".join(r.render(r.fields) for r in rows) == text
    # A field may exist elsewhere in the grammar but have no occurrences here.
    missing, = code_practice.units(text, "python", "call.condition")
    assert not missing.fields and missing.render([]) == text
    for invalid in ("call..function", "call.function.name", ".function", "call.",
                    "invalid.function", "call.nonexistent", "call.function/argument_list.value"):
        with pytest.raises(ValueError):
            code_practice.units(text, "python", invalid)


def test_learn_method_bodies_inside_a_class_and_confirm_one_field_after_reload(world, tmp_path):
    unit = "function_definition.body/*"
    source = ("class Reader:\n    def one(self):\n        read(a)\n"
              "    def two(self):\n        read(b)\n")
    rows = code_practice.units(source, "python", unit)
    assert [(row.line, row.column) for row in rows] == [(3, 9), (5, 9)]
    assert "function_definition two" in rows[1].context and "self" in rows[1].reserved
    assert "".join(r.render(r.fields) for r in rows) == source
    changed = source.replace("read(", "start()\n        fetch(")
    lesson, = world.preview_working_edits("train.py", changed, parent=source, unit=unit)["lesson_ids"]
    session = tmp_path / "learned"
    world.save(session)
    root = tmp_path / "work"
    root.mkdir()
    target = ("class Reader:\n    def main(self):\n        begin()\n        read(x)\n        end()\n"
              "    def other(self):\n        foo()\n        read(y)\n")
    (root / "use.py").write_text(target)
    options = ["--file", "use.py", "--within", "--load-session", session, "--recall-edits", str(lesson)]
    query = cli(root, *options, code=2)
    assert not query["patch"] and query["windows"] == [
        dict(line=3, column=9, first=4, last=4), dict(line=7, column=9, first=8, last=8)]
    answer = cli(root, *options, "--target-site", "3:9")
    assert answer["unit"] == unit
    assert apply(tmp_path, answer, target) == target.replace("read(x)", "start()\n        fetch(x)")


def teach_one_sequence(world, before="read(a)\n    record(b)", after="write(b, a)"):
    header = "def teach():\n    "
    reply = world.preview_working_edits("train.py", header + after + "\n", parent=header + before + "\n",
                                        unit="function_definition.body/*")
    assert reply["pattern"] == "need_distinct_examples" and not reply["patch"]
    return reply["lesson_ids"][0]


def test_lesson_from_one_sequence_and_one_answer_predicts_a_new_method_in_a_fresh_process(world, tmp_path):
    lesson = teach_one_sequence(world, after="write(b, a)\n    report(a)")
    state, review, accepted = (tmp_path / x for x in ("state", "ask", "confirmed"))
    world.save(state)
    work = tmp_path / "repo"
    work.mkdir()
    source = ("class Owner:\n    def load(self, x, y):\n        start()\n        read(x)\n"
              "        record(y)\n        finish()\n")
    (work / "app.py").write_text(source)
    file = ["--file", "app.py"]
    opts = [*file, "--recall-edits", str(lesson), "--within"]
    location = cli(work, *opts, "--load-session", state, code=2)
    assert location["windows"] == [dict(line=3, column=9, first=4, last=5)]
    select = [*opts, "--target-site", "3:9"]
    question = cli(work, *select, "--load-session", state, "--save-session", review, code=2)
    assert not question["patch"] and question["windows"] == location["windows"]
    prompt, = question["questions"]
    assert prompt["options"] == dict(use="write(y, x)\n        report(x)", keep="read(x)\n        record(y)")
    decision = ["--load-session", review, "--answer-edit", str(question["request_id"])]
    assert not cli(work, *file, *decision, "keep", code=2)["patch"]
    approved = cli(work, *file, *decision, "use", "--save-session", accepted)
    assert approved["answered_site"] == {"line": 3, "column": 9}
    assert apply(tmp_path, approved, source) == source.replace(prompt["options"]["keep"], prompt["options"]["use"])
    other = ("class Ledger:\n    def post(self, debit, credit):\n        begin()\n        read(debit)\n"
             "        record(credit)\n        close()\n")
    (work / "app.py").write_text(other)
    result = cli(work, *select, "--load-session", accepted)
    assert not result["questions"] and result["changed"] == [3]
    generated = apply(tmp_path, result, other)
    assert generated == other.replace("read(debit)\n        record(credit)", "write(credit, debit)\n        report(debit)")

    def trace(code):
        calls = []
        def event(name):
            return lambda *xs: calls.append((name, *xs))
        namespace = {key: event(key) for key in ("begin", "read", "record", "write", "report", "close")}
        exec(code, namespace)
        namespace["Ledger"]().post(6, 9)
        return calls

    assert trace(generated) == [("begin",), ("write", 9, 6), ("report", 6), ("close",)]
    assert trace(other) == [("begin",), ("read", 6), ("record", 9), ("close",)]


def test_one_sequence_requires_unambiguous_provenance_and_a_single_selected_site(world):
    lesson = teach_one_sequence(world)
    def try_on(text, *sites, learned=lesson):
        return world.preview_working_edits("work.py", text, lesson_id=learned, within=True, target_sites=sites)

    source = "def more():\n    start()\n    read(x)\n    record(y)\n"
    many = source + source.replace("more", "finish").replace("(x)", "(u)")
    both = try_on(many, "2", "6")
    assert len(both["windows"]) == 2 and not any("options" in q for q in both["questions"])
    assert not try_on(source + "    read(m)\n    record(n)\n", "2")["windows"]
    assert not try_on(source.replace("read(x)", "parse(x)"), "2")["windows"]
    assert not try_on(source.replace("(x)", "(write)"), "2")["windows"]
    repeated = teach_one_sequence(world, "read(a)\n    record(a)", "write(a)")
    assert not try_on(source, "2", learned=repeated)["windows"]
    hidden = try_on(source.replace("more()", "more(write)"), "2")
    assert not hidden["windows"] and hidden["questions"][0]["exception"] == "reserved"
    ask = try_on(many, "2")
    with pytest.raises(ValueError, match="same working"):
        world.answer_working_edit("work.py", many + "# extra line\n", ask["request_id"], "use")
    result = world.answer_working_edit("work.py", many, ask["request_id"], "use")
    assert result["changed"] == [2] and result["windows"] == ask["windows"]


@pytest.mark.parametrize("old, new, expected", [
    (["x(a)", "y(b)"], ["x(a)", "z()", "y(b)"], ("y(b)", "z()|y(b)")),
    (["x(a)", "z()", "y(b)"], ["x(a)", "y(b)"], ("z()|y(b)", "y(b)")),
    (["x(a)", "y(b)"], ["z()", "x(a)", "y(b)"], ("x(a)", "z()|x(a)")),
    (["x(a)", "y(b)"], ["x(a)", "y(b)", "z()"], ("y(b)", "y(b)|z()")),
    (["x(a)", "use(b)", "exit()"], ["x(a)", "use(b, True)", "exit()"], ("use(b)", "use(b, True)")),
    (["x(a)", "use(b)", "end(b)", "exit()"], ["x(a)", "send(b)", "exit()"], ("use(b)|end(b)", "send(b)")),
])
def test_extract_statements_retains_an_anchor_on_both_sides(world, old, new, expected):
    def source(rows):
        return "def task():\n\t" + "\n\t".join(rows) + "\n"
    proposal = world.preview_working_edits("training.py", source(new), parent=source(old),
                                           unit="function_definition.body/*", within=True)
    assert len(proposal["taught_parts"]) == 1
    sample, = world.s.nodes("BindingExample")
    data = world.s.node(sample)["attrs"]
    assert tuple("".join(x for _, x in data[side]).replace("\n", "|") for side in ("before", "after")) == expected


def test_extract_js_from_a_working_file_and_only_use_the_confirmed_body(world, tmp_path):
    before = ("function run(x) {\n  start();\n  read(x);\n  stop();\n}\n"
              "function next(y) {\n  go();\n  read(y);\n  end();\n}\n")
    current = before.replace("read(x);", "write(x, x);")
    result = world.preview_working_edits("run.js", current, parent=before, unit="function_declaration.body/*",
                                         within=True, target_sites=["6"])
    assert result["taught_parts"] == [dict(line=1, column=17, first=3, last=3)]
    assert result["windows"] == [dict(line=6, column=18, first=8, last=8)]
    assert not result["patch"] and result["questions"][0]["options"]["use"] == "write(y, y);"
    answer = world.answer_working_edit("run.js", current, result["request_id"], "use")
    assert apply(tmp_path, answer, current) == current.replace("read(y);", "write(y, y);")


def test_confirm_an_identical_fragment_again_in_an_unfamiliar_context(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    old = "".join(f"class {name}:\n    tag = '{name}'\n    def value(self):\n        return ready()\n"
                  for name in ("Hot", "Cool", "Cold", "Warm"))
    original(root, {"state.py": old})
    working = old.replace("ready()", "valid()", 1)
    (root / "state.py").write_text(working)
    file = ["--file", "state.py"]
    args = ["--within", "--unit", "block/*"]
    offer = cli(root, *file, *args, "--learn-edits", "--target-site", "6", "--save-session", tmp_path / "q", code=2)
    assert offer["taught_parts"] == [dict(line=2, column=5, first=3, last=4)]
    assert offer["questions"][0]["trial"] and not offer["patch"]
    accept = cli(root, *file, "--load-session", tmp_path / "q", "--answer-edit", str(offer["request_id"]),
                 "use", "--save-session", tmp_path / "same")
    assert accept["changed"] == [6]
    recall = [*file, *args, "--recall-edits", str(offer["lesson_ids"][0])]
    changed_context = cli(root, *recall, "--load-session", tmp_path / "same", "--target-site", "10",
                          "--save-session", tmp_path / "again", code=2)
    assert not changed_context["patch"] and changed_context["questions"][0]["new_context"]
    approval = ["--load-session", tmp_path / "again", "--answer-edit", str(changed_context["request_id"])]
    assert not cli(root, *file, *approval, "keep")["patch"]
    third = cli(root, *file, *approval, "use", "--save-session", tmp_path / "third")
    assert third["changed"] == [10]
    last = cli(root, *recall, "--load-session", tmp_path / "third", "--target-site", "14")
    assert last["changed"] == [14]
    assert apply(tmp_path, last, working) == "valid()".join(working.rsplit("ready()", 1))


def test_one_word_question_on_disk_and_a_fresh_file_after_another_restart(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    name = "readings.py"
    before = ("def open_file(item, label=''):\n    print(item, label)\n"
              "book, memo, sheet = 'A', 'B', 'C'\n"
              "open_file(book)\nopen_file(memo)\nopen_file(sheet)\n")
    original(root, {name: before})
    current = before.replace("book)", 'book, "read book")')
    (root / name).write_text(current)
    asked, saved = tmp_path / "asked", tmp_path / "saved"
    args = ["--file", name]
    first = cli(root, *args, "--learn-edits", "--unit", "call/*", "--save-session", asked, code=2)
    assert not first["patch"] and first["pattern"] == "need_distinct_examples"
    ask, = first["questions"]
    assert ask["word"] and ask["covers"] == [dict(line=n, column=1) for n in (5, 6)]
    assert ask["options"] == dict(carry='open_file(memo, "read memo")',
                                  fixed='open_file(memo, "read book")', keep='open_file(memo)')
    answer = [*args, "--load-session", asked, "--answer-edit", str(first["request_id"])]
    fixed = cli(root, *answer, "fixed")
    assert '+open_file(sheet, "read book")' in fixed["patch"]
    assert not cli(root, *answer, "keep", code=2)["patch"]
    accepted = cli(root, *answer, "carry", "--save-session", saved)
    assert accepted["method"] == "word" and accepted["changed"] == [5, 6]
    updated = apply(tmp_path, accepted, current)
    assert (root / name).read_text() == current

    def run(source):
        return subprocess.check_output([sys.executable, "-I", "-c", source], timeout=5, text=True).splitlines()

    assert run(current) == ["A read book", "B ", "C "]
    assert run(updated) == ["A read book", "B read memo", "C read sheet"]
    future = "open_file(index)\r\nclose_file(index)\r\nopen_file(book.title)\r\nopen_file(read)"
    (root / "other.py").write_bytes(future.encode())
    fresh = cli(root, "--file", "other.py", "--load-session", saved, "--recall-edits", str(first["lesson_ids"][0]))
    assert fresh["changed"] == [1]
    assert apply(tmp_path, fresh, future) == future.replace("index)", 'index, "read index")', 1)


@pytest.mark.parametrize(("path", "unit", "end"), [
    ("read.py", "call/*", "\n"),
    ("read.js", "call_expression/*", ";\n"),
])
def test_word_learned_from_two_edited_calls_is_confined_to_the_same_syntax(world, tmp_path, path, unit, end):
    names = ("north", "south", "west", "east")
    before = "".join(f"show({n}){end}" for n in names)
    changed = "".join(f"show({n}, 'wind  {n} 🌬'){end}" for n in names)
    working = "".join(changed.splitlines(True)[:2] + before.splitlines(True)[2:])
    preview = world.preview_working_edits(path, working, parent=before, unit=unit, target_sites=["4"])
    assert preview["method"] == "word" and preview["changed"] == [4]
    assert apply(tmp_path, preview, working) == working.replace("east)", "east, 'wind  east 🌬')")
    lesson, = preview["lesson_ids"]
    more = world.preview_working_edits(path, before, lesson_id=lesson)
    assert apply(tmp_path, more, before) == changed
    altered = world.preview_working_edits(path, "say(up)" + end, lesson_id=lesson)
    assert not altered["patch"]


@pytest.mark.parametrize("choice", ["carry", "fixed"])
def test_a_new_call_in_a_label_obeys_the_local_environment_before_and_after_review(world, choice):
    def body(arg, shadow=False):
        return f"def f_{arg}({arg}{', log' if shadow else ''}):\n    show({arg})\n"

    original = body("book") + body("sheet", True) + body("memo")
    current = original.replace("show(book)", 'show(book, log("read book"))')
    start = world.preview_working_edits("file.py", current, parent=original, unit="call/*")
    assert start["questions"][0]["covers"] == [dict(line=6, column=5)]
    assert start["questions"][1]["exception"] == "reserved"
    after = world.answer_working_edit("file.py", current, start["request_id"], choice)
    assert after["changed"] == [6]
    lesson, = after["lesson_ids"]
    more = world.preview_working_edits("more.py", body("notes", True) + body("index"), lesson_id=lesson)
    assert more["changed"] == [4]
    assert more["questions"][0]["exception"] == "reserved"


@pytest.mark.parametrize(("path", "prefix", "unit"), [
    ("ship.py", "", "assignment.right/*"),
    ("ship.js", "const ", "call_expression/*"),
])
def test_auto_unit_asks_the_same_question_as_explicit_instruction_at_utf8_sites(tmp_path, path, prefix, unit):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    before = "; ".join(f"{prefix}{out} = send({name})" for out, name in zip("abc", "πky")) + "\r\n"
    original(root, {path: before})
    working = before.replace("send(π)", "post(0, π)")
    (root / path).write_bytes(working.encode())
    file = ["--file", path]
    auto = cli(root, *file, "--unit", "auto", "--learn-edits", "--save-session", tmp_path / "asked", code=2)
    assert auto["unit"] == unit and auto["selection"]["peers"] == 2
    explicit = cli(root, *file, "--unit", unit, "--learn-edits", code=2)
    for key in ("questions", "given_sites", "given", "pattern", "patch", "changed_sites"):
        assert auto[key] == explicit[key]
    assert not auto["patch"] and auto["selection"]["nearest"] == 1
    question, = auto["questions"]
    assert question["options"] == dict(use="post(0, k)", keep="send(k)")
    assert question["column"] == working.encode().index(b"send(k)") + 1
    decide = [*file, "--load-session", tmp_path / "asked", "--answer-edit", str(auto["request_id"])]
    answered = cli(root, *decide, "use", "--save-session", tmp_path / "lesson")
    assert apply(tmp_path, answered, working) == working.replace("send(", "post(0, ")
    assert answered["changed_sites"] == question["covers"]
    assert (root / path).read_bytes() == working.encode()
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        lesson, = agent.s.nodes("BindingPractice")
        view, = agent.s.neighbours(lesson, "uses_ranges")
        assert agent.s.node(view)["attrs"]["selection"] == auto["selection"]
        new = prefix + "other = send(parcel)\n"
        reply = agent.preview_working_edits(path, new, lesson_id=auto["lesson_ids"][0])
        assert apply(tmp_path, reply, new) == new.replace("send(", "post(0, ")


@pytest.mark.parametrize("language", ["python", "javascript"])
def test_auto_units_observe_the_same_named_ranges_as_explicit_nested_units(language):
    text = "f(x, f(δ, y))\r\nhold(a, b)\r\n"
    text += "# comment\nq = object.send(g(β))\n" if language == "python" else "// comment\nlet q = obj.send(g(β))\n"
    fields, views = code_practice._views(text, language, "original")
    assert "".join(s for _, s in fields) == text
    for name, spans in views.items():
        selected = code_practice.units(text, language, name)
        assert [r.body(r.fields) for r in selected] == ["".join(s for _, s in fields[a:b]) for a, b in spans]


@pytest.mark.parametrize(("text", "result", "reason"), [
    ("a = send(a)\nb = send(b)\nother()\nc = 1\n", "a = send(a)\nb = send(b)\nother()\nc = 1\n", "unchanged"),
    ("a = send(a)\nb = send(b)\nother()\nc = 1\n", "a = post(0, a)\nb = send(b)\nother()\nc = 1\n", "ambiguous_unit"),
    ("send(a)\n", "post(a)\n", "need_unit"),
    ("f(a)\ng(b)\nf(c)\n", "f(p)\ng(b)\nf(q)\n", "need_unit"),
    ("f(a)\ng(b)\n", "f(c)\ng(b)\n", "need_unit"),
])
def test_auto_cannot_choose_an_unexplained_range_or_break_a_tie_at_another_site(world, text, result, reason):
    reply = world.preview_working_edits("x.py", result, parent=text, unit="auto")
    assert reply["selection"]["status"] == reason
    assert not reply["patch"] and not reply["questions"] and not reply["lesson_ids"]
    assert reply["before"] == reply["after"] and not world.s.nodes("BindingPractice")
    if reason == "ambiguous_unit":
        assert reply["selection"]["alternatives"] == ["assignment.right/*", "call/*"]


def test_auto_unit_requires_the_native_rule_and_one_new_demonstration(world):
    old = "show(a)\nshow(b)\nshow(c)\n"
    changed = old.replace("show(a)", 'show(a, "read a")')
    first = world.preview_working_edits("x.py", changed, parent=old, unit="auto")
    assert first["questions"][0]["word"] and not first["patch"]
    with pytest.raises(ValueError, match="contents"):
        world.answer_working_edit("x.py", changed + "\n", first["request_id"], "carry")
    single = world.preview_working_edits("x.py", changed, parent=old, unit="auto", within=True)
    assert single["status"] == "needs_clarification" and single["pattern"] == "ambiguous_unit"
    assert single["selection"]["alternatives"] == ["call/*", "expression_statement/*"]
    assert not single["lesson_ids"] and not single["patch"]
    with pytest.raises(ValueError):
        world.preview_working_edits("x.py", changed, parent=old, unit="auto", teach_sites=["1"])
    unresolved = world.preview_working_files({"x.py": changed, "y.py": old},
                                              parents={"x.py": old, "y.py": old}, unit="auto")
    assert unresolved["pattern"] == "need_unit" and not unresolved["lesson_ids"] and not unresolved["patch"]
    assert len(unresolved["files"]) == 2 and all(f["before"] == f["after"] for f in unresolved["files"])
    with pytest.raises(ValueError):
        world.preview_working_edits("x.py", old, lesson_id=first["lesson_ids"][0], unit="auto")
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_choose_unit"))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_working_edits("x.py", changed, parent=old, unit="auto")
    assert len(world.s.nodes("BindingPractice")) == 1


def teach_route(agent, path, unit, reverse=False):
    lesson = None
    for old, new, item in [("send", "post", "user"), ("fetch", "read", "order")]:
        a, b = (new, old) if reverse else (old, new)
        response = agent.preview_working_edits(path, f"{new}({item})\n", parent=f"{old}({item})\n",
                                               unit=unit, instruction=f"route {a} through {b}", lesson_id=lesson)
        assert not response["patch"]
        assert response["pattern"] == ("need_distinct_instructions" if lesson is None else "supported")
        lesson, = response["lesson_ids"]
    return lesson


@pytest.mark.parametrize(("path", "unit"), [("sample.py", "call/*"), ("sample.js", "call_expression/*")])
def test_let_the_instruction_select_a_lesson_then_the_call_on_new_names(world, tmp_path, path, unit):
    lesson = teach_route(world, path, unit)
    world.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as fresh:
        current = "add(colour)\nemit(size)\nother(dimension)\n"
        for old, new, line in (("add", "emit", 1), ("emit", "add", 2)):
            reply = fresh.preview_working_edits(path, current, instruction=f"route {old} through {new}")
            assert reply["lesson_ids"] == [lesson] and reply["method"] == "instruction"
            assert reply["changed"] == [line] and reply["unit"] == unit
            assert apply(tmp_path, reply, current) == current.replace(old + "(", new + "(")
        unknown = fresh.preview_working_edits(path, current, instruction="route add via emit")
        assert not unknown["patch"] and unknown["pattern"] == "unknown_instruction"
        other = teach_route(fresh, path, unit, reverse=True)
        words = "route add through emit"
        ambiguous = fresh.preview_working_edits(path, current, instruction=words)
        assert not ambiguous["patch"] and ambiguous["candidate_lessons"] == [lesson, other]
        directed = fresh.preview_working_edits(path, current, instruction=words, lesson_id=other)
        assert directed["changed"] == [2]
        wrong = fresh.preview_working_edits(path, current, instruction="rote add through emit", lesson_id=other)
        assert wrong["pattern"] == "unknown_instruction" and not wrong["patch"]


def test_instruction_with_several_applicable_sites_needs_addresses_and_respects_protection(world, tmp_path):
    lesson = teach_route(world, "start.py", "call/*")
    files = {"lib/a.py": "add(red)\nadd(orange)\n", "app.py": "add(green)\nlog(label)\n"}
    words = "route add through print"
    sites = ["lib/a.py:2", "app.py:1"]
    query = world.preview_working_files(files, instruction=words)
    assert not query["patch"] and query["questions"] == [dict(candidates=[
        dict(path="lib/a.py", line=1, column=1), dict(path="lib/a.py", line=2, column=1),
        dict(path="app.py", line=1, column=1)])]
    # Both the name and the argument are new. A negative example
    # alone cannot say which one should be preserved.
    held = world.preview_working_files(files, instruction=words, keep_lines=["lib/a.py:1"])
    assert not held["patch"] and [q["exception"] for q in held["questions"]] == ["partial_match"] * 2
    world.preview_working_edits("third.py", "print(blue)\n", parent="add(blue)\n",
                                instruction=words, lesson_id=lesson)
    selected = world.preview_working_files(files, instruction=words, target_sites=sites)
    assert selected["changed"] == sites
    for name, value in files.items():
        dest = tmp_path / name
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(value)
    apply_files(tmp_path, selected, files)
    assert (tmp_path / "lib/a.py").read_text() == "add(red)\nprint(orange)\n"
    assert (tmp_path / "app.py").read_text() == "print(green)\nlog(label)\n"
    protected = world.preview_working_files(files, instruction=words, target_sites=["lib/a.py:1"])
    assert not protected["patch"]


def test_instruction_checks_scope_and_rendered_fields_and_needs_real_rules(world):
    lesson = teach_route(world, "sample.py", "call/*")
    words = "route add through emit"
    shadow = "def f(emit):\n    add(item)\n"
    conflict = world.preview_working_edits("app.py", shadow, instruction=words)
    assert not conflict["patch"] and conflict["questions"][0]["exception"] == "reserved"
    code = "add(new)\n"
    for site in ("emit+extra", "value.send", "fn(x)"):
        with pytest.raises(ValueError, match="syntax boundary|cannot parse"):
            world.preview_working_edits("app.py", code, instruction=f"route add through {site}")
    assert not world.preview_working_edits("app.py", code, instruction="route add through add")["patch"]
    with pytest.raises(ValueError, match="instruction"):
        world.preview_working_edits("app.py", code, lesson_id=lesson)
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_interpret"))
    inactive = world.preview_working_edits("app.py", code, instruction=words)
    assert not inactive["lesson_ids"] and not inactive["patch"]
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_predict"))
    direct = world.preview_working_edits("app.py", code, instruction=words, lesson_id=lesson)
    assert not direct["patch"]


def test_cli_taught_instruction_reuses_new_words_in_multiple_positions_and_executes(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    code = ("def local(item): print('local', item)\n"
            "def warehouse(region, item, tag): print(region, item, tag)\n"
            "parcel = 17\nlocal(parcel)\n")
    original(root, {"a.py": "store(crate)\n", "b.py": "leave(box)\n", "more.py": code})
    flags = ["--learn-edits", "--unit", "call/*"]
    (root / "a.py").write_text('hub("north", crate, "north")\n')
    one = cli(root, "--file", "a.py", *flags, "--describe-edit", "ship store via hub north",
              "--save-session", tmp_path / "one", code=2)
    assert not one["patch"] and one["pattern"] == "need_distinct_instructions"
    (root / "b.py").write_text('depot("east", box, "east")\n')
    two = cli(root, "--file", "b.py", *flags, "--describe-edit", "ship leave via depot east",
              "--lesson", str(one["lesson_ids"][0]), "--load-session", tmp_path / "one",
              "--save-session", tmp_path / "two")
    assert two["pattern"] == "supported"
    assert two["word_roles"][-1] == dict(index=4, inputs=[], outputs=[3, 11])
    opts = ["--file", "more.py", "--load-session", tmp_path / "two"]
    unknown = cli(root, *opts, "--ask-edit", "move local via warehouse west", code=2)
    assert unknown["pattern"] == "unknown_instruction" and not unknown["patch"]
    answer = cli(root, *opts, "--ask-edit", "ship local via warehouse west")
    assert answer["lesson_ids"] == one["lesson_ids"] and answer["changed"] == [4]
    generated = apply(tmp_path, answer, code)

    def run(source):
        return subprocess.check_output([sys.executable, "-I", "-c", source], timeout=5, text=True)

    assert run(code) == "local 17\n"
    assert run(generated) == "west 17 west\n"
    assert (root / "more.py").read_text() == code


@pytest.mark.parametrize("local", ["example", "proposed"])
def test_instruction_keeps_local_meanings_when_a_replacement_is_longer(world, local):
    lesson = None
    for old, new, item in [("send", "post", "x"), ("fetch", "read", "y")]:
        scope = f"def f({old if local == 'example' else ''}):\n    "
        response = world.preview_working_edits(
            "app.py", f"{scope}{new}(0, {item})\n", parent=f"{scope}{old}({item})\n",
            unit="call/*", instruction=f"prepend 0 to {old} through {new}", lesson_id=lesson)
        lesson, = response["lesson_ids"]
    code = f"def f({'add' if local == 'proposed' else ''}):\n    add(item)\n"
    reply = world.preview_working_edits("app.py", code, instruction="prepend 0 to add through emit")
    assert not reply["patch"] and reply["questions"][0]["exception"] == "reserved"


def test_instruction_preserves_opaque_argument_lists_and_the_taught_kind_of_a_word(world):
    teach_route(world, "sample.py", "call")
    code = "add(val*2+1, x, f(b))\n"
    reply = world.preview_working_edits("app.py", code, instruction="route add through emit")
    assert "+emit(val*2+1, x, f(b))" in reply["patch"]
    for word in ("service.emit", "other()"):
        with pytest.raises(ValueError, match="syntax boundary|named group"):
            world.preview_working_edits("app.py", code, instruction=f"route add through {word}")
    changed_kind = world.preview_working_edits("app.py", "table.add(n)\n",
                                               instruction="route table.add through emit")
    assert not changed_kind["patch"]


def teach_forward(agent):
    lesson = None
    for network, args, key in [("market.get", "user", "zone"),
                               ("ledger.read", "\n        page, lang, options=cfg", "fmt")]:
        source = f"def app({key}):\n    val = {network}({args})\n    return val\n"
        changed = source.replace(f"{args})", f"{args}, {key}={key})")
        taught = agent.preview_working_edits("sample.py", changed, parent=source, lesson_id=lesson,
                                             unit="call/argument_list/keyword_argument",
                                             instruction=f"forward {key} to {network}")
        lesson, = taught["lesson_ids"]
    assert taught["pattern"] == "supported" and taught["output_basis"] == "addition"
    assert taught["word_roles"] == [dict(index=1, inputs=[], outputs=[2, 6]),
                                     dict(index=3, inputs=[0], outputs=[])]
    return lesson


def test_instruction_keeps_the_entire_argument_list_and_requires_a_local_after_restart(world, tmp_path):
    lesson = teach_forward(world)
    current = ("def transfer(recipient):\n"
               "    result = queue.add(n, [s, t], other=values[key], age=next(items))\n"
               "    return result\n")
    expected = current.replace("next(items))", "next(items), recipient=recipient)")
    words = "forward recipient to queue.add"
    world.save(tmp_path / "saved")
    with closing(WorldAdapter.load(tmp_path / "saved")) as agent:
        result = agent.preview_working_edits("new.py", current, instruction=words)
        assert result["lesson_ids"] == [lesson] and result["changed"] == [2]
        assert apply(tmp_path, result, current) == expected
        window, = result["insertions"]
        assert window["line"] == 2 and window["end"] - window["start"] == 8
        missing = agent.preview_working_edits("new.py", current.replace("transfer(recipient)", "transfer()"),
                                              instruction=words)
        assert not missing["patch"] and missing["questions"][0]["exception"] == "reserved"
        other = expected.replace("recipient=recipient", "recipient=preset")
        for protected in (expected, other, current.replace("queue.add", "another.add"), current.replace(
                "n, [s, t], other=values[key], age=next(items)", "")):
            assert not agent.preview_working_edits("new.py", protected, instruction=words)["patch"]
        assert not agent.preview_working_edits("new.py", current, instruction=words, keep_lines=[2])["patch"]


def test_instruction_has_separate_output_boundaries_at_different_offsets(world, tmp_path):
    teach_forward(world)
    words = "forward quantity to trade.send"
    files = {"x.py": "def f(quantity):\n    total = trade.send(v)\n",
             "y.py": "def g(quantity):\n    seen = trade.send(1, 2, 3, price=2)\n"}
    query = world.preview_working_files(files, instruction=words)
    assert not query["patch"]
    actual = world.preview_working_files(files, instruction=words, target_sites=["x.py:2", "y.py:2"])
    assert [p["path"] for p in actual["insertions"]] == list(files)
    assert actual["insertions"][0]["start"] < actual["insertions"][1]["start"]
    for name, source in files.items():
        (tmp_path / name).write_text(source)
    apply_files(tmp_path, actual, files)
    for name, source in files.items():
        assert (tmp_path / name).read_text() == source[:-2] + ", quantity=quantity)\n"


def test_instruction_rechecks_the_syntax_kind_inside_an_insertion(world):
    lesson = None
    for name, args, arg in [("send", "x", "letter"), ("get", "y, z", "parcel")]:
        output = world.preview_working_edits("app.py", f"{name}({args}, {arg})\n",
                                              parent=f"{name}({args})\n", lesson_id=lesson,
                                              unit="call/argument_list", instruction=f"extend {name} by {arg}")
        lesson, = output["lesson_ids"]
    source = "put(one, two, three)\n"
    ok = world.preview_working_edits("app.py", source, instruction="extend put by name")
    assert "+put(one, two, three, name)" in ok["patch"]
    for value in ("other()", "store.item", "n+1"):
        with pytest.raises(ValueError, match="named group"):
            world.preview_working_edits("app.py", source, instruction=f"extend put by {value}")


def teach_parameters(world):
    lesson = None
    for name, item, option, kind in (("measure", "food", "weight", "float"),
                                     ("pack", "box", "category", "str")):
        old = f"def {name}({item}):\n    return {item}\n"
        new = old.replace("):", f", *, {option}: {kind} = None):")
        reply = world.preview_working_edits("sample.py", new, parent=old,
                                            unit="function_definition/parameters/typed_default_parameter",
                                            instruction=f"give {name} a {option} of {kind}", lesson_id=lesson)
        lesson, = reply["lesson_ids"]
    assert reply["pattern"] == "supported"
    return lesson


def test_cli_finds_a_prerequisite_after_reload_and_rechecks_the_body_after_an_edit(world, tmp_path):
    source = "def show(record):\n    view = service.render(record)\n    return view\n"
    target = tmp_path / "app.py"
    target.write_text(source)
    teach_forward(world)
    words = "forward rows to service.render"
    only = world.preview_working_edits("app.py", source, instruction=words)
    assert only["questions"][0]["missing"] == "rows" and not only["questions"][0]["suggestions"]
    producer = teach_parameters(world)
    checked = tmp_path / "checked"
    world.save(checked)
    args = ["--file", "app.py", "--load-session", checked, "--ask-edit"]
    blocked = cli(tmp_path, *args, words, code=2)
    assert not blocked["patch"] and target.read_text() == source
    question, = blocked["questions"]
    assert question["missing"] == "rows" and question["subject"] == ["function_definition", "show"]
    candidate, = question["suggestions"]
    assert candidate == dict(lesson=producer, words=["give", "show", "a", "rows", "of", None])
    supplied = " ".join("int" if w is None else w for w in candidate["words"])
    first = cli(tmp_path, *args, supplied, "--lesson", str(candidate["lesson"]))
    middle = apply(tmp_path, first, source)
    assert middle == source.replace("record):", "record, *, rows: int = None):")
    second = cli(tmp_path, *args, words)
    final = apply(tmp_path, second, middle)
    assert final == middle.replace("render(record)", "render(record, rows=rows)")
    assert not cli(tmp_path, *args, words)["patch"]
    helper = "from types import SimpleNamespace\nservice = SimpleNamespace(render=lambda x, **q: (x, q))\n"
    tests = "assert show(5) == (5, {'rows': None})\nassert show(7, rows=3) == (7, {'rows': 3})\n"
    subprocess.run([sys.executable, "-I", "-S", "-c", helper + final + tests], check=True, timeout=5)


def test_missing_input_is_different_from_capture_or_a_protected_location(world):
    teach_forward(world)
    teach_parameters(world)
    words = "forward color to service.draw"
    app = "def paint(shape):\n    image = service.draw(shape)\n    return image\n"
    protected = world.preview_working_edits("paint.py", app, instruction=words, keep_lines=[2])
    assert not protected["patch"] and not protected["questions"]
    teach_route(world, "other.py", "call/*")
    capture = world.preview_working_edits("q.py", "def f(color):\n    draw(x)\n",
                                          instruction="route draw through color")
    assert capture["questions"] == [dict(line=2, column=5, exception="reserved")]


def test_only_lessons_matching_the_actual_declaration_can_suggest_a_prerequisite(world):
    teach_forward(world)
    supplier = teach_parameters(world)
    request = "forward cost to service.add"

    def ask(params, *, extra=""):
        text = f"def insert({params}):\n    result = service.add(value)\n    return result\n"
        answer = world.preview_working_edits("app.py", extra + text, instruction=request)
        issue, = answer["questions"]
        assert issue["missing"] == "cost" and not answer["patch"]
        return issue["suggestions"]

    # The same function name on another definition is not evidence of a match.
    assert not ask("value, index", extra="def insert(s):\n    return s\n\n")
    proposal, = ask("value")
    assert proposal["lesson"] == supplier and proposal["words"] == ["give", "insert", "a", "cost", "of", None]
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_check_prerequisites"))
    assert not ask("value")


def test_recheck_uses_the_original_file_and_obeys_the_suppliers_exceptions(world):
    teach_forward(world)
    supplier = teach_parameters(world)
    old = "def report(amount):\n    result = service.send(amount)\n    return result\n"
    other = "def report(amount, memo):\n    result = service.send(amount)\n    return result\n"
    files = {"a.py": old, "b.py": other}
    words = "forward price to service.send"
    answer = world.preview_working_files(files, instruction=words)
    assert [(q["path"], len(q["suggestions"])) for q in answer["questions"]] == [("a.py", 1), ("b.py", 0)]
    held = world.preview_working_edits("a.py", old, instruction="give report a price of int",
                                       lesson_id=supplier, keep_lines=[1])
    assert not held["patch"]
    after = world.preview_working_files(files, instruction=words)
    assert not any(q["suggestions"] for q in after["questions"])
    assert not after["patch"]


def teach_keyword(agent):
    lesson = None
    for name, args, option, default in [("sample", "data", "quality", "None"),
                                       ("count", "catalog, label, size", "trim", "False")]:
        src = f"def {name}({args}): pass\n"
        changed = src.replace("):", f", *, {option}={default}):")
        taught = agent.preview_working_edits("app.py", changed, parent=src, lesson_id=lesson,
                                             unit="function_definition.parameters/default_parameter",
                                             instruction=f"give {name} keyword {option} default {default}")
        lesson, = taught["lesson_ids"]
    assert taught["pattern"] == "supported"
    return lesson


def test_a_word_can_identify_the_owner_of_a_grammar_field(world, tmp_path):
    teach_keyword(world)
    first = "def before(x, y) -> tuple:\n    return x, y\n"
    second = first.replace("before", "after")
    words = "give after keyword order default None"
    answer = world.preview_working_edits("pair.py", first + second, instruction=words)
    assert answer["changed_sites"] == [dict(line=3, column=10)]
    assert answer["word_roles"][0] == dict(index=1, inputs=[], outputs=[], subject="function_definition")
    new = apply(tmp_path, answer, first + second)
    assert new == first + second.replace("x, y)", "x, y, *, order=None)")
    for control in (new, second.replace("x, y)", "x, *, y)"), first):
        held = world.preview_working_edits("pair.py", control, instruction=words)
        assert not held["patch"]
    wrong = world.preview_working_edits("pair.py", first + second, instruction=words, target_sites=["1"])
    assert not wrong["patch"]


def test_identifying_the_containing_function_can_also_select_a_call(world, tmp_path):
    lesson = None
    for name, args, new in [("start", "x", "warm"), ("reset", "y", "cold")]:
        src = f"def {name}():\n    make({args})\n"
        taught = world.preview_working_edits("events.py", src.replace("make", new), parent=src, unit="call/*",
                                             instruction=f"inside {name} use {new}", lesson_id=lesson)
        lesson, = taught["lesson_ids"]
    code = "def down():\n    make(order)\n\ndef up():\n    make(order)\n"
    result = world.preview_working_edits("events.py", code, instruction="inside up use deliver")
    assert result["changed"] == [5] and apply(tmp_path, result, code) == code.replace("up():\n    make",
                                                                                      "up():\n    deliver")
    doubled = code + "    make(note)\n"
    more = world.preview_working_edits("events.py", doubled, instruction="inside up use deliver")
    assert not more["patch"] and more["questions"]


def test_a_supplier_can_use_only_the_header_field_when_the_implementation_varies(world, tmp_path):
    teach_forward(world)
    supplier = teach_keyword(world)
    code = ("def batch(one, two) -> tuple:\n    record = (one, two)\n"
            "    result = service.process(record)\n    return result\n")
    request = "forward trace to service.process"
    first = world.preview_working_edits("service.py", code, instruction=request)
    question, = first["questions"]
    option, = question["suggestions"]
    assert option == dict(lesson=supplier, words=["give", "batch", "keyword", "trace", "default", None])
    given = " ".join(w or "False" for w in option["words"])
    definition = world.preview_working_edits("service.py", code, instruction=given)
    middle = apply(tmp_path, definition, code)
    answer = world.preview_working_edits("service.py", middle, instruction=request)
    assert apply(tmp_path, answer, middle) == code.replace(
        "batch(one, two)", "batch(one, two, *, trace=False)").replace("process(record)", "process(record, trace=trace)")
    existing = code.replace("one, two)", "one, *, two)", 1)
    blocked = world.preview_working_edits("service.py", existing, instruction=request)
    assert not blocked["questions"][0]["suggestions"]


def test_a_shared_separator_can_vary_in_position_without_becoming_optional(world, tmp_path):
    lesson = None
    unit = "function_definition.parameters/typed_default_parameter"
    for name, args, option, kind in [("by_time", "key, *, seconds: int = None", "minutes", "float"),
                                     ("by_name", "a, b, c, *, prefix: str = None, size: int = None", "tag", "str")]:
        source = f"def {name}({args}): pass\n"
        after = source.replace("):", f", {option}: {kind} = None):")
        taught = world.preview_working_edits("taught.py", after, parent=source, lesson_id=lesson, unit=unit,
                                             instruction=f"allow {name} option {option} as {kind}")
        lesson, = taught["lesson_ids"]
    teach_forward(world)
    words = "allow check option mode as int"
    request = "forward mode to reader.load"
    source = "def check(x, y, *, block: int = None):\n    result = reader.load(x)\n    return result\n"
    given = world.preview_working_edits("pair.py", source, instruction=words)
    assert apply(tmp_path, given, source) == source.replace("None):", "None, mode: int = None):")
    with_marker = world.preview_working_edits("pair.py", source, instruction=request)
    assert with_marker["questions"][0]["suggestions"][0]["lesson"] == lesson
    positional = source.replace("*, ", "")
    refused = world.preview_working_edits("pair.py", positional, instruction=words)
    assert not refused["patch"]
    missing = world.preview_working_edits("pair.py", positional, instruction=request)
    assert not missing["questions"][0]["suggestions"]


@pytest.mark.parametrize("path, unit, template", [
    ("one.py", "call", "result = %s\r\n"),
    ("one.js", "call_expression", "const result = %s;\r\n"),
    ("one.rs", "call_expression", "fn start() { %s; }\r\n"),
])
def test_learn_the_unit_from_words_and_retain_a_whole_argument_list(world, tmp_path, path, unit, template):
    original = template % "write(π)"
    first = world.preview_working_edits(path, template % "log(π)", parent=original, unit="auto",
                                         instruction="through log instead write")
    lesson, = first["lesson_ids"]
    assert first["unit"] == unit and first["selection"]["words"] == 2 and not first["patch"]
    other = world.preview_working_edits(path, template % "read(order)", parent=template % "fetch(order)",
                                         instruction="through read instead fetch", lesson_id=lesson)
    assert other["pattern"] == "supported"
    world.save(tmp_path / "observe")
    with closing(WorldAdapter.load(tmp_path / "observe")) as agent:
        new = template % "add(compute(input), items[index], size)"
        response = agent.preview_working_edits(path, new, instruction="through emit instead add")
        assert apply(tmp_path, response, new) == new.replace("add(", "emit(")
        view, = agent.s.nodes("BindingView")
        assert agent.s.node(view)["attrs"]["selection"] == first["selection"]


def test_auto_observes_a_source_outside_the_changed_names_then_copies_after_restart(world, tmp_path):
    sample = "def describe(view, entry):\n    return api.count(entry, view.options)\n"
    first = world.preview_working_edits("start.py", sample.replace("api.count", "view.measure"), parent=sample,
                                        unit="auto", instruction="call api count as measure")
    lesson, = first["lesson_ids"]
    assert first["pattern"] == "need_distinct_instructions" and not first["patch"]
    assert first["unit"] == "call/*" and first["selection"]["copies"] == 1
    other = "result = catalog.find(query, store.keys)\n"
    second = world.preview_working_edits("next.py", other.replace("catalog.find", "store.match"), parent=other,
                                         instruction="call catalog find as match", lesson_id=lesson)
    assert second["pattern"] == "supported" and not second["patch"]
    world.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as restored:
        item = "cost = pricing.rate(order, buyer.level)  # fixed\n"
        query = "call pricing rate as quote"
        result = restored.preview_working_edits("task.py", item, instruction=query)
        updated = apply(tmp_path, result, item)
        assert updated == item.replace("pricing.rate", "buyer.quote")
        assert not restored.preview_working_edits("task.py", updated, instruction=query)["patch"]
        assert not restored.preview_working_edits("task.py", item.replace("buyer.level", "level"),
                                                  instruction=query)["patch"]


@pytest.mark.parametrize("case", ["consistent", "conflict", "repeated"])
def test_instruction_can_copy_an_unspoken_index_only_with_consistent_sources(world, tmp_path, case):
    def sample(table, key, service, old, new, output, lesson=None):
        target = f"{table}[{key}]" + (f"[{key}]" if case == "repeated" else "")
        source = f"{target} = {service}.{old};\n"
        result = source.replace(old, f"{new}({output})")
        return world.preview_working_edits("list.js", result, parent=source, lesson_id=lesson,
                                           instruction=f"index {old} with {new}", unit=None if lesson else "auto")

    first = sample("items", "idx", "api", "total", "compute", "idx")
    lesson, = first["lesson_ids"]
    assert first["selection"]["copies"] == 1 and first["unit"] == "assignment_expression/*"
    if case == "repeated":
        conflict = "drafts[first][second] = storage.length;\n"
        check = world.preview_working_edits("trial.js", conflict, instruction="index length with register",
                                            lesson_id=lesson)
        assert not check["questions"] and not check["patch"]
    second = sample("tasks", "t", "tools", "sum", "settle", "tasks" if case == "conflict" else "t", lesson)
    current = "drafts[key] = storage.length;\n"
    reply = world.preview_working_edits("other.js", current, instruction="index length with register")
    if case == "consistent":
        assert second["pattern"] == "supported"
        assert apply(tmp_path, reply, current) == "drafts[key] = storage.register(key);\n"
    elif case == "repeated":
        assert second["pattern"] == "supported" and not reply["patch"]
        ask = dict(instruction="index length with register")
        assert not world.preview_working_edits("split.js", conflict, **ask)["patch"]
        same = "drafts[key][key] = storage.length;\n"
        result = world.preview_working_edits("same.js", same, **ask)
        assert apply(tmp_path, result, same) == "drafts[key][key] = storage.register(key);\n"
    else:
        assert second["pattern"] == "unbound_output" and not reply["patch"] and not reply["lesson_ids"]


@pytest.mark.parametrize("words", ["route write through unknown", "route absent through post",
                                    "through missing", "route write through write"])
def test_selecting_a_unit_requires_both_an_input_and_a_new_field(world, words):
    answer = world.preview_working_edits("a.py", "post(record)\n", parent="write(record)\n",
                                         unit="auto", instruction=words)
    assert answer["selection"]["status"] == "need_unit" and not answer["lesson_ids"]
    assert not world.s.nodes("BindingPractice")


def test_described_unit_selection_needs_the_live_comparison(world):
    world.preview_working_edits("x.py", "old(data)\n", parent="old(data)\n", unit="auto")
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_choose_projection"))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_working_edits("x.py", "new(data)\n", parent="old(data)\n",
                                    unit="auto", instruction="replace old by new")
    assert not world.s.nodes("BindingPractice")


def test_infer_a_nested_parameter_role_from_one_description_in_the_cli(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    repo = tmp_path / "repo"
    repo.mkdir()
    old = "def push(user): pass\n"
    original(repo, {"app.py": old})
    changed = old.replace("user)", "user, *, trace=False)")
    (repo / "app.py").write_text(changed)
    given = cli(repo, "--file", "app.py", "--unit", "auto", "--learn-edits", "--describe-edit",
                "give push keyword trace default False", code=2)
    assert given["unit"] == "parameters/default_parameter" and given["selection"]["words"] == 3
    assert not given["patch"] and given["pattern"] == "need_distinct_instructions"
    assert (repo / "app.py").read_text() == changed


def test_cli_previews_a_dependent_edit_as_one_patch_and_exercises_the_result(world, tmp_path):
    teach_forward(world)
    teach_keyword(world)
    lesson = tmp_path / "learned"
    world.save(lesson)
    code = ("def send(value, add):\n    result = service.write(value + add)\n    return result\n")
    target = tmp_path / "app.py"
    target.write_text(code)
    request = ["--file", "app.py", "--load-session", lesson, "--ask-edit", "forward trace to service.write"]
    supply = ["--supply-edit", "give send keyword trace default False"]
    answer = cli(tmp_path, *request, *supply)
    assert answer["changed"] == [1, 2] and target.read_text() == code
    assert answer["subject"] == ["function_definition", "send"] and answer["supplied"] == "trace"
    first, second = answer["steps"]
    assert first["instruction"] == supply[1] and second["instruction"] == request[-1]
    assert answer["before"] == first["before"] and first["after"] == second["before"]
    assert answer["after"] == second["after"]
    expected = code.replace("add):", "add, *, trace=False):").replace("add)\n", "add, trace=trace)\n")
    actual = apply(tmp_path, answer, code)
    assert actual == expected
    other = cli(tmp_path, *request, *supply, code=2)
    assert other["pattern"] == "need_single_gap" and not other["patch"]
    helper = "from types import SimpleNamespace\nservice = SimpleNamespace(write=lambda x, **k: (x, k))\n"
    tests = ("assert send(3, 2) == (5, {'trace': False})\n"
             "assert send(1, 2, trace=True) == (3, {'trace': True})\n"
             "try: send(1, 2, True)\nexcept TypeError: pass\nelse: raise AssertionError\n")
    subprocess.run([sys.executable, "-I", "-S", "-c", helper + actual + tests], check=True, timeout=5)


def test_a_dependent_edit_retains_an_explicit_call_site_and_never_returns_a_partial_result(world, tmp_path):
    teach_forward(world)
    lesson = teach_keyword(world)
    source = ("def run(a, b):\n    x = client.record(a)\n    y = client.record(b)\n    return x, y\n")
    wanted = "forward color to client.record"
    offer = "give run keyword color default None"

    def request(words=offer, data=source, positions=("3",)):
        return world.preview_dependent_edit("case.py", data, instruction=wanted, supply=words, target_sites=positions)

    held = request(positions=())
    assert held["pattern"] == "need_single_gap" and not held["patch"] and len(held["questions"]) == 2
    selected = request()
    assert selected["changed"] == [1, 3]
    assert apply(tmp_path, selected, source) == source.replace("b):", "b, *, color=None):").replace(
        "record(b)", "record(b, color=color)")
    for supply in (offer.replace("run", "other"), offer.replace("color", "cost"), "unknown result",
                   "give run keyword color", "load run keyword color default None"):
        refusal = request(supply)
        assert not refusal["patch"] and refusal["before"] == refusal["after"]
        assert refusal["pattern"] == "unsupported_supply"
    duplicate = source + "\ndef run(x):\n    return x\n"
    ambiguous = request(data=duplicate)
    assert ambiguous["pattern"] == "supplier_mismatch" and not ambiguous["patch"]
    with pytest.raises(ValueError, match="named group"):
        request(offer.replace("None", "get(a)"))
    # A third demonstration changes the evidence for the default.
    # The added call still changes the ordinal of the intended use.
    old = "def start(unit, x): pass\n"
    learned = world.preview_working_edits("demo.py", old.replace("):", ", *, width=get(v)):"),
                                          parent=old, lesson_id=lesson,
                                          instruction="give start keyword width default get(v)")
    assert learned["pattern"] == "supported"
    changed = request(offer.replace("None", "get(a)"))
    assert changed["pattern"] == "effect_mismatch" and not changed["patch"]


def test_a_dependent_edit_needs_a_unique_supported_offer_and_the_native_rule(world):
    teach_forward(world)
    teach_keyword(world)
    teach_keyword(world)
    code = "def store(x):\n    result = client.save(x)\n    return result\n"
    options = dict(instruction="forward loud to client.save", supply="give store keyword loud default None")
    reply = world.preview_dependent_edit("app.py", code, **options)
    assert reply["pattern"] == "ambiguous_supply" and not reply["patch"]
    assert world.inner.remove_rule(world.inner.rule_names().index("binding_compose"))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_dependent_edit("app.py", code, **options)


@pytest.mark.parametrize("path, template, defaults, separator", [
    ("app.py", "def NAME(ARGS): pass\n", ["None", "False", "True"], ", *, "),
    ("app.js", "function NAME(ARGS) {}\n", ["null", "false", "true"], ", "),
])
def test_varying_literal_kinds_keep_shared_grammar_facts(world, tmp_path, path, template, defaults, separator):
    lesson = None
    for name, args, key, default in [("show", "data", "trace", defaults[0]),
                                     ("save", "file, item, mode", "trim", defaults[1])]:
        before = template.replace("NAME", name).replace("ARGS", args)
        after = before.replace(")", f"{separator}{key}={default})")
        taught = world.preview_working_edits(path, after, parent=before, unit="auto" if lesson is None else None,
                                             instruction=f"give {name} keyword {key} default {default}",
                                             lesson_id=lesson)
        lesson, = taught["lesson_ids"]
    assert taught["pattern"] == "supported"
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        code = template.replace("NAME", "format").replace("ARGS", "x, y")
        cue = "give format keyword color default "
        for value in (defaults[2], "23"):
            preview = agent.preview_working_edits(path, code, instruction=cue + value)
            assert apply(tmp_path, preview, code) == code.replace(")", f"{separator}color={value})")
        for value in ("other", "x", "service.item", "x+1", "get(x)", "[1]"):
            with pytest.raises(ValueError, match="named group"):
                agent.preview_working_edits(path, code, instruction=cue + value)


def test_cli_reviews_an_instructed_second_example_then_uses_it_on_another_file(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    second = "fetch(order)\nfetch(extra)\n"
    third = "add(items[index], size)\n"
    original(root, {"a.py": "send(user)\n", "b.py": second, "c.py": third})
    (root / "a.py").write_text("post(user)\n")
    a, b, c = (tmp_path / name for name in ("a", "b", "c"))
    first = cli(root, "--file", "a.py", "--learn-edits", "--describe-edit", "route send through post",
                "--unit", "auto", "--save-session", a, code=2)
    assert first["unit"] == "call" and not first["patch"] and not first["questions"]
    flags = ["--file", "b.py", "--ask-edit", "route fetch through read", "--load-session", a]
    unknown = cli(root, *flags, code=2)
    assert unknown["pattern"] == "unknown_instruction" and not unknown["questions"]
    flags.extend(["--lesson", str(first["lesson_ids"][0])])
    multiple = cli(root, *flags, code=2)
    assert not multiple["questions"] and not multiple["patch"]
    offer = cli(root, *flags, "--target-site", "2:1", "--save-session", b, code=2)
    point = dict(line=2, column=1)
    assert not offer["patch"] and offer["before"] == offer["after"]
    assert offer["questions"] == [dict(**point, trial=True, described=True, covers=[point],
                                      options=dict(use="read(extra)", keep="fetch(extra)"))]
    answer = ["--file", "b.py", "--load-session", b, "--answer-edit", str(offer["request_id"])]
    declined = cli(root, *answer, "keep", code=2)
    assert not declined["patch"] and not declined["questions"]
    approved = cli(root, *answer, "use", "--save-session", c)
    assert approved["answered_site"] == point and approved["changed_sites"] == [point]
    assert apply(tmp_path, approved, second) == "fetch(order)\nread(extra)\n"
    next_request = cli(root, "--file", "c.py", "--ask-edit", "route add through emit", "--load-session", c)
    assert next_request["lesson_ids"] == first["lesson_ids"]
    assert apply(tmp_path, next_request, third) == "emit(items[index], size)\n"
    assert (root / "b.py").read_text() == second and (root / "c.py").read_text() == third


def test_a_reviewed_instruction_is_bound_to_the_input_and_must_reparse(world):
    first = world.preview_working_edits("a.py", "post(user)\n", parent="send(user)\n", unit="auto",
                                        instruction="route send through post")
    lesson, = first["lesson_ids"]
    path, body = "b.py", "fetch(order)\n"
    with pytest.raises(ValueError, match="(proposal|syntax)"):
        world.preview_working_edits(path, body, instruction="route fetch through read();_", lesson_id=lesson)
    assert len(world.s.nodes("BindingExample")) == 1
    query = world.preview_working_edits(path, body, instruction="route fetch through read", lesson_id=lesson)
    for args in (("x.py", body), (path, body + "\n")):
        with pytest.raises(ValueError, match="same working"):
            world.answer_working_edit(*args, query["request_id"], "use")
    with pytest.raises(ValueError, match="no longer current"):
        world.answer_working_edit(path, body, query["request_id"], "fixed")
    assert len(world.s.nodes("BindingExample")) == 1
    response = world.answer_working_edit(path, body, query["request_id"], "use")
    assert response["patch"] and response["pattern"] == "supported"
    with pytest.raises(ValueError, match="no longer current"):
        world.answer_working_edit(path, body, query["request_id"], "use")
    assert len(world.s.nodes("BindingExample")) == 2


def test_an_approved_instruction_retains_observed_scope_groups_and_new_local_name(world):
    from evaluation.repository_coding.taught_words import keywords

    (words, old, new), (words_2, before, after) = keywords()
    first = world.preview_working_edits("f.py", new, parent=old, unit="auto", instruction=words)
    question = world.preview_working_edits("g.py", before, lesson_id=first["lesson_ids"][0], instruction=words_2)
    assert question["questions"][0]["described"] and not question["patch"]
    initial, = world.s.nodes("BindingExample")
    preview = world.answer_working_edit("g.py", before, question["request_id"], "use")
    approved, = set(world.s.nodes("BindingExample")) - {initial}
    row, = code_practice.units(after, "python", first["unit"], typed_children=True)
    attrs = world.s.node(approved)["attrs"]
    assert attrs["result_subject"] == attrs["subject"] == row.subject
    assert attrs["result_groups"] == row.groups and attrs["result_reserved"] == row.reserved
    assert attrs["after"] == row.fields and preview["pattern"] == "supported"


def test_an_existing_output_in_another_function_or_file_needs_an_address(world):
    teach_route(world, "a.py", "call")
    ask = "route add through emit"
    current = "def f():\n    add(x)\n\ndef g():\n    emit(y)\n"
    query = world.preview_working_edits("a.py", current, instruction=ask)
    assert not query["patch"] and query["questions"] == [
        dict(candidates=[dict(line=2, column=5)], possible_results=[dict(line=5, column=5)])]
    explicit = world.preview_working_edits("a.py", current, instruction=ask, target_sites=["2:5"])
    assert explicit["changed"] == [2] and explicit["patch"]
    other = world.preview_working_files({"a.py": "add(x)\n", "b.py": "emit(y)\n"}, instruction=ask)
    assert not other["patch"]
    assert other["questions"][0]["possible_results"] == [dict(path="b.py", line=1, column=1)]


def test_teaching_from_a_nested_occurrence_rechecks_it_after_restart(world, tmp_path):
    words = "route fetch through read"
    first = world.preview_working_edits("a.py", "post(x)\n", parent="send(x)\n",
                                        instruction="route send through post", unit="auto")
    text = "π=outer(fetch(item), keep(unchanged))  # keep\n"
    request = world.preview_working_edits("b.py", text, instruction=words, lesson_id=first["lesson_ids"][0])
    assert not request["patch"]
    prompt, = request["questions"]
    assert prompt["options"] == {"use": "read(item)", "keep": "fetch(item)"}
    assert prompt["column"] == len("π=outer(".encode()) + 1
    world.save(tmp_path / "question")
    with closing(WorldAdapter.load(tmp_path / "question")) as answerer:
        reply = answerer.answer_working_edit("b.py", text, request["request_id"], "use")
        assert apply(tmp_path, reply, text) == text.replace("fetch", "read")
        assert reply["pattern"] == "supported"
        source = "outer(build(add(x, fn(y))), spare(n))\n"
        reuse = answerer.preview_working_edits("c.py", source, instruction="route add through collection")
        assert apply(tmp_path, reuse, source) == source.replace("add", "collection")


def test_nested_instruction_allows_disjoint_targets_and_returns_a_question_on_overlap(world, tmp_path):
    teach_route(world, "a.py", "call")
    text = "send(add(left), add(right))\n"
    words = "route add through emit"
    result = world.preview_working_edits("a.py", text, instruction=words, target_sites=["1:6", "1:17"])
    assert apply(tmp_path, result, text) == "send(emit(left), emit(right))\n"
    nested = "add(add(item))\n"
    both = world.preview_working_edits("a.py", nested, instruction=words, target_sites=["1:1", "1:5"])
    assert not both["patch"] and both["questions"] == [dict(overlap=True, candidates=[
        dict(line=1, column=1), dict(line=1, column=5)])]
    inner = world.preview_working_edits("a.py", nested, instruction=words, target_sites=["1:5"])
    assert apply(tmp_path, inner, nested) == "add(emit(item))\n"
    outer = world.preview_working_edits("a.py", nested, instruction=words, target_sites=["1:1"])
    assert apply(tmp_path, outer, nested) == "emit(add(item))\n"


def test_multiple_readings_of_one_byte_are_distinguished_by_the_instruction(world, tmp_path):
    teach_route(world, "a.py", "call")
    source = "add(x).running().value(y)\n"
    words = "route add through replace"
    result = world.preview_working_edits("b.py", source, instruction=words, target_sites=["1:1"])
    assert result["target_sites"] == result["changed_sites"] == [dict(line=1, column=1)]
    assert apply(tmp_path, result, source) == source.replace("add", "replace")
    with pytest.raises(ValueError, match="distinct"):
        world.preview_working_edits("b.py", source, instruction=words, target_sites=["1:1", "1:1"])
    local = world.preview_working_edits("b.py", "def f(replace):\n    outer(add(x))\n", instruction=words)
    assert not local["patch"] and local["questions"][0]["exception"] == "reserved"


def test_rendering_checks_nesting_even_if_the_proposed_ranges_are_inconsistent():
    source = "add(add(x))\n"

    def parse(text):
        return code_practice.units(text, "python", "call", nested=True, typed_children=True)

    readings = parse(source)
    outer, inner = readings
    assert [r.extent for r in readings] == [(0, 11), (4, 10)]
    with pytest.raises(ValueError, match="overlap"):
        code_practice._render_occurrences(source, readings, {0: outer.fields, 1: inner.fields}, parse)
    # A changed opaque argument must not silently erase a nested occurrence.
    for body in ("(name)", "(other(x))"):
        changed = outer.fields[:-1] + [(outer.fields[-1][0], body)]
        with pytest.raises(ValueError, match="syntax boundary"):
            code_practice._render_occurrences(source, readings, {0: changed}, parse)


def test_cli_one_group_can_select_a_repeated_edit_without_applying_it_elsewhere(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()
    source = "def one():\n    return (2, 2)\n\ndef two():\n    return 2\n"
    original(root, {"a.py": "x = 1\n", "b.py": "def f():\n    return 3\n", "c.py": source})
    lesson = []
    for name, before, after in (("a", "1", "7"), ("b", "3", "9")):
        path = root / f"{name}.py"
        path.write_text(path.read_text().replace(before, after))
        given = cli(root, "--file", path.name, "--learn-edits", "--unit", "integer", "--describe-edit",
                    f"switch {before} to {after}", *lesson, "--save-session", tmp_path / name, code=0 if lesson else 2)
        lesson = ["--load-session", tmp_path / name, "--lesson", str(given["lesson_ids"][0])]
    question = cli(root, "--file", "c.py", "--load-session", tmp_path / "b", "--ask-edit", "switch 2 to 5",
                   "--save-session", tmp_path / "choose", code=2)
    assert not question["patch"]
    options = question["scope_options"]
    assert [len(g["sites"]) for g in options["groups"]] == [3, 2]
    assert [(c["before"], c["use"]) for c in options["changes"]] == [("2", "5")] * 3
    answer = cli(root, "--file", "c.py", "--load-session", tmp_path / "choose", "--answer-edit",
                 str(question["request_id"]), options["groups"][1]["choice"], "--save-session", tmp_path / "used")
    assert answer["answered_sites"] == answer["changed_sites"] == options["groups"][1]["sites"]
    assert apply(tmp_path, answer, source) == source.replace("(2, 2)", "(5, 5)")
    repeat = cli(root, "--file", "c.py", "--load-session", tmp_path / "used", "--ask-edit", "switch 2 to 5",
                 code=2)
    assert repeat["scope_options"] == options and not repeat["patch"]
    assert (root / "c.py").read_text() == source


def test_rename_is_a_question_even_with_a_position_and_does_not_retain_the_source(world, tmp_path):
    from evaluation.repository_coding.declaration_review import teach

    teach(world)
    source = "class Box:\n    def test_open(self):\n        return 1  # marker_73571\n"
    options = dict(instruction="rename test_open as test_lid", target_sites=["2:9"])
    offer = world.preview_working_edits("box.py", source, **options)
    assert not offer["patch"] and offer["scope_options"]["rename"]
    assert offer["scope_options"]["changes"] == [dict(line=2, column=9, before="test_open", use="test_lid")]
    world.save(tmp_path / "pending")
    assert b"marker_73571" not in (tmp_path / "pending").read_bytes()
    with closing(WorldAdapter.load(tmp_path / "pending")) as agent:
        answer = agent.answer_working_edit("box.py", source, offer["request_id"], "use")
        expected = source.replace("test_open", "test_lid")
        assert apply(tmp_path, answer, source) == expected
        assert not agent.preview_working_edits("box.py", expected, **options)["patch"]
        with pytest.raises(ValueError, match="no longer current"):
            agent.answer_working_edit("box.py", source, offer["request_id"], "use")


@pytest.mark.parametrize("extra", ["obj.test_open()\n", "# test_open\n", 'x = "test_lid"\n', "def test_lid(): pass\n"])
def test_other_spellings_withhold_a_declaration_rename_even_in_another_file(world, extra):
    from evaluation.repository_coding.declaration_review import teach

    teach(world)
    source = "class Box:\n    def test_open(self):\n        return 1\n"
    result = world.preview_working_files({"box.py": source, "calls.py": extra},
                                         instruction="rename test_open as test_lid")
    assert not result["patch"] and not result.get("scope_options")
    assert result["questions"][0]["exception"] == "name_in_use"


def test_cli_declaration_changes_require_a_fresh_answer_after_inspection(tmp_path):
    from evaluation.repository_coding.guided_ozma import original

    root = tmp_path / "repo"
    root.mkdir()

    def sample(label):
        return f"class Employee:\n    def {label}(self):\n        return 5\n"

    source = sample("tenure")
    original(root, {"a.py": sample("total"), "b.py": sample("hours"), "c.py": source})
    lesson = []
    for name, before, after in (("a", "total", "sum_up"), ("b", "hours", "duration")):
        file = root / f"{name}.py"
        file.write_text(sample(after))
        given = cli(root, "--file", file.name, "--learn-edits", "--unit", "function_definition.name",
                    "--describe-edit", f"call {before} {after} instead", *lesson,
                    "--save-session", tmp_path / name, code=0 if lesson else 2)
        lesson = ["--load-session", tmp_path / name, "--lesson", str(given["lesson_ids"][0])]
    query = ["--file", "c.py", "--load-session", tmp_path / "b", "--ask-edit", "call tenure length instead"]
    pending = tmp_path / "pending"
    ask = cli(root, *query, "--save-session", pending, code=2)
    assert not ask["patch"] and ask["scope_options"]["rename"]
    message = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", root, *query,
                              "--save-session", tmp_path / "duplicate"],
                             cwd=ROOT, text=True, capture_output=True, timeout=30)
    assert message.returncode == 2 and "external callers" in message.stderr
    assert "'tenure' -> 'length'" in message.stderr and "--answer-edit" in message.stderr
    answer = cli(root, "--file", "c.py", "--load-session", pending,
                 "--answer-edit", str(ask["request_id"]), "use")
    assert apply(tmp_path, answer, source) == sample("length")
    assert (root / "c.py").read_text() == source


def arithmetic_rows(fn, inputs):
    return [{"inputs": {"n": n}, "output": fn(n)} for n in inputs]


def teach_arithmetic(world, name, function):
    study = world.learn_function(name, ["n"], arithmetic_rows(function, [-6, -4, 0, 1, 2, 5, 10]))
    reply = world.challenge_function(study["lesson_ids"][0], arithmetic_rows(function, [-67, 67]))
    assert reply["reusable"]


@pytest.mark.parametrize("path,unit,source", [
    ("a.py", None, 'read(3)\nread(7)\nread(12)\nleave(12)\nread("12")\nread(other())\n'),
    ("a.py", "call/argument_list", 'read(3)\nread(7)\nread(12)\nleave(12)\nread("12")\nread(other())\n'),
    ("a.js", "call_expression/arguments", "function run(){read(3);read(7);read(12);leave(12);}\n"),
    ("a.rs", "call_expression/arguments", "fn main(){read(3);read(7);read(12);leave(12);}\n"),
    ("a.py", "comparison_operator", "assert x == 3\nassert y == 7\nassert z == 12\nassert w != 12\n"),
])
def test_computed_edit_reviews_prior_outputs_and_leaves_other_syntax_alone(world, tmp_path, path, unit, source):
    teach_arithmetic(world, "rotate", lambda n: n + 1)
    working = source.replace("3", "4").replace("7", "8")
    first = world.preview_working_edits(path, working, parent=source, unit=unit)
    assert first["method"] == "computed" and first["calculations"] == ["rotate"]
    assert not first["questions"]
    result = apply(tmp_path, first, working)
    assert result == working.replace("12", "13", 1)
    lesson, = first["lesson_ids"]
    replay = world.preview_working_edits(path, result, lesson_id=lesson)
    assert not replay["patch"] and len(replay["questions"][0]["candidates"]) == 3


def test_computed_edit_remembers_results_per_file_even_if_positions_shift(world):
    teach_arithmetic(world, "rotate", lambda n: n + 1)
    first = world.preview_working_edits("a.py", "read(4)\nread(8)\n", parent="read(3)\nread(7)\n",
                                        unit="call/argument_list")
    lesson, = first["lesson_ids"]
    inputs = {"b.py": "read(8)\nread(22)\n", "a.py": "read(4)\nread(8)\nread(12)\n"}
    multi = world.preview_working_files(inputs, lesson_id=lesson, keep_lines=["b.py:2"])
    assert not multi["patch"]
    assert [q["path"] for q in multi["questions"][0]["candidates"]] == ["b.py"] + ["a.py"] * 3
    selected = world.preview_working_files(inputs, lesson_id=lesson, target_sites=["b.py:1", "a.py:3"])
    assert selected["changed"] == ["b.py:1", "a.py:3"]
    shifted = "other()\nread(9)\nread(22)\n"
    again = world.preview_working_edits("b.py", shifted, lesson_id=lesson)
    assert not again["changed"] and again["questions"][0]["candidates"] == [{"line": 2, "column": 1}]
    repeat = world.preview_working_edits("b.py", shifted, lesson_id=lesson, target_sites=["2", "3"])
    assert repeat["changed"] == [2] and "+read(10)" in repeat["patch"]


def test_computed_edit_asks_when_two_operators_fit_until_an_extra_example(world):
    teach_arithmetic(world, "square", lambda n: n * n)
    teach_arithmetic(world, "step", lambda n: n + 2)
    old, edited = "get(-1)\nget(2)\nget(3)\nget(5)\n", "get(1)\nget(4)\nget(3)\nget(5)\n"
    first = world.preview_working_edits("a.py", edited, parent=old, unit="call/argument_list")
    assert first["status"] == "needs_clarification" and not first["patch"]
    assert first["questions"][0]["computations"] == [
        {"function": "square", "value": "9"}, {"function": "step", "value": "5"}]
    new = edited.replace("get(3)", "get(9)")
    answer = world.preview_working_edits("a.py", new, parent=edited, lesson_id=first["lesson_ids"][0])
    assert answer["changed"] == [4] and "+get(25)" in answer["patch"]
    assert answer["calculations"] == ["square"]


def test_computed_edit_cli_learns_function_then_uses_it_on_another_file_after_restart(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    source = root / "first.py"
    source.write_text("read(3)\nread(7)\n")
    subprocess.run(["git", "add", "first.py"], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.name=Demo", "-c", "user.email=demo@example.test",
                    "commit", "-qm", "initial"], cwd=root, check=True)
    labels = tmp_path / "examples.json"
    draft, confirmed, shown, proposed = [str(tmp_path / n) for n in ("draft", "confirmed", "shown", "proposed")]

    def examples(*xs):
        return arithmetic_rows(lambda n: n + 1, xs)

    labels.write_text(json.dumps(dict(name="rotate", parameters=["n"], examples=examples(-4, 0, 1, 2, 5))))
    start = cli(root, "--learn-function", str(labels), "--save-session", draft)
    labels.write_text(json.dumps(dict(examples=examples(67))))
    checked = cli(root, "--learn-function", str(labels), "--lesson", str(start["lesson_ids"][0]),
                  "--load-session", draft, "--save-session", confirmed)
    assert checked["reusable"] and not start["reusable"]
    source.write_text("read(4)\nread(8)\n")
    learned = cli(root, "--learn-edits", "--file", source.name, "--unit", "call/argument_list",
                  "--load-session", confirmed, "--save-session", shown)
    assert not learned["patch"] and learned["method"] == "computed"
    fresh = root / "fresh.py"
    fresh.write_text("read(12)\nother(12)\n")
    args = ("--recall-edits", str(learned["lesson_ids"][0]), "--file", fresh.name)
    preview = cli(root, *args, "--load-session", shown, "--save-session", proposed)
    assert preview["calculations"] == ["rotate"] and preview["changed"] == [1]
    assert fresh.read_text() == "read(12)\nother(12)\n"
    fresh.write_text(apply(tmp_path, preview, fresh.read_text()))
    assert fresh.read_text() == "read(13)\nother(12)\n"
    repeat = cli(root, *args, "--load-session", proposed, code=2)
    assert not repeat["patch"] and repeat["questions"] == [{"candidates": [{"line": 1, "column": 1}]}]


def test_computed_edit_needs_a_target_when_only_the_number_is_observed(world):
    teach_arithmetic(world, "twice", lambda n: n * 2)
    parent, working = "a(3)\nb(4)\nc(7)\n", "a(6)\nb(8)\nc(7)\n"
    reply = world.preview_working_edits("a.py", working, parent=parent, unit="integer/*")
    assert not reply["patch"]
    assert reply["questions"] == [{"candidates": [{"line": 3, "column": 3}]}]
    selected = world.preview_working_edits("a.py", working, lesson_id=reply["lesson_ids"][0], target_sites=["3:3"])
    assert selected["changed"] == [3] and "+c(14)" in selected["patch"]


@pytest.mark.parametrize("suffix,unit,first,second,third", [
    (".py", "integer/*", "put(3)", "b = 7", "take(12)"),
    (".js", "number/*", "put(3);", "let b = 7;", "take(12);"),
    (".rs", "integer_literal/*", "fn a(){put(3);}", "fn b(){let b = 7;}", "fn c(){take(12);}"),
])
def test_auto_calculation_chooses_a_single_field_across_files(world, suffix, unit, first, second, third):
    teach_arithmetic(world, "rotate", lambda n: n + 1)
    a, b, c, d = (letter + suffix for letter in "abcd")
    sources = {a: first.replace("3", "4"), b: second.replace("7", "8"), c: third, d: ""}
    parents = {d: "", c: third, b: second, a: first}
    reply = world.preview_working_files(sources, parents=parents, unit="auto")
    assert reply["unit"] == unit and reply["calculations"] == ["rotate"]
    assert reply["selection"]["size"] == 3 and reply["selection"]["examples"] == 2
    assert reply["questions"][0]["candidates"][0]["path"] == c and not reply["patch"]
    selected = world.preview_working_files(sources, parents=parents, unit="auto", target_sites=[c + ":1"])
    assert selected["changed"] == [c + ":1"] and "+" + third.replace("12", "13") in selected["patch"]


def test_auto_calculation_preserves_the_common_context_and_file_boundaries(world):
    teach_arithmetic(world, "advance", lambda n: n + 1)
    working = {"a.py": "read(4)\n", "b.py": "get(8)\n", "c.py": "z=12\n", "d.py": "leave(x)\n"}
    original = working | {"a.py": "read(3)\n", "b.py": "get(7)\n"}
    reply = world.preview_working_files(working, parents=original, unit="auto", target_sites=["c.py:1"])
    assert reply["method"] == "computed" and not reply["patch"]
    assert reply["questions"][0]["missing_roles"] == ["argument_list", "call"]
    for parents in ({"a.py": "a(3)\nb(7)\n", "b.py": ""}, {"a.py": "a(3)\n", "b.py": "b(7)\n"}):
        moved = {"a.py": "a(4)\n", "b.py": "b(9)\n"}
        declined = world.preview_working_files(moved, parents=parents, unit="auto")
        assert not declined["patch"] and declined["pattern"] == "need_unit"
    for files, extra in [({"a.py": "a(4)", "b.js": "b(8)"}, {}),
                         (working, {"instruction": "advance each"})]:
        with pytest.raises(ValueError, match="one language"):
            world.preview_working_files(files, parents=files, unit="auto", **extra)


@pytest.mark.parametrize("old,new,conflicts", [
    ("send({})", "obj.check({})", []),
    ("send({})", "send(mode={})", []),
    ("send({})", "obj.check(mode={})", []),
    ("send({})", "obj.check(mode=check({}))", ["check"]),
    ("send({})", "send(mode=mode({}))", ["mode"]),
    ("send(mode={})", "send(mode, {})", ["mode"]),
    ("send(obj.mode, {})", "send(mode, {})", ["mode"]),
    ("send('mode', {})", "send(mode, {})", ["mode"]),
    ("send({})", "mode.check({})", ["mode"]),
    ("send({})", "check(mode, {})", ["check", "mode"]),
])
def test_block_bindings_distinguish_keyword_and_attribute_names_from_local_reads(world, old, new, conflicts):
    def examples(pattern):
        return "".join(f"def {fn}():\n    {pattern.format(x)}\n" for fn, x in zip("ab", "xy"))

    lesson = world.preview_working_edits("demo.py", examples(new), parent=examples(old), unit="block/*")
    src = f"def main(check, mode):\n    ready()\n    {old.format('z')}\n    finish()\n"
    reply = world.preview_working_edits("task.py", src, lesson_id=lesson["lesson_ids"][0],
                                        within=True, target_sites=["2"])
    if conflicts:
        assert reply["questions"] == [dict(line=2, column=5, exception="reserved", bindings=conflicts)]
        assert not reply["patch"]
    else:
        assert not reply["questions"] and "+    " + new.format("z") in reply["patch"]


def test_method_name_in_the_enclosing_class_is_not_a_local_use_in_an_attribute(world, tmp_path):
    before = "def a(self, mode):\n    save(x)\ndef b(self, mode):\n    save(y)\n"
    after = before.replace("save(", "self.check(mode, ")
    lesson = world.preview_working_edits("method.py", after, parent=before, unit="function_definition.body/*")
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        src = "class C:\n    def check(self, mode, x): pass\n    def f(self, mode):\n        ready()\n        save(z)\n"
        args = dict(lesson_id=lesson["lesson_ids"][0], within=True, target_sites=["4"])
        preview = agent.preview_working_edits("next.py", src, **args)
        assert "+        self.check(mode, z)" in preview["patch"]
        different = agent.preview_working_edits("next.py", src.replace("f(self, mode)", "f(self)"), **args)
        assert not different["patch"] and different["questions"][0]["bindings"] == ["mode"]


@pytest.mark.parametrize("path, before", [
    ("rates.py", "def run():\n    log(12)\n    echo(12)\n"),
    ("rates.js", "function run() {\n    log(12);\n    echo(12);\n}\n"),
])
def test_alternative_kinds_can_teach_a_new_type_of_literal(world, tmp_path, path, before):
    result = "'monthly'"
    number = "integer" if path.endswith(".py") else "number"
    unit = number + "|string"
    with pytest.raises(ValueError, match="number of syntax units"):
        world.preview_working_edits(path, before.replace("12", result), parent=before, unit=number)
    demo = world.preview_working_edits(path, before.replace("12", result), parent=before, unit=unit)
    assert demo["pattern"] == "supported"
    world.save(tmp_path / "memory")
    target = before.replace("log", "notify").replace("echo(12)", "echo(10)").replace("    ", "\t")
    with closing(WorldAdapter.load(tmp_path / "memory")) as restored:
        proposal = restored.preview_working_edits(path, target, lesson_id=demo["lesson_ids"][0])
    assert proposal["changed"] == [2] and proposal["unit"] == unit
    assert apply(tmp_path, proposal, target) == target.replace("12", result)


def test_alternative_kinds_cannot_bypass_a_reserved_python_name(world):
    before = "def run(fee):\n    log(12)\n    echo(12)\n"
    demo = world.preview_working_edits("rates.py", before.replace("12", "fee"),
                                       parent=before, unit="integer|identifier")
    proposal = world.preview_working_edits("other.py", before.replace("log", "notify"),
                                           lesson_id=demo["lesson_ids"][0])
    assert not proposal["patch"] and [q["exception"] for q in proposal["questions"]] == ["reserved"] * 2


def test_alternative_kinds_report_outermost_occurrences_in_original_byte_order():
    text = "é = wrap(3, visit(5))\nrecord = 7\n"
    outer = code_practice.units(text, "python", "integer|call")
    assert [(r.line, r.column, r.context[0]) for r in outer] == [(1, 6, "call"), (2, 10, "integer")]
    assert "".join(r.render(r.fields) for r in outer) == text
    nested = code_practice.units(text, "python", "call|integer", nested=True)
    assert [r.context[0] for r in nested] == ["call", "integer", "call", "integer", "integer"]
    assert [text.encode()[slice(*r.extent)].decode() for r in nested] == [r.body(r.fields) for r in nested]


@pytest.mark.parametrize("unit", ["integer|", "|integer", "integer||identifier", "missingkind|identifier",
                                  "integer|integer", "integer|identifier.unknownfield"])
def test_every_alternative_must_be_a_distinct_known_kind(unit):
    with pytest.raises(ValueError):
        code_practice.units("total = 3\n", "python", unit)
