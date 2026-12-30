"""Missing words in a learned instruction. Observe other uses before measuring."""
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


BOTH = "show item ? via ?"


def locate(world, source, target, visits, *, change=None, phrase=BOTH, budget=None, same_context=False,
           compare_bindings=False, require_frame=False):
    tests, runs = [], []

    def check(path, code):
        tests.append(code)
        assert path == FILE
        ok = code in target if isinstance(target, set) else code == target
        return dict(sources={path: sha256(code.encode()).hexdigest()}, suite_sha256="c" * 64,
                    passed=["existing", *visits] if ok else ["existing"], failed=[] if ok else list(visits))

    def coverage(path, code):
        assert code == source
        parent = check(path, code)
        traces = [dict(check=name, path=path, lines=list(lines)) for name, lines in visits.items()]
        traces.append(dict(check="existing", path=path, lines=[2]))
        runs.append(1)
        if len(runs) == 2:
            traces.reverse()
            for row in traces:
                row["lines"].reverse()
        if change:
            change(len(runs), parent, traces)
        return parent, traces

    answer = world.complete_working_edit(FILE, source, phrase, checker=check, coverage=coverage, trial_budget=budget,
                                         same_context=same_context, compare_bindings=compare_bindings,
                                         require_frame=require_frame)
    assert answer["completion"]["runs"] == len(tests)
    return answer, tests


@pytest.mark.parametrize("lines", [[2], [4]])
def test_failure_can_reach_one_of_two_needed_changes(world, tmp_path, lines):
    world.save(tmp_path / "student")
    before = catalog("previous", "previous")
    with closing(WorldAdapter.load(tmp_path / "student")) as restored:
        answer, tests = locate(restored, before, catalog("price", "price"), {"one": lines, "two": [2, 6]})
    assert tests[:2] == [before] * 2 and len(tests) == 26
    assert answer["status"] == "preview" and answer["changed"] == [2, 4]
    assert answer["instruction"] == "show item previous via price"
    assert answer["completion"]["words"] == ["label", "price", "stock"]
    assert answer["completion"]["location"] == dict(word="previous", failed=2, lines=sorted({2, *lines}))


@pytest.mark.parametrize("visits,expected", [
    ({"one": [], "two": [2]}, "no_coverage"),
    ({"one": [2], "two": [4]}, "no_coverage"),
    ({"one": [4]}, "ambiguous_input"),
    ({"one": [4, 2]}, "ambiguous_input"),
    ({}, "already_satisfied"),
])
def test_a_single_input_word_must_explain_every_failure(world, visits, expected):
    answer, tests = locate(world, catalog("previous"), catalog("price"), visits)
    assert answer["pattern"] == expected and not answer["patch"]
    assert tests == [catalog("previous")] * 2
    if expected == "ambiguous_input":
        candidates = answer["completion"]["location"]["candidates"]
        assert candidates == sorted(["label", "price", "stock"] + (["previous"] if 2 in visits["one"] else []))


@pytest.mark.parametrize("fault", ["coverage", "suite", "source", "names", "path", "orphan", "duplicate", "missing",
                                  "lesson", "plan", "different_parent", "changed_result"])
def test_coverage_must_agree_across_reads_and_match_each_candidate_baseline(world, fault):
    def change(n, parent, traces):
        if fault == "coverage" and n == 2:
            traces[-1]["lines"] = [1, 2]
        if fault == "suite" and n == 2 or fault == "different_parent":
            parent["suite_sha256"] = "b" * 64
        if fault == "source":
            parent["sources"][FILE] = "b" * 64
        if fault == "names" and n == 2:
            parent["passed"] = ["else"]
        if fault == "changed_result" and n == 2:
            parent.update(passed=["existing", "one"], failed=[])
        if fault in ("path", "orphan", "duplicate", "missing"):
            row = next(t for t in traces if t["check"] == "one")
            if fault == "duplicate":
                traces.append(dict(row))
            elif fault == "missing":
                traces.remove(row)
            else:
                row["path" if fault == "path" else "check"] = "other"
        if n == 2 and fault in ("lesson", "plan"):
            cue, = world.s.nodes("BindingUtterance")
            if fault == "plan":
                world.s.set_attr(cue, "word_plan", {"status": "locate"})
            else:
                lesson, = world.s.nodes("BindingPractice")
                assert binding_transfer.withdraw(world, lesson, world.s.nodes("BindingExample")[-1])

    answer, calls = locate(world, catalog("previous"), catalog("price"), {"one": [2]}, change=change)
    expected = {"different_parent": "inconsistent", "lesson": "stale", "plan": "stale", "missing": "no_coverage"}
    assert not answer["patch"] and answer["pattern"] == expected.get(fault, "inconsistent_trace")
    assert len(calls) == (14 if fault == "different_parent" else 2)


def test_an_unreached_single_solution_cannot_account_for_a_failure_elsewhere(world):
    answer, _ = locate(world, catalog("previous", "previous"), catalog("previous", "price"), {"one": [2]})
    assert answer["pattern"] == "inconsistent" and not answer["patch"]


@pytest.mark.parametrize("lines", [[False], [0], [89], ["1"], [1] * 65537])
def test_reject_invalid_coverage_lines(world, lines):
    with pytest.raises(ValueError, match="bounded source lines"):
        locate(world, catalog("previous"), catalog("price"), {"one": lines})


