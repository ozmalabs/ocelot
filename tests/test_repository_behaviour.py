"""Check the independent setup and scoring rules without replaying any project."""
import ast
import json
from pathlib import Path

import pytest

from evaluation.repository_coding.behaviour import cases, select


def test_size_groups_and_disjoint_roles():
    code, test = "src/one/file.py", "tests/test_file.py"
    change = {code: (1, 1), test: (3, 2)}
    assert cases.roles("one", change)["group"] == "one"
    assert cases.roles("one", {**change, code: (0, 2)})["group"] == "broader"
    assert cases.roles("one", {**change, code: (16, 16)})["group"] == "broader"
    assert cases.roles("one", {**change, code: (17, 16)}) == "size"
    assert cases.roles("one", {**change, test: (0, 1)}) == "size"
    assert cases.roles("one", {**change, "src/one/other.py": (1, 0)}) == "scope"
    assert cases.roles("one", {**change, "one/tests/test_other.py": (1, 1)}) == "scope"
    assert not cases.implementation("one", "one/tests/test_file.py")
    assert cases.implementation("one", "one/submodule/__init__.py")
    assert not cases.implementation("one", "other/one/file.py")


def test_all_variants_stay_together():
    outcomes = {"f::test_b[0]": True, "f::test_b[1]": False, "f::test_x": False,
                "f::test_a": True, "f::test_c[::]": True, "f::test_d": True}
    assert list(cases.split(outcomes)) == ["f::test_b[0]", "f::test_b[1]", "f::test_a", "f::test_c[::]"]
    assert cases.split({**outcomes, "f::test_d": False}) is None
    assert cases.split(dict.fromkeys(outcomes, True)) is None


def test_hidden_function_and_decorator_do_not_reach_public_file():
    source = """\
import pytest


def helper():
    return 1


@pytest.mark.parametrize('a', [90, 92])
def test_hidden(a):
    assert helper() != a


class TestCalls:
    @pytest.mark.parametrize('a', [10, 11])
    def test_exposed(self, a):
        assert helper() < a

    def test_private(self):
        assert helper() == 1
"""
    public = {"file.py::TestCalls::test_exposed[10]": True, "file.py::TestCalls::test_exposed[11]": True}
    body = cases.reduce_module("file.py", source, public)
    assert "90" not in body and "test_hidden" not in body and "test_private" not in body
    assert "def helper()" in body
    assert "10, 11" in body
    assert "def test_exposed" in body
    assert len(body.splitlines()) == len(source.splitlines())
    ast.parse(body)
    with pytest.raises(ValueError):
        cases.reduce_module("file.py", source, {"file.py::test_generated": False})
    with pytest.raises(ValueError):
        cases.reduce_module("file.py", source + "\ndef test_hidden(): pass\n", public)


def test_setup_exclusion_precedes_trials_and_does_not_count_as_a_result(monkeypatch):
    rows = [{"group": "one", "id": i} for i in range(12)] + [{"group": "broader", "id": 12}]
    monkeypatch.setattr(cases, "ordered", lambda root, tips: (rows, {}))

    def qualify(root, row):
        if not row["id"]:
            raise ValueError()
        return row

    monkeypatch.setattr(cases, "qualify", qualify)
    manifest = select.select(Path("."), {})
    assert [r["id"] for r in manifest["cases"]] == list(range(1, 11)) + [12]
    assert select.summary(manifest) == {"one": {"setup": 1, "selected": 10}, "broader": {"selected": 1}}


