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
    if fault == "one":
        # A single edit now asks for its groups before offering a review.
        # It still cannot support a multi-file comparison on its own.
        assert answer["status"] == "inspect"
        option, = answer["options"]
        assert option["indices"] == [0]
        result = choose(world, key, [dict(unit="book", pairs=[sample(0, "ab", "aBb")])])
        assert result["status"] == "selected" and result["examples"] == 1
        separate = learn.compare_ranges(world, fields(old), fields(new), original=prior,
                                        revised=current, within=True, separate=True)
        assert world.s.node(separate)["attrs"]["selection"]["status"] == "need_unit"
        return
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


SAMPLE = ("def read(text):\n"
          "    \"\"\"Produce a record.\"\"\"\n"
          "    body = text.strip()\n"
          "    return view(body)\n")
BEFORE_LINE = "    body = text.strip()\n"
AFTER_LINE = "    from cleaner import normalise\n\n    body = normalise(text).strip()\n"
DEMO = SAMPLE.replace(BEFORE_LINE, AFTER_LINE)
TARGET = ("def other(text):\n"
          "    if not text:\n"
          "        raise ValueError\n"
          "    body = text.strip()\n"
          "    return body\n")


def test_one_demonstration_finds_a_confirmable_replacement_in_a_different_body(world, tmp_path):
    shown = world.preview_working_edits("first.py", DEMO, parent=SAMPLE, within=True)
    assert shown["unit"] == "function_definition.body/*"
    assert shown["selection"]["examples"] == 1
    assert shown["pattern"] == "need_distinct_examples"
    assert not shown["patch"]
    world.save(tmp_path / "state")
    path = "other.py"
    with closing(WorldAdapter.load(tmp_path / "state")) as restored:
        review = restored.preview_working_edits(path, TARGET, lesson_ids=shown["lesson_ids"], within=True)
        assert not review["patch"]
        question, = review["questions"]
        assert question["trial"] and question["options"]["keep"] == BEFORE_LINE.strip()
        assert question["options"]["use"] == AFTER_LINE.strip()
        approved = restored.answer_working_edit(path, TARGET, review["request_id"], "use")
        assert apply(dict(path=path, working=TARGET), approved) == TARGET.replace(BEFORE_LINE, AFTER_LINE)


@pytest.mark.parametrize("fault", ["alias", "subset", "incomparable", "fewer", "other_children"])
def test_one_example_can_prefer_a_strict_subset_but_cannot_guess_between_unrelated_views(world, fault):
    # Only the middle record changed. The broad reading sees the first too.
    before, after = "ax by cz dq", "ax BY cz dq"
    spans = {"first": [(0, 2), (3, 5), (6, 8)]}
    spans["second"] = {
        "alias": spans["first"],
        "subset": [(3, 5), (6, 8)],
        "incomparable": [(3, 5), (6, 8), (9, 11)],
        "fewer": [(3, 5), (9, 11)],
        "other_children": [(3, 5)],
    }[fault]
    key, answer = offer(world, before, after, spans, spans)
    assert answer["status"] == "inspect" and len(answer["options"]) == 2
    observations = []
    for option in answer["options"]:
        i, = option["indices"]
        unit = option["unit"]
        pair = sample(i, "by", "BY", "different" if fault == "other_children" and unit == "second" else "book")
        observations.append(dict(unit=unit, pairs=[pair]))
    result = choose(world, key, observations)
    if fault in ("incomparable", "fewer", "other_children"):
        assert result == dict(status="ambiguous_unit", alternatives=["first", "second"])
    else:
        assert result["status"] == "selected" and result["examples"] == 1
        assert result["unit"] == ("second" if fault == "subset" else "first")


@pytest.mark.parametrize("prefix,suffix", [("", ""), ("x", ""), ("", "y"), ("x", "y")])
def test_a_single_document_edit_needs_an_untouched_child(world, prefix, suffix):
    before, after = prefix + "ab" + suffix, prefix + "BY" + suffix
    spans = {"document": [(0, len(before))]}
    key, answer = offer(world, before, after, spans, spans)
    assert answer["status"] == "inspect"
    groups = [(0, len(before), "document")]
    if prefix:
        groups.append((0, 1, "heading"))
    groups.append((len(prefix), len(prefix) + 2, "entry"))
    if suffix:
        groups.append((len(before) - 1, len(before), "footnote"))
    pair = dict(index=0, before=fields(before), after=fields(after),
                groups=groups, result_groups=groups, whole_document=True)
    result = choose(world, key, [dict(unit="document", pairs=[pair])])
    assert result["status"] == ("selected" if prefix or suffix else "need_unit")


