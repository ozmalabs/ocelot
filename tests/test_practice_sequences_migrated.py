"""A complete test-driven preview, with no supplied target sites or per-step goals."""
from contextlib import closing
from hashlib import sha256
import json
import shutil
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer
from substrate.world_adapter import WorldAdapter


ORIGINAL = "a = 3\nb = 3\nc = 7\n"
FIRST = "a = 6\nb = 3\nc = 7\n"
FINAL = "a = 6\nb = 3\nc = 8\n"


def digest(text):
    return sha256(text.encode()).hexdigest()


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        first = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                            unit="integer", instruction="swap 1 for 4")
        second = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                             lesson_id=first["lesson_ids"][0], instruction="swap 2 for 5")
        assert second["pattern"] == "supported"
        yield world


def instructions(world, *words):
    return [dict(lesson_id=world.s.nodes("BindingPractice")[0].value, instruction=x)
            for x in (words or ["swap 3 for 6", "swap 7 for 8"])]


def report(path, text, **results):
    return dict(suite_sha256=digest("one suite"), sources={path: digest(text)},
                passed=[k for k, v in results.items() if v], failed=[k for k, v in results.items() if not v])


def check(path, text):
    return report(path, text, a="a = 6" in text, b="b = 3" in text, c="c = 8" in text)


def preview(world, checker=check, source=ORIGINAL, steps=None):
    return world.preview_edit_sequence("p.py", source, instructions(world) if steps is None else steps,
                                       checker=checker)


def test_fresh_suite_and_one_patch_are_required_after_restart(agent, tmp_path):
    runs = []

    def observe(path, text):
        runs.append(text)
        return check(path, text)

    agent.save(tmp_path / "taught")
    with closing(WorldAdapter.load(tmp_path / "taught")) as world:
        edit = preview(world, observe)
        assert edit["changed"] == [1, 3] and edit["after"] == digest(FINAL)
        assert edit["patch"].count("+++ b/p.py") == 1 and "+a = 6\n" in edit["patch"]
        assert runs == [ORIGINAL, FIRST, ORIGINAL.replace("b = 3", "b = 6"), ORIGINAL.replace("3", "6"),
                        FIRST, FINAL, FINAL]
        assert edit["comparison"] == dict(status="improved", fixed=["a", "c"], preserved=1,
                                          still_failing=[], regressed=[])
        assert [s["checks"]["failed"] for s in edit["steps"]] == [["a", "c"], ["c"]]
        assert not world.s.nodes("BindingCheck")
        world.save(tmp_path / "verified")
    with closing(WorldAdapter.load(tmp_path / "verified")) as restored:
        stored = restored.s.node(NodeID(edit["request_id"]))["attrs"]
        assert stored["command"]["after"] == digest(FINAL) and stored["confirmation"]["failed"] == []
        assert preview(restored)["patch"] == edit["patch"]


def test_a_pair_must_cover_both_incomparable_single_gains(agent):
    def required(path, text):
        return report(path, text, a="a = 6" in text, b="b = 6" in text, c="c = 8" in text)

    answer = preview(agent, required)
    assert [s["changed"] for s in answer["steps"]] == [[1, 2], [3]]
    assert answer["comparison"]["fixed"] == ["a", "b", "c"]


@pytest.mark.parametrize("case,status", [
    ("different", "incompatible"),
    ("same", "ambiguous"),
    ("partial", "incomplete"),
    ("neutral", "no_progress"),
    ("all_pass", "already_satisfied"),
    ("finished", "unused_lessons"),
    ("regression", "no_progress"),
])
def test_no_partial_preview_or_permanent_rejection(agent, case, status):
    def observe(path, text):
        a, b, c = "a = 6" in text, "b = 6" in text, "c = 8" in text
        results = {
            # The pair fails a passing control. Two fixes on one side
            # cannot outweigh another fix that only the other side makes.
            "different": dict(left=a, extra=a, right=b, keep=not (a and b)),
            "same": dict(either=a or b, later=c),
            "partial": dict(a=a, c=c, extra=False),
            "neutral": dict(c=c),
            "all_pass": dict(good=True),
            "finished": dict(a=a),
            "regression": dict(a=a, c=c, keep=not c),
        }
        return report(path, text, **results[case])

    held = preview(agent, observe)
    assert held["pattern"] == status
    assert held["before"] == held["after"] == digest(ORIGINAL)
    assert not held["patch"] and not held["changed"] and not held["comparison"]
    assert all("patch" not in s for s in held["steps"])
    assert not agent.s.nodes("BindingCheck") and preview(agent)["after"] == digest(FINAL)


