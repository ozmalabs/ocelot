"""Can the graph infer an edit from the rest of one document?"""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def entry(value):
    return "sample", [("dye", value)]


def mapping(value):
    return "order", [("key", value), ("action", "save"), ("label", value)]


def examples(data="abc", left=entry, right=mapping):
    return [left(x) for x in data], [right(x) for x in data]


def compare(world, old, new):
    node = learn.compare_rows(world, old, new, snapshot="present")
    attrs = world.s.node(node)["attrs"]
    assert attrs["original"] is attrs["working"] is None
    return node, attrs["decision"]


def answer(world, node, reply="use", snapshot="present"):
    response = learn.answer_rows(world, node.value, reply, snapshot=snapshot)
    return world.s.node(response)["attrs"]["decision"]


@pytest.mark.parametrize("before", [False, True])
@pytest.mark.parametrize("index", [0, 1, 3])
@pytest.mark.parametrize("added", [("x",), ("ñ", "y")])
def test_insert_once_at_the_matching_position_across_unrelated_material(world, before, index, added):
    left, right = examples()
    extra = [entry(v) for v in added]
    gap = [("space", []), ("note", [("text", "Hi")])]
    start, stop = (right + gap, []) if before else ([], gap + right)
    node, review = compare(world, start + left + stop, start + left[:index] + extra + left[index:] + stop)
    assert review["status"] == "review"
    assert (review["source"], review["position"], review["count"]) == (len(start), len(start) + index, len(left))
    offer = review["proposal"]
    location = 0 if before else len(left) + len(gap) + len(extra)
    assert (offer["start"], offer["index"]) == (location, location + index)
    assert offer["output"] == [mapping(v)[1] for v in added]
    routes = offer["relation"]["routes"]
    assert routes[0] == routes[2] == [0] and not routes[1]
    assert answer(world, node) == dict(status="prediction", proposal=offer)
    assert answer(world, node) == dict(status="stale")


@pytest.mark.parametrize("bad,reason", [
    ("no_edit", "need_insertion"), ("two_places", "need_insertion"), ("delete", "need_insertion"),
    ("replace", "need_insertion"), ("completed", "need_insertion"), ("blank", "need_insertion"),
    ("mixed", "need_insertion"), ("too_many", "need_insertion"), ("first", "need_examples"),
    ("one", "need_examples"), ("isolated", "need_examples"), ("large", "need_examples"),
    ("old", "duplicate"), ("new", "duplicate"), ("repeat", "duplicate"),
    ("missing", "no_correspondence"), ("order", "no_correspondence"), ("conflict", "no_correspondence"),
    ("other", "no_correspondence"), ("unused", "no_correspondence"), ("constant", "no_correspondence"),
    ("novel", "no_correspondence"), ("split", "no_correspondence"), ("shift", "no_correspondence"),
    ("two", "multiple_destinations"), ("many", "too_many_runs"), ("wide", "too_many_fields"),
])
def test_withhold_an_unexplained_or_ambiguous_change(world, bad, reason):
    data = dict(first="", one="a", old="aba", large=range(65)).get(bad, "abc")
    left, right = examples(data)
    added = [entry("x")]
    if bad == "no_edit":
        added = []
    if bad == "too_many":
        added = [entry(i) for i in range(65)]
    if bad == "new":
        added = [left[0]]
    if bad == "repeat":
        added *= 2
    if bad == "blank":
        added = [("space", [])]
    if bad == "mixed":
        added += [mapping("x")]
    if bad == "isolated":
        left.append(("break", []))
    if bad == "missing":
        right.pop()
    if bad == "order":
        right.reverse()
    if bad == "conflict":
        right[1][1][1] = ("action", "read")
    if bad == "other":
        right = examples("qrs")[1]
    if bad == "unused":
        for i, row in enumerate(left + added):
            row[1].append(("age", i))
    if bad == "constant":
        for row in left:
            row[1].append(("kind", "paint"))
        added[0][1].append(("kind", "metal"))
    if bad == "novel":
        right[-1][1][-1] = ("label", "new")
    if bad == "split":
        right.insert(1, ("space", []))
    if bad == "shift":
        right = right[1:] + [mapping("x")]
    if bad in {"two", "many"}:
        right += ([("space", [])] + right) * (1 if bad == "two" else 64)
    if bad == "wide":
        for row in right:
            row[1].extend([("unit", 1)] * 63)
    old = left + right
    new = left + added + right
    if bad == "delete":
        new = left[:-1] + right
    if bad == "replace":
        new = left[:-1] + added + right
    if bad == "two_places":
        new = added + new
    if bad == "completed":
        new.append(mapping("x"))
    node, decision = compare(world, old, new)
    assert decision["status"] == reason and "proposal" not in decision
    if bad == "two":
        assert decision["starts"] == [4, 8]
    assert answer(world, node) == dict(status="stale")


