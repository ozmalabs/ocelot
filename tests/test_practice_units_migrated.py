"""A graph can choose a common observation from several changed records."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def fields(text):
    return [("mark", ch) for ch in text]


def offer(world, before, after, original, revised):
    key = learn.compare_ranges(world, fields(before), fields(after), original=original, revised=revised, within=True)
    attrs = world.s.node(key)["attrs"]
    assert all(attrs[name] is None for name in ("before", "after", "original", "revised"))
    return key, attrs["selection"]


def sample(i, old, new, kind="book"):
    def groups(x):
        return [(0, len(x), kind), (0, len(x), "page")]
    return dict(index=i, before=fields(old), after=fields(new), groups=groups(old), result_groups=groups(new))


def choose(world, key, readings):
    world.s.set_attr(key, "observations", readings)
    world.s.tick()
    attrs = world.s.node(key)["attrs"]
    assert attrs["observations"] is None
    return attrs["selection"]


@pytest.mark.parametrize("fault", [None, "outside", "lost", "middle", "tail", "one", "none"])
def test_preserve_everything_outside_each_proposed_pair(world, fault):
    old = "0ab1cd2ef3"
    new = dict(outside="9aBb1cd2eEFf3", middle="0aBb1cd4eEFf3", tail="0aBb1cd2eEFf",
               one="0aBb1cd2ef3", none=old).get(fault, "0aBb1cd2eEFf3")
    prior = {"book": [(1, 3), (4, 6), (7, 9)]}
    if fault == "none":
        current = prior
    elif fault == "one":
        current = {"book": [(1, 4), (5, 7), (8, 10)]}
    else:
        current = {"book": [(1, 4), (5, 7), (8, 12)][:2 if fault == "lost" else 3]}
    key, answer = offer(world, old, new, prior, current)
    if fault:
        assert answer["status"] == ("unchanged" if fault == "none" else "need_unit")
        return
    assert answer["status"] == "inspect"
    item, = answer["options"]
    assert item["indices"] == [0, 2]
    result = choose(world, key, [dict(unit="book", pairs=[sample(0, "ab", "aBb"), sample(2, "ef", "eEFf")])])
    assert result["status"] == "selected" and result["size"] == 3 and result["examples"] == 2


@pytest.mark.parametrize("fault", [None, "alias", "different", "missing", "duplicate", "kind", "child", "mixed"])
def test_require_complete_observations_and_resolve_ties_by_both_boundaries(world, fault):
    before, after = "xaByxcDy", "xaQyxcRy"
    spans = {"slot": [(1, 3), (5, 7)], "whole": [(0, 4), (4, 8)]}
    if fault == "alias":
        spans["also"] = spans["slot"]
    if fault == "different":
        spans["second"] = [(2, 4), (6, 8)]
    key, answer = offer(world, before, after, spans, spans)
    assert answer["status"] == "inspect"
    observations = []
    for option in answer["options"]:
        name = option["unit"]
        pairs = [sample(i, before[a:b], after[a:b]) for i, (a, b) in enumerate(spans[name])]
        if name == "slot":
            if fault == "duplicate":
                pairs[1] = pairs[0]
            if fault == "kind":
                pairs[1]["result_groups"][0] = (0, 2, "other")
            if fault == "child":
                pairs[1]["groups"].pop()
            if fault == "mixed":
                pairs[1] = sample(1, "cD", "cR", "other")
            if fault == "missing":
                continue
        observations.append(dict(unit=name, pairs=pairs))
    result = choose(world, key, observations)
    if fault == "different":
        assert result == dict(status="ambiguous_unit", alternatives=["second", "slot"])
    elif fault in ("missing", "duplicate"):
        assert result["status"] == "need_unit"
    else:
        assert result["unit"] == ("whole" if fault in ("kind", "child", "mixed") else
                                  "also" if fault == "alias" else "slot")
        assert result["alternatives"] == (["also", "slot"] if fault == "alias" else [result["unit"]])


BEFORE = "send(x, pack(key))\nsend(y, pack(7, urgent=True))\n"
AFTER = "notify(x, pack(key), x)\nnotify(y, pack(7, urgent=True), y)\n"


@pytest.mark.parametrize("selector", [None, "auto"])
def test_an_unnamed_practice_survives_a_restart(world, tmp_path, selector):
    result = world.preview_working_edits("show.py", AFTER, parent=BEFORE, unit=selector, within=True)
    assert result["selection"]["within"] and result["selection"]["examples"] == 2
    assert result["unit"] == "expression_statement/*"
    assert result["pattern"] == "supported" and not result["patch"]
    key, = result["lesson_ids"]
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as loaded:
        path = "other.py"
        source = "send(p, pack(0))\nsend(ñ, pack(rows[k], *extra))\n"
        without = loaded.preview_working_edits(path, source, lesson_id=key, within=True)
        assert not without["patch"] and [w["line"] for w in without["windows"]] == [1, 2]
        answer = loaded.preview_working_edits(path, source, lesson_id=key, within=True, target_sites=["2:1"])
        assert apply(dict(path=path, working=source), answer) == "send(p, pack(0))\nnotify(ñ, pack(rows[k], *extra), ñ)\n"


@pytest.mark.parametrize("reverse", [False, True])
def test_two_distinct_documents_with_new_lengths(world, reverse):
    names = ["a.mjs", "b.mjs"]
    old = ["await put(x,encode(data));\n", "await put(y,encode(get(2, v)));\n"]
    new = ["await put(x,encode(data)).then(()=>log(x));\n", "await put(y,encode(get(2, v))).then(()=>log(y));\n"]
    before = dict(zip(names, old, strict=True))
    after = dict(zip(names, new, strict=True))
    if reverse:
        after = dict(reversed(after.items()))
    taught = world.preview_working_files(after, parents=before, within=True)
    assert taught["selection"]["examples"] == 2
    assert taught["pattern"] == "supported"
    source = "await put(dest,encode([one,two]));\n"
    answer = world.preview_working_edits("c.mjs", source, lesson_id=taught["lesson_ids"][0],
                                         within=True, target_sites=["1:1"])
    assert apply(dict(path="c.mjs", working=source), answer) == "await put(dest,encode([one,two])).then(()=>log(dest));\n"


def test_an_occurrence_cannot_cross_to_another_file_even_when_the_global_count_is_right(world):
    parents = {"a.py": BEFORE, "b.py": "# end\n"}
    one, two = AFTER.splitlines(True)
    changed = {"a.py": one, "b.py": two + "# end\n"}
    result = world.preview_working_files(changed, parents=parents, within=True)
    assert result["pattern"] == "need_unit" and not result["lesson_ids"] and not result["patch"]


@pytest.mark.parametrize("rule", ["binding_choose_unit", "binding_choose_projection"])
def test_selection_requires_both_productions(world, rule):
    learn.practice(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_working_edits("show.py", AFTER, parent=BEFORE, within=True)
    assert len(world.s.nodes("BindingPractice")) == 1


def test_use_the_demonstrated_role_in_a_different_container(world):
    before = "def go(open_box, close_box):\n    a = sort(p)\ndef next_one(open_box, close_box):\n    b = sort(q, r)\n"
    after = before.replace("    a =", "    open_box()\n    a =").replace("    b =", "    open_box()\n    b =")
    after = after.replace("sort(p)\n", "sort(p)\n    close_box()\n").replace("sort(q, r)\n", "sort(q, r)\n    close_box()\n")
    taught = world.preview_working_edits("tables.py", after, parent=before, within=True)
    assert taught["selection"]["alternatives"] == ["block/*", "function_definition.body/*"]
    key, = taught["lesson_ids"]
    source = ("if condition:\n    w = sort(values)\nclass Box:\n    def run(self, open_box, close_box):\n"
              "        prepare()\n        v = sort(items, key=f)\n        return v\n")
    first = world.preview_working_edits("nested.py", source, lesson_id=key, within=True)
    assert first["windows"] == [dict(line=5, column=9, first=6, last=6)] and not first["patch"]
    answer = world.preview_working_edits("nested.py", source, lesson_id=key, within=True, target_sites=["5:9"])
    actual = apply(dict(path="nested.py", working=source), answer)
    assert actual == source.replace("        v = sort(items, key=f)\n",
                                    "        open_box()\n        v = sort(items, key=f)\n        close_box()\n")


def test_a_parent_role_cannot_break_an_incompatible_tie(world):
    old, new = "xaByxcDy", "xaQyxcRy"
    spans = {"name": [(1, 3), (5, 7)], "position": [(2, 4), (6, 8)]}
    key, answer = offer(world, old, new, spans, spans)
    readings = []
    for option in answer["options"]:
        name = option["unit"]
        pairs = [sample(i, old[a:b], new[a:b]) for i, (a, b) in enumerate(spans[name])]
        readings.append(dict(unit=name, pairs=pairs, parent_field=name == "position"))
    result = choose(world, key, readings)
    assert result == dict(status="ambiguous_unit", alternatives=["name", "position"])
