"""Whole definitions in incompatible history. Proposals still require the complete source."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains import code_practice
from substrate.world_adapter import WorldAdapter
from tests.test_practice_history_migrated import snapshots


PATH = "module.py"
OLD_SYNTAX = "print 'old version'\n"
FIRST = "def one(x):\n    return left(x)\n"
SECOND = "def two(y):\n    return right(y)\n"


def function(owner, fn):
    if not owner:
        return fn
    return f"class {owner}:\n    label = 'é'\n" + "".join("    " + line for line in fn.splitlines(keepends=True))


def course(root, *, classes=True, both=True):
    a, b = ("Blue", "Green") if classes else ("", "")
    before = "# 版\n" + OLD_SYNTAX + function(a, FIRST) + function(b, SECOND)
    after = function(b, SECOND.replace("right", "other")) + function(a, FIRST.replace("left", "first"))
    if both:
        after += OLD_SYNTAX
    snapshots(root, PATH, before, after)
    state, lesson = root / "state", None
    for owner, name, old, new in ((a, "one", "left", "first"), (b, "two", "right", "other")):
        subject = f"{owner}.{name}" if owner else name
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as w:
            result = w.learn_committed_edit(root, "HEAD", PATH, subject, f"in {subject} change {old} into {new}",
                                           infer_unit=True, lesson_id=lesson)
            scopes = result["example"]["compiler_scope"]
            for key, source in (("original", before), ("revised", after)):
                data = scopes[key]
                assert data["name"] == (owner or name)
                assert data["kind"] == ("class_definition" if classes else "function_definition")
                start, end = data["extent"]
                region = source.encode()[start:end]
                assert sha256(region).hexdigest() == data["sha256"]
                assert region.startswith(("class " + owner if classes else "def " + name).encode())
                assert bool(data["error"]) == (key == "original" or both)
            if lesson:
                assert result["pattern"] == "supported"
            assert not result["patch"]
            lesson, = result["lesson_ids"]
            w.save(state)
    return state


@pytest.mark.parametrize("classes", [True, False])
@pytest.mark.parametrize("both", [True, False])
def test_learn_on_a_complete_historical_definition_and_require_complete_working_code(tmp_path, classes, both):
    state = course(tmp_path, classes=classes, both=both)
    code = function("Red" if classes else "", "def run(n):\n    return fetch(n)\n")
    question = "in " + ("Red.run" if classes else "run") + " change fetch into count"
    with closing(WorldAdapter.load(state)) as w:
        result = w.preview_working_edits(PATH, code, instruction=question)
        assert result["patch"] and result["after"] == sha256(code.replace("fetch", "count").encode()).hexdigest()
        with pytest.raises(ValueError, match="symbol tables"):
            w.preview_working_edits(PATH, code + OLD_SYNTAX, instruction=question)
        w.s.set_attr(w.s.nodes("BindingExample")[0], "compiler_scope", None)
        assert not w.preview_working_edits(PATH, code, instruction=question)["patch"]


@pytest.mark.parametrize("remove", ["reads_definition", "uses_ranges", "compares_ranges", "compiler_scope"])
def test_reuse_requires_the_original_range_comparison(tmp_path, remove):
    state = course(tmp_path)
    code = function("Red", "def run(n):\n    return fetch(n)\n")
    with closing(WorldAdapter.load(state)) as w:
        sample = w.s.nodes("BindingExample")[0]
        lesson, = w.s.nodes("BindingPractice")
        view, = w.s.neighbours(sample, "reads_definition")
        if remove == "compiler_scope":
            choice = w.s.node(view)["attrs"]["field_choice"]
            w.s.set_attr(view, "field_choice", {**choice, "compiler_scope": None})
        else:
            owner = {"reads_definition": sample, "uses_ranges": lesson, "compares_ranges": w.agent}[remove]
            assert w.s.remove_edge(owner, remove, view)
        answer = w.preview_working_edits(PATH, code, instruction="in Red.run change fetch into count")
        assert not answer["patch"]


@pytest.mark.parametrize("prefix", ["", OLD_SYNTAX])
@pytest.mark.parametrize("same_class", [True, False])
def test_an_error_inside_the_definition_always_blocks_the_example(tmp_path, prefix, same_class):
    child = function("Tools", FIRST) + "    def invalid(self):\n        print self\n"
    bad = child if same_class else FIRST + "    print x\n"
    before = prefix + bad
    snapshots(tmp_path, PATH, before, before.replace("left", "first"))
    with closing(WorldAdapter(seeds=())) as w:
        name = "Tools.one" if same_class else "one"
        if prefix:
            with pytest.raises(ValueError, match="historical definition"):
                w.learn_committed_edit(tmp_path, "HEAD", PATH, name, "change left into first", infer_unit=True)
        else:
            answer = w.learn_committed_edit(tmp_path, "HEAD", PATH, name, "change left into first", infer_unit=True)
            assert answer["pattern"] == "unreadable_declaration" and not answer["lesson_ids"]
        assert not w.s.nodes("BindingExample")


def test_an_unchanged_class_local_still_matters_during_limited_reading(tmp_path):
    old = OLD_SYNTAX + function("Tools", FIRST).replace("label", "first")
    snapshots(tmp_path, PATH, old, old.replace("left", "first"))
    with closing(WorldAdapter(seeds=())) as w:
        w.learn_committed_edit(tmp_path, "HEAD", PATH, "Tools.one", "change left into first", infer_unit=True)
        example, = w.s.nodes("BindingExample")
        assert "first" in w.s.node(example)["attrs"]["reserved"]


def test_read_the_same_name_and_grammar_from_both_unabridged_versions(tmp_path, monkeypatch):
    before = OLD_SYNTAX + function("Tools", FIRST)
    snapshots(tmp_path, PATH, before, before.replace("left", "first"))
    original = code_practice._field_readings

    def disturb(source, *args):
        data = original(source, *args)
        data["scope"]["sha256"] = "0" * 64
        return data

    monkeypatch.setattr(code_practice, "_field_readings", disturb)
    with closing(WorldAdapter(seeds=())) as w:
        with pytest.raises(ValueError, match="historical definition"):
            w.learn_committed_edit(tmp_path, "HEAD", PATH, "Tools.one", "change left into first", infer_unit=True)
        assert not w.s.nodes("BindingExample")


def test_no_scope_fallback_on_a_working_edit_or_a_whole_function_lesson(tmp_path):
    before = OLD_SYNTAX + FIRST
    after = before.replace("left", "first")
    snapshots(tmp_path, PATH, before, after)
    with closing(WorldAdapter(seeds=())) as w:
        with pytest.raises(ValueError, match="symbol tables"):
            w.preview_working_edits(PATH, after, parent=before, unit="call", instruction="change left into first")
        with pytest.raises(ValueError, match="symbol tables"):
            w.learn_committed_edit(tmp_path, "HEAD", PATH, "one", "change left into first")
        assert not w.s.nodes("BindingExample")


def test_cli_reports_the_limits_of_the_reading(tmp_path):
    before = OLD_SYNTAX + FIRST
    snapshots(tmp_path, PATH, before, before.replace("left", "first"))
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", tmp_path, "--file", PATH, "--json",
               "--learn-edits", "--unit", "auto", "--from-commit", "HEAD", "one", "--explain",
               "--describe-edit", "change left into first"]
    answer = subprocess.run(command, text=True, capture_output=True, timeout=60)
    assert answer.returncode == 2 and "complete definition" in answer.stderr
    reply = json.loads(answer.stdout)
    assert reply["example"]["compiler_scope"]["original"]["error"] == [1, 1]
    assert len(reply["lesson_ids"]) == 1 and not reply["patch"]
