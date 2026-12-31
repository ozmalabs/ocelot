"""Repair a rejected keyword using a learned parameter and its use together."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains.practice_checks import _observe
from domains.practice_keywords import observation
from substrate.world_adapter import WorldAdapter


PATH = "draw.py"
FUNCTION = "def draw(amount):\n    return build(amount)\n"
OTHER = FUNCTION.replace("draw", "etch")
SOURCE = FUNCTION + OTHER + "def build(value):\n    return value\n"
PIN = dict(name="draw", path=PATH, line=1, keyword="factor")
SCALE = SOURCE.replace(FUNCTION, "def draw(amount, factor=1):\n    return build(amount * factor)\n")
ADD = SOURCE.replace(FUNCTION, "def draw(amount, factor=0):\n    return build(amount + factor)\n")
CALL = dict(error="TypeError", name="draw", line=1, qualified="draw", supplied=1, keywords=["factor"],
            formal=["amount"], positional=1, positional_only=0, variadic=False, defaults=0, named_defaults=[])


def teach(w, label="multiply", op="*", default="1"):
    lesson = None
    for name, item, key in (("query", "page", "weight"), ("tell", "task", "scale")):
        before = f"def {name}({item}):\n    return build({item})\n"
        value = f"{item} {op} {key}" if op else item
        after = f"def {name}({item}, {key}={default}):\n    return build({value})\n"
        reply = w.preview_working_edits("example.py", after, parent=before, unit="function_definition/*",
                                        instruction=f"{label} with {key}", lesson_id=lesson, within=True)
        lesson, = reply["lesson_ids"]
    assert reply["pattern"] == "supported"


@pytest.fixture
def taught(tmp_path):
    state = tmp_path / "taught"
    with closing(WorldAdapter(seeds=())) as w:
        teach(w)
        teach(w, "increase", "+", "0")
        w.save(state)
    with closing(WorldAdapter.load(state)) as w:
        yield w


def measure(w, accepted=(), *, source=SOURCE, calls=(CALL,), budget=10, change=None, **kwargs):
    observations = []
    failing = [f"new{i}" for i in range(len(calls))]

    def check(path, text):
        if change:
            change(len(observations) + 1)
        observations.append(text)
        ok = text in accepted
        return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="a" * 64,
                    failed=[] if ok else failing.copy(), passed=["old", *failing] if ok else ["old"])

    def trace(path, text):
        assert text == source
        return check(path, text), [dict(path=path, lines=[], check=label, call=call)
                                   for label, call in zip(failing, calls, strict=True)]

    reply = w.compare_working_lessons(PATH, source, checker=check, coverage=trace, trial_budget=budget,
                                      rejected_keyword=True, **kwargs)
    assert len(observations) == reply["lesson_comparison"]["runs"] <= budget
    return reply, observations


@pytest.mark.parametrize("accepted,decision,phrase", [
    ([SCALE], "selected", "multiply with factor"), ([ADD], "selected", "increase with factor"),
    ([ADD, SCALE], "ambiguous", None), ([], "no_match", None),
])
def test_reloaded_lessons_must_distinguish_the_use_of_the_new_keyword(taught, accepted, decision, phrase):
    result, calls = measure(taught, accepted, calls=(CALL, dict(CALL, keywords=["amount", "factor"], supplied=0)))
    report = result["lesson_comparison"]
    assert report["status"] == decision and report["eligible"] == report["total"] == 2
    assert report["rejected_keyword"] == PIN and result.get("instruction") == phrase
    assert bool(result["patch"]) == bool(phrase)
    assert calls.count(SCALE) == calls.count(ADD) == 2 and calls.count(SOURCE) == 6
    assert all(OTHER in candidate for candidate in calls)


def test_budget_covers_every_operation_before_any_edit(taught):
    result, calls = measure(taught, [SCALE], budget=9)
    report = result["lesson_comparison"]
    assert report["status"] == "over_budget" and report["upper_bound"] == 10
    assert report["rejected_keyword"] == PIN and calls == [SOURCE, SOURCE] and not result["patch"]


def test_a_new_parameter_without_a_use_is_not_an_eligible_lesson():
    with closing(WorldAdapter(seeds=())) as w:
        teach(w, "ignore", "", "0")
        result, calls = measure(w)
        report = result["lesson_comparison"]
        assert report["status"] == "no_lessons" and report["total"] == 1 and report["eligible"] == 0
        assert report["rejected_keyword"] == PIN and calls == [SOURCE, SOURCE]


@pytest.mark.parametrize("change", [
    dict(line=3), dict(name="other"), dict(qualified="Box.draw"), dict(formal=["size"]), dict(defaults=1),
    dict(supplied=0), dict(supplied=2), dict(keywords=["amount"]), dict(keywords=["factor", "amount"]),
    dict(keywords=["factor", "factor"]), dict(keywords=["factor", "other"]), dict(error="ValueError"),
])
def test_wrong_declaration_or_other_binding_errors_do_not_supply_a_word(change):
    with closing(WorldAdapter(seeds=())) as w:
        result, calls = measure(w, calls=(dict(CALL, **change),))
    assert result["pattern"] == "no_rejected_keyword" and calls == [SOURCE, SOURCE]
    assert not result["patch"] and not result["lesson_comparison"]["rejected_keyword"]


def test_agreement_across_every_failure_is_required(taught):
    for second in (dict(CALL, name="etch", qualified="etch", line=3), dict(CALL, keywords=["other"])):
        result, calls = measure(taught, [SCALE], calls=(CALL, second))
        assert result["pattern"] == "no_rejected_keyword" and not result["patch"] and calls == [SOURCE, SOURCE]


def test_default_arguments_are_optional_but_an_unbound_keyword_only_parameter_blocks_the_inference():
    source = "def draw(a, b=1, *, c, d=2):\n    return a\n"
    call = dict(CALL, formal=list("abcd"), positional=2, defaults=1, named_defaults=["d"])
    with closing(WorldAdapter(seeds=())) as w:
        missing, _ = measure(w, source=source, calls=(call,))
        assert missing["pattern"] == "no_rejected_keyword"
        valid, _ = measure(w, source=source, calls=(dict(call, keywords=["factor", "c"]),))
        assert valid["lesson_comparison"]["rejected_keyword"] == PIN


@pytest.mark.parametrize("bad", [dict(supplied=True), dict(line=12), dict(keywords="other"),
                                 dict(value="not wanted"), dict(named_defaults=["\0"])])
def test_reject_malformed_or_unexpected_call_data(bad):
    with pytest.raises(ValueError, match="observed call"):
        observation(dict(CALL, **bad), 2)


requires_keywords = pytest.mark.skipif(sys.version_info < (3, 13), reason="requires CALL_KW")
CHECK = """import unittest
from draw import draw as render, etch