@pytest.mark.parametrize("change", ["before", "outcome", "suite", "version", "withdraw", "receipt", "spec"])
def test_old_steps_and_independent_confirmation_stay_bound_to_the_bytes(agent, change):
    runs = []

    def observe(path, text):
        result = check(path, text)
        runs.append(text)
        if change == "before" and len(runs) == 5:
            return report(path, text, a=True, b=False, c=False)
        if runs.count(FINAL) == 2:
            series, = agent.s.nodes("BindingSequence")
            if change == "outcome":
                return report(path, text, a=False, b=True, c=True)
            if change == "suite":
                result["suite_sha256"] = digest("other")
            if change == "version":
                result["sources"][path] = digest(FIRST)
            if change == "withdraw":
                lesson, = agent.s.nodes("BindingPractice")
                assert binding_transfer.withdraw(agent, lesson, agent.s.nodes("BindingExample")[0])
            if change == "receipt":
                first = agent.s.node(series)["attrs"]["history"][0]
                agent.s.set_attr(first["request"], "receipt", None)
            if change == "spec":
                agent.s.set_attr(series, "path", "other.py")
        return result

    held = preview(agent, observe)
    assert held["pattern"] == ("changed_observations" if change == "before" else "unconfirmed")
    assert not held["patch"] and held["before"] == held["after"]


def test_a_per_step_counterexample_overrides_the_suite(agent):
    regular = agent.preview_working_edits("p.py", ORIGINAL, instruction="swap 3 for 6", target_sites=["1:5"])
    assert regular["after"] == digest(FIRST)
    agent.record_code_checks(regular["request_id"], parent=report("p.py", ORIGINAL, keep=True),
                             candidate=report("p.py", FIRST, keep=False))
    result = preview(agent)
    assert not result["patch"] and result["pattern"] == "refuted" and len(result["steps"]) == 1


@pytest.mark.parametrize("name", ["binding_advance_sequence", "binding_confirm_sequence",
                                  "binding_check_placements", "binding_readback"])
def test_no_fallback_when_a_rule_is_absent(agent, name):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(name))
    with pytest.raises(ValueError):
        preview(agent)


def test_validate_all_steps_before_testing(agent):
    steps = instructions(agent)
    for invalid in [None, [], steps[:1], steps * 5, [steps[0], {}], [steps[0], dict(steps[1], sites=[2])],
                    [steps[0], dict(lesson_id=True)], [steps[0], dict(lesson_id=steps[0]["lesson_id"])]]:
        with pytest.raises(ValueError):
            agent.preview_edit_sequence("p.py", ORIGINAL, invalid, checker=lambda *_: pytest.fail("checked early"))
    assert not agent.s.nodes("BindingSequence")


@pytest.mark.skipif(not shutil.which("bwrap"), reason="local Python checks need bubblewrap")
@pytest.mark.parametrize("complete", [True, False])
def test_trusted_cli_suite_on_a_disposable_copy(agent, tmp_path, complete):
    source = tmp_path / "files"
    source.mkdir()
    (source / "p.py").write_text(ORIGINAL)
    suite = tmp_path / "test_prices.py"
    suite.write_text("import p, unittest\nclass Prices(unittest.TestCase):\n"
                     "    def test_first(self): self.assertEqual(p.a, 6)\n"
                     "    def test_control(self): self.assertEqual(p.b, 3)\n"
                     "    def test_last(self): self.assertEqual(p.c, 8)\n" +
                     ("" if complete else "    def test_total(self): self.assertEqual(p.a + p.b + p.c, 0)\n"))
    script = tmp_path / "steps.json"
    script.write_text(json.dumps(["swap 3 for 6", "swap 7 for 8"] if complete else instructions(agent)))
    agent.save(tmp_path / "lesson")
    result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", source, "--file", "p.py",
                             "--load-session", tmp_path / "lesson", "--save-session", tmp_path / "response",
                             "--sequence-edits", script, "--test-edits", suite, "--json", "--explain"],
                            capture_output=True, text=True, timeout=90)
    assert result.returncode == (0 if complete else 2), result.stderr
    assert "Step 2" in result.stderr
    data = json.loads(result.stdout)
    assert data["after"] == digest(FINAL if complete else ORIGINAL)
    assert bool(data["patch"]) is complete and len(data["steps"]) == 2
    assert list(source.iterdir()) == [source / "p.py"] and (source / "p.py").read_text() == ORIGINAL
    with closing(WorldAdapter.load(tmp_path / "response")) as restored:
        plan = restored.s.node(NodeID(data["request_id"]))["attrs"]
        assert plan["command"]["op"] == ("preview" if complete else "incomplete")


def test_nonverbal_and_described_lessons_can_share_a_suite(agent):
    before = "left = 7\nright = 7\n"
    shown = agent.preview_working_edits("new.py", before.replace("7", "8"), parent=before, unit="integer")
    steps = [instructions(agent)[0], dict(lesson_id=shown["lesson_ids"][0])]
    assert preview(agent, steps=steps)["after"] == digest(FINAL)


def test_an_earlier_failure_cannot_be_reintroduced_then_repaired_again(agent):
    text = ORIGINAL + "d = 9\n"
    steps = instructions(agent, "swap 3 for 6", "swap 7 for 8", "swap 9 for 10")

    def observe(path, text):
        a, c, d = "a = 6" in text, "c = 8" in text, "d = 10" in text
        return report(path, text, a=a and (not c or d), b="b = 3" in text, c=c, d=d)

    denied = preview(agent, observe, text, steps)
    assert denied["pattern"] == "no_progress" and len(denied["steps"]) == 2 and not denied["patch"]


