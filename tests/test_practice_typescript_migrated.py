"""Typed code is read as syntax, including inside a TSX expression."""
from contextlib import closing
from hashlib import sha256

import pytest

from domains.code_practice import LANGUAGE, units
from domains.repository_snapshot import read_change, read_commit
from substrate.world_adapter import WorldAdapter
from tests.test_practice_history_migrated import snapshots


@pytest.mark.parametrize("suffix", [".ts", ".mts", ".cts", ".tsx"])
def test_typed_declarations_and_markup_are_read_only_for_practice(tmp_path, suffix):
    path = "cards" + suffix

    def code(name, action, args):
        expr = f"{action}({args})"
        body = "<output>{" + expr + "}</output>" if suffix == ".tsx" else expr
        return f"function {name}(v: Item): View {{ return {body}; }}\n"

    first = code("one", "draw", "v")
    next_one = code("two", "label", "v, v.kind")
    before = first + next_one
    after = first.replace("draw", "render") + next_one.replace("label", "format")
    snapshots(tmp_path, path, before, after)
    assert read_change(tmp_path, "HEAD", path)[2:] == (before, after)
    with pytest.raises(ValueError, match="eligible"):
        read_commit(tmp_path, files=[path])
    state = tmp_path / "state"
    lesson = None
    for owner, a, b in [("one", "draw", "render"), ("two", "label", "format")]:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as agent:
            answer = agent.learn_committed_edit(tmp_path, "HEAD", path, owner, f"under {owner} swap {a} for {b}",
                                                infer_unit=True, lesson_id=lesson)
            assert answer["unit"] == "call_expression"
            lesson, = answer["lesson_ids"]
            agent.save(state)
    with closing(WorldAdapter.load(state)) as agent:
        target = code("card", "mark", "v.title") + code("extra", "mark", "v.note")
        result = agent.preview_working_edits("next" + suffix, target, instruction="under card swap mark for highlight")
        assert result["changed"] == [1]
        assert result["after"] == sha256(target.replace("mark", "highlight", 1).encode()).hexdigest()
        assert (tmp_path / path).read_text() == after


def test_typed_syntax_is_preserved_and_the_two_grammars_are_distinct():
    typed = "function copy<T>(x: T): T { return <T>x; }\n"
    assert units(typed, LANGUAGE[".ts"], "type_assertion")
    with pytest.raises(ValueError, match="cannot parse"):
        units(typed, LANGUAGE[".tsx"], "identifier")
    markup = "const a = <em>{load(x as Item)}</em>;\n"
    with pytest.raises(ValueError, match="cannot parse"):
        units(markup, LANGUAGE[".ts"], "call_expression")
    calls = units(markup, LANGUAGE[".tsx"], "call_expression")
    assert len(calls) == 1 and calls[0].render(calls[0].fields) == markup
