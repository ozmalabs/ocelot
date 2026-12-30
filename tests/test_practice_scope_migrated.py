"""An instructor can answer using a real occurrence instead of naming a grammar role."""
from contextlib import closing

import pytest

from domains import binding_transfer as learn
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter
from substrate_rs import NodeID

OLD = "a = post(user, e)\nb = post(note, f)\nc = post(m, n)\nother(user, e)\npost(item, flag)\n"
NEW = OLD.replace("post(user, e)", "send(e, user)").replace("post(note, f)", "send(f, note)")
FIRST, SECOND = "assignment.right/argument_list", "call/argument_list"


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def demo(world, *, parent=OLD, working=NEW, **options):
    return world.preview_working_edits("show.py", working, parent=parent, unit="auto", **options)


def question(world, **options):
    pending = demo(world, **options)
    assert pending["pattern"] == "ambiguous_unit" and not pending["patch"] and not pending["lesson_ids"]
    assert pending["questions"] == [dict(line=5, column=1, unit_scope={"yes": SECOND, "no": FIRST})]
    return pending["request_id"]


@pytest.mark.parametrize("choice,unit,lines", [("yes", SECOND, [3, 5]), ("no", FIRST, [3])])
def test_one_address_changes_the_hypothesis_and_later_recall(world, tmp_path, choice, unit, lines):
    request = question(world)
    world.save(tmp_path / "pending")
    expected = NEW.replace("post(m, n)", "send(n, m)")
    if choice == "yes":
        expected = expected.replace("post(item, flag)", "send(flag, item)")
    with closing(WorldAdapter.load(tmp_path / "pending")) as saved:
        reply = demo(saved, scope_answer=(request, choice))
        assert reply["unit"] == unit and reply["changed"] == lines
        assert reply["selection"]["answered"] == choice
        assert apply(dict(path="show.py", working=NEW), reply) == expected
        assert len(saved.s.nodes("BindingPractice")) == 1
        saved.save(tmp_path / "learned")
        with pytest.raises(ValueError, match="scope"):
            demo(saved, scope_answer=(request, "no" if choice == "yes" else "yes"))
    with closing(WorldAdapter.load(tmp_path / "learned")) as recalled:
        fresh = "z = post(x, y)\npost(r, s)\n"
        target = "z = send(y, x)\n" + ("send(s, r)" if choice == "yes" else "post(r, s)") + "\n"
        next_file = recalled.preview_working_edits("use.py", fresh, lesson_id=reply["lesson_ids"][0])
        assert apply(dict(path="use.py", working=fresh), next_file) == target


def test_foreign_mutated_and_unanswered_requests_cannot_teach(world):
    q = question(world)
    with closing(WorldAdapter(seeds=())) as other, pytest.raises(ValueError, match="scope"):
        demo(other, scope_answer=(q, "yes"))
    for args in (dict(working=NEW.replace("send(e, user)", "send(e, owner)")),
                 dict(parent=OLD.replace("post(user, e)", "post(other, e)")),
                 dict(parent=OLD + "# note\n", working=NEW + "# note\n"),
                 dict(keep_lines=[3]), dict(target_sites=["3"])):
        with pytest.raises(ValueError, match="scope"):
            demo(world, **args, scope_answer=(q, "yes"))
    for answer in ((q, "later"), (True, "yes"), (-1, "no"), (q, 0)):
        with pytest.raises(ValueError, match="scope"):
            demo(world, scope_answer=answer)
    assert not world.s.nodes("BindingPractice")
    world.s.set_attr(NodeID(q), "selection", {"status": "ambiguous_unit", "alternatives": []})
    with pytest.raises(ValueError, match="scope"):
        demo(world, scope_answer=(q, "no"))
    assert not world.s.nodes("BindingPractice")