def test_only_the_paired_change_in_the_lesson_can_be_inferred(world):
    source = catalog("previous")
    for phrase in ("show ? previous via ?", "show ? ? via price"):
        answer, calls = locate(world, source, catalog("price"), {"one": [2]}, phrase=phrase)
        assert not calls and not answer["patch"] and answer["pattern"] == "unsupported_word"
    source = catalog("previous", words=("a", "b", "c", "d", "e"))
    answer, calls = locate(world, source, catalog("price"), {"one": [2]})
    assert not calls and not answer["patch"] and answer["pattern"] == "too_many_words"


@pytest.mark.parametrize("limit", [None, 2, 49, 50, 256])
def test_no_prefix_search_when_several_input_words_explain_the_failure(world, limit):
    source = catalog("previous")
    answer, calls = locate(world, source, catalog("price"), {"one": [2, 4]}, budget=limit)
    info = answer["completion"]
    assert info["upper_bound"] == 50 and info["budget"] == limit
    if limit is None or limit < 50:
        assert answer["pattern"] == ("ambiguous_input" if limit is None else "over_budget")
        assert calls == [source] * 2 and not answer["patch"] and not info["attempts"]
    else:
        assert answer["status"] == "preview" and answer["changed"] == [2]
        assert info["location"] == dict(word="previous", failed=1, lines=[2])
        assert len(calls) == 50 and calls[3:26:2] == calls[27::2][::-1]
        assert len(set(zip(info["inputs"], info["words"]))) == len(info["outcomes"]) == 12
        assert info["inputs"][info["chosen"]] == "previous" and info["words"][info["chosen"]] == "price"


def test_a_full_comparison_can_cost_less_when_a_single_site_suffices(world):
    source = catalog("previous", "previous")
    answer, calls = locate(world, source, catalog("price", "previous"), {"one": [2]}, budget=26)
    assert answer["changed"] == [2] and answer["completion"]["upper_bound"] == 26
    assert len(calls) == 24
    held, calls = locate(world, source, catalog("price", "previous"), {"one": [2]}, budget=25)
    assert held["pattern"] == "over_budget" and not held["patch"] and calls == [source] * 2


@pytest.mark.parametrize("limit", [11, 12])
def test_a_known_input_counts_the_baselines_in_the_limit(world, limit):
    answer, calls = locate(world, catalog("previous"), catalog("price"), {"one": [2]}, phrase=PHRASE, budget=limit)
    assert answer["completion"]["upper_bound"] == 12
    if limit == 11:
        assert not answer["patch"] and not calls and answer["pattern"] == "over_budget"
    else:
        assert answer["changed"] == [2] and len(calls) == limit


def test_equally_successful_changes_to_different_inputs_require_guidance(world):
    accepted = {catalog("label"), catalog("previous", words=("label", "stock", "stock"))}
    answer, calls = locate(world, catalog("previous"), accepted, {"one": [2, 4]}, budget=50)
    assert len(calls) == 50 and not answer["patch"] and answer["pattern"] == "ambiguous"
    info = answer["completion"]
    assert {s for s, state in zip(info["inputs"], info["outcomes"]) if state == "selected"} == {"previous", "price"}


@pytest.mark.parametrize("limit", [-1, 0, True, 1, 30.5, 257, "24"])
def test_the_limit_must_be_an_integer_number_of_suite_runs(world, limit):
    with pytest.raises(ValueError, match="trial budget"):
        locate(world, catalog("previous"), catalog("price"), {"one": [2]}, budget=limit)


@pytest.mark.parametrize("fault", ["abort", "lesson", "budget", "result"])
def test_late_contradiction_or_interruption_in_another_direction_cannot_publish_a_word(world, fault):
    calls = []

    def change(report):
        if len(calls) != 50:
            return
        if fault == "abort":
            raise ValueError("stop now")
        if fault == "result":
            report.update(passed=["existing", "new"], failed=[])
        elif fault == "budget":
            cue, = world.s.nodes("BindingUtterance")
            world.s.set_attr(cue, "word_budget", 256)
        else:
            lesson, = world.s.nodes("BindingPractice")
            assert binding_transfer.withdraw(world, lesson, world.s.nodes("BindingExample")[-1])

    check = measure(lambda text: text == catalog("price"), calls, change)

    def run():
        return world.complete_working_edit(
            FILE, catalog("previous"), BOTH, checker=check, trial_budget=50,
            coverage=lambda p, t: (check(p, t), [dict(check="new", path=p, lines=[2, 4])]))

    if fault in ("abort", "lesson"):
        with pytest.raises(ValueError):
            run()
        world.s.tick(max_steps=1024)
        cue, = world.s.nodes("BindingUtterance")
        assert not world.s.node(cue)["attrs"].get("completion")
    else:
        answer = run()
        assert not answer["patch"] and answer["pattern"] in ("stale", "inconsistent")
    assert len(calls) == 50


