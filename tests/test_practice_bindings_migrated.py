"""A name used inside a narrower scope cannot be renamed on spelling alone."""
from contextlib import closing
import subprocess
import sys

import pytest

from domains import code_practice
from substrate.world_adapter import WorldAdapter


@pytest.fixture(scope="module")
def rename(tmp_path_factory):
    saved = tmp_path_factory.mktemp("lesson") / "brush"
    old = "class Brush:\n    pass\n\nitems: list[Brush] = []\nthing = Brush()\n"
    working = old.replace("class Brush", "class Pen")
    with closing(WorldAdapter(seeds=())) as world:
        ask = world.preview_working_edits("types.py", working, parent=old)
        answer = world.answer_working_edit("types.py", working, ask["request_id"], "use")
        assert answer["changed"] == [4, 5]
        lesson, = answer["lesson_ids"]
        world.save(saved)
    return saved, lesson


@pytest.mark.parametrize("source", [
    "draw = (lambda Pen:\n    Brush())\n",
    "draw = (lambda Brush:\n    Brush())\n",
    "def get():\n    return (lambda *args, Pen:\n        Brush())(\n        1, Pen=str)\n",
    "items = [\n    Brush()\n    for Pen in data]\n",
    "items = [\n    Brush()\n    for Brush in data]\n",
    "items = {\n    Brush()\n    for _, (x, *Pen) in data}\n",
    "items = {\n    Brush(): x\n    for x in data for Pen in x}\n",
    "items = (\n    Brush()\n    for Pen in data)\n",
    "items = [item for Pen in data for item in\n    Brush()]\n",
    "items = [x for x, Pen in data if\n    Brush()]\n",
])
def test_neither_the_local_nor_a_reference_it_would_capture_can_be_changed(rename, source):
    saved, lesson = rename
    with closing(WorldAdapter.load(saved)) as world:
        result = world.preview_working_edits("use.py", source, lesson_id=lesson)
        assert not result["patch"]
        assert any(q.get("exception") == "reserved" for q in result["questions"])


def test_the_edit_is_still_possible_just_outside_the_expression(rename, tmp_path):
    saved, lesson = rename
    source = ("class Pen:\n    pass\n"
              "pick = lambda Pen=(\n    Brush()\n): Pen\n"
              "choose = (lambda Pen:\n    Brush())\n"
              "values = [\n    Brush()\n    for Pen in [str]]\n"
              "rest = [\n    Brush()\n    for other in [str]]\n"
              "thing = Brush()\n")
    with closing(WorldAdapter.load(saved)) as world:
        result = world.preview_working_edits("use.py", source, lesson_id=lesson)
    assert result["changed"] == [4, 12, 14]
    path = tmp_path / "use.py"
    path.write_text(source)
    subprocess.run(["git", "apply", "--no-index", "-"], input=result["patch"].encode(), cwd=tmp_path, check=True)
    # The unchanged expressions must still construct a global Brush, even though
    # a local Pen denotes str. The other expressions now construct a Pen.
    checks = ("assert type(pick()) is Pen and type(choose(str)) is Brush\n"
              "assert list(map(type, values)) == [Brush] and list(map(type, rest)) == [Pen]\n"
              "assert type(thing) is Pen\n")
    subprocess.run([sys.executable, "-I", "-c", "class Brush: pass\n" + path.read_text() + checks],
                   check=True, timeout=10)


@pytest.mark.parametrize("param,changed", [("", [3, 4]), ("Pen", [])])
def test_first_iterable_and_following_code_resolve_in_the_surrounding_function(rename, param, changed):
    saved, lesson = rename
    source = (f"def make({param}):\n"
              "    items = [Pen for Pen in\n"
              "             Brush()]\n"
              "    return Brush()\n")
    with closing(WorldAdapter.load(saved)) as world:
        result = world.preview_working_edits("use.py", source, lesson_id=lesson)
        assert result["changed"] == changed