def test_a_single_replacement_cannot_join_changes_to_two_independent_children(world):
    spans = {"one": [(1, 3)]}
    key, answer = offer(world, "xabz", "xBYz", spans, spans)
    assert answer["status"] == "inspect"
    groups = [(0, 2, "record"), (0, 1, "left"), (1, 2, "right")]
    pair = dict(index=0, before=fields("ab"), after=fields("BY"), groups=groups, result_groups=groups)
    assert choose(world, key, [dict(unit="one", pairs=[pair])])["status"] == "need_unit"


def test_no_single_record_fallback_even_if_the_more_separate_demonstrations_turn_out_unsuitable(world):
    views = {"separate": [(0, 2), (3, 5)], "together": [(0, 5)]}
    key, answer = offer(world, "ab cd", "AB CD", views, views)
    assert [option["unit"] for option in answer["options"]] == ["separate"]
    bad = sample(0, "ab", "AB")
    bad["groups"].pop()
    assert choose(world, key, [dict(unit="separate", pairs=[bad, sample(1, "cd", "CD")])])["status"] == "need_unit"


@pytest.mark.parametrize("problem", ["argument", "other", "duplicate", "another_function", "already_done", "different"])
def test_the_first_question_remains_bound_to_a_unique_and_applicable_replacement(world, problem):
    taught = world.preview_working_edits("a.py", DEMO, parent=SAMPLE, within=True)
    case = {
        "argument": TARGET.replace("other(text)", "other(text, normalise)"),
        "other": "def stop():\n    return False\n",
        "duplicate": TARGET.replace(BEFORE_LINE, BEFORE_LINE * 2),
        "another_function": TARGET + TARGET.replace("other(", "extra("),
        "already_done": TARGET.replace(BEFORE_LINE, AFTER_LINE),
        "different": TARGET.replace("text", "message"),
    }[problem]
    reply = world.preview_working_edits("b.py", case, lesson_ids=taught["lesson_ids"], within=True)
    assert not reply["patch"] and not reply["changed"]
    assert all("use" not in question.get("options", {}) for question in reply["questions"])
    if problem == "argument":
        assert reply["questions"] == [dict(line=2, column=5, exception="reserved", bindings=["normalise"])]
    elif problem in ("other", "already_done"):
        assert not reply["questions"]
    elif problem == "duplicate":
        assert len(reply["questions"][0]["sites"]) == 2
    else:
        assert len(reply["questions"][0]["candidates"]) == (2 if problem == "another_function" else 1)


@pytest.mark.parametrize("rule", ["binding_choose_unit", "binding_choose_projection"])
def test_the_first_question_also_requires_both_decisions_in_the_graph(world, rule):
    learn.practice(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="graph did not finish"):
        world.preview_working_edits("demo.py", DEMO, parent=SAMPLE, within=True)
    assert len(world.s.nodes("BindingPractice")) == 1


def test_cli_explains_the_review_and_uses_the_saved_question(tmp_path, capsys):
    import json

    from evaluation.repository_coding.guided_ozma import original
    from scripts import ocelot_code

    repo, lesson, review = (tmp_path / name for name in ("example", "lesson", "review"))
    original(repo, {"demo.py": SAMPLE, "other.py": TARGET})
    (repo / "demo.py").write_text(DEMO)
    common = ["--root", str(repo), "--explain", "--json"]
    assert ocelot_code.main(common + ["--file", "demo.py", "--learn-edits", "--within",
                                       "--save-session", str(lesson)]) == 2
    stdout, explanation = capsys.readouterr()
    taught = json.loads(stdout)
    assert "at one site" in explanation
    assert "One example" in explanation and "confirmation" in explanation
    args = common + ["--file", "other.py"]
    assert ocelot_code.main(args + ["--load-session", str(lesson), "--recall-edits",
                                    str(taught["lesson_ids"][0]), "--within", "--save-session", str(review)]) == 2
    raw, explanation = capsys.readouterr()
    result = json.loads(raw)
    assert not result["patch"] and "matched lines 4 to 4" in explanation
    assert result["questions"][0]["trial"]
    assert ocelot_code.main(args + ["--load-session", str(review), "--answer-edit",
                                    str(result["request_id"]), "use"]) == 0
    assert "+    body = normalise(text).strip()" in json.loads(capsys.readouterr().out)["patch"]
    assert (repo / "other.py").read_text() == TARGET


