"""Learn only the requested declaration from two full Git snapshots."""
from contextlib import closing
from hashlib import sha256
import json
import subprocess
import sys

import pytest

from domains.repository_snapshot import read_change
from substrate.world_adapter import WorldAdapter


def git(root, *args):
    return subprocess.run(["git", "-c", "user.email=teacher@example.org", "-c", "user.name=Teacher",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                           "-C", root, *args], capture_output=True, text=True, check=True).stdout.strip()


def snapshots(root, path, first, second):
    git(root, "init", "-q")
    revisions = []
    for source in (first, second):
        (root / path).write_bytes(source.encode())
        git(root, "add", "--", path)
        git(root, "commit", "--allow-empty", "-qm", "sample")
        revisions.append(git(root, "rev-parse", "HEAD"))
    return revisions


@pytest.mark.parametrize("suffix,unit,template", [
    ("js", "function_declaration", "function %s(x) { return %s(x); }\n"),
    ("py", "function_definition", "def %s(x):\n    return %s(x)\n"),
    ("sh", "function_definition", '%s() { %s "$1"; }\n'),
])
def test_choose_only_the_named_declaration_across_moved_added_and_removed_siblings(tmp_path, suffix, unit, template):
    path = "example." + suffix
    a = template % ("alpha", "old")
    b = template % ("beta", "old")
    extra = template % ("side", "other")
    original = a + extra + b
    revised = (b.replace("old", "send") + template % ("newer", "third") + template % ("unrelated", "fourth")
               + a.replace("old", "say"))
    parent, commit = snapshots(tmp_path, path, original, revised)
    (tmp_path / path).write_bytes(b"\0this is not source")
    session = tmp_path / "one"
    with closing(WorldAdapter(seeds=())) as w:
        first = w.learn_committed_edit(tmp_path, "HEAD", path, "alpha", "use say")
        evidence = first["example"]
        assert evidence["parent"] == parent and evidence["commit"] == commit
        assert evidence["before"] == sha256(original.encode()).hexdigest()
        assert evidence["after"] == sha256(revised.encode()).hexdigest()
        assert evidence["unit"] == unit + "/*"
        assert evidence["original"]["line"] == 1 and evidence["revised"]["line"] > 3
        assert len(w.s.nodes("BindingExample")) == 1 and first["pattern"] == "need_distinct_instructions"
        assert first["given"] == [evidence["revised"]["line"]] and not first["patch"]
        lesson, = first["lesson_ids"]
        w.save(session)

    with closing(WorldAdapter.load(session)) as w:
        second = w.learn_committed_edit(tmp_path, commit[:8], path, "beta", "use send", lesson_id=lesson)
        assert second["given"] == [1] and not second["patch"] and second["pattern"] == "supported"
        assert len(w.s.nodes("BindingExample")) == 2
        for view in w.s.nodes("BindingView"):
            attrs = w.s.node(view)["attrs"]
            assert attrs["selection"]["status"] == "selected"
            assert not attrs.get("original") and not attrs.get("revised")
        w.save(tmp_path / "both")
    with closing(WorldAdapter.load(tmp_path / "both")) as w:
        target = template % ("gamma", "old")
        request = w.preview_working_edits(path, target + extra, instruction="use finish", within=True,
                                          target_sites=["1"])
        assert request["changed"] == [1] and "finish" in request["patch"]
        assert request["lesson_ids"] == [lesson]
    assert (tmp_path / path).read_bytes() == b"\0this is not source"
    assert git(tmp_path, "rev-parse", "HEAD") == commit


SOURCE = "def lower(x):\n    return old(x)\n"
CHANGE = SOURCE.replace("old", "new")


@pytest.mark.parametrize("first,second,outcome", [
    (SOURCE, SOURCE, "unchanged"),
    (SOURCE, "# new header\n\n" + SOURCE, "unchanged"),
    (SOURCE, CHANGE.replace("lower", "higher"), "missing_declaration"),
    (CHANGE.replace("lower", "higher"), SOURCE, "missing_declaration"),
    (SOURCE, "class lower:\n    pass\n", "different_scope"),
    (SOURCE, "@decorate\n" + CHANGE, "different_scope"),
    (SOURCE, "class Box:\n    def lower(self): pass\n", "different_scope"),
    (SOURCE * 2, CHANGE, "ambiguous_declaration"),
    (SOURCE, CHANGE * 2, "ambiguous_declaration"),
    (SOURCE, CHANGE + SOURCE.replace("lower", "ｌower"), "ambiguous_declaration"),
])
def test_refuse_before_creating_a_lesson(tmp_path, first, second, outcome):
    snapshots(tmp_path, "one.py", first, second)
    with closing(WorldAdapter(seeds=())) as w:
        result = w.learn_committed_edit(tmp_path, "HEAD", "one.py", "lower", "use new")
        assert result["pattern"] == outcome and not result["patch"] and not result["lesson_ids"]
        assert not w.s.nodes("BindingPractice") and not w.s.nodes("BindingExample")


