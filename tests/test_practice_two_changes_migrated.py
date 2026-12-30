"""Two linked changes with independent locations must travel together."""
from contextlib import closing

import pytest
from substrate_rs import NodeID

from domains import binding_transfer
from domains.repository_checks import sha
from evaluation.repository_coding.working_files import apply
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def module(title, package, lhs, payload, *, added="", tag="guard", offset="", first=None):
    import_line = first if first is not None else f"import {package}"
    text = (f'"""{title}"""\nfrom __future__ import annotations\n\n'
            f'{import_line}\n\n{offset}'
            f'def emit_{package}(sink, value):\n'
            f'    {lhs} = sink.put({payload})\n'
            f'    return {lhs}\n')
    if "import" in added:
        text = text.replace(import_line, f"from widgets import {tag}\n" + import_line)
    if "use" in added:
        text = text.replace("sink.put(", f"{tag}(sink, ")
    return text


def examples(added="", *, tag="guard"):
    return {
        "tasks.py": module("Tasks", "math", "status", "{\n        'key': value,\n    }", added=added, tag=tag),
        "jobs.py": module("Jobs", "os", "result", "{'v': value}", added=added, tag=tag,
                          offset="MODE = 4\n\n\ndef start(): return MODE\n\n\n"),
    }


def target(**options):
    return module("Hits", "pathlib", "receipt", "{'n': value + 5, 'time': now()}", **options)


def teach(world, *, altered=None, tag="guard", **options):
    return world.preview_working_files(altered or examples("import use", tag=tag),
                                       parents=examples(), within=True, **options)


@pytest.mark.parametrize("name", ["guard", "broadcast"])
def test_learn_import_and_use_together_without_a_grammar_name(world, tmp_path, name):
    taught = teach(world, tag=name)
    assert taught["pattern"] == "supported" and taught["method"] == "within"
    pattern, = world.s.neighbours(NodeID(taught["lesson_ids"][0]), "has_binding_pattern")
    assert world.s.node(pattern)["attrs"]["method"] == "paired_span"
    assert not taught["patch"]
    lesson, = taught["lesson_ids"]
    world.save(tmp_path / "memory")
    with closing(WorldAdapter.load(tmp_path / "memory")) as agent:
        values = {"metrics.py": target(), "run.py": target(offset="def ping():\n    return 0\n\n")}
        expected = {k: s.replace("import pathlib", f"from widgets import {name}\nimport pathlib").replace(
            "sink.put(", f"{name}(sink, ") for k, s in values.items()}
        result = agent.preview_working_files(values, lesson_id=lesson, within=True)
        assert result["changed"] == ["metrics.py:1", "run.py:1"] and not result["questions"]
        assert apply(values, result) == {p: sha(s.encode()) for p, s in expected.items()}
        again = agent.preview_working_files(expected, lesson_id=lesson, within=True)
        assert not again["patch"]
        assert not agent.preview_working_files(values, lesson_id=lesson)["patch"]
        key = NodeID(lesson)
        item, _ = agent.s.neighbours(key, "binding_example")
        assert binding_transfer.withdraw(agent, key, item)
        assert not agent.preview_working_files(values, lesson_id=lesson, within=True)["patch"]


def test_only_one_compatible_pair_in_the_same_record(world):
    taught = teach(world)
    other = target().replace("    return receipt", "    x = sink.put({'more': 1})\n    return receipt")
    current = {
        "right.py": target(),
        "no_use.py": target().replace("sink.put", "sink.reset"),
        "no_anchor.py": target(first="from pathlib import Path"),
        "only_import.py": target(added="import"),
        "only_call.py": target(added="use"),
        "two_calls.py": other,
        "captured.py": target().replace("sink, value", "sink, value, guard"),
        "unrelated.py": target().replace("sink.put", "other.put"),
        "literal.py": target().replace("receipt = sink.put({'n': value + 5, 'time': now()})",
                                        "receipt = 'sink.put({'"),
        "other_place.py": target().replace("receipt = sink.put(", "obj.receipt = sink.put(").replace(
            "    obj.receipt", "    if sink:\n        obj.receipt"),
    }
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"], within=True)
    expected = {**current, "right.py": target(added="import use")}
    assert result["changed"] == ["right.py:1"]
    assert apply(current, result) == {p: sha(s.encode()) for p, s in expected.items()}


def docket(owner, route, *, destination=None, prefix="cargo"):
    # Introduce the chosen destination after the docket heading. Follow
    # the route, then replace the hold marker on the delivery receipt.
    fields, groups = [], []

    def add(label, *pairs):
        start = len(fields)
        fields.extend(pairs)
        groups.append((start, len(fields), label))

    add("header", ("sign", prefix))
    if destination:
        add("destination", ("role", "send"), ("name", destination))
    add("owner", ("role", "from"), ("name", owner))
    for stop in route:
        add("route", ("name", stop))
    a = len(fields)
    add("receipt", ("role", "deliver"), ("name", destination or "hold"), ("sign", "seal"))
    groups.append((a + 1, a + 2, "stamp"))
    add("footer", ("sign", "end"))
    return fields, [(0, len(fields), "docket"), *groups]


