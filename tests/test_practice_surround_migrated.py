"""Insertions around a complete item whose interior can change shape."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def row(*values):
    return [("mark", x) for x in values]


def piece(who, *items, offset=0, kind="parcel"):
    sample = row(who, "shelf", *items)
    end = offset + len(sample)
    return sample, [(offset, end, "note"), (offset + 2, end, kind)]


def wrap(world, lesson, who, *items, kind="parcel", left="start", right="end", missing=False):
    fields, groups = piece(who, *items, kind=kind)
    n = len(fields)
    result = [(0, n + 2, "log"), (0, 1, "check"),
              *piece(who, *items, offset=1, kind=kind)[1], (n + 1, n + 2, "check")]
    return learn.observe(world, lesson, fields, row(left) + fields + row(right), context=["shop"],
                         groups=[(0, n, "log"), *groups], result_groups=result if not missing else [])


def shipping(world, **second):
    lesson = learn.practice(world, unit="log")
    wrap(world, lesson, "A", 7)
    wrap(world, lesson, "B", 4, 2, **second)
    return lesson


def trial(world, lesson, context="shop", material=None, groups=None, confirm=True):
    fields, inner = piece("Q", "R", "G", "B", offset=1)
    if material is None:
        material = row("open") + fields + row("close")
    if groups is None:
        groups = [(0, 7, "log"), (0, 1, "enter"), *inner, (6, 7, "exit")]
    q = learn.request(world, lesson, [material], within=True, contexts=[[context]], groups=[groups],
                      document={"targets": [0]} if confirm else None)
    return world.s.node(q)["attrs"]


def test_new_parcel_contents_and_boundaries_survive_a_restart(world, tmp_path):
    lesson = shipping(world)
    pending = trial(world, lesson, confirm=False)
    assert pending["windows"] == [{"index": 0, "window": {"start": 1, "end": 6}}]
    assert pending["outcome"] == "needs_clarification" and not pending["predictions"]
    pattern, = world.s.nodes("BindingPattern")
    relation = world.s.node(pattern)["attrs"]["relation"]
    assert relation["slot"]["kind"] == "parcel"
    world.save(tmp_path / "demo")
    with closing(WorldAdapter.load(tmp_path / "demo")) as agent:
        got = trial(agent, lesson)
        assert got["predictions"] == [dict(index=0, output=row("open", "start", "Q", "shelf",
                                                              "R", "G", "B", "end", "close"))]
        assert got["windows"][0]["window"]["groups"] == (
            (0, 9, "log"), (0, 1, "enter"), (1, 2, "check"), (2, 7, "note"), (4, 7, "parcel"),
            (7, 8, "check"), (8, 9, "exit"))
        wrong = trial(agent, lesson, "desk")
        assert wrong["uncertain"] and not wrong["predictions"]
        agent.s.set_attr(pattern, "relation", dict(relation, scope=[]))
        assert trial(agent, lesson)["status"] == "stale_pattern"
        agent.s.set_attr(pattern, "relation", relation)
        assert trial(agent, lesson)["predictions"]
        third = wrap(agent, lesson, "C", 6, 7, 8, left="move")
        assert not trial(agent, lesson)["predictions"]
        learn.withdraw(agent, lesson, third)
        assert trial(agent, lesson)["predictions"]
        learn.keep(agent, lesson, row("Q", "shelf", "R", "G", "B"), context=["shop"])
        assert not trial(agent, lesson)["predictions"]
        assert agent.s.tick(10) == 0


@pytest.mark.parametrize("disable", ["binding_induce", "binding_replay", "binding_predict"])
def test_removing_a_rule_leaves_the_request_pending(world, disable):
    lesson = shipping(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(disable))
    got = trial(world, lesson)
    assert got["status"] == "pending" and not got.get("predictions")


@pytest.mark.parametrize("second", [dict(kind="bin"), dict(missing=True), dict(left="take"), dict(right="done")])
def test_incompatible_insertions_or_groupings(world, second):
    got = trial(world, shipping(world, **second))
    assert got["status"] == "inconsistent_layout" and not got["predictions"]


def test_complete_enclosing_group_and_one_named_slot_are_required(world):
    lesson = shipping(world)
    root = (0, 7, "log")
    _, inner = piece("Q", "R", "G", "B", offset=1)
    for invalid in [[], inner, [(1, 7, "log"), *inner], [(0, 6, "log"), *inner], [(0, 7, "list"), *inner],
                    [root, *inner[:1]], [root, *inner, (0, 2, "cross")], [root, *inner, (1, 6, "more")],
                    [root, inner[0], (3, 6, "case")]]:
        assert not trial(world, lesson, groups=invalid)["predictions"]
    # New descendants inside the slot survive too.
    got = trial(world, lesson, groups=[root, *inner, (4, 6, "pair")])
    assert got["windows"][0]["window"]["groups"][-2] == (5, 7, "pair")
    q = row("open", "Q", "shelf", 1, 2, 3, "close")
    for bad in [row("open", "Q", "store", 1, 2, 3, "close"), [q[0], ("name", "Q"), *q[2:]]]:
        assert not trial(world, lesson, material=bad)["predictions"]


UNIT = "function_definition.body/*"
CALL = "    answer = transform(data,\n                       count=count, tags=[(k, v) for k, v in pairs])\n"
MODULE = "def run(before, after, data, count, pairs):\n    prepare()\n" + CALL + "    return answer\n"
LEFT, RIGHT = "    before()\n", "    after()\n"


def train(world, order=(0, 1)):
    old, new = [], []
    for index in order:
        name, args = (("a", "p"), ("b", "q, r, flag=True"))[index]
        head = f"def example_{name}(before, after):\n"
        call = f"    {name} = transform({args})\n"
        old.append(head + call)
        new.append(head + LEFT + call + RIGHT)
    demo = world.preview_working_edits("show.py", "".join(new), parent="".join(old), unit=UNIT)
    assert demo["pattern"] == "supported" and demo["method"] == "surround"
    return demo["lesson_ids"][0]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_short_demonstrations_generalise_to_a_multiline_call_in_a_larger_block(world, tmp_path, order):
    lesson = train(world, order)
    world.save(tmp_path / "steps")
    with closing(WorldAdapter.load(tmp_path / "steps")) as again:
        def preview(code, **opts):
            return again.preview_working_edits("app.py", code, lesson_id=lesson, **opts)

        assert not preview(MODULE)["patch"]
        question = preview(MODULE, within=True)
        assert not question["patch"] and question["windows"] == [dict(line=2, column=5, first=3, last=4)]
        with pytest.raises(ValueError, match="eligible occurrence"):
            preview(MODULE, within=True, target_sites=["3:5"])
        for change in [CALL, "    fresh = transform()\n", "    fresh = transform(data, before=count)\n",
                       "    fresh = transform(*data, **options)\n"]:
            source = MODULE.replace(CALL, change)
            result = preview(source, within=True, target_sites=["2:5"])
            actual = apply(dict(path="app.py", working=source), result)
            assert actual == source.replace(change, LEFT + change + RIGHT)
            assert not preview(actual, within=True, target_sites=["2:5"])["patch"]


def test_partial_applications_and_unrelated_or_ambiguous_statements_are_withheld(world):
    lesson = train(world)

    def preview(code):
        return world.preview_working_edits("app.py", code, lesson_id=lesson, within=True, target_sites=["2:5"])

    for middle in (LEFT + CALL, CALL + RIGHT, RIGHT + CALL, CALL + LEFT, LEFT + "    # here\n" + CALL,
                   CALL + "    record()\n" + RIGHT, CALL.replace("transform", "alternative"),
                   CALL.replace("answer =", "answer +="), CALL.replace("transform", "obj.transform"),
                   "    if count:\n    " + CALL):
        assert not preview(MODULE.replace(CALL, middle))["patch"]
    two = preview(MODULE.replace(CALL, CALL + "    second = transform()\n"))
    assert not two["patch"] and len(two["questions"][0]["sites"]) == 2
    for bad in (MODULE.replace("before, ", ""), MODULE.replace("answer =", "after ="),
                MODULE.replace("transform(data,", "transform(after,")):
        withheld = preview(bad)
        assert not withheld["patch"] and withheld["questions"][0]["exception"] == "reserved"
    with pytest.raises(ValueError, match="parse"):
        preview(MODULE.replace("data,\n", "data,(\n"))


def test_the_reparsed_result_must_match_the_entire_predicted_tree(world, monkeypatch):
    lesson = train(world)
    request = learn.request

    def distort(*args, **kwargs):
        query = request(*args, **kwargs)
        windows = world.s.node(query)["attrs"]["windows"]
        # Drop an inner group while preserving every field and byte.
        windows[0]["window"]["groups"] = tuple(g for g in windows[0]["window"]["groups"] if g[2] != "argument_list")
        world.s.set_attr(query, "windows", windows)
        return query

    monkeypatch.setattr(learn, "request", distort)
    with pytest.raises(ValueError, match="surrounding groups"):
        world.preview_working_edits("app.py", MODULE, lesson_id=lesson, within=True, target_sites=["2:5"])
