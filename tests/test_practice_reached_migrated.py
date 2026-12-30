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


def complete(w, before=BEFORE, expected=AFTER, phrase=ASK, *, lines=((4,),), budget=None, disturb=None):
    calls = []
    names = [f"example {i}" for i in range(len(lines))]

    def check(path, source):
        assert path == FILE
        calls.append(source)
        report = dict(sources={path: sha256(source.encode()).hexdigest()}, suite_sha256="1" * 64,
                      passed=["old", *names] if source == expected else ["old"],
                      failed=[] if source == expected else names.copy())
        if disturb:
            disturb(len(calls), report)
        return report

    def sample(path, source):
        assert source == before
        return check(path, source), [dict(check=name, path=path, lines=list(row))
                                     for name, row in zip(names, lines, strict=True)]

    result = w.complete_working_edit(FILE, before, phrase, checker=check, coverage=sample, within=True,
                                     trial_budget=budget)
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
