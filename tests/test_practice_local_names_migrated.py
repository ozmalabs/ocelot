"""Learn a change to a local binding and the statements that use it."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer
from substrate.world_adapter import WorldAdapter


ASK = "call parcel crate"
BODY = ("class Store:\n"
        "    def ship(self, box):\n"
        "        greet()\n"
        "        parcel = pack(box)\n\n"
        "        send(parcel)\n"
        "        log(parcel)\n"
        "        done()\n")
FILE = "post.py"
LESSONS = (("open_account", "money", "deposit", "amount", "cash"),
           ("add_plant", "seed", "crop", "flower", "water"))


def teach(agent, sample, lesson=None, *, use="send({name})", tail=""):
    verb, item, old, new, setup = sample

    def source(name):
        return (f"def {verb}({item}):\n    {setup}()\n    {name} = pack({item})\n\n"
                f"    {use.format(name=name)}\n    log({name})\n{tail}")

    return agent.preview_working_edits(
        "demo.py", source(new), parent=source(old), instruction=f"call {old} {new}",
        lesson_id=lesson, within=True, unit="function_definition.body/*")


def both(agent, **kwargs):
    a = teach(agent, LESSONS[0], **kwargs)
    return teach(agent, LESSONS[1], a["lesson_ids"][0], **kwargs)


def ask(agent, source=BODY, phrase=ASK, **kwargs):
    return agent.preview_working_edits(FILE, source, instruction=phrase, within=True, **kwargs)


@pytest.fixture
def student():
    with closing(WorldAdapter(seeds=())) as w:
        assert both(w)["pattern"] == "supported"
        yield w


def withheld(result):
    assert not result["patch"] and not result.get("scope_options")


def test_reuse_a_local_name_in_a_different_scope_only_after_inspection(tmp_path, student):
    student.save(tmp_path / "class")
    with closing(WorldAdapter.load(tmp_path / "class")) as w:
        offer = ask(w, target_sites=["3:9"])
        assert offer["windows"] == [dict(line=3, column=9, first=4, last=7)]
        assert not offer["patch"] and offer["scope_options"]["rename"]
        change, = offer["scope_options"]["changes"]
        assert change["use"] == change["before"].replace("parcel", "crate")
        assert "\n\n        send(crate)" in change["use"]
        w.save(tmp_path / "decision")
    with closing(WorldAdapter.load(tmp_path / "decision")) as w:
        request = offer["request_id"]
        with pytest.raises(ValueError, match="same working"):
            w.answer_working_edit(FILE, BODY + "# new\n", request, "use")
        answer = w.answer_working_edit(FILE, BODY, request, "use")
        expected = BODY.replace("parcel", "crate")
        assert answer["patch"] and answer["after"] == sha256(expected.encode()).hexdigest()
        with pytest.raises(ValueError, match="no longer current"):
            w.answer_working_edit(FILE, BODY, request, "use")
        withheld(ask(w, expected))
        # One approval must never be remembered as blanket permission.
        assert ask(w)["scope_options"]["rename"]


def test_no_approval_for_other_uses_even_if_a_location_was_supplied(student):
    for line in ("print(parcel)", "crate = False", "print(ｃrate)", "print(ｐarcel)",
                 "print('crate')", "# parcel", "unpack(parcel_id)", "def other(parcel): pass",
                 "def nested(): return parcel", "return lambda: crate"):
        withheld(ask(student, BODY.replace("done()", line), target_sites=["3:9"]))
    for extra in ("# parcel\n", "print(crate)\n", "print(ｃrate)\n"):
        result = student.preview_working_files({FILE: BODY, "other.py": extra}, instruction=ASK, within=True)
        withheld(result)


def test_no_approval_for_a_parameter_global_or_incomplete_change(student):
    withheld(ask(student, BODY.replace("self,", "self, parcel,")))
    withheld(ask(student, BODY.replace("greet()", "global parcel")))
    withheld(ask(student, BODY.replace("log(parcel)", "log(box)")))
    withheld(ask(student, BODY.replace("send(parcel)", "send(crate)")))
    withheld(ask(student, phrase="call parcel parcel"))
    withheld(ask(student, phrase="call parcel box"))
    withheld(ask(student, phrase="call parcel ｃrate"))


@pytest.mark.parametrize("use", ["send({name}=1)", "send(c.{name})", "send('{name}')",
                                 "send(lambda {name}: 2)", "send([{name} for {name} in box])",
                                 "send(item={name})"])
def test_which_positions_can_bind_the_local(use):
    with closing(WorldAdapter(seeds=())) as w:
        both(w, use=use)
        offer = ask(w, BODY.replace("send(parcel)", use.format(name="parcel")))
        if use == "send(item={name})":
            assert offer["scope_options"]["rename"]
        else:
            withheld(offer)


def test_unedited_use_outside_a_demonstrated_region_cannot_be_left_behind():
    with closing(WorldAdapter(seeds=())) as w:
        a = teach(w, LESSONS[0])
        teach(w, LESSONS[1], a["lesson_ids"][0], tail="    return crop\n")
        withheld(ask(w))


@pytest.mark.parametrize("withdraw", [True, False])
def test_altered_evidence_or_question_voids_the_offer(student, withdraw):
    pending = ask(student)
    req = pending["request_id"]
    if withdraw:
        key = NodeID(pending["lesson_ids"][0])
        assert binding_transfer.withdraw(student, key, student.s.nodes("BindingExample")[0])
    else:
        q = student.s.node(NodeID(req))["attrs"]["question"]
        student.s.set_attr(NodeID(req), "question", dict(q, rename=dict(q["rename"], reserved=frozenset())))
    with pytest.raises(ValueError):
        student.answer_working_edit(FILE, BODY, req, "use")


def test_repeated_marks_on_local_passes_without_source_or_syntax(student):
    learn = binding_transfer
    lesson = learn.practice(student, unit="raffle", instructed=True)
    groups = [(0, 6, "pass"), (0, 1, "title"), (1, 3, "issue"), (3, 5, "admit"), (5, 6, "end")]

    def card(kind, tag):
        return [("mark", term) for term in (kind, "issue", tag, "admit", tag, "end")]

    for kind, old, new in (("north", "cat", "dog"), ("east", "red", "blue")):
        learn.observe(student, lesson, card(kind, old), card(kind, new), groups=groups, result_groups=groups,
                      reserved={old}, result_reserved={new}, subject=("pass", kind), result_subject=("pass", kind),
                      instruction=f"koi {old} thu {new}", isolate=True)
    before, after = card("west", "rose"), card("west", "leaf")
    offered = dict(groups=[groups], instruction="koi rose thu leaf", within=True, subjects=[("pass", "west")],
                   document={"local_scopes": [(("rose",), ())]}, reserved=[{"rose"}],
                   material=" ".join(value for _, value in before))
    req = learn.request(student, lesson, [before], **offered)
    receipt = student.s.node(req)["attrs"]
    assert not receipt["predictions"] and receipt["question"]["use"] == after
    use = dict(fields=after, groups=groups, subject=("pass", "west"), reserved={"leaf"})
    for fake in (dict(reserved={"rose"}), dict(groups=groups[:-1]), dict(subject=("pass", "east"))):
        stale = learn.request(student, lesson, [before], answer_to=req, choice="use",
                              readback=dict(use, **fake), **offered)
        assert student.s.node(stale)["attrs"]["status"] == "stale_question"
    reply = learn.request(student, lesson, [before], answer_to=req, choice="use", readback=use, **offered)
    assert student.s.node(reply)["attrs"]["predictions"] == [dict(index=0, output=after)]


def test_check_the_compiler_spelling_of_the_new_name_before_releasing_a_patch(student):
    # A class-private name can be mangled on readback. Raw text alone
    # would have accepted this name.
    offer = ask(student, phrase="call parcel __crate")
    assert offer["scope_options"]["rename"]
    with pytest.raises(ValueError, match="no longer current"):
        student.answer_working_edit(FILE, BODY, offer["request_id"], "use")


def test_cli_saves_the_offer_separately_from_the_approved_preview(tmp_path, student):
    root = tmp_path / "work"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    path = root / FILE
    path.write_text(BODY)
    learned, pending = tmp_path / "learned", tmp_path / "pending"
    student.save(learned)

    def run(*args, expected):
        cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", root, "--file", FILE, "--json",
               "--explain", *args]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
        assert result.returncode == expected, result.stderr
        return json.loads(result.stdout)

    ask = run("--load-session", learned, "--within", "--ask-edit", ASK, "--save-session", pending, expected=2)
    assert not ask["patch"] and ask["scope_options"]["rename"]
    reply = run("--load-session", pending, "--answer-edit", str(ask["request_id"]), "use", expected=0)
    assert reply["after"] == sha256(BODY.replace("parcel", "crate").encode()).hexdigest()
    assert path.read_text() == BODY
