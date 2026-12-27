"""Check syntax transfer separately from whole-file historical reproduction."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import sha, suite_checks
from evaluation.repository_coding.transfer import worked_inputs as inputs
from scripts import ocelot_code as cli

REPORTS = Path(__file__).resolve().parents[1] / "evaluation/reports/ocelot_transfer_20261227/worked"


def test_worked_inputs_and_splits():
    raw = (REPORTS / "selection.json").read_bytes()
    assert sha(raw) == "934d1fade4ce37274ab870dd2a4eddb7c53aaba2a2a3390c5fa14cf8d72a5183"
    data = json.loads(raw)
    assert data["base"] == inputs.BASE and data["order"] == inputs.ORDER
    assert set(data["projects"]) == set(inputs.TIPS)
    cases = []
    development = 0
    for name, project in data["projects"].items():
        assert 0 < sum(project["entries"].values()) <= data["window"] == inputs.WINDOW
        assert project["tip"] == inputs.TIPS[name]
        rows = project["development"] + project["review"]
        assert len(project["development"]) == len(rows) // 3
        assert project["files"] == len(rows) + sum(project["exclusions"].values())
        assert len(rows) == len({row["path"] for row in rows}) <= inputs.LIMIT
        assert rows == sorted(rows, key=inputs.order)
        assert all(inputs.CODE.fullmatch(row["path"]) for row in rows)
        cases.extend(rows)
        development += len(project["development"])
    assert (development, len(cases)-development) == (17, 38)
    for field in ("pair_sha256", "source_sha256", "id", "input_sha256"):
        assert len({r[field] for r in cases}) == len(cases)


def test_two_nonadjacent_line_replacements_are_required():
    original = "  first()\n  hold()\n  third()\n"
    updated = original.replace("()", "(3)")
    assert not inputs.pairs(original, updated)
    assert inputs.pairs(original, updated, adjacent=True) == [
        (1, "first()", "first(3)"), (2, "hold()", "hold(3)"), (3, "third()", "third(3)")]
    assert not inputs.pairs(original, original.replace("first", "foo"))
    new = updated.replace("hold(3)", "hold()")
    assert inputs.pairs(original, new) == [(1, "first()", "first(3)"), (3, "third()", "third(3)")]
    for invalid in ("  # first", " first", "  `first`", "  \n   first"):
        assert not inputs.pairs(original, new.replace("  first", invalid))


@pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"), reason="build editor and install bwrap")
def test_replay_ticks_both_calls_and_keeps_the_other_queue(tmp_path, capsys):
    code = """def submit(value, *, urgent=False):
    return value, urgent


def first(item):
    return submit(item)


def second(entry):
    return submit(entry)


def other(entry):
    return submit(entry, urgent=False)
"""
    files = {"lib/queues.py": code, "lib/stub.py": "def log(value): return value\n"}
    change = "In lib/queues.py\nRepeat line 6 from `return submit(item)` to `return submit(item, urgent=True)`."
    result = coding.discover("Make both submissions urgent.", files, instructions=change)
    assert result["status"] == "proposed", result["reason"]
    revision, = result["revisions"]
    assert revision["path"] == "lib/queues.py"
    assert "submit(entry, urgent=True)" in revision["updated"]
    cli.explain(result["native_graph"])
    trace = capsys.readouterr().err
    assert "matches lines 6, 10" in trace and "Carry the bindings for item" in trace
    test = tmp_path / "test_queues.py"
    test.write_text("""import unittest
import queues


class Orders(unittest.TestCase):
    def test_one(self):
        self.assertEqual(queues.first(1), (1, True))

    def test_two(self):
        self.assertEqual(queues.second(2), (2, True))

    def test_old(self):
        self.assertEqual(queues.other(3), (3, False))
