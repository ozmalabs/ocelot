"""Distinguish sequences, indices and field lookups from examples of complete results."""
from contextlib import closing
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import function_practice
from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter


SCHEMA = dict(record="book", fields=[["label", "text"], ["isbn", "text"], ["cost", "integer"]])
EXPRESSION = '{book["isbn"]: book for book in books}'
EMPTY = "def catalogue(books):\n    return {}\n"
SOURCE = EMPTY.replace("{}", EXPRESSION)
BOOKS = [dict(label="a", isbn="i", cost=3), dict(cost=4, label="b", isbn="u"), dict(isbn="i", label="j", cost=0)]


def indexed(books):
    return dict(inputs=dict(books=books), output={b["isbn"]: b for b in books})


UNDECIDED = [indexed([dict(label=x, isbn=x, cost=n)]) for x, n in [("a", 3), ("z", 2)]]


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def study(world, examples=None, **options):
    if examples is None:
        examples = [indexed(BOOKS), indexed(BOOKS[::-1])]
    return world.learn_function("catalogue", ["books"], examples, collection=SCHEMA, **options)


def test_identical_inputs_support_three_result_shapes(world):
    records = study(world, path="store.py", working=EMPTY)
    assert records["source"] == SOURCE and records["baseline"]["failed"] == [0, 1]
    assert records["validation"]["failed"] == [] and records["search"]["matches"] == 1
    samples = [BOOKS, BOOKS[::-1]]
    rows = [dict(inputs=dict(books=rows), output=[b["isbn"] for b in rows]) for rows in samples]
    names = world.learn_function("names", ["books"], rows, collection=SCHEMA)
    assert 'return [book["isbn"] for book in books]' in names["source"]
    prices = [dict(inputs=dict(books=rows), output={b["isbn"]: b["cost"] for b in rows}) for rows in samples]
    costs = world.learn_function("prices", ["books"], prices, collection=SCHEMA)
    assert 'return {book["isbn"]: book["cost"] for book in books}' in costs["source"]
    other = [dict(isbn="α", label="ü", cost=8), dict(label="", isbn="", cost=-11), dict(BOOKS[1], isbn="α")]
    for lesson, expected, empty in [(records, {"": other[1], "α": other[2]}, {}),
                                    (costs, {"α": 4, "": -11}, {}), (names, ["α", "", "α"], [])]:
        assert checked_values(world, lesson["request_id"], [((other,), expected), (([],), empty)])


def test_ambiguous_key_needs_a_real_label_then_supports_a_new_caller(world, tmp_path):
    ask = study(world, UNDECIDED)
    assert ask["status"] == "ambiguous" and not ask["source"]
    question = ask["question"]
    point = question["inputs"]["books"]
    answer = indexed(point)["output"]
    assert len(point) == 1 and point[0]["isbn"] != point[0]["label"]
    assert question["behaviours"] == 2 and (answer, 1) in question["answers"]
    lesson, = ask["lesson_ids"]
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as agent:
        with pytest.raises(ValueError, match="dictionary"):
            agent.answer_function(ask["request_id"], [])
        ready = agent.answer_function(ask["request_id"], answer)
        assert ready["source"] == SOURCE and ready["validation"]["count"] == 3
        assert agent.answer_function(ask["request_id"], answer)["status"] == "stale_question"
        confirm = agent.challenge_function(lesson, [indexed(BOOKS), indexed([])])
        assert confirm["status"] == "confirmed" and confirm["verification"]["failed"] == []
        agent.save(tmp_path / "verified")
    with closing(WorldAdapter.load(tmp_path / "verified")) as student:
        body = "def fetch(store):\n    return catalogue(store.rows)\n"
        reply = student.recall_function(lesson, path="read.py", working=body, target_site=2)
        assert reply["status"] == "recalled"
        assert '+    return {book["isbn"]: book for book in store.rows}' in reply["patch"]
        with pytest.raises(ValueError, match="shadowing|unknown operand"):
            student.recall_function(lesson, path="read.py", working=body.replace("store.rows", "book"), target_site=2)


