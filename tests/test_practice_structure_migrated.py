"""Infer how much structure to expose from more than one working edit."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def contents(tag, a, b):
    return [("action", tag), ("entry", a), ("entry", b)]


def compare(world, answer):
    before = contents("accept", "a", 1) + contents("accept", "b", 2)
    after = contents("record", 1, "a") + contents("record", 2, "b")
    spans = {"box/*": [(0, 3), (3, 6)]}
    view = learn.compare_ranges(world, before, after, original=spans, revised=spans, structures=True)
    query = world.s.node(view)["attrs"]["selection"]
    assert query["status"] == "inspect" and query["structures"]
    option, = query["options"]
    assert option["indices"] == [0, 1]
    world.s.set_attr(view, "observations", answer)
    world.s.tick()
    attrs = world.s.node(view)["attrs"]
    assert attrs["observations"] is None
    return attrs["selection"]


def readings():
    pairs = [dict(index=i, before=contents("accept", name, number), after=contents("record", number, name),
                  named=[0, 1, 2]) for i, (name, number) in enumerate([("a", 1), ("b", 2)])]
    opaque = [dict(index=i, before=[("box", str(p["before"]))], after=[("box", str(p["after"]))],
                   named=[0]) for i, p in enumerate(pairs)]
    return [dict(unit="box/*", variants=[dict(unit="box", depth=0, pairs=opaque),
                                         dict(unit="box/items", depth=1, pairs=pairs)])]


def test_a_varying_record_can_be_a_single_value_or_a_list_of_parts(world):
    result = compare(world, readings())
    assert result["status"] == "selected" and result["examples"] == 2
    assert result["unit"] == "box/items" and result["alternatives"] == [result["unit"]]
    assert result["structures"]


@pytest.mark.parametrize("damage", ["missing", "duplicate", "short", "unbound", "role", "unlabelled",
                                     "discarded", "no_inputs", "same", "mismatched_name"])
def test_incomplete_or_unsupported_readings_do_not_select_a_view(world, damage):
    rows = readings()
    pairs = rows[0]["variants"][1]["pairs"]
    if damage == "missing":
        rows.clear()
    if damage == "duplicate":
        pairs[1]["index"] = 0
    if damage == "short":
        pairs.pop()
    if damage == "unbound":
        pairs[1]["after"][1] = ("entry", 4)
    if damage == "role":
        for p in pairs:
            p["after"][1] = ("weight", p["after"][1][1])
    if damage == "unlabelled":
        for p in pairs:
            p["named"] = [1, 2]
    if damage == "discarded":
        for p in pairs:
            p["after"].pop()
    if damage == "no_inputs":
        pairs[1]["before"] = list(pairs[0]["before"])
    if damage == "same":
        for p in pairs:
            p["after"] = list(p["before"])
    if damage == "mismatched_name":
        rows[0]["unit"] = "other/*"
    assert compare(world, rows)["status"] == "need_unit"


def test_competing_structures_are_not_broken_by_iteration_order(world):
    candidates = readings()
    choice = readings()[0]["variants"][1]
    choice["unit"] = "box/other"
    for p in choice["pairs"]:
        p["after"][1], p["after"][2] = p["after"][2], p["after"][1]
    variants = candidates[0]["variants"]
    variants.append(choice)
    for _ in range(2):
        assert compare(world, candidates) == dict(status="ambiguous_unit", alternatives=["box/items", "box/other"])
        variants.reverse()


@pytest.mark.parametrize("file, header, end, selector", [
    ("route.py", "", "\n", "call/argument_list"),
    ("route.mjs", "", ";\n", "call_expression/arguments"),
    ("route.rs", "fn go(){\n", ";\n", "call_expression/arguments"),
])
def test_transfer_moves_unopened_arguments_after_a_restart(world, file, header, end, selector, tmp_path):
    def source(*calls):
        return header + "".join(call + end for call in calls) + ("}\n" if header else "")

    parent = source("place(read(x), 2)", "place(person.name, i+3)")
    working = source("put(2, read(x))", "put(i+3, person.name)")
    answer = world.preview_working_edits(file, working, parent=parent, unit="auto")
    assert answer["pattern"] == "supported" and not answer["patch"]
    assert answer["unit"] == selector and answer["selection"]["examples"] == 2
    lesson, = answer["lesson_ids"]
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as agent:
        path = "another_" + file
        start = source("place(rows[index], new_key(a,b))", "other(rows[index], 4)", "place(a, b, c)")
        expected = source("put(new_key(a,b), rows[index])", "other(rows[index], 4)", "place(a, b, c)")
        replay = agent.preview_working_edits(path, start, lesson_id=lesson)
        assert apply(dict(path=path, working=start), replay) == expected
        assert not agent.preview_working_edits(path, expected, lesson_id=lesson)["patch"]


def test_a_pair_across_files_does_not_expand_the_teacher_scope(world):
    parents = {"a.py": "see(row.x, key)\n", "b.py": "see(tile(i), alt)\n", "c.py": "see(y, t)\nsee(z, r)\n"}
    working = parents | {"a.py": "give(key, row.x)\n", "b.py": "give(alt, tile(i))\n"}
    result = world.preview_working_files(working, parents=parents, unit="auto", target_sites=["c.py:2"])
    assert result["pattern"] == "supported" and result["unit"] == "call/argument_list"
    assert result["changed"] == ["c.py:2"]
    assert "+give(r, z)" in result["patch"] and "+give(t, y)" not in result["patch"]


@pytest.mark.parametrize("name", ["binding_choose_unit", "binding_choose_projection"])
def test_no_host_choice_when_the_native_rule_is_absent(world, name):
    learn.practice(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(name))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_working_edits("edit.py", "draw(b, a)\ndraw(y, x)\n",
                                    parent="show(a, b)\nshow(x, y)\n", unit="auto")


@pytest.mark.parametrize(("file", "header", "end", "footer"), [
    ("rows.py", "", "\r\n", ""),
    ("rows.mjs", "", ";\n", ""),
    ("rows.rs", "fn main() {\n", ";\n", "}\n"),
])
def test_reuse_a_field_in_a_longer_sequence(world, tmp_path, file, header, end, footer):
    def body(*rows):
        return header + "".join(row + end for row in rows) + footer

    old = body("[a, 0, b]", "[record.item, 0, weights[k]]")
    new = body("[b, 1, a, b]", "[weights[k], 1, record.item, weights[k]]")
    lesson = world.preview_working_edits(file, new, parent=old, unit="auto")
    assert lesson["pattern"] == "supported" and not lesson["patch"], lesson
    assert lesson["selection"]["structures"] and lesson["selection"]["examples"] == 2
    lesson_id, = lesson["lesson_ids"]
    world.save(tmp_path / "rows")

    path = "remaining_" + file
    controls = ["[n, 2, table[j]]", "[m, 1, n, m]", "[short, 0]"]
    original = body("[x + y, 0, items[i].amount]", *controls, "[z, 0, delta]")
    expected = body("[items[i].amount, 1, x + y, items[i].amount]", *controls, "[delta, 1, z, delta]")
    with closing(WorldAdapter.load(tmp_path / "rows")) as saved:
        proposal = saved.preview_working_edits(path, original, lesson_id=lesson_id)
        assert apply(dict(path=path, working=original), proposal) == expected, proposal
        assert not saved.preview_working_edits(path, expected, lesson_id=lesson_id)["patch"]
        assert not saved.preview_working_edits(path, body(*controls), lesson_id=lesson_id)["patch"]

    extra = "[u, 0, v]"
    conflicting = new.replace("record.item, weights[k]", "record.item, record.item")
    refuse = world.preview_working_edits(file, conflicting.removesuffix(footer) + body(extra).removeprefix(header),
                                        parent=old.removesuffix(footer) + body(extra).removeprefix(header), unit="auto")
    assert not refuse["patch"] and not refuse["lesson_ids"], refuse


@pytest.mark.parametrize("fault", [None, "invented", "two_columns", "unnamed", "long", "brackets", "number"])
def test_questioned_views_can_explain_changed_text_with_a_shared_capture(world, fault):
    choices = readings()
    pairs = choices[0]["variants"][1]["pairs"]
    for row, letter in zip(pairs, ("甲", "乙"), strict=True):
        value = letter * 4097 if fault == "long" else letter
        row["before"] = contents("monitor", f"値({value})", 25)
        row["after"] = contents("monitor", f"📡[{value}]", 25)
        if fault == "two_columns":
            row["after"][2] = ("entry", 30)
        if fault == "unnamed":
            row["named"] = [0, 2]
        if fault == "number":
            row["before"][1] = ("entry", row["index"] + 1)
        if fault == "brackets":
            row["before"][1] = ("entry", value)
    if fault == "invented":
        pairs[1]["after"][1] = ("entry", "📡[丙]")
    selection = compare(world, choices)
    if fault:
        assert selection["status"] == "need_unit"
    else:
        assert selection["unit"] == "box/items" and selection["frame"]


@pytest.mark.parametrize(("path", "start", "stop", "end", "explicit"), [
    ("graph.py", "", "", "\n", "call/argument_list"),
    ("graph.js", "", "", ";\n", "call_expression/arguments"),
    ("graph.rs", "fn show() {\n", "}\n", ";\n", "call_expression/arguments"),
])
def test_automatic_frame_learns_from_the_same_evidence_as_the_supplied_view(world, path, start, stop, end,
                                                                           explicit, tmp_path):
    def source(*rows):
        return start + "".join(row + end for row in rows) + stop

    before = source('draw(point("a", 12)).open()', 'draw(point("b", 12)).open()')
    working = before.replace(")).open()", "), true).show()")
    explicit_demo = world.preview_working_edits(path, working, parent=before, unit=explicit)
    assert explicit_demo["method"] == "frame" and explicit_demo["pattern"] == "supported"
    demo = world.preview_working_edits(path, working, parent=before, unit="auto")
    assert demo["method"] == "frame" and demo["pattern"] == "supported", demo
    assert not demo["patch"] and demo["selection"]["frame"]
    assert demo["selection"]["examples"] == 2
    world.save(tmp_path / "session")

    controls = ('erase(point("π", 51)).open()', 'draw(path("π", 51)).open()',
                'draw(point("π", 51), true).show()', 'draw(point("x", 1)).open(2)')
    unseen = source('draw(point("π", 51)).open()', *controls)
    expected = source('draw(point("π", 51), true).show()', *controls)
    with closing(WorldAdapter.load(tmp_path / "session")) as agent:
        for lesson in (demo, explicit_demo):
            options = dict(lesson_id=lesson["lesson_ids"][0])
            reply = agent.preview_working_edits(path, unseen, **options)
            assert apply(dict(path=path, working=unseen), reply) == expected, reply
            assert not agent.preview_working_edits(path, expected, **options)["patch"]


def test_frame_selection_cannot_replace_a_direct_binding(world):
    parent = "notify(row.key, 0)\nnotify(item, 0)\nnotify(i, 0)\n"
    working = "notify(0, row.key)\nnotify(0, item)\nnotify(i, 0)\n"
    proposal = world.preview_working_edits("show.py", working, parent=parent, unit="auto")
    assert proposal["method"] == "record" and not proposal["selection"].get("frame")
    assert "+notify(0, i)" in proposal["patch"]


@pytest.mark.parametrize(("path", "start", "end", "finish"), [
    ("codes.py", "", "\n", ""), ("codes.mjs", "", ";\n", ""), ("codes.rs", "fn read() {\n", ";\n", "}\n"),
])
def test_a_marker_and_a_recoded_value_in_a_sequence(world, path, start, end, finish, tmp_path):
    def rows(*items):
        return start + "".join(f'["{key}", "{value}"]{end}' for key, value in items) + finish

    before = rows(("route", "in:K/stop"), ("route", "in:R/stop"))
    taught = rows(("route", "out[K]"), ("route", "out[R]"))
    result = world.preview_working_edits(path, taught, parent=before, unit="auto")
    assert result["selection"].get("frame") and result["pattern"] == "supported", result
    assert not result["patch"]
    lesson, = result["lesson_ids"]
    world.save(tmp_path / "codes")
    controls = [("route", "out[M]"), ("route", "in:T/keep"), ("other", "in:Z/stop")]
    fresh = rows(("route", "in:ΣΣ/stop"), *controls)
    expected = rows(("route", "out[ΣΣ]"), *controls)
    with closing(WorldAdapter.load(tmp_path / "codes")) as agent:
        reply = agent.preview_working_edits(path, fresh, lesson_id=lesson)
        assert apply(dict(path=path, working=fresh), reply) == expected, reply
        assert not agent.preview_working_edits(path, expected, lesson_id=lesson)["patch"]


@pytest.mark.parametrize("marker", [None, "brass", 4])
def test_a_mirrored_boundary_alone_is_not_a_label(world, marker):
    choices = readings()
    pairs = choices[0]["variants"][1]["pairs"]
    for p, letter in zip(pairs, ("v", "w"), strict=True):
        for side, text in (("before", f"in/{letter}/stop"), ("after", f"out[{letter}]")):
            p[side] = [("begin", "◇"), ("label", text), ("end", "◇")]
            if marker is not None:
                p[side].insert(0, ("series", marker))
            p["named"] = list(range(len(p[side])))
    selection = compare(world, choices)
    if marker is None:
        assert selection["status"] == "need_unit"
    else:
        assert selection["unit"] == "box/items" and selection["frame"]
