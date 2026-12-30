"""Only the graph can decide where to read, with a complete package under test."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from evaluation.repository_coding.compare_lessons import teach
from substrate.world_adapter import WorldAdapter


SOURCE = "def send(entry):\n    begin()\n    entry.badge.flash()\n    finish()\n"
OTHER = SOURCE.replace("entry", "staff").replace("badge", "permit")
FILES = {"notify.py": SOURCE, "access.py": OTHER, "lookup.py": "active = True\n"}
VISITS = {"notify.py": [[2, 3], [3]], "access.py": [[3], [2]], "lookup.py": [[], []]}
FAIL = ["absent", "wrong"]


def guard(text):
    call = text.splitlines()[2].strip()
    return text.replace(call, f"if {call.rsplit('.', 1)[0]}:\n        {call}")


def pin(text):
    return sha256(text.encode()).hexdigest()


@pytest.fixture
def student():
    with closing(WorldAdapter(seeds=())) as w:
        teach(w)
        yield w


def compare(w, *, sources=FILES, visits=VISITS, expected="notify.py", disturb=None, budget=18, require_frame=False):
    calls = []

    def check(snapshot):
        assert set(snapshot) == set(sources)
        calls.append(dict(snapshot))
        ok = snapshot == dict(sources, **{expected: guard(sources[expected])})
        report = dict(sources={p: pin(s) for p, s in snapshot.items()}, suite_sha256="1" * 64,
                      passed=["keep"] + (FAIL if ok else []), failed=[] if ok else list(FAIL))
        if disturb:
            disturb(len(calls), report, None)
        return report

    def trace(snapshot):
        assert snapshot == sources
        report = check(snapshot)
        rows = [dict(path=path, check=name, lines=list(lines))
                for path in snapshot for name, lines in zip(FAIL, visits[path], strict=True)]
        if disturb:
            disturb(len(calls), report, rows)
        return report, rows

    result = w.compare_file_lessons(sources, check_files=check, coverage=trace, trial_budget=budget,
                                    require_frame=require_frame)
    assert len(calls) == result["lesson_comparison"]["runs"] <= budget
    return result, calls


@pytest.mark.parametrize("target", ["notify.py", "access.py"])
def test_identical_lines_in_different_files_cannot_share_a_visit(student, target):
    visits = VISITS if target == "notify.py" else {**VISITS, "access.py": VISITS["notify.py"],
                                                  "notify.py": VISITS["access.py"]}
    result, calls = compare(student, visits=visits, expected=target)
    report = result["lesson_comparison"]
    assert report["status"] == "selected" and report["paths"] == ["access.py", "notify.py"]
    assert len(calls) == 14 and len(result["files"]) == 3
    assert all(text == FILES[name] for snapshot in calls for name, text in snapshot.items() if name != target)
    change, = [file for file in result["files"] if file["before"] != file["after"]]
    assert change == dict(path=target, before=pin(FILES[target]), after=pin(guard(FILES[target])))
    location = result["completion"]["location"]
    assert location["path"] == target and list(location["lines"]) == [3]
    assert result["changed"] == [f"{target}:2"]  # The enclosing body starts one line earlier.
    assert result["patch"].startswith(f"--- a/{target}\n") and sorted(result["comparison"]["fixed"]) == FAIL
    assert compare(student, sources=dict(reversed(FILES.items())), visits=visits, expected=target)[1] == calls


def test_use_only_the_file_visited_by_both_failures_even_with_identical_contents(student, tmp_path):
    sources = {**FILES, "access.py": SOURCE}
    visits = {**VISITS, "access.py": [[3], []]}
    student.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as w:
        selected, _ = compare(w, sources=sources, visits=visits)
    assert selected["lesson_comparison"]["paths"] == ["notify.py"]
    assert selected["patch"].startswith("--- a/notify.py")
    assert "access.py" not in selected["patch"]


@pytest.mark.parametrize("other,expected", [([[3], [3]], "incomplete"), ([[3], []], "no_coverage")])
def test_multiple_applicable_regions_or_disjoint_failures_cannot_be_ordered_away(student, other, expected):
    first = [[3], [3]] if other[1] else [[], [3]]
    visits = {**VISITS, "access.py": other, "notify.py": first}
    reply, calls = compare(student, visits=visits)
    assert not reply["patch"] and reply["pattern"] == expected and calls == [FILES, FILES]
    if expected == "incomplete":
        assert "ambiguous_region" in {r["status"] for r in reply["lesson_comparison"]["alternatives"]}


@pytest.mark.parametrize("change", ["path", "duplicate", "missing", "suite", "pin", "unstable"])
def test_invalid_coverage_cannot_authorise_reading_one_of_the_files(student, change):
    def disturb(turn, report, rows):
        if rows is None:
            return
        if change == "path":
            rows[-1]["path"] = "unknown.py"
        elif change == "duplicate":
            rows.append(rows[-1])
        elif change == "missing":
            rows.pop()
        elif change == "pin":
            report["sources"]["lookup.py"] = pin("changed")
        elif change == "suite" and turn == 2:
            report["suite_sha256"] = pin("else")
        elif change == "unstable" and turn == 2:
            rows[-1]["lines"] = [1]

    answer, calls = compare(student, disturb=disturb)
    assert not answer["patch"] and not answer["lesson_comparison"]["paths"]
    assert calls == [FILES, FILES] and answer["pattern"] == ("no_coverage" if change == "missing" else "inconsistent")


def test_lines_are_bounded_by_their_own_file(student):
    with pytest.raises(ValueError, match="bounded source lines"):
        compare(student, visits={**VISITS, "lookup.py": [[3], [3]]})


@pytest.mark.parametrize("turn", [3, 4, 8, 13, 14])
def test_a_changed_unvisited_file_invalidates_the_entire_comparison(student, turn):
    def disturb(index, report, rows):
        if index == turn:
            report["sources"]["lookup.py"] = pin("changed")

    with pytest.raises(ValueError, match="checking|incomplete|placements"):
        compare(student, disturb=disturb)


def test_cannot_choose_when_the_graph_does_not_supply_a_file(student):
    assert student.inner.remove_rule(student.inner.rule_names().index("binding_locate_lesson_files"))
    with pytest.raises(ValueError, match="locating the files"):
        compare(student)


def test_do_not_go_over_the_observation_limits(student):
    result, calls = compare(student, budget=17)
    assert not calls and not result["patch"] and result["pattern"] == "over_budget"
    with pytest.raises(ValueError, match="32"):
        compare(student, sources={f"part_{i}.py": SOURCE for i in range(33)})
    with pytest.raises(ValueError, match="one language"):
        compare(student, sources={**FILES, "job.js": "var j = 1;\n"})


def test_no_pin_or_file_scope_can_be_reassigned_during_a_later_lesson(student):
    def disturb(turn, report, rows):
        if turn == 8:
            survey, = student.s.nodes("BindingComparison")
            scope = student.s.node(survey)["attrs"]["scope"]
            student.s.set_attr(survey, "scope", dict(scope, paths=["notify.py"]))

    answer, _ = compare(student, disturb=disturb)
    assert answer["pattern"] == "stale" and not answer["patch"]


def test_full_tracked_glob_cli_includes_unvisited_files_and_routes_to_the_one_reached(tmp_path, student):
    root = tmp_path / "project"
    root.mkdir()
    state = tmp_path / "taught"
    student.save(state)
    main = """from tasks import join, clear, last


