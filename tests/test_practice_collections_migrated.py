"""Complete ordered observations constrain a projection without per-row answers."""
from contextlib import closing
import json
import operator
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import function_practice
from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter


ARGS = ["labels", "ends", "limit"]
SPEC = dict(fields=[["item", "text"], ["end", "integer"]], zipped=True, tuple=True)
EXPR = "tuple(item for item, end in zip(labels, ends) if end <= limit)"
SOURCE = "def select(labels, ends, limit):\n    return " + EXPR + "\n"


def point(names, values, limit):
    return dict(labels=list(names), ends=values, limit=limit)


def case(names, values, limit, kept):
    return dict(inputs=point(names, values, limit), output=list(kept))


OBSERVED = [case("xyz", [1, 5, 8], 4, "x"), case("pqr", [12, -1, 2], 3, "qr")]
TIE = case("aabc", [3, 4, 1, 3], 3, "abc")


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def learn(agent, rows=OBSERVED, **kwargs):
    return agent.learn_function("select", ARGS, rows, collection=SPEC, **kwargs)


def test_derive_a_question_from_the_first_observed_table_and_reuse_the_answer(world, tmp_path):
    first = learn(world)
    assert first["status"] == "ambiguous" and not first["source"] and first["validation"] is None
    assert first["search"]["tested"] == 14 and first["search"]["matches"] == 2
    q = first["question"]
    inputs = q["inputs"]
    assert inputs == dict(OBSERVED[0]["inputs"], limit=inputs["limit"]) and inputs["limit"] in inputs["ends"]
    expected = [tag for tag, end in zip(inputs["labels"], inputs["ends"]) if end <= inputs["limit"]]
    assert q["behaviours"] == 2 and (expected, 1) in q["answers"]
    world.save(tmp_path / "question")
    with closing(WorldAdapter.load(tmp_path / "question")) as agent:
        solution = agent.answer_function(first["request_id"], expected)
        assert solution["status"] == "draft" and solution["source"] == SOURCE
        assert solution["search"]["matches"] == 1 and solution["validation"]["failed"] == []
        stale = agent.answer_function(first["request_id"], [])
        assert stale["status"] == "stale_question" and not stale["source"]
        agent.save(tmp_path / "recheck")
    with closing(WorldAdapter.load(tmp_path / "recheck")) as agent:
        challenge = agent.challenge_function(first["lesson_ids"][0], [TIE, case("aa", [1, 2], 3, "aa")])
        assert challenge["status"] == "confirmed" and challenge["source"] == SOURCE
        assert not challenge["verification"]["failed"] and not challenge["reusable"]
        assert checked_values(agent, challenge["request_id"], [
            ((["x", "y", "x", "w"], [0, 9, 2], 2), ("x", "x")), ((["ü"], [1, -3], 5), ("ü",)),
            (([""], [], 1), ()), (([], [], 0), ()), ((["α", "β", "γ"], [-3, 0, 1], 0), ("α", "β"))])


def test_a_probe_is_not_a_label_and_may_fail_to_separate_the_candidates(world):
    result = learn(world, probes=[point("xy", [1, 7], 5)])
    assert result["status"] == "ambiguous" and not result["source"] and result["question"] is None
    answer = world.answer_function(result["request_id"], ["x"])
    assert answer["status"] == "no_question"
    done = world.challenge_function(result["lesson_ids"][0], [TIE])
    assert done["source"] == SOURCE


@pytest.mark.parametrize("op, symbol", [
    (operator.eq, "=="), (operator.ne, "!="), (operator.le, "<="),
    (operator.gt, ">"), (operator.ge, ">="), (operator.lt, "<"),
])
def test_reference_each_integer_comparison_in_an_ordered_table(world, op, symbol):
    def row(data):
        return dict(inputs=dict(rows=data), output=[name for name, a, b in data if op(a, b)])

    rows = [row([["a", 3, 3], ["b", 1, 2], ["c", 5, 3]]), row([["z", 0, -1], ["d", -7, 0], ["f", 0, 0]])]
    spec = dict(fields=[["who", "text"], ["left", "integer"], ["right", "integer"]])
    result = world.learn_function("qualify", ["rows"], rows, collection=spec)
    assert f"return [who for who, left, right in rows if left {symbol} right]" in result["source"]
    sample = [["a", 7, 4], ["a", 10, 9], ["d", 1, 12], ["q", 2, 2]]
    assert checked_values(world, result["request_id"], [((sample,), row(sample)["output"]), (([],), [])])


