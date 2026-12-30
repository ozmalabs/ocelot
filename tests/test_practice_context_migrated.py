"""A new field may copy information from outside the changed interval."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def card(person, parcel, route, *, mode="both", outside="opening", final="end"):
    first = person if mode in ("left", "both", "alias") else "helper"
    last = route if mode in ("right", "both") else "road"
    left = [outside, "from", person]
    right = ["towards", route, final]
    input_row = left + ["accept", parcel] + right
    output_row = left + ["send", parcel, first, last] + right

    def values(row):
        return [("sign", v) for v in row]

    def parts(stop):
        return [(0, stop + 3, "card"), (0, 1, "start"), (1, 3, "sender"), (3, stop, "message"),
                (stop, stop + 2, "route"), (stop + 2, stop + 3, "stop")]

    return dict(before=values(input_row), after=values(output_row), groups=parts(5), result_groups=parts(7))


def train(world, mode, *, reverse=False, change=None):
    lesson = learn.practice(world, unit="card")
    notes = [card("A", 7, "A" if mode == "alias" else "a", mode=mode),
             card("B", 8, "B" if mode == "alias" else "b", mode=mode)]
    if change:
        change(notes)
    ids = [learn.observe(world, lesson, **item, isolate=True) for item in (notes[::-1] if reverse else notes)]
    assert len(ids) == len(notes) > 0
    return lesson, ids


def ask(world, lesson, item, *, approved=True):
    req = learn.request(world, lesson, [item["before"]], groups=[item["groups"]], within=True,
                        document={"targets": [0]} if approved else None)
    return world.s.node(req)["attrs"]


@pytest.mark.parametrize("mode, bounds", [("neither", (3, 3)), ("left", (1, 3)), ("right", (3, 1)), ("both", (1, 1))])
@pytest.mark.parametrize("reverse", [False, True])
def test_copied_values_keep_only_the_necessary_whole_neighbours(world, mode, bounds, reverse, tmp_path):
    lesson, ids = train(world, mode, reverse=reverse)
    new = card("C", 11, "c", mode=mode, outside="different", final="closing")
    first = ask(world, lesson, new, approved=False)
    assert not first["predictions"]
    for node in ids:
        assert world.s.node(node)["attrs"]["frame"] == dict(valid=True, left=bounds[0], right=bounds[1])
    assert len(first["windows"]) == 1
    world.save(tmp_path / "notes")
    with closing(WorldAdapter.load(tmp_path / "notes")) as again:
        result = ask(again, lesson, new)
        assert result["predictions"] == [dict(index=0, output=new["after"])]
        assert result["windows"][0]["window"]["groups"] == tuple(new["result_groups"])


def test_competing_positions_stay_in_the_observation(world):
    lesson, ids = train(world, "alias")
    same = card("C", 11, "C", mode="alias")
    assert ask(world, lesson, same)["predictions"] == [dict(index=0, output=same["after"])]
    for node in ids:
        assert world.s.node(node)["attrs"]["frame"] == dict(valid=True, left=1, right=1)
    assert not ask(world, lesson, card("C", 11, "D", mode="alias"))["predictions"]


@pytest.mark.parametrize("fault", ["wrong_value", "wrong_kind", "other_structure", "one", "incomplete"])
def test_unreliable_copies_cannot_produce_a_prediction(world, fault):
    def damage(notes):
        if fault == "wrong_value":
            notes[1]["after"][5] = ("sign", "foreign")
        if fault == "wrong_kind":
            for item in notes:
                item["after"][5] = ("label", item["after"][5][1])
        if fault == "other_structure":
            for key in ("groups", "result_groups"):
                notes[1][key][2] = (1, 3, "header")
        if fault == "one":
            notes.pop()
        if fault == "incomplete":
            notes[1]["groups"].clear()

    lesson, _ = train(world, "left", change=damage)
    result = ask(world, lesson, card("C", 11, "c", mode="left"))
    assert not result["predictions"]


def test_old_bounds_do_not_authorise_a_new_or_changed_example(world):
    lesson, nodes = train(world, "both")
    item = card("C", 11, "c")
    assert ask(world, lesson, item)["predictions"]
    amended = world.s.node(nodes[0])["attrs"]["after"]
    amended[4] = ("sign", "conflict")
    world.s.set_attr(nodes[0], "after", amended)
    assert not ask(world, lesson, item)["predictions"]
    learn.observe(world, lesson, **card("D", 9, "d"), isolate=True)
    assert not ask(world, lesson, item)["predictions"]


@pytest.mark.parametrize("unit", [None, "function_definition.body/*"])
def test_insert_before_an_anchor_and_copy_the_recipient_from_the_next_statement(world, tmp_path, unit):
    def recording(name, count, where):
        prefix = f"def run_{name}({where}):\n    open_file()\n"
        body = f"    {count} = measure()\n    report({where}, {count})\n    close_file()\n"
        return prefix + body, prefix + f"    initialise({where})\n" + body

    old, new = ("".join(column) for column in zip(recording("a", "n", "desk"), recording("b", "m", "shelf"), strict=True))
    taught = world.preview_working_edits("how.py", new, parent=old, within=True, unit=unit)
    assert taught["pattern"] == "supported" and not taught["patch"]
    lesson, = taught["lesson_ids"]
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as agent:
        def recall(code, sites=()):
            return agent.preview_working_edits("use.py", code, lesson_id=lesson, within=True, target_sites=sites)

        target = "def other(bench):\n    start()\n    length = measure()\n    report(bench, length)\n    return length\n"
        first = recall(target)
        assert not first["patch"] and first["windows"] == [dict(line=2, column=5, first=3, last=4)]
        answer = recall(target, ["2:5"])
        actual = apply(dict(path="use.py", working=target), answer)
        assert actual == target.replace("    length =", "    initialise(bench)\n    length =")
        for code in (actual, target.replace("report(", "other("), target.replace("bench, length", "bench, extra"),
                     target.replace("    report", "    pause()\n    report"), target.replace("other(bench)", "other(bench, initialise)")):
            assert not recall(code, ["2:5"])["patch"]