def assign(job, worker):
    clear()
    join(job, worker)
    return last()
"""
    tasks = """events = []


def join(worker, job):
    events.append((worker, job))


def clear():
    events.clear()


def last():
    return events[-1]
"""
    files = {"service.py": main, "tasks.py": tasks, "other.py": main,
             **{f"module{i}.py": f"x = {i}\n" for i in range(29)}}
    for name, text in files.items():
        (root / name).write_text(text)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    subprocess.run(["git", "add", "--", "*.py"], cwd=root, check=True)
    (root / "scratch.py").write_text("# not tracked\n")
    suite = tmp_path / "test_swap.py"
    suite.write_text("""import unittest
from service import assign


class Schedule(unittest.TestCase):
    def test_check(self):
        self.assertEqual(assign("write", "mika"), ("mika", "write"))

    def test_same(self):
        self.assertEqual(assign("review", "review"), ("review", "review"))
""")
    common = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--load-session", state,
              "--compare-lessons", "--test-edits", suite, "--explain", "--json", "--trial-budget", "18"]

    def cli(*options):
        return subprocess.run([*common, *options], capture_output=True, text=True, timeout=120)

    done = cli("--tracked", "*.py")
    assert done.returncode == 0, done.stderr
    selected = json.loads(done.stdout)
    assert "Reached statement · service.py:6" in done.stderr
    assert len(selected["files"]) == 32
    assert selected["lesson_comparison"]["paths"] == ["service.py", "tasks.py"]
    assert selected["lesson_comparison"]["runs"] == 6
    assert "join(worker, job)" in selected["patch"] and "other.py" not in selected["patch"]
    assert all((root / name).read_text() == text for name, text in files.items())
    named = cli("--file", "tasks.py", "--file", "service.py", "--file", "other.py")
    assert named.returncode == 0 and json.loads(named.stdout)["patch"] == selected["patch"], named.stderr
    subprocess.run(["git", "add", "scratch.py"], cwd=root, check=True)
    refused = cli("--tracked", "*.py")
    assert refused.returncode == 2 and "at most 32" in refused.stderr


@pytest.mark.parametrize("target", ["notify.py", "access.py"])
def test_a_traceback_must_identify_the_file_and_the_exact_statement(student, target):
    def append(turn, report, rows):
        if rows is not None:
            for row in rows:
                if row["check"] == "absent":
                    row["frames"] = [3] if row["path"] == target else list(row["lines"][:1])

    visits = {**VISITS, "access.py": [[2, 3], [2, 3]], "notify.py": [[2, 3], [2, 3]]}
    selected, calls = compare(student, visits=visits, expected=target, disturb=append, require_frame=True)
    assert selected["patch"].startswith(f"--- a/{target}\n") and len(calls) == 14
    assert selected["lesson_comparison"]["paths"] == ["access.py", "notify.py"]
    assert selected["completion"]["location"]["path"] == target and selected["completion"]["require_frame"]
    assert all(all(text == FILES[name] for name, text in snapshot.items() if name != target) for snapshot in calls)


def test_request_for_a_traceback_cannot_use_empty_traces_or_an_altered_scope(student):
    absent, calls = compare(student, require_frame=True)
    assert absent["pattern"] == "no_frame" and calls == [FILES, FILES]

    def alter(turn, report, rows):
        if rows is not None:
            for row in rows:
                if row["path"] == "notify.py":
                    row["frames"] = [3]
        if turn == 8:
            survey, = (n for n in student.s.nodes("BindingComparison")
                       if student.s.node(n)["attrs"]["phase"] == "located")
            student.s.set_attr(survey, "require_frame", False)

    stale, _ = compare(student, require_frame=True, disturb=alter)
    assert not stale["patch"] and stale["pattern"] == "stale"


def test_a_real_failure_trace_disambiguates_two_reached_calls_after_restart(tmp_path, student):
    work = tmp_path / "project"
    work.mkdir()
    state = tmp_path / "session"
    student.save(state)
    history = """events = []