def test_one_line_exposes_separate_bindings_at_the_actual_byte_ranges():
    text = 'data = "↔", (lambda key: keep(1)), (lambda other: keep(2)), keep(3)\n'
    calls = code_practice.units(text, "python", "call/*")
    assert [c.enclosed for c in calls] == [{"key"}, {"other"}, set()]
    assert all(not row.reserved for row in calls)
    assert not code_practice.lines("let x = a => pick(a);\n", "javascript")[0].enclosed


def test_an_explicit_address_cannot_override_the_expression_scope(rename):
    saved, lesson = rename
    source = "x = (\n    Brush()\n    for Pen in kinds)\ny = Brush()\n"
    with closing(WorldAdapter.load(saved)) as world:
        blocked = world.preview_working_edits("use.py", source, lesson_id=lesson, target_sites=["2"])
        assert not blocked["patch"]
        free = world.preview_working_edits("use.py", source, lesson_id=lesson, target_sites=["4"])
        assert free["changed"] == [4]


def test_record_with_a_narrower_binding_cannot_gain_a_second_occurrence_or_lose_the_first():
    from domains import binding_transfer

    def row(*items):
        return [("label", item) for item in items]

    with closing(WorldAdapter(seeds=())) as world:
        lesson = binding_transfer.practice(world)
        for colour in ["red", "blue"]:
            binding_transfer.observe(world, lesson, row("source", colour, "result"), row("result", colour, "result"))
        request = binding_transfer.request(world, lesson, [row("source", "green", "result")] * 3,
                                           document={"enclosed": [[], ["result"], ["source"]]})
        attrs = world.s.node(request)["attrs"]
        assert attrs["predictions"] == [{"index": 0, "output": row("result", "green", "result")}]
        assert attrs["exceptions"] == [dict(index=i, reasons="reserved") for i in [1, 2]]


@pytest.mark.parametrize("source,protected", [
    ("draw = lambda: (\n    (Pen := str),\n    Brush())\n", True),
    ("draw = lambda: (\n    (Brush := str),\n    Brush())\n", True),
    ("draw = lambda: (\n    [Pen := x for x in xs],\n    Brush())\n", True),
    ("draw = lambda: (\n    (lambda x=(Pen := str): x),\n    Brush())\n", True),
    ("draw = lambda: (\n    (lambda: (Pen := str)),\n    Brush())\n", False),
    ("draw = lambda: (\n    (other := str),\n    Brush())\n", False),
])
def test_assignment_targets_belong_to_their_own_lambda(rename, source, protected):
    saved, lesson = rename
    with closing(WorldAdapter.load(saved)) as world:
        result = world.preview_working_edits("use.py", source, lesson_id=lesson)
        assert result["changed"] == ([] if protected else [3])
        assert bool(result["patch"]) is not protected


def test_the_question_does_not_offer_to_change_a_locally_bound_call():
    original = "Brush(a)\nBrush(b)\n"
    working = "items = (lambda Pen: Brush(c)), (lambda other: Brush(y)), Brush(x)\n"
    with closing(WorldAdapter(seeds=())) as world:
        taught = world.preview_working_edits("show.py", original.replace("Brush", "Pen"), parent=original,
                                             unit="call.function/*")
        first = world.preview_working_edits("use.py", working, lesson_ids=taught["lesson_ids"])
        prompt, blocked = first["questions"]
        assert prompt["column"] == 48 and len(prompt["covers"]) == 2
        assert blocked == dict(line=1, column=22, exception="reserved")
        result = world.answer_working_edit("use.py", working, first["request_id"], "use")
        assert result["changed_sites"] == [dict(line=1, column=c) for c in (48, 59)]
        assert "+items = (lambda Pen: Brush(c)), (lambda other: Pen(y)), Pen(x)" in result["patch"]