def test_one_field_with_and_without_filtering(world):
    examples = [dict(inputs=dict(xs=[4, 2, 1, 2], cap=2), output=[2, 1, 2]),
                dict(inputs=dict(xs=[], cap=8), output=[])]
    config = dict(fields=[["x", "integer"]])
    reply = world.learn_function("keep", ["xs", "cap"], examples, collection=config)
    assert reply["source"].endswith("return [x for x in xs if x <= cap]\n")
    plain = [dict(inputs=dict(items=data), output=data) for data in (["x", "x"], ["z", "a"])]
    all_items = world.learn_function("copy", ["items"], plain, collection=dict(fields=[["word", "text"]]))
    assert all_items["source"].endswith("return [word for word in items]\n")


def test_a_wrong_order_or_multiplicity_cannot_be_explained_by_a_mask(world):
    wrong = [case("xyz", [2, 1, 0], 3, "zyx"), case("ab", [2, 1], 4, "aab")]
    result = learn(world, wrong)
    assert result["status"] == "unresolved" and not result["source"]
    conflict = world.challenge_function(result["lesson_ids"][0], [case("ab", [2, 1], 4, "ab")])
    assert conflict["status"] == "contradictory_examples" and not conflict["source"]


@pytest.mark.parametrize("body", ["[]", "()", EXPR.replace(" <= ", " < "), EXPR.replace("tuple(", "[")[:-1] + "]"])
def test_preview_replaces_only_the_return_and_checks_the_container_type(world, body):
    before = SOURCE.replace(EXPR, body)
    result = learn(world, [*OBSERVED, TIE], path="price.py", working=before)
    assert result["file_status"] == "preview" and result["baseline"]["failed"]
    assert result["source"] == SOURCE and f"+    return {EXPR}" in result["patch"]
    again = world.challenge_function(result["lesson_ids"][0], [case("ab", [8], 8, "a")],
                                     path="price.py", working=SOURCE)
    assert again["file_status"] == "unchanged" and not again["patch"]


def test_moved_source_and_tampered_evidence_do_not_license_a_new_answer(world):
    target = dict(path="prices.py", working=SOURCE.replace(EXPR, "()"))
    first = learn(world, **target)
    assert first["question"] and not first["patch"]
    moved = world.answer_function(first["request_id"], [], **dict(target, working="\n" + target["working"]))
    assert moved["status"] == "stale_question" and not moved["patch"]
    study = NodeID(first["lesson_ids"][0])
    world.s.set_attr(study, "collection", dict(world.s.node(study)["attrs"]["collection"], tuple=False))
    altered = world.answer_function(first["request_id"], [], **target)
    assert altered["status"] == "stale_trial" and not altered["patch"]


@pytest.mark.parametrize("rule", ["function_collect", "function_project", "function_write", "function_release"])
def test_ordinary_scalar_search_cannot_substitute_for_a_missing_graph_rule(world, rule):
    first = learn(world, [*OBSERVED, TIE])
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(function_practice.PracticeError):
        world.challenge_function(first["lesson_ids"][0], [case("qr", [0, 1], 0, "q")])


def test_an_altered_result_during_readback_never_reaches_the_user(world, monkeypatch):
    read = function_practice._readback

    def changed(agent, source, *args, **kwargs):
        return read(agent, source.replace(" <= ", " < "), *args, **kwargs)

    monkeypatch.setattr(function_practice, "_readback", changed)
    result = learn(world, [*OBSERVED, TIE], path="prices.py", working=SOURCE.replace(EXPR, "[]"))
    assert result["status"] == "unverified" and not result["patch"] and not result["source"]


