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
    result = world.preview_working_edits("later.py", text, lesson_id=lesson, keep_lines=[6], target_sites=["1", "5", "6"])
    assert result["changed"] == [5]
    assert apply(dict(path="later.py", working=text), result) == text.replace("old(a,  b)", "new(b,  a)")
    assert not world.preview_working_edits("later.py", text, lesson_id=lesson, target_sites=["6"])["patch"]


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


@pytest.mark.parametrize("classified", [False, True])
def test_separators_on_an_inventory_strip_are_evidence_not_output(world, classified):
    def stamp(tag, x, y):
        return [("series", tag), ("item", x), ("item", y)]

    def marks(join, tail):
        split = ("link", join)
        stop = ("end", "▷")
        return ([(), (("begin", "◁"),), (split,), (split, stop) if tail else (stop,)], ())

    def contents(values, tail):
        tag, x, y = values
        return [tag, ("begin", "◁"), x, ("link", "∥"), y] + ([("link", "∥")] if tail else []) + [("end", "▷")]

    rows = []
    for i, (x, y) in enumerate([(1, 2), (5, 7)]):
        old = stamp("local", x, y)
        new = stamp("sent", y, x)
        form = marks("∥", i)
        rows.append(dict(index=i, before=contents(old, i), after=contents(new, i), named=[0, 2, 4],
                         result_named=[0, 2, 4], separators=form, result_separators=form))
    def kinds(first, last):
        return (("label", (), 0, False, False), first, last)

    package = ("tray", ("package",), 2, True, True)
    weight = ("gram", ("mass",), 0, False, False)
    if classified:
        rows[0]["value_kinds"] = kinds(package, weight)
        rows[1]["value_kinds"] = kinds(weight, package)
    before, after = (sum((row[side] for row in rows), []) for side in ("before", "after"))
    ranges = {"strip/*": [(0, 6), (6, 13)]}
    view = learn.compare_ranges(world, before, after, original=ranges, revised=ranges, structures=True)
    world.s.set_attr(view, "observations", [
        dict(unit="strip/*", variants=[dict(unit="strip", depth=0, opened=[], pairs=rows)])])
    world.s.tick()
    selection = world.s.node(view)["attrs"]["selection"]
    assert selection["unit"] == "strip" and selection["separators"] == (marks("∥", False), marks("∥", True))
    lesson = learn.practice(world, unit="strip")
    world.s.add_edge(lesson, "uses_ranges", view)
    for i, (x, y) in enumerate([(1, 2), (5, 7)]):
        learn.observe(world, lesson, stamp("local", x, y), stamp("sent", y, x), separators=marks("∥", i),
                      value_kinds=rows[i].get("value_kinds"), site=f"bin{i}")
    invalid = (marks("∥", True)[0], (5,))
    layouts = [marks("∥", False), marks("∥", True), marks("∦", False), marks("∦", True), invalid, None]
    document = {"separators": layouts}
    if classified:
        box = ("box", ("package",), 3, True, True)
        kilo = ("kilo", ("mass",), 0, False, False)
        net = ("net", ("mass",), 1, True, False)
        layouts.extend([marks("∥", False)] * 4)
        document["value_kinds"] = [kinds(box, kilo), kinds(kilo, box)] * 3 + [
            kinds(box, box), kinds(kilo, kilo), kinds(net, box), None]
    request = learn.request(world, lesson, [stamp("local", 8, 9)] * len(layouts), document=document)
    reply = world.s.node(request)["attrs"]
    assert reply["predictions"] == [dict(index=i, output=stamp("sent", 9, 8)) for i in (0, 1)]


def test_a_disagreement_about_which_value_to_move_still_needs_help(world):
    before = "attach(t, t)\nattach(r,r,)\nattach(x, y)\nattach(p,p)\n"
    after = before.replace("attach(t, t)", "other(t, t)").replace("attach(r,r,)", "other(r,r,)")
    proposal = world.preview_working_edits("array.py", after, parent=before, unit="auto")
    assert proposal["changed"] == [4] and proposal["questions"][0]["line"] == 3
    assert "other(x" not in proposal["patch"]


def test_a_change_to_an_unnamed_operator_does_not_project_away(world):
    old = "open(a + b, k)\nopen(c + d, m)\nopen(u - y, z)\n"
    new = "open(a * b, k)\nopen(c * d, m)\nopen(u - y, z)\n"
    reply = world.preview_working_edits("expr.py", new, parent=old, unit="auto")
    assert not reply["patch"]
    assert not reply["selection"].get("separators")


