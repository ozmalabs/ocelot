"""Clarify an intact value carried inside another operand from two edits."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def parcel(value, stops, leading, *, boxed=False, done=False, marker="via", owner="depot"):
    # A routing slip. The teacher replaces the default contents of a
    # crate with its adjacent item. The remaining itinerary stays intact.
    body, groups = [("item", owner)], []
    payload = [("item", value)]
    boxes = []
    if boxed:
        payload = [("tag", "lot"), *payload]
        boxes = [(0, 2, "batch")]
    if done:
        body = payload
        groups = [(a + 2, b + 2, k) for a, b, k in boxes]
    body = [("task", "pack"), ("edge", "begin"), *body, ("edge", "end")]
    groups = [(0, len(body), "crate"), (1, len(body), "receipt"), *groups]

    def join(part, spans):
        nonlocal body, groups
        if leading:
            offset = len(body) + 1
            body += [("link", marker), *part]
            groups += [(a + offset, b + offset, k) for a, b, k in spans]
        else:
            offset = len(part) + 1
            body = [*part, ("link", marker), *body]
            groups = [*spans, *((a + offset, b + offset, k) for a, b, k in groups)]
        groups.insert(0, (0, len(body), "route"))

    if not done:
        join(payload, boxes)
    for stop in stops:
        join([("stop", stop)], [])
    return body, groups


def teach(world, leading, *, sample=("cloth", "cloth"), changed=None):
    lesson = learn.practice(world, unit="route/*")
    for i, (value, stops) in enumerate(zip(sample, [["north"], ["east", "south"]], strict=True)):
        left = parcel(value, stops, leading, boxed=True)
        right = parcel(changed or value, stops, leading, done=True, boxed=True)
        learn.observe(world, lesson, left[0], right[0], groups=left[1], result_groups=right[1],
                      isolate=True, site=f"form{i}")
    return lesson


def ask(world, lesson, row, *, target=True, **opts):
    fields, groups = row
    key = learn.request(world, lesson, [fields], within=True, groups=[groups],
                        document={"targets": [0]} if target else None, **opts)
    return key, world.s.node(key)["attrs"]


@pytest.mark.parametrize("leading", [True, False])
def test_a_question_about_one_new_value_can_teach_a_second_location(world, tmp_path, leading):
    lesson = teach(world, leading)
    unseen = parcel("tool", [], leading)
    _, first = ask(world, lesson, unseen, target=False)
    assert len(first["windows"]) == 1 and not first["predictions"]
    key, review = ask(world, lesson, unseen)
    expected = parcel("tool", [], leading, done=True)
    assert not review["predictions"] and review["question"]["use"] == expected[0]
    assert review["windows"][0]["window"]["groups"] == tuple(expected[1])
    world.save(tmp_path / "pending")
    with closing(WorldAdapter.load(tmp_path / "pending")) as saved:
        _, result = ask(saved, lesson, unseen, answer_to=key, choice="use")
        assert result["predictions"] == [dict(index=0, output=expected[0])]
        saved.save(tmp_path / "learned")
    with closing(WorldAdapter.load(tmp_path / "learned")) as saved:
        stops = ["north", "bay", "store"]
        _, again = ask(saved, lesson, parcel("tool", stops, leading))
        answer = parcel("tool", stops, leading, done=True)
        assert again["predictions"] == [dict(index=0, output=answer[0])]
        assert again["windows"][0]["window"]["groups"] == tuple(answer[1])
        assert not ask(saved, lesson, answer)[1]["predictions"]
        assert not ask(saved, lesson, parcel("far", stops, leading))[1]["predictions"]
    _, refused = ask(world, lesson, unseen, answer_to=key, choice="keep")
    assert refused.get("answered") and not refused["predictions"]
    assert not ask(world, lesson, unseen)[1]["predictions"]


@pytest.mark.parametrize("leading", [True, False])
@pytest.mark.parametrize("fault", ["outer", "inner", "mixed", "value", "origin", "split", "repeat", "contrary"])
def test_moving_an_item_requires_structural_evidence_at_every_link(world, leading, fault):
    lesson = teach(world, leading, changed="wool" if fault == "contrary" else None)
    value = "depot" if fault == "repeat" else "wool"
    fields, groups = parcel(value, ["mill", "dock"], leading, boxed=True)
    links = [i for i, (k, _) in enumerate(fields) if k == "link"]
    if leading:
        links.reverse()
    if fault in {"outer", "inner", "mixed"}:
        fields[links[{"outer": 0, "inner": 2, "mixed": 1}[fault]]] = ("link", "skip")
    elif fault == "value":
        groups = [g for g in groups if g[2] != "batch"]
    elif fault == "split":
        groups.append((1, len(fields) - 1, "unrelated"))
    elif fault == "origin":
        fields[fields.index(("item", "depot"))] = ("item", "farm")
    elif fault == "repeat":
        fields, groups = parcel(value, ["mill", "dock"], leading)
    for target in (True, False):
        result = ask(world, lesson, (fields, groups), target=target)[1]
        assert not result["predictions"] and not result["windows"] and not result.get("question")


@pytest.mark.parametrize("path", ["lesson.py", "lesson.js"])
@pytest.mark.parametrize("leading", [True, False])
def test_reuse_the_answer_for_that_value_only_across_unequal_depths(world, tmp_path, path, leading):
    def source(values, changed=()):
        def row(i, item):
            inner = f"wrap(root) + {item}" if leading else f"{item} ** wrap(root)"
            part = f"wrap({item})" if i in changed else inner
            nested = part + " + rest" * (i + 1) if leading else "rest ** " * (i + 1) + part
            return f"take({nested})\n"

        return "".join(row(i, item) for i, item in enumerate(values, 1))

    sample = ['"fixed"'] * 2
    demo = world.preview_working_edits(path, source(sample, (1, 2)), parent=source(sample), within=True)
    assert not demo["patch"]
    opts = dict(lesson_id=demo["lesson_ids"][0], within=True)
    values = ["row", "row", "items[key]"]
    text = source(values)
    first = world.preview_working_edits(path, text, **opts)
    assert not first["patch"] and [m["line"] for m in first["windows"]] == [1, 2, 3]
    col = first["windows"][0]["column"]

    def select(agent, index, data=text):
        return agent.preview_working_edits(path, data, **opts, target_sites=[f"{index}:{col}"])

    q = select(world, 1)
    assert not q["patch"] and q["questions"][0]["options"]["use"] == "wrap(row)"
    with pytest.raises(ValueError):
        world.answer_working_edit(path, text.replace("rest", "next"), q["request_id"], "use")
    reply = world.answer_working_edit(path, text, q["request_id"], "use")
    assert apply(dict(path=path, working=text), reply) == source(values, (1,))
    with pytest.raises(ValueError):
        world.answer_working_edit(path, text, q["request_id"], "use")
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as saved:
        again = select(saved, 2)
        assert not again["questions"]
        assert apply(dict(path=path, working=text), again) == source(values, (2,))
        later = select(saved, 3)
        assert not later["patch"] and later["questions"][0]["options"]["use"] == "wrap(items[key])"
        used = saved.answer_working_edit(path, text, later["request_id"], "use")
        assert apply(dict(path=path, working=text), used) == source(values, (3,))


def test_withdrawing_an_answer_removes_the_permission_and_revokes_open_questions(world):
    lesson = teach(world, True)
    taught = set(world.s.neighbours(lesson, "binding_example"))
    source = parcel("tool", ["yard"], True)
    key, prompt = ask(world, lesson, source)
    assert prompt["question"]
    _, approved = ask(world, lesson, source, answer_to=key, choice="use")
    assert approved["predictions"]
    added, = set(world.s.neighbours(lesson, "binding_example")) - taught
    other = parcel("new", [], True)
    pending, _ = ask(world, lesson, other)
    learn.withdraw(world, lesson, added)
    _, stale = ask(world, lesson, other, answer_to=pending, choice="use")
    assert stale["status"] == "stale_question" and not stale.get("answered") and not stale.get("predictions")
    fresh, result = ask(world, lesson, source)
    assert not result["predictions"] and result["question"] == prompt["question"]
    _, again = ask(world, lesson, source, answer_to=fresh, choice="use")
    assert again["predictions"]
    learn.withdraw(world, lesson, next(iter(taught)))
    assert not ask(world, lesson, source)[1]["predictions"]


@pytest.mark.parametrize("damage", ["source", "signature", "slot", "question", "body", "site", "before"])
def test_stale_evidence_or_a_different_question_cannot_teach(world, damage):
    lesson = teach(world, True)
    row = parcel("tool", ["yard"], True)
    key, review = ask(world, lesson, row)
    pattern, = world.s.neighbours(key, "used_binding_pattern")
    ex = next(iter(world.s.neighbours(lesson, "binding_example")))
    if damage == "source":
        world.s.set_attr(ex, "chain", None)
    elif damage == "signature":
        world.s.set_attr(pattern, "signature", ())
    elif damage == "slot":
        form = world.s.node(pattern)["attrs"]["relation"]
        world.s.set_attr(pattern, "relation", dict(form, slot={"left": 0, "right": 0}))
    elif damage == "question":
        world.s.set_attr(key, "question", dict(review["question"], fragment={}))
    elif damage == "before":
        world.s.set_attr(ex, "before", row[0])
    elif damage == "body":
        row = parcel("item", ["yard"], True)
    elif damage == "site":
        row = parcel("tool", ["river"], True)
    _, result = ask(world, lesson, row, answer_to=key, choice="use")
    assert result["status"] == "stale_question" and not result.get("answered") and not result.get("predictions")
    assert len(list(world.s.neighbours(lesson, "binding_example"))) == 2


@pytest.mark.parametrize("shape", ["adjacent", "crossed", "reversed"])
def test_the_contents_must_also_form_an_ordered_tree(world, shape):
    lesson = teach(world, True)
    row, groups = parcel("tool", ["yard"], True, boxed=True)
    a, b, _ = groups[-1]
    row[b:b] = [("label", "hot"), ("label", "dry")]
    groups = [(left, right + (2 if right >= b else 0), tag) for left, right, tag in groups]
    pieces = [(a, a + 2, "contents"), (a + 2, a + 4, "handling")]
    if shape == "crossed":
        pieces = [(a, a + 3, "contents"), (a + 1, a + 4, "handling")]
    if shape == "reversed":
        pieces.reverse()
    _, result = ask(world, lesson, (row, groups + pieces))
    assert bool(result.get("question")) == (shape == "adjacent")
    assert not result["predictions"]