def test_even_a_correct_lookup_is_withheld_after_a_contradiction(world):
    trial = study(world)
    lesson, = trial["lesson_ids"]
    assert world.challenge_function(lesson, [indexed([])])["status"] == "confirmed"
    wrong = dict(indexed(BOOKS), output=indexed(BOOKS[::-1])["output"])
    stop = world.challenge_function(lesson, [wrong], path="store.py", working=EMPTY)
    assert stop["status"] == "contradictory_examples" and not stop["source"] and not stop["patch"]
    assert not world.recall_function(lesson, path="store.py", working=EMPTY)["patch"]


def test_ask_about_a_filter_boundary_before_overwriting_a_repeated_key(world):
    def quote(rows, cap):
        return dict(inputs=dict(books=rows, cap=cap),
                    output={b["isbn"]: b["cost"] for b in rows if b["cost"] <= cap})

    # At cap 2, selecting cost 3 instead of 0 would change the answer.
    earlier = "def costs(books, cap):\n    return {book[\"isbn\"]: book[\"cost\"] for book in books}\n"
    options = dict(path="stock.py", working=earlier)
    ask = world.learn_function("costs", ["books", "cap"], [quote(BOOKS, 2), quote(BOOKS[::-1], 5)],
                               collection=SCHEMA, **options)
    assert ask["status"] == "ambiguous" and not ask["patch"]
    point = ask["question"]["inputs"]
    label = quote(point["books"], point["cap"])["output"]
    done = world.answer_function(ask["request_id"], label, **options)
    expr = '{book["isbn"]: book["cost"] for book in books if book["cost"] <= cap}'
    assert done["search"]["term"] == expr and f"+    return {expr}" in done["patch"]
    assert done["validation"]["failed"] == [] and done["baseline"]["failed"]
    sample = [dict(label="flat", isbn="z", cost=1), *BOOKS[::-1]]
    assert checked_values(world, done["request_id"], [((sample, 1), {"z": 1, "i": 0}), ((BOOKS, -1), {})])


def test_alternative_value_fields_may_also_need_clarification(world):
    cases = [dict(inputs=case["inputs"], output={x: x for x in case["output"]}) for case in UNDECIDED]
    ask = study(world, cases)
    assert ask["search"]["matches"] == 4 and ask["question"]["behaviours"] == 4
    inputs = ask["question"]["inputs"]["books"]
    answer = {b["isbn"]: b["label"] for b in inputs}
    solution = world.answer_function(ask["request_id"], answer)
    assert 'return {book["isbn"]: book["label"] for book in books}' in solution["source"]


def test_even_an_empty_mapping_must_be_distinguished_from_an_empty_sequence(world):
    cases = [indexed([]), indexed(BOOKS)]
    result = study(world, cases, path="store.py", working=EMPTY.replace("{}", "[]"))
    assert result["baseline"]["failed"] == [0, 1] and result["source"] == SOURCE
    trial = world.challenge_function(result["lesson_ids"][0], [indexed(BOOKS[::-1])])
    assert trial["status"] == "confirmed"
    root = world.s.node(NodeID(trial["request_id"]))["attrs"]["read_root"]
    step, = world.s.neighbours(root, "child.body")
    item, = world.s.neighbours(step, "child.b")
    key, _ = world.s.neighbours(item, "child.items")
    assert world.s.remove_edge(item, "child.items", key)
    changed = world.recall_function(result["lesson_ids"][0], path="store.py", working=EMPTY)
    assert changed["status"] == "stale_trial" and not changed["patch"]


@pytest.mark.parametrize("output", [
    {3: "value"}, {"x": []}, {"x": True}, {"x": dict(label="missing")}, {"x": dict(BOOKS[1], cost="4")},
    {"x": dict(BOOKS[1], other=0)}, {"x": 2**31}, {"\n": 1}, {"x" * 129: 3}, {str(i): i for i in range(33)}, [],
])
def test_examples_require_consistent_containers_and_keys_of_the_declared_type(world, output):
    with pytest.raises(ValueError):
        study(world, [indexed([]), dict(indexed(BOOKS), output=output)])
    assert not world.s.nodes("FunctionTrial")


def test_only_records_with_text_keys_support_mapping_results(world):
    for schema in [dict(SCHEMA, tuple=True), dict(fields=[["title", "text"]]),
                   dict(record="b", fields=[["cost", "integer"]])]:
        with pytest.raises(ValueError, match="text field"):
            world.learn_function("organise", ["books"], [indexed([])], collection=schema)
    assert not world.s.nodes("FunctionTrial")


