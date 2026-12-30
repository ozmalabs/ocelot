"""The two examples return the call. Ask before changing a statement."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from substrate.world_adapter import WorldAdapter
from tests.test_practice_methods_migrated import body, train, snapshots


PHRASE = "in Card.render change fetch into load"
PATH = "doc.py"


def statement(path):
    return body(path, "Card", "render", "fetch").replace("return ", "")


def ask(w, path=PATH, text=None, phrase=PHRASE, **kwargs):
    return w.preview_working_edits(path, text or statement(path), instruction=phrase, **kwargs)


def check(q):
    assert q["status"] == "needs_clarification" and not q["patch"]
    prompt, = q["questions"]
    assert prompt["missing_roles"] == ["return_statement"]
    choice = q["scope_options"]
    assert choice["context"] and not choice.get("can_omit")
    where = dict(line=prompt["line"], column=prompt["column"])
    assert choice["changes"] == [dict(**where, before="fetch(x)", use="load(x)")]
    assert choice["groups"] == [dict(choice="use", sites=[where])]
    return q["request_id"]


@pytest.mark.parametrize("path", [PATH, "doc.js", "doc.ts", "doc.tsx"])
@pytest.mark.parametrize("reverse", [False, True])
def test_review_a_statement_after_examples_that_returned_a_value(tmp_path, path, reverse):
    source = body(path, "Page", "render", "fetch") + statement(path)
    with closing(WorldAdapter.load(train(tmp_path, path, reverse=reverse))) as w:
        request = check(ask(w, path, source))
        w.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as w:
        before = w.s.nodes("BindingExample")
        expected = body(path, "Page", "render", "fetch") + statement(path).replace("fetch", "load")
        decision = w.answer_working_edit(path, source, request, "use")
        assert decision["patch"] and decision["after"] == sha256(expected.encode()).hexdigest()
        assert w.s.nodes("BindingExample") == before and not w.s.nodes("BindingExclusion")
        with pytest.raises(ValueError, match="no longer current"):
            w.answer_working_edit(path, source, request, "use")
        w.save(tmp_path / "used")
    with closing(WorldAdapter.load(tmp_path / "used")) as w:
        check(ask(w, path, source))
        check(ask(w, "other." + path.split(".")[-1]))
        finished = ask(w, path, expected)
        assert not finished["patch"] and not finished.get("scope_options")
        assert ask(w, path, body(path, "Card", "render", "fetch"))["patch"]


def top(root):
    original = "def one(x): return left(x)\ndef two(y): return right(y)\n"
    snapshots(root, PATH, original, original.replace("left", "first").replace("right", "other"))
    with closing(WorldAdapter(seeds=())) as w:
        lesson = None
        for name, old, new in (("one", "left", "first"), ("two", "right", "other")):
            r = w.learn_committed_edit(root, "HEAD", PATH, name, f"in {name} change {old} into {new}",
                                       infer_unit=True, lesson_id=lesson)
            lesson, = r["lesson_ids"]
        w.save(root / "top")
    return root / "top"


def no_offer(q):
    assert not q["patch"] and not q.get("scope_options")


def test_approve_one_statement_in_a_unique_file_declaration(tmp_path):
    text = "def run(x): fetch(x)\n"
    words = "in run change fetch into load"
    with closing(WorldAdapter.load(top(tmp_path))) as w:
        k = check(ask(w, text=text, phrase=words))
        reply = w.answer_working_edit(PATH, text, k, "use")
        assert reply["after"] == sha256(text.replace("fetch", "load").encode()).hexdigest()
        for other in ("def run(): pass\n", "def ｒun(): pass\n", "@wrap\ndef run(): pass\n"):
            no_offer(ask(w, text=text + other, phrase=words))
        no_offer(ask(w, text="def run(x):\n    def hidden(): fetch(x)\n", phrase=words))
        # The familiar occurrence cannot decide between the two sites.
        mixed = "def run(x):\n    fetch(x)\n    return fetch(x)\n"
        no_offer(ask(w, text=mixed, phrase=words))
        no_offer(ask(w, text="def run(x): return fetch(x)\ndef ｒun(y): pass\n", phrase=words))
        exact = ask(w, text=mixed, phrase=words, target_sites=["3:12"])
        assert exact["after"] == sha256(mixed.replace("return fetch", "return load").encode()).hexdigest()


@pytest.mark.parametrize("other", ["fetch(x)", "load(y)", "fetch(x, y)", "load(x, y)"])
def test_no_permission_when_the_input_or_result_has_another_location(tmp_path, other):
    with closing(WorldAdapter.load(train(tmp_path, PATH))) as w:
        code = statement(PATH) + "        " + other + "\n"
        no_offer(ask(w, text=code))


def test_a_context_answer_cannot_waive_conflicts_or_competing_scopes(tmp_path):
    with closing(WorldAdapter.load(train(tmp_path, PATH))) as w:
        code = statement(PATH)
        for extra in ("        load = g\n", "        fetch = g\n", "        return fetch(x)\n",
                      "    def render(self, x): pass\n", "class Card: pass\n"):
            no_offer(ask(w, text=code + extra))
        no_offer(ask(w, phrase=PHRASE.replace("Card", "Other")))
        no_offer(ask(w, phrase=PHRASE.replace("load", "wrap()")))
        no_offer(ask(w, target_sites=["3:9"]))


@pytest.mark.parametrize("damage", ["question", "words", "lesson", "link", "source", "reply"])
def test_replay_the_identical_proposal_against_live_evidence(tmp_path, damage):
    with closing(WorldAdapter.load(train(tmp_path, PATH))) as w:
        q = ask(w)
        request = check(q)
        node = NodeID(request)
        info = w.s.node(node)["attrs"]
        if damage == "question":
            w.s.set_attr(node, "question", {**info["question"], "context_review": False})
        elif damage == "words":
            w.s.set_attr(node, "instruction", ())
        elif damage == "lesson":
            w.s.remove_edge(info["lesson"], "binding_example", w.s.nodes("BindingExample")[0])
        elif damage == "link":
            pattern, = w.s.neighbours(node, "used_binding_pattern")
            w.s.remove_edge(node, "used_binding_pattern", pattern)
        before = statement(PATH) + ("# added\n" if damage == "source" else "")
        with pytest.raises(ValueError, match="no longer current|same working"):
            w.answer_working_edit(PATH, before, request, "keep" if damage == "reply" else "use")


def test_cli_displays_an_explicit_question_without_reteaching_it(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    learned, pending = train(root, PATH), tmp_path / "question"
    path = root / PATH
    path.write_text(statement(PATH))
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", PATH, "--json", "--explain"]
    prompt = subprocess.run([*command, "--load-session", learned, "--save-session", pending, "--ask-edit", PHRASE],
                            text=True, capture_output=True, timeout=90)
    assert prompt.returncode == 2, prompt.stderr
    assert "return_statement" in prompt.stderr and "only this preview" in prompt.stderr
    request = check(json.loads(prompt.stdout))
    reply = subprocess.run([*command, "--load-session", pending, "--answer-edit", str(request), "use"],
                           text=True, capture_output=True, check=True, timeout=90)
    assert json.loads(reply.stdout)["changed"] == [3]
    assert path.read_text() == statement(PATH)
