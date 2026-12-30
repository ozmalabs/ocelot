"""Separate a task with a hidden second insertion from a finished first edit."""
import pytest

from evaluation.repository_coding import insertion_history as replay
from evaluation.repository_coding.guided_ozma import original

PARENT = 'names = [\n    "red",\n    "blue",\n]\nchoose(red)\nchoose(blue)\n'


def edit(word, *, both):
    first = PARENT.replace('    "blue"', f'    "{word}",\n    "blue"')
    return first.replace("choose(blue)", f"choose({word})\nchoose(blue)") if both else first


def test_grading_can_charge_an_unnecessary_follow_up_and_credit_an_exact_one(tmp_path, monkeypatch):
    repo = tmp_path / "example"
    original(repo, dict.fromkeys(("a.py", "b.py", "c.py", "d.py", "e.py"), PARENT))
    original(repo, {"a.py": edit("gold", both=True), "b.py": edit("silver", both=False)})
    original(repo, {"c.py": edit("orange", both=True)})
    removed = replay.git(repo, "rev-parse", "HEAD").strip()
    original(repo, {"d.py": edit("aqua", both=True), "e.py": edit("aqua", both=True)})
    monkeypatch.setattr(replay.study, "TIPS", {"example": replay.git(repo, "rev-parse", "HEAD").strip()})
    monkeypatch.setattr(replay.study.history, "prior", lambda ref: set())
    prior = tmp_path / "prior"
    prior.mkdir()
    replay.write(prior / "keys.json", {"seen": {"id": removed}})
    folder, out = tmp_path / "tasks", tmp_path / "out"
    replay.prepare(tmp_path, prior, folder)
    keys = replay.study.read(folder / "keys.json")
    assert keys["selection"]["example"] == {"candidates": 4, "included": 3, "duplicate": 1}
    assert {r["path"]: r["part"] for r in keys["keys"].values()} == {
        "a.py": "earlier", "b.py": "earlier", "d.py": "later"}
    for name, row in keys["keys"].items():
        item = replay.study.read(folder / name)
        assert item.keys() == {"path", "original", "working"}
        assert item["working"] == edit({"a.py": "gold", "b.py": "silver", "d.py": "aqua"}[row["path"]], both=False)
    (folder / "keys.json").rename(tmp_path / "held")
    repo.rename(tmp_path / "hidden")
    replay.submit(folder, "earlier", out)
    (tmp_path / "hidden").rename(repo)
    (tmp_path / "held").rename(folder / "keys.json")
    with pytest.raises(RuntimeError, match="wrong seal"):
        replay.grade(tmp_path, folder, "later", out)
    marks = replay.grade(tmp_path, folder, "earlier", out)
    assert marks["totals"] == dict(targets=1, exact=1, controls=1, unwanted=1, questions=2, accepted=2, repeated=0)
    assert marks["hunks"]["one"]["unwanted"] == marks["hunks"]["two"]["exact"] == 1
    name = next(iter(replay.study.read(folder / "earlier.json")))
    (out / name).write_text("{}")
    with pytest.raises(RuntimeError, match="changed response"):
        replay.grade(tmp_path, folder, "earlier", out)
    (folder / name).write_text("{}")
    with pytest.raises(RuntimeError, match="changed example"):
        replay.submit(folder, "earlier", tmp_path / "second")


@pytest.mark.parametrize("bad", [
    dict(pattern="review"), dict(pattern="review", patch="x", after={"x.py": "y"}),
    dict(pattern="declined", questions=1), dict(pattern="declined", questions=2),
])
def test_unanswered_or_uncounted_patches_are_invalid(bad):
    with pytest.raises(RuntimeError, match="question and answer"):
        replay.check_response({"working": PARENT}, bad)


@pytest.mark.parametrize("word", ["x", "y"])
def test_the_within_comparison_only_accepts_a_single_trial(tmp_path, word):
    source = ("def one():\n    begin()\n    show(x)\n    log()\n"
              f"def two():\n    begin()\n    show({word})\n    log()\n")
    marker = "    show(x)"
    additional = "    prepare(x)\n" + marker
    first = source.replace(marker, additional, 1)
    item = dict(path="demo.py", original=source, working=first)
    folder = tmp_path / "tasks"
    out = tmp_path / "predictions"
    folder.mkdir()
    replay.write(folder / "earlier.json", {"demo": replay.write(folder / "demo", item)})
    replay.submit(folder, "earlier", out, within=True)
    assert replay.study.read(out / "seal.json")["within"]
    reply = replay.study.read(out / "demo")
    assert reply["questions"] == 1 and reply["accepted"] == (word == "x")
    assert replay.check_response(item, reply, within=True) == source.replace(marker, additional)
    if word == "x":
        with pytest.raises(RuntimeError, match="missing approval"):
            replay.check_response(item, dict(reply, accepted=False), within=True)
        with pytest.raises(RuntimeError, match="unexpected answer"):
            replay.check_response(item, dict(reply, questions=2), within=True)
