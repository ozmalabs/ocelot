"""Learning a rewrite that leaves one group of changing size intact."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def fields(*marks):
    return [("mark", mark) for mark in marks]


def note(who, *contents, kind="tray"):
    before = fields(who, "carries", *contents)
    after = fields("give", who, "carries", *contents, "notify", who)
    n = len(before)
    old = [(0, n, "book"), (0, n, "note"), (2, n, kind)]
    new = [(0, n + 3, "book"), (0, n + 3, "request"), (1, n + 1, "line"), (3, n + 1, kind),
           (n + 1, n + 3, "message")]
    return dict(before=before, after=after, groups=old, result_groups=new, isolate=True, context=["dock"])


def lesson(world, *, reverse=False, second=None):
    practice = learn.practice(world, unit="book")
    examples = [note("A", 1), second if second is not None else note("B", "x", "y")]
    for row in examples[::-1] if reverse else examples:
        learn.observe(world, practice, **row)
    return practice


def use(world, practice, *, confirm=True, context="dock", material=None, groups=None):
    if material is None:
        material = fields("weather", "M", "carries", 4, 2, 8, "finished")
    if groups is None:
        groups = [(0, 7, "book"), (0, 1, "start"), (1, 6, "note"), (3, 6, "tray"), (3, 5, "pair"), (6, 7, "end")]
    request = learn.request(world, practice, [material], groups=[groups], contexts=[[context]], within=True,
                            document={"targets": [0]} if confirm else None)
    return world.s.node(request)["attrs"]


@pytest.mark.parametrize("reverse", [False, True])
def test_preserve_the_whole_tray_but_copy_the_name_into_a_different_place(world, tmp_path, reverse):
    practice = lesson(world, reverse=reverse)
    pending = use(world, practice, confirm=False)
    assert pending["windows"] == [dict(index=0, window=dict(start=1, end=6))]
    assert not pending["predictions"] and pending["outcome"] == "needs_clarification"
    world.save(tmp_path / "shown")
    with closing(WorldAdapter.load(tmp_path / "shown")) as saved:
        answer = use(saved, practice)
        output = fields("weather", "give", "M", "carries", 4, 2, 8, "notify", "M", "finished")
        assert answer["predictions"] == [dict(index=0, output=output)]
        assert answer["windows"][0]["window"]["groups"] == (
            (0, 10, "book"), (0, 1, "start"), (1, 9, "request"), (2, 7, "line"), (4, 7, "tray"),
            (4, 6, "pair"), (7, 9, "message"), (9, 10, "end"))
        assert not use(saved, practice, context="market")["predictions"]
        pattern, = saved.s.nodes("BindingPattern")
        attrs = saved.s.node(pattern)["attrs"]
        assert attrs["method"] == "subtree"
        saved.s.set_attr(pattern, "relation", {**attrs["relation"], "after": ()})
        assert not use(saved, practice)["predictions"]


def test_a_fresh_example_can_refute_the_copy(world):
    practice = lesson(world)
    assert use(world, practice)["predictions"]
    wrong = note("C", "one", "two", "three")
    wrong["after"][-1] = ("mark", "D")
    extra = learn.observe(world, practice, **wrong)
    assert not use(world, practice)["predictions"]
    learn.withdraw(world, practice, extra)
    assert use(world, practice)["predictions"]


def test_preserve_the_inner_call_across_a_different_argument_list(world):
    before = "send(x, pack(key))\nsend(y, pack(7, urgent=True))\n"
    after = "notify(x, pack(key), x)\nnotify(y, pack(7, urgent=True), y)\n"
    demo = world.preview_working_edits("notes.py", after, parent=before, unit="expression_statement/*", within=True)
    key, = demo["lesson_ids"]
    source = "send(client, pack(table[k], *xs, mode='•'))\n"
    options = dict(lesson_id=key, within=True)
    offered = world.preview_working_edits("run.py", source, **options)
    assert offered["windows"] == [dict(line=1, column=1, first=1, last=1)] and not offered["patch"]
    result = world.preview_working_edits("run.py", source, target_sites=["1:1"], **options)
    actual = apply(dict(path="run.py", working=source), result)
    assert actual == "notify(client, pack(table[k], *xs, mode='•'), client)\n"
    for control in (actual, "send(p, load(7, key=True))\n", "send(f(), pack(x))\n"):
        assert not world.preview_working_edits("run.py", control, target_sites=["1:1"], **options)["patch"]


@pytest.mark.parametrize("disable", ["binding_isolate", "binding_induce", "binding_replay", "binding_predict"])
def test_the_adapter_cannot_do_the_rewrite_without_the_graph(world, disable):
    practice = lesson(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(disable))
    result = use(world, practice)
    assert result["status"] == "pending" and not result.get("predictions")


def test_no_change_after_the_pattern_loses_its_recognised_shape(world):
    practice = lesson(world)
    assert use(world, practice)["predictions"]
    pattern, = world.s.nodes("BindingPattern")
    world.s.set_attr(pattern, "signature", ())
    assert not use(world, practice)["predictions"]


@pytest.mark.parametrize("fault", [
    "name", "contents", "lost", "inside", "outside", "extra", "mark", "same", "fixed", "coincident",
])
def test_the_entire_group_and_the_remaining_values_have_to_replay(world, fault):
    row = note("B", "x", "y")
    if fault == "name":
        row["after"][-1] = ("mark", "Q")
    if fault == "contents":
        row["after"][3] = ("mark", "z")
    if fault == "lost":
        row["result_groups"].pop(3)
    if fault == "inside":
        row["groups"].append((2, 3, "other"))
    if fault == "outside":
        row["result_groups"][-1] = (5, 7, "bill")
    if fault == "extra":
        row["result_groups"].insert(3, (3, 5, "tray"))
    if fault == "mark":
        row = note("B", "x", "y", kind="load")
    if fault == "same":
        row = note("A", "x", "y")
    if fault == "fixed":
        row["after"][1] = row["after"][-1] = ("mark", "A")
    if fault == "coincident":
        row["before"][1] = row["after"][2] = ("mark", "takes")
    result = use(world, lesson(world, second=row))
    assert not result["predictions"] and not result["windows"]


def test_a_coincidence_cannot_distinguish_the_origin_of_a_name(world):
    practice = learn.practice(world, unit="book")
    learn.observe(world, practice, **note("A", "A"))
    learn.observe(world, practice, **note("B", "B", "extra"))
    assert not use(world, practice)["predictions"]
    # One more example where the two inputs differ separates the roles.
    learn.observe(world, practice, **note("C", "sample", "extra"))
    assert use(world, practice)["predictions"]


def test_new_contexts_must_have_a_unique_unchanged_group(world):
    practice = lesson(world)
    root, item, inner, pair = (0, 7, "book"), (1, 6, "note"), (3, 6, "tray"), (3, 5, "pair")
    for groups in ([], [item, inner], [root, item], [root, inner], [root, item, inner, inner],
                   [root, item, inner, (4, 7, "cross")], [root, item, inner, pair, (0, 4, "cross")],
                   [root, item, (3, 6, "other")], [(0, 7, "extra"), item, inner]):
        assert not use(world, practice, groups=groups)["predictions"]
    assert not use(world, practice, material=fields("a", "N", "holds", 1, 2, 3, "b"))["predictions"]
    assert not use(world, practice, material=fields("a", "notify", "carries", 1, 2, 3, "b"))["predictions"]
    text = fields("P", "carries", 1, 2, "Q", "carries", 3)
    groups = [root, (0, 4, "note"), (2, 4, "tray"), (4, 7, "note"), (6, 7, "tray")]
    result = use(world, practice, material=text, groups=groups)
    assert not result["predictions"] and result["ambiguous"] == [dict(index=0, positions=[0, 4])]


def test_a_negative_example_or_an_incomplete_observation_stops_reuse(world):
    practice = lesson(world)
    assert use(world, practice)["predictions"]
    keep = learn.keep(world, practice, fields("M", "carries", 4, 2, 8), context=["dock"])
    assert not use(world, practice)["predictions"]
    learn.unkeep(world, practice, keep)
    assert use(world, practice)["predictions"]
    partial = note("C", 1, 2, 3)
    partial["result_groups"] = []
    learn.observe(world, practice, **partial)
    assert not use(world, practice)["predictions"]


def test_a_python_binding_shadowing_the_new_operation_requires_review(world):
    taught = world.preview_working_edits(
        "source.py", "notify(x, pack(v), x)\nnotify(y, pack(a, b), y)\n",
        parent="send(x, pack(v))\nsend(y, pack(a, b))\n", unit="expression_statement/*", within=True)
    source = "def run(owner, notify):\n    send(owner, pack(row.id, 6))\n"
    reply = world.preview_working_edits("run.py", source, lesson_id=taught["lesson_ids"][0],
                                        within=True, target_sites=["2:5"])
    assert not reply["patch"] and reply["questions"][0]["exception"] == "reserved"


def test_mixed_javascript_sites_after_reload_preserve_adjacent_work(world, tmp_path):
    before = "await put(a,encode(1));\nawait put(b,encode(record.value));\n"
    after = ("await put(stage(a),encode(1)).then(()=>finish(a));\n"
             "await put(stage(b),encode(record.value)).then(()=>finish(b));\n")
    taught = world.preview_working_edits("demo.mjs", after, parent=before, unit="expression_statement/*", within=True)
    key, = taught["lesson_ids"]
    world.save(tmp_path / "state")
    source = """try{
    await put(file,encode(start));
    await put(path,encode({...other,lines:[a,b]}));unrelated();
    await put(file,encode(next));
}finally{end();}
"""
    with closing(WorldAdapter.load(tmp_path / "state")) as saved:
        def ask(text, **options):
            return saved.preview_working_edits("run.mjs", text, lesson_id=key, **options)

        assert not ask(source)["patch"]
        offered = ask(source, within=True)
        assert not offered["patch"] and [s["first"] for s in offered["windows"]] == [2, 3, 4]
        options = dict(within=True, target_sites=["3:5", "4:5"])
        answer = ask(source, **options)
        shown = apply(dict(path="run.mjs", working=source), answer)
        assert shown == """try{
    await put(file,encode(start));
    await put(stage(path),encode({...other,lines:[a,b]})).then(()=>finish(path));unrelated();
    await put(stage(file),encode(next)).then(()=>finish(file));
}finally{end();}
"""
        assert not ask(shown, **options)["patch"]
        # Introducing a compound operand would repeat a call. It was not
        # demonstrated as a plain field and must not acquire that role.
        assert not ask("await put(getName(),encode(next));\n", within=True, target_sites=["1:1"])["patch"]
