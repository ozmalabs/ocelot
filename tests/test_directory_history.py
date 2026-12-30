"""Control the study independently of the sibling histories."""
import pytest

from evaluation.repository_coding import directory_history as study
from evaluation.repository_coding.guided_ozma import original


def test_only_two_demonstrations_and_parent_snapshots_reach_submission(tmp_path, monkeypatch):
    repo = tmp_path / "sample"
    files = {name + ".py": f"send({name})\n" for name in ("a", "b", "c", "d", "e")}
    original(repo, {**files, "subdir/f.py": "send(f)\n", "other.sh": "other\n"})
    (repo / "e.py").rename(repo / "different.txt")
    edited = {f"{name}.py": f"paint({name})\n" for name in ("a", "b", "c", "added")}
    original(repo, edited)
    monkeypatch.setattr(study, "TIPS", {"sample": study.git(repo, "rev-parse", "HEAD").strip()})
    monkeypatch.setattr(study.history, "prior", lambda base: set())
    inputs, output = tmp_path / "inputs", tmp_path / "output"
    study.prepare(tmp_path, inputs)
    name, = study.read(inputs / "inputs.json")
    assert study.read(inputs / name) == {
        "before": {p: files[p] for p in ("a.py", "b.py")},
        "after": {p: edited[p] for p in ("a.py", "b.py")},
        "inputs": {p: files[p] for p in ("c.py", "d.py", "e.py")},
    }
    # Simulate submitting in a different place with no grading key.
    (inputs / "keys.json").rename(tmp_path / "key")
    study.submit(inputs, output)
    (tmp_path / "key").rename(inputs / "keys.json")
    assert not study.grade(tmp_path, inputs, output, "earlier")["totals"]
    report = study.grade(tmp_path, inputs, output, "later")
    assert report["totals"] == dict(groups=1, prior=0, included=1, goals=1, unchanged_inputs=1, other_inputs=1)
    assert report["methods"]["text"] == dict(located=1, exact=1, wrong=0, missed=0, unchanged=1, other=1, complete=0)
    assert report["markers"]["unmarked"]["text"] == report["methods"]["text"]
    assert all(report["methods"][m]["requests"] == 1 for m in study.METHODS)
    (output / name).write_text("{}")
    with pytest.raises(RuntimeError, match="changed bytes"):
        study.grade(tmp_path, inputs, output, "later")


def test_shared_strings_must_account_for_both_edits_in_full():
    data = dict(before={"a": "cut(a)", "b": "cut(b)"}, after={"a": "do(a)", "b": "do(b)"}, inputs={"c": "cut(c)"})
    assert study.literal(data)["after"] == {"c": study.sha(b"do(c)")}
    data["before"]["b"], data["after"]["b"] = "cut(b) + cut(b)", "do(b) + cut(b)"
    assert study.literal(data)["status"] == "no_common_replacement"
    assert study.trim("aaa", "aaaa") == ("", "a")
    assert study.trim("a.b", "ab") == (".", "")


def test_pages_never_split_source_bytes_or_change_order():
    files = {str(i): "test" for i in reversed(range(9))}
    files.update(y="Ø" * 65536, z="z" * 200000)
    assert [list(g) for g in study.pages(files)] == [list("01234567"), ["8"], ["y"], ["z"]]


def test_approving_the_first_group_does_not_change_the_automatic_score():
    before = dict(a="a", b="b")
    goal = dict(a="x")
    offer = dict(status="preview", after=dict(a="x", b="b"))
    replies = dict(pages=[dict(status="question", after=before, groups=2, approved=offer)])
    auto, counts = study.predictions("auto", replies, False)
    assert counts["answers"] == 0 and study.score(before, auto, goal, set())["missed"] == 1
    answered, counts = study.predictions("auto", replies, True)
    assert counts["answers"] == 1 and study.score(before, answered, goal, set())["complete"] == 1
    assert study.score(before, {"a": "y"}, goal, set())["wrong"] == 1
    assert study.score(before, {"a": "x", "b": "y"}, goal, set())["complete"] == 0
