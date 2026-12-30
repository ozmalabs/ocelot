"""Only follow a demonstrated receiver when a measured attempt reaches it."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains.practice_keywords import declarations
from evaluation.repository_coding.transfer.keyword_history import teach
from substrate.world_adapter import WorldAdapter


FILE = "target.py"
ENTRY = """def post(name, *, priority=1,
         tag=None):
    text = name.strip()
    return package(text, tag=tag)
"""
LEAF = """def package(file, *, tag=None):
    return describe(file, tag=tag)
"""
OTHER = ENTRY.replace("post(", "other(")
END = "def describe(path, *, tag, receipt=None):\n    return path, tag, receipt\n"


def change(text):
    return text.replace("tag=None)", "tag=None,\n         receipt=None)" if text == ENTRY else "tag=None, receipt=None)"
                        ).replace("tag=tag)", "tag=tag, receipt=receipt)")


def versions(reverse=False, end=END, *, decorated=False):
    def file(a, b):
        if decorated:
            b = "@wrap\n" + b
        return OTHER + (b + a if reverse else a + b) + end

    return (file(ENTRY, LEAF), file(change(ENTRY), LEAF),
            file(ENTRY, change(LEAF)), file(change(ENTRY), change(LEAF)))


@pytest.fixture(scope="module")
def saved(tmp_path_factory):
    path = tmp_path_factory.mktemp("course") / "saved"
    teach(path)
    return path


def rejection(text, name, key="receipt"):
    item = next(r for r in declarations(text) if r["name"] == name)
    del item["decorated"]
    return dict(item, qualified=name, keywords=["tag", key], supplied=1, error="TypeError")


def exercise(saved, *, reverse=False, budget=16, disturb=None, mutate=None,
             success=(3,), end=END, follow=True, decorated=False):
    versions_ = versions(reverse, end, decorated=decorated)
    readings = []
    with closing(WorldAdapter.load(saved)) as w:
        def measure(path, text):
            assert path == FILE
            i = versions_.index(text)
            readings.append(i)
            if mutate:
                mutate(w, len(readings))
            return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="4" * 64,
                        passed=["old", "add"] if i in success else ["old"],
                        failed=[] if i in success else ["add"])

        def trace(path, text):
            report = measure(path, text)
            name = ("post", "package")[readings[-1]]
            rows = [dict(check="add", path=path, lines=[], call=rejection(text, name))]
            if disturb and readings[-1] == 1:
                disturb(len(readings), text, report, rows)
            return report, rows

        r = w.compare_working_lessons(FILE, versions_[0], checker=measure, coverage=trace,
                                      trial_budget=budget, rejected_keyword=True, follow_keyword=follow)
        assert len(readings) == r["lesson_comparison"]["runs"] <= budget
        return r, readings


@pytest.mark.parametrize("reverse", [False, True])
def test_repeat_the_single_and_combined_edits_on_the_original(saved, reverse):
    reply, trials = exercise(saved, reverse=reverse)
    report = reply["lesson_comparison"]
    assert reply["instruction"] == "send receipt" and reply["patch"]
    assert report["status"] == "selected" and report["runs"] == report["upper_bound"] == 16
    assert report["first"]["status"] == "no_match" and report["first"]["runs"] == 6
    assert report["first"]["rejected_keyword"]["name"] == "post"
    assert report["next_rejection"]["name"] == "package"
    before, intermediate, _, both = versions(reverse)
    line = next(r["line"] for r in declarations(before) if r["name"] == "package")
    assert ("package", line) in map(tuple, report["rejected_keyword"]["owners"])
    assert report["next_rejection"]["line"] == line + int(not reverse)
    assert report["intermediate"] == sha256(intermediate.encode()).hexdigest()
    assert reply["after"] == sha256(both.encode()).hexdigest()
    assert trials[:8] == [0, 0, 0, 1, 0, 1, 1, 1]
    assert trials[8:] == ([0, 2, 1, 3] if reverse else [0, 1, 2, 3]) * 2


def test_this_does_not_widen_ordinary_comparison(saved):
    reply, trials = exercise(saved, follow=False)
    assert not reply["patch"] and trials == [0, 0, 0, 1, 0, 1]


@pytest.mark.parametrize("budget,used,needed", [(5, 2, 6), (6, 6, 8), (7, 6, 8), (8, 8, 16), (15, 8, 16)])
def test_reserve_the_whole_next_measurement_before_starting_it(saved, budget, used, needed):
    reply, trials = exercise(saved, budget=budget)
    assert not reply["patch"] and reply["pattern"] == "over_budget"
    assert len(trials) == used and reply["lesson_comparison"]["upper_bound"] == needed


@pytest.mark.parametrize("case", ["missing", "changed", "receiver", "suite", "word", "success",
                                  "name", "line", "signature", "decorator", "duplicate", "path", "digest"])
def test_a_missing_or_changed_observation_cannot_expand_the_scope(saved, case):
    def alter(n, text, report, rows):
        if case == "missing":
            rows.clear()
        elif case == "changed" and n == 8:
            rows[0]["lines"] = [1]
        elif case == "receiver":
            rows[0]["call"] = rejection(text, "other")
        elif case == "suite":
            report["suite_sha256"] = "1" * 64
        elif case == "word":
            rows[0]["call"] = rejection(text, "package", "owner")
        elif case == "success":
            report.update(passed=["old", "add"], failed=[])
        elif case == "name":
            rows[0]["call"]["qualified"] = "Factory.package"
        elif case == "line":
            rows[0]["call"]["line"] -= 1
        elif case == "signature":
            rows[0]["call"]["defaults"] = 1
        elif case == "path":
            rows[0]["path"] = "another.py"
        elif case == "digest":
            report["sources"][FILE] = "3" * 64

    end = END + LEAF if case == "duplicate" else END
    reply, trials = exercise(saved, disturb=alter, end=end, decorated=case == "decorator")
    assert not reply["patch"] and len(trials) == 8


def test_one_passing_site_does_not_need_a_second_edit(saved):
    reply, trials = exercise(saved, success=(1,))
    assert reply["patch"] and len(trials) == 6 and "first" not in reply["lesson_comparison"]


def test_stop_if_one_single_now_suffices(saved):
    reply, trials = exercise(saved, success=(2, 3))
    assert not reply["patch"] and reply["pattern"] == "single_suffices"
    assert 3 not in trials


def test_no_third_round_after_another_failure(saved):
    reply, trials = exercise(saved, success=())
    assert not reply["patch"] and len(trials) == 16


@pytest.mark.parametrize("stage", [8, 15])
@pytest.mark.parametrize("change", ["budget", "observations", "attempt", "diagnosis", "lesson"])
def test_no_preview_when_the_initial_observation_becomes_stale(saved, stage, change):
    def corrupt(w, count):
        if count != stage:
            return
        first, = (n for n in w.s.nodes("BindingComparison") if w.s.node(n)["attrs"].get("follow_keyword"))
        initial = w.s.node(first)["attrs"]
        case, = (w.s.node(cue)["attrs"] for cue in initial["results"] if w.s.node(cue)["attrs"].get("attempts"))
        if change == "budget":
            w.s.set_attr(first, "budget", 25)
        elif change == "observations":
            w.s.set_attr(first, "coverage_readings", [])
        elif change == "attempt":
            w.s.set_attr(case["attempts"][0], "receipt", ["unrelated"])
        elif change == "diagnosis":
            w.s.set_attr(first, "probe", dict(initial["probe"], receiver="other"))
        else:
            lesson, = case["matches"]
            example = next(iter(w.inner.neighbours(lesson, "binding_example")))
            w.s.set_attr(example, "isolate", False)

    answer, _ = exercise(saved, mutate=corrupt)
    assert not answer["patch"]


@pytest.mark.parametrize("rule", ["binding_inspect_failed_version", "binding_identify_next_call",
                                  "binding_compare_dependent_edits"])
def test_the_adapter_cannot_substitute_for_a_missing_rule(saved, rule):
    def remove(w, count):
        if count == 1:
            assert w.inner.remove_rule(w.inner.rule_names().index(rule))

    with pytest.raises(ValueError, match="graph did not finish"):
        exercise(saved, mutate=remove)


@pytest.mark.parametrize("args", [dict(joint_keyword=True), dict(require_frame=True), dict(compare_bindings=True),
                                  dict(follow_keyword=1)])
def test_limit_the_request_to_one_kind_of_evidence(saved, args):
    with closing(WorldAdapter.load(saved)) as w, pytest.raises(ValueError):
        w.compare_working_lessons(FILE, versions()[0], checker=print, coverage=print,
                                  **dict({"follow_keyword": True}, **args))


@pytest.mark.skipif(sys.version_info < (3, 13), reason="requires CALL_KW")
def test_cli_exposes_only_the_outer_caller_and_preserves_the_file(tmp_path, saved):
    root = tmp_path / "example"
    root.mkdir()
    parent, _, _, final = versions()
    (root / FILE).write_text(parent)
    entry = tmp_path / "test_new.py"
    entry.write_text("""import unittest
from target import other, post


class Posting(unittest.TestCase):
    def test_old(self):
        self.assertEqual(other(" a ", tag=1), ("a", 1, None))

    def test_new(self):
        self.assertEqual(post(" b ", tag=2, receipt="r"), ("b", 2, "r"))
""")
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE,
           "--load-session", saved, "--compare-lessons", "--test-edits", entry,
           "--follow-keyword", "--trial-budget", "16", "--json", "--explain"]
    result = subprocess.run(cmd, text=True, capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    answer = json.loads(result.stdout)
    assert answer["after"] == sha256(final.encode()).hexdigest()
    assert answer["lesson_comparison"]["runs"] == 16 and "package" in result.stderr
    assert (root / FILE).read_text() == parent