@pytest.mark.parametrize("unit,column", [("lambda/*", 9), ("assignment/*", 1)])
def test_an_inner_replacement_obeys_the_same_bindings_even_with_an_address(unit, column):
    before = "x = lambda blue: Brush(a)\ny = lambda green: Brush(b)\n"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = world.preview_working_edits("show.py", before.replace("Brush", "Pen"), parent=before,
                                             unit=unit, within=True)
        opts = dict(lesson_ids=lesson["lesson_ids"], within=True)
        address = [f"1:{column}"]
        for targets in ([], address):
            denied = world.preview_working_edits("use.py", "maker = lambda Pen: Brush(c)\n",
                                                 target_sites=targets, **opts)
            assert not denied["patch"] and not denied["windows"]
            assert denied["questions"] == [dict(line=1, column=column, exception="reserved", bindings=["Pen"])]
        result = world.preview_working_edits("use.py", "maker = lambda yellow: Brush(c)\n",
                                             target_sites=address, **opts)
        assert "+maker = lambda yellow: Pen(c)" in result["patch"]


@pytest.mark.parametrize("later", [
    "lambda Pen: Pen",
    "lambda Brush: Brush",
    "tuple(Pen for Pen in values)",
    "[Brush() for Brush in values]",
    "(\n        Pen\n        for Pen in values)",
])
def test_an_unrelated_expression_in_the_same_body_does_not_block_a_replacement(later):
    before = "def a():\n    x = Brush(a)\ndef b():\n    y = Brush(b)\n"
    source = f"def café():\n    result = Brush(c)\n    later = {later}\n"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = world.preview_working_edits("show.py", before.replace("Brush", "Pen"), parent=before,
                                             unit="function_definition.body/*", within=True)
        result = world.preview_working_edits("use.py", source, lesson_ids=lesson["lesson_ids"],
                                             within=True, target_sites=["2:5"])
        assert not result["questions"] and result["changed"] == [2]
        assert "-    result = Brush(c)\n+    result = Pen(c)\n" in result["patch"]


def test_terminal_expression_ranges_account_for_relative_gaps_and_utf8_columns():
    from domains import code_practice

    source = ("def café():\r\n"
              "    source = 'δ', (lambda Pen: (\r\n"
              "        Paint(Brush()))), [Brush(q) for q in Brush()]\r\n")
    row, = code_practice.units(source, "python", "function_definition.body/*")
    selected = [(row.body(row.fields[a:b]), names) for a, b, names in row.enclosed_spans]
    # The first iterable is evaluated outside the comprehension.
    assert selected == [("Pen", ("Pen",)), ("Paint(Brush())", ("Pen",)),
                        ("Brush(q)", ("q",)), ("q", ("q",))]


@pytest.mark.parametrize("within", [True, False])
@pytest.mark.parametrize("old,new,bound", [("Brush", "𝑃en", "Pen"), ("𝑩rush", "Pen", "Brush")])
def test_compiler_spelling_blocks_a_capture_without_changing_the_rendered_text(
        tmp_path, within, old, new, bound):
    before = f"x = lambda blue: {old}(a)\ny = lambda green: {old}(b)\n"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = world.preview_working_edits("show.py", before.replace(old, new), parent=before,
                                             unit="assignment/*", within=within)
        world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as world:
        args = dict(lesson_ids=lesson["lesson_ids"], within=within, target_sites=["1:1"])
        result = world.preview_working_edits("use.py", f"draw = lambda {bound}: {old}(c)\n", **args)
        assert not result["patch"] and result["questions"][0]["exception"] == "reserved"
        if within:
            assert result["questions"][0]["bindings"] == [bound]
        free = world.preview_working_edits("use.py", f"draw = lambda other: {old}(c)\n", **args)
        assert f"+draw = lambda other: {new}(c)" in free["patch"]


@pytest.mark.parametrize("unit", [None, "call", "call/*"])
def test_an_introduced_spelling_also_respects_function_parameters(unit):
    before = "Brush(a)\nBrush(b)\n"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = world.preview_working_edits("show.py", before.replace("Brush", "𝑃en"), parent=before, unit=unit)
        for param in ("Pen", "𝑃en", "other"):
            sample = f"def render({param}):\n    Brush(c)\n"
            result = world.preview_working_edits("use.py", sample, lesson_ids=lesson["lesson_ids"])
            if param == "other":
                assert "+    𝑃en(c)" in result["patch"]
            else:
                assert not result["patch"] and result["questions"][0]["exception"] == "reserved"


