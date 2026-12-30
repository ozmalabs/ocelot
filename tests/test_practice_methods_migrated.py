"""A change addressed by the owner and its direct member, using the existing graph."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from substrate.world_adapter import WorldAdapter
from tests.test_practice_history_migrated import snapshots


def body(path, owner, method, word):
    if path.endswith(".py"):
        return f"class {owner}:\n    def {method}(self, x):\n        return {word}(x)\n"
    return f"class {owner} {{ {method}(x) {{ return {word}(x); }} }}\n"


def train(root, path, *, reverse=False):
    state = root / "saved"
    a, b = body(path, "Paint", "start", "left"), body(path, "Post", "finish", "right")
    extra = body(path, "Again", "start", "left") + body(path, "Other", "finish", "right")
    snapshots(root, path, a + extra + b, b.replace("right", "second") + a.replace("left", "first") + extra)
    examples = [("Paint.start", "left", "first"), ("Post.finish", "right", "second")]
    lesson = None
    for full, old, new in examples[::-1] if reverse else examples:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as w:
            answer = w.learn_committed_edit(root, "HEAD", path, full, f"in {full} change {old} into {new}",
                                            lesson_id=lesson, infer_unit=True)
            assert answer["example"]["status"] == "selected" and not answer["patch"]
            assert answer["example"]["unit"] == ("call" if path.endswith(".py") else "call_expression")
            if lesson:
                assert answer["pattern"] == "supported"
            lesson, = answer["lesson_ids"]
            w.save(state)
    return state


@pytest.mark.parametrize("path", ("sample.py", "sample.js", "sample.ts"))
@pytest.mark.parametrize("reverse", (True, False))
def test_qualified_instruction_uses_both_names_across_reordering(tmp_path, path, reverse):
    state = train(tmp_path, path, reverse=reverse)
    card = body(path, "Card", "render", "fetch")
    preview = body(path, "Preview", "render", "fetch")
    other = body(path, "Backup", "copy", "fetch")
    with closing(WorldAdapter.load(state)) as w:
        for source in (card + other + preview, preview + card + other):
            for subject, target in [("Card.render", card), ("Preview.render", preview)]:
                instruction = f"in {subject} change fetch into load"
                proposal = w.preview_working_edits(path, source, instruction=instruction)
                expected = source.replace(target, target.replace("fetch", "load"))
                assert proposal["patch"] and proposal["after"] == sha256(expected.encode()).hexdigest()
                assert not w.preview_working_edits(path, expected, instruction=instruction)["patch"]
            for subject in ("render", "Preview", "Backup.render", "Card.copy", "Preview.Render", "render.Card"):
                instruction = f"in {subject} change fetch into load"
                assert not w.preview_working_edits(path, source, instruction=instruction)["patch"]


@pytest.mark.parametrize("change", [
    "class Card:\n    def render(self, x): return send(x)\n",
    "class Ｃard:\n    def other(self, x): return send(x)\n",
    "class Card:\n    def other(self, x): return send(x)\n",
    "    def render(self, x): return send(x)\n",
    "    def ｒender(self, x): return send(x)\n",
    "    @property\n    def render(self): return None\n",
])
def test_an_untouched_duplicate_still_makes_the_name_ambiguous(tmp_path, change):
    original = body("sample.py", "Card", "render", "fetch")
    snapshots(tmp_path, "sample.py", original + change, original.replace("fetch", "load") + change)
    with closing(WorldAdapter(seeds=())) as w:
        result = w.learn_committed_edit(tmp_path, "HEAD", "sample.py", "Card.render",
                                        "in Card.render change fetch into load", infer_unit=True)
        assert result["pattern"] == "ambiguous_declaration" and not result["lesson_ids"]
        assert not w.s.nodes("BindingExample")


def test_matching_a_word_inside_another_class_never_overrides_a_bad_name(tmp_path):
    path = "sample.py"
    with closing(WorldAdapter.load(train(tmp_path, path))) as w:
        one = body(path, "Card", "render", "fetch")
        question = "in Card.render change fetch into load"
        for source in (
            one + "class Card: pass\n",
            one + "    def render(self): return None\n",
            one.replace("        return", "        def inner():\n            return"),
            one.replace("def render", "@property\n    def render"),
            one.replace("Card", "Other"),
            "def Card():\n    def render(x): return fetch(x)\n",
        ):
            assert not w.preview_working_edits(path, source, instruction=question)["patch"]
        other = one.replace("Card", "Other")
        assert not w.preview_working_edits(path, other, instruction=question, target_sites=["3:16"])["patch"]


def test_cli_reads_a_qualified_name_from_the_commit_and_only_previews(tmp_path):
    path = "sample.py"
    state = train(tmp_path, path)
    source = body(path, "Card", "render", "fetch") + body(path, "Preview", "render", "fetch")
    (tmp_path / path).write_text(source)
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", tmp_path, "--file", path, "--json"]
    answer = subprocess.run([*command, "--load-session", state, "--ask-edit", "in Card.render change fetch into load"],
                            text=True, capture_output=True, check=True, timeout=60)
    assert json.loads(answer.stdout)["changed"] == [3]
    assert (tmp_path / path).read_text() == source


def test_changed_teaching_identity_cannot_support_the_saved_name(tmp_path):
    path = "sample.py"
    with closing(WorldAdapter.load(train(tmp_path, path))) as w:
        source = body(path, "Card", "render", "fetch")
        instruction = "in Card.render change fetch into load"
        assert w.preview_working_edits(path, source, instruction=instruction)["patch"]
        example = w.s.nodes("BindingExample")[0]
        w.s.set_attr(example, "body_routes", None)
        assert not w.preview_working_edits(path, source, instruction=instruction)["patch"]


@pytest.mark.parametrize("other", [
    "class Menu:\n    def render(self, x): return load(x)\n",
    "class Card:\n    def display(self, x): return load(x)\n",
    "def Card():\n    def render(self, x): return load(x)\n",
    "class Card:\n    def ｒender(self, x): return load(x)\n",
    "class Card:\n    @property\n    def render(self, x): return load(x)\n",
])
def test_both_revisions_must_agree_on_the_complete_name(tmp_path, other):
    path = "snapshot.py"
    snapshots(tmp_path, path, body(path, "Card", "render", "fetch"), other)
    with closing(WorldAdapter(seeds=())) as w:
        answer = w.learn_committed_edit(tmp_path, "HEAD", path, "Card.render", "in Card.render change fetch into load",
                                        infer_unit=True)
        assert answer["pattern"] in ("different_scope", "missing_declaration")
        assert not answer["lesson_ids"] and not w.s.nodes("BindingExample")


def nested(root, path, *, named=True):
    rows = (("Paint", "draw", "panel.load().show", "panel.render"),
            ("Send", "route", "pipe.open().post", "pipe.emit"))
    samples = [body(path, c, m, a).replace("(x)", f"({c.lower()})") for c, m, a, _ in rows]
    changed = [s.replace(old, new) for s, (_, _, old, new) in zip(samples, rows, strict=True)]
    snapshots(root, path, "".join(samples), "".join(changed))
    saved = root / "lesson"
    lesson = None
    for cls, method, old, new in rows:
        pair = cls + "." + method
        phrase = ("in " + pair + " " if named else "") + f"change {old} into {new}"
        with closing(WorldAdapter.load(saved) if lesson else WorldAdapter(seeds=())) as w:
            reply = w.learn_committed_edit(root, "HEAD", path, pair, phrase, lesson_id=lesson, infer_unit=True)
            if lesson:
                assert reply["pattern"] == "supported"
            lesson, = reply["lesson_ids"]
            w.save(saved)
    return saved


@pytest.mark.parametrize("path", ["sample.py", "sample.js", "sample.ts"])
def test_a_single_qualified_word_can_identify_the_omitted_call(tmp_path, path):
    old = "box.find().read"
    new = "box.open"
    a = body(path, "Head", "load", old)
    b = body(path, "Tail", "load", old)
    with closing(WorldAdapter.load(nested(tmp_path, path))) as w:
        for source in (a + b, b + a):
            for owner, part in (("Head", a), ("Tail", b)):
                question = f"in {owner}.load change {old} into {new}"
                answer = w.preview_working_edits(path, source, instruction=question)
                target = source.replace(part, part.replace(old, new))
                assert answer["patch"] and answer["after"] == sha256(target.encode()).hexdigest()
                assert answer["removed_occurrence"]["line"] == answer["changed"][0]
                assert not w.preview_working_edits(path, target, instruction=question)["patch"]
                assert not w.preview_working_edits(path, part * 2, instruction=question)["patch"]
        for other in ("other", "load", "Head", "Other.load"):
            words = f"in {other} change {old} into {new}"
            assert not w.preview_working_edits(path, a, instruction=words)["patch"]


def test_a_qualified_teaching_site_does_not_substitute_for_an_explicit_word(tmp_path):
    path = "sample.py"
    text = body(path, "Head", "load", "box.find().read")
    with closing(WorldAdapter.load(nested(tmp_path, path, named=False))) as w:
        phrase = "change box.find().read into box.open"
        with pytest.raises(ValueError, match="syntax boundary"):
            w.preview_working_edits(path, text, instruction=phrase)
        assert w.preview_working_edits(path, text, instruction=phrase, target_sites=["3:16"])["patch"]


def test_qualified_words_cannot_excuse_missing_or_extra_call_evidence(tmp_path):
    path = "sample.py"
    with closing(WorldAdapter.load(nested(tmp_path, path))) as w:
        for old in ("box.find(key).read", "box.find().more().read", "box().find().read"):
            text = body(path, "Head", "load", old)
            with pytest.raises(ValueError, match="syntax boundary"):
                w.preview_working_edits(path, text, instruction=f"in Head.load change {old} into box.open")
        phrase = "in Head.load change box.find().read into box.open"
        ambiguous = body(path, "Head", "load", "box.find().read").replace(
            "return", "box.find().read(y)\n        return")
        waiting = w.preview_working_edits(path, ambiguous, instruction=phrase)
        assert waiting["questions"] and not waiting["patch"]
        located = w.preview_working_edits(path, ambiguous, instruction=phrase, target_sites=["4:16"])
        assert located["changed"] == [4] and located["removed_occurrence"]["line"] == 4