def test_a_bound_callee_is_protected_across_layouts(world):
    result = demo(world)
    lesson, = result["lesson_ids"]
    body = "def use(old):\n    return old(x,  y,)\n"
    guarded = world.preview_working_edits("local.py", body, lesson_id=lesson)
    assert not guarded["patch"]
    assert guarded["questions"][0]["exception"] == "reserved"


def test_new_examples_cannot_silently_rewrite_the_intervening_material(world):
    lesson, = demo(world)["lesson_ids"]
    with pytest.raises(ValueError, match="syntax units"):
        world.preview_working_edits("new.py", "new(d, c)\n", parent="old(c,d,)\n", lesson_id=lesson)
    contradictory = world.preview_working_edits("new.py", "new(c, d)\nold(v,w,)\n",
                                               parent="old(c, d)\nold(v,w,)\n", lesson_id=lesson)
    assert not contradictory["patch"]


@pytest.mark.parametrize(("path", "header", "end", "footer"), [
    ("usage.py", "", "\n", ""), ("usage.mjs", "", ";\n", ""), ("usage.rs", "fn f() {\n", ";\n", "}\n"),
])
def test_repeat_on_a_longer_sequence_with_no_separate_head(world, tmp_path, path, header, end, footer):
    def doc(*lines):
        return header + "".join(line + end for line in lines) + footer

    old = doc('["box", a, b, c]', '["box",\n  row.owner,\n  sizes[k],\n  value,\n]')
    new = doc('["stack", c, a, b]', '["stack",\n  value,\n  row.owner,\n  sizes[k],\n]')
    learned = world.preview_working_edits(path, new, parent=old, unit="auto")
    assert learned["selection"].get("separators") and not learned["patch"]
    lesson, = learned["lesson_ids"]
    world.save(tmp_path / "records")
    control = ['["stack",a,b,c]', '["other", y, z, i]', '["box", y, z]', '["box",a,b,c,d,]']
    fresh = doc('["box",   pairs[2],5, "Σ",]', *control, '[\n  "box", 1,\n 2,\n3\n]')
    expected = doc('["stack",   "Σ",pairs[2], 5,]', *control, '[\n  "stack", 3,\n 1,\n2\n]')
    with closing(WorldAdapter.load(tmp_path / "records")) as saved:
        reply = saved.preview_working_edits(path, fresh, lesson_id=lesson)
        assert apply(dict(path=path, working=fresh), reply) == expected
        assert not saved.preview_working_edits(path, expected, lesson_id=lesson)["patch"]
    if path.endswith(".py"):
        import ast

        before, after = (ast.literal_eval(ast.parse(text).body[-1].value) for text in (fresh, expected))
        assert before == ["box", 1, 2, 3] and after == ["stack", 3, 1, 2]


@pytest.mark.parametrize(("path", "cases"), [
    ("parts.py", ["part=x, id=b", "*parts, y", "x, *items", "*p, *q", "**p, **q", "p=x, **items"]),
    ("parts.mjs", ["x, ...items", "...items, z", "...p, ...q"]),
])
def test_a_positional_exchange_needs_compatible_fields_after_restart(world, tmp_path, path, cases):
    before = "left(item, id)\nleft(\n    value,\n    key,\n)\n"
    after = "right(id, item)\nright(\n    key,\n    value,\n)\n"
    lesson, = world.preview_working_edits(path, after, parent=before, unit="auto")["lesson_ids"]
    controls = "".join(f"left({args},)\n" for args in cases)
    source = controls + "left(keys[0],  9,)\n"
    world.save(tmp_path / "session")
    with closing(WorldAdapter.load(tmp_path / "session")) as saved:
        result = saved.preview_working_edits(path, source, lesson_id=lesson)
        assert apply(dict(path=path, working=source), result) == controls + "right(9,  keys[0],)\n"
        forced = saved.preview_working_edits(path, source, lesson_id=lesson, target_sites=["1:1"])
        assert not forced["patch"]


def test_a_keyword_mixed_into_a_call_does_not_break_the_rest_of_the_file(world):
    lesson, = demo(world)["lesson_ids"]
    source = "old(x, option=value)\nold(a,  b)\nold(*extras, k=value)\n"
    result = world.preview_working_edits("ports.py", source, lesson_id=lesson)
    assert apply(dict(path="ports.py", working=source), result) == source.replace("old(a,  b)", "new(b,  a)")


