"""Selection and scoring checks use synthetic history with no downloaded tests."""
import difflib
import subprocess
from types import SimpleNamespace

import pytest

from evaluation.repository_coding.repair.fixtures import write
from evaluation.repository_coding.transfer import inputs, native_grade as grading, native_library as lab
from evaluation.repository_coding.transfer import native_selection as study


def test_reserve_both_sides_and_do_not_reuse_an_eligible_commit(monkeypatch):
    rows = [dict(id=key, parent=parent) for key, parent in (
        ("a", "z"), ("b", "a"), ("c", "z"), ("d", "b"), ("e", "d"),
        ("f", "y"), ("g", "w"), ("h", "x"), ("i", "p"))]
    pending = study.unused(rows, {0})
    assert [row["id"] for row in pending] == list("defghi")
    seen = []

    def admit(repo, row, six):
        seen.append(row["id"])
        if row["id"] == "f":
            return "no parent failure"
        if row["id"] == "g":
            raise subprocess.TimeoutExpired("test", 1)
        return row

    monkeypatch.setattr(study, "LIMIT", 2)
    monkeypatch.setattr(study.prepare, "check", admit)
    selected, rejected = study.select(None, None, pending)
    assert seen == list("dfgh")
    assert selected == [rows[3], rows[7]]
    assert rejected == [["e", "reused revision"], ["f", "no parent failure"], ["g", "TimeoutExpired"]]


def test_measure_only_the_selected_file_and_three_supplied_methods(monkeypatch):
    class Suite:
        names = ["alpha", "beta", "gamma"]
        suite_sha256 = "a" * 64

        def measure(self, revision, trace):
            assert revision is None and trace
            return dict(passed=["gamma"], failed=["alpha", "beta"], traces=[
                dict(path="target.py", check="alpha", lines=[2]),
                dict(path="tests.py", check="beta", lines=[3])])

    monkeypatch.setattr(lab, "BUDGET", 1)
    observer = lab.PublicChecks(Suite(), "target.py", "original")
    with pytest.raises(ValueError, match="outside"):
        observer.coverage("other.py", "original")
    with pytest.raises(ValueError, match="outside"):
        observer.coverage("target.py", "changed")
    report, visits = observer.coverage("target.py", "original")
    assert report["failed"] == ["alpha", "beta"]
    assert visits == [dict(path="target.py", check="alpha", lines=[2]),
                      dict(path="target.py", check="beta", lines=[])]
    with pytest.raises(ValueError, match="outside"):
        observer("target.py", "changed")
    assert len(observer.runs) == 1


def test_require_the_full_set_of_unchanged_answers_before_grading(tmp_path):
    rows = [{"id": "one"}, {"id": "two"}]
    answers = [write(tmp_path / lab.filename(i, mode),
                     dict(task=inputs.digest(row), mode=mode, observations=[], answer=dict(decision="no_word")))
               for i, row in enumerate(rows) for mode in lab.CONDITIONS]
    seal = tmp_path / "sealed.json"
    with pytest.raises(FileNotFoundError):
        grading.unseal(tmp_path, rows)
    pin = write(seal, dict(**lab.manifest(rows), answers=answers))
    assert grading.unseal(tmp_path, rows)[0] == pin
    with pytest.raises(ValueError, match="seal"):
        grading.unseal(tmp_path, rows[::-1])
    with (tmp_path / lab.filename(1, "bindings")).open("a") as stream:
        stream.write("\n")
    with pytest.raises(ValueError, match="changed first answer"):
        grading.unseal(tmp_path, rows)


MODULE = "example.py"
BEFORE = "def value():\n    return False\n"
AFTER = BEFORE.replace("False", "None")
BASE = dict(change=False, keep=True, extra=True, hidden=True)


def measured():
    patch = "".join(difflib.unified_diff(BEFORE.splitlines(True), AFTER.splitlines(True),
                                         fromfile="a/" + MODULE, tofile="b/" + MODULE))
    after = inputs.sha(AFTER.encode())
    answer = dict(status="preview", decision="selected", before=inputs.sha(BEFORE.encode()), after=after, patch=patch)
    return dict(answer=answer, observations=[dict(source=after, trace=False, failed=0) for _ in range(2)])


@pytest.mark.parametrize("reference,hidden,credit,match", [
    (AFTER, True, True, "identical"),
    ("# header\n" + AFTER, True, True, "same_executable_syntax"),
    (AFTER.replace("return None", "return"), True, False, "different"),
    (AFTER, False, False, "identical"),
])
def test_credit_requires_both_full_behavior_and_agreement(reference, hidden, credit, match):
    def check(files):
        assert files == {MODULE: AFTER}
        return dict(BASE, change=True, hidden=hidden)

    case = SimpleNamespace(source={MODULE: BEFORE}, reference={MODULE: reference}, measure=check)
    row = dict(module=MODULE, public=list(BASE)[:3])
    actual = grading.assess(case, row, BASE, measured())
    assert actual["credit"] is credit and actual["agreement"] == match
    assert actual["fixed"] == 1 and actual["regressed"] == int(not hidden)
    assert actual["public_failures"] == 0 and actual["unseen"] == 1 and "patch" not in actual


def test_witnesses_must_be_repeated_successes_on_the_exact_bytes():
    data = measured()
    data["observations"][1]["failed"] = 1
    with pytest.raises(ValueError, match="passing measurements"):
        grading.candidate(data, MODULE, BEFORE)
    data["observations"].pop()
    with pytest.raises(ValueError, match="passing measurements"):
        grading.candidate(data, MODULE, BEFORE)


def test_observer_errors_and_refusals_stay_in_the_denominator():
    case = SimpleNamespace(source={MODULE: BEFORE}, reference={MODULE: AFTER})
    row = dict(module=MODULE, public=list(BASE)[:3])
    pin = inputs.sha(BEFORE.encode())
    examples = [dict(decision="error", reason="TimeoutError"),
                dict(status="needs_clarification", decision="no_match", before=pin, after=pin, patch="")]
    scores = [dict(lessons=grading.assess(case, row, BASE, dict(answer=r, observations=[]))) for r in examples]
    summary = grading.totals(scores, "lessons")
    assert summary["n"] == 2 and summary["unresolved"] == 2
    assert summary["credit"] == summary["proposals"] == 0 and summary["observer_errors"] == 1


def test_a_saved_syllabus_and_public_evidence_are_the_only_inputs(tmp_path):
    from evaluation.repository_coding.transfer.native_examples import teach

    path = tmp_path / "state"
    teach(path)
    source = "def mail(names, fallback=False):\n    return next(iter(names), fallback)\n"
    desired = source.replace("fallback=False", "fallback=None")

    class Suite:
        names = ["empty", "first", "fallback"]
        suite_sha256 = "f" * 64

        def measure(self, revision, trace):
            correct = revision == dict(path=MODULE, updated=desired)
            traces = [dict(check="empty", path=MODULE, lines=[2])] if trace else []
            return dict(passed=self.names if correct else self.names[1:],
                        failed=[] if correct else ["empty"], traces=traces)

    for mode, count in zip(lab.CONDITIONS, [9, 11], strict=True):
        observer = lab.PublicChecks(Suite(), MODULE, source)
        answer = lab.respond(path, observer, mode)
        assert answer["total"] == 11 and answer["eligible"] == count
        assert answer["decision"] == "selected" and len(observer.runs) == 6
        result = grading.candidate(dict(answer=answer, observations=observer.runs), MODULE, source)
        assert result == desired