def test_one_and_two_markers_for_taught_calls_in_the_trusted_cli(tmp_path):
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
    args[args.index("route min to ?")] = "route ? to ?"
    located = run("--test-edits", suite)
    assert located.returncode == 0, located.stderr
    result = json.loads(located.stdout)
    assert result["completion"]["location"] == dict(word="min", lines=[2], failed=1)
    assert "Input min" in located.stderr and "10 suite runs" in located.stderr
    assert "route min to max" in located.stderr and "+    return max(xs)" in result["patch"]
    suite.write_text(suite.read_text().replace("        self.assertEqual(score(",
                                               "        profile([2, 3])\n        self.assertEqual(score("))
    tied = run("--test-edits", suite)
    assert tied.returncode == 2 and "--trial-budget 26" in tied.stderr
    assert json.loads(tied.stdout)["completion"]["runs"] == 2
    approved = run("--test-edits", suite, "--trial-budget", "26")
    assert approved.returncode == 0, approved.stderr
    assert "min → max" in approved.stderr and "26 suite runs" in approved.stderr
    assert "Word pairs 6" in approved.stderr
    scoped = run("--test-edits", suite, "--trial-budget", "26", "--same-context")
    assert scoped.returncode == 0, scoped.stderr
    assert "Words in the demonstrated context · 3 of 3" in scoped.stderr
    assert json.loads(scoped.stdout)["completion"]["pool"] == dict(available=3, eligible=3)
    assert json.loads(approved.stdout)["changed"] == [2]
    assert file.read_text() == original
    suite.write_text(suite.read_text().replace("score([8, 3]), 8", "score([8, 3]), 6"))
    missing = run("--test-edits", suite, "--trial-budget", "26")
    assert missing.returncode == 2 and json.loads(missing.stdout)["pattern"] == "no_match"
    assert file.read_text() == original


@pytest.mark.parametrize("phrase,runs", [(PHRASE, 4), (BOTH, 6)])
def test_use_all_and_only_words_in_the_requested_context_after_reload(world, tmp_path, phrase, runs):
    source = ('item["a"] = item["previous"]\nitem["b"] = item["price"]\n'
              'item["c"] = item["price"]\nitem["d"] = item["price"]\n')
    target = source.replace("previous", "price")
    world.save(tmp_path / "reads")
    with closing(WorldAdapter.load(tmp_path / "reads")) as student:
        args = student, source, target, {"one": [1]}
        broad, calls = locate(*args, phrase=phrase, budget=256)
        assert broad["pattern"] == "too_many_words" and not calls
        narrow, calls = locate(*args, phrase=phrase, budget=runs, same_context=True)
    info = narrow["completion"]
    assert info["pool"] == dict(available=6 - (phrase == PHRASE), eligible=2 - (phrase == PHRASE))
    assert info["words"] == ["price"] and narrow["changed"] == [1]
    assert info["upper_bound"] == len(calls) == runs and set(calls) == {source, target}


def test_only_eligible_mentions_supply_input_evidence_but_existing_results_stay_visible(world):
    source = 'item["previous"] = 9\nold = item["previous"]\nitem["price"] = 9\ncost = item["price"]\n'
    target = source.replace('old = item["previous"]', 'old = item["price"]')
    answer, calls = locate(world, source, target, {"one": [1]}, same_context=True)
    assert answer["pattern"] == "no_coverage" and calls == [source, source]
    answer, calls = locate(world, source, target, {"one": [1, 2]}, same_context=True, budget=6)
    assert answer["changed"] == [2] and set(calls) == {source, target}
    assert answer["completion"]["location"]["lines"] == [2]
    assert answer["completion"]["upper_bound"] == 6


def test_narrowing_can_exclude_the_right_answer_and_is_optional(world):
    source = 'item["price"] = 0\nvalue = item["previous"]\n'
    args = world, source, source.replace("previous", "price"), {"one": [2]}
    narrow, calls = locate(*args, same_context=True)
    assert narrow["pattern"] == "no_word" and not calls
    assert narrow["completion"]["pool"] == dict(available=2, eligible=1)
    broad, _ = locate(*args)
    assert broad["changed"] == [2] and "pool" not in broad["completion"]


def test_call_arguments_and_immediate_calls_can_teach_different_roles(world):
    src = ('item["previous"] = 9\nvalue = item["previous"]\n'
           'print(item["price"])\nitem["other"]()\n(item["third"])()\n')
    target = src.replace('value = item["previous"]', 'value = item["price"]')
    broad, many = locate(world, src, target, {"one": [2]}, budget=26)
    narrow, few = locate(world, src, target, {"one": [2]}, budget=6, same_context=True)
    assert narrow["patch"] and narrow["patch"] == broad["patch"]
    assert narrow["completion"]["pool"] == dict(available=4, eligible=2)
    assert (len(many), len(few)) == (14, 6)


def test_a_changed_context_request_invalidates_the_measurements(world):
    def change(n, parent, visits):
        if n == 2:
            cue, = world.s.nodes("BindingUtterance")
            world.s.set_attr(cue, "word_context", False)
    answer, calls = locate(world, catalog("previous"), catalog("price"), {"one": [2]}, change=change,
                           same_context=True)
    assert answer["pattern"] == "stale" and len(calls) == 2 and not answer["patch"]


def test_weak_checks_can_still_pass_two_missing_words_inside_the_learned_context(world):
    answers = {catalog("label"), catalog("price")}
    uncertain, _ = locate(world, catalog("previous"), answers, {"one": [2]}, same_context=True)
    assert uncertain["pattern"] == "ambiguous" and not uncertain["patch"]
    resolved, _ = locate(world, catalog("previous"), catalog("price"), {"one": [2]}, same_context=True)
    assert resolved["changed"] == [2] and resolved["instruction"] == instruction("item", "previous", "price")