def test_only_the_named_document_and_byte_discriminate(world):
    # A preceding non-ASCII character makes the displayed byte differ from the character column.
    current = {"examples.py": NEW.split("other")[0], "decoy.py": "other(a, b)\n",
               "review.py": "α(); post(it, key)\n"}
    parents = current | {"examples.py": OLD.split("other")[0]}
    pending = world.preview_working_files(current, parents=parents, unit="auto")
    assert pending["questions"] == [dict(path="review.py", line=1, column=7, unit_scope={"yes": SECOND, "no": FIRST})]
    answer = pending["request_id"], "yes"
    with pytest.raises(ValueError, match="scope"):
        world.preview_working_files(dict(reversed(current.items())), parents=parents, unit="auto", scope_answer=answer)
    reply = world.preview_working_files(current, parents=parents, unit="auto", scope_answer=answer)
    assert reply["changed"] == ["examples.py:3", "review.py:1"]
    assert "+α(); send(key, it)" in reply["patch"]


def test_absence_of_a_distinguishing_record_does_not_authorise_a_scope_answer(world):
    result = demo(world, parent=OLD.rsplit("post(", 1)[0], working=NEW.rsplit("post(", 1)[0])
    assert not result["questions"] and result["changed"] == [3]
    assert result["pattern"] == "supported" and result["shared_units"] == [FIRST, SECOND]
    with pytest.raises(ValueError, match="scope"):
        demo(world, parent=OLD.rsplit("post(", 1)[0], working=NEW.rsplit("post(", 1)[0],
             scope_answer=(result["request_id"], "yes"))


@pytest.mark.parametrize("rule", ["binding_ask_scope", "binding_answer_scope"])
def test_the_graph_must_ask_and_use_the_answer(world, rule):
    learn.practice(world)
    q = question(world)
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="scope|graph did not finish"):
        demo(world, scope_answer=(q, "yes"))
    assert len(world.s.nodes("BindingPractice")) == 1


def test_a_match_must_retain_repeated_inputs(world):
    old = "a = post(x, x)\nb = post(y, y)\npost(m, n)\npost(it, it)\n"
    new = old.replace("post(", "forward(", 2)
    pending = demo(world, parent=old, working=new)
    assert pending["questions"] == [dict(line=4, column=1, unit_scope={"yes": SECOND, "no": FIRST})]
    reply = demo(world, parent=old, working=new, scope_answer=(pending["request_id"], "yes"))
    assert reply["changed"] == [4]
    assert reply["questions"] == [dict(line=3, column=1, alternatives=[["m", "n"]])]
    assert "+forward(it, it)" in reply["patch"] and "+forward(m, n)" not in reply["patch"]


def test_non_repeated_inputs_can_still_move_as_a_whole(world):
    old = "a = post(x, y)\nb = post(z, w)\npost(m, n)\npost(it, it)\n"
    new = old.replace("post(", "forward(", 2)
    pending = demo(world, parent=old, working=new)
    assert pending["questions"] == [dict(line=3, column=1, unit_scope={"yes": "call", "no": "assignment.right"})]
    reply = demo(world, parent=old, working=new, scope_answer=(pending["request_id"], "yes"))
    assert reply["changed"] == [3, 4] and not reply["questions"]