@pytest.mark.parametrize("expr", [
    '{book["label"]: book["unknown"] for book in books}', '{book["cost"]: book for book in books}',
    '{book["isbn"]: books for book in books}', '{book["isbn"]: book.cost for book in books}',
    '{book["isbn"]: book["cost"] + 1 for book in books}', '{key: book for book in books}',
    '{book["isbn"]: book for book in books for key in books}', '{"constant": book for book in books}',
    '{"constant": 1}', '{**books}',
])
def test_unrepresentable_dicts_are_rejected_by_the_site_and_the_opt_in_reader(world, expr):
    with pytest.raises(ValueError):
        study(world, path="store.py", working=EMPTY.replace("{}", expr))
    assert "read_error" in function_practice._translate(EMPTY.replace("{}", expr), "catalogue", collection=SCHEMA)


def test_only_declared_record_expressions_read_back_and_mistakes_block_the_draft(world, monkeypatch):
    for schema in (False, True, dict(SCHEMA, record="record")):
        assert "read_error" in function_practice._translate(SOURCE, "catalogue", collection=schema)
    read = function_practice._readback

    def altered(agent, source, *args, **options):
        return read(agent, source.replace('["isbn"]', '["label"]'), *args, **options)

    monkeypatch.setattr(function_practice, "_readback", altered)
    result = study(world, path="store.py", working=EMPTY)
    assert result["status"] == "unverified" and not result["source"] and not result["patch"]


def test_command_line_accepts_a_json_object_after_reload_and_refuses_duplicate_keys(tmp_path):
    folder = tmp_path / "bookshop"
    folder.mkdir()
    target = folder / "catalogue.py"
    target.write_text(EMPTY)
    data = dict(name="catalogue", parameters=["books"], examples=UNDECIDED, collection=SCHEMA)
    spec = tmp_path / "examples.json"
    spec.write_text(json.dumps(data))
    saved = tmp_path / "saved"

    def cli(*args):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--file", target.name, "--root", folder,
                   "--json", "--explain", *args]
        return subprocess.run(command, capture_output=True, text=True, timeout=60)

    question = cli("--learn-function", spec, "--save-session", saved)
    assert question.returncode == 2 and "One candidate returns" in question.stderr
    reply = json.loads(question.stdout)
    answer = indexed(reply["question"]["inputs"]["books"])["output"]
    args = ["--load-session", saved, "--answer-function", str(reply["request_id"])]
    assert cli(*args, '{"key": {"cost": 2, "cost": 3}}').returncode != 0
    result = cli(*args, json.dumps(answer))
    assert result.returncode == 0, result.stderr
    solution = json.loads(result.stdout)
    assert solution["source"] == SOURCE and f"+    return {EXPRESSION}" in solution["patch"]
    assert solution["validation"]["count"] == 3 and target.read_text() == EMPTY


def test_use_every_observed_field_when_only_the_record_variable_is_declared(world, tmp_path):
    def wrap(b, tags):
        return dict(b, author="B", tags=tags)

    shelf = [wrap(BOOKS[0], ["x", "ü"]), wrap(BOOKS[1], [])]
    different = dict(reversed(list(wrap(BOOKS[2], ["old"]).items())))
    trial = world.learn_function("catalogue", ["books"], [indexed([]), indexed(shelf), indexed([different])],
                                 collection=dict(record="book"), path="store.py", working=EMPTY)
    fields = dict(author="text", cost="integer", label="text", isbn="text", tags="strings")
    assert trial["source"] == SOURCE and trial["collection"]["fields"] == sorted(fields.items())
    assert not world.s.nodes("FunctionRecords")
    lesson, = trial["lesson_ids"]
    world.save(tmp_path / "inferred")
    with closing(WorldAdapter.load(tmp_path / "inferred")) as student:
        for changed in [BOOKS[0], dict(different, author=8), dict(different, tags=["ok", True]),
                        dict(different, cost="0"), dict(different, copy=0)]:
            with pytest.raises(ValueError):
                student.challenge_function(lesson, [indexed([changed])])
        witness = [different, *shelf]
        confirm = student.challenge_function(lesson, [indexed(witness)])
        assert confirm["status"] == "confirmed" and confirm["verification"]["failed"] == []
        assert checked_values(student, confirm["request_id"], [((witness,), indexed(witness)["output"])])
        again = student.recall_function(lesson, path="new.py", working=EMPTY)
        assert again["status"] == "recalled" and again["collection"] == trial["collection"]
        assert f"+    return {EXPRESSION}" in again["patch"]


