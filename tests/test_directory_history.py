"""Control the study independently of the sibling histories."""
from collections import Counter, defaultdict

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
    guided = tmp_path / "guided"
    (inputs / "keys.json").rename(tmp_path / "key")
    study.submit(inputs, guided, answer=output)
    (tmp_path / "key").rename(inputs / "keys.json")
    scored = study.grade(tmp_path, inputs, guided, "later")
    assert scored["initial"] == report["predictions"] and scored["methods"]["auto"] == report["methods"]["auto"]
    assert scored["methods"]["auto+carry"]["no_question"] == 1
    with pytest.raises(RuntimeError, match="wrong initial run"):
        study.submit(inputs, tmp_path / "again", answer=guided)
    (output / name).write_text("{}")
    with pytest.raises(RuntimeError, match="changed initial prediction"):
        study.submit(inputs, tmp_path / "changed", answer=output)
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


def test_one_response_travels_to_another_page_after_restart():
    def example(name, values, extra=""):
        return (f"def manual(mode):\n    {name}, count = tag({values}{extra})\n"
                f"    return {name}\n")

    before = {letter + ".py": example(letter, "path, limit(n)") for letter in ("a", "b")}
    after = {letter + ".py": example(letter, "path, limit(n)", ", mode=mode") for letter in ("a", "b")}
    inputs = {f"c{i}.py": example(f"task{i}", f"path{i}, cap(n{i})") for i in range(9)}
    item = dict(before=before, after=after, inputs=inputs)
    raw = study.exercise(item, "auto")
    assert len(raw["pages"]) == 2 and all(p["questions"] == 1 for p in raw["pages"])
    guided = study.carry_once(item, raw)
    assert guided["outcome"] == "answered" and guided["index"] == 0
    assert not any(p["questions"] for p in guided["pages"])
    parents = {p: study.sha(text.encode()) for p, text in inputs.items()}
    wanted = {f"c{i}.py": study.sha(example(f"task{i}", f"path{i}, cap(n{i})", ", mode=mode").encode())
              for i in (0, 8)}
    detail = defaultdict(Counter)
    result = study.score_answer(parents, wanted, {"c2.py"}, raw, guided, detail)
    assert result["exact"] == 2 and result["unchanged"] == 6 and result["other"] == 1
    assert detail["answered_page"] == dict(inputs=8, goals=1, after_exact=1, after_other=1, after_unchanged=6)
    assert detail["fresh_pages"] == dict(inputs=1, goals=1, after_exact=1)
    assert study.predictions("auto", raw, False)[0] == parents
    raw["pages"][0]["questions"] = 100
    with pytest.raises(RuntimeError, match="changed unanswered page"):
        study.carry_once(item, raw)


def test_no_second_attempt_when_the_first_question_cannot_be_answered(monkeypatch):
    teaching = dict(lessons=[1])
    page = dict(questions=1)
    baseline = dict(teaching=teaching, pages=[page, page])
    calls = []

    def isolated(state, method, sources, **kwargs):
        calls.append(list(sources))
        return page.copy() if kwargs.get("carry") else teaching

    monkeypatch.setattr(study, "isolated", isolated)
    item = dict(before={}, after={}, inputs={str(i): "sample" for i in range(9)})
    assert study.carry_once(item, baseline) == dict(outcome="no_offer")
    assert calls == [[], list("01234567")]


def test_directory_control_requires_the_actual_patch_to_reproduce_one_file():
    from evaluation.repository_coding.directory_controls import confirm

    old, new = "read(x)\n", "read(x, y)\n"
    item = {"inputs": {"target.py": old, "other.py": old}}
    answer = {"after": {"target.py": study.sha(new.encode()), "other.py": study.sha(old.encode())},
              "patch": "--- a/target.py\n+++ b/target.py\n@@ -1 +1 @@\n-" + old + "+" + new}
    replies = {"carry": dict(index=0, outcome="answered", pages=[answer])}
    receipt = confirm(item, replies, "carry", "target.py", old, new)
    assert receipt["files"] == 2 and receipt["after"] == study.sha(new.encode())
    with pytest.raises(RuntimeError, match="wrong target"):
        confirm(item, replies, "carry", "target.py", new, old)
    replies["carry"]["index"] = 1
    with pytest.raises(RuntimeError, match="missing answer"):
        confirm(item, replies, "carry", "target.py", old, new)
    replies["carry"]["index"] = 0
    answer["patch"] = ""
    with pytest.raises(RuntimeError, match="applied bytes"):
        confirm(item, replies, "carry", "target.py", old, new)
    answer["after"]["other.py"] = study.sha(new.encode())
    with pytest.raises(RuntimeError, match="wrong page"):
        confirm(item, replies, "carry", "target.py", old, new)