def test_match_the_entire_instruction_list_before_any_observations(agent):
    def forbidden(*_):
        pytest.fail("the series contains an unresolved instruction")

    words = ["swap 3 for 6", "swap 7 for 8"]
    result = preview(agent, steps=words)
    assert result["after"] == digest(FINAL) and result["lesson_ids"] == [agent.s.nodes("BindingPractice")[0].value] * 2
    refused = preview(agent, forbidden, steps=[words[0], "unknown request"])
    assert refused["unresolved"] == [dict(index=1, status="unknown_instruction", choices=[])]
    assert not refused["patch"] and not refused["steps"]
    second = agent.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                         unit="integer", instruction="swap 1 for 4")
    agent.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                lesson_id=second["lesson_ids"][0], instruction="swap 2 for 5")
    ambiguous = preview(agent, forbidden, steps=words)
    assert ambiguous["pattern"] == "ambiguous_instruction" and not ambiguous["patch"]
    assert [r["choices"] for r in ambiguous["unresolved"]] == [
        sorted([result["lesson_ids"][0], second["lesson_ids"][0]])] * 2
    assert preview(agent)["patch"] == result["patch"]


def test_empty_session_does_not_create_or_assume_an_instruction():
    with closing(WorldAdapter(seeds=())) as world:
        held = preview(world, lambda *_: pytest.fail("checked with no lesson"),
                       steps=["swap 3 for 6", "swap 7 for 8"])
        assert held["pattern"] == "unknown_instruction" and len(held["unresolved"]) == 2
        assert not world.s.nodes("BindingPractice")


def decisions(edit):
    def run(which, passed, failed):
        return dict(suite_sha256=digest("additional"), sources={"p.py": edit[which]}, passed=passed, failed=failed)
    return dict(parent=run("before", ["partner"], ["goal"]), candidate=run("after", ["goal"], ["partner"]))


def test_challenge_the_combination_without_refuting_either_lesson(agent, tmp_path):
    script = ["swap 3 for 6", "swap 7 for 8"]
    first = preview(agent, steps=script)
    assert not first["refutations"]
    evidence = decisions(first)
    feedback = agent.record_code_checks(first["request_id"], **evidence)
    assert feedback["regressed"] == ["partner"] and feedback["fixed"] == ["goal"]
    assert feedback["patch_sha256"] == digest(first["patch"])
    assert feedback == agent.record_code_checks(first["request_id"], **evidence)
    assert len(agent.s.nodes("BindingCheck")) == 1
    # A weaker or contradictory later review cannot erase the original.
    improved = dict(evidence["candidate"], passed=["goal", "partner"], failed=[])
    good = agent.record_code_checks(first["request_id"], parent=evidence["parent"], candidate=improved)
    assert good["status"] == "improved"
    agent.save(tmp_path / "challenged")
    with closing(WorldAdapter.load(tmp_path / "challenged")) as restored:
        for instructions_or_ids in (script, instructions(restored)):
            held = preview(restored, steps=instructions_or_ids)
            assert held["pattern"] == "refuted" and held["status"] == "needs_clarification"
            assert not held["patch"] and held["before"] == held["after"]
            assert not held["changed"] and not held["comparison"]
            assert held["refutations"][0]["comparison_id"] == feedback["comparison_id"]
        assert restored.preview_working_edits("p.py", ORIGINAL, instruction=script[0],
                                              target_sites=["1:5"])["after"] == digest(FIRST)
        assert restored.preview_working_edits("p.py", FIRST, instruction=script[1])["after"] == digest(FINAL)
        assert preview(restored, source=ORIGINAL + "# later\n")["patch"]
        other = restored.preview_edit_sequence("other.py", ORIGINAL, script, checker=check)
        assert other["after"] == first["after"] and other["patch"]


@pytest.mark.parametrize("fault", ["name", "before", "after", "suite", "history", "receipt"])
def test_inapplicable_reviews_cannot_leave_a_counterexample(agent, fault):
    edit = preview(agent)
    evidence = decisions(edit)
    plan = NodeID(edit["request_id"])
    if fault == "name":
        evidence["candidate"]["passed"] = ["other"]
    elif fault == "before":
        evidence["parent"]["sources"]["p.py"] = digest(FIRST)
    elif fault == "after":
        evidence["candidate"]["sources"]["p.py"] = digest(FIRST)
    elif fault == "suite":
        evidence["candidate"]["suite_sha256"] = digest("different")
    else:
        agent.s.set_attr(plan, fault, None)
    with pytest.raises(ValueError):
        agent.record_code_checks(edit["request_id"], **evidence)
    assert not agent.s.nodes("BindingCheck")
    assert preview(agent)["patch"] == edit["patch"]


@pytest.mark.parametrize("rule", ["binding_sequence_readback", "binding_sequence_assess", "binding_sequence_remember"])
def test_verifying_a_whole_proposal_uses_the_installed_rules(agent, rule):
    assert agent.inner.remove_rule(agent.inner.rule_names().index(rule))
    with pytest.raises(ValueError):
        edit = preview(agent)
        agent.record_code_checks(edit["request_id"], **decisions(edit))
    assert not agent.s.nodes("BindingCheck")