def test_submission_requires_two_distinct_channels_and_unchanged_private_answers(tmp_path):
    from evaluation.repository_coding.behaviour import submit, grade
    from evaluation.repository_coding.repair.fixtures import write

    output = tmp_path / "manifest.json"
    folder = output.with_suffix(".private")
    folder.mkdir()
    row = dict(id="a"*40, ticket_sha256="b"*64, corpus_sha256="c"*64, public_sha256="d"*64)
    attempts = {}
    for mode in submit.MODES["baseline"]:
        suite = None if mode == "ticket" else "e"*64
        attrs = dict(suite_sha256=suite or "", budget="128" if suite else "0")
        graph = {"nodes": [dict(type="CodeRepairGoal", attrs=attrs)]}
        answer = dict(status="needs_clarification", trials=0, engine="ocelot:code/1",
                      native_graph=graph, corpus_sha256=row["corpus_sha256"])
        record = dict(**row, answer=answer, role="baseline", mode=mode, milliseconds=1, suite_sha256=suite)
        file = folder / f"{row['id']}.{mode}.json"
        attempts[mode] = write(file, record)
        with pytest.raises(RuntimeError):
            submit.check(dict(record, answer=dict(answer, trials=129)), row, mode, "baseline")
    entry = dict(id=row["id"], attempts=attempts)
    write(output, dict(schema="ocelot.behaviour.submissions.v1", selection_sha256=submit.SELECTION,
                       role="baseline", revision=cases.BASE, editor_sha256="f"*64, budget=128, seconds=300,
                       submissions=[entry], runtime=submit.runtime()))
    assert grade.verify(output, [row], "baseline", submit.SELECTION)[0] == [entry]
    original = json.loads(output.read_bytes())
    original["runtime"][submit.CONDITION_RUNNER.name] = grade.ORIGINAL_UNUSED
    first = tmp_path / "original.json"
    copies = first.with_suffix(".private")
    copies.mkdir()
    for item in folder.iterdir():
        earlier = dict(json.loads(item.read_bytes()), milliseconds=100)
        original["submissions"][0]["attempts"][earlier["mode"]] = write(copies / item.name, earlier)
    first.write_text(json.dumps(original))
    with pytest.raises(RuntimeError):
        grade.verify(first, [row], "baseline", submit.SELECTION)
    _, meta = grade.verify(first, [row], "baseline", submit.SELECTION, repeat=output)
    assert meta["repeat"]["identical_except_time_and_trial_ids"] == 2
    active = original["runtime"][submit.ENTRY.name]
    original["runtime"][submit.ENTRY.name] = "0"*64
    first.write_text(json.dumps(original))
    with pytest.raises(RuntimeError):
        grade.verify(first, [row], "baseline", submit.SELECTION, repeat=output)
    original["runtime"][submit.ENTRY.name] = active
    altered = copies / file.name
    earlier = json.loads(altered.read_bytes())
    earlier["answer"]["reason"] = "altered explanation"
    altered.unlink()
    original["submissions"][0]["attempts"][earlier["mode"]] = write(altered, earlier)
    first.write_text(json.dumps(original))
    with pytest.raises(RuntimeError, match="answers differ"):
        grade.verify(first, [row], "baseline", submit.SELECTION, repeat=output)
    with pytest.raises(RuntimeError):
        grade.verify(output, [row], "baseline", submit.CALIBRATION)
    file.write_bytes(file.read_bytes() + b"\n")
    with pytest.raises(RuntimeError, match="changed"):
        grade.verify(output, [row], "baseline", submit.SELECTION)


def test_comparison_checks_fresh_trials_and_keeps_observation_facts():
    from evaluation.repository_coding.behaviour.grade import check_repeat

    def observation(token, outcome="b"):
        node = dict(type="CodeRepairObservation", attrs=dict(trial=token*64, outcome_sha256=outcome*64))
        return dict(milliseconds=3, answer=dict(native_graph=dict(nodes=[node])))

    assert check_repeat(observation("a"), observation("c")) == 1
    with pytest.raises(RuntimeError, match="trial ID"):
        check_repeat(observation("a"), observation("a"))
    with pytest.raises(RuntimeError, match="answers differ"):
        check_repeat(observation("a"), observation("c", outcome="d"))


def test_no_automatic_credit_for_a_different_passing_patch_or_a_refusal():
    from evaluation.repository_coding.behaviour import grade, submit

    records = []
    for detail in [dict(all_passed=True, accepted=False), dict(all_passed=True, accepted=True),
                   dict(all_passed=False, accepted=False, regressed=2), dict(invalid=True, accepted=False), {}]:
        result = dict(status="proposed" if detail else "needs_clarification", trials=2, milliseconds=5,
                      rank=2, **detail)
        records.append(dict(group="one", results={
            f"{role}_{mode}": result for role, modes in submit.MODES.items() for mode in modes
        }))
    totals = grade.summarize(records)["one"]["baseline_public"]
    assert totals["count"] == 5 and totals["accepted"] == totals["passing_alternative"] == 1
    assert totals["losses"] == 2 and totals["invalid"] == totals["failing_proposals"] == 1
    assert totals["status"] == {"needs_clarification": 1, "proposed": 4}