@pytest.mark.parametrize("prefix, expression", [
    ("tuple = list\n", "()"), ("from elsewhere import zip\n", "[]"), ("", "fetch()"),
    ("", "[item for item in labels]"), ("", EXPR.replace("zip(labels, ends)", "zip(ends, labels)")),
    ("", "tuple(item for item, end in zip(labels, ends) if bad(end))"),
    ("", "[item for item, end in zip(labels, ends) if end < 7]"),
    ("", "tuple(item for item, end in zip(labels, ends) if item < limit)"),
])
def test_exclude_unrelated_working_expressions_and_shadowed_builtins(world, prefix, expression):
    with pytest.raises(ValueError):
        learn(world, [*OBSERVED, TIE], path="p.py", working=prefix + SOURCE.replace(EXPR, expression))


@pytest.mark.parametrize("update", [
    {"collection": {}}, {"collection": dict(SPEC, tuple=1)}, {"collection": dict(SPEC, zipped="true")},
    {"collection": dict(SPEC, fields=[["name", "text"]])}, {"parameters": ["labels", "limit", "zip"]},
    {"collection": dict(SPEC, fields=[["x", "real"], ["y", "text"]])},
    {"collection": dict(SPEC, fields=[["limit", "integer"], ["y", "text"]])},
    {"predicate": True}, {"choices": []}, {"probes": [point("ab", [1, False], 4)]},
    {"examples": [case("a", [2**31], 4, "a")]}, {"examples": [case("a", [0], 5, [True])]},
    {"examples": [case("abc", [1], 4, ["x" * 129])]}, {"examples": [case("a", [1] * 33, 4, [])]},
])
def test_validate_the_explicit_collection_interface(world, update):
    args = dict(name="keep", parameters=ARGS, examples=OBSERVED, collection=SPEC)
    with pytest.raises(ValueError):
        world.learn_function(**dict(args, **update))


