"""Follow a demonstrated connection between a parameter and a keyword use."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains.practice_keywords import declarations
from evaluation.repository_coding.transfer import keyword_history as history
from substrate.world_adapter import WorldAdapter


FILE = "target.py"


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "saved"
    history.teach(path)
    with closing(WorldAdapter.load(path)) as w:
        yield w


def ask(w, before, expected="", *, name="choose", option="receipt", alter=None, eligible=2, budget=10):
    calls = []
    accepted = expected if isinstance(expected, set) else {expected}
    item, = [record for record in declarations(before) if record["name"] == name]
    del item["decorated"]
    required = [key for key in item["formal"][item["positional"]:] if key not in item["named_defaults"]]
    call = dict(item, qualified=name, keywords=required + [option], supplied=item["positional"], error="TypeError")

    def check(path, text):
        assert path == FILE
        calls.append(text)
        if alter:
            alter(len(calls))
        return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="4" * 64,
                    failed=[] if text in accepted else ["add"],
                    passed=["old", "add"] if text in accepted else ["old"])

    def trace(path, text):
        assert text == before
        return check(path, text), [dict(check="add", path=path, lines=[], call=call)]

    answer = w.compare_working_lessons(FILE, before, checker=check, coverage=trace,
                                       trial_budget=budget, rejected_keyword=True)
    assert answer["lesson_comparison"]["runs"] == len(calls)
    assert answer["lesson_comparison"]["eligible"] == eligible
    return answer, calls


@pytest.mark.parametrize("shape,instruction", [
    ("=None", "send receipt"), (": str | None = None", "relay receipt"),
])
def test_recognize_typed_and_plain_variations_of_the_demonstrated_function(model, shape, instruction):
    before = f"def choose(item, *, buyer{shape}):\n    return deliver(item, buyer=buyer)\n"
    target = before.replace(f"buyer{shape}", f"buyer{shape}, receipt{shape}").replace(
        "buyer=buyer", "buyer=buyer, receipt=receipt")
    result, calls = ask(model, before, target)
    assert result["instruction"] == instruction and result["patch"]
    assert calls.count(target) == 2 and len(calls) == 6


HEADER = """def choose(store, ticket, *, region,
           note: str | None = None):
"""
BODY = '''    """Keep the existing loader and its comments."""
    item = store.lookup(ticket)
    # The secondary setting belongs to a later argument.
    return store.send(
        item, region=region,
        note=note,
        priority=2)
'''
LONG = HEADER + BODY
WANTED = LONG.replace("note: str | None = None)", "note: str | None = None,\n           receipt: str | None = None)"
                      ).replace("note=note,", "note=note,\n        receipt=receipt,")


def test_copy_the_measured_option_after_a_restart_without_replacing_the_body(model):
    extra = LONG.replace("choose", "other")
    before = extra + LONG
    actual, calls = ask(model, before, extra + WANTED)
    assert actual["instruction"] == "relay receipt" and actual["patch"]
    assert actual["lesson_comparison"]["rejected_keyword"]["line"] == 10
    assert set(calls) == {before, extra + WANTED} and calls.count(extra + WANTED) == 2
    assert actual["changed"] == [10]
    assert actual["completion"]["location"]["forwarding"] == {"after": "note", "receiver": "send"}


def test_keep_a_separator_from_the_list_not_from_an_expression_in_it(model):
    before = """def choose(job, *, label=None):
    return report(source(job,
                         other), label=label, save=True)