class Drawing(unittest.TestCase):
    def test_existing_call(self):
        self.assertEqual(7, render(7))
        self.assertEqual(3, etch(3))

    def test_new_call(self):
        self.assertEqual(12, render(4, factor=3))
"""


@requires_keywords
def test_cli_identifies_an_unentered_function_and_learns_the_behavior_after_restart(taught, tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / PATH).write_text(SOURCE)
    tests = tmp_path / "test_api.py"
    tests.write_text(CHECK)
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", PATH,
           "--compare-lessons", "--test-edits", tests, "--json", "--explain"]
    state = ["--load-session", tmp_path / "taught"]
    option = ["--rejected-keyword"]

    def ask(*args, rc=2):
        result = subprocess.run([*cmd, *args], capture_output=True, text=True, timeout=60)
        assert result.returncode == rc, result.stderr
        assert (root / PATH).read_text() == SOURCE and tests.read_text() == CHECK
        return json.loads(result.stdout), result.stderr

    initial, _ = ask(*state)
    assert initial["pattern"] == "no_lessons" and not initial["patch"]
    answer, hints = ask(*option)
    assert answer["lesson_comparison"]["rejected_keyword"] == PIN
    assert answer["pattern"] == "no_lessons" and not answer["patch"]
    assert "Rejected keyword factor at draw.py:1" in hints
    result, text = ask(*option, *state, "--trial-budget", "10", rc=0)
    assert result["lesson_comparison"]["runs"] == 10
    assert result["instruction"] == "multiply with factor" and "amount * factor" in result["patch"]
    assert "Rejected keyword factor" in text and "in draw." in text


@requires_keywords
def test_only_literal_names_are_returned_and_a_same_named_function_cannot_impersonate_the_target(tmp_path):
    tests = tmp_path / "test_use.py"
    tests.write_text(CHECK.replace("factor=3", "factor='private value'"))
    with _observe({PATH: SOURCE}, [tests], calls=True) as suite:
        report, traces = suite.coverage(PATH, SOURCE)
        row, = [r for r in traces if r["check"] in report["failed"]]
        assert row["call"] == CALL and not row["lines"]
        assert "private value" not in json.dumps([report, traces])
        assert suite(PATH, SOURCE) == report

    tests.write_text(CHECK.replace("class Drawing", "def render(n):\n    return n\n\n\nclass Drawing"))
    with _observe({PATH: SOURCE}, [tests], calls=True) as suite:
        _, traces = suite.coverage(PATH, SOURCE)
        assert not any(r.get("call") for r in traces)


@requires_keywords
@pytest.mark.parametrize("source,call", [
    (SOURCE, "render(4, **{'factor': 3})"),
    (SOURCE, "render(4, amount=4, factor=3)"),
    (SOURCE, "render(4, scale=2, factor=3)"),
    (SOURCE.replace("draw(amount)", "draw(amount, /)"), "render(4, factor=3)"),
    (SOURCE.replace("draw(amount)", "draw(amount, *extra)"), "render(4, factor=3)"),
    (SOURCE.replace("draw(amount)", "draw(amount, **kwargs)"), "render(4, factor=3)"),
    (SOURCE.replace("return build(amount)", "raise TypeError('unexpected keyword factor')", 1),
     "render(amount=4)"),
    (SOURCE + FUNCTION, "render(4, factor=3)"),
])
def test_a_failed_call_alone_is_not_permission_for_an_edit(tmp_path, source, call):
    tests = tmp_path / "test_use.py"
    tests.write_text(CHECK.replace("render(4, factor=3)", call))
    with _observe({PATH: source}, [tests], calls=True) as suite, closing(WorldAdapter(seeds=())) as w:
        reply = w.compare_working_lessons(PATH, source, checker=suite, coverage=suite.coverage,
                                          rejected_keyword=True)
    assert reply["pattern"] == "no_rejected_keyword" and not reply["patch"]
    assert reply["lesson_comparison"]["rejected_keyword"] is None


def test_a_late_change_to_the_caller_or_the_declaration_blocks_release(taught):
    def alter(turn):
        if turn == 9:
            survey, = taught.s.nodes("BindingComparison")
            taught.s.set_attr(survey, "declarations", [])

    result, _ = measure(taught, [SCALE], change=alter)
    assert result["pattern"] == "stale" and not result["patch"]
    assert result["lesson_comparison"]["rejected_keyword"] is None


def test_rejected_calls_do_not_use_a_different_source_of_evidence(taught):
    for option in (dict(compare_bindings=True), dict(require_frame=True)):
        with pytest.raises(ValueError, match="evidence modes"):
            measure(taught, **option)


@pytest.mark.parametrize("use", ["service.{key}({item})", "service({item}, {key}=1)"])
def test_a_keyword_label_or_attribute_name_cannot_stand_in_for_a_read(use):
    with closing(WorldAdapter(seeds=())) as w:
        lesson = None
        for name, item, word in (("test", "job", "limit"), ("emit", "task", "extra")):
            left = f"def {name}({item}):\n    return service({item})\n"
            value = use.format(key=word, item=item)
            right = f"def {name}({item}, {word}=1):\n    return {value}\n"
            taught = w.preview_working_edits("test.py", right, parent=left, lesson_id=lesson,
                                              instruction=f"set {word}", unit="function_definition/*", within=True)
            lesson, = taught["lesson_ids"]
        result, _ = measure(w)
        assert result["lesson_comparison"]["eligible"] == 0
        assert not result["patch"] and result["pattern"] == "no_lessons"


def test_the_two_call_readings_must_agree_on_the_keyword(taught):
    def source(path, text):
        return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="a" * 64, passed=[], failed=["new"])

    calls = iter(("alpha", "beta"))

    def trace(path, text):
        return source(path, text), [dict(path=path, lines=[], call=dict(CALL, keywords=[next(calls)]), check="new")]

    answer = taught.compare_working_lessons(PATH, SOURCE, checker=source, coverage=trace, rejected_keyword=True)
    assert answer["pattern"] == "inconsistent" and not answer["patch"]
    assert not answer["lesson_comparison"]["rejected_keyword"]


ETCH = dict(CALL, name="etch", qualified="etch", line=3)
TWO = (ETCH, CALL)
THIRD = FUNCTION.replace("draw", "paint")


def both(source):
    one = source[:source.index(OTHER)]
    return source.replace(OTHER, one.replace("draw", "etch"))


def test_one_keyword_at_two_sites_reserves_the_cost_of_every_fitting_lesson(taught):
    for limit in (2, 10, 17):
        reply, calls = measure(taught, [both(SCALE)], calls=TWO, budget=limit, joint_keyword=True)
        assert reply["pattern"] == "over_budget" and calls == [SOURCE, SOURCE]
        assert reply["lesson_comparison"]["upper_bound"] == 18 and not reply["patch"]


@pytest.mark.parametrize("accepted,decision", [
    ([both(SCALE)], "selected"), ([both(SCALE), both(ADD)], "ambiguous"), ([], "no_match"),
])
def test_both_functions_must_use_the_same_word_on_two_passes(taught, accepted, decision):
    reply, calls = measure(taught, accepted, calls=(*TWO, CALL), budget=18, joint_keyword=True)
    report = reply["lesson_comparison"]
    assert report["status"] == decision and report["runs"] == 18
    assert report["rejected_keyword"] == dict(path=PATH, owners=[("draw", 1), ("etch", 3)], keyword="factor")
    assert calls.count(SOURCE) == 6 and calls.count(SCALE) == calls.count(ADD) == 2
    assert calls.count(both(SCALE)) == calls.count(both(ADD)) == 2
    if decision == "selected":
        assert reply["changed"] == [1, 3] and reply["instruction"] == "multiply with factor"
        assert reply["patch"] and reply["completion"]["location"]["lines"] == [1, 3]
    else:
        assert not reply["patch"]


def test_a_single_passing_change_cannot_justify_a_second(taught):
    reply, calls = measure(taught, [SCALE, both(SCALE)], calls=TWO, budget=18, joint_keyword=True)
    assert reply["pattern"] == "single_suffices" and not reply["patch"]
    assert calls.count(SCALE) == 2 and both(SCALE) not in calls


def test_other_functions_with_the_same_body_are_not_part_of_the_pair(taught):
    source = SOURCE + THIRD
    target = both(SCALE) + THIRD
    reply, calls = measure(taught, [target], source=source, calls=TWO, budget=18, joint_keyword=True)
    assert reply["patch"] and reply["changed"] == [1, 3] and calls.count(target) == 2
    assert all(z.endswith(THIRD) for z in calls)


def test_one_fitting_declaration_is_insufficient(taught):
    source = SOURCE.replace(OTHER, OTHER.replace("return build(amount)", "return amount"))
    reply, calls = measure(taught, source=source, calls=TWO, budget=18, joint_keyword=True)
    assert calls == [source, source] and not reply["patch"]


def test_joint_mode_needs_two_distinct_declarations_and_a_single_name(taught):
    third = dict(CALL, name="paint", qualified="paint", line=5)
    source = FUNCTION + OTHER + THIRD
    for observed in [(CALL,), (CALL, CALL), (CALL, dict(ETCH, keywords=["step"])), (*TWO, third),
                     (CALL, dict(ETCH, keywords=[])), (dict(ETCH, supplied=0), CALL)]:
        reply, calls = measure(taught, calls=observed, source=source, budget=18, joint_keyword=True)
        assert reply["pattern"] == "no_rejected_keyword" and not reply["patch"] and calls == [source, source]


def test_changing_the_number_of_required_targets_invalidates_an_earlier_answer(taught):
    def change(n):
        if n == 18:
            comparison, = taught.s.nodes("BindingComparison")
            taught.s.set_attr(comparison, "joint_keyword", False)

    reply, calls = measure(taught, [both(SCALE)], calls=TWO, budget=18, change=change, joint_keyword=True)
    assert both(SCALE) in calls and reply["pattern"] == "stale" and not reply["patch"]


@pytest.mark.skipif(sys.version_info < (3, 13), reason="requires CALL_KW")
@pytest.mark.parametrize("kind, expected", [
    ("consistent", "selected"), ("conflict", "no_rejected_keyword"), ("foreign", "no_rejected_keyword"),
    ("later", "no_match"), ("unexplained", "no_rejected_keyword"), ("many", "no_rejected_keyword"),
])
def test_preserve_subtest_failures_and_measure_the_final_assertion(tmp_path, kind, expected):
    first = {"conflict": "etch(2, factor=7)", "foreign": "outside(2, factor=7)",
             "unexplained": "1/0"}.get(kind, "draw(2, factor=7)")
    count = 33 if kind == "many" else 2
    total = 13 if kind == "later" else 14
    final = "" if kind in ("conflict", "foreign", "unexplained", "many") else f"self.assertEqual(values, [{total}] * 2)"
    test = tmp_path / "test_cost.py"
    test.write_text(f"""import unittest
