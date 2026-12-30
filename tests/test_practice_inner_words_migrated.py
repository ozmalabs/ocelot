"""Name a change inside a unit, leaving the rest of the unit alone."""
from contextlib import closing
from dataclasses import replace
from hashlib import sha256
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import code_practice
from substrate.world_adapter import WorldAdapter


UNIT = "function_definition.body/*"
ASK = "after wrap run label with stamp"
SOURCE = "def ship(box, stamp):\n    prepare(box)\n    wrap(box)\n    close()\n"
UPDATED = SOURCE.replace("    close()", "    label(box, stamp)\n    close()")
EXAMPLES = (
    ("fold", "send", "paper", "address", "check()", "return True"),
    ("bake", "decorate", "cake", "fruit", "start(timer)", "serve()"),
)


def teach(agent, args, previous=None, *, before=False):
    anchor, action, item, extra, opening, closing_call = args
    old = (f"def do_{anchor}({item}, {extra}):\n    {opening}\n"
           f"    {anchor}({item})\n    {closing_call}\n")
    here = f"    {anchor}({item})\n"
    new = f"    {action}({item}, {extra})\n"
    return agent.preview_working_edits(
        "demo.py", old.replace(here, new + here if before else here + new), parent=old, unit=UNIT, within=True,
        lesson_id=previous, instruction=f"{'before' if before else 'after'} {anchor} run {action} with {extra}")


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as student:
        first = teach(student, EXAMPLES[0])
        assert first["pattern"] == "need_distinct_instructions"
        assert teach(student, EXAMPLES[1], first["lesson_ids"][0])["pattern"] == "supported"
        yield student


def ask(agent, source=SOURCE, **kwargs):
    return agent.preview_working_edits("ship.py", source, instruction=ASK, within=True, **kwargs)


def digest(text):
    return sha256(text.encode()).hexdigest()


@pytest.mark.parametrize("before", [False, True])
def test_name_the_neighbour_on_either_side_over_two_restarts(tmp_path, before):
    with closing(WorldAdapter(seeds=())) as teacher:
        first = teach(teacher, EXAMPLES[0], before=before)
        teacher.save(tmp_path / "one")
    with closing(WorldAdapter.load(tmp_path / "one")) as teacher:
        result = teach(teacher, EXAMPLES[1], first["lesson_ids"][0], before=before)
        assert result["pattern"] == "supported"
        teacher.save(tmp_path / "two")
    with closing(WorldAdapter.load(tmp_path / "two")) as student:
        phrase = ASK.replace("after", "before") if before else ASK
        expected = SOURCE.replace("    wrap", "    label(box, stamp)\n    wrap") if before else UPDATED
        preview = student.preview_working_edits("file.py", SOURCE, instruction=phrase, within=True)
        assert preview["windows"] == [dict(line=2, column=5, first=3, last=3)]
        assert preview["after"] == digest(expected)
        repeated = student.preview_working_edits("file.py", expected, instruction=phrase, within=True)
        assert not repeated["patch"]


def test_match_the_taught_scope_and_request_a_location_for_multiple_matches(agent):
    plain = agent.preview_working_edits("ship.py", SOURCE, instruction=ASK)
    assert plain["pattern"] == "need_grouped_record" and not plain["patch"]
    a = SOURCE + SOURCE.replace("ship", "deliver")
    candidates = ask(agent, a)
    assert not candidates["patch"]
    assert [part["first"] for part in candidates["windows"]] == [3, 7]
    one = ask(agent, a, target_sites=["6:5"])
    assert one["after"] == digest(SOURCE + UPDATED.replace("ship", "deliver"))
    answer = agent.answer_working_edit("ship.py", a, candidates["request_id"], "group-1", omit_sites=["2:5"])
    assert answer["patch"] == one["patch"]


def test_complete_statement_and_unique_match_are_required(agent):
    for s in ("if ok:\n        wrap(box)", "wrap(box)\n    wrap(box)", "other(wrap(box))", "return wrap(box)"):
        assert not ask(agent, SOURCE.replace("wrap(box)", s))["patch"]
    assert not ask(agent, UPDATED.replace("    label", "    interim()\n    label"))["patch"]


@pytest.mark.parametrize("before", [True, False])
def test_a_local_first_mentioned_later_cannot_supply_the_extra_word(agent, before):
    s = SOURCE.replace(", stamp", "")
    anchor = "    prepare" if before else "    close"
    source = s.replace(anchor, "    stamp = get()\n" + anchor)
    answer = ask(agent, source, target_sites=["2:5"])
    assert bool(answer["patch"]) == before
    if not before:
        assert answer["questions"][0]["bindings"] == ["stamp"]
    assert ask(agent, s)["questions"][0]["missing"] == "stamp"
    assert not ask(agent, SOURCE.replace(", stamp", ", stamp, label"))["patch"]


def test_inner_and_outer_function_bindings_are_distinct(agent):
    nested = ("def send(stamp):\n    def box_it(box):\n        begin()\n        wrap(box)\n        end()\n"
              "    return box_it\n")
    late = nested.replace("send", "queue").replace("        end()", "        stamp = get()")
    only = nested.replace("        end()", "        label(box, stamp)\n        end()")
    answer = ask(agent, nested + late)
    assert answer["after"] == digest(only + late)
    assert answer["questions"][0]["bindings"] == ["stamp"]
    assert not ask(agent, late, target_sites=["3:9"])["patch"]


