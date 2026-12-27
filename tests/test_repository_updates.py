"""Offline integrity and selection controls for the second sibling survey."""
import json
from pathlib import Path
import re

import pytest

from domains.repository_checks import sha
from evaluation.repository_coding.transfer import seal, updates, update_review as review


REPORTS = Path(__file__).resolve().parents[1] / "evaluation/reports/ocelot_transfer_20261227"
SDK = "python/ozma_sdk/api.py"
RUST = "rust/src/parser.rs"
STUDIO = "graph/studio/program.mjs"
CHECK = "conformance/suites/python/test_example.py"


def test_every_parent_is_accounted_for_in_order_and_ranked_only_when_present():
    raw = (REPORTS / "update-answers.json").read_bytes()
    answers = json.loads(raw)
    grades = json.loads((REPORTS / "update-review.json").read_bytes())
    assert grades["answers_sha256"] == sha(raw)
    assert answers["seconds"] == seal.SECONDS
    assert answers["totals"] == {"needs_clarification": 51}
    assert answers["engine_sha256"] == "d0009bb04e8ffe48ef2d003f7c6c7711900fae1faf82d8807885ec060655538d"
    assert len(answers["cases"]) == len(grades["cases"]) == 51
    assert len({row["id"] for row in answers["cases"]}) == 51
    for answer, row in zip(answers["cases"], grades["cases"], strict=True):
        assert all(answer[k] == row[k] for k in ("id", "project", "status"))
        assert re.fullmatch("[0-9a-f]{40}", row["id"])
        for field in ("answer_sha256", "corpus_sha256", "ticket_sha256"):
            assert re.fullmatch("[0-9a-f]{64}", answer[field])
        assert "proposed" not in row
        assert row["production"] <= row["visible"] <= min(row["changed"], answer["files"])
        for field, count in (("rank", "visible"), ("production_rank", "production")):
            if row[field] is not None:
                assert row[count] and 1 <= row[field] <= 10
        if row["production_rank"]:
            assert row["rank"] <= row["production_rank"]
    for project, (start, tip, count) in updates.RANGES.items():
        assert start == seal.SIBLINGS[project][1]
        series = [r for r in answers["cases"] if r["project"] == project]
        assert len(series) == count
        assert [r["parent"] for r in series] + [tip] == [start] + [r["id"] for r in series]
        cases = [r for r in grades["cases"] if r["project"] == project]
        assert review.totals(cases) == grades["totals"][project]
        eligible = [r["id"] for r in cases if r["eligible"]]
        assert len(eligible) == {"ozma-sdk": 10, "ozmastudio": 9}[project]
        selection = grades["selected"][project]
        assert eligible[-1] == selection["id"]
        assert selection["parent"] == next(r["parent"] for r in series if r["id"] == eligible[-1])
        assert 1 <= selection["lines"] <= 64 and selection["tests"]
        assert all(review.production(project, p) for p in selection["source"])
    assert [sum(row[k] for row in grades["totals"].values()) for k in
            ("visible", "first", "found", "production", "production_first", "production_found")] == [
                37, 16, 26, 26, 12, 18]


def test_selection_uses_combined_production_churn_and_keeps_outside_files_separate():
    changes = {SDK: 4, RUST: 60, "notes.md": 300, CHECK: 200}
    assert review.candidate("ozma-sdk", changes, {SDK, RUST}, {SDK, RUST}) == {
        "source": [SDK, RUST], "tests": [CHECK], "lines": 64, "other": ["notes.md"]}
    paths = {STUDIO: 1, "graph/tests/test.mjs": 5}
    assert review.candidate("ozmastudio", paths, {STUDIO}, {STUDIO})["source"] == [STUDIO]


