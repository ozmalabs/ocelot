"""Let a reproducible test outcome identify a taught operation."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer
from evaluation.repository_coding.compare_lessons import teach, teach_call, teach_guard
from substrate.world_adapter import WorldAdapter

FILE = "announce.py"
SOURCE = "def send(entry):\n    begin()\n    entry.badge.flash()\n    finish()\n"
GUARD = SOURCE.replace("entry.badge.flash()", "if entry.badge:\n        entry.badge.flash()")
CLEAR = SOURCE.replace("entry.badge.flash()", "entry.badge = None")
RETURN = SOURCE.replace("entry.badge.flash()", "if entry.badge is None:\n        return\n    entry.badge.flash()")


def pin(text):
    return sha256(text.encode()).hexdigest()


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as w:
        teach(w)
        yield w


def run(w, works, *, source=SOURCE, lines=(3,), budget=18, intervene=None, bindings=False):
    calls, traces = [], []

    def check(path, candidate):
        assert path == FILE
        calls.append(candidate)
        ok = candidate in works
        row = dict(sources={path: pin(candidate)}, suite_sha256="4" * 64,
                   passed=["preserve", "change"] if ok else ["preserve"], failed=[] if ok else ["change"])
        if intervene:
            intervene(len(calls), row)
        return row

    def trace(path, original):
        assert original == source
        traces.append(original)
        return check(path, original), [dict(path=path, lines=list(lines), check="change")]

    result = w.compare_working_lessons(FILE, source, checker=check, coverage=trace, trial_budget=budget,
                                       compare_bindings=bindings)
    assert len(calls) == result["lesson_comparison"]["runs"] <= budget
    assert len(traces) == (2 if calls else 0)
    return result, calls


@pytest.mark.parametrize("target", [GUARD, CLEAR, RETURN])
def test_only_the_distinguishing_check_decides_which_operation_to_use(agent, target):
    result, calls = run(agent, [target])
    assert len(calls) == 14 and all(calls.count(text) == 2 for text in (GUARD, CLEAR, RETURN))
    assert result["patch"] and result["after"] == pin(target)
    report = result["lesson_comparison"]
    assert report["eligible"] == report["total"] == 4 and report["distinct"] == 1
    assert report["alternatives"][report["chosen"]]["instruction"] == result["instruction"]
    assert result["completion"]["status"] == "selected"
    assert result["comparison"]["fixed"] and "eligible" not in result["comparison"]


def test_ambiguity_survives_a_restart_and_an_unrelated_preview(agent, tmp_path):
    pending, calls = run(agent, [GUARD, CLEAR])
    assert pending["pattern"] == "ambiguous" and not pending["patch"]
    assert pending["lesson_comparison"]["distinct"] == 2
    agent.save(tmp_path / "first")
    with closing(WorldAdapter.load(tmp_path / "first")) as w:
        selected, _ = run(w, [GUARD])
        assert selected["after"] == pin(GUARD)
        still, again = run(w, [GUARD, CLEAR])
        assert not still["patch"] and still["pattern"] == "ambiguous" and again == calls


@pytest.mark.parametrize("works,reason", [([], "no_match"), ([SOURCE], "already_satisfied")])
def test_no_supported_change_or_already_passing(agent, works, reason):
    result, _ = run(agent, works)
    assert not result["patch"] and result["pattern"] == reason


def test_do_not_begin_a_partial_comparison(agent):
    refused, calls = run(agent, [GUARD], budget=17)
    assert not calls and refused["pattern"] == "over_budget" and not refused["patch"]
    assert refused["lesson_comparison"]["upper_bound"] == 18
    for invalid in (True, -1, 1, 257):
        with pytest.raises(ValueError, match="budget"):
            run(agent, [], budget=invalid)


def test_a_theory_with_no_supported_regions_is_not_a_repair():
    with closing(WorldAdapter(seeds=())) as w:
        for first in (True, False):
            if not first:
                # The output word cannot be determined from the input.
                lesson = None
                for before, after in (("book", "stamp"), ("table", "drink")):
                    text = f"def do_{before}(x):\n    greet()\n    {before}(x)\n    finish()\n"
                    demo = w.preview_working_edits(
                        FILE, text.replace(f"    {before}", f"    {after}"), parent=text, lesson_id=lesson,
                        unit="function_definition.body/*", within=True, instruction=f"call {after} for {before}")
                    lesson, = demo["lesson_ids"]
            result, calls = run(w, [GUARD])
            assert result["pattern"] == "no_lessons" and not calls and not result["patch"]
            assert result["lesson_comparison"]["total"] == int(not first)
            if not first:
                assert result["lesson_comparison"]["excluded"][0]["reason"] == "missing_input"


def test_evidence_is_about_distinct_patches_not_the_number_of_lessons():
    with closing(WorldAdapter(seeds=())) as w:
        teach_guard(w)
        teach_call(w, "condition", "if {obj}.{field}:\n        {call}")
        reply, calls = run(w, [GUARD], budget=10)
        assert reply["after"] == pin(GUARD) and reply["lesson_comparison"]["distinct"] == 1
        assert len(calls) == 10 and calls.count(GUARD) == 4


def test_two_different_operations_with_the_same_words_need_a_distinct_instruction():
    with closing(WorldAdapter(seeds=())) as w:
        teach_guard(w)
        teach_call(w, "guard", "{obj}.{field} = None")
        reply, calls = run(w, [GUARD])
        assert reply["pattern"] == "ambiguous_instruction" and not calls and not reply["patch"]


def test_unresolved_checks_cannot_turn_into_negative_votes(agent):
    def interfere(turn, report):
        if turn == 2:
            report["suite_sha256"] = "8" * 64

    blocked, measured = run(agent, [GUARD], intervene=interfere)
    assert not blocked["patch"] and blocked["pattern"] == "inconsistent"
    assert measured == [SOURCE, SOURCE]


@pytest.mark.parametrize("change", ["receipt", "render", "baseline", "instruction", "root", "withdraw"])
def test_a_later_measurement_cannot_use_an_amended_first_comparison(agent, change):
    def interfere(turn, _):
        if turn != 8:
            return
        earlier = next(n for n in agent.s.nodes("BindingUtterance")
                       if (agent.s.node(n)["attrs"].get("completion") or {}).get("status") == "selected")
        attrs = agent.s.node(earlier)["attrs"]
        if change == "receipt":
            agent.s.set_attr(attrs["attempts"][0], "receipt", ["amended"])
        elif change == "render":
            agent.s.set_attr(attrs["attempts"][0], "rendered", {"after": []})
        elif change == "baseline":
            trial, = agent.inner.neighbours(attrs["attempts"][0], "checks_effect")
            original = agent.s.node(trial)["attrs"]["original"]
            agent.s.set_attr(trial, "original", dict(original, failed=["different"]))
        elif change == "instruction":
            agent.s.set_attr(earlier, "completion", dict(attrs["completion"], chosen=None))
        elif change == "root":
            agent.s.set_attr(attrs["comparison"], "budget", 5)
        else:
            practice, = attrs["matches"]
            example = next(n for n in agent.s.nodes("BindingExample")
                           if agent.inner.has_edge(practice, "binding_example", n))
            assert binding_transfer.withdraw(agent, practice, example)

    blocked, _ = run(agent, [CLEAR], intervene=interfere)
    assert not blocked["patch"] and blocked["pattern"] in ("stale", "inconsistent")


def test_cli_selects_a_different_operation_with_no_source_address_or_instruction(tmp_path, agent):
    root = tmp_path / "work"
    root.mkdir()
    source = root / FILE
    code = """events = []