@pytest.mark.parametrize("damage", [None, "omitted", "duplicate", "address", "name", "order", "fields", "point"])
def test_two_noncode_catalogues_need_all_the_requested_observations(world, damage):
    def entry(action, x, y):
        return [("label", action), ("value", x), ("value", y)]

    rows = [entry("in", letter, i) for i, letter in enumerate("wxyz")]
    changed = [entry("out", i, letter) for i, letter in enumerate("wx")] + rows[2:]
    spans = [(i, i + 3) for i in range(0, 12, 3)]
    catalog = {"all/*": spans, "local/*": spans[:2]}
    view = learn.compare_ranges(world, sum(rows, []), sum(changed, []), original=catalog, revised=catalog,
                                structures=True, scope_revision="inventory")

    def observe(readings):
        world.s.set_attr(view, "observations", readings)
        world.s.tick()
        attrs = world.s.node(view)["attrs"]
        assert attrs["observations"] is None
        return attrs["selection"]

    pairs = [dict(index=i, before=rows[i], after=changed[i], named=[0, 1, 2]) for i in (0, 1)]
    choices = world.s.node(view)["attrs"]["selection"]["options"]
    readings = []
    for choice in choices:
        kind = choice["unit"]
        readings.append(dict(unit=kind, variants=[dict(unit=kind[:-2], depth=0, pairs=pairs)]))
    inspected = observe(readings)
    assert inspected["status"] == "inspect_scope"
    answers = []
    for option in inspected["scopes"]:
        unit = option["summary"]["unit"]
        sites = [dict(position=p, point={"shelf": p[0]}, fields=rows[p[0]]) for p in option["positions"]]
        answers.append(dict(unit=unit, rows=sites))
    samples, = [s["rows"] for s in answers if s["rows"]]
    assert [p["position"][0] for p in samples] == [2, 3]
    if damage == "omitted":
        samples.pop()
    if damage == "duplicate":
        samples[1] = samples[0]
    if damage == "address":
        samples[1]["position"] = [3, 10]
    if damage == "name":
        answers[0]["unit"] = "other"
    if damage == "order":
        answers.reverse()
    if damage in ("fields", "point"):
        samples[1].pop(damage)
    decision = observe(answers)
    assert decision["status"] == "ambiguous_unit"
    if damage is None:
        assert decision["contrast"]["point"] == {"shelf": 2}
        assert decision["contrast"]["yes"]["unit"] == "all"
        assert decision["contrast"]["no"]["unit"] == "local"
    else:
        assert "contrast" not in decision


def together(world, suffix="other(x, y)\n", **kw):
    return demo(world, parent=OLD.split("other")[0] + suffix,
                working=NEW.split("other")[0] + suffix, **kw)


@pytest.mark.parametrize("suffix", ["other(x, y)\n", "duties = 3\n", ""])
def test_unrelated_occurrences_do_not_disqualify_the_shared_change(world, suffix, tmp_path):
    reply = together(world, suffix)
    assert reply["changed"] == [3] and reply["shared_units"] == [FIRST, SECOND]
    assert not reply["questions"] and "send(n, m)" in reply["patch"]
    assert reply["selection"]["alternatives"] == [FIRST, SECOND]
    lesson, = reply["lesson_ids"]
    world.save(tmp_path / "shared")
    with closing(WorldAdapter.load(tmp_path / "shared")) as saved:
        fresh = "k = post(items[i], x)\npost(i, j)\nwrap(post(a, b))\ne = wrap(post(i, j))\n"
        expected = fresh.replace("post(items[i], x)", "send(x, items[i])")
        result = saved.preview_working_edits("fresh.py", fresh, lesson_id=lesson)
        assert result["shared_units"] == [FIRST, SECOND] and result["changed"] == [1]
        assert apply(dict(path="fresh.py", working=fresh), result) == expected
        assert not saved.preview_working_edits("fresh.py", expected, lesson_id=lesson)["patch"]
        assert not saved.preview_working_edits("fresh.py", fresh, lesson_id=lesson, keep_lines=[1])["patch"]


@pytest.mark.parametrize(("path", "parent", "working", "later", "expected", "outside"), [
    ("flags.mjs", "let a = post(i,j);\nlet b = post(m,n);\nlet c = post(t,r);\nf();\n",
     "let a = send(j,i);\nlet b = send(n,m);\nlet c = post(t,r);\nf();\n",
     "post(i,j);\nconst p = post(lo,hi);\ninside(post(a,b));\n",
     "post(i,j);\nconst p = send(hi,lo);\ninside(post(a,b));\n", "1"),
    ("flags.rs", "fn f(){\nlet a = post(i,j);\nlet b = post(m,n);\nlet c = post(t,r);\nf();\n}\n",
     "fn f(){\nlet a = send(j,i);\nlet b = send(n,m);\nlet c = post(t,r);\nf();\n}\n",
     "fn g(){\npost(i,j);\nlet p = post(lo,hi);\ninside(post(a,b));\n}\n",
     "fn g(){\npost(i,j);\nlet p = send(hi,lo);\ninside(post(a,b));\n}\n", "2"),
])
def test_an_explicit_target_cannot_broaden_either_role(world, tmp_path, path, parent, working, later, expected, outside):
    proposal = world.preview_working_edits(path, working, parent=parent, unit="auto")
    assert "send(r,t)" in proposal["patch"] and len(proposal["shared_units"]) == 2
    assert proposal["unit"] == "call_expression/arguments"
    lesson, = proposal["lesson_ids"]
    world.save(tmp_path / "session")
    with closing(WorldAdapter.load(tmp_path / "session")) as saved:
        untouched = saved.preview_working_edits(path, later, lesson_id=lesson, target_sites=[outside])
        assert not untouched["patch"]
        result = saved.preview_working_edits(path, later, lesson_id=lesson)
        assert apply(dict(path=path, working=later), result) == expected
        assert not saved.preview_working_edits(path, expected, lesson_id=lesson)["patch"]