@pytest.mark.parametrize("changes", [
    {SDK: 1}, {SDK: 0, CHECK: 2}, {SDK: None, CHECK: 1}, {SDK: 5, RUST: 60, CHECK: 1},
    {STUDIO: 1, CHECK: 4}, {SDK: 1, RUST: 2, RUST + ".rs": 3, CHECK: 1},
    {"python/ozma_sdk_extra/main.py": 1, CHECK: 1}, {"rust/src/notes.md": 1, CHECK: 1},
])
def test_outside_or_unmeasurable_changes_are_ineligible(changes):
    assert review.candidate("ozma-sdk", changes, set(changes), set(changes)) is None


def test_a_production_file_must_be_present_and_modified():
    changes = {SDK: 1, RUST: 1, CHECK: 1}
    assert review.candidate("ozma-sdk", changes, {SDK}, set(changes)) is None
    assert review.candidate("ozma-sdk", changes, set(changes), {RUST}) is None


def test_renamed_preview_behaviour_in_node(capsys):
    import shutil
    import subprocess

    from domains import repository_coding as coding
    from scripts import ocelot_code

    if not coding._ENGINE.is_file() or not shutil.which("node"):
        pytest.skip("requires Node and the native editor")
    source = Path(__file__).resolve().parents[1] / "runners/coding/tests/fixtures/palette.mjs"
    files = {"palette.mjs": source.read_text(encoding="utf-8"), "noise.js": "// board.onpointermove"}
    plan = ("End stroke.tone outside swatches on entry to updateList\n"
            "Restore preview fields for stroke.tone on board cancellation using stroke.inputs unless edited")
    answer = coding.discover("Cancel colour previews and abandon obsolete selections.", files, instructions=plan)
    assert answer["status"] == "proposed", answer["reason"]
    revision, = answer["revisions"]
    assert revision["path"] == "palette.mjs"
    ocelot_code.explain(answer["native_graph"])
    display = capsys.readouterr().err
    assert "Check stroke.tone by identity in swatches" in display
    assert 'Restore ["hue","gain"] from stroke.inputs' in display
    before = """
import assert from 'node:assert/strict';
const controls = {palette: {}, 'tone-hue': {value: ''}, 'tone-gain': {value: '0.50'}};
const document = {getElementById(key) {return controls[key]}};
function show() {}
let draws = 0;
function refresh() {draws++}
"""
    checks = """
const tone = {id: 'lake', hue: 4, gain: 0.5};
swatches = [tone];
const move = (hue, gain) => board.onpointermove({color: {hue, gain}});
const start = () => board.onpointerdown({choice: tone});
const fields = () => [controls['tone-hue'].value, controls['tone-gain'].value];
board.onpointercancel();
start();
board.onpointercancel();
assert.equal(draws, 0);
start();
move(6.75, 0.25);
updateList();
move(7.75, 0.75);
assert.deepEqual(fields(), ['7.75', '0.75']);
controls['tone-gain'].value = '1.5';
board.onpointercancel();
assert.deepEqual(fields(), ['', '1.5']);
assert.deepEqual(tone, {id: 'lake', hue: 4, gain: 0.5});
assert.equal(draws, 3);
start();
move(10, 0);
board.onpointerup();
board.onpointercancel();
assert.deepEqual(fields(), ['10.00', '0.00']);
assert.equal(tone.hue, 10);
start();
move(12, 0.25);
swatches = [{...tone}];
updateList();
move(99, 0.65);
board.onpointercancel();
assert.deepEqual(fields(), ['12.00', '0.25']);
assert.equal(tone.hue, 12);
assert.equal(draws, 5);
"""
    subprocess.run(["node", "--input-type=module", "-"], timeout=10, check=True,
                   input=before + revision["updated"] + checks, text=True)