@pytest.mark.parametrize("use,other,role", [
    (("a = {}()", "def find(box):\n    return ({})()"), ("x = {}()", "x = {}"), "True"),
    (("a = {}", "def find(box):\n    return {}"), ("x = f({})", "x = ({})()"), "False"),
    (("a = {}()", "def find(box):\n    return {}"), ("x = f({})", "x = ({})()"), None),
])
def test_call_target_is_a_role_the_examples_can_vary(use, other, role):
    with closing(WorldAdapter(seeds=())) as student:
        lesson = None
        for frame, (obj, a, b) in zip(use, (("record", "old", "new"), ("box", "left", "right"))):
            example = student.preview_working_edits(
                FILE, frame.format(f"{obj}.{b}") + "\n", parent=frame.format(f"{obj}.{a}") + "\n",
                lesson_id=lesson, unit="attribute", instruction=instruction(obj, a, b))
            lesson, = example["lesson_ids"]
        for i, frame in enumerate(other):
            result = student.preview_working_edits(FILE, frame.format("product.base") + "\n",
                                                   instruction=instruction("product", "base", "total"))
            if i and role is not None:
                assert not result["patch"] and ("Call.func", role) in result["questions"][0]["missing_roles"]
            else:
                assert result["changed"] == [1]


def test_request_for_a_smaller_vocabulary_must_be_explicit(world):
    with pytest.raises(ValueError, match="same_context"):
        world.complete_working_edit(FILE, catalog("previous"), PHRASE,
                                    checker=measure(lambda code: True, []), same_context="no")
    run = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--same-context", "--ask-edit", PHRASE],
                         capture_output=True, text=True, timeout=45)
    assert run.returncode == 2 and "--same-context needs --infer-word" in run.stderr


THREE = "show ? ? via ?"


@pytest.mark.parametrize("limit", [None, 2, 13, 14])
def test_three_gaps_use_the_same_tests_as_two_after_the_object_is_known(world, tmp_path, limit):
    world.save(tmp_path / "saved")
    args = catalog("previous"), catalog("price"), {"example": [2]}
    with closing(WorldAdapter.load(tmp_path / "saved")) as student:
        answer, calls = locate(student, *args, phrase=THREE, budget=limit)
    given, reference = locate(world, *args, budget=limit)
    info = answer["completion"]
    assert info["shared"] == dict(index=1, count=1, candidates=["item"], selected="item")
    assert calls == reference and answer["patch"] == given["patch"]
    if limit is not None:
        assert info["upper_bound"] == 14
    if limit is not None and limit < 14:
        assert info["status"] == "over_budget" and len(calls) == 2 and not answer["patch"]
    else:
        assert answer["changed"] == [2] and answer["instruction"] == "show item previous via price"
        assert info["location"] == dict(word="previous", lines=[2], failed=1)


def test_two_objects_on_the_same_trace_need_a_word_even_with_a_large_budget(world):
    args = catalog("previous"), catalog("price"), {"one": [2, 4]}
    uncertain, calls = locate(world, *args, phrase=THREE, budget=256)
    assert uncertain["pattern"] == "ambiguous_context" and len(calls) == 2
    assert uncertain["completion"]["shared"] == dict(index=1, count=2, candidates=["extra", "item"], selected=None)
    assert not uncertain["patch"]
    known, _ = locate(world, *args, phrase=BOTH, budget=256)
    assert known["changed"] == [2]


def test_a_common_object_is_insufficient_without_the_same_input_word(world):
    args = catalog("previous"), catalog("price"), {"one": [2], "two": [4]}
    answer, calls = locate(world, *args, phrase=THREE, budget=256)
    assert not answer["patch"] and len(calls) == 2 and answer["pattern"] == "no_coverage"
    assert answer["completion"]["shared"]["count"] == 0
    answer, _ = locate(world, catalog("previous", "previous"), catalog("price", "price"),
                       {"one": [2], "two": [4]}, phrase=THREE)
    assert answer["changed"] == [2, 4] and answer["completion"]["location"]["lines"] == [2, 4]


def test_misleading_coverage_cannot_supply_a_word_from_outside_the_observed_pair(world):
    before = catalog("previous")
    answer, calls = locate(world, before, catalog("price"), {"one": [3]}, phrase=THREE)
    assert len(calls) == 2 and not answer["patch"] and answer["pattern"] == "no_coverage"
    answer, _ = locate(world, before, catalog("price"), {"one": [2, 4], "two": [2]}, phrase=THREE)
    assert answer["changed"] == [2] and answer["completion"]["shared"]["selected"] == "item"


def test_unknown_object_respects_the_instructors_choice_of_context(world):
    src = 'other["code"] = item["previous"]\nitem["stock"] = 1\nuse(item["price"])\n'
    args = src, src.replace("previous", "price"), {"one": [1]}
    broad, _ = locate(world, *args, phrase=THREE)
    assert broad["pattern"] == "ambiguous_context"
    scoped, calls = locate(world, *args, phrase=THREE, same_context=True, budget=6)
    assert scoped["changed"] == [1] and len(calls) == 6
    assert scoped["completion"]["pool"] == dict(available=3, eligible=2)


@pytest.mark.parametrize("fault", ["stale", "inconsistent_trace", "missing"])
def test_an_unknown_object_needs_fresh_complete_observations(world, fault):
    def change(n, parent, visits):
        if fault == "stale" and n == 2:
            cue, = world.s.nodes("BindingUtterance")
            world.s.set_attr(cue, "word_context", True)
        if fault == "inconsistent_trace" and n == 2:
            next(row for row in visits if row["check"] == "one")["lines"] = [4]
        if fault == "missing":
            visits[:] = [r for r in visits if r["check"] != "one"]

    answer, calls = locate(world, catalog("previous"), catalog("price"), {"one": [2]}, phrase=THREE, change=change)
    assert len(calls) == 2 and not answer["patch"] and "shared" not in answer["completion"]
    assert answer["pattern"] == ("no_coverage" if fault == "missing" else fault)