def test_large_modules_keep_every_parameter_and_test_function_in_one_batch():
    from evaluation.repository_coding.behaviour import large

    code = """\
from pytest import mark

@mark.parametrize("number", [1, 2, 3])
def test_first(number):
    assert number > 0

class TestOther:
    def test_last(self):
        assert True
"""
    name = "test_batches.py"
    first, last = large.methods(name, code)
    assert first == "test_batches.py::test_first" and last == "test_batches.py::TestOther::test_last"
    assert large.methods(name, cases.reduce_module(name, code, {first})) == [first]
    assert large.methods(name, cases.reduce_module(name, code, {last})) == [last]
    with pytest.raises(ValueError):
        large.methods(name, code + "\ndef test_first(): pass\n")


def test_large_batches_receive_separate_pinned_support(monkeypatch):
    from evaluation.repository_coding.behaviour import large

    monkeypatch.setattr(large, "installed", lambda: "VERSION = 'sample'")
    monkeypatch.setattr(large, "read_commit", lambda *a: (None, {"tests/helpers.py": "value = 1"}, {}))
    name = "test_demo.py"
    code = "from . import helpers\n\ndef test_one(): assert helpers.value == 1\n"
    case = cases.Case("suggest", {"pydash/core.py": "value = 2"}, {name: code}, ".")
    row = dict(project="pydash", test="tests/" + name, id="0"*40)
    result = large.supported(None, row, case)
    assert result.files == case.files and result.tests[name].startswith("import helpers\n")
    assert result.support == {"helpers.py": "value = 1", "typing_extensions.py": "VERSION = 'sample'"}
    assert "support_sha256" in result.identity({name + "::test_one": False})
    other = large.supported(None, dict(row, project="networkx", profile="cross-batches"), case)
    assert other.tests == case.tests and other.support == {"typing_extensions.py": "VERSION = 'sample'"}
    with pytest.raises(ValueError):
        large.supported(None, {**row, "test": "tests/other/" + name}, case)


def test_only_a_held_out_pytest_date_label_can_change():
    from evaluation.repository_coding.behaviour import grade

    old = "test_objects.py::test_to_string[case7-2026-12-28]"
    new = old.replace("28]", "29]")
    controls = {f"test_objects.py::test_{letter}": letter != "c" for letter in "abcd"}
    baseline = {**controls, old: True}
    target = dict.fromkeys(baseline, True)
    row = dict(project="pydash", test="tests/test_objects.py", public=cases.split(baseline),
               parent_sha256=cases.digest(baseline), reference_sha256=cases.digest(target))
    today = {**controls, new: True}
    green = dict.fromkeys(today, True)
    assert grade.validate_ids(row, baseline, target) == {}
    with pytest.raises(RuntimeError):
        grade.validate_ids(row, today, green)
    assert grade.validate_ids(row, today, green, dated=True) == {
        "dated_id": {"selection": old, "replay": new}
    }
    assert new in today and new in green
    for facts, before, after in [
        ({**row, "project": "another"}, today, green),
        ({**row, "reference_sha256": cases.digest(green)}, today, green),
        (row, {**today, new: False}, green),
        (row, today, {**green, new: False}),
        (row, {**today, old: True}, {**green, old: True}),
        (row, {**today, "extra": True}, {**green, "extra": True}),
    ]:
        with pytest.raises(RuntimeError):
            grade.validate_ids(facts, before, after, dated=True)


def test_reordered_confirmation_is_bound_to_the_submitted_file_and_suite():
    from evaluation.repository_coding.behaviour.submit import confirmed_order

    sample = dict(type="CodeFailureOrder", id=2,
                  attrs=dict(status="repeated", parent_sha256="p", suite_sha256="s", order_sha256="d"*64))
    confirmed = dict(type="CodeRepairObservation", id=3,
                     attrs=dict(phase="confirmation", status="improved", suite_sha256="s", sha256="c"))
    edge = dict(type="repeats_order", src=3, tgt=2)
    answer = dict(trials=3, corpus_sha256="p", revisions=[{"after": "c"}],
                  native_graph=dict(nodes=[sample, confirmed], edges=[edge]))
    confirmed_order(answer, "s")
    for bad in [dict(answer, corpus_sha256="wrong"), dict(answer, trials=2), dict(answer, revisions=[{"after": "x"}])]:
        with pytest.raises(RuntimeError):
            confirmed_order(bad, "s")
    edge["src"] = 1
    with pytest.raises(RuntimeError):
        confirmed_order(answer, "s")


