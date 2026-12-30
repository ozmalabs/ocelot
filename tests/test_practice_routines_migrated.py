"""A label names a checked change. The source and intended behaviour are new on each use."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from substrate.world_adapter import WorldAdapter


def digest(code):
    return sha256(code.encode()).hexdigest()


def teach_swap(world, name):
    lesson = world.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n", unit="integer",
                                         instruction=f"{name} 1 for 4")
    taught = world.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                         lesson_id=lesson["lesson_ids"][0], instruction=f"{name} 2 for 5")
    assert taught["pattern"] == "supported"


@pytest.fixture
def agent():
    with closing(WorldAdapter(seeds=())) as world:
        teach_swap(world, "swap")
        yield world


def phrase(n):
    return f"füge {n + 3} und {n + 4} statt {n} und {n + 1} ein"


def issue(world, n, *, ask=None, rid=None, joint=True, onchange=None, accept=True, ordinary=False):
    original = f"a = {n}\nb = {n + 1}\n"
    calls = []

    def observe(path, code):
        calls.append(code)
        a, b = (int(line.split()[-1]) for line in code.splitlines())
        tests = {"a": a == n + 3, "b": b == n + 4}
        if joint:
            tests = {"sum": a + b == 2 * n + 7}
        if onchange:
            onchange(len(calls))
        return dict(sources={path: digest(code)}, suite_sha256=digest(str((n, joint, accept))),
                    passed=[k for k in tests if tests[k] and accept], failed=[k for k in tests if not tests[k] or not accept])

    if ask is None:
        steps = [f"swap {n} for {n + 3}", f"swap {n + 1} for {n + 4}"]
        result = world.preview_edit_sequence("code.py", original, steps, checker=observe, together=joint)
    elif ordinary:
        result = world.preview_working_edits("code.py", original, instruction=ask, checker=observe)
    else:
        result = world.preview_taught_edits("code.py", original, ask, checker=observe, routine_id=rid)
    if result["patch"]:
        assert result["after"] == digest(f"a = {n + 3}\nb = {n + 4}\n") == digest(calls[-1])
    else:
        assert result["after"] == digest(original)
    return result, len(calls)


def name(world, n, rid=None, *, label=phrase, joint=True):
    edit, _ = issue(world, n, joint=joint)
    assert edit["patch"]
    return world.teach_edit_sequence(edit["request_id"], label(n), routine_id=rid)


def library(world, *, label=phrase, joint=True):
    first = name(world, 10, label=label, joint=joint)
    assert first["pattern"] == "need_examples"
    return name(world, 20, first["routine_id"], label=label, joint=joint)


@pytest.mark.parametrize("joint", [False, True])
def test_learn_across_different_sources_and_try_fresh_words_after_reload(agent, tmp_path, joint):
    taught = library(agent, joint=joint)
    assert taught["pattern"] == "supported"
    agent.save(tmp_path / "trained")
    with closing(WorldAdapter.load(tmp_path / "trained")) as world:
        r, count = issue(world, 65, ask=phrase(65), joint=joint)
        assert r["patch"] and count == (6 if joint else 5)
        assert r["routine"] == dict(routine_id=taught["routine_id"], status="selected", choices=[],
                                    examples=taught["examples"], together=joint,
                                    instructions=["swap 65 for 68", "swap 66 for 69"])
        assert [step["index"] for step in r["steps"]] == [0, 1]
        assert not world.s.nodes("BindingCheck")
        same, runs = issue(world, 65, ask=phrase(65), joint=joint, ordinary=True)
        assert runs == count and same["patch"] == r["patch"] and same["routine"] == r["routine"]
        heard = world.s.node(NodeID(same["utterance_id"]))["attrs"]
        assert heard["status"] == "sequence" and heard["routines"] == [NodeID(taught["routine_id"])]
        copy = world.teach_edit_sequence(r["request_id"], "try to teach this", routine_id=taught["routine_id"])
        assert copy["status"] == "unconfirmed" and copy["examples"] == taught["examples"]
        refused, n = issue(world, 70, ask=phrase(70), joint=joint, accept=False)
        assert n > 1 and not refused["patch"]
        held = world.teach_edit_sequence(refused["request_id"], "something else")
        assert held["status"] == "unconfirmed" and not held["examples"]


def test_repeated_bytes_do_not_demonstrate_transfer(agent):
    first = name(agent, 30)
    duplicate = agent.teach_edit_sequence(first["request_id"], phrase(30), routine_id=first["routine_id"])
    assert duplicate["status"] == "duplicate" and duplicate["examples"] == first["examples"]
    second = name(agent, 30, first["routine_id"])
    assert second["pattern"] == "need_examples"
    result, n = issue(agent, 30, ask=phrase(30))
    assert result["pattern"] == "unknown_instruction" and not n


@pytest.mark.parametrize("label, expected", [
    (lambda n: "do it", "unbound_output"),
    (lambda n: phrase(n) + f" in area{n}", "unexplained_word"),
    (lambda n: phrase(n) + (" please" if n == 10 else ""), "inconsistent_layout"),
    (lambda n: phrase(n).replace(str(n + 1), str(n + 18)), "unbound_output"),
])
def test_every_parameter_needs_evidence_in_both_directions(agent, label, expected):
    taught = library(agent, label=label)
    assert taught["pattern"] == expected
    result, runs = issue(agent, 50, ask=label(50))
    assert not runs and result["pattern"] == "unknown_instruction"


def test_mixed_modes_cannot_be_silently_ignored(agent):
    first = library(agent)
    assert first["pattern"] == "supported"
    more = name(agent, 40, first["routine_id"], joint=False)
    assert more["pattern"] == "inconsistent_layout"
    result, n = issue(agent, 60, ask=phrase(60))
    assert not n and not result["patch"]


def test_repeated_arguments_must_agree(agent):
    def label(n):
        return f"{phrase(n)} per {n}"

    library(agent, label=label)
    for phrase_text in (label(40).replace("per 40", "per 41"), label(40).replace("statt", "with"), ""):
        if phrase_text:
            r, count = issue(agent, 40, ask=phrase_text)
            assert not count and r["pattern"] == "unknown_instruction"
        else:
            with pytest.raises(ValueError, match="1 to 64 words"):
                issue(agent, 40, ask=phrase_text)
    correct, n = issue(agent, 40, ask=label(40))
    assert correct["patch"] and n == 6


def test_two_matching_routines_need_the_teachers_choice(agent):
    first = library(agent)
    other = library(agent, joint=False)
    rejected, n = issue(agent, 30, ask=phrase(30))
    assert not n and rejected["pattern"] == "ambiguous_instruction"
    assert sorted(rejected["routine"]["choices"]) == [first["routine_id"], other["routine_id"]]
    plain, calls = issue(agent, 30, ask=phrase(30), ordinary=True)
    assert calls == 0 and not plain["patch"] and plain["pattern"] == "ambiguous_instruction"
    assert plain["candidate_routines"] == sorted(rejected["routine"]["choices"])
    explicit, n = issue(agent, 30, ask=phrase(30), rid=first["routine_id"])
    assert explicit["patch"] and n == 6
    for wrong in (True, -1, "30", first["request_id"], 2**32):
        with pytest.raises(ValueError, match="world-local"):
            issue(agent, 40, ask=phrase(40), rid=wrong)
        with pytest.raises(ValueError, match="world-local"):
            agent.teach_edit_sequence(wrong if wrong != first["request_id"] else first["routine_id"], phrase(10))


@pytest.mark.parametrize("case", ["more", "changed", "command", "removed", "refuted", "owner", "evidence", "relation"])
def test_do_not_choose_from_a_subset_of_the_examples(agent, case):
    taught = library(agent)
    rid = NodeID(taught["routine_id"])
    first = NodeID(taught["examples"][0])
    attrs = agent.s.node(first)["attrs"]
    if case == "more":
        step = attrs["steps"][0]
        agent.preview_working_edits("c.py", "k = 9\n", parent="k = 6\n", lesson_id=step["lesson"].value,
                                    instruction="swap 6 for 9")
    if case == "changed":
        agent.s.set_attr(first, "history", [])
    if case == "command":
        agent.s.set_attr(first, "command", dict(attrs["command"], order=[1, 0]))
    if case == "removed":
        agent.s.set_attr(first, "receipt", None)
        agent.s.set_attr(first, "rendered", None)
    if case == "owner":
        agent.s.set_attr(first, "owner", rid)
    if case == "evidence":
        agent.s.set_attr(rid, "examples", agent.s.node(rid)["attrs"]["examples"][1:])
    if case == "relation":
        relation = agent.s.node(rid)["attrs"]["relation"]
        agent.s.set_attr(rid, "relation", dict(relation, routes=relation["routes"][::-1]))
    if case == "refuted":
        def readings(pin, ok):
            return dict(sources={"code.py": pin}, suite_sha256=digest("additional"),
                        passed=["other"] if ok else [], failed=[] if ok else ["other"])

        review = agent.record_code_checks(first.value, parent=readings(attrs["before"], True),
                                          candidate=readings(attrs["command"]["after"], False))
        assert review["regressed"] == ["other"]
    result, n = issue(agent, 60, ask=phrase(60))
    assert result["pattern"] == "stale" and not n and not result["patch"]
    routed, calls = issue(agent, 60, ask=phrase(60), ordinary=True)
    assert routed["pattern"] == "stale_sequence" and not calls and not routed["patch"]
    assert name(agent, 70, rid.value)["status"] == "unconfirmed"


def test_check_the_teachers_evidence_again_after_testing_the_new_source(agent):
    saved = library(agent)

    def forget(run):
        if run == 6:
            agent.s.set_attr(NodeID(saved["examples"][1]), "history", [])

    result, n = issue(agent, 60, ask=phrase(60), onchange=forget)
    assert n == 6 and result["pattern"] == "unconfirmed" and not result["patch"]


def test_teach_the_successful_order_and_reuse_a_repeated_argument(agent):
    teach_swap(agent, "finish")
    rid = None
    for n in (12, 22, 32):
        def check(path, code):
            x = int(code.split()[-1])
            readings = {"valid": x > n, "complete": x == n + 2}
            return dict(sources={path: digest(code)}, suite_sha256=digest(str(n)),
                        passed=[k for k in readings if readings[k]], failed=[k for k in readings if not readings[k]])

        source = f"def f(): return {n}\n"
        label = f"sail from {n} via {n + 1} to {n + 2}"
        steps = [f"finish {n + 1} for {n + 2}", f"swap {n} for {n + 1}"]
        if n != 32:
            edit = agent.preview_edit_sequence("f.py", source, steps, checker=check, reorder=True)
            assert edit["order"] == [1, 0] and len(edit["steps"]) == (3 if n == 12 else 2)
            rid = agent.teach_edit_sequence(edit["request_id"], label, routine_id=rid)["routine_id"]
        else:
            learned = agent.preview_taught_edits("f.py", source, label, checker=check)
            assert learned["order"] == [0, 1] and not learned["order_evidence"]
            assert learned["routine"]["instructions"] == steps[::-1]
            assert learned["after"] == digest("def f(): return 34\n")


def test_oversize_expansion_is_not_sent_to_a_checker(agent):
    def label(n):
        return f"{n} {n+1} {n+3} {n+4}"

    library(agent, label=label)
    result, n = issue(agent, 30, ask="x" * 1015 + " 2 3 4")
    assert result["pattern"] == "instruction_too_long" and not n


def test_cli_tutor_names_then_asks_once_after_a_restart(agent, tmp_path):
    root = tmp_path / "code"
    root.mkdir()
    source = root / "prices.py"
    original = "a = 77\nb = 78\n"
    source.write_text(original)
    suite = tmp_path / "test_pair.py"
    suite.write_text("import unittest, prices\nclass Costs(unittest.TestCase):\n"
                     "    def test_total(self): self.assertEqual(prices.a + prices.b, 161)\n")
    examples = [issue(agent, n)[0]["request_id"] for n in (10, 20)]
    agent.save(tmp_path / "start")

    def run(session, *args, ok=True):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--load-session", tmp_path / session]
        result = subprocess.run([*command, *args], capture_output=True, text=True, timeout=90)
        assert result.returncode == (0 if ok else 2), result.stderr
        return result

    teach = ["--teach-sequence", str(examples[0]), phrase(10)]
    assert "--save-session" in run("start", *teach, ok=False).stderr
    one = json.loads(run("start", *teach, "--save-session", tmp_path / "one").stdout)
    assert one["pattern"] == "need_examples"
    rid = str(one["routine_id"])
    two = run("one", "--teach-sequence", str(examples[1]), phrase(20), "--routine", rid,
              "--save-session", tmp_path / "two")
    assert json.loads(two.stdout)["pattern"] == "supported"
    opts = ["--file", source.name, "--ask-sequence", phrase(77), "--test-edits", suite]
    trial = run("two", *opts, "--explain", "--json")
    reply = json.loads(trial.stdout)
    assert reply["after"] == digest("a = 80\nb = 81\n") and reply["routine"]["examples"] == examples
    assert f"Routine {rid}" in trial.stderr and "swap 77 for 80" in trial.stderr
    ask = ["--file", source.name, "--ask-edit", phrase(77), "--json", "--explain"]
    unmet = run("two", *ask, ok=False)
    untested = json.loads(unmet.stdout)
    assert untested["pattern"] == "needs_sequence_checks" and untested["candidate_routines"] == [int(rid)]
    assert "--test-edits" in unmet.stderr and not untested["patch"]
    checked = run("two", *ask, "--test-edits", suite)
    plain = json.loads(checked.stdout)
    assert plain["patch"] == reply["patch"] and plain["routine"] == reply["routine"]
    assert f"Routine {rid}" in checked.stderr and "swap 77 for 80" in checked.stderr
    assert "--check-together" in run("two", *opts, "--check-together", ok=False).stderr
    assert "--ask-sequence" in run("two", "--ask-sequence", phrase(77), ok=False).stderr
    assert "--routine" in run("two", "--ask-edit", phrase(77), "--routine", rid, ok=False).stderr
    assert source.read_text() == original


def test_a_single_edit_and_a_sequence_can_have_the_same_name(agent, tmp_path):
    routine = library(agent)
    code = "pair(65, 66)\n"
    before = agent.preview_working_edits("pack.py", code, instruction=phrase(65))
    assert before["pattern"] == "needs_sequence_checks" and not before["patch"]

    # The same words now also teach one replacement. There is no
    # general preference for the more elaborate or the newer lesson.
    lesson = None
    for n in (10, 20):
        shown = agent.preview_working_edits(
            f"pack{n}.py", f"pair({n + 3}, {n + 4})\n", parent=f"pair({n}, {n + 1})\n",
            lesson_id=lesson, unit="call/argument_list" if lesson is None else None, instruction=phrase(n))
        lesson, = shown["lesson_ids"]
    assert shown["pattern"] == "supported"
    agent.save(tmp_path / "both")
    with closing(WorldAdapter.load(tmp_path / "both")) as w:
        result, runs = issue(w, 65, ask=phrase(65), ordinary=True)
        assert not runs and not result["patch"] and result["pattern"] == "ambiguous_instruction"
        assert result["candidate_lessons"] == [lesson]
        assert result["candidate_routines"] == [routine["routine_id"]]
        question = w.preview_working_edits("pack.py", code, instruction=phrase(65))
        assert not question["patch"] and question["pattern"] == result["pattern"]
        explicit = w.preview_working_edits("pack.py", code, instruction=phrase(65), lesson_id=lesson)
        assert explicit["lesson_ids"] == [lesson] and explicit["method"] == "instruction"
        assert issue(w, 65, ask=phrase(65), rid=routine["routine_id"])[0]["patch"]


def test_a_sequence_cannot_discard_constraints_or_make_up_an_interpretation(agent):
    library(agent)
    text = "a = 65\nb = 66\n"

    def unexpected(*args):
        pytest.fail("an unresolved instruction reached a checker")

    for option in (dict(unit="integer"), dict(keep_lines=[1])):
        with pytest.raises(ValueError, match="own steps"):
            agent.preview_working_edits("code.py", text, instruction=phrase(65), checker=unexpected, **option)
    with pytest.raises(ValueError, match="own steps"):
        agent.preview_working_files({"a.py": text, "b.py": text}, instruction=phrase(65), check_files=unexpected,
                                    unit="integer")
    assert agent.inner.remove_rule(agent.inner.rule_names().index("binding_interpret"))
    result = agent.preview_working_edits("code.py", text, instruction=phrase(65), checker=unexpected)
    assert not result["patch"] and not result["candidate_lessons"] and not result.get("candidate_routines")


@pytest.mark.parametrize("joint", [False, True])
@pytest.mark.parametrize("ordinary", [True, False])
def test_a_phrase_demonstrated_on_one_file_can_change_two_after_restart(agent, tmp_path, joint, ordinary):
    library(agent, joint=joint)
    agent.save(tmp_path / "trained")
    before = {"b.py": "b = 66\n", "a.py": "a = 65\n"}
    after = {"b.py": "b = 69\n", "a.py": "a = 68\n"}
    calls = []

    def observe(files):
        calls.append(files.copy())
        a, b = [int(files[path].split()[-1]) for path in sorted(files)]
        goals = {"sum": a + b == 137} if joint else {"first": a == 68, "second": b == 69}
        return dict(suite_sha256=digest("different files"), sources={k: digest(v) for k, v in files.items()},
                    passed=[k for k in goals if goals[k]], failed=[k for k in goals if not goals[k]])

    with closing(WorldAdapter.load(tmp_path / "trained")) as world:
        request = world.preview_working_files if ordinary else world.preview_file_sequence
        result = request(before, instruction=phrase(65), check_files=observe)
    assert result["patch"] and result["method"] == "sequence" and result["changed"] == ["b.py:1", "a.py:1"]
    assert result["routine"]["instructions"] == ["swap 65 for 68", "swap 66 for 69"]
    assert result["comparison"]["status"] == "improved"
    assert calls[-2:] == [after, after] and len(calls) == (6 if joint else 5)
    assert {v["path"]: v["after"] for v in result["files"]} == {p: digest(t) for p, t in after.items()}


def test_only_a_learned_joint_step_can_use_a_location(agent):
    library(agent, joint=False)
    source = "a = 65\nb = 66\n"

    def never(*args):
        pytest.fail("an ordered step should not accept a target")

    for request in (agent.preview_taught_edits, agent.preview_working_edits):
        held = request("code.py", source, instruction=phrase(65), checker=never, target_sites=["1"])
        assert held["pattern"] == "joint_required" and not held["patch"]