def join(key, job):
    events.append((key, job))


def record(key, job):
    events.clear()
    join(key, job)
    return events[-1]
"""
    task = """def join(worker, job):
    worker.append(job)


def send(job, worker):
    worker.clear()
    join(job, worker)
    return len(worker)
"""
    (work / "history.py").write_text(history)
    (work / "task.py").write_text(task)
    suite = tmp_path / "test_jobs.py"
    suite.write_text("""import unittest
import history
import task


class Assign(unittest.TestCase):
    def test_delivery(self):
        self.assertEqual(history.record("a", "task"), ("a", "task"))
        worker = []
        self.assertEqual(task.send("task", worker), 1)
        self.assertEqual(worker, ["task"])

    def test_history(self):
        self.assertEqual(history.record("z", "log"), ("z", "log"))
""")
    common = [sys.executable, "-m", "scripts.ocelot_code", "--root", work, "--file", "history.py",
              "--file", "task.py", "--load-session", state, "--test-edits", suite, "--explain", "--json"]
    invalid = subprocess.run([*common, "--require-frame"], capture_output=True, text=True, timeout=90)
    assert invalid.returncode == 2 and "--require-frame needs" in invalid.stderr

    def run(*args):
        result = subprocess.run([*common, "--compare-lessons", *args], capture_output=True, text=True, timeout=90)
        assert result.returncode in (0, 2) and result.stdout, result.stderr
        return result, json.loads(result.stdout)

    blocked, first = run()
    assert blocked.returncode == 2 and not first["patch"] and first["pattern"] == "incomplete"
    assert first["lesson_comparison"]["paths"] == ["history.py", "task.py"]
    resolved, latter = run("--require-frame")
    assert resolved.returncode == 0 and "Reached statement · task.py:7" in resolved.stderr
    assert latter["lesson_comparison"]["paths"] == ["task.py"] and latter["lesson_comparison"]["runs"] == 6
    assert latter["instruction"] == "lead with worker before job" and "+    join(worker, job)" in latter["patch"]
    assert (work / "history.py").read_text() == history and (work / "task.py").read_text() == task