def join(worker, job):
    events.append((worker, job))


def assign(job, worker):
    events.clear()
    join(job, worker)
    return events[-1]
"""
    source.write_text(code)
    lesson, outcome = tmp_path / "taught", tmp_path / "result"
    agent.save(lesson)
    suite = tmp_path / "test_job.py"
    suite.write_text("""import unittest
from announce import assign


class Order(unittest.TestCase):
    def test_operation(self):
        self.assertEqual(assign("open", "mika"), ("mika", "open"))

    def test_same(self):
        self.assertEqual(assign("check", "check"), ("check", "check"))
""")
    common = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", source.name,
              "--compare-lessons", "--load-session", lesson, "--explain", "--json"]
    rejected = subprocess.run(common, capture_output=True, text=True, timeout=60)
    assert rejected.returncode == 2 and "--test-edits" in rejected.stderr
    cmd = [*common, "--save-session", outcome, "--test-edits", suite, "--trial-budget", "18"]
    completed = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    assert completed.returncode == 0, completed.stderr
    reply = json.loads(completed.stdout)
    assert reply["after"] == pin(code.replace("    join(job, worker)", "    join(worker, job)"))
    assert reply["lesson_comparison"]["runs"] == 6 and reply["instruction"] == "lead with worker before job"
    assert "Eligible lessons 4 of 4" in completed.stderr
    assert "Confirmed checks" in completed.stderr and len(reply["comparison"]["fixed"]) == 1
    assert source.read_text() == code
    with closing(WorldAdapter.load(outcome)) as again:
        survey = NodeID(reply["lesson_comparison"]["request_id"])
        assert again.s.node(survey)["attrs"]["outcome"]["status"] == "selected"


def test_after_loss_the_same_receipt_can_be_reconstructed_from_intact_inputs(agent):
    saved = []

    def clear(turn, _):
        if turn == 8:
            first = next(n for n in agent.s.nodes("BindingUtterance")
                         if (agent.s.node(n)["attrs"].get("completion") or {}).get("status") == "selected")
            request = agent.s.node(first)["attrs"]["attempts"][0]
            saved.append((request, agent.s.node(request)["attrs"]["receipt"]))
            agent.s.set_attr(request, "receipt", None)

    answer, _ = run(agent, [CLEAR], intervene=clear)
    (request, expected), = saved
    assert agent.s.node(request)["attrs"]["receipt"] == expected
    assert answer["patch"] and answer["after"] == pin(CLEAR)


BILL = ('def price(item):\n    return item["old"] + item.estimate\n'
        'def list_fields(item):\n    return item["current"], item.invoice\n')
KEY = BILL.replace('item["old"]', 'item["current"]')
FIELD = BILL.replace("item.estimate", "item.invoice")


def teach_substitution(w, field):
    lesson = None
    for obj, old, new, start in (("thing", "before", "after", "a = "),
                                 ("bag", "other", "next", "def f(bag):\n    return ")):
        def example(word):
            return start + (f"{obj}.{word}" if field else f'{obj}["{word}"]') + "\n"

        instruction = f"pick {new} over {old} on {obj}" if field else f"show {obj} {old} as {new}"
        result = w.preview_working_edits("lesson.py", example(new), parent=example(old),
                                         unit="auto" if lesson is None else None,
                                         lesson_id=lesson, instruction=instruction)
        lesson, = result["lesson_ids"]
    assert result["pattern"] == "supported"


@pytest.fixture
def operations():
    with closing(WorldAdapter(seeds=())) as w:
        teach_substitution(w, True)
        teach_substitution(w, False)
        yield w


@pytest.mark.parametrize("accepted,verdict,phrase", [
    ([KEY], "selected", "show item old as current"),
    ([FIELD], "selected", "pick invoice over estimate on item"),
    ([KEY, FIELD], "ambiguous", None),
    ([], "no_match", None),
])
def test_compare_bindings_without_an_instruction_after_restart(operations, tmp_path, accepted, verdict, phrase):
    operations.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as agent:
        reply, calls = run(agent, accepted, source=BILL, lines=(2,), budget=10, bindings=True)
        details = reply["lesson_comparison"]
        assert details["status"] == verdict and details["eligible"] == 2
        assert reply.get("instruction") == phrase and bool(reply["patch"]) == bool(phrase)
        assert details["upper_bound"] == len(calls) == 10
        assert calls.count(KEY) == calls.count(FIELD) == 2
        assert calls[:2] == [BILL, BILL] and calls.count(BILL) == 6
        assert [slot["runs"] for slot in details["planned"]] == [4, 4]


def test_compare_bindings_requires_capacity_for_all_lessons_before_edits(operations):
    default, calls = run(operations, [FIELD], source=BILL, lines=(2,), budget=10)
    assert not calls and default["pattern"] == "no_lessons"
    refused, calls = run(operations, [FIELD], source=BILL, lines=(2,), budget=9, bindings=True)
    assert not refused["patch"] and refused["pattern"] == "over_budget" and calls == [BILL, BILL]
    assert refused["lesson_comparison"]["upper_bound"] == 10


def test_a_large_vocabulary_in_another_lesson_blocks_an_easy_match(operations):
    source = BILL + 'def options(item):\n    return item.carry, item.cost, item.tax, item.total\n'
    wanted = source.replace('["old"]', '["current"]')
    refused, calls = run(operations, [wanted], source=source, lines=(2,), budget=256, bindings=True)
    details = refused["lesson_comparison"]
    assert not refused["patch"] and refused["pattern"] == "incomplete" and calls == [source, source]
    assert {r["status"] for r in details["planned"]} == {"compare", "too_many_words"}
    assert details["upper_bound"] is None and not details["alternatives"]


def test_an_unused_lesson_does_not_consume_an_edited_run(operations):
    source = 'def read(item):\n    return item["prior"]\ndef spare(item):\n    return item["tax"]\n'
    target = source.replace("prior", "tax")
    answer, calls = run(operations, [target], source=source, lines=(2,), budget=6, bindings=True)
    assert answer["patch"] and answer["instruction"] == "show item prior as tax"
    assert len(calls) == answer["lesson_comparison"]["upper_bound"] == 6


def test_two_and_three_words_share_the_same_reservation(operations):
    lesson = None
    for a, b in [("title", "price"), ("age", "name")]:
        before = f'first = bag["{a}"]\n'
        result = operations.preview_working_edits(
            "lesson.py", before.replace(a, b), parent=before, lesson_id=lesson, unit="subscript/*",
            instruction=f"switch {a} with {b}")
        lesson, = result["lesson_ids"]
    assert result["pattern"] == "supported"
    source = 'amount = bag["old"]\ngood = bag["new"]\n'
    target = source.replace("old", "new")
    result, calls = run(operations, [target], source=source, lines=(1,), budget=10, bindings=True)
    summary = result["lesson_comparison"]
    assert summary["eligible"] == 3 and len(calls) == 10 and summary["distinct"] == 1
    assert result["patch"] and sum(x["status"] == "selected" for x in summary["alternatives"]) == 2


@pytest.mark.parametrize("rule", ["binding_offer_lessons", "binding_locate_lesson_files",
                                  "binding_reserve_lesson_checks", "binding_compare_lessons"])
def test_no_python_fallback_for_joint_comparisons(operations, rule):
    assert operations.inner.remove_rule(operations.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="graph did not finish"):
        run(operations, [FIELD], source=BILL, lines=(2,), budget=10, bindings=True)


@pytest.mark.parametrize("change", ["reservation", "template", "receipt", "context", "budget", "teaching"])
def test_a_later_operation_cannot_hide_a_changed_receipt_or_plan(operations, change):
    def corrupt(turn, report):
        if turn != 8:
            return
        node, = (n for n in operations.s.nodes("BindingComparison")
                 if operations.s.node(n)["attrs"].get("phase") == "located")
        root = operations.s.node(node)["attrs"]
        first, second = root["prepared"]
        earlier = operations.s.node(first)["attrs"]
        if change == "reservation":
            operations.s.set_attr(node, "reservation", dict(root["reservation"], cost=6))
        elif change == "template":
            operations.s.set_attr(node, "prepared", [second, first])
        elif change == "receipt":
            operations.s.set_attr(earlier["attempts"][0], "receipt", ["changed"])
        elif change == "context":
            operations.s.set_attr(first, "word_context", False)
        elif change == "budget":
            operations.s.set_attr(node, "budget", 9)
        else:
            lesson, = earlier["matches"]
            example = next(iter(operations.inner.neighbours(lesson, "binding_example")))
            operations.s.set_attr(example, "isolate", True)

    answer, calls = run(operations, [FIELD], source=BILL, lines=(2,), budget=10, bindings=True, intervene=corrupt)
    assert not answer["patch"] and answer["pattern"] in {"stale", "inconsistent"} and 8 <= len(calls) <= 10


@pytest.mark.parametrize("reverse", [False, True])
def test_reached_statement_and_field_lesson_compete_on_the_same_line(reverse):
    extra = "def spare(entry):\n    return entry.card\n"
    source = SOURCE + extra
    guarded = GUARD + extra
    changed = source.replace("entry.badge", "entry.card")
    with closing(WorldAdapter(seeds=())) as agent:
        teachers = [teach_guard, lambda w: teach_substitution(w, True)]
        for teacher in (reversed(teachers) if reverse else teachers):
            teacher(agent)
        for goals, phrase in [([guarded], "guard entry badge flash"), ([changed], "pick card over badge on entry"),
                              ([guarded, changed], None)]:
            result, checks = run(agent, goals, source=source, lines=(3,), budget=10, bindings=True)
            assert result.get("instruction") == phrase and bool(result["patch"]) == bool(phrase)
            assert checks.count(changed) == checks.count(guarded) == 2 and len(checks) == 10


def test_real_suite_can_choose_between_guard_and_substitution_on_one_line(tmp_path):
    state = tmp_path / "lessons"
    with closing(WorldAdapter(seeds=())) as student:
        teach_guard(student)
        teach_substitution(student, True)
        student.save(state)
    root = tmp_path / "repo"
    root.mkdir()
    source = ('def begin(): pass\ndef finish(): pass\n' + SOURCE +
              'def spare(entry):\n    return entry.card\n')
    (root / FILE).write_text(source)
    suite = tmp_path / "test_send.py"
    common = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE, "--load-session", state,
              "--compare-lessons", "--compare-bindings", "--test-edits", suite, "--json", "--explain"]
    bad = subprocess.run(common, capture_output=True, text=True, timeout=60)
    assert bad.returncode == 2 and "--trial-budget" in bad.stderr

    def ask(check, budget=10, *extra):
        suite.write_text("""import unittest