def test_cli_review_is_linked_to_the_original_sequence(agent, tmp_path):
    result = preview(agent)
    agent.save(tmp_path / "proposed")
    (tmp_path / "project").mkdir()
    evidence = tmp_path / "reports.json"
    evidence.write_text(json.dumps(decisions(result)))
    recorded = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", tmp_path / "project",
                               "--load-session", tmp_path / "proposed", "--save-session", tmp_path / "closed",
                               "--record-checks", str(result["request_id"]), "--observations", evidence],
                              capture_output=True, text=True, timeout=90)
    assert recorded.returncode == 2 and recorded.stdout, recorded.stderr
    answer = json.loads(recorded.stdout)
    assert answer["regressed"] == ["partner"]
    with closing(WorldAdapter.load(tmp_path / "closed")) as restored:
        denied = preview(restored)
        assert not denied["patch"] and denied["refutations"][0]["comparison_id"] == answer["comparison_id"]


def test_reorder_is_explicit_and_a_failed_review_follows_the_order_that_ran(agent, tmp_path):
    def gated(path, text):
        return report(path, text, a="a = 6" in text, b="b = 3" in text, c=text == FINAL)

    reverse = ["swap 7 for 8", "swap 3 for 6"]
    strict = preview(agent, gated, steps=reverse)
    assert strict["pattern"] == "no_progress" and len(strict["steps"]) == 1
    agent.save(tmp_path / "strict")
    with closing(WorldAdapter.load(tmp_path / "strict")) as restored:
        result = restored.preview_edit_sequence("p.py", ORIGINAL, reverse, checker=gated, reorder=True)
        assert result["after"] == digest(FINAL) and result["order"] == [1, 0]
        assert [r["index"] for r in result["steps"]] == [0, 1, 0]
        assert [r["before"] for r in result["steps"]] == [digest(ORIGINAL), digest(ORIGINAL), digest(FIRST)]
        bad = restored.record_code_checks(result["request_id"], **decisions(result))
        held = preview(restored, gated)
        assert not held["patch"] and not held["order"] and held["refutations"][0]["comparison_id"] == bad["comparison_id"]


@pytest.mark.parametrize("size", [2, 4, 8])
def test_reversed_chain_never_tries_an_instruction_twice_on_the_same_bytes(agent, size):
    source = "".join(f"v{i} = {100+i}\n" for i in range(size))
    commands = [f"swap {100+i} for {200+i}" for i in reversed(range(size))]
    observed = []

    def observe(path, text):
        observed.append(text)
        totals = {}
        for i in range(size):
            totals[str(i)] = f"v{i} = {200+i}\n" in text and all(totals.values())
        return report(path, text, **totals)

    edit = agent.preview_edit_sequence("p.py", source, commands, checker=observe, reorder=True)
    assert edit["order"] == list(reversed(range(size)))
    assert len(edit["steps"]) == len({(s["before"], s["index"]) for s in edit["steps"]}) == size * (size + 1) // 2
    assert len(observed) == len(edit["steps"]) * 2 + 1
    assert observed[-1] == "".join(f"v{i} = {200+i}\n" for i in range(size))


def test_no_measurements_after_a_round_with_no_progress(agent):
    def cyclic(path, text):
        return report(path, text, both=text == FINAL)

    result = agent.preview_edit_sequence("p.py", ORIGINAL, instructions(agent), checker=cyclic, reorder=True)
    assert not result["patch"] and not result["order"] and result["pattern"] == "blocked"
    assert [s["index"] for s in result["steps"]] == [0, 1]
    assert all(s["before"] == s["after"] == digest(ORIGINAL) for s in result["steps"])


def test_a_tie_can_be_revisited_after_the_tests_begin_to_distinguish_the_choices(agent):
    def observe(path, text):
        a, b, c = "a = 6" in text, "b = 6" in text, "c = 8" in text
        return report(path, text, need=a or b, next=c, keep=not (b and c))

    result = agent.preview_edit_sequence("p.py", ORIGINAL, instructions(agent), checker=observe, reorder=True)
    assert result["steps"][0]["checks"]["status"] == "ambiguous"
    assert result["order"] == [1, 0] and result["after"] == digest(FINAL)


def test_a_later_instruction_can_make_a_missing_input_available(agent):
    def observe(path, text):
        return report(path, text, first="3" not in text, last="9" in text)

    result = agent.preview_edit_sequence("p.py", "a = 3\n", ["swap 6 for 9", "swap 3 for 6"],
                                         checker=observe, reorder=True)
    assert result["steps"][0]["checks"]["status"] == "no_alternative"
    assert result["order"] == [1, 0] and result["after"] == digest("a = 9\n")


def test_observations_cannot_change_during_a_postponement(agent):
    calls = []

    def unstable(path, text):
        calls.append(text)
        return report(path, text, both=text == FINAL, shifted=len(calls) == 1)

    result = agent.preview_edit_sequence("p.py", ORIGINAL, instructions(agent), checker=unstable, reorder=True)
    assert result["pattern"] == "changed_observations" and not result["patch"]