@pytest.mark.parametrize("alias", ["none", "agree", "conflict"])
def test_move_and_repeat_varying_values_while_preserving_cross_kind_aliases(world, alias):
    def names(i, value, mirror):
        fields = [("serial", i), ("tag", value)]
        if alias != "none":
            fields.append(("copy", mirror))
        return "board", fields

    def price(i, value):
        return "price", [("item", value), ("cost", i), ("currency", "$"), ("item", value)]

    items = [(9, "a"), (7, "b"), (1, "c")]
    left = [names(i, x, x) for i, x in items]
    right = [price(i, x) for i, x in items]
    added = names(4, "x", "y" if alias == "conflict" else "x")
    _, result = compare(world, left + right, left + [added] + right)
    if alias == "conflict":
        assert result == dict(status="no_correspondence")
    else:
        assert result["proposal"]["output"] == [price(4, "x")[1]]


def question(world):
    left, right = examples()
    return compare(world, left + right, left + [entry("x")] + right)


@pytest.mark.parametrize("change", ["snapshot", "decision", "seal", "owner", "previous", "decline", "answered"])
def test_only_a_current_unanswered_review_for_this_agent_can_be_used(world, change):
    node, review = question(world)
    if change == "snapshot":
        assert answer(world, node, snapshot="different") == dict(status="stale")
        assert answer(world, node)["status"] == "prediction"
        return
    if change == "decision":
        review["proposal"]["index"] += 1
        world.s.set_attr(node, "decision", review)
    if change == "seal":
        world.s.set_attr(node, "seal", None)
    if change == "owner":
        world.s.set_attr(node, "owner", world.s.add_node("Agent", {}))
        with pytest.raises(ValueError, match="unknown row"):
            answer(world, node)
        return
    if change == "previous":
        world.s.set_attr(node, "snapshot", "new")
        assert answer(world, node, snapshot="new") == dict(status="stale")
        return
    if change == "decline":
        assert answer(world, node, "keep") == dict(status="declined")
    if change == "answered":
        assert answer(world, node)["status"] == "prediction"
    assert answer(world, node) == dict(status="stale")


def test_a_question_survives_a_restart_with_the_relation_and_without_the_rows(world, tmp_path):
    node, review = question(world)
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as again:
        assert again.s.node(node)["attrs"]["working"] is None
        assert answer(again, node) == dict(status="prediction", proposal=review["proposal"])


def test_invalid_observations_and_foreign_requests_fail_at_ingest(world):
    node, _ = question(world)
    for invalid in (True, -1, 2**32, world.agent.value, None, "test"):
        with pytest.raises(ValueError, match="unknown row"):
            learn.answer_rows(world, invalid, "use", snapshot="present")
    with pytest.raises(ValueError, match="use or keep"):
        answer(world, node, "unseen")
    with pytest.raises(ValueError, match="snapshot"):
        learn.compare_rows(world, [], [], snapshot="")
    for invalid in ([({}, [])], [(None, [])], [("a", 1)], [("b", [("kind", 1.5)])], [entry("x")] * 8193):
        with pytest.raises(ValueError):
            learn.compare_rows(world, invalid, [], snapshot="present")
    assert answer(world, node)["status"] == "prediction"