""")
    with suite_checks(files, [test], python_root="lib") as observer:
        before = observer.measure()
        after = observer.measure(revision)
    assert len(before["failed"]) == 2 and len(before["passed"]) == 1
    assert not after["failed"] and len(after["passed"]) == 3


def test_scoring_excludes_the_supplied_line_and_counts_errors():
    from evaluation.repository_coding.transfer import worked_grade as grade

    case = dict(source="say(1)\nprint(1)\nsay(1)\nwait()\n", line=1, old="say(1)", new="say(2)")
    target = "say(2)\nprint(1)\nsay(2)\nwait()\n"
    assert grade.compare(case, target, grade.literal(case, True)) == {
        "grade": "complete", "required": 1, "located": 1, "correct": 1, "extra": 0, "missed": 0, "incorrect": 0}
    assert grade.compare(case, target, grade.literal(case, False)) == {
        "grade": "wrong", "required": 1, "located": 1, "correct": 1, "extra": 1, "missed": 0, "incorrect": 0}
    assert grade.compare(case, target, target.replace("say(2)\nwait", "say(3)\nwait"))["incorrect"] == 1
    assert grade.compare(case, target, case["source"].replace("1", "2", 1))["grade"] == "abstained"
    assert grade.compare(case, target, None)["missed"] == 1
    assert grade.compare(case, target.replace("wait()", "end()"), target)["grade"] == "partial"
    assert grade.literal(dict(case, new="say(12)"), False) is None
    assert grade.core("héllo()", "héllo(1)") == ("", "1")


@pytest.mark.parametrize("part", ("development", "review"))
def test_frozen_experiment_retains_scores_and_wrong_proposals(part):
    from evaluation.repository_coding.transfer import worked, worked_grade

    inputs = json.loads((REPORTS / "selection.json").read_bytes())
    submitted = (REPORTS / f"{part}.json").read_bytes()
    answer = json.loads(submitted)
    graded = (REPORTS / f"{part}-grade.json").read_bytes()
    report = json.loads(graded)
    assert answer["selection_sha256"] == report["selection_sha256"] == worked.SELECTION
    assert answer["seconds"] == worked.SECONDS and report["answers_sha256"] == sha(submitted)
    assert answer["engine_sha256"] == "772a747cc4a390f9d7cb11cda9363be1d1c419d7a6933d676863d2e0727bfed0"
    if part == "review":
        assert sha(graded) == "6d9922f8ca8d115ae713328c9b3891994c496aa683a6b20cded302a13cb26bdb"
    expected = [r for project in inputs["projects"].values() for r in project[part]]
    for original, user, grade in zip(expected, answer["cases"], report["cases"], strict=True):
        assert original["id"] == user["id"] == grade["id"] and original["test"] == grade["test"]
        assert user["input_sha256"] == original["input_sha256"]
        assert (user["status"] == "proposed") == bool(grade["production_sha256"])
        assert (original["reference_sha256"] == grade["production_sha256"]) == (grade["editor"]["grade"] == "complete")
        for name in worked_grade.METHODS:
            score = grade[name]
            assert score["grade"] in worked_grade.GRADES
            assert score["located"] == score["correct"] + score["incorrect"]
            assert score["required"] == score["located"] + score["missed"] == grade["editor"]["required"]
            assert (score["grade"] == "wrong") == bool(score["incorrect"] + score["extra"])
    for group, totals in report["totals"].items():
        rows = [r for r in report["cases"] if {"all": True, "other": not r["test"], "tests": r["test"],
                                              "common": r["common"]}[group]]
        assert totals == {name: worked_grade.totals(rows, name) for name in worked_grade.METHODS}


@pytest.fixture
def queues(tmp_path):
    source = """run([tool, 'mode', 'old'])