def test_reordering_cannot_convert_an_existing_refutation_to_a_postponement(agent):
    edit = agent.preview_working_edits("p.py", ORIGINAL, instruction="swap 3 for 6", target_sites=["1:5"])
    agent.record_code_checks(edit["request_id"], **decisions(edit))
    result = agent.preview_edit_sequence("p.py", ORIGINAL, instructions(agent), checker=check, reorder=True)
    assert not result["patch"] and result["pattern"] == "refuted" and len(result["steps"]) == 1
    with pytest.raises(ValueError):
        agent.preview_edit_sequence("p.py", ORIGINAL, instructions(agent), checker=check, reorder="no")


@pytest.mark.skipif(not shutil.which("bwrap"), reason="local Python checks need bubblewrap")
def test_cli_only_changes_order_when_passed_the_flag(agent, tmp_path):
    root = tmp_path / "deposit"
    root.mkdir()
    (root / "p.py").write_text("a = 3\n")
    tests = tmp_path / "test_deposit.py"
    tests.write_text("import unittest, p\nclass Rate(unittest.TestCase):\n"
                     "    def test_lower(self): self.assertGreaterEqual(p.a, 6)\n"
                     "    def test_upper(self): self.assertEqual(p.a, 9)\n")
    script = tmp_path / "requests.json"
    script.write_text(json.dumps(["swap 6 for 9", "swap 3 for 6"]))
    agent.save(tmp_path / "session")

    def ask(*args):
        return subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", "p.py",
                               "--load-session", tmp_path / "session", "--sequence-edits", script,
                               "--test-edits", tests, "--json", "--explain", *args],
                              capture_output=True, text=True, timeout=90)

    first = ask()
    assert first.returncode == 2 and not json.loads(first.stdout)["patch"]
    next_try = ask("--allow-reordering")
    assert next_try.returncode == 0, next_try.stderr
    data = json.loads(next_try.stdout)
    assert data["order"] == [1, 0] and data["after"] == digest("a = 9\n")
    assert next_try.stderr.count("Step 1") == 2 and next_try.stderr.count("Step 2") == 1
    assert (root / "p.py").read_text() == "a = 3\n"


def scoped_sequence(world):
    before = {"one.py": "name()\nstart()\nend()\n", "two.py": "init()\nstart()\nrun(2)\n"}
    after = {p: s.replace("start()", "start()\nlisten()") for p, s in before.items()}
    shown = world.preview_working_files(after, parents=before, unit="module/*", within=True)
    return ["swap 3 for 6", dict(lesson_id=shown["lesson_ids"][0])]


PROGRAM = "a = 3\nb = 3\nstart()\nemit('π')\n"
UPDATED = PROGRAM.replace("a = 3", "a = 6").replace("start()", "start()\nlisten()")


def program_checks(path, text):
    return report(path, text, a="a = 6" in text, b="b = 3" in text, listener="start()\nlisten()" in text)


@pytest.mark.parametrize("reorder", [False, True])
def test_a_sequence_recovers_each_scope_after_restart(agent, tmp_path, reorder):
    steps = scoped_sequence(agent)
    agent.save(tmp_path / "known")
    with closing(WorldAdapter.load(tmp_path / "known")) as world:
        for leading in ("", "other()\n"):
            edit = world.preview_edit_sequence("app.py", leading + PROGRAM, steps, checker=program_checks,
                                               reorder=reorder)
            assert edit["after"] == digest(leading + UPDATED) and edit["order"] == [0, 1]
            expected = 3 + leading.count("\n")
            assert "windows" not in edit["steps"][0]
            assert edit["steps"][1]["windows"] == [dict(line=1, column=1, first=expected, last=expected)]
        changed = PROGRAM.replace("start()", "start()\nstart()")
        refused = preview(world, program_checks, changed, steps)
        assert refused["steps"][0]["changed"] == [1] and not refused["patch"] and not refused["changed"]
        assert refused["after"] == digest(changed)


@pytest.mark.parametrize("fault, expected", [("mixed", "ambiguous_scope"), ("invalid", "invalid_frame")])
def test_sequence_resolves_conflicting_scopes_before_running_checks(agent, fault, expected):
    steps = scoped_sequence(agent)
    lesson = steps[-1]["lesson_id"]
    first = agent.s.neighbours(NodeID(lesson), "binding_example")[0]
    if fault == "mixed":
        agent.s.set_attr(first, "isolate", False)
    else:
        agent.s.set_attr(first, "frame", {"valid": False})
    denied = preview(agent, lambda *_: pytest.fail("tested conflicting lessons"), PROGRAM, steps)
    assert denied["pattern"] == expected and not denied["patch"] and not denied["steps"]
    assert denied["unresolved"] == [dict(index=1, choices=[lesson], status=expected)]


@pytest.mark.parametrize("change", ["request", "document", "demonstration"])
def test_confirmation_rechecks_the_scope_of_the_selected_site(agent, change):
    steps = scoped_sequence(agent)
    final = []

    def observe(path, text):
        if text == UPDATED:
            final.append(text)
        if len(final) == 2:
            series, = agent.s.nodes("BindingSequence")
            request = agent.s.node(series)["attrs"]["history"][-1]["request"]
            if change == "request":
                agent.s.set_attr(request, "within", False)
            if change == "document":
                document = agent.s.node(request)["attrs"]["document"]
                agent.s.set_attr(request, "document", dict(document, within=False))
            if change == "demonstration":
                lesson = NodeID(steps[-1]["lesson_id"])
                agent.s.set_attr(agent.s.neighbours(lesson, "binding_example")[0], "isolate", False)
        return program_checks(path, text)

    held = preview(agent, observe, PROGRAM, steps)
    assert len(final) == 2 and held["pattern"] == "unconfirmed"
    assert not held["patch"] and held["after"] == digest(PROGRAM)