@pytest.mark.parametrize("rule", ["binding_compare_rows", "binding_answer_rows"])
def test_each_step_needs_its_graph_rule(world, rule):
    learn.ensure_native_seeds(world.s, world.agent, (learn.SEED,))
    if rule == "binding_answer_rows":
        node, _ = question(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="graph did not finish"):
        if rule == "binding_answer_rows":
            answer(world, node)
        else:
            question(world)


NAMES = 'names = [\n    "red",\n    "green",\n    "blue",\n]\n'
COLOURS = ('lookup = {\n    "red": ("colour", "red"),\n    "green": ("colour", "green"),\n'
           '    "blue": ("colour", "blue"),\n}\n')
SEPARATOR = "# Use the lookup table.\n"
PARENT = NAMES + SEPARATOR + COLOURS
WORK = PARENT.replace('"green",', '"gold",\n    "green",')
FILE = "paint.py"
GOLD = '    "gold": ("colour", "gold"),\n'


def colour_lookup(program):
    import ast

    names, lookup = [ast.literal_eval(node.value) for node in ast.parse(program).body]
    return [lookup.get(name) for name in names]


@pytest.mark.parametrize("ending", ["\n", "\r\n"])
@pytest.mark.parametrize("final", [True, False])
def test_only_a_confirmed_edit_completes_the_lookup_after_restart(world, tmp_path, ending, final):
    from evaluation.repository_coding.binding_transfer import apply

    source, target = ((s if final else s.rstrip()).replace("\n", ending) for s in (PARENT, WORK))
    review = world.preview_working_edits(FILE, target, parent=source, follow_rows=True)
    assert review["status"] == "needs_clarification" and review["method"] == "rows"
    assert not review["lesson_ids"] and not review["changed"] and not review["patch"]
    assert review["given"] == [3] and review["before"] == review["after"]
    evidence = review["correspondence"]
    assert (evidence["pairs"], evidence["source"], evidence["target"], evidence["insert"]) == (3, 2, 9, 10)
    assert [x for x in evidence["routes"] if x] == [[1], [1]]
    prompt, = review["questions"]
    assert prompt["options"] == {"keep": "", "use": GOLD.replace("\n", ending)}
    world.save(tmp_path / "rows")
    with closing(WorldAdapter.load(tmp_path / "rows")) as again:
        key = review["request_id"]
        for name, text in (("old.py", target), (FILE, target + ending)):
            with pytest.raises(ValueError, match="same working file"):
                again.answer_working_edit(name, text, key, "use")
        result = again.answer_working_files({FILE: target}, key, "use")
        assert result["status"] == "preview" and result["changed"] == [10]
        edited = apply(dict(working=target, path=FILE), result)
        assert edited == target.replace('    "green":', prompt["options"]["use"] + '    "green":')
        assert colour_lookup(target)[1] is None
        assert colour_lookup(edited) == [("colour", x) for x in ("red", "gold", "green", "blue")]
        with pytest.raises(ValueError, match="open row question"):
            again.answer_working_edit(FILE, target, key, "use")
        for original in (source, edited):
            done = again.preview_working_edits(FILE, edited, parent=original, follow_rows=True)
            assert not done["questions"] and not done["patch"]


def test_a_second_plausible_target_is_reported_without_a_question(world):
    third = COLOURS.replace("lookup", "other").replace("colour", "direction")
    result = world.preview_working_edits(FILE, WORK + third, parent=PARENT + third, follow_rows=True)
    assert result["pattern"] == "multiple_destinations" and result["destinations"] == [9, 14]
    assert not result["questions"] and not result["patch"]


@pytest.mark.parametrize("name,error", [("class", "cannot parse"), ("f.data", "change their fields"),
                                        ("a, b", "change their fields"), ("λ", None)])