def test_parent_and_path_must_be_unambiguous(tmp_path):
    path = "one.py"
    first, second = snapshots(tmp_path, path, SOURCE, CHANGE)
    tree = git(tmp_path, "rev-parse", "HEAD^{tree}")
    merge = git(tmp_path, "commit-tree", tree, "-p", first, "-p", second, "-m", "merge")
    for rev in (first, merge):
        with pytest.raises(ValueError, match="single available parent"):
            read_change(tmp_path, rev, path)
    for rev in ("-h", "HEAD~", "HEAD:one.py"):
        with pytest.raises(ValueError, match="hexadecimal"):
            read_change(tmp_path, rev, path)
    with pytest.raises(ValueError, match="eligible"):
        read_change(tmp_path, second, "missing.py")


def test_cli_history_does_not_depend_on_worktree_and_prints_the_range(tmp_path):
    path = "one.py"
    repo = tmp_path / "source"
    repo.mkdir()
    _, commit = snapshots(repo, path, "raise RuntimeError()\n" + SOURCE, CHANGE + "raise RuntimeError()\n")
    (repo / path).unlink()
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", repo, "--learn-edits",
            "--file", path, "--json", "--explain", "--describe-edit", "use new", "--from-commit", commit]
    output = tmp_path / "saved"
    cli = subprocess.run([*args, "lower", "--save-session", output], capture_output=True, text=True, timeout=60)
    assert cli.returncode == 2 and output.is_file(), cli.stderr
    answer = json.loads(cli.stdout)
    assert answer["example"]["original"]["line"] == 2 and answer["example"]["revised"]["line"] == 1
    assert answer["pattern"] == "need_distinct_instructions" and answer["lesson_ids"]
    assert "Teaching lower" in cli.stderr and not (repo / path).exists()
    missing = subprocess.run([*args, "absent"], capture_output=True, text=True, timeout=60)
    assert missing.returncode == 2 and "No example learned" in missing.stderr
    assert json.loads(missing.stdout)["pattern"] == "missing_declaration"
    for option in (["--unit", "call"], ["--revision", "HEAD"], ["--teach-site", "2"]):
        conflict = subprocess.run([*args, "lower", *option], capture_output=True, text=True, timeout=60)
        assert conflict.returncode == 2 and "--from-commit REV NAME needs" in conflict.stderr


def test_history_does_not_weaken_the_working_snapshot_check(tmp_path):
    path = "one.py"
    after = CHANGE + SOURCE.replace("lower", "higher")
    snapshots(tmp_path, path, SOURCE, after)
    with closing(WorldAdapter(seeds=())) as w:
        with pytest.raises(ValueError, match="preserve the number of syntax units"):
            w.preview_working_edits(path, after, parent=SOURCE, instruction="use new", within=True,
                                    unit="function_definition/*", teach_sites=["1"])
        first = w.learn_committed_edit(tmp_path, "HEAD", path, "lower", "use new")
        lesson, = first["lesson_ids"]
        missing = w.learn_committed_edit(tmp_path, "HEAD", path, "absent", "use other", lesson_id=lesson)
        assert not missing["lesson_ids"] and len(w.s.nodes("BindingExample")) == 1
        assert len(w.s.nodes("BindingPractice")) == 1