def test_bound_words_after_finding_the_object_and_bound_the_display_of_choices(world):
    src = catalog("previous", words=("a", "b", "c", "d", "e"))
    answer, calls = locate(world, src, "", {"one": [2]}, phrase=THREE)
    assert len(calls) == 2 and answer["pattern"] == "too_many_words" and answer["completion"]["count"] == 6
    src = "\n".join(f'v = obj{i}["field"]' for i in range(12)) + "\n"
    answer, calls = locate(world, src, "", {"one": list(range(1, 13))}, phrase=THREE)
    assert len(calls) == 2 and not answer["patch"] and answer["pattern"] == "ambiguous_context"
    shared = answer["completion"]["shared"]
    assert shared["count"] == 12 and len(shared["candidates"]) == 8 and shared["selected"] is None


def test_third_gap_can_be_the_last_word_in_an_attribute_lesson():
    with closing(WorldAdapter(seeds=())) as student:
        lesson = None
        for obj, old, new in (("ledger", "sent", "settled"), ("invoice", "tax", "rate")):
            taught = student.preview_working_edits(
                FILE, f"out = {obj}.{new}\n", parent=f"out = {obj}.{old}\n", unit="attribute", lesson_id=lesson,
                instruction=f"select {new} over {old} on {obj}")
            lesson, = taught["lesson_ids"]
        source = "cost = entry.sum\nitem = entry.price\nsecond = other.extra\n"
        target = source.replace("entry.sum", "entry.price")
        result, calls = locate(student, source, target, {"one": [1]}, phrase="select ? over ? on ?")
        assert result["instruction"] == "select price over sum on entry" and result["changed"] == [1]
        assert result["completion"]["shared"]["index"] == 5 and len(calls) == 6
        both, calls = locate(student, source, target, {"one": [1, 3]}, phrase="select ? over ? on ?",
                             compare_bindings=True, budget=6)
        assert both["instruction"] == result["instruction"] and len(calls) == 6
        assert [r["status"] for r in both["completion"]["bindings"]] == ["compare", "no_word"]


def test_three_gaps_in_an_instruction_for_calls_work_with_a_real_suite(tmp_path):
    path, data = tmp_path / "root", tmp_path / "session"
    path.mkdir()
    with closing(WorldAdapter(seeds=())) as agent:
        lesson = None
        for old, arg, new in (("join", "rows", "keys"), ("height", "tree", "width")):
            taught = agent.preview_working_edits(
                FILE, f"result = {new}({arg})\n", parent=f"result = {old}({arg})\n",
                instruction=f"route {old} via {arg} to {new}", unit="auto" if lesson is None else None,
                lesson_id=lesson)
            lesson, = taught["lesson_ids"]
        assert taught["pattern"] == "supported"
        agent.save(data)
    trial = tmp_path / "test_width.py"
    trial.write_text("""import unittest
from scores import score

class Scores(unittest.TestCase):
    def test_score(self):
        self.assertEqual(score([8, 3], [4]), 8)
""")
    original = "def score(xs, ys):\n    result = min(xs)\n    return result\n\ndef best(xs):\n    result = max(xs)\n    return result\n"
    module = path / "scores.py"

    def run(text, phrase, *extras):
        module.write_text(text)
        options = ["--root", path, "--file", "scores.py", "--load-session", data, "--ask-edit", phrase,
                   "--test-edits", trial, "--infer-word", "--trial-budget", "6", "--json", "--explain", *extras]
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", *options],
                                capture_output=True, text=True, timeout=90)
        assert module.read_text() == text
        assert result.returncode in (0, 2) and result.stdout, result.stderr
        return json.loads(result.stdout), result.stderr

    phrase = "route ? via ? to ?"
    found, explanation = run(original, phrase)
    assert found.get("instruction") == "route min via xs to max" and found["changed"] == [2], explanation
    assert found["completion"]["runs"] == 6 and "Word 4 carried through the edit · xs" in explanation
    second = original.replace("    return result\n", "    other = sum(ys)\n    return result\n", 1)
    blocked, explanation = run(second, phrase)
    assert not blocked["patch"] and blocked["pattern"] == "ambiguous_context"
    assert "Supply word 4 in --ask-edit · xs, ys" in explanation and blocked["completion"]["runs"] == 2
    directed, _ = run(second, "route ? via xs to ?")
    assert directed["changed"] == [2] and "+    result = max(xs)" in directed["patch"]
    automatic, why = run(second, phrase, "--compare-bindings")
    assert automatic["patch"] == directed["patch"] and automatic["completion"]["runs"] == 6
    assert "Comparing 2 values of word 4" in why and "ys · no_word" in why and "xs · min → max · selected" in why


@pytest.mark.parametrize("rule", ["binding_find_words", "binding_locate_word", "binding_check_words"])
def test_no_adapter_fallback_can_fill_three_gaps(world, rule):
    assert world.inner.remove_rule(world.inner.rule_names().index(rule))
    with pytest.raises(ValueError, match="the graph did not finish"):
        locate(world, catalog("previous"), catalog("price"), {"one": [2]}, phrase=THREE)
    cue, = world.s.nodes("BindingUtterance")
    assert not world.s.node(cue)["attrs"].get("completion")