def test_an_inserted_value_must_still_be_one_field_of_the_intended_kind(world, name, error):
    dest = "register(red)\nregister(green)\nregister(blue)\n"
    old = PARENT.replace(COLOURS, dest)
    new = WORK.replace(COLOURS, dest).replace("gold", name)

    def review():
        return world.preview_working_edits(FILE, new, parent=old, follow_rows=True)

    if error:
        with pytest.raises(ValueError, match=error):
            review()
    else:
        result = review()
        assert result["questions"][0]["options"]["use"] == "register(λ)\n"
        declined = world.answer_working_edit(FILE, new, result["request_id"], "keep")
        assert declined["pattern"] == "declined" and not declined["patch"]


def test_rows_need_one_original_and_cannot_discard_other_guidance(world):
    for options in (dict(within=True), dict(unit="auto"), dict(lesson_id=1), dict(keep_lines=[1]),
                    dict(instruction="add this"), dict(target_sites=["3"]), dict(teach_sites=["3"]),
                    dict(checker=lambda *args: pytest.fail("should not run"))):
        with pytest.raises(ValueError, match="compare rows"):
            world.preview_working_edits(FILE, WORK, parent=PARENT, follow_rows=True, **options)
    with pytest.raises(ValueError, match="compare rows"):
        world.preview_working_edits(FILE, WORK, follow_rows=True)
    with pytest.raises(ValueError, match="compare rows"):
        world.preview_working_files({FILE: WORK, "two.py": WORK},
                                    parents={FILE: PARENT, "two.py": PARENT}, follow_rows=True)
    assert not world.s.nodes("BindingRows")


def test_cli_reads_one_working_insertion_and_writes_no_code(tmp_path, capsys):
    from hashlib import sha256
    import json

    from evaluation.repository_coding.binding_transfer import apply
    from evaluation.repository_coding.guided_ozma import original
    from scripts import ocelot_code

    repo, review = tmp_path / "repo", tmp_path / "review"
    original(repo, {FILE: PARENT})
    (repo / FILE).write_text(WORK)
    common = ["--root", str(repo), "--file", FILE, "--explain", "--json"]
    args = common + ["--learn-edits", "--follow-rows", "--save-session", str(review)]
    assert ocelot_code.main(args) == 2
    out, explanation = capsys.readouterr()
    question = json.loads(out)
    assert "3 earlier pairs" in explanation and "line 10" in explanation and "--answer-edit" in explanation
    assert not question["patch"] and question["questions"][0]["options"]["use"] == GOLD
    reload = common + ["--load-session", str(review), "--answer-edit", str(question["request_id"])]
    assert ocelot_code.main(reload + ["keep"]) == 0
    assert not json.loads(capsys.readouterr().out)["patch"]
    approved, checked, report = (tmp_path / name for name in ("approved", "checked", "runs.json"))
    assert ocelot_code.main(reload + ["use", "--save-session", str(approved)]) == 0
    proposal = json.loads(capsys.readouterr().out)
    accepted = apply(dict(path=FILE, working=WORK), proposal)
    assert colour_lookup(accepted)[1] == ("colour", "gold")

    def run(program):
        table = colour_lookup(program)
        checks = dict(gold=table[1] == ("colour", "gold"), limit=sum(map(bool, table)) <= 3,
                      legacy=table[:1] + table[2:] == colour_lookup(PARENT))
        return dict(suite_sha256=sha256(b"palette v1").hexdigest(), sources={FILE: sha256(program.encode()).hexdigest()},
                    passed=[k for k, ok in checks.items() if ok], failed=[k for k, ok in checks.items() if not ok])

    report.write_text(json.dumps(dict(parent=run(WORK), candidate=run(accepted))))
    record = ["--root", str(repo), "--json", "--record-checks", str(proposal["request_id"]), "--observations",
              str(report), "--load-session", str(approved), "--save-session", str(checked)]
    assert ocelot_code.main(record) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "regressed" and result["regressed"] == ["limit"] and result["fixed"] == ["gold"]
    assert ocelot_code.main(common + ["--learn-edits", "--follow-rows", "--load-session", str(checked)]) == 2
    out, explanation = capsys.readouterr()
    held = json.loads(out)
    assert "rules out this change" in explanation and "limit" in explanation
    assert held["refutations"][0]["comparison_id"] == result["comparison_id"]
    assert not held["patch"] and not held["questions"]
    assert (repo / FILE).read_text() == WORK


