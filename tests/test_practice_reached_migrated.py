"""Complete learned instructions from the statements witnessed by failing tests."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains import binding_transfer as learn
from substrate.world_adapter import WorldAdapter

FILE = "notify.py"
UNIT = "function_definition.body/*"
ASK = "only ? if ? on ?"
BEFORE = ("def post(entry):\n"
          "    greet()\n\n"
          "    entry.badge.flash()\n"
          "    done()\n")
AFTER = BEFORE.replace("entry.badge.flash()", "if entry.badge:\n        entry.badge.flash()")


def teach(w):
    lesson = None
    for verb, obj, field, call in [("bake", "tray", "timer", "stop"), ("read", "shelf", "book", "open")]:
        text = f"{obj}.{field}.{call}()"
        initial = f"def {verb}({obj}):\n    prepare()\n    {text}\n    return True\n"
        updated = initial.replace(text, f"if {obj}.{field}:\n        {text}")
        a = w.preview_working_edits(FILE, updated, parent=initial, unit=UNIT, within=True,
                                    lesson_id=lesson, instruction=f"only {call} if {field} on {obj}")
        lesson, = a["lesson_ids"]
    assert a["pattern"] == "supported"


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as w:
        teach(w)
        yield w


def complete(w, before=BEFORE, expected=AFTER, phrase=ASK, *, lines=((4,),), budget=None, disturb=None,
             bindings=False):
    calls = []
    allowed = expected if isinstance(expected, set) else {expected}
    names = [f"example {i}" for i in range(len(lines))]

    def check(path, source):
        assert path == FILE
        calls.append(source)
        report = dict(sources={path: sha256(source.encode()).hexdigest()}, suite_sha256="1" * 64,
                      passed=["old", *names] if source in allowed else ["old"],
                      failed=[] if source in allowed else names.copy())
        if disturb:
            disturb(len(calls), report)
        return report

    def sample(path, source):
        assert source == before
        return check(path, source), [dict(check=name, path=path, lines=list(row))
                                     for name, row in zip(names, lines, strict=True)]

    result = w.complete_working_edit(FILE, before, phrase, checker=check, coverage=sample, within=True,
                                     trial_budget=budget, compare_bindings=bindings)
    assert result["completion"]["runs"] == len(calls)
    return result, calls


def test_read_three_missing_inputs_in_the_order_demonstrated_after_restart(world, tmp_path):
    world.save(tmp_path / "start")
    with closing(WorldAdapter.load(tmp_path / "start")) as w:
        for phrase in (ASK, "only flash if ? on ?", "only ? if badge on entry"):
            result, calls = complete(w, phrase=phrase, lines=((4, 5), (2, 4)), budget=6)
            assert result["after"] == sha256(AFTER.encode()).hexdigest()
            assert result["instruction"] == "only flash if badge on entry"
            assert result["completion"]["upper_bound"] == 6
            assert list(result["completion"]["location"]["lines"]) == [4]
            assert result["windows"] == [dict(line=2, column=5, first=4, last=4)]
            assert calls == [BEFORE, BEFORE, BEFORE, AFTER, BEFORE, AFTER]


def test_duplicate_calls_do_not_take_permission_from_one_trace(world):
    # A second identical region in another unit must not be tested
    # using the first unit's evidence even with no explicit budget.
    text = BEFORE + BEFORE.replace("post", "send")
    reply, calls = complete(world, text, AFTER + text[len(BEFORE):])
    assert not reply["patch"] and set(calls) == {text}
    assert reply["completion"]["status"] == "incomplete"


def test_coverage_selects_a_unique_region_without_mixing_words(world):
    other = BEFORE.replace("post", "ship").replace("entry", "item").replace("badge", "tag")
    text = BEFORE + other
    for visits, status in [(((2, 4), (9,)), "no_coverage"), (((4, 9),), "ambiguous_region")]:
        r, calls = complete(world, text, AFTER + other, lines=visits, budget=256)
        assert not r["patch"] and r["completion"]["status"] == status
        assert calls == [text, text]
    b, steps = complete(world, text, AFTER + other, lines=((4, 9), (4,)))
    assert b["patch"] and steps[-1] == AFTER + other


def test_one_omission_or_a_failed_outcome_cannot_be_waived(world):
    under, attempts = complete(world, budget=5)
    assert not under["patch"] and under["completion"]["status"] == "over_budget"
    assert attempts == [BEFORE, BEFORE]
    passing, attempts = complete(world, expected=BEFORE)
    assert not passing["patch"] and passing["completion"]["status"] == "already_satisfied"
    assert attempts == [BEFORE, BEFORE]
    other, attempts = complete(world, expected=AFTER.replace("flash", "ping"))
    assert not other["patch"] and other["completion"]["status"] == "no_match"
    assert attempts.count(AFTER) == 2


@pytest.mark.parametrize("turn", [2, 4, 5, 6])
def test_changed_suite_cannot_release_the_change(world, turn):
    def alter(i, result):
        if i == turn:
            result["suite_sha256"] = "2" * 64

    if turn == 2:
        r, _ = complete(world, disturb=alter)
        assert not r["patch"] and r["completion"]["status"] == "inconsistent_trace"
    else:
        with pytest.raises(ValueError, match="incomplete test batch"):
            complete(world, disturb=alter)
        assert not any((world.s.node(n)["attrs"].get("completion") or {}).get("status") == "selected"
                       for n in world.s.nodes("BindingUtterance"))


def test_coverage_and_a_taught_input_are_required(world):
    with pytest.raises(ValueError, match="coverage"):
        world.complete_working_edit(FILE, BEFORE, "only ? if badge on entry", checker=lambda *_: None, within=True)
    r, _ = complete(world, phrase="only ? if stamp on entry")
    assert not r["patch"]
    for before in (BEFORE.replace("entry.badge.flash()", "take(entry.badge.flash())"), AFTER):
        r, _ = complete(world, before)
        assert not r["patch"]


def test_change_of_plan_before_repeated_measurement_withholds_a_preview(world):
    def change(turn, _):
        if turn == 6:
            first = next(n for n in world.s.nodes("BindingRequest")
                         if (world.s.node(n)["attrs"].get("effect") or {}).get("status") == "selected")
            world.s.set_attr(first, "windows", [])

    reply, _ = complete(world, disturb=change)
    assert reply["completion"]["status"] == "inconsistent" and not reply["patch"]


def test_an_output_only_gap_does_not_trigger_checks(world):
    lesson = None
    for obj, action in (("car", "clean"), ("box", "wrap")):
        before = f"def start({obj}):\n    setup()\n    reset({obj})\n    finish()\n"
        after = before.replace("    finish", f"    {action}({obj})\n    finish")
        reply = world.preview_working_edits(FILE, after, parent=before, unit=UNIT, lesson_id=lesson, within=True,
                                            instruction=f"after reset use {action} on {obj}")
        lesson, = reply["lesson_ids"]
    text = BEFORE.replace("entry.badge.flash()", "reset(entry)")
    reply, runs = complete(world, text, phrase="after reset use ? on entry")
    assert not runs and reply["completion"]["status"] == "unsupported_word"


def test_cli_uses_the_checkers_own_traces_and_leaves_the_source_intact(tmp_path, world):
    root = tmp_path / "work"
    root.mkdir()
    path = root / FILE
    current = BEFORE.replace("greet()", "pass").replace("done()", "return True")
    path.write_text(current)
    state = tmp_path / "state"
    world.save(state)
    suite = tmp_path / "test_badge.py"
    suite.write_text("""import unittest