"""
    answer = before.replace("label=None", "label=None, receipt=None").replace("label=label", "label=label, receipt=receipt")
    actual, calls = ask(model, before, answer)
    assert actual["patch"] and calls.count(answer) == 2


def test_use_the_last_sibling_indentation_even_when_the_previous_parameter_fits_one_line(model):
    before = LONG.replace("*, region,\n           note:", "*,\n           region, note:")
    after = WANTED.replace("*, region,\n           note:", "*,\n           region, note:")
    actual, calls = ask(model, before, after)
    assert actual["instruction"] == "relay receipt"
    assert set(calls) == {before, after} and calls.count(after) == 2


@pytest.mark.parametrize("source", [
    LONG.replace("note=note,", "label=note,"),
    LONG.replace("note=note,", "note=region,"),
    LONG.replace("note=note,", "note=note.value,"),
    LONG.replace("item = store.lookup(ticket)", "item = store.lookup(ticket, note=note)"),
    LONG.replace("item = store.lookup(ticket)", "receipt = store.lookup(ticket)"),
    LONG.replace("item = store.lookup(ticket)", "item = store.lookup(receipt)"),
    LONG.replace("note: str", "note: int"),
    LONG.replace("None = None", "None = local()"),
    LONG.replace("    item =", "    def other():\n        return 2\n    item ="),
    LONG.replace("    item =", "    other = lambda x: x\n    item ="),
    LONG.replace("*, ", ""),
    LONG.replace("None = None)", "None = None, other=True)"),
])
def test_do_not_invent_a_target_or_copy_an_unsupported_declaration(model, source):
    reply, calls = ask(model, source)
    assert calls == [source, source] and not reply["patch"]


def test_normalized_spelling_cannot_capture_the_new_name(model):
    source = LONG.replace("item = store.lookup(ticket)", "item = store.lookup(ｒeceipt)")
    # Compiler spellings arrive with the original placement checks.
    reply, calls = ask(model, source)
    assert calls == [source] * 4 and not reply["patch"]


@pytest.mark.parametrize("value, passing", [
    ("None", "str({key})"), ("make()", "{key}"), ("[]", "{key}"), ("1 + 2", "{key}"),
])
def test_do_not_generalize_a_different_use_or_repeat_an_expression(value, passing):
    with closing(WorldAdapter(seeds=())) as w:
        lesson = None
        for title, obj, field, key, receiver in [("read", "path", "format", "encoding", "open"),
                                                  ("emit", "text", "color", "length", "write")]:
            old = f"def {title}({obj}, *, {field}={value}):\n    return {receiver}({obj}, {field}={field})\n"
            new = old.replace(f"={value}", f"={value}, {key}={value}").replace(
                f"{field}={field}", f"{field}={field}, {key}=" + passing.format(key=key))
            demo = w.preview_working_edits("lesson.py", new, parent=old, instruction=f"convert {key}",
                                           unit="function_definition/*", within=True, lesson_id=lesson)
            lesson, = demo["lesson_ids"]
        assert demo["pattern"] == "supported"
        source = f"def choose(job, *, badge={value}):\n    before()\n    return transmit(job, badge=badge)\n"
        result = history.probe(w, FILE, source, "choose", "receipt")
        assert not result["attempts"] and result["runs"] == 2


def test_a_changed_requested_keyword_cannot_reuse_the_earlier_pass(model):
    def disturb(i):
        if i == 5:
            survey, = model.s.nodes("BindingComparison")
            observed = model.s.node(survey)["attrs"]["scope"]
            model.s.set_attr(survey, "scope", dict(observed, argument=dict(observed["argument"], keyword="other")))

    reply, _ = ask(model, LONG, WANTED, alter=disturb)
    assert not reply["patch"] and reply["pattern"] in ("stale", "inconsistent")


@pytest.mark.skipif(sys.version_info < (3, 13), reason="requires CALL_KW")
@pytest.mark.parametrize("reverse", [False, True])
def test_rejections_can_connect_an_exact_window_to_a_larger_function(tmp_path, reverse):
    state = tmp_path / "state"
    history.teach(state)
    root = tmp_path / "example"
    root.mkdir()
    leaf = "def package(file, *, tag=None):\n    return describe(file, tag=tag)\n"
    entry = "def post(name, *, tag=None):\n    text = name.strip()\n    return package(text, tag=tag)\n"
    decoy = entry.replace("post(", "other(")
    functions = [leaf, entry] if not reverse else [entry, leaf]
    source = decoy + "".join(functions) + "def describe(path, *, tag, receipt=None):\n    return path, tag, receipt\n"
    (root / FILE).write_text(source)
    suite = tmp_path / "test_posting.py"
    suite.write_text("""import unittest