def test_same_supervised_inputs_led_to_two_checked_single_file_proposals():
    from evaluation.repository_coding.transfer import supervision, update_checks

    original = (REPORTS / "update-first.json").read_bytes()
    after = (REPORTS / "update-after.json").read_bytes()
    review_data = supervision.REVIEW.read_bytes()
    first, revised, manifest = map(json.loads, (original, after, review_data))
    verified = json.loads((REPORTS / "update-checks.json").read_bytes())
    assert verified["answers_sha256"] == sha(after)
    assert verified["first_sha256"] == sha(original)
    assert first["review_sha256"] == revised["review_sha256"] == sha(review_data)
    assert first["engine_sha256"] == json.loads((REPORTS / "update-answers.json").read_bytes())["engine_sha256"]
    assert first["results"].keys() == revised["results"].keys() == verified["results"].keys() == updates.RANGES.keys()
    for project, spec in manifest["selected"].items():
        a, b = first["results"][project], revised["results"][project]
        result = verified["results"][project]
        assert update_checks.inputs(a) == update_checks.inputs(b)
        assert (b["parent"], b["revision"]) == (spec["parent"], spec["id"])
        assert b["request_bytes"] <= 1024
        assert a["status"] == "needs_clarification" and a["reason"] and a["patch_sha256"] is None
        assert b["status"] == "proposed" and b["reason"] is None and re.fullmatch("[0-9a-f]{64}", b["patch_sha256"])
        assert result["exact"] and spec["source"] == [result["path"]]
        assert re.fullmatch("[0-9a-f]{64}", result["production_sha256"])
    sdk = revised["results"]["ozma-sdk"]
    assert sdk["request_sha256"] == sdk["ticket_sha256"] and sdk["request_bytes"] == 65
    assert sdk["checked"] == supervision.PUBLIC and sdk["budget"] == supervision.LIMIT
    assert first["results"]["ozma-sdk"]["trials"] == 31 and sdk["trials"] == 4
    checks = verified["results"]["ozma-sdk"]["checks"]
    assert checks["all_passed"] and checks["fixed"] == 1 and checks["preserved"] == 21
    assert checks["unseen"] == checks["methods"] - len(sdk["checked"]) == 19
    assert not checks["regressed"] and not checks["unresolved"]
    studio = revised["results"]["ozmastudio"]
    assert studio["plan_sha256"] == sha(supervision.PLAN.read_bytes())
    assert studio["instructions_bytes"] == len(supervision.instructions().encode()) == 318
    checks = verified["results"]["ozmastudio"]["checks"]
    assert checks["controls_sha256"] == sha(update_checks.CONTROL.read_bytes())
    assert checks["second"] == "already_satisfied" and checks["parent_cancellation_failed"]
    assert all(checks["webgl"].values()) and len(checks["webgl"]) == 5
    assert (checks["unit_pass"], checks["unit_fail"], checks["unit_skipped"]) == (145, 0, 1)
    assert checks["parent"] == dict(edited=True, detached=False, restored=False)
    assert checks["proposal"] == dict.fromkeys(checks["parent"], True)
    assert checks["withdrawn"] == {
        "always_restore": dict(checks["proposal"], edited=False),
        "recapture_on_move": dict(checks["proposal"], restored=False),
        "keep_detached": dict(checks["proposal"], detached=False),
    }


def test_whole_module_costs_and_saved_verification_match_the_prior_sdk_change():
    data = json.loads((REPORTS / "modules.json").read_bytes())
    earlier = json.loads((REPORTS / "update-after.json").read_bytes())["results"]["ozma-sdk"]
    checked = json.loads((REPORTS / "update-checks.json").read_bytes())["results"]["ozma-sdk"]
    assert data["schema"] == "ocelot.transfer.modules.v1"
    for key in ("corpus_sha256", "ticket_sha256", "budget", "files", "parent", "revision"):
        assert data[key] == earlier[key]
    assert data["cost"]["named_sha256"] == checked["checks"]["suite_sha256"]
    assert data["cost"]["named_sha256"] != data["cost"]["modules_sha256"]
    assert len(data["supplied"]) == 3 and data["methods"] == checked["checks"]["methods"] == 22
    samples = data["cost"]["samples"]
    assert all(len(group) == 3 for group in samples.values())
    assert all(row["status"] == "SIGXCPU" for row in samples["named_trace"])
    assert all(row["traced"] == 22 for row in samples["modules_trace"])
    for label in ("named", "modules", "modules_trace"):
        assert all(row["status"] == "complete" for row in samples[label])
    result = data["result"]
    assert result["patch_sha256"] == earlier["patch_sha256"]
    assert result["production_matches"] and result["production_sha256"] == checked["production_sha256"]
    assert result["trials"] == 3 and result["public_checks"] == "improved_twice"
    assert [int(row["passed"]) for row in result["runs"]] == [21, 22, 21, 22]
    assert all(int(row["passed"]) + int(row["failed"]) == 22 for row in result["runs"])
    review = result["verification"]
    assert review["fixed"] == earlier["checked"][:1] and review["preserved"] == 21
    assert review["unseen"] == 0 and not review["regressed"]