from types import SimpleNamespace
from notify import post


class Badge(unittest.TestCase):
    def test_missing(self):
        self.assertTrue(post(SimpleNamespace(badge=None)))

    def test_present(self):
        events = []
        badge = SimpleNamespace(flash=lambda: events.append(1))
        self.assertTrue(post(SimpleNamespace(badge=badge)))
        self.assertEqual(events, [1])
""")
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE, "--load-session", state,
            "--within", "--ask-edit", ASK, "--infer-word", "--trial-budget", "6", "--explain", "--json",
            "--test-edits", suite]
    completed = subprocess.run(args, capture_output=True, text=True, timeout=90)
    assert completed.returncode == 0, completed.stderr
    proposal = json.loads(completed.stdout)
    assert proposal["instruction"] == "only flash if badge on entry"
    assert proposal["completion"]["runs"] == 6
    assert "if entry.badge:" in proposal["patch"] and path.read_text() == current


def test_read_the_marks_in_the_right_order_without_a_code_parser(world):
    w = world
    lesson = learn.practice(w, unit="delivery", instructed=True)
    groups = [(0, 5, "pass"), (0, 1, "title"), (1, 4, "item"), (4, 5, "finish")]

    def card(title, x, y, reverse=False):
        item = [("mark", "from"), ("label", x), ("label", y)]
        if reverse:
            item = [("mark", "to"), ("label", y), ("label", x)]
        return [("head", title), *item, ("end", "close")]

    for title, x, y in (("red", "ant", "bee"), ("blue", "cat", "dog")):
        learn.observe(w, lesson, card(title, x, y), card(title, x, y, True), groups=groups, result_groups=groups,
                      instruction=f"by {y} via {x}", isolate=True)
    cue = learn.interpret(w, "by ? via ?", checker=True)
    assert w.s.node(cue)["attrs"]["status"] == "selected"
    reading = dict(fields=card("lime", "eel", "fin"), groups=groups, subject=None, context=(), line=12)
    source = dict(path="cards", sha256="3" * 64)
    for key, value in dict(source=source, unit="delivery", word_within=True, readings=[reading],
                           word_phase="observed").items():
        w.s.set_attr(cue, key, value)
    w.s.tick(max_steps=1024)
    assert w.s.node(cue)["attrs"]["word_plan"]["status"] == "locate"
    run = dict(parent=dict(suite_sha256="c" * 64, sources=[source], passed=[], failed=["lost"]),
               traces=[dict(check="lost", path="cards", lines=[12])])
    w.s.set_attr(cue, "coverage_readings", [run, run])
    w.s.set_attr(cue, "word_phase", "traced")
    w.s.tick(max_steps=1024)
    plan = w.s.node(cue)["attrs"]["word_plan"]
    assert plan["status"] == "compare"
    assert list(plan["order"]) == [learn.instruction_words("by fin via eel")] * 2
    assert plan["region"]["start"] == 1


@pytest.mark.parametrize("vary", [False, True])
def test_infer_argument_order_only_in_a_demonstrated_context(world, vary):
    lesson = None
    for a, b in (("ink", "book"), ("film", "light")):
        method = f"pick_{a}" if vary else "pick"
        source = f"def {method}({a}, {b}):\n    setup()\n    join({a}, {b})\n    close()\n"
        result = world.preview_working_edits(
            FILE, source.replace(f"join({a}, {b})", f"join({b}, {a})"), parent=source, within=True,
            unit=UNIT, lesson_id=lesson, instruction=f"lead with {b} before {a}")
        lesson, = result["lesson_ids"]
    code = "def offer(item, price):\n    prepare(item)\n    join(price, item)\n    finish()\n"
    expected = code.replace("join(price, item)", "join(item, price)")
    result, order = complete(world, code, expected, phrase="lead with ? before ?", lines=((2, 3),))
    if not vary:
        # Both examples were in pick. Supply a contrast before
        # expecting this to transfer to another method.
        assert not order and not result["patch"] and result["pattern"] == "no_word"
        return
    assert result["instruction"] == "lead with item before price"
    assert result["patch"] and order[-1] == expected


def test_trace_on_the_right_line_in_the_wrong_file_is_withheld(world):
    def check(path, source):
        return dict(sources={path: sha256(source.encode()).hexdigest()}, suite_sha256="1" * 64,
                    passed=[], failed=["bad"])

    def sample(path, source):
        return check(path, source), [dict(path="other.py", check="bad", lines=[4])]

    reply = world.complete_working_edit(FILE, BEFORE, ASK, checker=check, coverage=sample, within=True)
    assert not reply["patch"] and reply["completion"]["status"] == "inconsistent_trace"


def test_two_identical_calls_in_one_method_cannot_share_a_trace(world):
    text = BEFORE.replace("entry.badge.flash()", "entry.badge.flash()\n    entry.badge.flash()")
    r, runs = complete(world, text, lines=((4,),))
    assert not r["patch"] and set(runs) == {text}


def teach_defaults(w):
    lesson = None
    for name, arg in (("render", "style"), ("invoke", "action")):
        code = f"def {name}(value, {arg}=False):\n    return value\n"
        shown = w.preview_working_edits(FILE, code.replace("=False", "=None"), parent=code, unit="parameters/*",
                                         within=True, lesson_id=lesson, instruction=f"unset {arg}")
        lesson, = shown["lesson_ids"]
    assert shown["pattern"] == "supported"


@pytest.fixture
def defaults():
    with closing(WorldAdapter(seeds=())) as w:
        teach_defaults(w)
        yield w


METHODS = ("class Handler:\n"
           "    def read(self, value, mode=False):\n"
           "        return value + mode\n"
           "class Parser:\n"
           "    def read(self, value, missing=False):\n"
           "        return missing if value is None else value\n")


def test_parameter_lesson_needs_the_exact_method_body(defaults):
    target = METHODS.replace("missing=False", "missing=None")
    chosen, calls = complete(defaults, METHODS, target, "unset ?", lines=((6,), (3, 6)))
    assert chosen["instruction"] == "unset missing" and chosen["changed"] == [5]
    assert chosen["completion"]["location"]["owner"] == ("read", 5)
    assert calls == [METHODS, METHODS, METHODS, target, METHODS, target]
    blocked, calls = complete(defaults, METHODS, target, "unset ?", lines=((3,), (6,)))
    assert blocked["pattern"] == "no_coverage" and calls == [METHODS, METHODS]
    tied, calls = complete(defaults, METHODS, target, "unset ?", lines=((3, 6),))
    assert tied["pattern"] == "ambiguous_region" and calls == [METHODS, METHODS]


@pytest.mark.parametrize("text,lines", [
    ("def get(value, mode=False):\n    def inner():\n        return value\n    return inner\n", (3,)),
    ("def get(value, mode=False):\n    return lambda: value\n", (2,)),
    ("def get(value, mode=False): return value\n", (1,)),
    ("def get(value, mode=False):\n    return value\n", (1,)),
    ("def get(value, mode=False):\n    return value\n", ()),
    ("def get(value, mode=False):\n    return value\n\nget(None)\n", (4,)),
])
def test_header_only_shared_or_nested_line_cannot_authorise_a_parameter(defaults, text, lines):
    result, calls = complete(defaults, text, text.replace("False", "None"), "unset ?", lines=(lines,))
    assert not result["patch"] and result["pattern"] == "no_coverage" and calls == [text, text]


def test_an_intervening_change_to_the_compiler_line_map_stops_selection(defaults):
    def alter(turn, report):
        if turn == 2:
            cue, = [n for n in defaults.s.nodes("BindingUtterance")
                    if defaults.s.node(n)["attrs"].get("word_phase") == "planned"]
            defaults.s.set_attr(cue, "line_tables", {FILE: {"3": [("read", 5)]}})

    target = METHODS.replace("missing=False", "missing=None")
    answer, calls = complete(defaults, METHODS, target, "unset ?", lines=((3,),), disturb=alter)
    assert not answer["patch"] and answer["pattern"] == "stale" and calls == [METHODS, METHODS]


def test_parameter_coverage_cannot_replace_a_visit_to_an_unrelated_statement(world):
    for lines in [((2,),), ((5,),), ((4,), (2, 5))]:
        result, calls = complete(world, lines=lines)
        assert not result["patch"] and calls == [BEFORE, BEFORE]


def test_signature_on_a_failure_body_after_cli_restart(tmp_path, defaults):
    state = tmp_path / "state"
    defaults.save(state)
    project = tmp_path / "repo"
    project.mkdir()
    (project / FILE).write_text(METHODS)
    tests = tmp_path / "test_parse.py"
    prefix = """import unittest