from target import package, post, other


class Send(unittest.TestCase):
    def test_old(self):
        self.assertEqual(other(" old ", tag=3), ("old", 3, None))
        self.assertEqual(post(" plain "), ("plain", None, None))

    def test_immediate(self):
        self.assertEqual(package("a", tag=1, receipt="r"), ("a", 1, "r"))

    def test_through(self):
        self.assertEqual(post(" b ", tag=2, receipt="s"), ("b", 2, "s"))
""")
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE,
               "--compare-lessons", "--test-edits", suite, "--load-session", state, "--joint-keyword",
               "--trial-budget", "10", "--json", "--explain"]
    result = subprocess.run(command, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    reply = json.loads(result.stdout)
    assert (root / FILE).read_text() == source
    assert reply["instruction"] == "send receipt" and reply["lesson_comparison"]["runs"] == 10
    assert "Pass receipt to package after tag." in result.stderr
    assert "in package." in result.stderr and "in post." in result.stderr
    assert "in other." not in result.stderr
    assert reply["changed"] == ([4, 7] if reverse else [4, 6]) and reply["patch"]


REQUIRED = """def deliver(client, item):
    setup(client)
    return post(item)
"""
LESSONS = (
    ("carry", "{old}", "{old}", "{name}=17", "{name}"),
    ("post", "{old}", "{old}", "*, {name}=0", "count={name}"),
    ("apply", "{old}", "{old}", "*, {name}=False", "{name}={name}"),
)
CARRY = REQUIRED.replace("client, item", "client, item, receipt=17").replace("post(item)", "post(item, receipt)")
LABEL = REQUIRED.replace("client, item", "client, item, *, receipt=0").replace("post(item)", "post(item, count=receipt)")
DIRECT = REQUIRED.replace("client, item", "client, item, *, receipt=False").replace(
    "post(item)", "post(item, receipt=receipt)")


@pytest.mark.parametrize("i, expected", [(0, CARRY), (1, LABEL), (2, DIRECT)])
def test_the_same_instruction_on_the_same_source_changes_with_the_examples(tmp_path, i, expected):
    state = tmp_path / "learned"
    lesson = ("deliver", *LESSONS[i][1:])
    history.teach(state, lessons=[lesson])
    with closing(WorldAdapter.load(state)) as w:
        result, calls = ask(w, REQUIRED, expected, name="deliver", eligible=1)
    assert set(calls) == {REQUIRED, expected} and calls.count(expected) == 2
    assert result["patch"] and result["instruction"] == "deliver receipt"


@pytest.mark.parametrize("good, decision", [({CARRY, LABEL}, "ambiguous"), ({LABEL}, "selected")])
def test_a_mixed_catalog_must_check_all_uses_before_choosing(tmp_path, good, decision):
    state = tmp_path / "learned"
    history.teach(state, lessons=LESSONS)
    with closing(WorldAdapter.load(state)) as w:
        denied, calls = ask(w, REQUIRED, good, name="deliver", eligible=3, budget=13)
        assert denied["pattern"] == "over_budget" and calls == [REQUIRED, REQUIRED]
        reply, calls = ask(w, REQUIRED, good, name="deliver", eligible=3, budget=14)
    assert calls.count(CARRY) == calls.count(LABEL) == calls.count(DIRECT) == 2
    assert calls.count(REQUIRED) == 8 and reply["lesson_comparison"]["status"] == decision
    if decision == "selected":
        assert reply["instruction"] == "post receipt" and reply["patch"]
    else:
        assert not reply["patch"]


@pytest.mark.parametrize("arg", ["key=item", "item.value", "item[0]", "*item", "item if ready else None"])
def test_position_requires_a_direct_argument(tmp_path, arg):
    state = tmp_path / "learned"
    history.teach(state, lessons=[LESSONS[0]])
    source = REQUIRED.replace("post(item)", f"post({arg})")
    with closing(WorldAdapter.load(state)) as w:
        result, calls = ask(w, source, name="deliver", eligible=1)
    assert set(calls) == {source} and not result["patch"]


def test_a_single_observed_label_is_a_constraint_not_a_wildcard(tmp_path):
    state = tmp_path / "learned"
    history.teach(state, lessons=[("ship", "{old}", "entry={old}", "*, {name}=None", "{name}={name}")])
    with closing(WorldAdapter.load(state)) as w:
        mismatch = REQUIRED.replace("post(item)", "post(value=item)")
        result, calls = ask(w, mismatch, name="deliver", eligible=1)
        assert calls == [mismatch, mismatch] and not result["patch"]
        exact = REQUIRED.replace("post(item)", "post(entry=item)")
        target = exact.replace("client, item", "client, item, *, receipt=None").replace("entry=item",
                                                                                       "entry=item, receipt=receipt")
        result, calls = ask(w, exact, target, name="deliver", eligible=1)
        assert calls.count(target) == 2 and result["instruction"] == "ship receipt"


def full_example(name, old, new, default, steps, receiver):
    intro = f"def {name}(item, *, {old}{default}):\n"
    statements = "    item = normalize(item)\n" * steps
    body = f"    return {receiver}(item, {old}={old})\n"
    addition = intro.replace("):", f", {new}{default}):")
    passed = body.replace(")", f", {new}={new})")
    return (name + ".py", "pass " + new, intro + statements + body, addition + statements + passed)


TYPED = full_example("print_job", "color", "unit", ": str | None = None", 22, "output")
PLAIN = full_example("read_job", "phase", "stage", "=None", 1, "fetch")


def describe(w, case, lesson=None):
    path, instruction, before, after = case
    result = w.preview_working_edits(path, after, parent=before, lesson_id=lesson, unit="function_definition/*",
                                     within=True, instruction=instruction)
    return result["pattern"], result["lesson_ids"][0]


@pytest.fixture
def varied(tmp_path):
    checkpoint = tmp_path / "one"
    state = tmp_path / "both"
    with closing(WorldAdapter(seeds=())) as w:
        first, lesson = describe(w, TYPED)
        assert first == "need_distinct_instructions"
        w.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as w:
        status, _ = describe(w, PLAIN, lesson)
        assert status == "supported"
        w.save(state)
    with closing(WorldAdapter.load(state)) as w:
        yield w


def test_unequal_functions_teach_a_relation_that_can_copy_a_different_literal(varied):
    _, _, old, target = full_example("choose", "batch", "receipt", "=8", 3, "transmit")
    proposed, calls = ask(varied, old, target, eligible=1)
    assert proposed["instruction"] == "pass receipt" and calls.count(target) == 2
    assert proposed["patch"] and proposed["word_roles"][0]["forwarding"]
    query = varied.preview_working_edits(FILE, old, instruction="pass receipt", within=True)
    assert not query["patch"] and query["questions"] == [{"candidates": [{"column": 1, "line": 1}]}]
    confirmed = varied.preview_working_edits(FILE, old, instruction="pass receipt", target_sites=["1"], within=True)
    assert confirmed["patch"] == proposed["patch"]


def test_one_inconsistent_demonstration_invalidates_the_saved_relation(varied):
    lesson, = varied.s.nodes("BindingPractice")
    extra = list(full_example("third", "count", "title", "=1", 4, "measure"))
    extra[-1] = extra[-1].replace("title=1", "title=2")
    status, _ = describe(varied, extra, lesson.value)
    assert status != "supported"
    _, _, old, target = full_example("choose", "count", "receipt", "=3", 2, "ship")
    reply, calls = ask(varied, old, target, eligible=0)
    assert not reply["patch"] and calls == [old, old]


@pytest.mark.parametrize("shape", ["=make()", "=True or False", "=[]", ": factory() = None"])
def test_different_sizes_do_not_authorize_copying_a_new_expression(varied, shape):
    _, _, old, target = full_example("choose", "tag", "receipt", shape, 3, "print_label")
    reply, calls = ask(varied, old, target, eligible=1)
    assert not reply["patch"] and calls == [old, old]


@pytest.mark.parametrize("turn", [3, 4, 5, 6])
def test_mutating_the_stored_relation_during_checks_cannot_release_the_earlier_patch(varied, turn):
    def disturb(i):
        if i == turn:
            for pattern in varied.s.nodes("BindingPattern"):
                data = varied.s.node(pattern)["attrs"]
                if data["status"] == "supported":
                    relation = dict(data["relation"], forwarding=None)
                    varied.s.set_attr(pattern, "relation", relation)

    _, _, old, target = full_example("choose", "mark", "receipt", "=7", 1, "wrap")
    result, calls = ask(varied, old, target, eligible=1, alter=disturb)
    assert not result["patch"] and result["pattern"] == "stale"
    assert calls.count(target) == {3: 0, 4: 1, 5: 1, 6: 2}[turn]


def test_unequal_examples_must_agree_on_all_edits_and_one_varying_word():
    varied = full_example("share", "mode", "port", "=None", 2, "send")
    path, instruction, original, after = varied
    for case in [
        (path, instruction, original, after.replace("normalize", "adapt", 1)),
        (path, "give port", original, after),
        (path, "pass user", original, after),
        (path, instruction, original, after.replace("port=None", "port=12")),
        (path, instruction, original, after.replace("port=port", "trace=port")),
    ]:
        with closing(WorldAdapter(seeds=())) as w:
            first, lesson = describe(w, TYPED)
            status, _ = describe(w, case, lesson)
            assert first == "need_distinct_instructions" and status != "supported"
            assert not w.preview_working_edits(FILE, LONG, instruction="pass receipt", within=True)["patch"]


@pytest.mark.parametrize("sizes", [(0, 0), (4, 3), (4, 28)])
def test_even_identical_annotations_do_not_teach_a_call_in_a_new_declaration(sizes):
    shape = ": factory() = None"
    one = full_example("store", "name", "part", shape, sizes[0], "deliver")
    two = full_example("fetch", "number", "room", shape, sizes[1], "send")
    _, _, old, target = full_example("choose", "tag", "receipt", shape, 2, "print_label")
    with closing(WorldAdapter(seeds=())) as w:
        _, lesson = describe(w, one)
        status, _ = describe(w, two, lesson)
        reply, calls = ask(w, old, target, eligible=int(status == "supported"))
        assert not reply["patch"] and calls == [old, old]


FACTORY = '''def choose(events, rate, quiet=False):
    """Start a new observer."""
    def observe(frame):
        result = store.add(frame, events, rate, quiet=quiet)
        return result
    return observe
'''
ADDED = '''def choose(events, rate, quiet=False, receipt=None):
    """Start a new observer."""
    def observe(frame):
        result = store.add(frame, events, rate, quiet=quiet, receipt=receipt)
        return result
    return observe
'''


@pytest.fixture(scope="module")
def factory_state(tmp_path_factory):
    path = tmp_path_factory.mktemp("factory") / "learned"
    history.teach(path, lessons=(), factories=history.FACTORIES)
    return path


@pytest.fixture
def factories(factory_state):
    with closing(WorldAdapter.load(factory_state)) as agent:
        yield agent


@pytest.mark.parametrize("old,new,verb", [
    (FACTORY, ADDED, "supply"),
    (FACTORY.replace("=False", "=True"), ADDED.replace("=False", "=True"), "equip"),
    (FACTORY.replace("=False", "=None").replace("quiet=quiet", "quiet"),
     ADDED.replace("=False", "=None").replace("quiet=quiet, receipt=receipt", "quiet, receipt"), "carry"),
])
def test_learn_a_free_argument_from_different_factories(factories, old, new, verb):
    proposal, calls = ask(factories, old, new, eligible=3, budget=22)
    assert calls == [old, old, old, new, old, new]
    assert proposal["instruction"] == verb + " receipt" and proposal["patch"]
    named = factories.preview_working_edits(FILE, old, instruction=verb + " receipt", within=True, target_sites=["1"])
    assert named["patch"] == proposal["patch"]
    repeat = factories.preview_working_edits(FILE, new, instruction=verb + " receipt", within=True, target_sites=["1"])
    assert not repeat["patch"]
    for other in (v for v, *_ in history.FACTORIES if v != verb):
        result = factories.preview_working_edits(FILE, old, instruction=other + " receipt", within=True, target_sites=["1"])
        assert not result["patch"]


@pytest.mark.parametrize("source", [
    FACTORY.replace("observe(frame)", "observe(frame, quiet=True)"),
    FACTORY.replace("result =", "global quiet\n        result ="),
    FACTORY.replace("result =", "nonlocal quiet\n        result ="),
    FACTORY.replace("result =", "quiet = False\n        result ="),
    FACTORY.replace("result =", "import warnings as quiet\n        result ="),
    FACTORY.replace("def observe", "quiet = not quiet\n    def observe"),
    FACTORY.replace("def observe", "from api import quiet\n    def observe"),
    FACTORY.replace("def observe", "def second(): pass\n    def observe"),
    FACTORY.replace("result =", "apply = lambda arg: arg\n        result ="),
    FACTORY.replace("result =", "items = [i for i in events]\n        result ="),
    FACTORY.replace("result =", "check(quiet)\n        result ="),
    FACTORY.replace("quiet=quiet", "other=quiet"),
    FACTORY.replace("quiet=quiet", "quiet=quiet.value"),
    FACTORY.replace("result =", "receipt = None\n        result ="),
    FACTORY.replace("result =", "other = ｒeceipt\n        result ="),
    "def choose(events, rate, quiet=False):\n    return add(events, rate, quiet=quiet)\n",
])
def test_a_new_scope_or_a_binding_conflict_does_not_license_an_insertion(factories, source):
    reply, calls = ask(factories, source, ADDED, eligible=3, budget=22)
    assert not reply["patch"] and set(calls) == {source}
    named = factories.preview_working_edits(FILE, source, instruction="supply receipt", within=True, target_sites=["1"])
    assert not named["patch"]


def test_direct_demonstrations_alone_cannot_cross_a_scope(tmp_path):
    path = tmp_path / "direct"
    history.teach(path, lessons=(("offer", "{old}=False", "{old}={old}", "{name}=None", "{name}={name}"),))
    with closing(WorldAdapter.load(path)) as agent:
        reply, calls = ask(agent, FACTORY, ADDED, eligible=1)
        assert not reply["patch"] and set(calls) == {FACTORY}


@pytest.mark.parametrize("key", ["before", "after", "span"])
def test_even_a_well_formed_different_child_cannot_reuse_a_capture(factories, monkeypatch, key):
    from domains import binding_transfer

    original = binding_transfer.request

    def disturb(*args, **kwargs):
        query = original(*args, **kwargs)
        windows = factories.s.node(query)["attrs"]["windows"]
        proof = windows[0]["window"]["capture"]
        if key == "span":
            proof["span"] = (0, 1, "function_definition")
        else:
            proof[key]["children"][0]["free"].append("unrelated")
        factories.s.set_attr(query, "windows", windows)
        return query

    monkeypatch.setattr(binding_transfer, "request", disturb)
    with pytest.raises(ValueError, match="lexical scope"):
        factories.preview_working_edits(FILE, FACTORY, instruction="supply receipt", within=True, target_sites=["1"])


def test_a_changed_compiler_reading_revokes_the_earlier_experiment(factories):
    def disturb(i):
        if i == 4:
            for ex in factories.s.nodes("BindingExample"):
                factories.s.set_attr(ex, "child_scopes", None)
    reply, calls = ask(factories, FACTORY, ADDED, eligible=3, budget=22, alter=disturb)
    assert reply["pattern"] == "stale" and not reply["patch"] and calls.count(ADDED) == 1


def test_matching_lengths_cannot_hide_a_change_inside_a_function(tmp_path):
    path = tmp_path / "state"
    with closing(WorldAdapter(seeds=())) as w:
        lesson = None
        for a, b, instruction in history.factory_examples(*history.FACTORIES[0]):
            reply = w.preview_working_edits("short.py", b.replace("team, ", ""), parent=a.replace("team, ", ""),
                                            unit="function_definition/*", lesson_id=lesson,
                                            instruction=instruction, within=True)
            lesson, = reply["lesson_ids"]
        assert reply["pattern"] == "supported"
        w.save(path)
    # A flat template would fit the first and have no proof for the
    # second. Both have to explain the same free variable after reload.
    short = """def choose(events, quiet=False):
    def observe(frame):
        return add(frame, events, quiet=quiet)
    return observe