PAIR = ('a = first["old"]\nb = second["old"]\n'
        'c = first["new"]\nd = second["new"]\n')
LEFT_EDIT = PAIR.replace('first["old"]', 'first["new"]')
RIGHT_EDIT = PAIR.replace('second["old"]', 'second["new"]')


@pytest.mark.parametrize("target,word,changed", [(LEFT_EDIT, "first", 1), (RIGHT_EDIT, "second", 2)])
def test_compare_bindings_with_the_same_field_names_after_restart(world, tmp_path, target, word, changed):
    world.save(tmp_path / "learned")
    with closing(WorldAdapter.load(tmp_path / "learned")) as w:
        answer, calls = locate(w, PAIR, target, {"bad": [1, 2]}, phrase=THREE, budget=10, compare_bindings=True)
    assert answer.get("instruction") == f"show {word} old via new" and answer["changed"] == [changed]
    comparison = answer["completion"]
    assert comparison["upper_bound"] == 10 and comparison["carried"] == ["first", "second"]
    assert comparison["words"] == ["new", "new"] and comparison["inputs"] == ["old", "old"]
    assert comparison["location"] == dict(word="old", lines=[changed], failed=1)
    assert calls == [PAIR, PAIR, PAIR, LEFT_EDIT, PAIR, RIGHT_EDIT, PAIR, RIGHT_EDIT, PAIR, LEFT_EDIT]


@pytest.mark.parametrize("accepted,status", [({LEFT_EDIT, RIGHT_EDIT}, "ambiguous"), (set(), "no_match")])
def test_a_budget_never_breaks_a_tie_or_accepts_the_last_unsuccessful_change(world, accepted, status):
    result, calls = locate(world, PAIR, accepted, {"bad": [2, 1]}, phrase=THREE, budget=256, compare_bindings=True)
    assert result["pattern"] == status and not result["patch"]
    assert len(calls) == 10 and calls.count(LEFT_EDIT) == calls.count(RIGHT_EDIT) == 2


def test_the_exact_common_budget_is_required_before_any_field_trial(world):
    args = PAIR, LEFT_EDIT, {"bad": [2, 1]}
    answer, calls = locate(world, *args, phrase=THREE, budget=9, compare_bindings=True)
    assert answer["pattern"] == "over_budget" and not answer["patch"] and calls == [PAIR, PAIR]
    assert answer["completion"]["upper_bound"] == 10
    assert [r["cost"] for r in answer["completion"]["bindings"]] == [4, 4]
    for invalid in (dict(phrase=THREE), dict(phrase=BOTH, budget=10)):
        with pytest.raises(ValueError, match="compare bindings"):
            locate(world, *args, compare_bindings=True, **invalid)


def test_no_receiver_can_take_a_word_from_another_even_when_the_words_would_work(world):
    source = 'a = first["old"]\nb = second["new"]\n'
    target = source.replace("old", "new")
    result, calls = locate(world, source, target, {"bad": [1, 2]}, phrase=THREE, budget=256, compare_bindings=True)
    assert not result["patch"] and result["pattern"] == "no_word" and calls == [source, source]
    assert all(b["status"] == "no_word" for b in result["completion"]["bindings"])


def test_one_oversized_choice_blocks_all_placements(world):
    extra = "".join(f'e = second["key{i}"]\n' for i in range(4))
    source = PAIR + extra
    answer, calls = locate(world, source, LEFT_EDIT + extra, {"bad": [1, 2]}, phrase=THREE,
                           budget=256, compare_bindings=True)
    assert answer["pattern"] == "too_many_words" and not answer["patch"] and calls == [source, source]
    assert answer["completion"]["upper_bound"] is None
    many = "".join(f'a = item{i}["old"]\n' for i in range(9))
    text = PAIR + many
    reply, calls = locate(world, text, LEFT_EDIT + many, {"bad": list(range(1, 14))}, phrase=THREE,
                          budget=256, compare_bindings=True)
    assert not reply["patch"] and reply["pattern"] == "too_many_bindings" and calls == [text, text]


@pytest.mark.parametrize("disturbance", ["last", "sibling", "budget", "option", "positions"])
def test_each_context_must_be_rechecked_against_intact_evidence(world, disturbance):
    calls = []

    def measure(path, code):
        calls.append(code)
        success = code == LEFT_EDIT
        if disturbance == "last" and len(calls) == 10:
            success = not success
        if disturbance == "sibling" and len(calls) == 8:
            success = True
        if len(calls) == 7 and disturbance in ("budget", "option", "positions"):
            node = next(n for n in world.s.nodes("BindingUtterance")
                        if world.s.node(n)["attrs"].get("word_phase") == "planned")
            if disturbance == "budget":
                world.s.set_attr(node, "word_budget", 24)
            elif disturbance == "option":
                world.s.set_attr(node, "word_bindings", False)
            else:
                plan = world.s.node(node)["attrs"]["word_plan"]
                plan["origins"][0]["positions"] = [1]
                world.s.set_attr(node, "word_plan", plan)
        return dict(sources={path: sha256(code.encode()).hexdigest()}, suite_sha256="4" * 64,
                    passed=["check"] if success else [], failed=[] if success else ["check"])

    def visits(path, code):
        return measure(path, code), [dict(path=path, check="check", lines=[1, 2])]

    result = world.complete_working_edit(FILE, PAIR, THREE, checker=measure, coverage=visits,
                                         trial_budget=10, compare_bindings=True)
    assert len(calls) <= 10 and not result["patch"] and result["pattern"] in ("stale", "inconsistent")