def test_ozagia_pytest_file_reproduces_the_saved_cycle_repair_without_labels():
    prior = json.loads((REPORTS / "portfolio-after.json").read_bytes())
    current = json.loads((REPORTS / "pytest-portfolio.json").read_bytes())
    assert current["schema"] == "ocelot.transfer.pytest_portfolio.v1"
    assert current["ticket_only"] == "needs_clarification"
    for k in ("ticket", "files", "parent", "corpus_sha256"):
        assert prior[k] == current[k]
    assert current["test_sha256"] == prior["tests_sha256"]
    assert current["revision"] == prior["reference"]
    assert current["patch_sha256"] == prior["answered"]["verification"]["patch_sha256"]
    assert current["production_sha256"] == prior["expected_sha256"] and current["matches"]
    assert current["public_checks"] == "improved_twice" and current["trials"] == 3
    assert [int(s["passed"]) for s in current["runs"]] == [14, 15, 13, 15]
    for group, count in (("verification", 15), ("extra", 2)):
        r = current[group]
        assert r["methods"] == count and r["preserved"] == count - 1
        assert not r["regressed"] and len(r["fixed"]) == 1


def test_first_pointer_keeps_the_palette_until_rollback_or_commit(capsys):
    import shutil
    import subprocess

    from domains import repository_coding as coding
    from scripts import ocelot_code

    if not coding._ENGINE.is_file() or not shutil.which("node"):
        pytest.skip("requires Node and the native editor")
    source = Path(__file__).resolve().parents[1] / "runners/coding/tests/fixtures/palette.mjs"
    original = source.read_text().replace("stroke={};", "board.setPointerCapture(event.pointerId);stroke={};")
    request = ("Bind stroke on board to the first pointer as finger and cancel on lost capture.\n"
               "Restore preview fields for stroke.tone on board cancellation using stroke.inputs unless edited.")
    answer = coding.discover(request, {"board.mjs": original, "other.js": "// board.onpointermove"})
    assert answer["status"] == "proposed", answer["reason"]
    revision, = answer["revisions"]
    assert revision["path"] == "board.mjs"
    ocelot_code.explain(answer["native_graph"])
    assert "Keep event.pointerId from board in stroke.finger" in capsys.readouterr().err
    prelude = """
import assert from 'node:assert/strict';
const captures = [];
const controls = {palette: {setPointerCapture(id) {captures.push(id)}},
                  'tone-hue': {value: ''}, 'tone-gain': {value: '0.00'}};
const document = {getElementById(key) {return controls[key]}};
function refresh() {}
"""
    checks = """
const tone = {hue: 2, gain: 0};
const down = pointerId => board.onpointerdown({pointerId, choice: tone});
const move = (pointerId, hue) => board.onpointermove({pointerId, color: {hue, gain: 1}});
for (const id of [0, 91, 0]) {
    const other = id + 1;
    down(id);
    move(id, 3);
    down(other);
    move(other, 5);
    for (const name of ['onpointerup','onpointercancel','onlostpointercapture']) board[name]({pointerId: other});
    assert.equal(tone.hue, 3);
    move(id, 4);
    assert.equal(tone.hue, 4);
    controls['tone-gain'].value = '8';
    board.onlostpointercapture({pointerId:id});
    assert.equal(tone.hue, 2);
    assert.equal(controls['tone-gain'].value, '8');
}
assert.deepEqual(captures, [0, 91, 0]);
down(7);
move(7, 6);
board.onpointerup({pointerId:7});
board.onlostpointercapture({pointerId:7});
assert.equal(tone.hue, 6);
assert.equal(stroke, undefined);
"""
    subprocess.run(["node", "--input-type=module"], check=True, timeout=10, text=True,
                   input=prelude + revision["updated"] + checks)


