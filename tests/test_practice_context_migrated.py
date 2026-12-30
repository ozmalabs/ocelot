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


def manifest(header, follow, *, addition=("label",), lead=(), ambiguous=False):
    def record(items):
        fields, groups = [], []
        for kind, *payload in items:
            start = len(fields)
            fields.extend(("mark", token) for token in payload)
            groups.append((start, len(fields), kind))
        return fields, [(0, len(fields), "manifest"), *groups]

    left = [*lead, ("stamp", header)]
    right = [("cargo", *follow)]
    before, groups = record(left + right)
    after, added = record([*left, ("stop", *addition), *right])
    if ambiguous:
        added.insert(1, (0, len(after) - len(follow), "combined"))
    return dict(before=before, after=after, groups=groups, result_groups=added)


def preceding(world, *items):
    lesson = learn.practice(world, unit="manifest")
    ids = [learn.observe(world, lesson, **record, site=str(i), isolate=True) for i, record in enumerate(items)]
    return lesson, ids


@pytest.mark.parametrize("reverse", [False, True])
def test_the_previous_whole_item_is_the_common_neighbour(world, tmp_path, reverse):
    examples = [manifest("ready", [4]), manifest("ready", ["bag", 8], lead=[("cargo", 2)])]
    lesson, ids = preceding(world, *examples[::(-1 if reverse else 1)])
    held = manifest("ready", [3, "kit", 2], lead=[("gate", "lobby", "hall")])
    pending = ask(world, lesson, held, approved=False)
    assert not pending["predictions"] and pending["windows"] == [dict(index=0, window=dict(start=2, end=3))]
    assert all(world.s.node(i)["attrs"]["before"] == [("mark", "ready")] for i in ids)
    world.save(tmp_path / "saved")
    with closing(WorldAdapter.load(tmp_path / "saved")) as restored:
        result = ask(restored, lesson, held)
        assert result["predictions"] == [dict(index=0, output=held["after"])]
        assert result["windows"][0]["window"]["groups"] == tuple(held["result_groups"])
        assert not ask(restored, lesson, manifest("pending", [3, "kit", 2]))["predictions"]
        assert not ask(restored, lesson, manifest("ready", [3], lead=[("stamp", "ready")]))["predictions"]
        restored.s.remove_edge(lesson, "binding_example", ids[0])
        assert not ask(restored, lesson, held)["predictions"]


@pytest.mark.parametrize("second", [None, manifest("other", [5]), manifest("ready", [4]),
                                    manifest("ready", [9], addition=("open",)),
                                    manifest("ready", [5], ambiguous=True)])
def test_an_addition_requires_constancy_and_evidence_of_which_side_changes(world, second):
    examples = [manifest("ready", [4])]
    if second:
        examples.append(second)
    lesson, _ = preceding(world, *examples)
    assert not ask(world, lesson, manifest("ready", ["kit", 7]))["predictions"]


def test_keep_the_next_neighbour_when_it_is_the_stable_one(world):
    lesson, _ = preceding(world, manifest("ready", [4]), manifest("moved", [4]))
    new = manifest("pending", [4], lead=[("open", "front")])
    answer = ask(world, lesson, new)
    assert answer["predictions"] == [dict(index=0, output=new["after"])]
    assert answer["windows"][0]["window"]["start"] == 2