def show(world, lesson, owner, route, recipient="office"):
    before, original = docket(owner, route)
    after, revised = docket(owner, route, destination=recipient)
    return binding_transfer.observe(world, lesson, before, after, groups=original, result_groups=revised,
                                    site=owner, isolate=True)


def test_reuse_on_a_docket_with_more_stops_and_no_program_reader(world):
    lesson = binding_transfer.practice(world, unit="docket/*")
    show(world, lesson, "ann", ["dock"])
    show(world, lesson, "pat", ["south", "gate"])
    route = ["ramp", "hill", "pier", "exit"]
    control = docket("fae", route, prefix="post")
    correct = docket("fae", route)
    present = docket("office", route)

    def query():
        examples = (correct, control, present)
        reply = binding_transfer.request(world, lesson, [f for f, _ in examples], within=True,
                                         groups=[g for _, g in examples])
        return world.s.node(reply)["attrs"]

    fields, groups = docket("fae", route, destination="office")
    original = query()
    assert original["predictions"] == [dict(index=0, output=fields)]
    assert original["windows"][0]["window"]["groups"] == tuple(groups)
    other = show(world, lesson, "sam", ["hut"], "yard")
    assert not query()["predictions"]
    assert binding_transfer.withdraw(world, lesson, other)
    assert query() == original


@pytest.mark.parametrize("reason", ["different", "unrelated", "third", "reuse", "empty"])
def test_withhold_if_the_two_changes_do_not_form_one_repeatable_lesson(world, reason):
    revised = examples("import use")
    if reason == "different":
        revised["jobs.py"] = revised["jobs.py"].replace("guard", "check")
    elif reason == "unrelated":
        revised = {p: s.replace("guard(sink", "check(sink") for p, s in revised.items()}
    elif reason == "third":
        revised["jobs.py"] = revised["jobs.py"].replace("MODE = 4", "MODE = 5")
    elif reason == "reuse":
        revised = {p: s.replace("guard", "sink") for p, s in revised.items()}
    else:
        revised = examples("import")
    lesson = teach(world, altered=revised)
    if lesson["lesson_ids"]:
        result = world.preview_working_files({"test.py": target()}, lesson_ids=lesson["lesson_ids"], within=True)
        assert not result["patch"]


@pytest.mark.parametrize("introduced,local", [("guard", "gu𝕒rd"), ("gu𝕒rd", "guard"), ("guard", "guard")])
def test_compiler_equivalent_local_names_cannot_take_over_the_use(world, introduced, local):
    import types

    source = target().replace("sink, value", "sink, value, " + local)
    function, = (x for x in compile(source, "", "exec").co_consts if isinstance(x, types.CodeType))
    assert function.co_varnames[2] == "guard"
    taught = teach(world, tag=introduced)
    changes = world.preview_working_files({"collision.py": source, "good.py": target()},
                                          lesson_ids=taught["lesson_ids"], within=True)
    assert changes["changed"] == ["good.py:1"] and "collision.py" not in changes["patch"]


def test_a_reserved_destination_without_a_printed_name_is_unavailable(world):
    lesson = binding_transfer.practice(world, unit="docket/*")
    show(world, lesson, "ann", ["dock"])
    show(world, lesson, "pat", ["south", "gate"])
    before, groups = docket("eve", ["dock"])
    request = binding_transfer.request(world, lesson, [before, before], within=True,
                                       reserved=[("office",), ()], groups=[groups, groups])
    assert [p["index"] for p in world.s.node(request)["attrs"]["predictions"]] == [1]


@pytest.mark.parametrize("changed", ["predecessor", "groups", "result_groups", "after", "spellings", "relation"])
def test_old_prediction_cannot_survive_altered_evidence_or_rule(world, changed):
    taught = teach(world)
    lesson = NodeID(taught["lesson_ids"][0])

    def query():
        return world.preview_working_files({"target.py": target()}, lesson_ids=taught["lesson_ids"], within=True)

    assert query()["patch"]
    example, _ = world.s.neighbours(lesson, "binding_example")
    values = world.s.node(example)["attrs"]
    if changed == "predecessor":
        world.s.set_attr(example, changed, [])
    elif changed == "spellings":
        world.s.set_attr(example, changed, {"guard": "x"})
    elif changed in ("groups", "result_groups"):
        world.s.set_attr(example, changed, values[changed][:1])
    elif changed == "after":
        world.s.set_attr(example, changed, [(k, "offer" if v == "guard" else v) for k, v in values[changed]])
    else:
        pattern, = world.s.neighbours(lesson, "has_binding_pattern")
        relation = world.s.node(pattern)["attrs"]["relation"]
        relation["name"] = "different"
        world.s.set_attr(pattern, changed, relation)
    assert not query()["patch"]