def test_cli_accepts_a_json_array_answer_and_keeps_working_bytes_intact(tmp_path):
    folder = tmp_path / "shop"
    folder.mkdir()
    path = folder / "cart.py"
    body = SOURCE.replace(EXPR, "()")
    path.write_text(body)
    spec = tmp_path / "examples.json"
    spec.write_text(json.dumps(dict(name="select", parameters=ARGS, examples=OBSERVED,
                                    probes=[TIE["inputs"]], collection=SPEC)))
    command = [sys.executable, "-m", "scripts.ocelot_code", "--file", path.name, "--root", folder,
               "--json", "--explain"]
    trial = subprocess.run([*command, "--learn-function", spec, "--save-session", tmp_path / "memory"],
                           capture_output=True, text=True, timeout=60)
    assert trial.returncode == 2, trial.stderr
    reply = json.loads(trial.stdout)
    assert reply["question"]["inputs"] == TIE["inputs"] and not reply["patch"]
    assert "One candidate returns" in trial.stderr
    run = subprocess.run([*command, "--load-session", tmp_path / "memory",
                          "--answer-function", str(reply["request_id"]), json.dumps(TIE["output"])],
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    assert result["source"] == SOURCE and f"+    return {EXPR}" in result["patch"]
    assert result["validation"]["count"] == 3 and path.read_text() == body


def test_an_empty_first_table_does_not_silence_the_tie_question(world):
    lesson = learn(world, [case("", [], 0, ""), *OBSERVED])
    q = lesson["question"]
    data = q["inputs"]
    assert len(data["labels"]) == len(data["ends"]) == 1 and data["ends"][0] == data["limit"]
    result = world.answer_function(lesson["request_id"], [])
    assert result["source"] == SOURCE.replace(" <= ", " < ")


def test_a_collection_can_ask_for_an_unseen_tie_between_columns_in_the_same_row(world):
    spec = dict(fields=[["item", "text"], ["have", "integer"], ["need", "integer"]])
    examples = [dict(inputs=dict(rows=[["a", 1, 5], ["b", 3, 2]]), output=["b"]),
                dict(inputs=dict(rows=[["a", 5, 2], ["b", 1, 2]]), output=["a"])]
    task = world.learn_function("pick", ["rows"], examples, collection=spec)
    assert task["status"] == "ambiguous" and task["question"]["behaviours"] == 2
    (name, have, need), = task["question"]["inputs"]["rows"]
    assert have == need
    result = world.answer_function(task["request_id"], [name])
    assert result["source"].endswith("[item for item, have, need in rows if have >= need]\n")
    constrained = world.learn_function("again", ["rows"], examples, collection=spec, probes=[])
    assert constrained["question"] is None and not constrained["source"]


def test_equality_of_two_values_leaves_only_one_observable_projection(world):
    spec = dict(fields=[["first", "integer"], ["second", "integer"]])
    rows = [dict(inputs=dict(rows=[[1, 2], [3, 3], [4, -1]]), output=[3]),
            dict(inputs=dict(rows=[[-4, -4], [0, -4]]), output=[-4])]
    task = world.learn_function("pick", ["rows"], rows, collection=spec)
    assert task["search"]["tested"] == 14 and task["search"]["matches"] == 1
    assert "first == second" in task["source"] and not task["question"]


def test_distinguish_same_names_in_two_text_fields_without_making_up_a_decision(world):
    spec = dict(fields=[["author", "text"], ["owner", "text"]])
    rows = [dict(inputs=dict(rows=[[name, name]]), output=[name]) for name in ("Ada", "Jo")]
    task = world.learn_function("send", ["rows"], rows, collection=spec)
    assert task["question"] and not task["source"]
    (left, right), = task["question"]["inputs"]["rows"]
    assert left != right
    done = world.answer_function(task["request_id"], [right])
    assert "return [owner for author, owner in rows]" in done["source"]


MARKER = "select(order.names, counts, maximum)"
MARKED = ("class Page:\n    def show(self, order, counts, maximum):\n"
          "        return self.present(" + MARKER + ")  # keep\n")
FILLED = "tuple(item for item, end in zip(order.names, counts) if end <= maximum)"


def marked(code=MARKED, line=3):
    return dict(path="view.py", working=code, target_site=line)


def test_apply_the_solution_to_a_marked_call_after_restart(world, tmp_path):
    ask = learn(world, probes=[TIE["inputs"]], **marked())
    assert ask["status"] == "ambiguous" and not ask["patch"] and ask["baseline"] is None
    world.save(tmp_path / "lesson")
    with closing(WorldAdapter.load(tmp_path / "lesson")) as agent:
        stale = agent.answer_function(ask["request_id"], TIE["output"], **marked(MARKED + "\n"))
        assert stale["status"] == "stale_question" and not stale["patch"]
        done = agent.answer_function(ask["request_id"], TIE["output"], **marked())
        assert done["source"] == SOURCE and done["file_status"] == "preview" and done["baseline"] is None
        assert "+        return self.present(" + FILLED + ")  # keep\n" in done["patch"]
        assert done["validation"]["count"] == 3 and not done["validation"]["failed"]
        # The same question cannot be answered again at a different site.
        moved = marked("def other(xs, ys, n):\n    return select(xs, ys, n)\n", 2)
        old = agent.answer_function(ask["request_id"], [], **moved)
        assert old["status"] == "stale_question" and not old["patch"]
        again = agent.challenge_function(ask["lesson_ids"][0], [case("rs", [2, 1], 1, "s")], **moved)
        assert again["status"] == "confirmed"
        assert "return tuple(item for item, end in zip(xs, ys) if end <= n)" in again["patch"]


@pytest.mark.parametrize("source", [
    "def f(xs, ys, end):\n    return select(xs, ys, end)",
    "def f(xs, ys, m):\n    return select(xs, xs, m)",
    "def f(xs, ys, m):\n    return select(xs, ys, m.cap)",
    "def f(xs, ys, m):\n    return select(xs(), ys, m)",
    "def f(xs, ys, m):\n    return select(xs, ys[1], m)",
    "def f(xs, ys, m):\n    return select(xs, ys, limit=m)",
    "def f(xs, ys, m):\n    return select(xs, ys)",
    "def f(xs, ys, m):\n    return select(xs, ys, missing)",
    "def f(xs, ys, m):\n    return select(xs, ys, m), select(xs, ys, m)",
    "def f(xs, ys, m):\n    return select(xs, ys, m)\nselect = other",
    "def f(xs, ys, m):\n    return select(xs, ys, m)\nfrom elsewhere import *",
    "def f(xs, ys, m):\n    return select(xs, ys, m)\nzip = other",
    "def f(xs, ys, m):\n    return select(xs, ys, m)\ndef wrap():\n    global tuple\n    tuple = other",
    "def f(xs, ys, m):\n    return select(xs, ys, # why\n                  m)",
    "def f(xs, ys, m, select):\n    return select(xs, ys, m)",
    "def f(xs, ys, m, tuple):\n    return select(xs, ys, m)",
    "def f(xs, ys, m, zip):\n    return select(xs, ys, m)",
    "def f(xs, ys, m):\n    if xs: target = m\n    return select(xs, ys, target)",
    "def f(xs, ys, m):\n    return print(xs, ys, m)",
])
def test_marking_a_call_cannot_introduce_a_capture_or_duplicate_an_effect(world, source):
    line = next(i for i, s in enumerate(source.splitlines(), 1) if "return " in s)
    with pytest.raises(ValueError):
        learn(world, [*OBSERVED, TIE], **marked(source, line))


def test_an_aliased_read_must_match_the_argument_position_at_readback(world, monkeypatch):
    from domains import function_site

    abstract = function_site._abstract
    monkeypatch.setattr(function_site, "_abstract",
                        lambda site, text: abstract(site, text.replace("order.names, counts", "counts, order.names")))
    result = learn(world, [*OBSERVED, TIE], **marked())
    assert result["file_status"] == "render_mismatch" and not result["patch"]


def test_address_by_byte_and_keep_a_second_marker_and_unicode_intact(world):
    src = 'def run(box, values, n):\n    return "ø", select(box.data, values, n), select(box.items, values, n)\n'
    col = src.splitlines()[1].encode().rindex(b"select(") + 1
    result = learn(world, [*OBSERVED, TIE], **marked(src, f"2:{col}"))
    assert '+    return "ø", select(box.data, values, n), tuple(item for item, end in zip(box.items, values)' in result["patch"]


def test_marked_single_input_and_two_limits_use_the_correct_formal_position(world):
    baseline = "def f(values, maximum, floor):\n    return retain(values, floor, maximum)\n"
    points = [dict(inputs=dict(numbers=[1, 2, 3, 4], lo=1, hi=3), output=[1, 2, 3]),
              dict(inputs=dict(numbers=[2, 3, 4, 6], lo=0, hi=4), output=[2, 3, 4])]
    result = world.learn_function("retain", ["numbers", "lo", "hi"], points,
                                  collection=dict(fields=[["x", "integer"]]), **marked(baseline, 2))
    assert "+    return [x for x in values if x <= maximum]" in result["patch"]


ARTISTS = dict(record="track", fields=[["artist", "text"], ["owner", "text"]])


def credits(artist, owner, name):
    return dict(inputs=dict(rows=[dict(owner=owner, artist=artist)]), output=[name])


def test_a_dictionary_question_splits_possible_keys_and_keeps_the_answer(world, tmp_path):
    module = dict(path="credits.py", working="def _send(rows):\r\n    return []  # unchanged\r\n")
    same = [credits(n, n, n) for n in ("Jo", "Ada")]
    result = world.learn_function("_send", ["rows"], same, collection=ARTISTS, **module)
    assert result["search"]["matches"] == 2 and not result["source"] and not result["patch"]
    question = result["question"]
    point, = question["inputs"]["rows"]
    assert set(point) == {"artist", "owner"} and point["artist"] != point["owner"]
    world.save(tmp_path / "first")
    for selected in ("owner", "artist"):
        with closing(WorldAdapter.load(tmp_path / "first")) as other:
            chosen = other.answer_function(result["request_id"], [point[selected]], **module)
            expr = f'[track["{selected}"] for track in rows]'
            assert chosen["source"] == f"def _send(rows):\n    return {expr}\n"
            assert f"+    return {expr}  # unchanged\r\n" in chosen["patch"]
            assert chosen["validation"]["failed"] == [] and chosen["baseline"]["failed"] == [0, 1, 2]
            lesson, = chosen["lesson_ids"]
            values = dict(artist="Axel", owner="Uma")
            confirmation = [credits(**values, name=values[selected])]
            finished = dict(module, working=module["working"].replace("[]", expr))
            again = other.challenge_function(lesson, confirmation, **finished)
            assert again["status"] == "confirmed" and again["file_status"] == "unchanged" and not again["patch"]


def tagged(names, widths, limit, kept, key="label"):
    rows = [{key: tag, "width": w} if i % 2 else {"width": w, key: tag}
            for i, (tag, w) in enumerate(zip(names, widths, strict=True))]
    return dict(inputs=dict(entries=rows, limit=limit), output=list(kept))


@pytest.mark.parametrize("key", ["label", '商品/"A"\\', "class"])
def test_named_filter_checks_a_boundary_and_replays_with_different_argument_names(world, tmp_path, key):
    schema = dict(record="piece", fields=[[key, "text"], ["width", "integer"]], tuple=True)
    observations = [tagged("xyz", [1, 5, 8], 4, "x", key), tagged("pqr", [12, -1, 2], 3, "qr", key)]
    q = world.learn_function("fit", ["entries", "limit"], observations, collection=schema)
    point = q["question"]["inputs"]
    assert q["status"] == "ambiguous" and q["search"]["matches"] == 2
    assert point["limit"] in [row["width"] for row in point["entries"]]
    answer = [row[key] for row in point["entries"] if row["width"] <= point["limit"]]
    draft = world.answer_function(q["request_id"], answer)
    expression = f'tuple(piece[{json.dumps(key, ensure_ascii=False)}] for piece in entries if piece["width"] <= limit)'
    assert draft["source"] == f"def fit(entries, limit):\n    return {expression}\n"
    lesson, = draft["lesson_ids"]
    confirm = [tagged("aabc", [3, 4, 1, 3], 3, "abc", key), tagged("", [], 3, "", key)]
    assert world.challenge_function(lesson, confirm)["status"] == "confirmed"
    world.save(tmp_path / "ready")
    with closing(WorldAdapter.load(tmp_path / "ready")) as student:
        body = "def view(shelf, cap):\n    return fit(shelf.items, cap)\n"
        reply = student.recall_function(lesson, path="page.py", working=body, target_site=2)
        assert reply["status"] == "recalled"
        inline = expression.replace("entries", "shelf.items").replace("limit", "cap")
        assert f"+    return {inline}" in reply["patch"]
        with pytest.raises(ValueError, match="shadowing|unknown operand"):
            student.recall_function(lesson, path="page.py", working=body.replace("cap", "piece"), target_site=2)


def test_named_comparison_uses_the_correct_record_and_preserves_multiplicity(world):
    spec = dict(record="box", fields=[["size", "integer"], ["space", "integer"], ["sku", "text"]])
    entries = [dict(sku="b", size=7, space=4), dict(size=1, sku="a", space=6), dict(space=2, size=2, sku="a")]
    examples = [dict(inputs={"rows": entries}, output=["a", "a"]),
                dict(inputs={"rows": entries[::-1]}, output=["a", "a"])]
    prior = 'def labels(rows):\n    return [box["sku"] for box in rows if box["size"] < box["space"]]\n'
    result = world.learn_function("labels", ["rows"], examples, collection=spec, path="s.py", working=prior)
    assert result["source"] == prior.replace(" < ", " <= ")
    assert result["baseline"]["failed"] == [0, 1] and result["validation"]["failed"] == []


@pytest.mark.parametrize("body", [
    'track["missing"]', 'different["artist"]', "track[key]", "track.artist", 'track.get("artist")',
    'track["artist"][0]', "track[1]", 'track["artist"] for track in rows if track["owner"] == 1',
])
def test_named_collection_refuses_undeclared_or_indirect_access(world, body):
    expression = body if " for " in body else f"{body} for track in rows"
    source = f"def send(rows):\n    return [{expression}]\n"
    with pytest.raises(ValueError):
        world.learn_function("send", ["rows"], [credits("J", "A", "J"), credits("L", "B", "L")],
                             collection=ARTISTS, path="s.py", working=source)


def test_general_reader_still_refuses_subscripts_and_record_readback_checks_the_field(world, monkeypatch):
    text = 'def send(rows):\n    return [track["artist"] for track in rows]\n'
    for config in (False, True, dict(ARTISTS, record="someone"), dict(ARTISTS, fields=[["owner", "text"]])):
        assert "read_error" in function_practice._translate(text, "send", collection=config)
    assert "expanded" in function_practice._translate(text, "send", collection=ARTISTS)
    read = function_practice._readback

    def altered(agent, source, *args, **options):
        return read(agent, source.replace('["artist"]', '["owner"]'), *args, **options)

    monkeypatch.setattr(function_practice, "_readback", altered)
    result = world.learn_function("send", ["rows"], [credits("J", "A", "J"), credits("L", "B", "L")],
                                  collection=ARTISTS, path="s.py", working="def send(rows):\n    return []\n")
    assert result["status"] == "unverified" and not result["patch"] and not result["source"]


@pytest.mark.parametrize("schema", [
    dict(ARTISTS, record="rows"), dict(ARTISTS, record="zip"), dict(ARTISTS, record="for"),
    dict(ARTISTS, record=""), dict(ARTISTS, record=None), dict(ARTISTS, zipped=True),
    dict(ARTISTS, fields=[["artist", "text"]] * 2), dict(ARTISTS, fields=[["a\n", "text"]]),
    dict(ARTISTS, fields=[["s" * 65, "text"]]),
])
def test_dictionary_layout_requires_distinct_names_and_a_valid_binder(world, schema):
    with pytest.raises(ValueError):
        world.learn_function("send", ["rows"], [credits("J", "A", "J")], collection=schema)


@pytest.mark.parametrize("invalid", [
    {}, {"artist": "A"}, {"artist": "A", "owner": 42}, {"artist": "A", "owner": None},
    {"artist": "A", "owner": "J", "unknown": "L"}, ["A", "J"],
])
def test_dictionary_type_contract_includes_all_records_and_all_probes(world, invalid):
    inputs = [credits("J", "A", "J"), credits("L", "B", "L")]
    with pytest.raises(ValueError):
        world.learn_function("send", ["rows"], inputs, collection=ARTISTS, probes=[{"rows": [invalid]}])
    with pytest.raises(ValueError):
        world.learn_function("send", ["rows"], [*inputs, dict(inputs=dict(rows=[invalid]), output=[])],
                             collection=ARTISTS)
    assert not world.s.nodes("FunctionTrial")


@pytest.mark.parametrize("edge", ["dict", "key"])
def test_a_confirmed_record_expression_with_a_missing_operand_cannot_be_recalled(world, edge):
    first = world.learn_function("send", ["rows"], [credits("J", "A", "J"), credits("L", "B", "L")],
                                 collection=ARTISTS)
    lesson, = first["lesson_ids"]
    confirmed = world.challenge_function(lesson, [credits("M", "C", "M")])
    assert confirmed["status"] == "confirmed"
    root = world.s.node(NodeID(confirmed["request_id"]))["attrs"]["read_root"]
    access, = world.s.neighbours(root, "child.value")
    target, = world.s.neighbours(access, "child." + edge)
    assert world.s.remove_edge(access, "child." + edge, target)
    result = world.recall_function(lesson, path="read.py", working="def send(rows):\n    return []\n")
    assert result["status"] == "stale_trial" and not result["patch"] and not result["source"]


def test_a_single_key_is_still_a_record_and_private_function_names_exclude_reserved_binders(world):
    schema = dict(record="seat", fields=[["cost", "integer"]])
    examples = [dict(inputs=dict(room=[dict(cost=n)]), output=[n]) for n in (-7, 0)]
    reply = world.learn_function("_costs", ["room"], examples, collection=schema)
    assert 'return [seat["cost"] for seat in room]' in reply["source"]
    with pytest.raises(ValueError):
        world.learn_function("__arg0", ["room"], examples, collection=schema)
    with pytest.raises(ValueError):
        world.learn_function("costs", ["room"], examples, collection=dict(schema, record="__arg0"))