@pytest.mark.parametrize("other", [
    ("book", "case", ("case", "east")),
    ("book", "box", ("box", "west")),
    ("book", "case", ("case", "east"), "case", ("case", "west")),
    ("book", "case"),
    (),
])
def test_a_different_owner_cannot_use_an_unchanged_page_as_an_insertion_cue(world, other):
    lesson = learn.practice(world, unit="book")
    owner = ("case", "west")
    original = ("book", "case", owner, "floor", ("floor", "lower"))

    def spans(n):
        return [(0, n, "book"), *((i, i + 1, "page") for i in range(n))]

    learn.observe(world, lesson, fields("abc"), fields("adbc"), groups=spans(3), result_groups=spans(4),
                  context=original, site="example", source="teaching", isolate=True)

    def ask(context):
        req = learn.request(world, lesson, [fields("xbz")], contexts=[context], within=True, groups=[spans(3)])
        reply = world.s.node(req)["attrs"]
        assert not reply["predictions"]
        return reply

    wrong = ask(other)
    assert not wrong["question"] and wrong["uncertain"][0]["source_owner"] == owner
    assert wrong["uncertain"][0]["target_owner"] == (other[2] if len(other) > 2 else None)
    right = ask((*original[:-1], ("floor", "upper")))
    assert right["question"]["trial"] and right["question"]["use"] == fields("xdbz")


def test_a_new_owner_needs_a_location_before_the_exact_insertion_can_be_reviewed(tmp_path, capsys):
    import json

    from evaluation.repository_coding.guided_ozma import original
    from scripts import ocelot_code

    path = "prices.py"
    before = ("def price(order):\n    start()\n    show(order)\n    audit()\n\n"
              "def review(order):\n    check()\n    show(order)\n    return order\n")
    working = before.replace("    show(order)", "    log(order)\n    show(order)", 1)
    repo, taught, asked = (tmp_path / n for n in ("repo", "taught", "asked"))
    original(repo, {path: before})
    (repo / path).write_text(working)
    args = ["--root", str(repo), "--file", path, "--explain", "--json"]
    assert ocelot_code.main(args + ["--within", "--learn-edits", "--save-session", str(taught)]) == 2
    out, explanation = capsys.readouterr()
    first = json.loads(out)
    assert not first["patch"] and "options" not in first["questions"][0]
    assert "function_definition price" in explanation and "function_definition review" in explanation
    assert "--target-site 8:5" in explanation
    lesson, = first["lesson_ids"]
    recall = ["--within", "--recall-edits", str(lesson), "--target-site", "8:5"]
    assert ocelot_code.main(args + ["--load-session", str(taught), "--save-session", str(asked), *recall]) == 2
    second = json.loads(capsys.readouterr().out)
    assert not second["patch"] and second["questions"][0]["trial"]
    approve = ["--load-session", str(asked), "--answer-edit", str(second["request_id"]), "use"]
    assert ocelot_code.main(args + approve) == 0
    edit = json.loads(capsys.readouterr().out)
    assert apply(dict(path=path, working=working), edit) == before.replace(
        "    show(order)", "    log(order)\n    show(order)")
    assert (repo / path).read_text() == working


@pytest.mark.parametrize("owner, text, eligible", [
    ("case", "abz", True),    # both immediate neighbours survive
    ("box", "abz", False),    # another kind of container
    ("case", "xbz", False),   # the left neighbour differs
    ("case", "bz", False),    # or has disappeared
])
def test_an_insertion_gap_needs_intact_evidence_on_both_sides_in_another_owner(world, owner, text, eligible):
    def spans(n):
        return [(0, n, "book"), *((i, i + 1, "page") for i in range(n))]

    lesson = learn.practice(world, unit="book")
    learn.observe(world, lesson, fields("abc"), fields("adbc"), groups=spans(3), result_groups=spans(4),
                  context=("book", "case", "case A"), site="example", source="teaching", isolate=True)
    req = learn.request(world, lesson, [fields(text)], contexts=[("book", owner, owner + " B")],
                        within=True, groups=[spans(len(text))])
    reply = world.s.node(req)["attrs"]
    assert not reply["predictions"]
    if eligible:
        assert reply["question"]["trial"] and reply["question"]["use"] == fields("adbz")
    else:
        assert not reply["question"] and reply["uncertain"][0]["source_owner"] == "case A"