@pytest.mark.parametrize("unit, ext, end, comment", [
    ("module/*", "py", "", "# boundary"),
    ("program/*", "js", ";", "// boundary"),
])
@pytest.mark.parametrize("newline, final", [("\n", "\n"), ("\r\n", "\r\n\r\n"), ("\n", "")])
def test_document_boundaries_and_insertions_after_a_fixed_call(world, tmp_path, unit, ext, end, comment,
                                                               newline, final):
    def script(*calls):
        return newline.join([*(call + end for call in calls), comment]) + final

    before = {f"{name}.{ext}": script(name + "()", "start()", tail)
              for name, tail in (("a", "run(3)"), ("b", "stop(42, 3)"))}
    after = {p: text.replace("start()" + end, "start()" + end + newline + "listen()" + end)
             for p, text in before.items()}
    lesson, = world.preview_working_files(after, parents=before, unit=unit, within=True)["lesson_ids"]
    world.save(tmp_path / "learned")
    with closing(WorldAdapter.load(tmp_path / "learned")) as w:
        path = "app." + ext
        target = script("idle()", "show('π')", "start()", "emit(α, [1, 2])")
        review = w.preview_working_edits(path, target, lesson_id=lesson, within=True)
        assert review["windows"] == [dict(line=1, column=1, first=3, last=3)]
        assert not review["patch"]

        def recall(code):
            return w.preview_working_edits(path, code, within=True, lesson_id=lesson, target_sites=["1:1"])

        result = recall(target)
        actual = apply(dict(path=path, working=target), result)
        assert actual == script("idle()", "show('π')", "start()", "listen()", "emit(α, [1, 2])")
        for seen in (actual, script("listen()", "pause()", "start()", "store()"),
                     script("start()", "pause()", "listen()"), script("start()", "pause()", "start()"),
                     script("resume()", "store()")):
            assert not recall(seen)["patch"]


@pytest.mark.parametrize("destination", ["MODE = 0", "from package import MODE", "def MODE(): pass"])
def test_module_bindings_are_observed_separately_from_locals(world, destination):
    originals = {f"{name}.py": f"import sys\nLEVEL = 7\n{name}()\n" for name in ("save", "load")}
    examples = {key: src.replace("LEVEL = 7", "LEVEL = 7\nMODE = sys.platform") for key, src in originals.items()}
    lesson, = world.preview_working_files(examples, parents=originals, unit="module/*", within=True)["lesson_ids"]

    def recall(other):
        text = other + "\nimport sys\nLEVEL = 7\nitems = [3]\n"
        return world.preview_working_edits("site.py", text, lesson_id=lesson, within=True, target_sites=["1"])

    result = recall(destination)
    assert not result["patch"] and result["questions"][0]["bindings"] == ["MODE"]
    local = recall("def run():\n    MODE = 1")
    assert local["changed"] == [1] and "+MODE = sys.platform" in local["patch"]


def test_a_separate_partial_insertion_already_contains_a_taught_child(world):
    demo = {"a.py": "begin()\na()\n", "b.py": "begin()\nb()\n"}
    changed = {path: src.replace("begin()", "begin()\nopen_log()\nrecord()") for path, src in demo.items()}
    lesson, = world.preview_working_files(changed, parents=demo, unit="module/*", within=True)["lesson_ids"]

    def recall(text):
        return world.preview_working_edits("live.py", text, lesson_id=lesson, within=True, target_sites=["1:1"])

    assert recall("begin()\nwork()\n")["patch"]
    for prior in ("record()", "open_log()", "open_log()\n# note\nrecord()"):
        assert not recall("begin()\n# between\n" + prior + "\nwork()\n")["patch"]
    assert recall("def test():\n    record()\nbegin()\nwork()\n")["patch"]


def one_list(world):
    source = 'names = ["begin", "finish"]\n'
    taught = world.preview_working_edits("show.py", source.replace('"finish"', '"close", "finish"'),
                                        parent=source, unit="list/*", within=True)
    return dict(lesson_id=taught["lesson_ids"][0], within=True)


