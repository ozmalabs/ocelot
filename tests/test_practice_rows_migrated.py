"""Can the graph infer an edit from the rest of one document?"""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def entry(value):
    return "sample", [("dye", value)]


def mapping(value):
    return "order", [("key", value), ("action", "save"), ("label", value)]


def examples(data="abc", left=entry, right=mapping):
    return [left(x) for x in data], [right(x) for x in data]


def compare(world, old, new):
    node = learn.compare_rows(world, old, new, snapshot="present")
    attrs = world.s.node(node)["attrs"]
    assert attrs["original"] is attrs["working"] is None
    return node, attrs["decision"]


def answer(world, node, reply="use", snapshot="present"):
    response = learn.answer_rows(world, node.value, reply, snapshot=snapshot)
    return world.s.node(response)["attrs"]["decision"]


@pytest.mark.parametrize("before", [False, True])
@pytest.mark.parametrize("index", [0, 1, 3])
@pytest.mark.parametrize("added", [("x",), ("ñ", "y")])
def test_insert_once_at_the_matching_position_across_unrelated_material(world, before, index, added):
    left, right = examples()
    extra = [entry(v) for v in added]
    gap = [("space", []), ("note", [("text", "Hi")])]
    start, stop = (right + gap, []) if before else ([], gap + right)
    node, review = compare(world, start + left + stop, start + left[:index] + extra + left[index:] + stop)
    assert review["status"] == "review"
    assert (review["source"], review["position"], review["count"]) == (len(start), len(start) + index, len(left))
    offer = review["proposal"]
    location = 0 if before else len(left) + len(gap) + len(extra)
    assert (offer["start"], offer["index"]) == (location, location + index)
    assert offer["output"] == [mapping(v)[1] for v in added]
    routes = offer["relation"]["routes"]
    assert routes[0] == routes[2] == [0] and not routes[1]
    assert answer(world, node) == dict(status="prediction", proposal=offer)
    assert answer(world, node) == dict(status="stale")


@pytest.mark.parametrize("bad,reason", [
    ("no_edit", "need_insertion"), ("two_places", "need_insertion"), ("delete", "need_insertion"),
    ("replace", "need_insertion"), ("completed", "need_insertion"), ("blank", "need_insertion"),
    ("mixed", "need_insertion"), ("too_many", "need_insertion"), ("first", "need_examples"),
    ("one", "need_examples"), ("isolated", "need_examples"), ("large", "need_examples"),
    ("old", "duplicate"), ("new", "duplicate"), ("repeat", "duplicate"),
    ("missing", "no_correspondence"), ("order", "no_correspondence"), ("conflict", "no_correspondence"),
    ("other", "no_correspondence"), ("unused", "no_correspondence"), ("constant", "no_correspondence"),
    ("novel", "no_correspondence"), ("split", "no_correspondence"), ("shift", "no_correspondence"),
    ("two", "multiple_destinations"), ("many", "too_many_runs"), ("wide", "too_many_fields"),
])
def test_withhold_an_unexplained_or_ambiguous_change(world, bad, reason):
    data = dict(first="", one="a", old="aba", large=range(65)).get(bad, "abc")
    left, right = examples(data)
    added = [entry("x")]
    if bad == "no_edit":
        added = []
    if bad == "too_many":
        added = [entry(i) for i in range(65)]
    if bad == "new":
        added = [left[0]]
    if bad == "repeat":
        added *= 2
    if bad == "blank":
        added = [("space", [])]
    if bad == "mixed":
        added += [mapping("x")]
    if bad == "isolated":
        left.append(("break", []))
    if bad == "missing":
        right.pop()
    if bad == "order":
        right.reverse()
    if bad == "conflict":
        right[1][1][1] = ("action", "read")
    if bad == "other":
        right = examples("qrs")[1]
    if bad == "unused":
        for i, row in enumerate(left + added):
            row[1].append(("age", i))
    if bad == "constant":
        for row in left:
            row[1].append(("kind", "paint"))
        added[0][1].append(("kind", "metal"))
    if bad == "novel":
        right[-1][1][-1] = ("label", "new")
    if bad == "split":
        right.insert(1, ("space", []))
    if bad == "shift":
        right = right[1:] + [mapping("x")]
    if bad in {"two", "many"}:
        right += ([("space", [])] + right) * (1 if bad == "two" else 64)
    if bad == "wide":
        for row in right:
            row[1].extend([("unit", 1)] * 63)
    old = left + right
    new = left + added + right
    if bad == "delete":
        new = left[:-1] + right
    if bad == "replace":
        new = left[:-1] + added + right
    if bad == "two_places":
        new = added + new
    if bad == "completed":
        new.append(mapping("x"))
    node, decision = compare(world, old, new)
    assert decision["status"] == reason and "proposal" not in decision
    if bad == "two":
        assert decision["starts"] == [4, 8]
    assert answer(world, node) == dict(status="stale")