from types import SimpleNamespace
from announce import send

class TestNotification(unittest.TestCase):
    def test_notify(self):
        events = []
        backup = SimpleNamespace(flash=lambda: events.append("card"))
        send(SimpleNamespace(badge=None, card=backup))
        """ + check + "\n")
        result = subprocess.run([*common, "--trial-budget", str(budget), *extra], capture_output=True,
                                text=True, timeout=60)
        assert result.returncode in (0, 2) and result.stdout, result.stderr
        assert (root / FILE).read_text() == source
        return json.loads(result.stdout), result.stderr

    blocked, why = ask("pass", 9)
    assert blocked["pattern"] == "over_budget" and "budget of 10" in why
    assert blocked["lesson_comparison"]["runs"] == 2 and not blocked["patch"]
    tied, _ = ask("pass")
    assert not tied["patch"] and tied["pattern"] == "ambiguous"
    guarded, _ = ask("self.assertEqual(events, [])")
    assert guarded["instruction"] == "guard entry badge flash" and "+    if entry.badge:" in guarded["patch"]
    changed, why = ask("self.assertEqual(events, ['card'])", 10, "--require-frame")
    assert changed["instruction"] == "pick card over badge on entry" and "+    entry.card.flash()" in changed["patch"]
    assert "Reached statement · announce.py:5" in why and changed["lesson_comparison"]["runs"] == 10


def test_full_cost_of_several_reached_instructions_on_each_lesson(agent):
    extra = SOURCE.replace("send", "deliver").replace("badge", "letter")
    source, target = SOURCE + extra, GUARD + extra
    # The three treatments of a call each have two eligible sites.
    # The argument reversal has none.
    def compare(budget):
        return run(agent, [target], source=source, lines=(3, 7), budget=budget, bindings=True)

    low, checks = compare(25)
    assert low["pattern"] == "over_budget" and not low["patch"] and checks == [source, source]
    assert low["lesson_comparison"]["upper_bound"] == 26
    chosen, checks = compare(26)
    assert chosen["instruction"] == "guard entry badge flash" and chosen["patch"]
    assert len(checks) == 26 and checks.count(target) == 2
    assert sorted(a["runs"] for a in chosen["lesson_comparison"]["planned"]) == [0, 8, 8, 8]
