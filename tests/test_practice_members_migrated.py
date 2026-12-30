"""Learn from two complete records. Only a change to the evidence changes the operation."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from domains.repository_checks import sha
from evaluation.repository_coding.working_files import apply
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def example(tag, first, second, extra=None, *, start=2, sep=", ", end="", language="py"):
    def member(key, value):
        return (repr(key) if language == "py" else key) + ": " + value

    fields = [member("tag", first), member("size", second)]
    if extra is not None:
        fields.insert(start, member("stale", extra))
    prefix = "const " if language == "js" else ""
    return f"{prefix}{tag} = {{" + sep.join(fields) + end + "}\n"


def teach(world, *, language="py", start=2, unit="auto", extra="0"):
    items = [("hot", "red", "1"), ("cold", "blue", "1")]

    def files(value):
        return {tag + "." + language: example(tag, x, y, value, start=start, language=language)
                for tag, x, y in items}

    return world.preview_working_files(files(extra), parents=files(None), unit=unit)


@pytest.mark.parametrize("language,unit", [("py", "dictionary"), ("py", "auto"), ("js", "object"), ("js", "auto")])
@pytest.mark.parametrize("start", range(3))
def test_keep_every_value_and_layout_across_two_files_after_restart(world, tmp_path, language, unit, start):
    taught = teach(world, language=language, unit=unit, start=start)
    assert taught["pattern"] == "supported"
    lesson, = taught["lesson_ids"]
    world.save(tmp_path / "agent")

    def files(value):
        return {name + "." + language: example(name, "next_tag(v)", "amount + 5", value, start=start, sep=sep,
                                                end=end, language=language)
                for name, sep, end in [("plain", ",", ""), ("more", ",\n   ", ",\n")]}

    with closing(WorldAdapter.load(tmp_path / "agent")) as restored:
        current, intended = files(None), files("0")
        preview = restored.preview_working_files(current, lesson_id=lesson)
        assert preview["status"] == "preview" and not preview["questions"]
        assert apply(current, preview) == {p: sha(s.encode()) for p, s in intended.items()}
        repeated = restored.preview_working_files(intended, lesson_id=lesson)
        assert not repeated["patch"] and not repeated["questions"]


def test_same_arity_other_keys_ambiguous_targets_and_other_record_owners(world):
    taught = teach(world, unit="dictionary")
    current = {
        "correct.py": "a = {'tag': url, 'size': 25}\n",
        "lookalike.py": "c = {'name': url, 'kind': 25}\n",
        "reordered.py": "d = {'size': 25, 'tag': url}\n",
        "existing.py": "e = {'tag': url, 'size': 25, 'stale': 7}\n",
        "smaller.py": "f = {'tag': url}\n",
        "duplicate.py": "g = {'tag': url, 'tag': 25}\n",
        "spread.py": "h = {'tag': url, **others}\n",
        "dynamic.py": "i = {name: url, 'size': 25}\n",
        "returned.py": "def f(): return {'tag': url, 'size': 25}\n",
    }
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    expected = {**current, "correct.py": "a = {'tag': url, 'size': 25, 'stale': 0}\n"}
    assert result["changed"] == ["correct.py:1"] and not result["questions"]
    assert apply(current, result) == {p: sha(s.encode()) for p, s in expected.items()}


@pytest.mark.parametrize("unit", ["auto", "dictionary"])
@pytest.mark.parametrize("expression", ["wrap(SIZE)", "SIZE", "f'{SIZE}'"])
def test_new_use_hidden_inside_an_item_cannot_capture_a_name(world, unit, expression):
    taught = teach(world, unit=unit, extra=expression)
    current = {
        "free.py": example("good", "orange", "11"),
        "local.py": "def show(SIZE):\n    " + example("bad", "orange", "11"),
        "shadow.py": "scope = lambda SIZE: (" + example("bad", "orange", "11").split(" = ")[1].strip() + ")\n",
    }
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    assert result["changed"] == ["free.py:1"]
    assert any(q.get("exception") == "reserved" for q in result["questions"])
    assert "local.py" not in result["patch"]


@pytest.mark.parametrize("damage", ["withdraw", "labels", "spans", "addition", "negative"])
def test_authority_comes_from_live_observations(world, tmp_path, damage):
    taught = teach(world, unit="dictionary")
    lesson_id, = taught["lesson_ids"]
    current = {"new.py": example("new", "orange", "2")}

    def query(agent):
        return agent.preview_working_files(current, lesson_id=lesson_id)

    assert query(world)["changed"] == [1]
    world.save(tmp_path / "agent")
    with closing(WorldAdapter.load(tmp_path / "agent")) as agent:
        lesson = NodeID(lesson_id)
        item, _ = agent.s.neighbours(lesson, "binding_example")
        data = agent.s.node(item)["attrs"]
        if damage == "withdraw":
            assert learn.withdraw(agent, lesson, item)
        elif damage == "negative":
            assert agent.preview_working_files(
                current, lesson_id=lesson_id, keep_lines=[1])["changed"] == []
        elif damage == "addition":
            agent.s.set_attr(item, "after", [(s, t.replace("'stale': 0", "'stale': 1")) for s, t in data["after"]])
        else:
            before, after = data["members"]
            if damage == "labels":
                after["keys"][0] = "different"
            else:
                before["ranges"][0] = (0, 2)
            agent.s.set_attr(item, "members", (before, after))
        assert not query(agent)["patch"]


@pytest.mark.parametrize("first,second", [
    ("0", "1"), ("0", None), ("b", "b"), ("0", "0"),
])
def test_replay_requires_two_distinct_records_and_one_common_change(world, first, second):
    a, b = ("x", "x") if first == second == "0" else ("x", "y")
    previous = {"a.py": example("a", a, "2"), "b.py": example("b", b, "2")}
    revised = {"a.py": example("a", a, "2", first), "b.py": example("b", b, "4" if first == "b" else "2", second)}
    result = world.preview_working_files(revised, parents=previous, unit="dictionary")
    p = world.preview_working_files({"c.py": example("c", "z", "3")}, lesson_ids=result["lesson_ids"])
    assert not p["patch"]


def test_target_choice_cannot_bypass_labels_or_order(world):
    taught = teach(world, unit="dictionary")
    current = {"a.py": example("a", "orange", "3"), "b.py": example("b", "purple", "3"),
               "c.py": "c = {'kind': 'orange', 'size': 3}\n"}
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"],
                                         target_sites=["b.py:1", "c.py:1"])
    assert result["changed"] == ["b.py:1"]


def board(west, east, *, center=None, owner="rail", separator=" "):
    """Read a non-program record with multi-cell values, including a separator."""
    names, ranges = [], []
    fields = [("begin", "")]
    signals = [("west", west), ("east", east)]
    if center is not None:
        signals.insert(1, ("center", center))
    for label, items in signals:
        if names:
            fields.append(("divider", separator))
        start = len(fields)
        names.append(label)
        fields.append(("location", label))
        fields.extend(("colour", item) for item in items)
        ranges.append((start, len(fields)))
    fields.append(("end", "."))
    return fields, dict(owner=[owner], keys=names, ranges=ranges, names=[() for _ in names])


def test_same_induction_on_a_signal_board_without_a_program_or_grammar(world):
    lesson = learn.practice(world)

    def show(a, b, *, center=(6,)):
        old, before = board(a, b)
        new, after = board(a, b, center=center)
        return learn.observe(world, lesson, old, new, members=(before, after))

    show([1, 7], [2, 9])
    show([3], [4])

    def read():
        fresh, description = board([0, 1, 2], [5, 8], separator=" | ")
        rows = [fresh] * 3
        info = [description, {**description, "owner": ["road"]}, None]
        request = learn.request(world, lesson, rows, document={"members": info})
        return world.s.node(request)["attrs"]

    updated, _ = board([0, 1, 2], [5, 8], center=[6], separator=" | ")
    result = read()
    assert result["predictions"] == [{"index": 0, "output": updated}]
    objection = show([1], [2], center=[8])
    assert not read()["predictions"]
    assert learn.withdraw(world, lesson, objection)
    assert read() == result
    missing = learn.observe(world, lesson, board([1], [3])[0], board([2], [3])[0])
    assert not read()["predictions"]
    assert learn.withdraw(world, lesson, missing)
    assert read() == result


@pytest.mark.parametrize("change", [
    {"keys": ["a"]}, {"owner": "a"}, {"names": [["z"], "x"]}, {"ranges": [1, 2]},
    {"ranges": [(0, 3), (2, 4)]}, {"ranges": [(1, 3), (4, 74)]}, {"ranges": [(False, 2), (3, 5)]},
])
def test_bad_range_readings_rejected_at_ingest(world, change):
    lesson = learn.practice(world)
    fields, data = board([1], [2])
    altered = {**data, **change}
    with pytest.raises(ValueError):
        learn.request(world, lesson, [fields], document={"members": [altered]})
    with pytest.raises(ValueError):
        learn.observe(world, lesson, fields, fields, members=(data, altered))
    assert not world.s.neighbours(lesson, "binding_example")
    assert not world.s.neighbours(lesson, "binding_request")


@pytest.mark.parametrize("unit", ["auto", "field_initializer_list", "struct_expression.body",
                                  "struct_expression/field_initializer_list"])
def test_named_record_type_and_order_survive_a_new_constructor_site(world, unit):
    def source(name, x, y, *, flag=False, kind="Limit"):
        extra = ", live: false" if flag else ""
        return f"fn {name}() {{ let v = {kind} {{ key: {x}, count: {y}{extra} }}; }}\n"

    def examples(flag):
        return {"a.rs": source("create", "label", "2", flag=flag),
                "b.rs": source("repeat", "choice", "4", flag=flag)}

    taught = world.preview_working_files(examples(True), parents=examples(False), unit=unit)
    assert taught["method"] == "member" and taught["pattern"] == "supported"
    plain = source("emit", "other()", "size + 1")
    current = {
        "right.rs": plain,
        "other.rs": plain.replace("Limit", "Node"),
        "scoped.rs": plain.replace("Limit", "area::Limit"),
        "labels.rs": plain.replace("key:", "r#live:"),
        "spread.rs": plain.replace("count: size + 1", "..base"),
        "repeated.rs": plain.replace("count:", "r#key:"),
        "present.rs": plain.replace("size + 1", "size, live: true"),
    }
    reply = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    expected = {**current, "right.rs": source("emit", "other()", "size + 1", flag=True)}
    assert reply["changed"] == ["right.rs:1"]
    assert apply(current, reply) == {p: sha(s.encode()) for p, s in expected.items()}


def test_an_inconsistent_separator_does_not_vote_for_a_new_one(world):
    previous = {"a.py": "a = {'x': 4, 'y': 6, 'z': 9}\n", "b.py": "b = {'x': 3, 'y': 2, 'z': 7}\n"}
    updated = {name: source.replace("}", ", 'w': 1}") for name, source in previous.items()}
    taught = world.preview_working_files(updated, parents=previous, unit="dictionary")
    current = {"a.py": "c = {'x': 1, 'y': 2,'z': 3}\n", "b.py": "d = {'x': 1, 'y': 2, 'z': 3}\n"}
    result = world.preview_working_files(current, lesson_ids=taught["lesson_ids"])
    assert result["changed"] == ["b.py:1"]