@pytest.mark.parametrize("extra", [[], ["--learn-edits", "--within"], ["--learn-edits", "--unit", "auto"],
                                    ["--learn-edits", "--file", "second.py"]])
def test_cli_follow_rows_refuses_unrelated_modes(extra, capsys):
    from scripts import ocelot_code

    with pytest.raises(SystemExit) as exit_info:
        ocelot_code.main(["--file", FILE, "--follow-rows", *extra])
    assert exit_info.value.code == 2 and "--follow-rows needs" in capsys.readouterr().err


@pytest.mark.parametrize("kind", ["import {}", "from q import {}", "class {}: pass", "def {}(): pass"])
def test_a_name_inside_the_row_is_a_field_and_has_a_role(world, kind):
    from evaluation.repository_coding.binding_transfer import apply

    def program(names):
        return "".join(kind.format(name) + "\n" for name in names) + "\nuse(Red)\nuse(Blue)\n"

    old = program(["Red", "Blue"])
    new = program(["Red", "Green", "Blue"])
    question = world.preview_working_edits(FILE, new, parent=old, follow_rows=True)
    assert question["pattern"] == "review" and question["correspondence"]["pairs"] == 2
    assert not question["patch"]
    answer = world.answer_working_edit(FILE, new, question["request_id"], "use")
    expected = new.replace("use(Blue)", "use(Green)\nuse(Blue)")
    assert apply(dict(path=FILE, working=new), answer) == expected


def test_outer_names_stay_in_the_observation_and_older_readings_are_unchanged():
    from domains import code_practice, row_practice

    text = ("def first():\n    import red\n    import green\n"
            "def second():\n    import red\n    import blue\n")
    complete = code_practice.lines(text, "python")
    assert ("import_statement", "red") in complete[1].context
    rows = row_practice._data(row_practice._read(text, "python", "test"))
    form, fields = rows[1]
    assert form == rows[2][0] and form != rows[4][0]
    assert fields == rows[4][1] and fields[-1][1] == "red"
    assert ("function_definition", "first") in form[2]
    assert ("import_statement", "red") not in form[2]
    assert (2, 3, ("import_statement", "name")) in form[3]


@pytest.mark.parametrize("difference", ["owner", "span", "none"])
def test_the_graph_requires_the_same_record_structure_for_the_inserted_row(world, difference):
    def board(name, owner="shelf", stop=1):
        return (owner, ((0, stop, "label"),)), [("ink", name), ("edge", ".")]

    left, right = examples(left=board)
    new = board("x", owner="bin" if difference == "owner" else "shelf", stop=2 if difference == "span" else 1)
    _, result = compare(world, left + right, left + [new] + right)
    assert result["status"] == ("review" if difference == "none" else "need_examples")