def test_one_file_trial_counts_confirmations_on_unchanged_controls(tmp_path, monkeypatch):
    from evaluation.repository_coding import directory_trial as trial

    repo = tmp_path / "sample"

    def source(name):
        return f"def {name}(x):\n    y = x.strip()\n    return y\n"

    before = {name + ".py": source(name) for name in "abcde"}
    original(repo, before)
    after = {p: before[p].replace("y = x", "from cleaner import normalise\n\n    y = normalise(x)")
             for p in ("a.py", "b.py", "c.py")}
    original(repo, after)
    monkeypatch.setattr(study, "TIPS", {"sample": study.git(repo, "rev-parse", "HEAD").strip()})
    monkeypatch.setattr(study.history, "prior", lambda base: set())
    history, paired = tmp_path / "history", tmp_path / "both"
    inputs, output = tmp_path / "inputs", tmp_path / "output"
    study.prepare(tmp_path, history)
    # This fixture has only one revision. Check the exclusion, then use it as the earlier group.
    trial.select(history, tmp_path / "excluded")
    assert study.read(tmp_path / "excluded" / "inputs.json") == {}
    keys = history / "keys.json"
    tasks = study.read(keys)
    group, = tasks.values()
    group["part"] = "earlier"
    keys.rename(tmp_path / "original.json")
    study.write(keys, tasks)
    trial.select(history, inputs)
    indices = study.read(inputs / "inputs.json")
    assert len(indices) == 2
    for index in indices:
        case = study.read(inputs / index)
        assert set(case) == {"before", "after", "inputs"}
        assert case["inputs"] == {p: before[p] for p in ("c.py", "d.py")}
        path, = case["before"]
        assert case["after"] == {path: after[path]}
    study.submit(history, paired)
    history.rename(tmp_path / "hidden")
    trial.submit(inputs, output)
    (tmp_path / "hidden").rename(history)
    report = trial.grade(tmp_path, history, paired, inputs, output)["results"]["unmarked"]
    assert report["single"]["miss"] == 2 and not report["single"]["unwanted"]
    assert report["target"]["answers"] == report["control"]["answers"] == 2
    assert report["answered"]["exact"] == report["answered"]["unwanted"] == 2
    again = tmp_path / "again"
    (history / "keys.json").rename(tmp_path / "hidden.json")
    trial.follow(inputs, output, again)
    (tmp_path / "hidden.json").rename(history / "keys.json")
    bundle = trial.grade(tmp_path, history, paired, inputs, output, rows=again)
    extra = bundle["results"]["unmarked"]
    assert extra["continued"] == extra["answered"]
    assert extra["follow_target"]["attempts"] == extra["follow_control"]["attempts"] == 2
    assert not extra["follow_target"]["answers"] and not extra["follow_control"]["answers"]
    (again / index).write_bytes(b"{}")
    with pytest.raises(RuntimeError, match="changed follow-up"):
        trial.grade(tmp_path, history, paired, inputs, output, rows=again)
    (output / index).write_bytes(b"{}")
    with pytest.raises(RuntimeError, match="changed prediction"):
        trial.grade(tmp_path, history, paired, inputs, output)
    with pytest.raises(RuntimeError, match="changed prediction"):
        trial.follow(inputs, output, tmp_path / "invalid")


def test_follow_replays_the_first_patch_and_checks_the_second():
    from domains.code_practice import _patch
    from evaluation.repository_coding import directory_trial as trial

    source = 'names = [\n    "fern",\n    "pine",\n]\nsell(fern)\nsell(pine)\n'
    first = source.replace('    "pine",', '    "ivy",\n    "pine",')
    second = first.replace("sell(pine)", "sell(ivy)\nsell(pine)")
    path = "shop.py"
    row = dict(status="preview", patch=_patch(path, source, first), after={path: study.sha(first.encode())})
    page = trial.continuation(path, source, row)
    assert page["evidence"]["pairs"] == 2
    assert page["questions"] == 1 and not page["repeated"]
    assert page["patch"] == _patch(path, first, second) and page["after"] == {path: study.sha(second.encode())}
    row["after"][path] = study.sha(second.encode())
    with pytest.raises(RuntimeError, match="wrong result"):
        trial.continuation(path, source, row)
