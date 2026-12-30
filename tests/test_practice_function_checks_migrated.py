"""The graph asks for every competing program and checks the named results before selecting."""
from contextlib import closing
import hashlib
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains.function_practice import PracticeError
from substrate.world_adapter import WorldAdapter


NAME = "labels"
BLANK = "def labels(rows):\n    return []\n"
MODULE = "listing.py"
RECORD = dict(record="row")
SAMPLES = [dict(inputs=dict(rows=[dict(a=x, b=x, c=x)]), output=[x]) for x in ("red", "blue")]
NEW = [dict(inputs=dict(rows=[dict(a="α", b="β", c="γ")]), output=["γ"])]


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as world:
        yield world


def expression(key):
    return f'[row["{key}"] for row in rows]'


def source(key):
    return BLANK.replace("[]", expression(key))


def result(path, text, passed, failed):
    return dict(sources={path: hashlib.sha256(text.encode()).hexdigest()},
                suite_sha256="a" * 64, passed=passed, failed=failed)


def grade(keys, calls, mutate=None):
    # Construct named reports to exercise the comparison rules in
    # isolation. The CLI check below runs real unit tests as well.
    def checker(path, text):
        calls.append(text)
        ok = any(expression(k) in text for k in keys)
        report = result(path, text, ["prior"] + (["label"] if ok else []), [] if ok else ["label"])
        if mutate:
            mutate(len(calls), report)
        return report

    return checker


def try_labels(world, checker, *, samples=SAMPLES, working=BLANK):
    return world.learn_function(NAME, ["rows"], samples, path=MODULE, working=working,
                                collection=RECORD, checker=checker)


@pytest.mark.parametrize("key", "abc")
def test_only_a_passing_candidate_survives_in_either_position(world, key):
    calls = []
    draft = try_labels(world, grade(key, calls))
    assert calls == [BLANK, source("a"), source("b"), source("c"), source("c"), source("b"), source("a"), BLANK]
    assert draft["source"] == source(key) and f"+    return {expression(key)}" in draft["patch"]
    assert draft["status"] == "draft" and draft["file_status"] == "preview" and not draft["question"]
    assert draft["validation"]["failed"] == [] and draft["validation"]["count"] == len(SAMPLES)
    assert draft["search"]["matches"] == 3 and draft["search"]["halt_reason"] == "selected"
    checks = draft["checks"]
    assert checks["surviving"] == ["abc".index(key)] and checks["runs"] == 8 and checks["tests"] == 2
    outcome = checks["outcomes"][checks["surviving"][0]]
    assert outcome["inline"] == expression(key)
    assert outcome["change"] == dict(status="improved", fixed=["label"], regressed=[], still_failing=[], preserved=1)
    assert world.s.node(NodeID(draft["request_id"]))["attrs"]["runs"] is None


def test_test_results_never_count_as_more_examples_or_automatic_confirmation(world, tmp_path):
    draft = try_labels(world, grade("c", []))
    lesson, = draft["lesson_ids"]
    world.save(tmp_path / "tested")
    with closing(WorldAdapter.load(tmp_path / "tested")) as student:
        again = student.recall_function(lesson, path=MODULE, working=BLANK)
        assert again["status"] == "need_confirmation" and not again["patch"]
        checked = student.challenge_function(lesson, NEW)
        assert checked["status"] == "confirmed" and checked["verification"]["count"] == 3
        assert not checked["verification"]["failed"]
        later = student.recall_function(lesson, path=MODULE, working=BLANK)
        assert later["status"] == "recalled" and later["patch"] == draft["patch"]


@pytest.mark.parametrize("keys", ["ab", "ac", "bc", "abc"])
def test_only_surviving_programs_vote_in_a_tie(world, keys):
    draft = try_labels(world, grade(keys, []))
    assert draft["status"] == "ambiguous" and not draft["patch"] and not draft["source"]
    assert draft["question"]["behaviours"] == len(keys)
    labels = draft["question"]["inputs"]["rows"]
    assert {v[0][0] for v in draft["question"]["answers"]} == {labels[0][k] for k in keys}
    reply = world.answer_function(draft["request_id"], [labels[0][keys[0]]], path=MODULE, working=BLANK)
    assert reply["source"] == source(keys[0])


