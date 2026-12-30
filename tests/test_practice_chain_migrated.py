"""Use a complete example inside repeated groups. Every enclosing link must agree."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def manifest(number, labels, *, leading, done=False, link="through"):
    body = [("task", "send"), ("count", number)] if done else [
        ("task", "take"), ("origin", "depot"), ("count", number)]
    groups = [(0, len(body), "order" if done else "route")]
    for name in labels:
        if leading:
            body.extend([("join", link), ("station", name)])
        else:
            body = [("station", name), ("join", link)] + body
            groups = [(a + 2, b + 2, kind) for a, b, kind in groups]
        groups.insert(0, (0, len(body), "route"))
    return body, groups


def demonstrate(world, leading=True, *, links=("through", "through")):
    lesson = learn.practice(world, unit="route/*")
    for n, link in enumerate(links, 1):
        left, right = (manifest(n, [str(n)], leading=leading, done=done, link=link) for done in (False, True))
        learn.observe(world, lesson, left[0], right[0], groups=left[1], result_groups=right[1],
                      isolate=True, site=f"example{n}")
    return lesson


def ask(world, lesson, order, *, confirm=True):
    body, parts = order
    request = learn.request(world, lesson, [body], within=True, groups=[parts],
                            document={"targets": [0]} if confirm else None)
    return world.s.node(request)["attrs"]


@pytest.mark.parametrize("leading", [True, False])
def test_retain_all_the_enclosing_groups_and_offer_only_after_teaching(world, tmp_path, leading):
    lesson = demonstrate(world, leading)
    ends = ["bay", "lab", "shop", "house"]
    source, target = [manifest(7, ends, leading=leading, done=t) for t in (False, True)]
    result = ask(world, lesson, source, confirm=False)
    assert not result["predictions"] and len(result["windows"]) == 1
    world.save(tmp_path / "graph")
    with closing(WorldAdapter.load(tmp_path / "graph")) as saved:
        for depth in (1, 2, 4, 11):
            labels = [f"site-{i}" for i in range(depth)]
            source, target = [manifest(7, labels, leading=leading, done=t) for t in (False, True)]
            ready = ask(saved, lesson, source)
            assert ready["predictions"] == [dict(index=0, output=target[0])]
            assert ready["windows"][0]["window"]["groups"] == tuple(target[1])
            assert not ask(saved, lesson, target)["predictions"]


@pytest.mark.parametrize("leading", [True, False])
@pytest.mark.parametrize("fault", ["outside", "inside", "kind", "cross", "skipped", "ambiguous", "unseen", "label"])
def test_confirmation_cannot_override_the_required_structure(world, leading, fault):
    lesson = demonstrate(world, leading, links=("via", "through") if fault == "unseen" else ("through", "through"))
    fields, groups = manifest(9, ["bay", "lab", "shop"], leading=leading)
    if fault in {"outside", "inside"}:
        offset = -2 if leading else 1
        if fault == "inside":
            offset = 3 if leading else -4
        fields[offset] = "join", "elsewhere"
    elif fault == "kind":
        groups[1] = (*groups[1][:2], "alternative")
    elif fault == "cross":
        groups.append((1, 5, "too far") if leading else (4, 8, "too far"))
    elif fault == "skipped":
        del groups[1]
    elif fault == "ambiguous":
        left, _ = manifest(3, [], leading=leading)
        right, _ = manifest(4, [], leading=leading)
        fields = left + [("join", "through")] + right
        groups = [(0, 7, "route"), (0, 3, "route"), (4, 7, "route")]
    elif fault == "label":
        fields[1 if leading else -2] = "origin", "another"
    answer = ask(world, lesson, (fields, groups))
    assert not answer["predictions"]


@pytest.mark.parametrize(("path", "start", "stop", "end"), [
    ("numbers.py", "", "", "\n"), ("numbers.mjs", "", "", ";\n"), ("numbers.rs", "fn task() {\n", "}\n", ";\n"),
])
def test_identical_operations_can_repeat_but_other_enclosing_operations_cannot(world, tmp_path, path, start, stop, end):
    def rows(*expressions):
        return start + "".join(f"use_it({v})" + end for v in expressions) + stop

    old = rows("pick(base) + a + trail", "pick(base) + b + end")
    new = rows("pick(a) + trail", "pick(b) + end")
    demo = world.preview_working_edits(path, new, parent=old, within=True)
    assert demo["pattern"] == "supported" and not demo["patch"]
    lesson, = demo["lesson_ids"]
    world.save(tmp_path / "layout")
    fresh = ("pick(base) + x + part.name +\n  extra", "pick(base) + z + a + b + c")
    untouched = ("pick(base) + x - part.name + extra", "pick(base) + x + part.name - extra",
                 "pick(other) + x + a + b", "(pick(base) + x) + a + b", "pick(base) + x + a + pick(x)")
    source = rows(*fresh, *untouched)
    expected = rows("pick(x) + part.name +\n  extra", "pick(z) + a + b + c", *untouched)
    with closing(WorldAdapter.load(tmp_path / "layout")) as restored:
        opts = dict(lesson_id=lesson, within=True)
        asked = restored.preview_working_edits(path, source, **opts)
        assert len(asked["windows"]) == 2 and not asked["patch"]
        sites = [f"{item['line']}:{item['column']}" for item in asked["windows"]]
        approved = restored.preview_working_edits(path, source, **opts, target_sites=sites)
        assert apply(dict(path=path, working=source), approved) == expected
        assert not restored.preview_working_edits(path, expected, **opts)["windows"]


def test_a_deeper_match_does_not_justify_using_a_different_local_name(world):
    before = "use_it(pick(base) + m + x)\nuse_it(pick(base) + n + y)\n"
    after = "use_it(read(m) + x)\nuse_it(read(n) + y)\n"
    lesson, = world.preview_working_edits("given.py", after, parent=before, within=True)["lesson_ids"]
    source = "def task({}):\n    use_it(pick(base) + i + key + end)\n"
    options = dict(lesson_id=lesson, within=True, target_sites=["2:12"])
    positive = world.preview_working_edits("active.py", source.format("i"), **options)
    assert "read(i) + key + end" in positive["patch"]
    protected = world.preview_working_edits("active.py", source.format("read"), **options)
    assert not protected["patch"] and protected["questions"][0]["exception"] == "reserved"


def test_discarding_a_record_does_not_leave_permission_for_deeper_sites(world):
    lesson = demonstrate(world)
    source = manifest(11, ["home", "delivery"], leading=True)
    assert ask(world, lesson, source)["predictions"]
    example = next(iter(world.s.neighbours(lesson, "binding_example")))
    learn.withdraw(world, lesson, example)
    assert not ask(world, lesson, source)["predictions"]


def test_one_unrelated_group_cannot_be_hidden_by_another_enclosing_link(world):
    lesson = demonstrate(world)
    body, parts = manifest(8, ["home", "dock"], leading=True)
    assert ask(world, lesson, (body, parts))["predictions"]
    # The extra group includes the marker and the other operand.
    parts.append((3, 5, "other"))
    assert not ask(world, lesson, (body, parts))["predictions"]


@pytest.mark.parametrize(("path", "end"), [("powers.py", "\n"), ("powers.mjs", ";\n")])
def test_trailing_operand_can_change_inside_a_right_associative_expression(world, tmp_path, path, end):
    def rows(*values):
        return "".join(f"emit({value})" + end for value in values)

    old = rows("n ** x ** count(base)", "m ** y ** count(base)")
    new = rows("n ** twice(x)", "m ** twice(y)")
    teaching = world.preview_working_edits(path, new, parent=old, within=True)
    lesson, = teaching["lesson_ids"]
    world.save(tmp_path / "power")
    controls = ("n ** (m ** q ** count(base))", "a ** b ** q ** count(step)")
    fresh = rows("size(k) ** 3 ** power ** count(base)", *controls)
    expected = rows("size(k) ** 3 ** twice(power)", *controls)
    with closing(WorldAdapter.load(tmp_path / "power")) as saved:
        opts = dict(lesson_id=lesson, within=True)
        first = saved.preview_working_edits(path, fresh, **opts)
        assert first["windows"] == [dict(line=1, column=6, first=1, last=1)] and not first["patch"]
        patch = saved.preview_working_edits(path, fresh, **opts, target_sites=["1:6"])
        assert apply(dict(path=path, working=fresh), patch) == expected
        assert not saved.preview_working_edits(path, expected, **opts)["windows"]


def test_depth_and_link_boundaries(world):
    lesson = demonstrate(world)
    for n, expected in [(1, True), (32, True), (33, False)]:
        order = manifest(6, [str(i) for i in range(n)], leading=True)
        assert bool(ask(world, lesson, order)["predictions"]) == expected
    for label in ("", "  ", "twice"):
        assert not ask(world, lesson, manifest(7, ["bay"], leading=True, link=label))["predictions"]
