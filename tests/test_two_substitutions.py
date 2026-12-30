"""Check the history experiment's selection and grading without any sibling code."""
import pytest

from evaluation.repository_coding import substitution_history as one, two_substitutions as two


def test_a_second_change_cannot_be_hidden_inside_the_first_study():
    first = "p = (3, 3)\n"
    last = "p = (14, 14)\n"
    assert one.match(first, last, "python") == (("integer", "3", "14"), ["1:6", "1:9"])
    assert two.match(first, last, "python") is None
    varied = "p = (3, 7)\n"
    assert one.match(varied, last, "python") is None
    assert two.match(varied, last, "python") is None
    assert not two.match(varied, "p = [8, 10]\n", "python")
    assert not two.match(varied, "p = (8, 10)\nq = 2\n", "python")
    assert two.match(varied, "p = (8, 10)\n", "python") == (
        [("integer", "3", "8"), ("integer", "7", "10")], [{"tuple": 1}, {"tuple": 1}])


def test_partial_input_supplies_the_other_changes_and_preserves_utf8_offsets(monkeypatch):
    before = "x = 1\nf('β', 3, 7)\ncode = 7\n"
    after = "# Intro\nx = 1\ng('β', 13, 17)\ncode = 17\n"
    diff = "@@ -0,0 +1 @@\n@@ -2,2 +3,2 @@\n"
    monkeypatch.setattr(two, "git", lambda *args: diff)
    entry = dict(parent="parent", id="child", path="rates.py")
    text, scope = two.partial(None, entry, before, after, "python")
    assert text == "# Intro\nx = 1\nf('β', 3, 17)\ncode = 17\n"
    assert scope == dict(added=3, removed=2, fully_withheld_lines=0, lines_in_task=1)
    assert two.match(text, after, "python")


def test_the_same_checks_can_pass_on_a_wrong_location_or_a_finished_file():
    data = dict(working="x = 3\nf(3, 7)\n", words=[("integer", "3", "6"), ("integer", "7", "9")])
    conditions = [{"argument_list": 1}, {"argument_list": 1}]
    basic, _ = two.suite("python", data, None)
    guided, _ = two.suite("python", data, conditions)
    wrong, intended = "x = 6\nf(3, 9)\n", "x = 3\nf(6, 9)\n"
    assert not basic("cost.py", wrong)["failed"]
    assert guided("cost.py", wrong)["failed"] == ["check_0"]
    assert guided("cost.py", intended)["failed"] == []
    assert two.substitution("python", data, conditions) == two.study.sha(intended.encode())
    assert two.whole_words(data) == two.substitution("python", data, None) != two.study.sha(intended.encode())


def test_confirmation_repeats_the_winner_even_when_it_was_measured_before_a_losing_version():
    passed = dict(sources={"f": "changed"}, suite_sha256="suite", passed=["one"], failed=[])
    failed = dict(sources={"f": "other"}, suite_sha256="suite", passed=[], failed=["one"])
    two.working_files.confirmed([passed, failed, passed], passed["sources"])
    for rows in ([failed, passed], [dict(passed, suite_sha256="old"), failed, passed],
                 [failed, passed, failed], [passed, passed, failed, passed]):
        with pytest.raises(RuntimeError):
            two.working_files.confirmed(rows, passed["sources"])