@pytest.mark.parametrize("reverse", [False, True])
def test_joint_check_pairs_a_contained_insertion_with_a_different_line(agent, reverse):
    steps = scoped_sequence(agent)

    def both(path, text):
        return report(path, text, combined=text == UPDATED)

    result = agent.preview_edit_sequence("app.py", PROGRAM, steps[::-1] if reverse else steps,
                                         checker=both, together=True)
    assert result["after"] == digest(UPDATED) and result["patch"]
    ranges = [(item["start"], item["stop"]) for item in result["joint"]["selected"]]
    assert ranges == ([(4, 4), (1, 2)] if reverse else [(1, 2), (4, 4)])
    assert not any(row["changed"] for row in result["steps"])


def test_ordered_use_of_an_approved_site_retains_the_initial_scope(agent, tmp_path):
    source = 'names = ["begin", "finish"]\n'
    taught = agent.preview_working_edits("start.py", source.replace('"finish"', '"close", "finish"'),
                                         parent=source, unit="list/*", within=True)
    step = dict(lesson_id=taught["lesson_ids"][0])
    review = {"items.py": 'stages = ["x", "finish", "z"]\n'}
    asked = agent.preview_working_files(review, **step, within=True)
    answer = agent.answer_working_files(review, asked["request_id"], "use")
    assert answer["patch"]
    agent.save(tmp_path / "accepted")
    unseen = 'a = 3\nstages = ["y", "k", "finish", "q"]\n'

    def checks(path, text):
        return report(path, text, change="a = 6" in text, closed='"close", "finish"' in text)

    with closing(WorldAdapter.load(tmp_path / "accepted")) as world:
        result = preview(world, checks, unseen, ["swap 3 for 6", step])
        assert result["status"] == "preview" and result["changed"] == [1, 2]
        assert '+stages = ["y", "k", "close", "finish", "q"]' in result["patch"]
        assert result["steps"][1]["windows"][0]["first"] == 2


def scoped_list(world):
    before = {f"{letter}.py": f'def f{letter}():\n    with lock:\n        data = ["{letter}", "end"]\n'
              for letter in "ab"}
    after = {p: s.replace('"end"', '"close", "end"') for p, s in before.items()}
    shown = world.preview_working_files(after, parents=before, unit="list/*", within=True)
    return dict(lesson_id=shown["lesson_ids"][0])


DIFFERENT = ('start()\ndef read():\n    a = ["x", "end", "tail"]\n'
             '    b = ["y", "end"]\n    return a, b\n')


def listen_and_close(path, text):
    return report(path, text, start="start()\nlisten()" in text, changed='"x", "close", "end"' in text)


def test_no_eligible_insertion_reports_the_missing_context_of_the_staged_file(agent, tmp_path):
    steps = [scoped_sequence(agent)[1], scoped_list(agent)]
    agent.save(tmp_path / "state")
    with closing(WorldAdapter.load(tmp_path / "state")) as world:
        result = preview(world, listen_and_close, DIFFERENT, steps)
        assert result["pattern"] == "no_alternative" and not result["patch"] and not result["changed"]
        one, two = result["steps"]
        assert one["after"] == two["before"] != result["before"] and not one["questions"]
        assert two["before"] == two["after"] and two["checks"]["tested"] == []
        question, = two["questions"]
        assert question["missing_roles"] == ["with_statement"] and question["covers"] == [4, 5]
        assert "options" not in question and "with_statement" not in question["context"]
        with pytest.raises(ValueError):
            world.answer_working_edit("p.py", DIFFERENT, two["request_id"], "use")

        contrast = 'def teach():\n    names = ["x", "end"]\n'
        world.preview_working_edits("more.py", contrast.replace('"end"', '"close", "end"'),
                                    parent=contrast, **steps[1], within=True)
        rechecked = preview(world, listen_and_close, DIFFERENT, steps)
        assert rechecked["changed"] == [2, 3] and not any(s["questions"] for s in rechecked["steps"])
        assert 'a = ["x", "close", "end", "tail"]' in rechecked["patch"]
        trials = rechecked["steps"][1]["checks"]["tested"]
        assert [row["sites"][0]["line"] for row in trials] == [4, 5]
        assert [row["failed"] for row in trials] == [[], ["changed"]]


def test_a_checked_window_cannot_use_ambiguity_as_approval(agent):
    step = scoped_list(agent)
    source = 'def run():\n    with lock:\n        result = ["end", "end"]\n'
    result = agent.preview_working_edits("file.py", source, **step, within=True, checker=listen_and_close)
    assert result["checks"]["status"] == "no_alternative" and not result["patch"]
    prompt, = result["questions"]
    assert len(prompt["sites"]) == 2 and "options" not in prompt
    clean = agent.preview_working_edits("file.py", source, **step, within=True,
                                       checker=lambda p, t: report(p, t, already=True))
    assert clean["checks"]["status"] == "already_satisfied" and not clean["questions"] and not clean["patch"]