def test_a_regression_cannot_be_compensated_by_new_passes(world):
    def check(path, text):
        if text == BLANK:
            return result(path, text, ["prior"], ["first", "second"])
        return result(path, text, ["first", "second"], ["prior"])

    trial = try_labels(world, check)
    assert trial["status"] == "failed_checks" and not trial["source"] and not trial["patch"]
    assert all(outcome["change"]["regressed"] == ["prior"] for outcome in trial["checks"]["outcomes"])
    assert not world.s.node(NodeID(trial["lesson_ids"][0]))["attrs"].get("current")


def test_checks_can_distinguish_a_wrong_implementation_that_already_passes_the_labels(world):
    ordinary = try_labels(world, None, working=source("b"))
    assert ordinary["baseline"]["failed"] == [] and ordinary["file_status"] == "unchanged"
    with closing(WorldAdapter(seeds=())) as fresh:
        repair = try_labels(fresh, grade("c", []), working=source("b"))
        assert repair["baseline"]["failed"] == [] and repair["file_status"] == "preview"
        assert f'-    return {expression("b")}' in repair["patch"]
        assert f'+    return {expression("c")}' in repair["patch"]


@pytest.mark.parametrize("fault", ["name", "suite", "file", "digest", "original", "unstable", "renamed", "missing"])
def test_all_inventory_and_revision_mismatches_withhold_the_result(world, fault):
    def alter(i, report):
        if fault == "suite" and i in (3, 6):
            report["suite_sha256"] = "f" * 64
        if fault == "file" and i in (2, 7):
            report["sources"] = {"other.py": report["sources"][MODULE]}
        if fault == "digest" and i in (4, 5) or fault == "original" and i in (1, 8):
            report["sources"][MODULE] = "0" * 64
        if fault == "unstable" and i == 7:
            report.update(passed=["prior", "label"], failed=[])
        if fault == "renamed" and i == 8 or fault == "name" and i in (4, 5):
            report["passed"][0] = "other"
        if fault == "missing" and i in (4, 5):
            report["passed"].remove("prior")

    draft = try_labels(world, grade("c", [], alter))
    assert draft["status"] == "inconsistent_checks" and not draft["source"] and not draft["patch"]
    assert draft["checks"]["status"] == "inconsistent" and not draft["question"]


def test_a_graph_change_during_a_measurement_invalidates_the_trial(world):
    def alter(i, report):
        if i == 1:
            node, = world.s.nodes("FunctionTrial")
            world.s.set_attr(node, "examples", NEW)

    stale = try_labels(world, grade("c", [], alter))
    assert stale["status"] == "stale_trial" and not stale["source"] and not stale["patch"]


def test_test_summary_is_part_of_the_evidence_needed_for_confirmation(world):
    draft = try_labels(world, grade("c", []))
    node = NodeID(draft["request_id"])
    world.s.set_attr(node, "checks", dict(draft["checks"], runs=1))
    challenge = world.challenge_function(draft["lesson_ids"][0], NEW, path=MODULE, working=BLANK)
    assert challenge["status"] == "stale_trial" and not challenge["source"] and not challenge["patch"]


def test_no_cherry_picking_when_the_number_of_alternatives_exceeds_the_budget(world):
    samples = [dict(inputs=dict(rows=[dict.fromkeys("abcd", x)]), output={x: x}) for x in ("red", "blue")]
    calls = []
    draft = try_labels(world, grade("a", calls), samples=samples)
    assert draft["status"] == "ambiguous" and not draft["patch"] and draft["search"]["matches"] == 16
    assert draft["checks"] == {"status": "too_many", "runs": 0}
    assert draft["question"]["behaviours"] == 16 and not calls


def test_a_single_explanation_must_still_agree_with_the_tests(world):
    calls = []
    trial = try_labels(world, grade("a", calls), samples=[*SAMPLES, *NEW])
    assert trial["status"] == "failed_checks" and not trial["patch"]
    assert calls == [BLANK, source("c"), source("c"), BLANK]


