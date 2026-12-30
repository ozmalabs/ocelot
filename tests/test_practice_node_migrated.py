"""Select an edit from observed Node checks, independently of site order."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from domains import node_checks
from evaluation.repository_coding.transfer.typed_history import AFTER, BEFORE
from tests.test_practice_history_migrated import snapshots


SOURCE = """type RecordView = { metadata: Map<string, string> };
export function match(entry: RecordView) {
  if (entry.metadata.get('section')?.split(';')[0] !== 'news') return false;
  return true;
}
export function strict(entry: RecordView) {
  if (entry.metadata.get('section')?.split(';')[0] !== 'news') return false;
  return true;
}
"""
SUITE = r"""import test from 'node:test';
import assert from 'node:assert/strict';
import { match, strict } from './pair.ts';
const value = { metadata: new Map([['section', 'NeWS \t;tag']]) };
test('match accepts padded names', () => assert.equal(match(value), true));
test('strict stays exact', () => assert.equal(strict(value), false));
test('missing names never match', () => assert.equal(match({metadata: new Map()}), false));
"""
requires_node = pytest.mark.skipif(not shutil.which("node", path="/usr/bin:/usr/local/bin") or not shutil.which("bwrap"),
                                   reason="needs Node and Bubblewrap")


@requires_node
def test_cli_tests_the_two_competing_edits_in_both_directions(tmp_path):
    work = tmp_path / "tree"
    work.mkdir()
    parent, _ = snapshots(work, "example.ts", BEFORE, AFTER)
    state, app, test = tmp_path / "state", work / "pair.ts", tmp_path / "constraints.mjs"
    app.write_text(SOURCE)

    def run(file, *args, code=0):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--root", work,
                   "--file", file, "--json", *args]
        result = subprocess.run(command, capture_output=True, text=True, timeout=60)
        assert result.returncode == code, result.stderr
        return json.loads(result.stdout)

    lesson = run("example.ts", "--learn-edits", "--within", "--unit", "auto", "--revision", parent, "--save-session", state)
    assert lesson["unit"] == "binary_expression/*"
    ask = ["--load-session", state, "--recall-edits", str(lesson["lesson_ids"][0]), "--within"]
    waiting = run(app.name, *ask, code=2)
    assert not waiting["patch"] and [s["line"] for s in waiting["questions"][0]["candidates"]] == [3, 7]
    for number, tests in [(3, SUITE), (7, SUITE.replace("match(value)", "strict(value)").replace(
            "strict(value), false", "match(value), false"))]:
        test.write_text(tests)
        answer = run(app.name, *ask, "--test-edits", test)
        assert answer["checks"]["count"] == 2 and answer["checks"]["status"] == "selected"
        assert answer["changed"] == [number]
        lines = SOURCE.splitlines(keepends=True)
        lines[number - 1] = lines[number - 1].replace("')[0]", r"', 1)[0]?.replace(/[ \t]+$/, '').toLowerCase()")
        assert answer["after"] == sha256("".join(lines).encode()).hexdigest()
        assert app.read_text() == SOURCE


@requires_node
def test_explicit_files_and_duplicate_names_keep_their_identity_in_an_isolated_run(tmp_path):
    sources = {"lib/number.mjs": "export const n = 1;\n", "label.mjs": "export const label = 'item';\n"}
    test = tmp_path / "cases.mjs"
    test.write_text("""import {test} from 'node:test';
import assert from 'node:assert/strict';
import {existsSync, writeFileSync} from 'node:fs';
import {n} from './lib/number.mjs';
import {label} from './label.mjs';
test('one name', () => assert.equal(label, 'item'));
test('one name', () => assert.equal(n, 2));
test('new snapshot', () => {
  assert.equal(existsSync('/tmp/seen'), false);
  writeFileSync('/tmp/seen', 'once');
  assert.throws(() => writeFileSync('label.mjs', 'changed'));
});
""")
    check = node_checks.observer(sources, [test])
    test.write_text("throw new Error('changed test');")
    first = check(sources)
    second = check({**sources, "lib/number.mjs": "export const n = 2;\n"})
    assert first["failed"] == ["cases.mjs::one name #2"]
    assert "cases.mjs::one name #1" in first["passed"] and len(first["passed"]) == 2
    assert not second["failed"] and len(second["passed"]) == 3
    assert first["suite_sha256"] == second["suite_sha256"]
    assert first["sources"]["label.mjs"] == second["sources"]["label.mjs"]
    assert first["sources"]["lib/number.mjs"] != second["sources"]["lib/number.mjs"]
    with pytest.raises(ValueError, match="original Node"):
        check({"other.mjs": ""})


@requires_node
@pytest.mark.parametrize("body", ["", "import './missing.mjs'", "test.skip('skip', () => {})", "test.todo('pending')",
                                  "test('one', async t => { await t.test('child', () => {}) })"])
def test_file_level_fallbacks_and_incomplete_runs_do_not_count_as_tests(tmp_path, body):
    test = tmp_path / "cases.mjs"
    test.write_text("import {test} from 'node:test'\n" + body)
    check = node_checks.observer({"app.mjs": ""}, [test])
    with pytest.raises(ValueError, match="Node"):
        check("app.mjs", "")


def test_ineligible_node_test_files_and_reports_are_rejected(tmp_path):
    file = tmp_path / "suite.mjs"
    file.write_text("unused")
    link = tmp_path / "link.mjs"
    link.symlink_to(file)
    for tests in ([file, file], [link], [tmp_path / "none.ts"], []):
        with pytest.raises(ValueError, match="Node"):
            node_checks.observer({"app.js": ""}, tests)
    with pytest.raises(ValueError, match="separate"):
        node_checks.observer({"suite.mjs": ""}, [file])
    report = b'<testsuites><testcase file="/src/a.ts" name="first"/></testsuites>'
    for raw, status, names in [(b"<bad", 1, ["a.ts"]), (report, 1, ["a.ts"]),
                               (report, 0, ["a.ts"]), (report, 0, ["a.ts", "b.ts"])]:
        with pytest.raises(ValueError, match="Node"):
            node_checks.results(raw, status, Path("/src"), names)