def field_lesson(student, unit, form, *, arguments=False):
    lesson = None
    for obj, old, new in (("row", "left", "right"), ("box", "hot", "cold")):
        params = f"{obj}, {old}, {new}" if arguments else obj

        def access(word):
            return f"def value({params}):\n    return " + form.format(obj=obj, name=word) + "\n"

        result = student.preview_working_edits(
            "demo.py", access(new), parent=access(old), unit=unit, lesson_id=lesson,
            instruction=f"read {obj} {old} as {new}")
        lesson, = result["lesson_ids"]
    assert result["pattern"] == "supported"


@pytest.mark.parametrize("unit", ["subscript/string", "subscript/*"])
@pytest.mark.parametrize("arguments", [True, False])
def test_quoted_fields_do_not_add_or_remove_local_references(unit, arguments, tmp_path):
    with closing(WorldAdapter(seeds=())) as student:
        field_lesson(student, unit, '{obj}["{name}"]', arguments=arguments)
        student.save(tmp_path / "student")
    with closing(WorldAdapter.load(tmp_path / "student")) as student:
        for args in ("", ", seconds", ", samples", ", seconds, samples"):
            text = f'def value(stats{args}):\n    return stats["seconds"]\n'
            answer = student.preview_working_edits("cost.py", text, instruction="read stats seconds as samples")
            assert answer["changed"] == [2] and '+    return stats["samples"]' in answer["patch"]
        other = "def value(stats, seconds):\n    return stats[seconds]\n"
        withheld = student.preview_working_edits("cost.py", other, instruction="read stats seconds as samples")
        assert not withheld["patch"]


@pytest.mark.parametrize("unit,form", [
    ("subscript/*", "{obj}[{name}]"),
    ("tuple/*", '({obj}["{name}"], {name})'),
    ("tuple/*", '({name}, {obj}["{name}"])'),
])
def test_the_same_spelling_as_a_real_reference_still_blocks_a_change(unit, form):
    with closing(WorldAdapter(seeds=())) as student:
        field_lesson(student, unit, form)
        body = form.format(obj="stats", name="seconds")
        for arg in ("", ", seconds", ", samples", ", seconds, samples"):
            text = f"def value(stats{arg}):\n    return {body}\n"
            answer = student.preview_working_edits("cost.py", text, instruction="read stats seconds as samples")
            if arg:
                assert not answer["patch"] and answer["questions"][0]["exception"] == "reserved"
            else:
                assert answer["changed"] == [2] and body.replace("seconds", "samples") in answer["patch"]


def test_instruction_can_change_a_key_inside_a_narrower_scope():
    with closing(WorldAdapter(seeds=())) as student:
        field_lesson(student, "subscript/string", '{obj}["{name}"]')
        source = 'def values(stats):\n    return [stats["seconds"] for seconds in range(2)]\n'
        answer = student.preview_working_edits("cost.py", source, instruction="read stats seconds as samples")
        assert answer["changed"] == [2] and 'stats["samples"] for seconds in' in answer["patch"]


def test_field_context_tracks_the_exact_expression_in_byte_columns():
    src = 'é = d["x"]\nd["x"].tag = d["x"].tag\ndel d[\n  "x"\n]\nd["x"] += 1\n'
    rows = code_practice.units(src, "python", "subscript|attribute", typed_children=True, nested=True)
    observed = [(src.encode()[slice(*r.extent)].decode(), role[1])
                for r in rows for role in r.context if isinstance(role, tuple) and role[0] == "expr_context"]
    assert observed == [
        ('d["x"]', "Load"), ('d["x"].tag', "Store"), ('d["x"]', "Load"),
        ('d["x"].tag', "Load"), ('d["x"]', "Load"), ('d[\n  "x"\n]', "Del"), ('d["x"]', "Store"),
    ]