@pytest.mark.parametrize("ext,unit,first,second,target", [
    ("py", "call", "def alpha(x):\n    return one(x)\n",
     "def beta(x, y):\n    note = 'π日'\n    return two(x, y, z=5)\n",
     "def gamma(it):\n    return three(read(it), flag=True)\n"),
    ("js", "call_expression", "function alpha(x) { return one(x); }\n",
     "function beta(x,y) { before(); return two(x,y); }\n",
     "function gamma(it) { return three(read(it)); }\n"),
])
def test_find_the_whole_parent_of_an_instructed_field_and_transfer_its_role(tmp_path, ext, unit, first, second, target):
    path = "lib." + ext
    snapshots(tmp_path, path, first + second, second.replace("two", "dos") + first.replace("one", "uno"))
    lesson = None
    state = tmp_path / "saved"
    for name, old, new in [("alpha", "one", "uno"), ("beta", "two", "dos")]:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as w:
            result = w.learn_committed_edit(tmp_path, "HEAD", path, name, f"use {new} over {old}",
                                            infer_unit=True, lesson_id=lesson)
            info = result["example"]
            assert info["field"] == "function" and info["unit"] == unit
            assert info["declaration"]["original"]["name"] == name and not result["patch"]
            assert result["pattern"] == ("supported" if lesson else "need_distinct_instructions")
            lesson, = result["lesson_ids"]
            w.save(state)
    with closing(WorldAdapter.load(state)) as w:
        assert all(not w.s.node(view)["attrs"].get("field_readings") for view in w.s.nodes("BindingView"))
        proposal = w.preview_working_edits(path, target, instruction="use tres over three")
        after = target.replace("three", "tres")
        assert proposal["after"] == sha256(after.encode()).hexdigest() and proposal["patch"]
        assert not w.preview_working_edits(path, after, instruction="use tres over three")["patch"]
        assert not w.preview_working_edits(path, target, instruction="use three over tres")["patch"]


@pytest.mark.parametrize("start,finish,phrase,expected", [
    ("old(x)", "new(x)", "use new over old", "selected"),
    ("old(x)", "new(x)", "use new", "no_matching_field"),
    ("old(x)", "new(x + 1)", "use new over old", "no_matching_field"),
    ("old(x)", "new(x) ", "use new over old", "no_matching_field"),
    ("old(x)", "new(x)", "use new over old and old", "no_matching_field"),
    ("old(x)", "new(x)", "use new over old or new(x) over old(x)", "ambiguous_field"),
    ("mark(x=old)", "mark(x=new)", "use new over old", "selected"),
    ("obj.old", "obj.new", "use new over old", "selected"),
])
def test_field_and_instruction_must_explain_every_changed_byte_once(tmp_path, start, finish, phrase, expected):
    path = "work.py"
    code = "def inspect(x):\n    item = {}\n    return item\n"
    snapshots(tmp_path, path, code.format(start), code.format(finish))
    with closing(WorldAdapter(seeds=())) as w:
        result = w.learn_committed_edit(tmp_path, "HEAD", path, "inspect", phrase, infer_unit=True)
        assert result["example"]["status"] == expected
        if expected == "selected":
            assert len(w.s.nodes("BindingExample")) == 1
            assert result["example"]["unit"] in ("keyword_argument", "call", "attribute")
        else:
            assert not result["lesson_ids"] and not w.s.nodes("BindingExample")


def test_cli_can_infer_the_field_of_a_moved_declaration(tmp_path):
    path = "app.py"
    snapshots(tmp_path, path, SOURCE, "# updated\n" + CHANGE)
    args = [sys.executable, "-m", "scripts.ocelot_code", "--root", tmp_path, "--learn-edits", "--file", path,
            "--json", "--explain", "--from-commit", "HEAD", "lower", "--unit", "auto", "--describe-edit"]
    cli = subprocess.run([*args, "change old into new"], capture_output=True, text=True, timeout=60)
    assert cli.returncode == 2 and "call.function" in cli.stderr
    answer = json.loads(cli.stdout)
    assert answer["given"] == [3] and answer["pattern"] == "need_distinct_instructions"
    denied = subprocess.run([*args, "use new"], capture_output=True, text=True, timeout=60)
    assert denied.returncode == 2 and "both spellings" in denied.stderr
    assert json.loads(denied.stdout)["pattern"] == "no_matching_field"


def nested_history(root, ext):
    template = ("def %s(%s):\n    return %s(%s)\n" if ext == "py" else
                "function %s(%s) { return %s(%s); }\n")
    examples = [("first", "u", "panel.load().show", "panel.render"),
                ("second", "a, b", "box.fetch().print", "box.view")]
    path, state = "module." + ext, root / "learned"
    snapshots(root, path, *("".join(template % (name, args, pair[i], args) for name, args, *pair in examples)
                             for i in range(2)))
    lesson = None
    for name, _, old, new in examples:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as world:
            result = world.learn_committed_edit(root, "HEAD", path, name, f"change {old} into {new}",
                                                infer_unit=True, lesson_id=lesson)
            assert result["pattern"] == ("supported" if lesson else "need_distinct_instructions")
            lesson, = result["lesson_ids"]
            world.save(state)
    return state