def test_disagreeing_neighbours_and_lost_examples_do_not_authorise_an_edit(agent):
    source = "def demo(v):\n    wash(v)\n    dry(v)\n"
    first = agent.preview_working_edits(
        "file.py", source.replace("    dry", "    mix(v)\n    dry"),
        parent=source, within=True, unit=UNIT, instruction="between wash dry use mix")
    assert first["pattern"] == "need_complete_sequence" and not first["patch"]
    saved, = ask(agent)["lesson_ids"]
    example = next(n for n in agent.s.nodes("BindingExample") if
                   ("word", "fold") in agent.s.node(n)["attrs"]["instruction"])
    assert agent.s.remove_edge(NodeID(saved), "binding_example", example)
    assert not ask(agent)["patch"]


def test_check_a_real_relation_on_unrelated_ordered_records(agent):
    from domains import binding_transfer as learn

    # Each pass has independent signs and values. There is no parser,
    # code adapter, checker, source address or known domain vocabulary.
    lesson = learn.practice(agent, unit="raffle", instructed=True)

    def card(start, slot, colour, label):
        before = [("mark", v) for v in (start, "item", slot, colour, "close")]
        after = before[:4] + [("mark", "badge"), ("mark", label), ("mark", colour)] + before[4:]
        groups = [(0, 5, "card"), (0, 1, "title"), (1, 4, "entry"), (4, 5, "end")]
        result = [(0, 8, "card"), (0, 1, "title"), (1, 4, "entry"), (4, 7, "stamp"), (7, 8, "end")]
        return before, after, groups, result, f"mur {slot} ven {label}"

    for row in [("north", "box", "red", "seal"), ("west", "can", "pink", "star")]:
        before, after, groups, result, phrase = card(*row)
        learn.observe(agent, lesson, before, after, groups=groups, result_groups=result, instruction=phrase,
                      isolate=True)
    before, after, groups, result, phrase = card("south", "jar", "green", "stripe")
    request = learn.request(agent, lesson, [before], groups=[groups], instruction=phrase, within=True)
    receipt = agent.s.node(request)["attrs"]
    assert receipt["predictions"] == [dict(index=0, output=after)]
    assert receipt["windows"][0]["window"]["groups"] == tuple(result)


def test_enclosing_readings_preserve_context_and_every_group():
    source = "def top():\n    def nested():\n        notify()\n    return nested\n"

    def parse(s):
        return code_practice.units(s, "python", UNIT, nested=True, typed_children=True)

    rows = parse(source)
    update = source.replace("notify()", "notify()\n        result()")
    inner = parse(update)[1]
    render = code_practice._render_occurrences
    expected, _ = render(source, rows, {1: inner.fields}, parse, within=True)
    assert expected == update

    def changed_parent(s):
        parent, nested = parse(s)
        return [replace(parent, groups=parent.groups[:-1]), nested]

    with pytest.raises(ValueError, match="syntax boundary"):
        render(source, rows, {1: inner.fields}, changed_parent, within=True)


def test_cli_teaches_and_reuses_an_instruction_inside_a_function(tmp_path):
    root = tmp_path / "work"
    root.mkdir()
    name = "parcel.py"
    path = root / name
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    base = ("def fold_up(paper, address):\n    fold(paper)\n    return True\n"
            "def start(cake, fruit):\n    open_oven()\n    bake(cake)\n    eat()\n")
    path.write_text(base)
    subprocess.run(["git", "add", name], cwd=root, check=True)
    subprocess.run(["git", "-c", "user.email=learn@example.org", "-c", "user.name=Practice", "commit", "-qm", "start"],
                   cwd=root, check=True)

    def run(text, *args):
        path.write_text(text)
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", name, "--within",
                   "--json", *map(str, args)]
        done = subprocess.run(command, capture_output=True, text=True, timeout=90)
        assert done.returncode in (0, 2), done.stderr
        assert path.read_text() == text
        return json.loads(done.stdout)

    first, second = tmp_path / "first", tmp_path / "second"
    lesson = run(base.replace("    return", "    send(paper, address)\n    return"), "--learn-edits",
                 "--describe-edit", "after fold run send with address", "--unit", UNIT, "--save-session", first)
    taught = run(base.replace("    eat", "    decorate(cake, fruit)\n    eat"), "--learn-edits",
                 "--lesson", lesson["lesson_ids"][0], "--describe-edit", "after bake run decorate with fruit",
                 "--load-session", first, "--save-session", second)
    assert taught["pattern"] == "supported"
    answer = run(SOURCE, "--ask-edit", ASK, "--load-session", second)
    assert answer["after"] == digest(UPDATED)


def test_supplied_comments_move_with_the_added_call_without_changing_the_grammar():
    comments = "    # Keep a second copy.\n    # Review it before release.\n"
    with closing(WorldAdapter(seeds=())) as world:
        lesson = None
        for anchor, action, item, extra, opening, last in EXAMPLES:
            body = f"def do_{item}({item}, {extra}):\n    {opening}\n    {anchor}({item})\n"
            ending = f"    {last}\n"
            a = world.preview_working_edits(
                "example.py", body + comments + f"    {action}({item}, {extra})\n" + ending,
                parent=body + ending, within=True, instruction=f"after {anchor} run {action} with {extra}",
                lesson_id=lesson, unit=UNIT)
            lesson, = a["lesson_ids"]
        other = "    # Different destination.\n"
        response = ask(world, SOURCE.replace("    close", other + "    close"))
        expected = UPDATED.replace("    label", comments + "    label").replace("    close", other + "    close")
        assert response["after"] == digest(expected)
        assert not ask(world, expected)["patch"]