"""
    modified = short.replace("False)", "False, receipt=None)").replace("quiet=quiet)", "quiet=quiet, receipt=receipt)")
    for before, after in ((short, modified), (FACTORY, ADDED)):
        with closing(WorldAdapter.load(path)) as w:
            named = w.preview_working_edits(FILE, before, instruction="supply receipt", within=True, target_sites=["1"])
            detected, calls = ask(w, before, after, eligible=1)
            assert calls == [before, before, before, after, before, after]
            assert detected["patch"] and named["patch"] == detected["patch"]
            shadow = before.replace("observe(frame)", "observe(frame, quiet)")
            refused = w.preview_working_edits(FILE, shadow, instruction="supply receipt", within=True, target_sites=["1"])
            assert not refused["patch"]


@pytest.mark.parametrize("next_field", ["item", "wrap(item, kind=2)", "(*args,)", "*args", "**options"])
def test_do_not_try_a_keyword_before_a_later_positional_or_unpacked_argument(tmp_path, next_field):
    before = f"def choose(item, tag):\n    return book(tag, {next_field})\n"
    state = tmp_path / "teacher"
    history.teach(state, lessons=[history.ORDINARY[1]])
    with closing(WorldAdapter.load(state)) as w:
        reply, calls = ask(w, before, eligible=1)
        assert not reply["patch"] and calls == [before, before]


@pytest.mark.parametrize("end", [")", ",)", ",\n    )", ", cost=fee(item))", ",\n        cost=fee(item))"])
def test_accept_the_end_or_a_following_named_argument(tmp_path, end):
    before = "def choose(item, tag):\n    return book(tag" + end + "\n"
    after = before.replace("item, tag", "item, tag, receipt=None").replace("book(tag", "book(tag, receipt=receipt")
    state = tmp_path / "teacher"
    history.teach(state, lessons=[history.ORDINARY[1]])
    with closing(WorldAdapter.load(state)) as w:
        reply, calls = ask(w, before, after, eligible=1)
        assert reply["instruction"] == "report receipt" and reply["patch"]
        assert calls.count(after) == 2 and set(calls) == {before, after}


def test_unsupported_keyword_placement_leaves_a_separate_positional_offer_measurable(tmp_path):
    before = "def choose(item, tag):\n    return book(tag, item)\n"
    after = before.replace("item, tag", "item, tag, receipt=None").replace("book(tag", "book(tag, receipt")
    for i, lessons in enumerate(((history.MORE[0], history.ORDINARY[1]), (history.ORDINARY[1], history.MORE[0]))):
        state = tmp_path / f"teacher{i}"
        history.teach(state, lessons=lessons)
        with closing(WorldAdapter.load(state)) as w:
            reply, calls = ask(w, before, after)
            assert reply["instruction"] == "attach receipt" and reply["patch"]
            assert calls.count(after) == 2 and set(calls) == {before, after}


SHORT = (full_example("play", "song", "mode", "=None", 0, "fetch"),
         full_example("log", "status", "group", "=None", 0, "store"))
_, _, EXTRA, AMENDED = full_example("choose", "batch", "receipt", "=None", 3, "ship")


@pytest.mark.parametrize("reverse", [False, True])
def test_the_same_short_examples_support_an_explicit_and_an_inferred_edit(reverse, tmp_path):
    state = tmp_path / "learned"
    with closing(WorldAdapter(seeds=())) as w:
        first, second = reversed(SHORT) if reverse else SHORT
        _, lesson = describe(w, first)
        assert describe(w, second, lesson)[0] == "supported"
        w.save(state)
    with closing(WorldAdapter.load(state)) as w:
        inferred, calls = ask(w, EXTRA, AMENDED, eligible=1)
        assert calls == [EXTRA, EXTRA, EXTRA, AMENDED, EXTRA, AMENDED]
        assert inferred["instruction"] == "pass receipt"
        pending = w.preview_working_edits(FILE, EXTRA, instruction="pass receipt", within=True)
        assert not pending["patch"] and pending["questions"] == [{"candidates": [{"column": 1, "line": 1}]}]
        answer = w.preview_working_edits(FILE, EXTRA, instruction="pass receipt", target_sites=["1"], within=True)
        assert answer["patch"] == inferred["patch"] and answer["word_roles"][0]["forwarding"]


@pytest.mark.parametrize("other", [
    EXTRA.replace("=None", "=False"),
    EXTRA.replace("batch=batch", "tag=batch"),
    EXTRA.replace("batch=batch", "batch=batch.name"),
    EXTRA.replace("batch=batch", "batch=batch, **more"),
    EXTRA.replace("    return ship", "    log(item, batch=batch)\n    return ship"),
    EXTRA.replace("    return ship", "    receipt = item\n    return ship"),
])
def test_short_examples_do_not_authorize_an_unrelated_use_with_an_explicit_site(other):
    with closing(WorldAdapter(seeds=())) as w:
        _, lesson = describe(w, SHORT[0])
        assert describe(w, SHORT[1], lesson)[0] == "supported"
        answer = w.preview_working_edits(FILE, other, instruction="pass receipt", target_sites=["1"], within=True)
        assert not answer["patch"]


@pytest.mark.parametrize("args", [
    "*values, batch=batch", "item, **more, batch=batch", "item, batch=batch, key=1, **more",
    "item, batch=batch, *more", "item, batch=batch, key=fn(), *more",
])
def test_no_known_position_or_new_label_when_the_receiving_call_unpacks_arguments(tmp_path, args):
    state = tmp_path / "teacher"
    history.teach(state, lessons=[history.BASIC[0]])
    before = f"def choose(item, *, batch=None):\n    return ship({args})\n"
    with closing(WorldAdapter.load(state)) as w:
        suggestion, calls = ask(w, before, eligible=1)
        assert not suggestion["patch"] and calls == [before, before]


@pytest.mark.parametrize("args", [
    "g(*values), batch=batch", "g(**options), batch=batch", "item, batch=batch, key={**more}",
])
def test_unpacking_in_a_different_list_does_not_stop_forwarding(tmp_path, args):
    state = tmp_path / "teacher"
    history.teach(state, lessons=[history.BASIC[0]])
    before = f"def choose(item, *, batch=None):\n    return ship({args})\n"
    after = before.replace("batch=None", "batch=None, receipt=None").replace("batch=batch", "batch=batch, receipt=receipt")
    with closing(WorldAdapter.load(state)) as w:
        suggestion, calls = ask(w, before, after, eligible=1)
        assert suggestion["patch"] and calls.count(after) == 2