def test_next_41_subjects_and_the_two_guided_inputs_stay_frozen():
    from evaluation.repository_coding.transfer import guidance

    place = REPORTS / "latest"
    raw = (place / "answers.json").read_bytes()
    answers = json.loads(raw)
    grades = json.loads((place / "review.json").read_bytes())
    selected = guidance.selection()
    first = json.loads((place / "first.json").read_bytes())
    after = json.loads((place / "proposals.json").read_bytes())
    assert grades["answers_sha256"] == sha(raw)
    assert first["review_sha256"] == after["review_sha256"] == guidance.REVIEW_SHA
    assert answers["engine_sha256"] == first["engine_sha256"] != after["engine_sha256"]
    assert answers["totals"] == {"needs_clarification": 41}
    assert answers["seconds"] == seal.SECONDS
    assert len(answers["cases"]) == len(grades["cases"]) == 41
    assert sum(r["eligible"] for r in grades["cases"]) == 11
    for meta, measured in zip(answers["cases"], grades["cases"], strict=True):
        assert all(meta[k] == measured[k] for k in ("project", "id", "status"))
        assert re.fullmatch(r"[0-9a-f]{64}", meta["answer_sha256"])
        assert "proposed" not in measured
        assert bool(measured["production"]) == bool(measured["production_rank"])
    for project, (start, tip, count) in updates.THIRD.items():
        assert start == updates.RANGES[project][1]
        series = [r for r in answers["cases"] if r["project"] == project]
        assert len(series) == count
        assert [r["parent"] for r in series] + [tip] == [start] + [r["id"] for r in series]
        cases = [r for r in grades["cases"] if r["project"] == project]
        assert review.totals(cases) == grades["totals"][project]
        chosen = [r for r in cases if r["eligible"]][-1]
        assert selected[project]["id"] == chosen["id"]
        row, = [r for r in series if r["id"] == chosen["id"]]
        before = first["results"][project]
        now = after["results"][project]
        assert before["status"] == "needs_clarification" and not before["patch_sha256"]
        assert now["status"] == "proposed" and now["patch_sha256"]
        assert all(row[k] == before[k] == now[k] for k in ("ticket_sha256", "parent", "corpus_sha256", "files"))
        plan = Path(guidance.__file__).with_name(guidance.PLANS[project]).read_bytes()
        assert len(plan) == before["instruction_bytes"] == now["instruction_bytes"] <= 1024
        assert sha(plan) == before["instruction_sha256"] == now["instruction_sha256"]


