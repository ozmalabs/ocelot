"""Only the edits left after instruction count as transfer."""
from collections import Counter
import json

import pytest

from evaluation.repository_coding import second_example as study


def test_line_grading_compares_repetition_with_and_without_the_second_example():
    item = dict(parent="a\nb\nb\nc\n", working="A\nb\nb\nc\n")
    totals = Counter()
    target = "A\nB\nB\nC\n"
    assert study.line_result(item, "A\nB\nb\nC\n", target, 1, totals) == ("partial", 2, 1)
    assert totals["applied"] == 1
    assert totals["literal_correct"] == 0 and totals["reviewed_correct"] == 1
    assert totals["literal_withheld"] == totals["reviewed_partial"] == 1
    with pytest.raises(RuntimeError, match="accepted answer"):
        study.line_result(item, "A\nX\nb\nC\n", target, 1, Counter())


def test_kept_line_is_protected_in_the_reviewed_baseline_only():
    item = dict(parent="a\na\na\n", working="A\na\na\n")
    totals = Counter()
    assert study.line_result(item, item["working"], item["working"], None, totals, 1) == ("nothing_left", 0, 0)
    assert totals["literal_unwanted"] == 2 and totals["reviewed_unwanted"] == 1
    assert totals["unwanted"] == 0


@pytest.mark.parametrize(("result", "status", "applied", "correct"), [
    ("A b c", "withheld", 0, 0),
    ("A b C", "withheld", 1, 0),
    ("A B c", "complete", 0, 1),
    ("A B C", "complete", 1, 1),
    ("A b X", "wrong", 0, 0),
    ("A b C ", "wrong", 0, 0),
])
def test_call_grading_never_credits_an_answer_or_ignores_surrounding_bytes(result, status, applied, correct):
    item = dict(parent="a b c", working="A b c")
    edits = [(0, 1, "A"), (2, 3, "B"), (4, 5, "C")]
    totals = Counter()
    assert study.call_result(item, result, edits, 2, totals) == (status, 1, correct)
    assert totals["applied"] == applied and totals["correct"] == correct


def test_question_answer_and_independent_application_with_pinned_artifacts(tmp_path):
    path = tmp_path / "first"
    item = dict(parent="f(1)\nf(2)\nf(3)\n", path="f.py", working="g(1)\nf(2)\nf(3)\n")
    target = "g(1)\ng(2)\ng(3)\n"
    record = dict(group="lines", input=study.write(path.with_suffix(".json"), item),
                  held=study.write(path.with_suffix(".held"), target), unit=None)
    study.write(tmp_path / "selection.json", {"first": record})
    study.ask(tmp_path)
    assert not json.loads(path.with_suffix(".ask").read_bytes())["patch"]
    study.answer(tmp_path)
    study.grade(tmp_path)
    report = json.loads((tmp_path / "grade.json").read_bytes())["counts"]["lines"]
    assert report["files"] == report["questions"] == report["use"] == report["applied"] == 1
    assert report["complete"] == report["remaining"] == report["correct"] == 1
    path.with_suffix(".ask").write_text("{}")
    with pytest.raises(RuntimeError):
        study.grade(tmp_path)


def test_larger_files_are_graded_only_on_their_isolated_replacements(tmp_path):
    from evaluation.repository_coding import mixed_history as mixed
    from evaluation.repository_coding.guided_ozma import original
    from evaluation.repository_coding.transfer.inputs import git

    path = "src/labels.py"
    code = "first = label\nleft()\nlast = label\nright()\n"
    repo = tmp_path / "sample"
    original(repo, {path: code})

    def commit(body):
        (repo / path).write_text(body)
        git(repo, "-c", "user.name=Teacher", "-c", "user.email=teacher@example.org",
            "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", "commit", "-qam", "Update labels")
        return git(repo, "rev-parse", "HEAD").strip()

    projected = code.replace("label", "name")
    actual = projected + "new_line()\n"
    first = commit(actual)
    entry, = mixed.inventory(repo, first, set())
    before, reference, pairs = mixed.load(repo, entry)
    assert before == code and reference == actual
    assert mixed.study.teach(code, pairs) == projected
    assert mixed.study.teach(code, pairs[:1]) == code.replace("label", "name", 1)
    second = commit("prefix()\n" + actual.replace("first = name\nleft()", "x = 4\ncall(x)"))
    entry, = mixed.inventory(repo, second, {first})
    assert mixed.load(repo, entry) == "larger_replacement"


def test_first_hunk_keeps_offsets_after_reflow_and_declines_partial_sources():
    from evaluation.repository_coding.first_hunk import split

    before, after = "one\ntwo\nthree", "A\nB\ntwo\nC\n"
    assert split(before, after, [(1, 1, 1, 2), (3, 1, 4, 1)]) == ("A\nB\ntwo\nthree", ["one\n", "A\nB\n"])
    assert split(before, after, [(1, 1, 1, 2), (2, 0, 4, 1)]) == "not_replacements"
    with pytest.raises(RuntimeError, match="reconstruct"):
        split(before, after, [(1, 1, 1, 2)])


def test_automatic_view_proposals_precede_the_held_file_and_are_scored_per_choice(tmp_path):
    from evaluation.repository_coding import field_views as views
    from evaluation.repository_coding.first_hunk import load
    from evaluation.repository_coding.guided_ozma import original
    from evaluation.repository_coding.transfer.inputs import git

    path = "labels.py"
    repo = tmp_path / "repo"
    code = "open_file(a)\n# second\nopen_file(b)\n# third\nopen_file(c)\n"
    original(repo, {path: code})
    expected = code
    for name in "abc":
        expected = expected.replace(f"({name})", f'({name}, "read {name}")')
    (repo / path).write_text(expected)
    git(repo, "-c", "user.name=Teacher", "-c", "user.email=teacher@example.org",
        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", "commit", "-qam", "Add labels")
    info, held = load(repo, dict(parent="HEAD^", id="HEAD", path=path))
    assert held == expected and info["count"] == 3 and info["public"]["unit"] is None
    ref = study.write(tmp_path / "case.json", info["public"])
    index = study.write(tmp_path / "public.json", dict(case=ref))
    answers = tmp_path / "answers.json"
    views.submit(tmp_path, answers, auto=True)
    case = json.loads(answers.read_bytes())["answers"]["case"]
    assert case["word"] and case["matched"] == ["3:1", "5:1"]
    pin = study.write(tmp_path / "case.held", expected)
    study.write(tmp_path / "selection.json", dict(public=index, cases=dict(case=dict(held=pin, group="many"))))
    report = tmp_path / "report.json"
    views.grade(tmp_path, answers, report)
    choices = json.loads(report.read_bytes())["choices"]["case"]
    assert choices["carry"]["exact"] and not choices["fixed"]["exact"] and not choices["keep"]["exact"]
    assert choices["carry"]["scores"]["correct"] == choices["carry"]["scores"]["accepted"] == 1
    assert choices["fixed"]["scores"]["rejected"] == 1
    (tmp_path / "case.held").write_text('"changed"')
    with pytest.raises(RuntimeError, match="changed input"):
        views.grade(tmp_path, answers, tmp_path / "changed.json")