def test_owner_review_distinguishes_same_line_and_same_location_in_another_file(world, tmp_path):
    from scripts.ocelot_code import _scope_hint

    source = 'def pack():\n    return ("oak", "ash")\n'
    change = source.replace('"ash"', '"ash", "elm"')
    inputs = {"a.py": 'def shelf():\n    return [(count, "yew"), ("oak", "ash")]\n',
              "b.py": 'def visit():\n    return (length, "box")\n'}
    taught = world.preview_working_edits("pack.py", change, parent=source, within=True)
    args = dict(lesson_ids=taught["lesson_ids"], within=True)
    possible = world.preview_working_files(inputs, **args)
    question, = possible["questions"]
    assert not possible["patch"] and "options" not in question and question["target_owner"] is None
    places = [dict(path=path, line=2, column=column) for path, column in (("a.py", 13), ("a.py", 29), ("b.py", 12))]
    assert question["covers"] == places
    assert question["owner_sites"] == [
        dict(**site, owner="function_definition " + role, exact=index == 1)
        for index, (site, role) in enumerate(zip(places, ("shelf", "shelf", "visit"), strict=True))]
    lines = _scope_hint(question).splitlines()
    assert "function_definition pack" in lines[0]
    assert "--target-site a.py:2:13" in lines[1] and "different neighbour" in lines[1]
    assert "--target-site a.py:2:29" in lines[2] and "same neighbour" in lines[2]
    assert "--target-site b.py:2:12" in lines[3] and "visit" in lines[3]
    review = world.preview_working_files(inputs, target_sites=["a.py:2:29"], **args)
    assert not review["patch"] and review["questions"][0]["covers"] == places[1:2]
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as again:
        result = again.answer_working_files(inputs, review["request_id"], "use")
    assert result["changed"] == ["a.py:2"] and "b.py" not in result["patch"]
    assert '+    return [(count, "yew"), ("oak", "ash", "elm")]' in result["patch"]


# A test on the parent may justify asking about a literal copy.
# It cannot teach the example or run the replacement by itself.
@pytest.fixture
def checked_owner(world):
    from hashlib import sha256

    before = "def prepare():\n    begin()\n    finish(item)\n"
    source = "def review():\n    check()\n    finish(item)\n"
    taught = world.preview_working_edits(
        "demo.py", before.replace("    finish", "    start(item)\n    finish"),
        parent=before, unit="function_definition.body/*", within=True)
    calls = []

    def observe(path, text):
        calls.append(text)
        passed = ["control"]
        failed = ["started"]
        if "start(item)" in text:
            passed.extend(failed)
            failed = []
        return dict(sources={path: sha256(text.encode()).hexdigest()},
                    suite_sha256="b" * 64, passed=passed, failed=failed)

    return source, dict(lesson_id=taught["lesson_ids"][0], within=True), observe, calls


def test_a_checked_copy_asks_on_the_parent_and_confirms_the_measured_edit_after_restart(world, checked_owner, tmp_path):
    from domains.code_practice import preview_files

    source, lesson, observe, calls = checked_owner
    first = world.preview_working_edits("work.py", source, **lesson)
    assert not first["patch"] and "options" not in first["questions"][0]
    result = world.preview_working_edits("work.py", source, **lesson, checker=observe)
    assert not result["patch"] and result["checks"]["status"] == "needs_confirmation"
    question, = result["questions"]
    assert question["trial"] and question["source_owner"] == "function_definition prepare"
    assert question["target_owner"] == "function_definition review" and question["check_suite"] == "b" * 64
    assert calls == [source] and not result["checks"]["tested"]
    world.save(tmp_path / "agent")
    with closing(WorldAdapter.load(tmp_path / "agent")) as other:
        edit = preview_files(other, {"work.py": source}, checker=observe, answer=(result["request_id"], "use"))
    expected = source.replace("    finish", "    start(item)\n    finish")
    assert calls == [source, source, expected]
    assert edit["comparison"]["approved_question"] == result["request_id"]
    assert apply(dict(path="work.py", working=source), edit) == expected