@pytest.mark.parametrize("unit,form", [("subscript/string", '{obj}["{name}"]'), ("attribute", "{obj}.{name}")])
@pytest.mark.parametrize("roles,lines", [
    (("answer = {}", "def get(box):\n    return {}"), [2]),
    (("{} = 3", "{} = 4"), [1]),
    (("{} = 3", "answer = {}"), [1, 2]),
])
def test_taught_context_distinguishes_reading_and_writing_after_reload(unit, form, roles, lines, tmp_path):
    with closing(WorldAdapter(seeds=())) as student:
        lesson = None
        for frame, (obj, old, new) in zip(roles, (("row", "left", "right"), ("box", "hot", "cold"))):
            def show(name):
                return frame.format(form.format(obj=obj, name=name)) + "\n"

            result = student.preview_working_edits(
                "demo.py", show(new), parent=show(old), unit=unit, lesson_id=lesson,
                instruction=f"route {obj} {old} to {new}")
            lesson, = result["lesson_ids"]
        assert result["pattern"] == "supported"
        student.save(tmp_path / "student")

    with closing(WorldAdapter.load(tmp_path / "student")) as student:
        body = form.format(obj="stats", name="age")

        def ask(src):
            return student.preview_working_edits("cost.py", src, instruction="route stats age to count")

        source = f"{body} = 4\nanswer = {body}\n"
        for number, line in enumerate(source.splitlines(keepends=True), 1):
            assert bool(ask(line)["patch"]) == (number in lines)
        assert not ask(f"del {body}\n")["patch"]
        proposal = ask(source)
        if len(lines) == 1:
            assert proposal["changed"] == lines
            required = "Load" if lines == [2] else "Store"
            assert proposal["questions"][0]["missing_roles"] == [("expr_context", required)]
        else:
            assert not proposal["patch"] and len(proposal["questions"][0]["candidates"]) == 2


@pytest.mark.parametrize("unit", ["attribute", "attribute/*", "attribute|subscript"])
@pytest.mark.parametrize("arguments", [True, False])
def test_taught_attribute_is_not_a_local_reference(unit, arguments, tmp_path):
    with closing(WorldAdapter(seeds=())) as student:
        field_lesson(student, unit, "{obj}.{name}", arguments=arguments)
        student.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as student:
        for params in ("", ", seconds", ", samples", ", seconds, samples"):
            text = f"def value(stats{params}):\n    return stats.seconds\n"
            answer = student.preview_working_edits("cost.py", text, instruction="read stats seconds as samples")
            assert answer["changed"] == [2] and "+    return stats.samples" in answer["patch"]
        source = "def value(stats):\n    return [stats.seconds for samples in range(5)]\n"
        inner = student.preview_working_edits("cost.py", source, instruction="read stats seconds as samples")
        assert inner["changed"] == [2] and "stats.samples for samples" in inner["patch"]
        if unit.endswith("/*"):
            # This syntax view also observes the enclosing function name.
            other = student.preview_working_edits("cost.py", source.replace("value(", "other("),
                                                  instruction="read stats seconds as samples")
            assert not other["patch"] and "function_definition value" in other["questions"][0]["missing_roles"]


@pytest.mark.parametrize("form", ["({obj}.{name}, {name})", "({name}, {obj}.{name})",
                                  "({name}.{obj}, {obj}.{name})"])
def test_attribute_does_not_license_replacing_a_local_or_the_receiver(form):
    with closing(WorldAdapter(seeds=())) as student:
        field_lesson(student, "tuple/*", form)
        body = form.format(obj="stats", name="seconds")
        for params in ("", ", seconds", ", samples", ", seconds, samples"):
            text = f"def value(stats{params}):\n    return {body}\n"
            reply = student.preview_working_edits("cost.py", text, instruction="read stats seconds as samples")
            if params:
                assert not reply["patch"] and reply["questions"][0]["exception"] == "reserved"
            else:
                assert reply["changed"] == [2] and body.replace("seconds", "samples") in reply["patch"]