@pytest.mark.parametrize("choice", ["use", "keep"])
def test_ask_about_a_unique_whole_copy_among_varying_candidates(world, tmp_path, choice):
    lesson = one_list(world)
    code = {"misc.py": 'marks = ["unchanged"]\n', "items.py": 'stages = ["x", "y", "finish", "z"]\n'}
    asked = world.preview_working_files(code, **lesson)
    assert not asked["patch"] and not asked["changed"] and "target_sites" not in asked
    question, = asked["questions"]
    assert question["trial"] and question["path"] == "items.py"
    assert question["options"] == dict(use='"close", "finish"', keep='"finish"')
    assert len(world.s.nodes("BindingExample")) == 1
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as w:
        with pytest.raises(ValueError, match="same working"):
            w.answer_working_files({**code, "misc.py": "\n"}, asked["request_id"], choice)
        result = w.answer_working_files(code, asked["request_id"], choice)
        assert result["changed"] == (["items.py:1"] if choice == "use" else [])
        assert len(w.s.nodes("BindingExample")) == (2 if choice == "use" else 1)
        assert "misc.py" not in result["patch"]
        if choice == "use":
            assert '+stages = ["x", "y", "close", "finish", "z"]' in result["patch"]
        else:
            assert not result["patch"]


@pytest.mark.parametrize("other", ["same", "separate", "file", "none", "partial"])
def test_do_not_guess_among_duplicates_or_multiple_loose_matches(world, other):
    lesson = one_list(world)
    code = {"items.py": 'stages = ["x", "finish", "z"]\n'}
    if other == "file":
        code["extra.py"] = 'items = ["finish", "other"]\n'
    elif other == "separate":
        code["items.py"] += 'also = ["finish"]\n'
    elif other == "none":
        code["items.py"] = 'stages = ["lost", "gone"]\n'
    elif other == "partial":
        code["items.py"] = 'stages = ["close", "x", "finish", "z"]\n'
    else:
        code["items.py"] = 'stages = ["finish", "x", "finish", "z"]\n'
    result = world.preview_working_files(code, **lesson)
    assert not result["patch"] and not any(q.get("trial") for q in result["questions"])
    with pytest.raises(ValueError, match="edit choice"):
        world.answer_working_files(code, result["request_id"], "use")
    assert len(world.s.nodes("BindingExample")) == 1


def test_confirmation_can_require_the_effect_of_one_contained_edit(world, tmp_path):
    import shutil
    if not shutil.which("bwrap"):
        pytest.skip("trusted project checks require bubblewrap")
    from evaluation.repository_coding.guided_ozma import cli

    lesson = one_list(world)
    work = tmp_path / "demo"
    work.mkdir()
    source = 'stages = ["x", "finish", "z"]\n'
    (work / "items.py").write_text(source)
    review = world.preview_working_edits("items.py", source, **lesson)
    saved = tmp_path / "question"
    world.save(saved)
    suite = tmp_path / "test_items.py"
    accepted = tmp_path / "accepted"

    def check(expected):
        suite.write_text("import unittest, items\nclass TestItems(unittest.TestCase):\n"
                         f"    def test_action(self): self.assertEqual(items.stages[-3:], {expected!r})\n")
        return cli(work, "--file", "items.py", "--load-session", saved, "--test-edits", suite,
                   "--answer-edit", review["request_id"], "use", "--save-session", accepted)

    assert not check(["open", "finish", "z"])["patch"] and not accepted.exists()
    result = check(["close", "finish", "z"])
    assert accepted.is_file() and result["comparison"]["approved_question"] == review["request_id"]
    assert result["windows"] == review["windows"]
    assert apply(dict(path="items.py", working=source), result) == 'stages = ["x", "close", "finish", "z"]\n'
    assert (work / "items.py").read_text() == source


def last_item(*names, status="ready", add="ticket", tail=")", later=(), extra=()):
    def record(extra_items):
        fields, groups = [], []
        for kind, name in [*(("stop", x) for x in names), *extra, ("stamp", status), *extra_items, *later]:
            groups.append((len(fields), len(fields) + 1, kind))
            fields.extend([("mark", name), ("sign", "|")])
        fields.append(("sign", tail))
        return fields, [(0, len(fields), "manifest"), *groups]

    before, original = record([])
    after, updated = record([("note", add)])
    return dict(before=before, after=after, groups=original, result_groups=updated)