@pytest.mark.parametrize("source,table,index,values,slot,basis", [
    ("ceg", "abcdefg", 1, "z", None, None),       # the source order and target order disagree
    ("ceg", "abcdefg", 3, "z", 7, "both"),
    ("ceg", "zceg", 1, "d", 2, "neighbours"),
    ("ceg", "zcqeg", 1, "d", None, None),         # neither gap is distinguished
    ("ceg", "zcegx", 3, "j", None, None),
    ("ceg", "cegax", 0, "a", None, None),         # already present outside the matched rows
    ("cag", "abcfg", 2, "de", 3, "ascending"),    # only the destination is sorted
    ("cag", "abcfg", 2, "ed", None, None),
    ("cag", "abcfg", 2, "dh", None, None),        # two different gaps
    ("cag", "abcfg", 2, "ff", None, None),
    ("cag", "abccfg", 2, "d", None, None),
    ("cag", "abcf", 2, "d", None, None),
    ("ace", "abceh", 1, "bb", None, None),
    ("ace", "abceh", 1, "d", None, None),
    ("ace", "abceh", 2, "d", 3, "both"),
    ("ace", "abceh", 3, "ij", 5, "ascending"),
    ("ace", "abceh", 1, ["b1"], 2, "ascending"),
    ("ca", "abcd", 1, "m", None, None),           # two examples cannot justify a projection
    ([10, 7, 4], [2, 4, 7, 10, 90], 1, [8, 9], 3, "ascending"),
    (["δ", "ξ", "ά"], ["ά", "γ", "δ", "ξ"], 0, ["α"], 1, "ascending"),
])
def test_key_and_placement_are_separate_claims(world, source, table, index, values, slot, basis):
    left = list(map(entry, source))
    right = list(map(mapping, table))
    additions = list(map(entry, values))
    # Exercise the harder direction too, when the destination comes before the source.
    for earlier in [False, True]:
        begin, end = (right, []) if earlier else ([], right)
        old = begin + left + end
        new = begin + left[:index] + additions + left[index:] + end
        node, decision = compare(world, old, new)
        if slot is None:
            assert decision["status"] in {"duplicate", "no_correspondence"}
            continue
        proposal = decision["proposal"]
        assert proposal["basis"] == basis and proposal["length"] == len(right)
        assert proposal["index"] == slot + (0 if earlier else len(left) + len(additions))
        assert proposal["output"] == [mapping(fields[0][1])[1] for _, fields in additions]
        assert answer(world, node)["proposal"] == proposal


@pytest.mark.parametrize("fault", ["outside_constant", "outside_alias", "key", "dropped", "alias",
                                   "disagree", "same", "later_collision", "tie"])
def test_learn_the_entire_destination_and_report_omitted_columns(world, fault):
    def source(x, extra):
        return "labels", [("note", extra), ("key", x)]

    second = {"key": "bcf", "alias": "eca", "disagree": "eca"}.get(fault, "yzx")
    left = [source(x, y) for x, y in zip("eca", second, strict=True)]
    added = source("d", "d" if fault == "alias" else "w")
    right = list(map(mapping, "abcefgh"))
    if fault == "outside_constant":
        right[1][1][1] = ("action", "store")
    if fault == "outside_alias":
        right[1][1][2] = ("label", "f")
    if fault == "same":
        right = list(map(mapping, "eca"))
    if fault == "later_collision":
        added = source("f", "w")
    if fault == "tie":
        right += [("gap", [])] + list(map(mapping, "abcefghi"))
    node, decision = compare(world, left + right, left + [added] + right)
    if fault == "tie":
        assert decision == dict(status="multiple_destinations", starts=[4, 12])
    elif fault in ("dropped", "alias"):
        proposal = decision["proposal"]
        assert proposal["basis"] == "ascending" and proposal["index"] == 7
        assert list(proposal["omitted"]) == ([0] if fault == "dropped" else [])
        assert answer(world, node)["proposal"]["output"] == [mapping("d")[1]]
    else:
        assert decision == dict(status="no_correspondence")


LIBRARY = ("from .canvas import Ink\n"
           "from .cartons import Box\n"
           "from .letters import Quill\n"
           "\n"
           "items = [\n"
           "    'Box',\n"
           "    'Clay',\n"
           "    'Ink',\n"
           "    'Quill',\n"
           "    'Ruler',\n"
           "]\n")


