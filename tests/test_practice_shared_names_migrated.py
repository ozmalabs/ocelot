"""A second demonstration can identify a name with two readings in the first."""
from contextlib import closing
from hashlib import sha256

import pytest

from substrate.world_adapter import WorldAdapter
from tests.test_practice_methods_migrated import body, snapshots


def teach(root, path, samples, *, reverse=False):
    old, new = [], []
    for name, first, last, _ in samples:
        if "." in name:
            owner, method = name.split(".")
            old.append(body(path, owner, method, first))
            new.append(body(path, owner, method, last))
        else:
            old.append(f"def {name}(x): return {first}(x)\n")
            new.append(f"def {name}(x): return {last}(x)\n")
    snapshots(root, path, "".join(old), "".join(reversed(new)))
    lesson, state = None, root / "lesson"
    for name, first, last, phrase in reversed(samples) if reverse else samples:
        words = phrase.format(subject=name, old=first, new=last)
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as w:
            r = w.learn_committed_edit(root, "HEAD", path, name, words, infer_unit=True, lesson_id=lesson)
            assert not r["patch"] and r["example"]["status"] == "selected"
            lesson, = r["lesson_ids"]
            w.save(state)
    return state, r


PHRASE = "in {subject} change {old} into {new}"
FIRST = ("Box.add", "Box", "bundle", PHRASE)
OTHER = ("Photo.paint", "pencil", "brush", PHRASE)
AMBIGUOUS = ("Page.show", "Page", "display", PHRASE)


def ask(w, path, source, phrase="in Card.render change fetch into load"):
    return w.preview_working_edits(path, source, instruction=phrase)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("path", ["one.py", "one.js", "one.ts"])
def test_class_name_also_occupies_the_field_in_one_example(tmp_path, reverse, path):
    state, r = teach(tmp_path, path, [FIRST, OTHER], reverse=reverse)
    assert r["pattern"] == "supported"
    assert r["word_roles"][0]["index"] == 1
    with closing(WorldAdapter.load(state)) as w:
        target = body(path, "Card", "render", "fetch")
        unrelated = body(path, "Receipt", "render", "fetch") + body(path, "fetch", "other", "fetch")
        for source, expected in ((target + unrelated, target.replace("fetch", "load") + unrelated),
                                 (unrelated + target, unrelated + target.replace("fetch", "load"))):
            result = ask(w, path, source)
            assert result["patch"] and result["after"] == sha256(expected.encode()).hexdigest()
        for phrase in ("in fetch change fetch into load", "in Card change fetch into load",
                       "in Card.missing change fetch into load", "in Receipt.other change fetch into load"):
            assert not ask(w, path, source, phrase)["patch"]


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("phrase,index", [(PHRASE, 1), ("change {old} into {new} in {subject}", 5)])
def test_one_subject_is_spelled_like_a_fixed_word(tmp_path, phrase, index, reverse):
    path = "demo.py"
    state, r = teach(tmp_path, path, [("change", "read", "inspect", phrase),
                                      ("notify", "send", "queue", phrase)], reverse=reverse)
    assert r["pattern"] == "supported"
    assert [x["index"] for x in r["word_roles"] if x.get("subject")] == [index]
    with closing(WorldAdapter.load(state)) as w:
        source = "def show(x): return fetch(x)\ndef change(x): return fetch(x)\n"
        answer = ask(w, path, source, phrase.format(subject="show", old="fetch", new="load"))
        assert answer["after"] == sha256(source.replace("fetch", "load", 1).encode()).hexdigest()


def test_no_guess_if_both_meanings_still_fit(tmp_path):
    path = "sample.py"
    state, r = teach(tmp_path, path, [FIRST, AMBIGUOUS])
    assert r["pattern"] != "supported"
    with closing(WorldAdapter.load(state)) as w:
        assert not ask(w, path, body(path, "Card", "render", "fetch"))["patch"]


def test_withdrawing_the_distinguishing_example_removes_support(tmp_path):
    path = "sample.py"
    state, r = teach(tmp_path, path, [FIRST, AMBIGUOUS, OTHER])
    assert r["pattern"] == "supported"
    source = body(path, "Card", "render", "fetch")
    with closing(WorldAdapter.load(state)) as w:
        assert ask(w, path, source)["patch"]
        practice, = w.s.nodes("BindingPractice")
        discriminator, = [node for node in w.s.neighbours(practice, "binding_example")
                          if w.s.node(node)["attrs"]["instruction"][1][1] == OTHER[0]]
        assert w.s.remove_edge(practice, "binding_example", discriminator)
        assert not ask(w, path, source)["patch"]