def test_report_order_sensitivity_even_when_no_candidate_was_measured():
    from evaluation.repository_coding.behaviour import grade, submit

    rows = []
    for status, lines in [("changed", 0), ("repeated", 9), ("repeated", 0)]:
        result = dict(status="needs_clarification", trials=1, milliseconds=9, rank=2)
        rows.append(dict(group="one", results=dict(order_public=result,
                                                  order_failures_first=dict(result, repeat=status, additional_lines=lines))))
    totals = grade.summarize(rows, {"order": submit.STUDIES["order"]})["one"]
    assert totals["order_failures_first"]["coverage_gains"] == 1
    assert totals["order_failures_first"]["additional_lines"] == 9
    assert totals["order_failures_first"]["repeat"] == {"changed": 1, "repeated": 2}
    assert "repeat" not in totals["order_public"]
    assert "relocated_messages" not in totals["order_failures_first"]
    rows[1]["results"]["order_failures_first"]["relocated_messages"] = 2
    totals = grade.summarize(rows, {"order": submit.STUDIES["order"]})["one"]
    assert totals["order_failures_first"]["relocated_messages"] == 2


def test_collection_limit_applies_per_project_and_size_even_inside_a_worker_batch(monkeypatch):
    from evaluation.repository_coding.behaviour import large

    rows = [dict(group=group, project=p, id=f"{group}-{p}-{i}") for group in cases.GROUPS
            for p in ("a", "b") for i in range(6)]
    monkeypatch.setattr(large, "installed", lambda: "")
    monkeypatch.setattr(cases, "ordered", lambda root, tips: (rows, {}))
    monkeypatch.setattr(large, "qualify", lambda pair: pair[1] if not pair[1]["id"].endswith("-1") else "setup")
    serial = large.prepare(None, 1, collections=True)
    assert large.prepare(None, 3, collections=True) == serial
    assert large.prepare(None, 4, collections=True) == serial
    assert select.summary(serial) == {
        group: {"selected": 6, "project_limit": 4, "setup": 2} for group in cases.GROUPS
    }
    with pytest.raises(RuntimeError):
        large.prepare(None, 2, general=True, collections=True)


@pytest.mark.parametrize("mode", ["records", "assertions"])
def test_example_sources_must_match_the_selected_tests_byte_for_byte(mode):
    from evaluation.repository_coding.behaviour import submit

    row = dict(id="a"*40, ticket_sha256="b"*64, corpus_sha256="c"*64, public_sha256="d"*64)
    attrs = dict(suite_sha256="e"*64, budget="128")
    attrs[mode + "_sha256"] = row["public_sha256"]
    graph = {"nodes": [dict(type="CodeRepairGoal", attrs=attrs)]}
    answer = dict(status="needs_clarification", trials=0, engine="ocelot:code/1",
                  native_graph=graph, corpus_sha256=row["corpus_sha256"])
    record = dict(**row, answer=answer, role=mode, mode=mode, milliseconds=1,
                  suite_sha256=attrs["suite_sha256"])
    submit.check(record, row, mode, mode)
    with pytest.raises(RuntimeError):
        submit.check(dict(record, mode="public"), row, "public", mode)
    attrs[mode + "_sha256"] = "f"*64
    with pytest.raises(RuntimeError):
        submit.check(record, row, mode, mode)
    del attrs[mode + "_sha256"]
    with pytest.raises(RuntimeError):
        submit.check(record, row, mode, mode)


def test_paired_trial_rejects_any_change_to_the_executed_suite():
    from contextlib import contextmanager
    from types import SimpleNamespace
    from evaluation.repository_coding.behaviour import grade, submit

    class MockCase:
        @contextmanager
        def observer(self, tests, *, records=False):
            assert tests == {"a": "code"}
            yield SimpleNamespace(suite_sha256="other" if records and self.drift else "same")

    case = MockCase()
    channels = {"records": submit.STUDIES["records"]}
    case.drift = False
    assert grade.suites(case, {"a": "code"}, channels=channels) == {
        "ticket": None, "public": "same", "records": "same"
    }
    case.drift = True
    with pytest.raises(RuntimeError):
        grade.suites(case, {"a": "code"}, channels=channels)
