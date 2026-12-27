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