def test_a_spread_in_another_role_cannot_distinguish_two_scopes(world):
    before = "x = left(a, b)\ny = left(r, s)\nleft(*args, q)\nz = left(k, m)\n"
    after = before.replace("left(a, b)", "right(b, a)").replace("left(r, s)", "right(s, r)")
    result = world.preview_working_edits("pair.py", after, parent=before, unit="auto")
    assert not result["questions"] and result["shared_units"]
    assert apply(dict(path="pair.py", working=after), result) == after.replace("left(k, m)", "right(m, k)")


def test_an_observed_prefix_can_move_with_its_value(world):
    before = "left(*a, b)\nleft(*r,s,)\n"
    after = "right(b, *a)\nright(s,*r,)\n"
    learned = world.preview_working_edits("learn.py", after, parent=before, unit="auto")
    lesson, = learned["lesson_ids"]
    source = "left(*items,  tag)\nleft(a, b)\nleft(-cost, 42)\n"
    reply = world.preview_working_edits("more.py", source, lesson_id=lesson)
    assert apply(dict(path="more.py", working=source), reply) == source.replace("left(*items,  tag)", "right(tag,  *items)")


def test_compare_complete_examples_before_mixing_different_operands(world, tmp_path):
    before = "display(*first, last)\ndisplay(item, *more,)\n"
    after = "report(last, *first)\nreport(*more, item,)\n"
    reply = world.preview_working_edits("logs.py", after, parent=before, unit="auto")
    lesson, = reply["lesson_ids"]
    world.save(tmp_path / "diagonal")
    source = "display(*one, *two)\ndisplay(i, j)\ndisplay(values[i],  *rest)\ndisplay(*rest, 7,)\n"
    expected = "display(*one, *two)\ndisplay(i, j)\nreport(*rest,  values[i])\nreport(7, *rest,)\n"
    with closing(WorldAdapter.load(tmp_path / "diagonal")) as saved:
        result = saved.preview_working_edits("events.py", source, lesson_id=lesson)
        assert apply(dict(path="events.py", working=source), result) == expected
        saved.s.set_attr(NodeID(lesson), "value_kinds", None)
        assert not saved.preview_working_edits("events.py", source, lesson_id=lesson)["patch"]


def test_postfix_marker_is_distinct_in_a_new_array(world):
    before = '["low", a, b];\n["low", c,d,];\n'
    after = '["upper", b, a];\n["upper", d,c,];\n'
    reply = world.preview_working_edits("positions.mjs", after, parent=before, unit="auto")
    lesson, = reply["lesson_ids"]
    source = '["low", x++, y];\n["low", 3, p[k]];\n["low", ...options, t];\n'
    expected = source.replace('["low", 3, p[k]]', '["upper", p[k], 3]')
    result = world.preview_working_edits("cells.mjs", source, lesson_id=lesson)
    assert apply(dict(path="cells.mjs", working=source), result) == expected


@pytest.mark.parametrize("together", [True, False])
def test_only_attached_demonstrations_authorise_a_kind_of_value(world, tmp_path, together):
    before = "left(item, id)\nleft(\n    value,\n    key,\n)\n"
    after = "right(id, item)\nright(\n    key,\n    value,\n)\n"
    old, new = "left(not ready, msg)\n", "right(msg, not ready)\n"
    learning = world.preview_working_edits("pair.py", after + (new if together else ""),
                                           parent=before + (old if together else ""), unit="auto")
    lesson, = learning["lesson_ids"]
    source = "left(not queue.empty,  'done',)\nleft(t, output)\nleft(*keys, obj)\n"
    limited = source.replace("left(t, output)", "right(output, t)")
    expanded = limited.replace("left(not queue.empty,  'done',)", "right('done',  not queue.empty,)")
    world.save(tmp_path / "first")

    def check(agent, expected):
        result = agent.preview_working_edits("events.py", source, lesson_id=lesson)
        assert apply(dict(path="events.py", working=source), result) == expected

    with closing(WorldAdapter.load(tmp_path / "first")) as agent:
        if not together:
            check(agent, limited)
            further = agent.preview_working_edits("more.py", new, parent=old, lesson_id=lesson)
            assert further["pattern"] == "supported" and not further["patch"]
        check(agent, expanded)
        agent.save(tmp_path / "second")
    with closing(WorldAdapter.load(tmp_path / "second")) as restored:
        check(restored, expanded)
        evidence = restored.s.neighbours(NodeID(lesson), "binding_example")
        record, = [node for node in evidence if restored.s.node(node)["attrs"]["before"][1][1] == "not ready"]
        learn.withdraw(restored, NodeID(lesson), record)
        check(restored, limited)
        restored.save(tmp_path / "final")
    with closing(WorldAdapter.load(tmp_path / "final")) as final:
        check(final, limited)
