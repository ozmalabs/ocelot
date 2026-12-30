"""One missing word in a learned instruction. Observe other uses before measuring."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains import binding_transfer
from substrate.world_adapter import WorldAdapter


FILE = "catalog.py"
PHRASE = "show item previous via ?"


def instruction(obj, a, b):
    return f"show {obj} {a} via {b}"


def teach(world, *, varied=True):
    lesson = None
    for obj, old, new in (("row", "before", "after"), ("entry", "left", "right")):
        prefix = "sample = " if varied and obj == "row" else f"def read({obj}):\n    return "
        trial = world.preview_working_edits(
            "other.py", f'{prefix}{obj}["{new}"]\n', parent=f'{prefix}{obj}["{old}"]\n',
            lesson_id=lesson, unit="subscript/*", instruction=instruction(obj, old, new))
        lesson, = trial["lesson_ids"]
    assert trial["pattern"] == "supported"
    return lesson


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as student:
        teach(student)
        yield student


def catalog(*values, words=("label", "price", "stock"), other="ignored"):
    functions = "".join(f'def get{i}(item):\n    return item["{key}"]\n' for i, key in enumerate(values))
    fields = ", ".join(f'item["{key}"]' for key in words)
    return functions + f'def other(item, extra):\n    return [{fields}], extra["{other}"]\n'


def measure(accept, calls, change=None):
    def check(name, source):
        assert name == FILE
        calls.append(source)
        ok = accept(source)
        report = dict(suite_sha256="1" * 64, sources={name: sha256(source.encode()).hexdigest()},
                      passed=["existing", "new"] if ok else ["existing"], failed=[] if ok else ["new"])
        if change:
            change(report)
        return report

    return check


def complete(world, accept, *, source=None, phrase=PHRASE, change=None):
    calls = []
    answer = world.complete_working_edit(FILE, source or catalog("previous"), phrase,
                                         checker=measure(accept, calls, change))
    return answer, calls


@pytest.mark.parametrize("word", ["label", "stock", "price"])
def test_a_test_can_distinguish_an_unknown_output_after_restart(world, tmp_path, word):
    world.save(tmp_path / "w")
    with closing(WorldAdapter.load(tmp_path / "w")) as student:
        result, calls = complete(student, lambda code: code == catalog(word))
    assert result["status"] == "preview" and result["instruction"] == PHRASE.replace("?", word)
    assert result["changed"] == [2] and f'+    return item["{word}"]' in result["patch"]
    assert result["comparison"]["status"] == "improved"
    info = result["completion"]
    assert info["runs"] == len(calls) == 12
    assert info["index"] == 4 and info["words"] == ["label", "price", "stock"]
    assert info["words"][info["chosen"]] == word and len(set(info["attempts"])) == 6
    assert calls[::2] == [catalog("previous")] * 6
    assert calls[1::2] == [catalog(w) for w in ["label", "price", "stock", "stock", "price", "label"]]


def test_repeated_vocabulary_does_not_vote_and_two_locations_can_be_needed(world):
    def make(*names):
        return catalog(*names, words=("label", "price", "label", "ignored"), other="unrelated")

    result, calls = complete(world, lambda code: code == make("price", "price"), source=make("previous", "previous"))
    assert result["status"] == "preview" and result["changed"] == [2, 4]
    assert result["completion"]["words"] == ["ignored", "label", "price"]
    assert len(calls) == 24 and calls[:4] == calls[-4:]
    assert make("price", "previous") in calls and make("previous", "price") in calls


def test_no_answer_when_a_word_is_ambiguous_or_only_appears_on_a_different_object(world):
    result, _ = complete(world, lambda source: source in (catalog("price"), catalog("stock")))
    assert result["pattern"] == "ambiguous" and not result["patch"]
    absent, calls = complete(world, lambda source: source == catalog("ignored"))
    assert absent["pattern"] == "no_match" and not absent["patch"] and catalog("ignored") not in calls
    same, calls = complete(world, lambda source: True)
    assert same["pattern"] == "already_satisfied" and not same["patch"] and set(calls) == {catalog("previous")}


def test_a_passing_word_cannot_hide_other_passing_locations(world):
    acceptable = {catalog("price", "previous"), catalog("previous", "price"), catalog("label", "label")}
    result, _ = complete(world, acceptable.__contains__, source=catalog("previous", "previous"))
    assert result["pattern"] == "ambiguous" and not result["patch"]
    assert result["completion"]["outcomes"] == ["selected", "ambiguous", "no_match"]


@pytest.mark.parametrize("words,expected", [
    (("a", "b", "c", "d", "e"), "too_many_words"),
    (("previous", "two words", "with-punctuation"), "no_word"),
])
def test_only_bounded_complete_sets_of_simple_words_may_be_tried(world, words, expected):
    result, calls = complete(world, lambda source: True, source=catalog("previous", words=words))
    assert not result["patch"] and not calls and result["pattern"] == expected
    assert not result["completion"]["words"] and result["completion"]["count"] == (5 if len(words) == 5 else 0)


def test_scope_question_about_another_object_is_preserved_even_if_a_different_word_works(world):
    before = catalog("previous", other="stock")
    result, calls = complete(world, lambda source: source == catalog("label", other="stock"), source=before)
    assert catalog("stock", other="stock") not in calls
    assert result["pattern"] == "incomplete" and not result["patch"]
    assert result["completion"]["outcomes"] == ["selected", "no_match", "review_scope"]


def test_no_permission_to_test_an_already_present_result_for_an_ordinary_instruction(world):
    calls = []
    result = world.preview_working_edits(FILE, catalog("previous"), instruction=PHRASE.replace("?", "label"),
                                         checker=measure(lambda code: code == catalog("label"), calls))
    assert result["checks"]["status"] == "review_scope" and not result["patch"]
    assert calls == [catalog("previous")]


def test_same_return_statement_twice_needs_guidance_in_a_new_scope():
    with closing(WorldAdapter(seeds=())) as student:
        teach(student, varied=False)
        answer, seen = complete(student, lambda source: source == catalog("price"))
        assert not answer["patch"] and set(seen) <= {catalog("previous")}


@pytest.mark.parametrize("words", ["show ? previous via label", "show item ? via label", "other item previous via ?"])
def test_gap_must_supply_the_output_of_a_known_edit(world, words):
    result, calls = complete(world, lambda source: True, phrase=words)
    assert not calls and result["pattern"] in ("unknown_instruction", "unsupported_word") and not result["patch"]


@pytest.mark.parametrize("words", ["show item previous via x", "show item previous via x?", "show ? previous via ?"])
def test_marker_is_one_separate_word(world, words):
    with pytest.raises(ValueError, match="missing word"):
        complete(world, lambda source: True, phrase=words)


@pytest.mark.parametrize("rule", ["binding_check_words", "binding_find_words", "binding_plan_placements",
                                  "binding_check_placements", "binding_readback"])
def test_removing_a_rule_cannot_publish_a_guess(world, rule):
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError):
        complete(world, lambda code: code == catalog("price"))


@pytest.mark.parametrize("fault", ["flaky", "changed_suite", "changed_names", "receipt", "pattern_edge", "instruction", "lesson"])
def test_all_alternatives_need_unchanged_evidence(world, fault):
    calls = []

    def corrupt(report):
        if fault == "changed_suite" and len(calls) in (3, 4, 9, 10):
            report["suite_sha256"] = "e" * 64
        if fault == "changed_names" and len(calls) in (3, 4, 9, 10):
            report["passed"][0] = "changed"
        if len(calls) != 12:
            return
        if fault == "flaky":
            report.update(failed=[], passed=["existing", "new"])
        if fault in ("receipt", "pattern_edge"):
            winner = next(n for n in world.s.nodes("BindingRequest")
                          if (world.s.node(n)["attrs"].get("effect") or {}).get("status") == "selected")
            if fault == "receipt":
                world.s.set_attr(winner, "receipt", ["changed"])
            else:
                pattern, = world.inner.neighbours(winner, "used_binding_pattern")
                world.s.remove_edge(winner, "used_binding_pattern", pattern)
        if fault in ("instruction", "lesson"):
            cue, = world.s.nodes("BindingUtterance")
            world.s.set_attr(cue, fault if fault == "instruction" else "matches", [])

    answer = world.complete_working_edit(FILE, catalog("previous"), PHRASE,
                                         checker=measure(lambda code: code == catalog("price"), calls, corrupt))
    assert answer["pattern"] in ("inconsistent", "stale") and not answer["patch"]


@pytest.mark.parametrize("withdraw", [False, True])
def test_interruptions_and_withdrawal_mid_comparison_do_not_finish_on_a_later_tick(world, withdraw):
    calls = []

    def stop(report):
        if len(calls) == 4:
            if withdraw:
                lesson, = world.s.nodes("BindingPractice")
                assert binding_transfer.withdraw(world, lesson, world.s.nodes("BindingExample")[-1])
            else:
                raise ValueError("stopped")

    with pytest.raises(ValueError):
        world.complete_working_edit(FILE, catalog("previous"), PHRASE,
                                    checker=measure(lambda code: code == catalog("price"), calls, stop))
    world.s.tick(max_steps=1024)
    cue, = world.s.nodes("BindingUtterance")
    assert not world.s.node(cue)["attrs"].get("completion")


def test_missing_evidence_cannot_override_a_counterexample(world, tmp_path):
    solved, _ = complete(world, lambda source: source == catalog("price"))
    suite = dict(suite_sha256="f" * 64)
    before = dict(suite, sources={FILE: solved["before"]}, passed=["further"], failed=[])
    after = dict(suite, sources={FILE: solved["after"]}, passed=[], failed=["further"])
    assert world.record_code_checks(solved["request_id"], parent=before, candidate=after)["regressed"] == ["further"]
    world.save(tmp_path / "w")
    with closing(WorldAdapter.load(tmp_path / "w")) as student:
        held, calls = complete(student, lambda source: source == catalog("price"))
        assert held["completion"]["runs"] == len(calls) == 12
        assert not held["patch"] and held["status"] == "needs_clarification"
        other, _ = complete(student, lambda source: source == catalog("stock"))
        assert other["instruction"] == PHRASE.replace("?", "stock") and other["patch"]


def test_one_marker_also_works_for_taught_calls_in_the_trusted_cli(tmp_path):
    original = "def score(xs):\n    return min(xs)\n\n\ndef profile(xs):\n    return max(xs), sum(xs)\n"
    source = tmp_path / "app"
    source.mkdir()
    file = source / "scores.py"
    file.write_text(original)
    state = tmp_path / "calls"
    with closing(WorldAdapter(seeds=())) as student:
        lesson = None
        for word, arg, goal in (("read", "item", "filter"), ("store", "x", "report")):
            prefix = "first = " if lesson is None else "def main(x):\n    return "
            trial = student.preview_working_edits(
                "demo.py", f"{prefix}{goal}({arg})\n", parent=f"{prefix}{word}({arg})\n",
                instruction=f"route {word} to {goal}", lesson_id=lesson, unit="auto" if lesson is None else None)
            lesson, = trial["lesson_ids"]
        student.save(state)
    suite = tmp_path / "test_scores.py"
    suite.write_text("""import unittest
from scores import score, profile


class Scores(unittest.TestCase):
    def test_winner(self):
        self.assertEqual(score([8, 3]), 8)

    def test_other(self):
        self.assertEqual(profile([6, 7]), (7, 13))
""")
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", source, "--file", file.name,
            "--load-session", state, "--ask-edit", "route min to ?", "--infer-word", "--explain", "--json"]

    def run(*options):
        return subprocess.run([*args, *options], capture_output=True, text=True, timeout=90)

    assert run().returncode != 0
    approved = run("--test-edits", suite)
    assert approved.returncode == 0, approved.stderr
    assert "route min to max" in approved.stderr and "8 suite runs" in approved.stderr
    result = json.loads(approved.stdout)
    assert result["completion"]["words"] == ["max", "sum"]
    assert "+    return max(xs)" in result["patch"] and result["comparison"]["fixed"]
    suite.write_text(suite.read_text().replace("score([8, 3]), 8", "score([8, 3]), 6"))
    missing = run("--test-edits", suite)
    assert missing.returncode == 2 and json.loads(missing.stdout)["pattern"] == "no_match"
    assert file.read_text() == original