from draw import draw, etch


def outside(x):
    return x


class Payment(unittest.TestCase):
    def test_old(self):
        self.assertEqual(draw(2), 2)

    def test_new(self):
        values = []
        for index in range({count}):
            with self.subTest(index=index):
                if index == 0:
                    values.append({first})
                else:
                    values.append(draw(2, factor=7))
        {final}
""")
    with closing(WorldAdapter(seeds=())) as w, _observe({PATH: SOURCE}, [test], calls=True) as suite:
        teach(w)
        reply = w.compare_working_lessons(PATH, SOURCE, checker=suite, coverage=suite.coverage,
                                          rejected_keyword=True, trial_budget=6)
        comparison = reply["lesson_comparison"]
        assert comparison["status"] == expected
        assert bool(reply["patch"]) == (expected == "selected")
        assert comparison["runs"] == (2 if expected == "no_rejected_keyword" else 6)
        if kind in ("consistent", "later"):
            assert comparison["rejected_keyword"] == PIN
            first_trace = w.s.node(next(iter(w.s.nodes("BindingComparison"))))["attrs"]["coverage_readings"][0]
            events, = [r["events"] for r in first_trace["traces"] if "events" in r]
            assert [e["subtest"] for e in events] == [True, True, False]
            assert [e["error"] for e in events] == ["TypeError", "TypeError", "AssertionError"]


@pytest.mark.parametrize("case", ["empty", "long", "foreign", "error", "label", "extra", "flag", "bad-call"])
def test_subtest_observations_reject_unbounded_or_inconsistent_metadata(case):
    from domains.practice_keywords import events

    first = dict(error="TypeError", subtest=True, foreign=False, call=CALL)
    follow = dict(error="AssertionError", subtest=False, foreign=False)
    invalid = {
        "empty": [], "long": [first] * 33, "foreign": [dict(first, foreign=True), follow],
        "error": [dict(first, error="ValueError"), follow], "label": [first, dict(follow, error="\n")],
        "extra": [first, dict(follow, message="unexpected")], "flag": [dict(first, subtest=1), follow],
        "bad-call": [dict(first, call=0), follow],
    }
    with pytest.raises(ValueError):
        events(invalid[case], 3)


EXPANDED = {k: v for k, v in CALL.items() if k not in ("keywords", "supplied")} | {"unpacked": True}


@pytest.mark.parametrize("index", [0, 1, 2])
def test_a_matching_unpacked_call_can_constrain_an_explicit_rejection(taught, index):
    calls = [EXPANDED, EXPANDED]
    calls.insert(index, CALL)
    strict, readings = measure(taught, [SCALE], calls=calls)
    assert strict["pattern"] == "no_rejected_keyword" and readings == [SOURCE, SOURCE]
    answer, readings = measure(taught, [SCALE], calls=calls, follow_keyword=True)
    claim = answer["lesson_comparison"]["rejected_keyword"]
    assert claim == {**PIN, "unpacked": [f"new{i}" for i in range(3) if i != index]}
    assert answer["instruction"] == "multiply with factor" and readings.count(SCALE) == 2


@pytest.mark.parametrize("other", [
    [EXPANDED], [EXPANDED, EXPANDED], [EXPANDED, CALL, dict(CALL, keywords=["rate"])],
    [dict(EXPANDED, name="etch", qualified="etch", line=3), CALL],
    [dict(EXPANDED, line=3), CALL], [dict(EXPANDED, error="AttributeError"), CALL],
    [CALL, dict(EXPANDED, formal=["n"])], [CALL, dict(EXPANDED, qualified="inner.draw")],
    [dict(CALL, supplied=2), EXPANDED], [dict(CALL, keywords=[]), EXPANDED],
])
def test_a_different_or_unsupported_rejection_is_never_excused_by_unpacking(taught, other):
    reply, calls = measure(taught, [SCALE], calls=other, follow_keyword=True)
    assert reply["pattern"] == "no_rejected_keyword" and not reply["patch"] and calls == [SOURCE, SOURCE]


@pytest.mark.parametrize("changes", [dict(unpacked=False), dict(unpacked=1), dict(keywords=[]), dict(supplied=1),
                                     dict(values=["private"]), dict(qualified="")])
def test_never_guess_or_embed_the_contents_of_an_unpacked_call(changes):
    with pytest.raises(ValueError):
        observation(dict(EXPANDED, **changes), 12)


@requires_keywords
@pytest.mark.parametrize("function,word,expected", [
    ("draw", "factor", "selected"), ("etch", "factor", "no_rejected_keyword"),
    ("draw", "other", "no_match"), ("unrelated", "factor", "no_rejected_keyword"),
])
def test_record_the_unpacked_function_but_no_values_or_keys(tmp_path, function, word, expected):
    test = tmp_path / "test_fees.py"
    test.write_text(f"""import unittest