@pytest.mark.skipif(not shutil.which("bwrap"), reason="local Python checks need bubblewrap")
def test_cli_explains_missing_roles_for_a_checked_context_and_staged_lines(agent, tmp_path):
    step = scoped_list(agent)
    root = tmp_path / "work"
    root.mkdir()
    source = "a = 3\n" + DIFFERENT.split("\n", 1)[1]
    (root / "p.py").write_text(source)
    suite = tmp_path / "test_contents.py"
    suite.write_text('import p, unittest\nclass Contents(unittest.TestCase):\n'
                     '    def test_number(self): self.assertEqual(p.a, 6)\n'
                     '    def test_list(self): self.assertIn("close", p.read()[0])\n')
    steps = tmp_path / "steps.json"
    steps.write_text(json.dumps(["swap 3 for 6", step]))
    agent.save(tmp_path / "state")

    def ask(*request):
        result = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", "p.py",
                                 "--load-session", tmp_path / "state", *map(str, request),
                                 "--test-edits", suite, "--json", "--explain"], capture_output=True, text=True,
                                timeout=90)
        assert result.returncode == 2 and "with_statement" in result.stderr, result.stderr
        response = json.loads(result.stdout)
        assert not response["patch"] and not response["changed"]
        assert "--answer-edit" not in result.stderr
        return response, result.stderr

    direct, _ = ask("--recall-edits", step["lesson_id"], "--within")
    staged, explanation = ask("--sequence-edits", steps)
    assert "temporary file at step 2" in explanation and "lines [3, 4]" in explanation
    assert staged["steps"][-1]["questions"] == direct["questions"]
    assert (root / "p.py").read_text() == source

def composite_lessons(world, *, ext="js", unit="number"):
    def learn(suffix, kind, a, b):
        demo = {name + "." + suffix: a for name in ("north", "south")}
        lesson = world.preview_working_files({p: b for p in demo}, parents=demo, unit=kind)
        key, = lesson["lesson_ids"]
        return dict(lesson_id=key)

    return [learn("sh", "variable_assignment", "MODE=old\n", "MODE=new\n"),
            learn(ext, unit, "x = 4\n", "x = 5\n")]


def composite(label="SOURCE", value=4):
    return f"""MODE=old
echo 'unchanged'
cat <<'{label}'
x = {value}
{label}
"""


def combined_check(path, text):
    return report(path, text, shell="MODE=new\n" in text, body="\nx = 5\n" in text, kept="unchanged" in text)


@pytest.mark.parametrize("ext,kind,language", [("py", "integer", "python"), ("js", "number", "javascript")])
@pytest.mark.parametrize("mode", ["ordered", "reorder", "together"])
def test_one_script_has_two_readings_but_every_check_sees_the_whole_file(tmp_path, ext, kind, language, mode):
    with closing(WorldAdapter(seeds=())) as w:
        steps = composite_lessons(w, ext=ext, unit=kind)
        w.save(tmp_path / "taught")
    source = composite()
    revised = source.replace("old", "new").replace("x = 4", "x = 5")
    seen = []

    def observe(path, text):
        assert path == "sample.sh" and "cat <<'SOURCE'" in text and text.endswith("SOURCE\n")
        seen.append(text)
        return combined_check(path, text)

    with closing(WorldAdapter.load(tmp_path / "taught")) as w:
        edit = w.preview_edit_sequence("sample.sh", source, steps, checker=observe, heredoc=("SOURCE", language),
                                       reorder=mode == "reorder", together=mode == "together")
        assert edit["after"] == digest(revised) and seen[0] == source and seen[-1] == revised
        assert edit["patch"].count("+++ b/sample.sh") == 1
        assert [s["view"] for s in edit["steps"]] == [("bash", None), (language, ("SOURCE", language))]
        for step in edit["steps"]:
            doc = w.s.node(NodeID(step["request_id"]))["attrs"]["document"]
            assert doc["view"] == step["view"]


@pytest.mark.parametrize("fault", ["section", "support", "document", "step", "final", "fields"])
def test_confirming_the_combined_patch_rechecks_each_reading_and_its_evidence(agent, fault):
    steps = composite_lessons(agent)
    calls = []

    def observe(path, text):
        calls.append(text)
        if len(calls) == 5:
            series, = agent.s.nodes("BindingSequence")
            data = agent.s.node(series)["attrs"]
            lesson = NodeID(steps[0]["lesson_id"])
            example = next(x for x in agent.s.nodes("BindingExample") if agent.inner.has_edge(lesson, "binding_example", x))
            if fault == "section":
                agent.s.set_attr(series, "views", [("bash", None), ("javascript", ("OTHER", "javascript"))])
            elif fault == "support":
                agent.s.remove_edge(lesson, "binding_example", example)
            elif fault == "document":
                request = data["history"][0]["request"]
                doc = agent.s.node(request)["attrs"]["document"]
                doc["view"] = ("javascript", ("SOURCE", "javascript"))
                agent.s.set_attr(request, "document", doc)
            elif fault == "step":
                rows = data["steps"]
                rows[0]["view"] = rows[1]["view"]
                agent.s.set_attr(series, "steps", rows)
            elif fault == "fields":
                agent.s.set_attr(example, "before", [("javascript/number", "4")])
            else:
                return report(path, text, shell=False, body=True, kept=True)
        return combined_check(path, text)

    result = agent.preview_edit_sequence("x.sh", composite(), steps, checker=observe, heredoc=("SOURCE", "javascript"))
    assert len(calls) == 5 and result["pattern"] == "unconfirmed"
    assert not result["patch"] and result["before"] == result["after"] == digest(composite())