@pytest.mark.parametrize("reverse", [True, False])
def test_one_closing_mark_can_share_a_separator_with_the_new_item(world, tmp_path, reverse):
    examples = [last_item("A"), last_item("B", "C")]
    lesson, ids = preceding(world, *examples[::(-1 if reverse else 1)])
    held = last_item("D", "E", "F")
    pending = ask(world, lesson, held, approved=False)
    assert not pending["predictions"] and pending["windows"] == [dict(index=0, window=dict(start=6, end=7))]
    for i in ids:
        attrs = world.s.node(i)["attrs"]
        assert attrs["before"] == [("mark", "ready")]
        assert list(attrs["frame"]["closing"]) == [("sign", "|"), ("sign", ")")]
    world.save(tmp_path / "saved")
    with closing(WorldAdapter.load(tmp_path / "saved")) as restored:
        result = ask(restored, lesson, held)
        assert result["predictions"] == [dict(index=0, output=held["after"])]
        assert result["windows"][0]["window"]["groups"] == tuple(held["result_groups"])
        for other in (last_item("D", status="absent"), last_item("D", tail=">"),
                      last_item("D", later=[("stop", "last")]),
                      last_item("D", extra=[("stamp", "ready")]), last_item("D", extra=[("note", "ticket")])):
            assert not ask(restored, lesson, other)["predictions"]
        outside = learn.request(restored, lesson, [[("mark", "ready")]])
        assert not restored.s.node(outside)["attrs"]["predictions"]
        learn.withdraw(restored, lesson, ids[0])
        assert not ask(restored, lesson, held)["predictions"]


@pytest.mark.parametrize("second", [None, last_item("A"), last_item("B", status="absent"),
                                    last_item("B", add="receipt"), last_item("B", tail=">"),
                                    last_item("B", later=[("stop", "last")])])
def test_the_whole_closing_slice_and_change_must_agree(world, second):
    examples = [last_item("A")]
    if second:
        examples.append(second)
    lesson, _ = preceding(world, *examples)
    assert not ask(world, lesson, last_item("X", "Y"))["predictions"]


def test_withdrawing_the_only_variation_leaves_two_copies_of_one_input(world):
    lesson, ids = preceding(world, last_item("A"), last_item("A"), last_item("B"))
    held = last_item("C", "D")
    assert ask(world, lesson, held)["predictions"]
    learn.withdraw(world, lesson, ids[-1])
    assert not ask(world, lesson, held)["predictions"]


@pytest.mark.parametrize("unit, ext, template, anchor, addition", [
    ("dictionary/*", "py", "info = {\n    'tag': '@',\n    'zone': 'warm',\n}\n", "'zone': 'warm',", "\n    'cost': 12,"),
    ("object/*", "js", "const x = {\n  name: '@',\n  done: true,\n};\n", "done: true,", "\n  opened: false,"),
    ("list/*", "py", "items = ['@', 'tail',]\n", "'tail',", " 'receipt',"),
])
def test_insert_before_the_closing_separator_only(world, unit, ext, template, anchor, addition):
    parents = {f"{name}.{ext}": template.replace("@", name) for name in ("first", "second")}

    def updated(text):
        return text.replace(anchor, anchor + addition)

    lesson = world.preview_working_files({p: updated(s) for p, s in parents.items()},
                                         parents=parents, unit=unit, within=True)
    path, source = f"last.{ext}", template.replace("@", "sample")
    settings = dict(lesson_ids=lesson["lesson_ids"], within=True)
    first = world.preview_working_files({path: source}, **settings)
    assert not first["patch"] and len(first["windows"]) == 1
    preview = world.preview_working_files({path: source}, target_sites=["1"], **settings)
    result = apply(dict(working=source, path=path), preview)
    assert result == updated(source)
    assert world.preview_working_files({path: result}, **settings)["status"] == "no_change"
    # A different delimiter makes an old anchor insufficient.
    changed = source.replace(anchor, anchor[:-1])
    assert not world.preview_working_files({path: changed}, target_sites=["1"], **settings)["patch"]