def test_distinct_files_share_only_the_documented_occurrences(world):
    parents = {"p.py": "x = post(i, j)\n", "q.py": "z = post(m, n)\n",
               "r.py": "other(lo)\nα = post(a, b)\nnext = post(x, y)\n"}
    working = parents | {"p.py": "x = send(j, i)\n", "q.py": "z = send(n, m)\n"}
    reply = world.preview_working_files(working, parents=parents, unit="auto", target_sites=["r.py:2"])
    assert reply["changed"] == ["r.py:2"] and reply["shared_units"] == [FIRST, SECOND]
    assert "+α = send(b, a)" in reply["patch"] and "+next" not in reply["patch"]


@pytest.mark.parametrize("damage", ["missing_rule", "missing_link", "missing_origin", "selection",
                                     "role", "observed", "withdrawn", "membership"])
def test_shared_scope_needs_its_live_evidence(world, damage):
    if damage == "missing_rule":
        learn.practice(world)
        assert world.inner.remove_rule(world.inner.rule_names().index("binding_retain_scope"))
    reply = together(world)
    lesson = NodeID(reply["lesson_ids"][0])
    if damage == "missing_rule":
        assert not reply["patch"]
    else:
        assert reply["changed"] == [3]
    view, = world.s.neighbours(lesson, "uses_ranges")
    example = next(iter(world.s.neighbours(lesson, "binding_example")))
    if damage == "missing_link":
        world.s.remove_edge(lesson, "uses_ranges", view)
    if damage == "missing_origin":
        world.s.remove_edge(world.agent, "compares_ranges", view)
    if damage == "selection":
        selected = world.s.node(view)["attrs"]["selection"]
        world.s.set_attr(view, "selection", dict(selected, shared_units=[FIRST]))
    if damage == "role":
        world.s.set_attr(lesson, "shared_units", [FIRST])
    if damage == "withdrawn":
        learn.withdraw(world, lesson, example)
    if damage == "observed":
        world.s.set_attr(example, "context", [("outermost", FIRST)])
    latest = "z = post(i, j)\n"
    if damage == "membership":
        # A correctly shaped record without a reading for each role cannot pass.
        from domains.code_practice import units

        row, = units(latest, "python", FIRST)
        raw = learn.request(world, lesson, [row.fields], contexts=[row.context])
        assert not world.s.node(raw)["attrs"]["predictions"]
        return
    failed = world.preview_working_edits("new.py", latest, lesson_id=lesson.value)
    assert not failed["patch"] and failed["pattern"] == "stale_pattern"