from draw import draw, etch


def unrelated(x):
    return x


class Fee(unittest.TestCase):
    def test_old(self):
        self.assertEqual(draw(2), 2)

    def test_literal(self):
        self.assertEqual(draw(2, factor=5), 10)

    def test_mapping(self):
        self.assertEqual({function}(1, **{{'{word}': 'private'}}), 'private')
""")
    with closing(WorldAdapter(seeds=())) as w, _observe({PATH: SOURCE}, [test], calls=True) as suite:
        teach(w)
        reply = w.compare_working_lessons(PATH, SOURCE, checker=suite, coverage=suite.coverage,
                                          follow_keyword=True, trial_budget=6)
        report = reply["lesson_comparison"]
        assert report["status"] == expected and bool(reply["patch"]) == (expected == "selected")
        initial = w.s.node(next(iter(w.s.nodes("BindingComparison"))))["attrs"]["coverage_readings"][0]
        if function == "draw":
            trace, = [t for t in initial["traces"] if t["check"].endswith("test_mapping")]
            assert trace["call"] == EXPANDED and "private" not in json.dumps(trace)
            assert report["runs"] == 6


@requires_keywords
def test_cli_reports_which_check_did_not_supply_the_name(taught, tmp_path):
    root = tmp_path / "example"
    root.mkdir()
    (root / PATH).write_text(SOURCE)
    tests = tmp_path / "test_api.py"
    tests.write_text(CHECK + """
    def test_mapping(self):
        self.assertEqual(8, render(4, **{"factor": 2}))
""")
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", PATH,
           "--load-session", tmp_path / "taught", "--compare-lessons", "--test-edits", tests,
           "--follow-keyword", "--trial-budget", "10", "--json", "--explain"]
    result = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "test_api.Drawing.test_mapping" in result.stderr and "function only" in result.stderr
    assert json.loads(result.stdout)["lesson_comparison"]["runs"] == 10
    assert (root / PATH).read_text() == SOURCE