@pytest.mark.parametrize("change", ["no_test", "suite", "failures", "owner", "detached", "content", "lesson", "question"])
def test_a_changed_requirement_cannot_authorise_a_copy_between_owners(world, checked_owner, change):
    from domains.code_practice import preview_files
    from substrate_rs import NodeID

    source, lesson, observe, calls = checked_owner
    result = world.preview_working_edits("work.py", source, **lesson, checker=observe)
    key = NodeID(lesson["lesson_id"])
    request = NodeID(result["request_id"])
    test, = world.s.neighbours(request, "checks_effect")
    if change == "owner":
        world.s.set_attr(test, "owner", key)
    if change == "detached":
        world.s.remove_edge(request, "checks_effect", test)
    if change == "question":
        prompt = world.s.node(request)["attrs"]["question"]
        world.s.set_attr(request, "question", dict(prompt, check=None))
    if change == "lesson":
        example, = world.s.neighbours(key, "binding_example")
        learn.withdraw(world, key, example)

    def new(path, text):
        report = observe(path, text)
        if change == "suite":
            report.update(suite_sha256="c" * 64)
        if change == "failures":
            report.update(failed=["control"], passed=["started"])
        return report

    original = world.s.neighbours(key, "binding_example")
    version = source + "\n" if change == "content" else source
    with pytest.raises(ValueError):
        preview_files(world, {"work.py": version}, answer=(request.value, "use"),
                      checker=None if change == "no_test" else new)
    assert world.s.neighbours(key, "binding_example") == original
    assert all(text == source for text in calls)


@pytest.mark.parametrize("change", ["satisfied", "duplicate", "unfamiliar", "different_scope"])
def test_a_failing_parent_cannot_justify_guessing_a_location(world, checked_owner, change):
    source, lesson, observe, calls = checked_owner
    if change == "duplicate":
        source += source.replace("review", "submit")
    if change == "unfamiliar":
        source = source.replace("item", "box")
    if change == "different_scope":
        source = "class Review:\n    check()\n    finish(item)\n"

    def check(path, text):
        report = observe(path, text)
        if change == "satisfied":
            report.update(failed=[], passed=["control", "started"])
        return report

    result = world.preview_working_edits("work.py", source, **lesson, checker=check)
    assert not result["patch"] and not any(q.get("trial") for q in result["questions"])
    assert calls == [source]


def test_a_declined_copy_does_not_need_to_execute_the_suggested_version(world, checked_owner):
    from substrate_rs import NodeID

    source, lesson, observe, calls = checked_owner
    result = world.preview_working_edits("work.py", source, **lesson, checker=observe)
    declined = world.answer_working_edit("work.py", source, result["request_id"], "keep")
    assert not declined["patch"] and calls == [source]
    key = NodeID(lesson["lesson_id"])
    assert len(world.s.neighbours(key, "binding_keep")) == len(world.s.neighbours(key, "binding_example")) == 1


def test_the_cli_requires_the_same_check_and_discards_a_failed_confirmation(world, checked_owner, tmp_path, capsys):
    import json
    import shutil
    from scripts import ocelot_code

    if not shutil.which("bwrap"):
        pytest.skip("trusted project checks require bubblewrap")
    source, lesson, *_ = checked_owner
    repo, base, question, applied, suite = (tmp_path / n for n in ("work", "base", "question", "applied", "test_work.py"))
    repo.mkdir()
    (repo / "work.py").write_text(source)
    world.save(base)
    args = ["--root", str(repo), "--file", "work.py", "--json", "--explain"]
    query = ["--load-session", str(base), "--recall-edits", str(lesson["lesson_id"]), "--within"]
    check = ["--test-edits", str(suite)]
    # One check gets fixed but the control forbids editing this function.
    tests = ("import inspect, unittest, work\nclass Checks(unittest.TestCase):\n"
             "    def test_change(self): self.assertIn('start(item)', inspect.getsource(work.review))\n"
             "    def test_control(self): self.assertNotIn('start(item)', inspect.getsource(work.review))\n")
    suite.write_text(tests)
    assert ocelot_code.main(args + query + check + ["--save-session", str(question)]) == 2
    out, why = capsys.readouterr()
    assert "function_definition prepare" in why and "function_definition review" in why and "--test-edits" in why
    answer = args + ["--load-session", str(question), "--save-session", str(applied),
                     "--answer-edit", str(json.loads(out)["request_id"]), "use"]
    with pytest.raises(SystemExit):
        ocelot_code.main(answer)
    assert not applied.exists() and "--test-edits" in capsys.readouterr().err
    assert ocelot_code.main(answer + check) == 2
    result = json.loads(capsys.readouterr().out)
    assert not result["session_saved"] and not result["patch"] and not applied.exists()
    suite.write_text(tests.split("    def test_control")[0])
    with pytest.raises(SystemExit):
        ocelot_code.main(answer + check)
    assert not applied.exists() and (repo / "work.py").read_text() == source