def test_explain_a_projected_lookup_before_accepting_a_saved_question(tmp_path, capsys):
    import json

    from evaluation.repository_coding.binding_transfer import apply
    from evaluation.repository_coding.guided_ozma import original
    from scripts import ocelot_code

    repo = tmp_path / "repo"
    original(repo, {FILE: LIBRARY})
    working = LIBRARY.replace("from .cartons", "from .cards import Paper\nfrom .cartons")
    (repo / FILE).write_text(working)
    state = tmp_path / "review"
    common = ["--root", str(repo), "--file", FILE, "--json", "--explain"]
    assert ocelot_code.main(common + ["--learn-edits", "--follow-rows", "--save-session", str(state)]) == 2
    text, explanation = capsys.readouterr()
    review = json.loads(text)
    assert not review["patch"] and len(review["questions"]) == 1
    facts = review["correspondence"]
    assert facts["length"] == 5 and facts["pairs"] == 3 and facts["basis"] == "ascending"
    assert facts["omitted"] == [dict(field=4, values=["cards"])]
    assert "ascending order" in explanation and "omit varying field 4" in explanation and "cards" in explanation
    assert ocelot_code.main(common + ["--load-session", str(state), "--answer-edit",
                                      str(review["request_id"]), "use"]) == 0
    after = json.loads(capsys.readouterr().out)
    assert apply(dict(path=FILE, working=working), after) == working.replace("    'Quill',", "    'Paper',\n    'Quill',")
    assert (repo / FILE).read_text() == working


def test_two_sorted_tables_can_compete_with_an_exactly_aligned_one(world):
    shown = "import Air\nimport Clay\nimport Zinc\n"
    linked = "keep(Air)\nkeep(Clay)\nkeep(Zinc)\n"
    smaller = "paint(Air)\npaint(Box)\npaint(Clay)\npaint(Zinc)\n"
    larger = "first(Air)\nfirst(Bar)\nfirst(Clay)\nfirst(Oil)\nfirst(Zinc)\n"
    tables = linked + "\n" + smaller + "\n" + larger
    old = shown + "\n" + tables
    new = old.replace("import Zinc", "import Ink\nimport Zinc")
    decision = world.preview_working_edits(FILE, new, parent=old, follow_rows=True)
    assert decision["pattern"] == "multiple_destinations"
    assert decision["destinations"] == [6, 10, 15] and not decision["patch"] and not decision["questions"]


def row_preview(world):
    review = world.preview_working_edits(FILE, WORK, parent=PARENT, follow_rows=True)
    preview = world.answer_working_edit(FILE, WORK, review["request_id"], "use")
    assert preview["status"] == "preview"
    return review, preview


def readings(edit, outcome="regressed"):
    def report(key, ok, failed):
        return dict(suite_sha256="e" * 64, sources={FILE: edit[key]}, passed=ok, failed=failed)

    parent = report("before", ["old", "size"], ["new"])
    if outcome == "preservation_only":
        parent = report("before", ["old", "size", "new"], [])
    candidate = {"regressed": report("after", ["old", "new"], ["size"]),
                 "incomplete": report("after", ["old", "size"], ["new"])}.get(
                     outcome, report("after", ["new", "size", "old"], []))
    return dict(parent=parent, candidate=candidate)


