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


@pytest.mark.parametrize("suffix,wrapper", [(".js", "export "), (".ts", "export default "), (".tsx", "export ")])
def test_same_outer_declaration_can_teach_a_moved_target(tmp_path, suffix, wrapper):
    def definition(name, call, value):
        expr = f"{call}({value})"
        if suffix == ".tsx":
            expr = "<p>{" + expr + "}</p>"
        arg = "v" if suffix == ".js" else "v: Item"
        return f"function {name}({arg}) {{ return {expr}; }}\n"

    path = "source" + suffix
    first = definition("one", "read", "v")
    second = definition("two", "lookup", "v.id")
    before = wrapper + first + "export " + second
    after = "// moved\nexport " + second.replace("lookup", "find") + wrapper + first.replace("read", "peek")
    snapshots(tmp_path, path, before, after)
    state = tmp_path / "state"
    lesson = None
    for owner, old, new in [("one", "read", "peek"), ("two", "lookup", "find")]:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as agent:
            result = agent.learn_committed_edit(tmp_path, "HEAD", path, owner, f"under {owner} swap {old} for {new}",
                                                infer_unit=True, lesson_id=lesson)
            assert result["example"]["status"] == "selected"
            parent = result["example"]["declaration"]["original"]
            assert not parent["direct"] and parent["container"][0] == "export_statement"
            lesson, = result["lesson_ids"]
            agent.save(state)
    with closing(WorldAdapter.load(state)) as agent:
        other = "export " + definition("other", "load", "v.note")
        target = wrapper + definition("card", "load", "v.title")
        for left, right in [(other, ""), ("", other)]:
            result = agent.preview_working_edits("next" + suffix, left + target + right,
                                                 instruction="under card swap load for draw")
            assert result["changed"] == [2 if left else 1]
            wanted = left + target.replace("load", "draw") + right
            assert result["after"] == sha256(wanted.encode()).hexdigest()
        assert (tmp_path / path).read_text() == after


@pytest.mark.parametrize("left,right,refusal", [
    ("export {}", "{}", "different_scope"),
    ("{}", "export {}", "different_scope"),
    ("export {}", "export default {}", "different_scope"),
    ("export {}", "export /* another context */ {}", "different_scope"),
    ("namespace A {{ export {} }}", "namespace A {{ export {} }}", "different_scope"),
    ("export {}", "export {} function use() {{ function read() {{}} }}", "ambiguous_declaration"),
])
def test_require_one_declaration_under_an_unchanged_wrapper(tmp_path, left, right, refusal):
    source = "function read(v: Item) { return load(v); }\n"
    path = "api.ts"
    snapshots(tmp_path, path, left.format(source), right.format(source.replace("load", "lookup")))
    with closing(WorldAdapter(seeds=())) as agent:
        result = agent.learn_committed_edit(tmp_path, "HEAD", path, "read", "swap load for lookup", infer_unit=True)
        assert result["pattern"] == refusal and not result["patch"] and not result["lesson_ids"]