@pytest.mark.parametrize("alias", ["none", "agree", "conflict"])
def test_move_and_repeat_varying_values_while_preserving_cross_kind_aliases(world, alias):
    def names(i, value, mirror):
        fields = [("serial", i), ("tag", value)]
        if alias != "none":
            fields.append(("copy", mirror))
        return "board", fields

    def price(i, value):
        return "price", [("item", value), ("cost", i), ("currency", "$"), ("item", value)]

    items = [(9, "a"), (7, "b"), (1, "c")]
    left = [names(i, x, x) for i, x in items]
    right = [price(i, x) for i, x in items]
    added = names(4, "x", "y" if alias == "conflict" else "x")
    _, result = compare(world, left + right, left + [added] + right)
    if alias == "conflict":
        assert result == dict(status="no_correspondence")
    else:
        assert result["proposal"]["output"] == [price(4, "x")[1]]


def question(world):
    left, right = examples()
    return compare(world, left + right, left + [entry("x")] + right)


@pytest.mark.parametrize("change", ["snapshot", "decision", "seal", "owner", "previous", "decline", "answered"])
def test_only_a_current_unanswered_review_for_this_agent_can_be_used(world, change):
    node, review = question(world)
    if change == "snapshot":
        assert answer(world, node, snapshot="different") == dict(status="stale")
        assert answer(world, node)["status"] == "prediction"
        return
    if change == "decision":
        review["proposal"]["index"] += 1
        world.s.set_attr(node, "decision", review)
    if change == "seal":
        world.s.set_attr(node, "seal", None)
    if change == "owner":
        world.s.set_attr(node, "owner", world.s.add_node("Agent", {}))
        with pytest.raises(ValueError, match="unknown row"):
            answer(world, node)
        return
    if change == "previous":
        world.s.set_attr(node, "snapshot", "new")
        assert answer(world, node, snapshot="new") == dict(status="stale")
        return
    if change == "decline":
        assert answer(world, node, "keep") == dict(status="declined")
    if change == "answered":
        assert answer(world, node)["status"] == "prediction"
    assert answer(world, node) == dict(status="stale")


def test_a_question_survives_a_restart_with_the_relation_and_without_the_rows(world, tmp_path):
    node, review = question(world)
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as again:
        assert again.s.node(node)["attrs"]["working"] is None
        assert answer(again, node) == dict(status="prediction", proposal=review["proposal"])


def test_invalid_observations_and_foreign_requests_fail_at_ingest(world):
    node, _ = question(world)
    for invalid in (True, -1, 2**32, world.agent.value, None, "test"):
        with pytest.raises(ValueError, match="unknown row"):
            learn.answer_rows(world, invalid, "use", snapshot="present")
    with pytest.raises(ValueError, match="use or keep"):
        answer(world, node, "unseen")
    with pytest.raises(ValueError, match="snapshot"):
        learn.compare_rows(world, [], [], snapshot="")
    for invalid in ([({}, [])], [(None, [])], [("a", 1)], [("b", [("kind", 1.5)])], [entry("x")] * 8193):
        with pytest.raises(ValueError):
            learn.compare_rows(world, invalid, [], snapshot="present")
    assert answer(world, node)["status"] == "prediction"


@pytest.mark.parametrize("rule", ["binding_compare_rows", "binding_answer_rows"])
def test_each_step_needs_its_graph_rule(world, rule):
    learn.ensure_native_seeds(world.s, world.agent, (learn.SEED,))
    if rule == "binding_answer_rows":
        node, _ = question(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="graph did not finish"):
        if rule == "binding_answer_rows":
            answer(world, node)
        else:
            question(world)