@pytest.mark.parametrize("ext,unit", [("py", "call"), ("js", "call_expression")])
def test_only_one_coincident_occurrence_may_disappear_from_a_named_field(tmp_path, ext, unit):
    path = "other." + ext
    prefix = ("def more(u): " if ext == "py" else "function more(u){ ") + "return record('π', "
    site = f"1:{len(prefix.encode()) + 1}"
    suffix = "(wrap(u), next(u)), keep(u))" + ("" if ext == "py" else "; }") + "\nreport()\n"
    old, new = "deck.open().flush", "deck.send"
    with closing(WorldAdapter.load(nested_history(tmp_path, ext))) as world:
        def ask(a=old, b=new, sites=(site,)):
            return world.preview_working_edits(path, prefix + a + suffix, instruction=f"change {a} into {b}",
                                               target_sites=sites)

        answer = ask()
        assert answer["after"] == sha256((prefix + new + suffix).encode()).hexdigest()
        assert answer["removed_occurrence"] == dict(line=1, column=len(prefix.encode()) + 1, unit=unit)
        decision = world.s.node(world.s.nodes("BindingRequest")[-1])["attrs"]["nested_edit"]
        assert (decision["index"], decision["removed"], decision["column"]) == (1, 2, 0)
        assert decision["field"] == (len(prefix.encode()), len((prefix + old).encode()))
        from domains import code_practice as code

        def parse(text):
            return code.units(text, "python" if ext == "py" else "javascript", unit,
                              typed_children=True, nested=True, read_shapes=True)

        text = prefix + old + suffix
        rows = parse(text)
        proposed = parse(prefix + new + suffix)[1].fields
        # The next call is inside the same parent, outside its renamed field.
        with pytest.raises(ValueError, match="outside the demonstrated field"):
            code._render_occurrences(text, rows, {1: proposed}, parse, removal=dict(decision, removed=3))
        tampered = parse(prefix + new + suffix.replace("next(u)", "next(v)"))[1].fields
        with pytest.raises(ValueError, match="more than the demonstrated field"):
            code._render_occurrences(text, rows, {1: tampered}, parse, removal=decision)
        with pytest.raises(ValueError, match="syntax boundary"):
            ask(sites=())
        with pytest.raises(ValueError, match="syntax boundary"):
            ask("deck.open(payload).flush")
        with pytest.raises(ValueError, match="field structure"):
            ask(b="deck.api.send")
        with pytest.raises(ValueError, match="syntax boundary"):
            ask(b="deck.send(x)")
        # Example shapes are part of the evidence. Forgetting one
        # cannot leave permission to consume the other occurrence.
        for example in world.s.nodes("BindingExample"):
            world.s.set_attr(example, "field_shape", None)
        with pytest.raises(ValueError, match="syntax boundary"):
            ask()


def test_cli_names_the_removed_occurrence_before_showing_a_preview(tmp_path):
    state = nested_history(tmp_path, "py")
    file = tmp_path / "main.py"
    source = "def run(x):\n    return stream.connect().write(queue(x))\n"
    file.write_text(source)
    call = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", tmp_path, "--file", file.name,
                           "--ask-edit", "change stream.connect().write into stream.send", "--target-site", "2:12",
                           "--load-session", state, "--json", "--explain"], capture_output=True, text=True, timeout=60)
    assert call.returncode == 0, call.stderr
    assert "Removes the nested call at 2:12" in call.stderr
    assert "stream.send(queue(x))" in json.loads(call.stdout)["patch"]
    assert file.read_text() == source


@pytest.mark.parametrize("ext,unit,prefix,suffix", [
    ("py", "call", "def display(x):\n    return ", "\n"),
    ("js", "call_expression", "function display(x) { return ", "; }\n"),
])
def test_teaching_from_the_working_copy_can_remove_a_call_in_an_argument(tmp_path, ext, unit, prefix, suffix):
    path = "module." + ext
    state = tmp_path / "learned"
    lesson = None
    for function, old, new in [("first", "(read(x))", "(x)"), ("next", "(show(data))", "(data)")]:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as world:
            before = prefix + function + old + suffix
            after = prefix + function + new + suffix
            answer = world.preview_working_edits(path, after, parent=before, unit=unit, lesson_id=lesson,
                                                 instruction=f"replace {old} by {new}")
            lesson, = answer["lesson_ids"]
            world.save(state)
    line = 2 if ext == "py" else 1
    column = len(prefix.splitlines()[-1]) + 1
    with closing(WorldAdapter.load(state)) as world:
        source = prefix + "send(pass_through(token))" + suffix
        result = world.preview_working_edits("other." + ext, source, target_sites=[f"{line}:{column}"],
                                             instruction="replace (pass_through(token)) by (token)")
        assert result["removed_occurrence"] == dict(unit=unit, line=line, column=column + len("send("))
        assert result["after"] == sha256((prefix + "send(token)" + suffix).encode()).hexdigest()
        protected = world.preview_working_edits("other." + ext, source, target_sites=[f"{line}:{column}"],
                                                instruction="replace (pass_through(token)) by (token)", keep_lines=[line])
        assert protected["status"] == "no_change" and not protected["patch"] and "removed_occurrence" not in protected