def stack_frames(**readings):
    def attach(i, parent, rows):
        for row in rows:
            if row["check"] in readings:
                row["frames"] = list(readings[row["check"]])
    return attach


def test_traceback_is_a_separate_constraint_on_one_failed_check(world):
    args = PAIR, LEFT_EDIT, {"one": [1, 2], "two": [1, 2]}
    frames = stack_frames(two=[1, 1])
    normal, calls = locate(world, *args, change=frames, phrase=THREE, budget=10)
    assert normal["pattern"] == "ambiguous_context" and len(calls) == 2
    result, calls = locate(world, *args, change=frames, phrase=THREE, budget=6, require_frame=True)
    assert result["instruction"] == "show first old via new" and result["completion"]["require_frame"]
    assert len(calls) == 6 and set(calls) == {PAIR, LEFT_EDIT}


@pytest.mark.parametrize("frames,expected", [({}, "no_frame"), ({"existing": [2]}, "no_frame"),
                                                ({"one": [3]}, "inconsistent_trace"),
                                                ({"one": [1, 2]}, "ambiguous_context")])
def test_no_fallback_from_missing_foreign_or_tied_frames(world, frames, expected):
    answer, calls = locate(world, PAIR, LEFT_EDIT, {"one": [1, 2]}, phrase=THREE, budget=256,
                           change=stack_frames(**frames), require_frame=True)
    assert answer["pattern"] == expected and not answer["patch"] and calls == [PAIR, PAIR]


def test_traceback_is_insufficient_without_a_common_reached_input(world):
    answer, calls = locate(world, PAIR, LEFT_EDIT, {"one": [1, 2], "two": [2]}, phrase=THREE, budget=256,
                           change=stack_frames(one=[1]), require_frame=True)
    assert answer["pattern"] == "no_coverage" and not answer["patch"] and calls == [PAIR, PAIR]


def test_one_frame_cannot_pay_for_a_different_location_on_the_same_object(world):
    initial = catalog("previous", "previous", words=("price",))
    first = catalog("price", "previous", words=("price",))
    second = catalog("previous", "price", words=("price",))
    both = catalog("price", "price", words=("price",))
    args = dict(phrase=BOTH, change=stack_frames(bad=[2]), require_frame=True, budget=10)
    refused, calls = locate(world, initial, second, {"bad": [2, 4]}, **args)
    assert not refused["patch"] and refused["pattern"] == "no_match"
    assert second not in calls and calls.count(first) == calls.count(both) == 2
    selected, calls = locate(world, initial, both, {"bad": [2, 4]}, **args)
    assert selected["changed"] == [2, 4] and second not in calls and len(calls) <= 10


@pytest.mark.parametrize("frames", [1, [False], [0], [8], ["1"], [1] * 65537])
def test_bounded_traceback_lines(world, frames):
    def attach(i, parent, rows):
        rows[0]["frames"] = frames

    with pytest.raises(ValueError, match="traceback"):
        locate(world, PAIR, RIGHT_EDIT, {"one": [1, 2]}, phrase=THREE, change=attach, require_frame=True)


def test_traces_must_repeat_including_frame_order(world):
    def attach(turn, parent, rows):
        stack_frames(one=[1, 2] if turn == 1 else [2, 1])(turn, parent, rows)

    answer, calls = locate(world, PAIR, LEFT_EDIT, {"one": [1, 2]}, phrase=THREE, budget=10,
                           compare_bindings=True, change=attach, require_frame=True)
    assert answer["pattern"] == "inconsistent_trace" and not answer["patch"] and len(calls) == 2


def test_an_intervening_change_to_the_frame_restriction_invalidates_the_reading(world):
    def alter(turn, parent, rows):
        stack_frames(bad=[1])(turn, parent, rows)
        if turn == 2:
            cue = next(n for n in world.s.nodes("BindingUtterance")
                       if world.s.node(n)["attrs"].get("word_phase") == "planned")
            world.s.set_attr(cue, "word_frame", False)

    result, calls = locate(world, PAIR, LEFT_EDIT, {"bad": [1, 2]}, phrase=THREE, budget=10,
                           change=alter, require_frame=True)
    assert not result["patch"] and result["pattern"] == "stale" and calls == [PAIR, PAIR]


# Both accesses occupy one physical line. Both can yield a passing
# change. Only a position inside the frame distinguishes them.
CROWDED = ('tag = "é"; value = first["old"], second["old"]\r\n'
           'spare = first["new"], second["new"]\r\n')
LEFT = CROWDED.replace('first["old"]', 'first["new"]')
RIGHT = CROWDED.replace('second["old"]', 'second["new"]')


def position(text, token):
    start = text.encode().index(token.encode())
    return [1, 1, start, start + len(token.encode())]


def positions(*sets):
    def attach(turn, parent, rows):
        for row in rows:
            if row["check"] == "bad":
                spans = sets[(turn - 1) % len(sets)]
                row.update(frames=[1] * len(spans), positions=spans)
    return attach


def framed_preview(world, *spans):
    return locate(world, CROWDED, {LEFT, RIGHT}, {"bad": [1]}, phrase=THREE, budget=10,
                  change=positions(*spans), compare_bindings=True, require_frame=True)