@pytest.mark.parametrize("outcome", ["regressed", "incomplete", "improved", "preservation_only"])
def test_only_a_contradiction_of_this_exact_edit_withholds_another_review(world, tmp_path, outcome):
    from hashlib import sha256

    waiting = world.preview_working_edits(FILE, WORK, parent=PARENT, follow_rows=True)
    review, edit = row_preview(world)
    observed = readings(edit, outcome)
    with pytest.raises(ValueError, match="no recorded preview"):
        world.record_code_checks(review["request_id"], **observed)
    comparison = world.record_code_checks(edit["request_id"], **observed)
    assert comparison["source"] == "reported_observations" and comparison["status"] == outcome
    assert comparison["patch_sha256"] == sha256(edit["patch"].encode()).hexdigest()
    assert world.record_code_checks(edit["request_id"], **observed) == comparison
    assert len(world.s.nodes("BindingCheck")) == 1
    assert not world.s.nodes("BindingPractice")
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as again:
        assert again.record_code_checks(edit["request_id"], **observed) == comparison
        if outcome == "regressed":
            again.record_code_checks(edit["request_id"], **readings(edit, "improved"))
        current = again.preview_working_edits(FILE, WORK, parent=PARENT, follow_rows=True)
        old_answer = again.answer_working_edit(FILE, WORK, waiting["request_id"], "use")
        if outcome in ("regressed", "incomplete"):
            for reply in (current, old_answer):
                assert reply["pattern"] == "refuted" and reply["status"] == "needs_clarification"
                assert not reply["patch"] and not reply["questions"] and not reply["changed"]
                assert reply["before"] == reply["after"] == edit["before"]
                blocked, = reply["refutations"]
                assert blocked["comparison_id"] == comparison["comparison_id"]
            with pytest.raises(ValueError, match="open row question"):
                again.answer_working_edit(FILE, WORK, current["request_id"], "use")
        else:
            assert current["questions"] and not current["patch"] and old_answer["patch"] == edit["patch"]
        for path, working in (("other.py", WORK), (FILE, WORK.replace("gold", "ochre"))):
            separate = again.preview_working_edits(path, working, parent=PARENT, follow_rows=True)
            assert separate["questions"] and not separate["patch"]


@pytest.mark.parametrize("fault", ["suite", "source", "path", "names", "inverted", "receipt",
                                   "decision", "review", "answer", "rendering", "absent"])
def test_a_report_must_belong_to_the_confirmed_rows(world, fault):
    from substrate_rs import NodeID

    review, edit = row_preview(world)
    checks = readings(edit)
    key = NodeID(edit["request_id"])
    candidate = checks["candidate"]
    if fault == "suite":
        candidate["suite_sha256"] = "a" * 64
    if fault == "source":
        candidate["sources"][FILE] = edit["before"]
    if fault == "path":
        candidate["sources"] = {"other.py": edit["after"]}
    if fault == "names":
        candidate["passed"].pop()
    if fault == "inverted":
        checks = dict(parent=candidate, candidate=checks["parent"])
    if fault == "receipt":
        world.s.set_attr(key, "receipt", ("different",))
    if fault == "absent":
        world.s.set_attr(key, "receipt", None)
    if fault == "decision":
        change = world.s.node(key)["attrs"]["decision"]
        change["proposal"]["index"] += 1
        world.s.set_attr(key, "decision", change)
    if fault == "review":
        world.s.set_attr(NodeID(review["request_id"]), "reviewed", None)
    if fault == "answer":
        world.s.set_attr(key, "answer", "keep")
    if fault == "rendering":
        prior = world.s.node(key)["attrs"]["rendered"]
        prior["patch_sha256"] = "a" * 64
        world.s.set_attr(key, "rendered", prior)
    message = "no recorded preview" if fault == "absent" else "checks must match"
    with pytest.raises(ValueError, match=message):
        world.record_code_checks(edit["request_id"], **checks)
    assert not world.s.nodes("BindingCheck")
    assert world.s.node(key)["attrs"]["reported"] is None


@pytest.mark.parametrize("rule", ["binding_rows_review", "binding_rows_readback",
                                  "binding_rows_assess", "binding_rows_remember"])
def test_row_feedback_needs_a_live_production_at_every_step(world, rule):
    learn.ensure_native_seeds(world.s, world.agent, (learn.SEED,))
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    if rule in ("binding_rows_review", "binding_rows_readback"):
        with pytest.raises(ValueError, match="graph did not confirm"):
            row_preview(world)
    else:
        _, edit = row_preview(world)
        with pytest.raises(ValueError, match="checks must match"):
            world.record_code_checks(edit["request_id"], **readings(edit))
    assert not world.s.nodes("BindingCheck")