def test_an_unlabelled_probe_or_an_expected_result_cannot_supply_a_schema(world):
    for label in ({}, {"x": BOOKS[0]}):
        with pytest.raises(ValueError, match="observed record"):
            world.learn_function("catalogue", ["books"], [dict(inputs=dict(books=[]), output=label)],
                                 collection=dict(record="book"), probes=[dict(books=BOOKS)])
    assert not world.s.nodes("FunctionRecords") and not world.s.nodes("FunctionPractice")


@pytest.mark.parametrize("change", [
    dict(label="a", isbn="i"), dict(BOOKS[0], key="x"), dict(BOOKS[0], cost="3"), dict(BOOKS[0], label=["a"]),
])
def test_conflicting_evidence_does_not_silently_drop_a_column(world, change):
    with pytest.raises(ValueError, match="disagree"):
        world.learn_function("catalogue", ["books"], [indexed([BOOKS[0]]), indexed([BOOKS[1], change])],
                             collection=dict(record="book"))
    assert not world.s.nodes("FunctionPractice")
    trial = world.learn_function("catalogue", ["books"], [indexed(BOOKS), indexed(BOOKS[::-1])],
                                 collection=dict(record="book"))
    assert trial["source"] == SOURCE


@pytest.mark.parametrize("entry", [
    None, [], {}, dict(BOOKS[0], cost=True), dict(BOOKS[0], isbn=2.5), dict(BOOKS[0], text=[None]),
    dict(BOOKS[0], x="q", y="w", z="e"), dict(BOOKS[0], items=["ok"] * 33), {"\t": "value"},
    dict(a=1, b=2, c=3, d=4), {"id": {"nested": 4}}, {"books": 0},
])
def test_inferred_fields_respect_input_bounds_before_any_program_search(world, entry):
    rows = [dict(inputs=dict(books=[entry]), output=[])]
    with pytest.raises(ValueError):
        world.learn_function("names", ["books"], rows, collection=dict(record="book"))
    assert not world.s.nodes("FunctionRecords") and not world.s.nodes("FunctionTrial")


def test_distinguishing_question_uses_declared_array_items(world):
    rows = [dict(inputs=dict(books=[dict(tags=x, groups=x)]), output=[x]) for x in [[], ["a", "b"]]]
    ask = world.learn_function("tags", ["books"], rows, collection=dict(record="book"))
    q = ask["question"]
    assert ask["status"] == "ambiguous" and q["behaviours"] == 2
    row, = q["inputs"]["books"]
    assert row["tags"] != row["groups"] and isinstance(row["tags"], list) and isinstance(row["groups"], list)
    result = world.answer_function(ask["request_id"], [row["tags"]])
    assert result["source"] == 'def tags(books):\n    return [book["tags"] for book in books]\n'
    assert not result["validation"]["failed"]


def test_mapping_to_arrays_with_a_comparison_and_a_new_call(world):
    def case(limit):
        data = [dict(rec, tags=[rec["isbn"], rec["label"]]) for rec in BOOKS]
        return dict(inputs=dict(books=data, limit=limit),
                    output={b["label"]: b["tags"] for b in data if b["cost"] < limit})

    trial = world.learn_function("tags", ["books", "limit"], [case(3), case(4)], collection=dict(record="book"))
    expr = '{book["label"]: book["tags"] for book in books if book["cost"] < limit}'
    assert trial["search"]["term"] == expr and trial["validation"]["failed"] == []
    lesson, = trial["lesson_ids"]
    assert world.challenge_function(lesson, [case(8)])["status"] == "confirmed"
    body = "def visit(store, cap):\n    return tags(store.stock, cap)\n"
    recall = world.recall_function(lesson, path="read.py", working=body, target_site=2)
    assert expr.replace("books", "store.stock").replace("limit", "cap") in recall["patch"]
