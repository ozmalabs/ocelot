"""A taught sequence must account for every file throughout measurement and review."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from substrate.world_adapter import WorldAdapter


A = "shop/rate.py"
B = "value.py"
C = "warehouse/rate.py"
D = "other/rate.py"
SOURCE = {A: "v = 3\n", B: "v = 7\n", C: "v = 3\n", D: "v = 3\n"}
TARGET = {**SOURCE, A: "v = 6\n", B: "v = 8\n", C: "v = 6\n"}
STEPS = ["swap 3 for 6", "swap 7 for 8"]


def digest(text):
    return sha256(text.encode()).hexdigest()


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        example = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                               unit="integer", instruction="swap 1 for 4")
        world.preview_working_edits("b.py", "y = 5\n", parent="y = 2\n", lesson_id=example["lesson_ids"][0],
                                    instruction="swap 2 for 5")
        yield world


def report(files, **tests):
    return dict(sources={k: digest(v) for k, v in files.items()}, suite_sha256=digest("two interfaces"),
                passed=[k for k in tests if tests[k]], failed=[k for k in tests if not tests[k]])


def experiment(world, *, steps=STEPS, files=SOURCE, on_run=None):
    calls = []

    def measure(snapshot):
        calls.append(snapshot.copy())
        valid = snapshot[B] == TARGET[B]
        row = report(snapshot, east=valid and snapshot[A] == TARGET[A], west=valid and snapshot[C] == TARGET[C],
                     hold=snapshot[D] == SOURCE[D])
        if on_run:
            on_run(world, len(calls), snapshot, row)
        # A checker never owns the working files, even on confirmation.
        snapshot.clear()
        return row

    return world.preview_file_sequence(files, steps, check_files=measure, together=True), calls


def assert_files(result, before, after):
    assert result["files"] == [dict(path=p, before=digest(v), after=digest(after[p])) for p, v in before.items()]
    assert bool(result["patch"]) == (before != after)


@pytest.mark.parametrize("reverse", [True, False])
def test_identical_fragments_and_line_numbers_do_not_merge_paths(agent, reverse):
    original = dict(reversed(SOURCE.items())) if reverse else SOURCE.copy()
    result, calls = experiment(agent, steps=STEPS[::-1] if reverse else STEPS, files=original)
    assert original == SOURCE
    assert result["status"] == result["pattern"] == "preview"
    assert_files(result, original, TARGET)
    assert calls[-2:] == [TARGET, TARGET] and calls.count(SOURCE) == 2 and len(calls) == 12
    assert all(set(s) == set(SOURCE) for s in calls)
    assert result["joint"]["repeat"]["step"] == int(reverse)
    assert {(site["path"], site["start"]) for site in result["joint"]["selected"]} == {(k, 1) for k in (A, B, C)}
    assert {p["path"] for p in result["files"]} == set(SOURCE) and D not in result["patch"]
    assert result["changed"] == [p + ":1" for p in original if p != D]
    assert result["comparison"]["fixed"] == ["east", "west"] and result["comparison"]["preserved"] == 1
    assert "path" not in result and "after" not in result
    assert all(s["files"] == [dict(v, after=v["before"]) for v in result["files"]] for s in result["steps"])


@pytest.mark.parametrize("fault", ["single", "missing", "renamed", "extra", "other", "pair", "suite",
                                   "control", "repeat", "final", "previous", "history"])
def test_every_observation_must_include_exactly_the_rendered_files(agent, fault):
    def disturb(world, n, snapshot, row):
        pins = row["sources"]
        if n == 2 and fault == "single":
            pins[D] = digest("unseen")
        if n == 7:
            if fault == "missing":
                del pins[D]
            if fault == "renamed":
                pins["other.py"] = pins.pop(D)
            if fault == "extra":
                pins["more.py"] = digest("more")
            if fault == "other":
                pins[D] = digest("unseen")
            if fault == "pair":
                pins[A] = digest("unseen")
            if fault == "suite":
                row["suite_sha256"] = digest("another suite")
        if n == 10 and fault == "control":
            pins[B] = digest(TARGET[B])
        if n == 11 and fault == "repeat":
            pins[C] = digest(SOURCE[C])
        if n == 12:
            node = world.s.nodes("BindingSequence")[-1]
            attrs = world.s.node(node)["attrs"]
            if fault == "final":
                del pins[D]
            elif fault == "previous":
                measured = attrs["joint_readings"]
                measured[0]["pair"]["left"]["path"] = C
                world.s.set_attr(node, "joint_readings", measured)
            elif fault == "history":
                request = attrs["history"][0]["request"]
                document = world.s.node(request)["attrs"]["document"]
                document["files"][0]["path"] = "changed.py"
                world.s.set_attr(request, "document", document)

    if fault == "single":
        with pytest.raises(ValueError, match="incomplete test batch"):
            experiment(agent, on_run=disturb)
        return
    result, _ = experiment(agent, on_run=disturb)
    assert result["pattern"] in ("changed_observations", "stale", "unconfirmed")
    assert not result["changed"] and not result["joint"]["selected"]
    assert_files(result, SOURCE, SOURCE)


def test_step_order_and_dictionary_order_do_not_bypass_a_prior_failed_review(agent, tmp_path):
    issued, _ = experiment(agent)
    review = agent.record_code_checks(issued["request_id"], parent=report(SOURCE, goal=False, stable=True),
                                      candidate=report(TARGET, goal=True, stable=False))
    assert review["regressed"] == ["stable"]
    agent.save(tmp_path / "challenged")
    with closing(WorldAdapter.load(tmp_path / "challenged")) as restored:
        for steps in (STEPS, STEPS[::-1]):
            files = dict(reversed(SOURCE.items()))
            held, _ = experiment(restored, steps=steps, files=files)
            assert_files(held, files, files)
            assert held["pattern"] == "refuted" and not held["joint"]["selected"]
            assert held["refutations"][0]["comparison_id"] == review["comparison_id"]
        changed, _ = experiment(restored, files={**SOURCE, "more.py": "v = 12\n"})
        assert changed["patch"]


def test_reorder_checks_each_new_snapshot_and_never_exposes_partial_changes(agent):
    files = {A: SOURCE[A], B: SOURCE[B]}
    calls = []

    def measure(snapshot):
        calls.append(snapshot.copy())
        first, last = snapshot[A] == TARGET[A], snapshot[B] == TARGET[B]
        return report(snapshot, east=first, west=first and last)

    ordered = agent.preview_file_sequence(files, STEPS[::-1], check_files=measure)
    assert_files(ordered, files, files)
    assert ordered["pattern"] == "no_progress"
    calls.clear()
    result = agent.preview_file_sequence(files, STEPS[::-1], check_files=measure, reorder=True)
    answer = {A: TARGET[A], B: TARGET[B]}
    first = {**files, A: TARGET[A]}
    assert_files(result, files, answer)
    assert result["order"] == [1, 0] and len(result["steps"]) == 3
    assert calls == [files, {**files, B: TARGET[B]}, files, first, first, answer, answer]
    assert result["steps"][2]["files"][0]["before"] == digest(first[A])


@pytest.mark.parametrize("rule", ["binding_advance_sequence", "binding_test_joint", "binding_confirm_sequence",
                                   "binding_sequence_readback"])
def test_no_file_proposal_without_the_graph(agent, rule):
    agent.inner.remove_rule(agent.inner.rule_names().index(rule))
    with pytest.raises(ValueError):
        experiment(agent)


def test_reject_incomplete_or_unsupported_inputs_before_tests(agent):
    def never(*_):
        pytest.fail("invalid input reached the checker")

    for sources in (None, {}, {"a.py": "x", "b.js": "y"}, {A: "x", "../b.py": "y"},
                    {A: 1, B: "y"}, {f"s{i}.py": "x" for i in range(17)}):
        with pytest.raises(ValueError):
            agent.preview_file_sequence(sources, STEPS, check_files=never)
    for kwargs in (dict(instruction="also this"), dict(routine_id=77), dict(reorder=True, together=True)):
        with pytest.raises(ValueError):
            agent.preview_file_sequence(SOURCE, STEPS, check_files=never, **kwargs)
    unknown = agent.preview_file_sequence(SOURCE, instruction="unfamiliar words", check_files=never)
    assert_files(unknown, SOURCE, SOURCE)


@pytest.mark.skipif(not (shutil.which("bwrap") and Path("/usr/bin/python3").exists()), reason="trusted Linux guest")
def test_cli_can_test_three_changes_in_two_modules_and_apply_the_preview_elsewhere(agent, tmp_path):
    session = tmp_path / "saved"
    agent.save(session)
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps(STEPS))
    repo = tmp_path / "demo"
    repo.mkdir()
    left, right = repo / "left.py", repo / "right.py"
    left.write_text("a = 3\nc = 3\n")
    right.write_text("b = 7\n")
    tests = tmp_path / "test_pair.py"
    tests.write_text("import unittest, left, right\nclass Pair(unittest.TestCase):\n"
                     "    def test_first(self): self.assertEqual(left.a + right.b, 14)\n"
                     "    def test_last(self): self.assertEqual(left.c + right.b, 14)\n")
    args = [sys.executable, "-m", "scripts.ocelot_code", "--file", left.name, "--file", right.name,
            "--root", repo, "--sequence-edits", steps, "--check-together", "--test-edits", tests,
            "--load-session", session, "--json", "--explain"]
    before = {p: p.read_bytes() for p in (session, steps, tests, left, right)}
    run = subprocess.run(args, capture_output=True, text=True, timeout=90)
    assert run.returncode == 0, run.stderr
    assert all(p.read_bytes() == data for p, data in before.items())
    result = json.loads(run.stdout)
    assert result["changed"] == ["left.py:1", "left.py:2", "right.py:1"]
    assert "Step 1 applied twice" in run.stderr and "left.py:2" in run.stderr and "right.py:1" in run.stderr
    out = tmp_path / "copy"
    shutil.copytree(repo, out)
    subprocess.run(["git", "apply", "--no-index", "-"], input=result["patch"], cwd=out, text=True, check=True)
    assert (out / left.name).read_text() == "a = 6\nc = 6\n" and (out / right.name).read_text() == "b = 8\n"


def test_renaming_the_same_files_does_not_teach_a_routine_twice(agent, tmp_path):
    def show(world, n, first, second, label=None, additional=False):
        sources = {first: f"a = {n}\n", second: f"b = {n + 1}\n"}

        if additional:
            sources["constants.py"] = "k = 4\n"

        def check(snapshot):
            return report(snapshot, both=snapshot[first] == f"a = {n + 3}\n" and snapshot[second] == f"b = {n + 4}\n")

        phrase = f"raise both {n} {n + 1} to {n + 3} {n + 4}"
        if label == "apply":
            return world.preview_working_files(sources, instruction=phrase, check_files=check)
        steps = [f"swap {n} for {n + 3}", f"swap {n + 1} for {n + 4}"]
        preview = world.preview_file_sequence(sources, steps, together=True, check_files=check)
        assert preview["patch"]
        return world.teach_edit_sequence(preview["request_id"], phrase, routine_id=label)

    first = show(agent, 11, "a.py", "b.py")
    assert first["pattern"] == "need_examples"
    routine = first["routine_id"]
    renamed = show(agent, 11, "renamed/z.py", "renamed/a.py", routine)
    assert renamed["pattern"] == "need_examples"
    more = show(agent, 11, "a.py", "b.py", routine, additional=True)
    assert more["pattern"] == "need_examples"
    taught = show(agent, 20, "alpha.py", "beta.py", routine)
    assert taught["pattern"] == "supported"
    agent.save(tmp_path / "library")
    with closing(WorldAdapter.load(tmp_path / "library")) as restored:
        result = show(restored, 70, "left.py", "right.py", "apply")
        assert result["patch"] and result["changed"] == ["left.py:1", "right.py:1"]
        assert result["routine"]["instructions"] == ["swap 70 for 73", "swap 71 for 74"]


def test_same_checker_shape_for_a_single_file_in_the_file_api(agent):
    files = {"all.py": "a = 3\nb = 7\n"}
    expected = {"all.py": "a = 6\nb = 8\n"}

    def check(snapshot):
        assert set(snapshot) == {"all.py"}
        return report(snapshot, together=snapshot == expected)

    preview = agent.preview_file_sequence(files, STEPS, check_files=check, together=True)
    assert preview["after"] == digest(expected["all.py"])
    assert preview["changed"] == [1, 2]


E = "other/value.py"
SEPARATE = {**SOURCE, E: SOURCE[B]}
CORRECT = {**TARGET, E: TARGET[B]}


def independent(world, *, reverse=False, disturb=None):
    files = dict(reversed(SEPARATE.items())) if reverse else SEPARATE
    calls = []

    def check(snapshot):
        calls.append(snapshot.copy())
        row = report(snapshot, east=all(snapshot[k] == CORRECT[k] for k in (A, B)),
                     west=all(snapshot[k] == CORRECT[k] for k in (C, E)), stable=snapshot[D] == SOURCE[D])
        if disturb:
            disturb(len(calls), row)
        return row

    steps = STEPS[::-1] if reverse else STEPS
    return world.preview_file_sequence(files, steps, check_files=check, together=True), calls


@pytest.mark.parametrize("reverse", [False, True])
def test_combining_evidence_keeps_identical_file_versions_distinct(agent, reverse):
    result, calls = independent(agent, reverse=reverse)
    files = dict(reversed(SEPARATE.items())) if reverse else SEPARATE
    assert result["pattern"] == "preview" and D not in result["patch"]
    assert_files(result, files, CORRECT)
    assert len(calls) == 21 and calls[-2:] == [CORRECT, CORRECT]
    assert all(x[D] == SEPARATE[D] for x in calls[13:])
    joint = result["joint"]
    assert len(joint["tested"]) == 13 and len(joint["selected"]) == 4
    assert {r["check"]: {s["path"] for s in r["sites"]} for r in joint["reasons"]} == {
        "east": {A, B}, "west": {C, E}}
    subsets = {frozenset(k for k, v in files.items() if x[k] != v) for x in calls if x[D] == SOURCE[D]}
    assert len(subsets) == 16


@pytest.mark.parametrize("issue", ["subset", "suite", "reason", "paths", "full", "earlier", "confirmation"])
def test_the_reasons_and_all_comparisons_must_survive_confirmation(agent, issue):
    def disturb(n, row):
        if n == 14 and issue == "subset":
            del row["sources"][D]
        if n == 15 and issue == "suite":
            row["suite_sha256"] = digest("other suite")
        if n == 20 and issue == "full":
            row["sources"][A] = digest(SOURCE[A])
        if n == 21:
            node = agent.s.nodes("BindingSequence")[-1]
            attrs = agent.s.node(node)["attrs"]
            if issue == "confirmation":
                row["passed"].remove("east")
                row["failed"].append("east")
            elif issue == "reason":
                attrs["command"]["pair"]["reasons"][0]["check"] = "west"
                agent.s.set_attr(node, "command", attrs["command"])
            elif issue == "paths":
                attrs["additional_request"]["pairs"][0]["sites"][0]["path"] = D
                agent.s.set_attr(node, "additional_request", attrs["additional_request"])
            elif issue == "earlier":
                attrs["additional_readings"].pop(1)
                agent.s.set_attr(node, "additional_readings", attrs["additional_readings"])

    result, calls = independent(agent, disturb=disturb)
    assert len(calls) in (20, 21)
    assert result["pattern"] in ("changed_observations", "unconfirmed")
    assert not result["joint"]["selected"] and "reasons" not in result["joint"]
    assert_files(result, SEPARATE, SEPARATE)


def test_failed_review_blocks_a_supported_union_after_reload(agent, tmp_path):
    result, _ = independent(agent)
    review = agent.record_code_checks(result["request_id"], parent=report(SEPARATE, task=False, old=True),
                                      candidate=report(CORRECT, task=True, old=False))
    agent.save(tmp_path / "saved")
    with closing(WorldAdapter.load(tmp_path / "saved")) as restored:
        blocked, _ = independent(restored, reverse=True)
    assert blocked["pattern"] == "refuted" and not blocked["patch"]
    assert blocked["refutations"][0]["comparison_id"] == review["comparison_id"]


@pytest.mark.parametrize("reverse", [False, True])
def test_one_matching_file_left_unchecked_has_the_same_patch_and_a_precise_question(agent, reverse):
    def no_protection(n, row):
        row["suite_sha256"] = digest("unprotected")
        row["passed"] = [k for k in row["passed"] if k != "stable"]
        row["failed"] = [k for k in row["failed"] if k != "stable"]

    known, first = independent(agent, reverse=reverse)
    unknown, replay = independent(agent, reverse=reverse, disturb=no_protection)
    assert known["patch"] == unknown["patch"] and first == replay and len(first) == 21
    assert "unchanged_outcomes" not in known["joint"]
    q, = unknown["joint"]["unchanged_outcomes"]
    assert q["step"] == int(reverse) and q["path"] == D and q["start"] == 1 and q["comparisons"] == 3


def test_two_files_with_identical_lines_and_both_steps_per_line(agent, tmp_path):
    original = {A: "cost = (3, 7)\n", B: "cost = (3, 7)\n"}
    target = {p: "cost = (6, 8)\n" for p in original}

    def check(files):
        return report(files, east=files[A] == target[A], west=files[B] == target[B])

    def ask(world, steps):
        return world.preview_file_sequence(original, steps, check_files=check, together=True)

    result = ask(agent, STEPS)
    assert_files(result, original, target)
    assert result["changed"] == [A + ":1", B + ":1"]
    assert {(s["path"], s["column"]) for s in result["joint"]["selected"]} == {
        (A, 9), (A, 12), (B, 9), (B, 12)}
    assert len(result["joint"]["reasons"]) == 2
    agent.record_code_checks(result["request_id"], parent=report(original, goal=False, hold=True),
                             candidate=report(target, goal=True, hold=False))
    agent.save(tmp_path / "checked")
    with closing(WorldAdapter.load(tmp_path / "checked")) as restored:
        review = ask(restored, STEPS[::-1])
    assert review["pattern"] == "refuted" and not review["patch"]


def test_disambiguate_repeated_files_by_path_and_position(agent, tmp_path):
    def checks(files):
        ok = files[B] == TARGET[B] and "v = 6\n" in files.values()
        return report(files, goal=ok)

    def trial(world, targets):
        return world.preview_file_sequence(SOURCE, STEPS, check_files=checks, together=True, target_sites=targets)

    question = trial(agent, [B + ":1"])["joint"]["question"]
    assert question["total"] == 3
    assert sorted(question["sites"], key=lambda p: p["path"]) == [
        dict(line=1, column=5, path=name, support=1) for name in sorted((A, C, D))]
    agent.save(tmp_path / "one_of_three")
    with closing(WorldAdapter.load(tmp_path / "one_of_three")) as world:
        answer = trial(world, [C + ":1:5"])
        assert_files(answer, SOURCE, {**SOURCE, C: TARGET[C], B: TARGET[B]})
        for invalid in (["1:5"], ["rate.py:1"], ["./" + C + ":1"]):
            with pytest.raises(ValueError, match="target site"):
                trial(world, invalid)
        conflict = trial(world, [C + ":1", D + ":1"])
        assert conflict["pattern"] == "target_mismatch" and not conflict["patch"]


@pytest.mark.parametrize("reverse", [True, False])
def test_one_change_in_each_of_two_identical_files_can_repair_one_failure(agent, tmp_path, reverse):
    seen = []

    def observe(files):
        seen.append(files)
        return report(files, enabled=files[B] == TARGET[B], both=files[A] == files[C] == TARGET[A],
                      protected=files[D] == SOURCE[D])

    agent.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as world:
        steps = STEPS[::-1] if reverse else STEPS
        edit = world.preview_file_sequence(SOURCE, steps, together=True, check_files=observe)
    assert_files(edit, SOURCE, TARGET)
    assert edit["joint"]["repeat"]["persisted"] == ["both"]
    assert edit["joint"]["repeat"]["step"] == int(reverse)
    assert seen[-2:] == [TARGET, TARGET] and len(seen) == 12
    assert {s["path"] for s in edit["joint"]["tested"][-2]["sites"]} == {A, C}


def test_a_possible_result_in_a_different_file_needs_the_original_candidate_path(agent):
    sources = {A: SOURCE[A], B: SOURCE[B], C: TARGET[C]}
    wanted = {A: TARGET[A], B: TARGET[B], C: TARGET[C]}

    def run(points):
        return agent.preview_file_sequence(sources, STEPS, together=True, target_sites=points,
                                           check_files=lambda files: report(files, goal=files == wanted))

    for points in ([], [A + ":1"], [C + ":1:5"], [B + ":1:5"]):
        reply = run(points)
        assert reply["pattern"] == "review_scope" and not reply["patch"]
        assert reply["steps"][0]["questions"] == [
            dict(candidates=[dict(path=A, line=1, column=5)], possible_results=[dict(path=C, line=1, column=5)])]
    answer = run([A + ":1:5"])
    assert_files(answer, sources, wanted)