def test_failed_test_execution_cannot_leave_a_usable_choice(world):
    def unavailable(path, text):
        raise TimeoutError("no results")

    with pytest.raises(TimeoutError):
        try_labels(world, unavailable)
    study, = world.s.nodes("FunctionPractice")
    world.s.tick(max_steps=256)
    assert not world.s.node(study)["attrs"].get("current")
    assert try_labels(world, grade("a", []))["source"] == source("a")


def test_ignoring_the_graph_rule_cannot_choose_a_winner(world):
    try_labels(world, None)
    assert world.inner.remove_rule(world.inner.rule_names().index("function_compare"))
    with pytest.raises(PracticeError):
        world.learn_function("other", ["rows"], SAMPLES, collection=RECORD,
                             path=MODULE, working=BLANK.replace(NAME, "other"), checker=grade("a", []))


def test_different_formal_and_actual_arguments_at_a_marked_call(world):
    text = "def browse(store):\n    return labels(store.books)\n"
    expected = expression("a").replace("rows", "store.books")
    calls = []

    def check(path, body):
        calls.append(body)
        return result(path, body, ["sample"] if expected in body else [], [] if expected in body else ["sample"])

    chosen = world.learn_function(NAME, ["rows"], SAMPLES, collection=RECORD,
                                  path=MODULE, working=text, checker=check, target_site=2)
    assert chosen["source"] == source("a") and f"+    return {expected}" in chosen["patch"]
    assert calls[1] == text.replace("labels(store.books)", expected)


def test_a_single_scalar_filter_is_also_eligible(world):
    text = "def keep(nums, limit):\n    return []\n"
    cases = [dict(inputs=dict(nums=[1, 3, 5], limit=4), output=[1, 3]),
             dict(inputs=dict(nums=[2, 7], limit=5), output=[2])]
    expected = "[n for n in nums if n <= limit]"

    def check(path, body):
        found = expected in body
        return result(path, body, ["edge"] if found else [], [] if found else ["edge"])

    chosen = world.learn_function("keep", ["nums", "limit"], cases, collection=dict(fields=[["n", "integer"]]),
                                  path=MODULE, working=text, checker=check)
    assert chosen["checks"]["runs"] == 6 and f"+    return {expected}" in chosen["patch"]
    assert chosen["validation"]["failed"] == []


def test_requires_a_named_collection_target_for_the_new_test_option(world):
    with pytest.raises(ValueError, match="checker"):
        world.learn_function("keep", ["rows"], SAMPLES, collection=RECORD, checker=grade("a", []))
    with pytest.raises(ValueError, match="collection"):
        world.learn_function("keep", ["n"], [], path=MODULE, working=BLANK, checker=grade("a", []))
    assert not world.s.nodes("FunctionTrial")


def test_cli_compares_trusted_suites_without_writing_the_return_site(tmp_path):
    root = tmp_path / "shelf"
    root.mkdir()
    target = root / MODULE
    body = b"\xef\xbb\xbf" + BLANK.replace("\n", "\r\n").encode()
    target.write_bytes(body)
    examples = tmp_path / "examples.json"
    examples.write_text(json.dumps(dict(name=NAME, parameters=["rows"], collection=RECORD, examples=SAMPLES)))
    suite = tmp_path / "test_labels.py"
    suite.write_text("""\
import unittest
from listing import labels


class Cases(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(labels([]), [])

    def test_label(self):
        self.assertEqual(labels([dict(a="x", b="y", c="z")]), ["z"])
""")
    saved = tmp_path / "lesson"
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", MODULE, "--json",
               "--learn-function", examples, "--test-edits", suite, "--explain"]
    run = subprocess.run([*command, "--save-session", saved], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    draft = json.loads(run.stdout)
    assert draft["checks"]["runs"] == 8 and draft["checks"]["tests"] == 2
    assert draft["source"] == source("c") and f"+    return {expression('c')}\r\n" in draft["patch"]
    assert "fixed 1" in run.stderr and target.read_bytes() == body
    suite.write_text(suite.read_text().replace('b="y"', 'b="z"'))
    repeat = subprocess.run(command, capture_output=True, text=True, timeout=60)
    assert repeat.returncode == 2, repeat.stderr
    tied = json.loads(repeat.stdout)
    assert tied["question"]["behaviours"] == 2 and not tied["patch"] and target.read_bytes() == body
