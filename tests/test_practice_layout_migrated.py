"""Transfer by value while retaining each record's original separators."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


@pytest.mark.parametrize(("path", "header", "end", "footer"), [
    ("ports.py", "", "\n", ""), ("ports.mjs", "", ";\n", ""), ("ports.rs", "fn f() {\n", ";\n", "}\n"),
])
@pytest.mark.parametrize("training", ["tight", "trailing", "both"])
def test_the_target_keeps_its_own_indentation_and_trailing_separator(world, tmp_path, path, header, end, footer, training):
    def show(head, rows):
        return header + "".join(head + "(" + row + ")" + end for row in rows) + footer

    def example(x, y, close):
        return f"\n    {x},\n    {y},\n" if close else f"{x}, {y}"

    def examples(tag, swapped):
        names = [("base", "addr"), ("entry.port", "table[i]")]
        forms = [training == "trailing", training != "tight"]
        return show(tag, [example(*(pair[::-1] if swapped else pair), form)
                          for pair, form in zip(names, forms, strict=True)])

    proposal = world.preview_working_edits(path, examples("bind", True), parent=examples("open", False), unit="auto")
    assert proposal["pattern"] == "supported" and not proposal["patch"]
    assert proposal["selection"].get("separators")
    lesson, = proposal["lesson_ids"]
    world.save(tmp_path / "state")
    fresh = show("open", ["\r\n\tvalue[1],   socket(),\r\n", "a,b", "x, \n     y", "one", "a, b, c"])
    expected = show("bind", ["\r\n\tsocket(),   value[1],\r\n", "b,a", "y, \n     x"]).removesuffix(footer)
    expected += show("open", ["one", "a, b, c"]).removeprefix(header)
    with closing(WorldAdapter.load(tmp_path / "state")) as saved:
        target = "active_" + path
        result = saved.preview_working_edits(target, fresh, lesson_id=lesson)
        assert apply(dict(path=target, working=fresh), result) == expected
        assert not saved.preview_working_edits(target, expected, lesson_id=lesson)["patch"]


def demo(agent):
    old = "old(item, id)\nold(\n    value,\n    key,\n)\n"
    new = "new(id, item)\nnew(\n    key,\n    value,\n)\n"
    return agent.preview_working_edits("pairs.py", new, parent=old, unit="auto")


def test_keep_counterexamples_and_comments_intact(world):
    lesson, = demo(world)["lesson_ids"]
    text = "old(\n x, # attached\n y,\n)\nold(a,  b)\nold(q, w)\nold(e,f,)\n"
    result = world.preview_working_edits("later.py", text, lesson_id=lesson, keep_lines=[6], target_sites=[1, 5, 6])
    assert result["changed"] == [5]
    assert apply(dict(path="later.py", working=text), result) == text.replace("old(a,  b)", "new(b,  a)")
    assert not world.preview_working_edits("later.py", text, lesson_id=lesson, target_sites=[6])["patch"]


def test_preserve_a_disputed_scope_and_show_actual_bytes_when_a_value_needs_an_answer(world, tmp_path):
    before = "a = add(x, 0)\nb = add(y,0,)\nc = add(u,2)\nadd(\n  points[i],\n   1,\n)\n"
    after = before.replace("add(x, 0)", "put(0, x)").replace("add(y,0,)", "put(0,y,)")
    # A changed constant cannot distinguish the scopes. Give a clear case too.
    before += "add(p,  0,)\n"
    after += "add(p,  0,)\n"
    options = dict(parent=before, unit="auto")
    pending = world.preview_working_edits("choice.py", after, **options)
    assert not pending["patch"] and pending["questions"][0]["line"] == 8
    world.save(tmp_path / "scope")
    with closing(WorldAdapter.load(tmp_path / "scope")) as first:
        wide = first.preview_working_edits("choice.py", after, **options, scope_answer=(pending["request_id"], "yes"))
        assert wide["changed"] == [8]
        assert wide["questions"][0]["options"] == dict(carry="put(2,u)", fixed="put(0,u)", keep="add(u,2)")
        first.save(tmp_path / "field")
    with closing(WorldAdapter.load(tmp_path / "field")) as second:
        yes = second.answer_working_edit("choice.py", after, wide["request_id"], "carry")
        expected = after.replace("add(p,  0,)", "put(0,  p,)").replace("add(u,2)", "put(2,u)")
        expected = expected.replace("add(\n  points[i],\n   1,\n)", "put(\n  1,\n   points[i],\n)")
        assert apply(dict(path="choice.py", working=after), yes) == expected
    with closing(WorldAdapter.load(tmp_path / "scope")) as first:
        narrow = first.preview_working_edits("choice.py", after, **options, scope_answer=(pending["request_id"], "no"))
        reply = first.answer_working_edit("choice.py", after, narrow["request_id"], "carry")
        assert apply(dict(path="choice.py", working=after), reply) == after.replace("add(u,2)", "put(2,u)")


def test_a_changed_separator_is_part_of_the_demonstrated_edit(world):
    before = "take(a, b)\ntake(c, d)\ntake(e, f)\n"
    after = "send(b,a)\nsend(d,c)\ntake(e, f)\n"
    result = world.preview_working_edits("spacing.py", after, parent=before, unit="auto")
    assert result["pattern"] == "supported" and not result["selection"].get("separators")
    assert "+send(f,e)" in result["patch"]


@pytest.mark.parametrize("damage", ["withdraw", "shape", "edge", "rule"])
def test_layout_projection_needs_observations(world, damage):
    if damage == "rule":
        learn.practice(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_retain_layout"))
    reply = demo(world)
    lesson = NodeID(reply["lesson_ids"][0])
    if damage == "withdraw":
        learn.withdraw(world, lesson, next(iter(world.s.neighbours(lesson, "binding_example"))))
    elif damage == "shape":
        world.s.set_attr(lesson, "separators", [])
    elif damage == "edge":
        view, = world.s.neighbours(lesson, "uses_ranges")
        world.s.remove_edge(lesson, "uses_ranges", view)
    again = world.preview_working_edits("more.py", "old(a, b)\nold(x,y,)\n", lesson_id=lesson.value)
    assert not again["patch"]