@pytest.mark.parametrize("destination", ["finish", "packet.last().finish"])
def test_conflicting_results_for_the_same_structure_do_not_support_removal(tmp_path, destination):
    with closing(WorldAdapter.load(nested_history(tmp_path, "py"))) as world:
        lesson, = world.s.nodes("BindingPractice")
        old = "packet.flush().end"
        parent = f"def third(x):\n    return {old}(x)\n"
        result = world.preview_working_edits("third.py", parent.replace(old, destination), parent=parent,
                                             instruction=f"change {old} into {destination}",
                                             lesson_id=lesson.value, unit="call")
        assert result["pattern"] == "supported"
        with pytest.raises(ValueError, match="syntax boundary"):
            world.preview_working_edits("fourth.py", "def process(x):\n    return device.start().copy(x)\n",
                                        target_sites=["2:12"], instruction="change device.start().copy into device.write")


@pytest.mark.parametrize("path,kind,first,second,source,outer", [
    ("tools.py", "function_definition", "def one(x):\n    return left(x)\n", "def two(x):\n    return right(x,x)\n",
     "def alpha(x):\n    def beta(y):\n        return load(y)\n    return load(x)\n", 4),
    ("tools.js", "function_declaration", "function one(x) { return left(x); }\n",
     "function two(x) { return right(x,x); }\n",
     "function alpha(x) {\n    function beta(y) {\n        return load(y);\n    }\n    return load(x);\n}\n", 5),
])
def test_a_named_outer_declaration_has_more_than_one_possible_reading(tmp_path, path, kind, first, second, source, outer):
    snapshots(tmp_path, path, first + second, second.replace("right", "warm") + first.replace("left", "cold"))
    state = tmp_path / "saved"
    lesson = None
    for name, old, new in [("one", "left", "cold"), ("two", "right", "warm")]:
        with closing(WorldAdapter.load(state) if lesson else WorldAdapter(seeds=())) as world:
            answer = world.learn_committed_edit(tmp_path, "HEAD", path, name, f"in {name} change {old} into {new}",
                                                infer_unit=True, lesson_id=lesson)
            if lesson:
                assert answer["word_roles"][0] == dict(index=1, inputs=[], outputs=[], subject=kind)
            lesson, = answer["lesson_ids"]
            world.save(state)

    with closing(WorldAdapter.load(state)) as world:
        def ask(name, text=source, sites=()):
            return world.preview_working_edits(path, text, instruction=f"in {name} change load into send",
                                               target_sites=sites)

        inside = dict(line=3, column=16)
        outside = dict(line=outer, column=12)
        for text in (source, source.replace("beta", "alpha")):
            either = ask("alpha", text)
            assert not either["patch"] and either["questions"][0]["candidates"] == [inside, outside]
        indirect = ask("alpha", source.replace("load(x)", "other(x)"))
        assert not indirect["patch"] and indirect["questions"][0]["candidates"] == [inside]
        comment = "// above\n" if path.endswith(".js") else "# above\n"
        for text in (source, comment + source):
            wanted = text.replace("load(y)", "send(y)")
            nested = ask("beta", text)
            assert nested["patch"] and nested["after"] == sha256(wanted.encode()).hexdigest()
            assert not ask("beta", wanted)["patch"]
        assert ask("alpha", sites=["3:16"])["patch"] == ask("beta")["patch"]
        assert not ask("beta", source.replace("beta", "other"), ["3:16"])["patch"]
        # An existing result can explain the request. Do not redirect
        # the same words to the last old spelling.
        again = ask("alpha", source.replace("load(y)", "send(y)"))
        assert not again["patch"]
        assert again["questions"][0] == dict(candidates=[outside], possible_results=[inside])