@pytest.mark.parametrize("wrong", ["bash", "python"])
def test_a_grammar_must_identify_one_and_only_one_reading(agent, wrong):
    steps = composite_lessons(agent)
    result = agent.preview_edit_sequence("a.sh", composite(), steps, checker=lambda *_: pytest.fail(),
                                         heredoc=("SOURCE", wrong))
    assert result["pattern"] == "unresolved_reading" and not result["patch"] and not result["steps"]
    assert [e["index"] for e in result["unresolved"]] == ([0, 1] if wrong == "bash" else [1])


def test_the_same_phrase_can_name_new_sections_but_cannot_supply_a_missing_site(agent, tmp_path):
    steps = composite_lessons(agent)
    name, key = "update the pair", None
    for mark in ("DEMO", "CONTROL"):
        answer = agent.preview_edit_sequence(mark + ".sh", composite(mark), steps, checker=combined_check,
                                             heredoc=(mark, "javascript"))
        info = agent.teach_edit_sequence(answer["request_id"], name, routine_id=key)
        assert info["pattern"] == ("need_examples" if key is None else "supported")
        key = info["routine_id"]
    agent.save(tmp_path / "pair")
    with closing(WorldAdapter.load(tmp_path / "pair")) as w:
        options = dict(checker=combined_check, heredoc=("NEW", "javascript"))
        missing = w.preview_taught_edits("c.sh", composite("NEW", 8), name, **options)
        assert not missing["patch"] and missing["before"] == missing["after"]
        changed = w.preview_taught_edits("c.sh", composite("NEW"), name, **options)
        assert changed["status"] == "preview" and changed["routine"]["routine_id"] == key
        assert changed["steps"][1]["view"] == ("javascript", ("NEW", "javascript"))


def test_a_missing_section_holds_the_whole_plan_before_any_measurement(agent):
    steps = composite_lessons(agent)
    result = agent.preview_edit_sequence("x.sh", composite(), steps, checker=lambda *_: pytest.fail())
    assert result["pattern"] == "unresolved_reading" and not result["patch"] and not result["steps"]
    assert [e["index"] for e in result["unresolved"]] == [1]


def test_a_host_step_cannot_rewrite_the_contents_of_a_declared_section(agent):
    steps = composite_lessons(agent)
    demo = {p: composite() for p in ("one.sh", "two.sh")}
    lesson = agent.preview_working_files({p: s.replace("x = 4", "x = 3") for p, s in demo.items()},
                                         parents=demo, unit="heredoc_body")
    first = dict(lesson_id=lesson["lesson_ids"][0])
    direct = agent.preview_working_edits("x.sh", composite(), **first)
    assert "+x = 3" in direct["patch"]
    with pytest.raises(ValueError, match="host proposal changed"):
        agent.preview_edit_sequence("x.sh", composite(), [first, steps[1]], checker=combined_check,
                                    heredoc=("SOURCE", "javascript"))


@pytest.mark.parametrize("together", [False, True])
def test_an_instruction_can_change_the_shell_in_one_file_and_the_literal_body_in_another(together):
    source = {"first.sh": composite(), "second.sh": composite()}
    expected = {"first.sh": composite().replace("MODE=old", "MODE=new"), "second.sh": composite(value=5)}

    def check(files):
        assert set(files) == set(source) and all(text.endswith("SOURCE\n") for text in files.values())
        successful = {p: files[p] == expected[p] for p in files}
        tests = {"combined": all(successful.values())} if together else successful
        return dict(sources={p: digest(t) for p, t in files.items()}, suite_sha256=digest("separate scripts"),
                    passed=[k for k in tests if tests[k]], failed=[k for k in tests if not tests[k]])

    with closing(WorldAdapter(seeds=())) as w:
        steps = composite_lessons(w, ext="py", unit="integer")
        options = dict(check_files=check, together=together, heredoc=("SOURCE", "python"))
        result = w.preview_file_sequence(source, steps, **options)
        assert result["patch"] and result["changed"] == ["first.sh:1", "second.sh:4"]
        assert [s["view"] for s in result["steps"]] == [("bash", None), ("python", ("SOURCE", "python"))]
        assert {p["path"]: p["after"] for p in result["files"]} == {p: digest(t) for p, t in expected.items()}
        with pytest.raises(ValueError):
            w.preview_file_sequence({**source, "second.sh": composite("OTHER")}, steps, **options)