from notify import Parser

class Read(unittest.TestCase):
    def test_explicit(self):
        self.assertIs(Parser().read(None, False), False)

    def test_missing(self):
        self.assertIsNone(Parser().read(None"""
    options = [sys.executable, "-m", "scripts.ocelot_code", "--root", project, "--file", FILE,
               "--test-edits", tests, "--load-session", state, "--trial-budget", "6", "--json", "--explain"]

    def run(*args):
        r = subprocess.run([*options, *args], capture_output=True, text=True, timeout=60)
        assert r.returncode in (0, 2) and r.stdout, r.stderr
        assert (project / FILE).read_text() == METHODS
        return json.loads(r.stdout), r.stderr

    tests.write_text(prefix + "))\n")
    for args in (("--compare-lessons",), ("--ask-edit", "unset ?", "--infer-word", "--within")):
        selected, why = run(*args)
        assert selected["changed"] == [5] and selected["instruction"] == "unset missing"
        assert "Parameter list · notify.py:5" in why and "Check which callers rely on the default" in why
        assert '+    def read(self, value, missing=None):' in selected["patch"]
        unavailable, _ = run(*args, "--require-frame")
        assert not unavailable["patch"]
    # Same coverage with a supplied argument. Neither proposal fixes the failure.
    tests.write_text(prefix + ", False))\n")
    refused, _ = run("--compare-lessons")
    assert refused["pattern"] == "no_match" and refused["lesson_comparison"]["runs"] == 6


OTHER = BEFORE.replace("post", "ship").replace("entry", "item").replace("badge", "tag")
CHANGED = AFTER.replace("post", "ship").replace("entry", "item").replace("badge", "tag")
BOTH = BEFORE + OTHER
FIRST, SECOND = AFTER + OTHER, BEFORE + CHANGED


def test_reached_instructions_that_start_the_same_can_be_compared_after_reload(world, tmp_path):
    world.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as w:
        reply, calls = complete(w, BOTH, SECOND, lines=((4, 9), (9, 4)), budget=10, bindings=True)
        assert reply["instruction"] == "only flash if tag on item" and reply["patch"]
        assert reply["completion"]["upper_bound"] == 10
        assert list(reply["completion"]["location"]["lines"]) == [9]
        assert calls == [BOTH, BOTH, BOTH, FIRST, BOTH, SECOND, BOTH, SECOND, BOTH, FIRST]


def test_reached_instructions_share_a_budget_and_do_not_break_ties(world):
    args = dict(before=BOTH, lines=((4, 9),), bindings=True)
    with pytest.raises(ValueError, match="trial budget"):
        complete(world, expected=FIRST, **args)
    reply, calls = complete(world, expected=FIRST, budget=9, **args)
    assert reply["pattern"] == "over_budget" and not reply["patch"] and calls == [BOTH, BOTH]
    assert reply["completion"]["upper_bound"] == 10
    tied, calls = complete(world, expected={FIRST, SECOND}, budget=10, **args)
    assert tied["pattern"] == "ambiguous" and not tied["patch"]
    assert len(calls) == 10 and calls.count(FIRST) == calls.count(SECOND) == 2


def test_reached_instructions_must_be_distinct_and_fit_every_failure(world):
    text = BEFORE + BEFORE.replace("post", "ship")
    for visits, status in [(((4, 9),), "ambiguous_region"), (((4,), (9,)), "no_coverage")]:
        result, calls = complete(world, text, lines=visits, budget=10, bindings=True)
        assert result["pattern"] == status and not result["patch"] and calls == [text, text]
    reply, calls = complete(world, text, AFTER + text[len(BEFORE):], lines=((4, 9), (4,)), budget=6, bindings=True)
    assert reply["patch"] and len(calls) == 6
    assert all(candidate.endswith(text[len(BEFORE):]) for candidate in calls)


def test_reached_instructions_cannot_leak_into_an_unvisited_statement(world):
    extra = OTHER.replace("ship", "skip")
    result, calls = complete(world, BOTH + extra, SECOND + extra, lines=((4, 9),), budget=10, bindings=True)
    assert result["patch"] and result["windows"] == [dict(line=7, column=5, first=9, last=9)]
    assert len(calls) == 10 and all(s.endswith(extra) for s in calls)
    assert calls.count(FIRST + extra) == calls.count(SECOND + extra) == 2


def test_reached_instructions_must_all_fit_before_testing_any(world):
    before = "".join(BEFORE.replace("post", f"send{i}").replace("badge", f"field{i}") for i in range(9))
    reply, calls = complete(world, before, lines=(range(4, 45, 5),), budget=256, bindings=True)
    assert reply["pattern"] == "too_many_regions" and not reply["patch"] and calls == [before, before]


def test_changed_window_on_the_second_instruction_blocks_selection(world):
    def disturb(i, report):
        if i == 10:
            chosen = next(n for n in world.s.nodes("BindingRequest")
                          if (world.s.node(n)["attrs"].get("effect") or {}).get("status") == "selected")
            world.s.set_attr(chosen, "windows", [])

    result, calls = complete(world, BOTH, SECOND, lines=((4, 9),), budget=10, bindings=True, disturb=disturb)
    assert result["pattern"] == "inconsistent" and not result["patch"] and len(calls) == 10


def test_cli_uses_a_budget_to_compare_observed_calls_without_editing_either_file(world, tmp_path):
    root = tmp_path / "work"
    root.mkdir()
    file, tests, state = root / FILE, tmp_path / "check.py", tmp_path / "state"
    world.save(state)
    first = BEFORE.replace("greet()", "pass").replace("done()", "return True")
    text = first + first.replace("post", "ship").replace("badge", "tag")
    file.write_text(text)
    tests.write_text("""import unittest
from types import SimpleNamespace
from notify import post, ship


class Example(unittest.TestCase):
    def test_optional(self):
        events = []
        post(SimpleNamespace(badge=SimpleNamespace(flash=lambda: events.append(1))))
        self.assertTrue(ship(SimpleNamespace(tag=None)))
        self.assertEqual(events, [1])
""")
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE,
            "--load-session", state, "--test-edits", tests, "--json", "--explain", "--trial-budget", "10"]
    for method in (["--within", "--ask-edit", ASK, "--infer-word"], ["--compare-lessons"]):
        completed = subprocess.run([*args, *method, "--compare-bindings"], capture_output=True, text=True, timeout=90)
        assert completed.returncode == 0, completed.stderr
        proposal = json.loads(completed.stdout)
        assert proposal["instruction"] == "only flash if tag on entry"
        assert proposal.get("lesson_comparison", proposal["completion"])["runs"] == 10
        assert proposal["changed"] == [7]  # start of the containing body
        assert proposal["windows"] == [dict(line=7, column=5, first=9, last=9)]
        assert proposal["completion"]["location"]["lines"] == [9]
        assert "if entry.tag:" in proposal["patch"] and file.read_text() == text