@pytest.mark.parametrize("fault", [None, "no_projection", "different_projection", "different_depth", "duplicate_name"])
def test_two_independent_catalogues_of_parcels(world, fault):
    def entry(action, x, y):
        return [("label", action), ("value", x), ("value", y)]

    old = [entry("in", letter, i) for i, letter in enumerate("wxy")] + [entry("else", "z", 5)]
    new = [entry("out", i, letter) for i, letter in enumerate("wx")] + old[2:]
    spans = [(i, i + 3) for i in range(0, 12, 3)]
    catalog = {"labelled/*": spans, "local/*": spans[:3]}
    view = learn.compare_ranges(world, sum(old, []), sum(new, []), original=catalog, revised=catalog,
                                structures=True, scope_revision="inventory")

    def observe(items):
        world.s.set_attr(view, "observations", items)
        world.s.tick()
        return world.s.node(view)["attrs"]["selection"]

    pairs = [dict(index=i, before=old[i], after=new[i], named=[0, 1, 2]) for i in (0, 1)]
    views = []
    for item in world.s.node(view)["attrs"]["selection"]["options"]:
        name = item["unit"]
        trial = dict(unit=name[:-2], opened=[], depth=0, pairs=pairs)
        views.append(dict(unit=name, variants=[trial]))
    left, right = [v["variants"][0] for v in views]
    if fault == "no_projection":
        right.pop("opened")
    if fault == "different_projection":
        left.update(opened=["wrap"], depth=1)
        right.update(opened=["other"], depth=1)
    if fault == "different_depth":
        left["depth"] = 1
    if fault == "duplicate_name":
        right["unit"] = left["unit"]
    pending = observe(views)
    if fault in {"different_depth", "duplicate_name"}:
        assert pending["status"] == ("need_unit" if fault == "different_depth" else "ambiguous_unit")
        return
    assert pending["status"] == "inspect_scope"
    answers = []
    for scope in pending["scopes"]:
        readings = [dict(position=p, point={"shelf": p[0]}, fields=old[p[0]]) for p in scope["positions"]]
        answers.append(dict(unit=scope["summary"]["unit"], rows=readings))
    result = observe(answers)
    if fault:
        assert result["status"] == "ambiguous_unit" and "shared_units" not in result
        return
    assert result["shared_units"] == ["labelled", "local"]
    lesson = learn.practice(world, unit=result["unit"])
    world.s.add_edge(lesson, "uses_ranges", view)
    both = [("outermost", role) for role in result["shared_units"]]
    for i in range(2):
        learn.observe(world, lesson, old[i], new[i], context=both, site=f"bin {i}")
    records = [entry("in", "r", 7)] * 4
    request = learn.request(world, lesson, records, contexts=[both[:1], both[1:], both[::-1], []])
    assert world.s.node(request)["attrs"]["predictions"] == [dict(index=2, output=entry("out", 7, "r"))]


def test_a_new_argument_inside_a_condition_after_restart(world, tmp_path):
    import subprocess
    import sys

    parent = "if ready(a): print(a)\nif ready(b): print(b)\n"
    working = "if above(a, 2): print(a)\nif above(b, 2): print(b)\n"
    demo = world.preview_working_edits("branches.py", working, parent=parent, unit="auto")
    assert not demo["patch"] and not demo["questions"]
    assert demo["shared_units"] == ["call/argument_list", "if_statement.condition/argument_list"]
    lesson, = demo["lesson_ids"]
    world.save(tmp_path / "learned")
    current = """\
def ready(x): return x > 0
def above(x, n): return x > n
def check(rows):
    n = 0
    for i in range(len(rows)):
        if ready(rows[i]):
            n += 1
    if ready(rows[0]) and rows[0] < 3:
        n += 10
    if bool(ready(rows[0])):
        n += 100
    same = ready(rows[0])
    return n, same
print(check([1, 2, 3]))
print(check([0, -1, 5]))
"""
    expected = current.replace("if ready(rows[i])", "if above(rows[i], 2)")
    with closing(WorldAdapter.load(tmp_path / "learned")) as saved:
        proposal = saved.preview_working_edits("future.py", current, lesson_id=lesson)
        updated = apply(dict(path="future.py", working=current), proposal)
        assert updated == expected
        assert not saved.preview_working_edits("future.py", updated, lesson_id=lesson)["patch"]

    def outputs(text):
        return subprocess.check_output([sys.executable, "-I", "-c", text], text=True).splitlines()

    assert outputs(current) == ["(113, True)", "(1, False)"]
    assert outputs(updated) == ["(111, True)", "(1, False)"]