@pytest.mark.parametrize("name,expected", [("first", LEFT), ("second", RIGHT)])
def test_frame_position_disambiguates_two_passing_changes_after_restart(world, tmp_path, name, expected):
    world.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as loaded:
        line = [1, 1, 0, len(CROWDED.encode().splitlines()[0])]
        broad, calls = framed_preview(loaded, [line])
        assert not broad["patch"] and broad["pattern"] == "ambiguous" and len(calls) == 10
        answer, calls = framed_preview(loaded, [position(CROWDED, f'{name}["old"]')])
        assert answer["instruction"] == f"show {name} old via new"
        assert answer["patch"] and len(calls) == 6 and set(calls) == {CROWDED, expected}


def test_frame_position_does_not_grant_a_matching_line_or_part_of_an_expression(world):
    partial = position(CROWDED, 'first["old"]')
    partial[3] -= 1
    for span in (None, partial, position(CROWDED, '["old"]'), [1, 1, 0, 3]):
        answer, calls = framed_preview(world, [span])
        assert not answer["patch"] and answer["pattern"] == "no_coverage" and calls == [CROWDED] * 2


def test_a_different_frame_position_with_the_same_line_is_not_a_repeat(world):
    left, right = [position(CROWDED, f'{name}["old"]') for name in ("first", "second")]
    answer, calls = framed_preview(world, [left, right], [right, left])
    assert not answer["patch"] and answer["pattern"] == "inconsistent_trace" and calls == [CROWDED] * 2


def test_frame_position_with_two_lines_measures_byte_offsets_in_the_original_document(world):
    source = 'tag = "é"; pair = (\r\n    first["old"])\r\nnext_value = first["new"]\r\n'
    expected = source.replace('["old"]', '["new"]')
    answer, calls = locate(world, source, expected, {"bad": [1, 2]}, phrase=THREE, budget=6,
                           change=positions([[1, 2, 19, 17]]), require_frame=True)
    assert answer["patch"] and answer["changed"] == [2] and set(calls) == {source, expected}


def test_frame_position_must_reach_a_measured_site_for_that_same_word(world):
    initial = 'pair = item["old"], item["old"]\nspare = item["new"]\n'
    first = initial.replace('["old"]', '["new"]', 1)
    second = initial.replace(', item["old"]', ', item["new"]')
    both = initial.replace('["old"]', '["new"]')
    args = dict(budget=10, change=positions([position(initial, 'item["old"]')]), require_frame=True)
    missed, calls = locate(world, initial, second, {"bad": [1]}, **args)
    assert not missed["patch"] and second not in calls and first in calls and both in calls
    approved, calls = locate(world, initial, both, {"bad": [1]}, **args)
    assert approved["patch"] and calls.count(both) == 2 and second not in calls


@pytest.mark.parametrize("span", [True, [], [1, 2, 3], [True, 1, 2, 3], [2, 2, 1, 4], [1, 1, 1, 0],
                                  [1, 1, 0, 0], [1, 1, -1, 2], [1, 99, 1, 2], [1, 1, 1, 512], [1, 1, 0, 8]])
def test_frame_position_must_use_valid_coordinates(world, span):
    with pytest.raises(ValueError, match="traceback position"):
        framed_preview(world, [span])


def test_real_traceback_position_excludes_a_passing_short_circuit_after_restart(tmp_path, world):
    # A change on the left would make the test skip the missing key on the right.
    state = tmp_path / "lesson"
    world.save(state)
    root = tmp_path / "project"
    root.mkdir()
    program = ('def choose(first, second):\n'
               '    return first["old"] or second["old"]\n'
               'def spare(first, second):\n'
               '    return first["new"], second["next"]\n')
    (root / FILE).write_text(program)
    trial = tmp_path / "test_keys.py"
    trial.write_text("""import unittest
from catalog import choose

class Keys(unittest.TestCase):
    def test_choose(self):
        self.assertEqual(choose({"old": 0, "new": 2}, {"next": 2}), 2)
""")

    def check(*flags):
        args = ["--root", root, "--file", FILE, "--load-session", state, "--ask-edit", THREE,
                "--test-edits", trial, "--infer-word", "--trial-budget", "10", "--compare-bindings", "--json"]
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", *args, *flags],
                                capture_output=True, text=True, timeout=90)
        assert result.returncode in (0, 2) and result.stdout, result.stderr
        assert (root / FILE).read_text() == program
        return json.loads(result.stdout)

    broad = check()
    assert not broad["patch"] and broad["pattern"] == "ambiguous" and broad["completion"]["runs"] == 10
    result = check("--require-frame")
    assert result["instruction"] == "show second old via next" and result["completion"]["runs"] == 6
    assert '+    return first["old"] or second["next"]' in result["patch"]


def test_changing_the_occurrence_coordinates_invalidates_the_comparison(world):
    def alter(turn, parent, rows):
        positions([position(CROWDED, 'first["old"]')])(turn, parent, rows)
        if turn == 2:
            cue = next(n for n in world.s.nodes("BindingUtterance")
                       if world.s.node(n)["attrs"].get("word_phase") == "planned")
            extents = world.s.node(cue)["attrs"]["word_extents"]
            world.s.set_attr(cue, "word_extents", [extents[1], extents[0], *extents[2:]])

    result, calls = locate(world, CROWDED, RIGHT, {"bad": [1]}, phrase=THREE, budget=10,
                           change=alter, require_frame=True, compare_bindings=True)
    assert result["pattern"] == "stale" and not result["patch"] and calls == [CROWDED, CROWDED]