def test_guided_checks_bind_the_two_frozen_patches_and_controls():
    from evaluation.repository_coding.transfer import guidance, guidance_checks as checks

    sealed = (guidance.REPORTS / "proposals.json").read_bytes()
    results = json.loads((guidance.REPORTS / "checks.json").read_bytes())
    assert results["answers_sha256"] == sha(sealed)
    assert results["engine_sha256"] == json.loads(sealed)["engine_sha256"]
    for name, source in json.loads(sealed)["results"].items():
        trial = results["results"][name]
        assert trial["patch_sha256"] == source["patch_sha256"]
        assert trial["repeat"] == "already_satisfied"
        assert re.fullmatch("[0-9a-f]{64}", trial["production_sha256"])

    sdk = results["results"]["ozma-sdk"]
    assert [n["type"] for n in sdk["evidence"]] == [
        "CodeMeteredRead", "CodeInspectionCost", "CodeReadBudget", "CodeBoundedVariant"] * 2
    assert sdk["extra_sha256"] == sha(checks.CASES.read_bytes())
    for label, fixed, stayed, failed in (("verification", 6, 8, 0), ("earlier", 0, 25, 1), ("additional", 7, 9, 0)):
        summary = sdk[label]["checks"]
        assert (summary["fixed"], summary["preserved"], summary["unresolved"]) == (fixed, stayed, failed)
        assert sdk[label]["total"] == fixed + stayed + failed
        assert summary["regressed"] == 0
    diagnostic = sdk["file_limit"]
    assert sdk["earlier"]["failed"] == [diagnostic["test"]] == [checks.LARGE]
    assert diagnostic["control_sha256"] == sha(checks.CONTROL.encode())
    assert diagnostic["exit_codes"] == {f"{name}_{limit}_mib": code for name in ("parent", "proposal")
                                        for limit, code in ((8, 1), (32, 0))}

    studio = results["results"]["ozmastudio"]
    assert studio["extra_sha256"] == sha(checks.POINTER.read_bytes())
    assert [n["guarded"] for n in studio["evidence"]] == ["0", "3"]
    assert (studio["unit_pass"], studio["unit_fail"], studio["unit_skipped"]) == (145, 0, 1)
    assert studio["parent_failed_line"] == 45
    assert len(studio["webgl"]) == 5 and all(studio["webgl"].values())
    assert len(studio["proposal"]) == 6 and all(studio["proposal"].values())
    assert studio["parent"] == dict(studio["proposal"], unchanged=False, noErrors=False)
    partial = studio["omitted_start"]
    assert partial["webgl"] == studio["webgl"]
    assert partial["additional"] == dict(studio["proposal"], noErrors=False)


def test_later_reference_review_is_separate_from_the_first_checks():
    from evaluation.repository_coding.transfer import guidance, guidance_review

    saved = (guidance.REPORTS / "checks.json").read_bytes()
    compared = (guidance.REPORTS / "reference.json").read_bytes()
    assert sha(compared) == "efc2f111f4138e220057b77ab4b97a37fa68eb00256cec03f670cf6729e78176"
    review = json.loads(compared)
    trial = json.loads(saved)
    assert review["checks_sha256"] == sha(saved)
    assert review["answers_sha256"] == trial["answers_sha256"]
    for project, result in review["results"].items():
        assert result["proposal_sha256"] == trial["results"][project]["production_sha256"]
        assert not result["identical"] and result["reference_sha256"] != result["proposal_sha256"]
    extra = review["results"]["ozma-sdk"]["diagnostics"]
    assert extra["source_sha256"] == sha(guidance_review.PRIORITY.read_bytes())
    assert [name for name, ok in extra["proposal"].items() if ok] == ["test_bad_limit_before_duplicate"]
    assert len(extra["reference"]) == 5 and all(extra["reference"].values())
    studio = review["results"]["ozmastudio"]
    assert studio["extra"] == trial["results"]["ozmastudio"]["proposal"]
    assert studio["webgl"] == trial["results"]["ozmastudio"]["webgl"]


def test_diagnostic_followup_keeps_the_first_observations():
    from evaluation.repository_coding.transfer import guidance, guidance_followup as after

    trial = json.loads((guidance.REPORTS / "followup.json").read_bytes())
    assert trial["reference_sha256"] == after.REVIEW
    first = json.loads((guidance.REPORTS / "first.json").read_bytes())["results"]["ozma-sdk"]
    assert all(v == first[k] for k, v in trial["inputs"].items())
    assert after.MESSAGE.read_bytes().replace(b',"local_error":"bounded append requires local blocks"', b"") == (
        after.ORIGINAL.read_bytes())
    for name, file in (("unchanged", after.ORIGINAL), ("with_message", after.MESSAGE)):
        row = trial["results"][name]
        assert row["instruction_sha256"] == sha(file.read_bytes())
        assert row["instruction_bytes"] == len(file.read_bytes())
        assert row["matches_first_checks"] and row["repeat"] == "already_satisfied" and not row["identical"]
        assert len(row["diagnostics"]) == 5
        failed = [k for k, ok in row["diagnostics"].items() if not ok]
        assert failed == (["test_remote_message"] if name == "unchanged" else [])