args = [tool, 'mode', 'old', flag]
other([tool, 'format', 'old'])
"""
    root = tmp_path / "project"
    root.mkdir()
    (root / "queue.py").write_text(source)
    for args in [("init", "-q"), ("add", "queue.py"),
                 ("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "setup")]:
        subprocess.run(["git", *args], cwd=root, check=True)
    return root, source


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_confirm_a_list_position_from_a_saved_question(tmp_path, capsys, queues):
    root, source = queues
    before, after = tmp_path / "first", tmp_path / "next"
    base = ["--root", str(root), "--file", "queue.py", "--json"]
    example = "Repeat line 1 from `run([tool, 'mode', 'old'])` to `run([tool, 'mode', 'new'])`."
    assert cli.main([*base, "--ticket", "Use the new mode.", "--instruction", "In queue.py",
                     "--instruction", example, "--save-session", str(before)]) == 2
    original = before.read_bytes()
    first = json.loads(capsys.readouterr().out)
    assert "in matching lists at 2 matches" in first["reason"] and not first["patch"]
    answer = [*base, "--load-session", str(before), "--clarify", str(first["request_id"]), "--prepend"]
    assert cli.main([*answer, "--instruction", "In matching lists at 3 matches."]) == 2
    assert not json.loads(capsys.readouterr().out)["patch"]
    assert cli.main([*answer, "--instruction", "In matching lists at 2 matches.", "--explain",
                     "--save-session", str(after)]) == 0
    text = capsys.readouterr()
    assert "Match list item 3 from line 1 at lines 1, 2. 2 edits pending." in text.err
    result = json.loads(text.out)
    assert first["request_id"] == result["clarifies"] != result["request_id"]
    assert result["instructions"] == f"In queue.py\n{example[:-1]} in matching lists at 2 matches."
    assert result["revisions"][0]["updated"] == source.replace("'old'", "'new'", 2)
    assert original == before.read_bytes() and after.is_file() and (root / "queue.py").read_text() == source


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_repeat_only_the_remaining_work_and_replay_the_recorded_request(tmp_path, capsys, queues):
    root, source = queues
    path = root / "queue.py"
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    # Deliberately stage different bytes. Only the chosen commit and working file count.
    path.write_text(source + "extra()\n")
    subprocess.run(["git", "add", "queue.py"], cwd=root, check=True)
    working = source.replace("'old'", "'new'", 1)
    path.write_text(working)
    base = ["--root", str(root), "--file", "queue.py", "--json"]
    assert cli.main([*base, "--repeat-edit"]) == 2
    question = json.loads(capsys.readouterr().out)
    assert "in matching lists at 2 matches" in question["reason"]
    assert question["example"]["commit"] == commit
    saved = tmp_path / "proposal"
    assert cli.main([*base, "--repeat-edit", "--explain", "--instruction", "In matching lists at 2 matches.",
                     "--revision", commit, "--save-session", str(saved)]) == 0
    preview = capsys.readouterr()
    assert "at lines 1, 2. 1 edit pending." in preview.err
    result = json.loads(preview.out)
    assert result["example"] == dict(engine=result["engine"], path="queue.py", line=1, commit=commit,
                                     original_sha256=sha(source.encode()), working_sha256=sha(working.encode()))
    assert result["revisions"][0]["before"] == sha(working.encode())
    assert result["revisions"][0]["updated"] == source.replace("'old'", "'new'", 2)
    assert "+run(" not in result["patch"] and "+args = " in result["patch"]
    assert cli.main([*base, "--load-session", str(saved), "--replay", str(result["request_id"])]) == 0
    assert json.loads(capsys.readouterr().out)["patch"] == result["patch"]
    assert path.read_text() == working
    assert subprocess.check_output(["git", "show", ":queue.py"], cwd=root).decode() == source + "extra()\n"


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_working_example_requires_one_concrete_change_and_one_regular_file(queues, capsys):
    root, source = queues
    path = root / "queue.py"
    base = ["--root", str(root), "--repeat-edit", "--file", "queue.py"]
    for extra in [[], ["--file", "another.py"], ["--ticket", "x"], ["--prepare"], ["--apply"],
                  ["--instruction", "x", "--instruction", "y"], ["--instructions-file", "other"]]:
        with pytest.raises(SystemExit) as exc:
            cli.main([*base, *extra])
        assert exc.value.code == 2
    capsys.readouterr()
    path.write_text(source.replace("old", "new"))
    with pytest.raises(SystemExit):
        cli.main(base)
    assert "exactly one existing line" in capsys.readouterr().err
    path.rename(root / "other.py")
    path.symlink_to(root / "other.py")
    with pytest.raises(SystemExit):
        cli.main(base)
    assert "regular, unlinked source" in capsys.readouterr().err


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_only_compose_an_answer_with_one_unqualified_example():
    source = ("def set_cold():\n    mode = 'Mixed'\n\ndef get_cold():\n    mode = 'Mixed'\n"
              "\ndef set_warm():\n    mode = 'Mixed'\n")
    files = {"modes.py": source}
    example = "Repeat line 2 from `mode = 'Mixed'` to `mode = 'Cold'`."
    prior = "In modes.py\n" + example

    def submit(answer, plan=prior):
        return coding.discover("Repeat the setting.", files, instructions=answer + "\n" + plan)

    confirmed = submit("In functions matching Cold.")
    assert confirmed["revisions"][0]["updated"] == source.replace("Mixed", "Cold", 2)
    assert submit("At 3 matches.")["revisions"][0]["updated"] == source.replace("Mixed", "Cold")
    assert submit("In functions matching Cold at 2 matches.")["patch"] == confirmed["patch"]
    for answer, plan in [
        ("In functions matching warm.", prior),
        ("In functions matching Cold.", prior + "\n" + example),
        ("In functions matching Cold.", prior[:-1] + " at 3 matches."),
        ("In functions matching Cold.", "In matching file\n" + example),
        ("In functions matching Cold and warm.", prior),
        ("In functions matching Cold.", "In modes.py\n" + prior),
    ]:
        result = submit(answer, plan)
        assert result["status"] == "needs_clarification" and not result["patch"]


@pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build editor")
def test_select_specific_matches_in_a_saved_question_and_in_the_working_file(queues, tmp_path, capsys):
    root, _ = queues
    path = root / "queue.py"
    source = "".join(f"def {phase}():\n    show('pending')\n" for phase in ("waiting", "sent", "opened"))
    path.write_text(source)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                    "commit", "-qam", "phase checks"], cwd=root, check=True)
    example = "Repeat line 4 from `show('pending')` to `show('ready')`."
    saved = tmp_path / "question"
    base = ["--root", str(root), "--file", "queue.py", "--json"]

    def invoke(status, *args):
        assert cli.main([*base, *args]) == status
        captured = capsys.readouterr()
        return json.loads(captured.out), captured.err

    first, _ = invoke(2, "--ticket", "Show when a message is ready.", "--instruction", "In queue.py",
                      "--instruction", example, "--save-session", str(saved))
    assert not first["patch"] and "different functions" in first["reason"]
    choice, = [node["attrs"] for node in first["native_graph"]["nodes"] if node["type"] == "CodeWorkedLineChoice"]
    assert (choice["sites"], choice["line"], choice["pending"]) == ("2, 4, 6", "4", "3")
    original = saved.read_bytes()
    request = ["--load-session", str(saved), "--clarify", str(first["request_id"]), "--prepend", "--instruction"]
    for bad in ["At lines 2 6.", "At lines 4, 5.", "At lines 4 4.", "At lines 4,6,8."]:
        assert not invoke(2, *request, bad)[0]["patch"]
    confirmed, trace = invoke(0, *request, "At lines 4, 6.", "--explain")
    assert "Only the selected lines" in trace and "matches lines 4, 6" in trace
    target = source.replace("pending", "ready").replace("ready", "pending", 1)
    assert confirmed["clarifies"] == first["request_id"] and saved.read_bytes() == original
    assert confirmed["revisions"][0]["updated"] == target and path.read_text() == source
    working = target.replace("opened():\n    show('ready')", "opened():\n    show('pending')")
    path.write_text(working)
    question, _ = invoke(2, "--repeat-edit")
    assert not question["patch"] and "2, 4, 6" in question["reason"]
    answered = tmp_path / "answer"
    reply, trace = invoke(0, "--repeat-edit", "--instruction", "At lines 4 6.", "--save-session", str(answered),
                          "--explain")
    assert "matches lines 4, 6. 1 edit pending." in trace
    assert reply["revisions"][0]["updated"] == target and path.read_text() == working
    assert reply["patch"].count("+    show('ready')") == 1
    replay = ["--load-session", str(answered), "--replay", str(reply["request_id"])]
    assert invoke(0, *replay)[0]["patch"] == reply["patch"]
    path.write_text(working.replace("opened():\n    show", "opened():\n    render"))
    assert not invoke(2, *replay)[0]["patch"]


def test_replay_only_withdraws_wrong_suggestions_before_scope_answers():
    from evaluation.repository_coding.transfer import worked, worked_followup as later, worked_grade as grade
    from evaluation.repository_coding.transfer.inputs import digest

    followup = json.loads((REPORTS / "followup.json").read_bytes())
    assert followup["selection_sha256"] == worked.SELECTION
    selection = json.loads((REPORTS / "selection.json").read_bytes())
    reviewed = {row["id"]: row for project in selection["projects"].values() for row in project["review"]}
    for part in worked.PARTS:
        replay = followup["replay"][part]
        raw = (REPORTS / f"{part}-grade.json").read_bytes()
        assert sha(raw) == replay["original_sha256"] == later.GRADES[part]
        previous = json.loads(raw)["cases"]
        assert replay["withdrawn"] == [r["id"] for r in previous if r["editor"]["grade"] == "wrong"]
        expected = []
        for record in previous:
            row = {k: record[k] for k in ("id", "editor", "production_sha256")}
            if row["id"] in replay["withdrawn"]:
                required = row["editor"]["required"]
                row["production_sha256"] = None
                row["editor"] = dict(grade="abstained", required=required, missed=required,
                                     correct=0, extra=0, incorrect=0, located=0)
            expected.append(row)
        assert replay["cases_sha256"] == digest(expected)
        assert replay["totals"] == grade.totals(expected, "editor")
    guided = followup["after_inspection"]
    assert guided.keys() == later.ANSWERS.keys() and sorted(len(r["lines"]) for r in guided.values()) == [2, 4]
    for key, answer in guided.items():
        assert reviewed[key]["test"] and reviewed[key]["reference_sha256"] == answer["production_sha256"]
        assert answer["second_pass"] == "already_satisfied"
        assert answer["answer"] == later.ANSWERS[key] and len(answer["answer"].encode()) == answer["answer_bytes"]


def test_controls_are_distinct_and_the_initial_unwanted_changes_are_preserved():
    from evaluation.repository_coding.transfer import worked, working

    control = (REPORTS / "controls.json").read_bytes()
    assert sha(control) == worked.CONTROLS
    controls = json.loads(control)
    assert controls["base"] == inputs.CONTROL_BASE and controls["cap"] == 25
    cases = json.loads((REPORTS / "selection.json").read_bytes())
    records = []
    for project, previous in cases["projects"].items():
        group = controls["projects"][project]
        assert group["tip"] == previous["tip"]
        trial = group["controls"]
        assert trial == sorted(trial, key=inputs.order)
        assert len(trial) == len(set(r["path"] for r in trial)) <= controls["cap"]
        assert group["files"] == len(trial) + sum(group["exclusions"].values())
        combined = previous["development"] + previous["review"] + trial
        assert len(combined) == len({r["path"] for r in combined})
        records.extend(combined)
    assert len(records) == 130
    for key in ("id", "pair_sha256", "source_sha256", "input_sha256"):
        assert len(records) == len({r[key] for r in records})
    assert working.start(dict(source="  f(1)\nf(1)\n", line=1, old="f(1)", new="f(2)")) == "  f(2)\nf(1)\n"
    first, after = [json.loads((REPORTS / name).read_bytes()) for name in ("working.json", "working-guard.json")]
    assert first["selection_sha256"] == after["selection_sha256"] == worked.SELECTION
    assert first["controls_sha256"] == after["controls_sha256"] == worked.CONTROLS
    for outcome in (first, after):
        for part in worked.PARTS:
            stats = outcome["results"][part]
            graded = json.loads((REPORTS / "followup.json").read_bytes())
            assert stats["totals"] == graded["replay"][part]["totals"]
            assert stats["further_lines"] == stats["totals"]["correct"]
            assert stats["files"] == sum(stats["statuses"].values())
            assert stats["example_bytes"] == sum(
                case["instruction_bytes"] for case in json.loads((REPORTS / f"{part}.json").read_bytes())["cases"])
        for key, row in outcome["confirmed"].items():
            original = graded["after_inspection"][key]
            assert row["production_sha256"] == original["production_sha256"]
            assert row["further_lines"] == original["lines"][1:]
        assert outcome["confirmed"].keys() == graded["after_inspection"].keys()
    old, new = [r["results"].pop("controls") for r in (first, after)]
    assert first["results"] == after["results"] and first["confirmed"] == after["confirmed"]
    assert old["files"] == new["files"] == 75 and old["statuses"]["proposed"] == 3
    assert old["further_lines"] == sum(len(r["further_lines"]) for r in old["suggestions"]) == 6
    assert new["statuses"] == {"needs_clarification": 75} and not new["suggestions"]


def test_latest_subjects_are_a_separate_first_attempt():
    from evaluation.repository_coding.transfer import update_review, updates

    raw = (REPORTS / "seven.json").read_bytes()
    answers = json.loads(raw)
    review = json.loads((REPORTS / "seven-review.json").read_bytes())
    assert sha(raw) == review["answers_sha256"]
    assert answers["engine_sha256"] == json.loads((REPORTS / "working.json").read_bytes())["engine_sha256"]
    assert answers["totals"] == {"needs_clarification": 7}
    assert answers["cases"][0]["parent"] == updates.THIRD["ozma-sdk"][1]
    assert answers["cases"][-1]["id"] == "0c106d4bae5d78e3dcef2502084b82179c706d9d"
    assert [r["id"] for r in answers["cases"]] == [r["id"] for r in review["cases"]]
    assert review["totals"]["ozma-sdk"] == update_review.totals(review["cases"])
    assert review["selected"]["ozma-sdk"]["id"] == answers["cases"][0]["id"]


def test_new_attempt_keeps_initial_errors_separate_from_guided_answers():
    from evaluation.repository_coding.transfer import working_check

    sealed = (REPORTS / "release-seal.json").read_bytes()
    graded = (REPORTS / "release-grade.json").read_bytes()
    assert sha(sealed) == "2f1edcec5e7e2abba03396ed611fb95546b7b29f3e7be1fdcdd3f54f2e163673"
    assert sha(graded) == "35604df8aefb69c5292d14bb9f58551710e0c1dc5021b2f2b8cf91f2e644544c"
    first, grades = json.loads(sealed), json.loads(graded)
    later = json.loads((REPORTS / "release-followup.json").read_bytes())
    for run, results in [(first, grades), (later["replay"], later["grades"])]:
        assert run["base"] == working_check.BASE and run["tips"] == working_check.TIPS
        assert first["selection_sha256"] == run["selection_sha256"] == results["selection_sha256"]
        assert not results["errors"] and run["answers_sha256"] == results["answers_sha256"]
        assert sum(run["statuses"].values()) == 62 and run["statuses"]["proposed"] == len(results["suggestions"])
        for key, n in [("multiple", 28), ("single", 34)]:
            assert sum(run["counts"][key].values()) == results["groups"][key]["files"] == n
        assert results["groups"] == grades["groups"] and results["groups"]["multiple"]["adjacent"] == 18
        for metric in ("multiple", "unwanted"):
            for baseline in ("line", "literal"):
                assert results[metric][baseline] == grades[metric][baseline]
    assert grades["unwanted"]["editor"] == {"files": 1, "lines": 2}
    assert later["grades"]["unwanted"]["editor"] == {"files": 0, "lines": 0}
    assert later["grades"]["suggestions"] == [r for r in grades["suggestions"] if r["result"] == "complete"]
    assert [r["multiple"]["editor"]["wrong"] for r in (grades, later["grades"])] == [1, 0]
    earlier = json.loads((REPORTS / "working-guard.json").read_bytes())
    rechecked = later["earlier"]
    assert rechecked["engine_sha256"] == later["replay"]["engine_sha256"]
    assert rechecked["confirmed"] == earlier["confirmed"]
    for group in ("controls", "development"):
        assert rechecked["results"][group] == earlier["results"][group]
    assert [r["results"]["review"]["totals"]["complete"] for r in (earlier, rechecked)] == [5, 4]
    all_sites, subset = sorted(later["confirmed"].values(), key=lambda a: a["example"])
    assert all_sites["answer"] == "At 4 matches." and len(all_sites["further_lines"]) == 3
    assert subset["answer"] == "At lines 1296, 1455, 1576." and subset["further_lines"] == [1455, 1576]
    assert all_sites["further_lines"] == [subset["example"], *subset["further_lines"]]
    assert subset["id"] == next(r["id"] for r in grades["suggestions"] if r["result"] == "wrong")
