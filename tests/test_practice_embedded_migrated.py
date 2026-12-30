"""The same practice can read a literal section, with positions in its host."""
from contextlib import closing

import pytest

from domains.code_practice import _literal_body
from evaluation.repository_coding.binding_transfer import apply
from evaluation.repository_coding.guided_ozma import cli, original
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def script(body, mark="DATA", quote="'"):
    return ("# a multibyte prefix π\ncat <<'HELP'\nhello\nHELP\n"
            f"reader <<{quote}{mark}{quote}\n{body}{mark}\nprintf 'ok\\n'\n")


PYTHON = ("DATA", "python")


@pytest.mark.parametrize("text", [
    script("x = 1\n", "OTHER"), script("x = 1\n") * 2, script("x = 1\n", quote=""),
    script("x = 1\n").replace("<<'DATA'", "<<-'DATA'"), script("\n"),
    script("x = 1\n").replace("<<'DATA'", "<<'DATA' | cat"),
    "cat <<'DATA'\nx = 1\n", "cat <<'DATA'\nx = 1\nDATA extra\n",
])
def test_unavailable_ambiguous_and_non_literal_sections_are_refused(text):
    with pytest.raises(ValueError):
        _literal_body(text, "DATA", "sample")


@pytest.mark.parametrize("spec", [[], ["bad mark", "python"], ["DATA", "unknown"], "xx", (None, "python")])
def test_require_an_explicit_delimiter_and_grammar(world, spec):
    with pytest.raises(ValueError, match="delimiter"):
        world.preview_working_edits("x.sh", script("a()\n"), parent=script("b()\n"), heredoc=spec)


def test_keep_the_host_and_the_inner_grammar_intact(world):
    src = script("old()\n")
    for other, message in [
        (src.replace("hello", "welcome"), "outside"),
        (src.replace("old()", "if True:"), "symbol|parse"),
        (src.replace("old()", "new(\n"), "parse"),
        (src.replace("old()", "DATA\necho extra"), "outside|parse|delimiter"),
    ]:
        with pytest.raises(ValueError, match=message):
            world.preview_working_edits("run.sh", other, parent=src, heredoc=PYTHON)
    with pytest.raises(ValueError, match="Bash"):
        world.preview_working_edits("run.py", src, parent=src, heredoc=PYTHON)
    with pytest.raises(ValueError, match="explicit"):
        world.preview_working_edits("run.sh", src, parent=src, heredoc=PYTHON, unit="auto")


@pytest.mark.parametrize("prefix", ["", "x = 1\n"])
def test_a_learned_replacement_cannot_become_a_delimiter(world, prefix):
    parents = {p: prefix + "trigger()\n" for p in ["a.py", "b.py"]}
    lesson = world.preview_working_files({p: prefix + "DATA\n" for p in parents}, parents=parents)
    key, = lesson["lesson_ids"]
    body = parents["a.py"]
    ordinary = world.preview_working_edits("file.py", body, lesson_id=key)
    assert apply(dict(working=body, path="file.py"), ordinary) == prefix + "DATA\n"
    with pytest.raises(ValueError, match="literal body|delimiter"):
        world.preview_working_edits("run.sh", script(body), lesson_id=key, heredoc=PYTHON)
    with pytest.raises(ValueError, match="no execution"):
        world.preview_working_edits("run.sh", script(body), heredoc=PYTHON, lesson_id=key, checker=lambda *_: pytest.fail())


def test_a_line_question_after_restart_still_refers_to_the_original_script(world, tmp_path):
    body = "def main():\n" + "    (api\n     .read(\n         data))\n" * 3
    src = script(body, quote='"')
    working = src.replace(".read(", ".fetch(", 1)
    question = world.preview_working_edits("run.sh", working, parent=src, heredoc=PYTHON)
    sites = [i for i, line in enumerate(src.splitlines(), 1) if ".read(" in line]
    assert question["given"] == sites[:1] and question["questions"][0]["line"] == sites[1]
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as other:
        number = question["request_id"]
        for changed in (working.replace("hello", "hi"), working.replace("DATA", "OTHER"),
                        working.replace("ok", "done"), working.replace("data", "saved")):
            with pytest.raises(ValueError, match="changed|current|same|match"):
                other.answer_working_edit("run.sh", changed, number, "use")
        answer = other.answer_working_edit("run.sh", working, number, "use")
        assert tuple(answer["heredoc"]) == PYTHON
        assert answer["changed"] == sites[1:]
        assert apply(dict(working=working, path="run.sh"), answer) == src.replace(".read(", ".fetch(")


@pytest.mark.parametrize("choice", ["opened", "done"])
def test_the_same_javascript_section_obeys_different_teaching_after_restart(tmp_path, choice):
    work = tmp_path / "example"
    template = "const x = {\n  text: '@',\n  ready: true,\n};\n"
    src = script(template.replace("@", "café"), "BLOCK")
    parents = {name + ".js": template.replace("@", name) for name in ("left", "right")}
    path = "run.bash"
    original(work, {**parents, path: src})

    def update(s):
        return s.replace("ready: true,", f"ready: true,\n  {choice}: false,")

    for p, text in parents.items():
        (work / p).write_text(update(text))
    saved = tmp_path / "lesson"
    taught = cli(work, "--file", "left.js", "--file", "right.js", "--within", "--unit", "object/*",
                 "--learn-edits", "--save-session", saved)
    args = ("--file", path, "--heredoc", "BLOCK", "javascript", "--within", "--load-session", saved,
            "--recall-edits", taught["lesson_ids"][0])
    initial = cli(work, *args)
    assert not initial["patch"] and initial["windows"] == [dict(line=6, column=11, first=8, last=8)]
    result = cli(work, *args, "--target-site", "6:11")
    assert result["heredoc"] == ["BLOCK", "javascript"] and result["changed"] == [6]
    assert (work / path).read_bytes() == src.encode()
    proposed = apply(dict(working=src, path=path), result)
    assert proposed == update(src)
    (work / path).write_bytes(proposed.encode())
    again = cli(work, *args)
    assert not again["patch"] and again["status"] == "no_change"


def test_instructed_edits_keep_host_offsets_across_files_and_an_omitted_site(world):
    lesson = None
    for name, before, after in (("a", "1", "7"), ("b", "3", "9")):
        prefix = "def f():\n    return " if name == "b" else "x = "
        demo = world.preview_working_edits(f"{name}.py", f"{prefix}{after}\n", parent=f"{prefix}{before}\n",
                                           unit="integer", instruction=f"switch {before} to {after}", lesson_id=lesson)
        lesson, = demo["lesson_ids"]
    a, b = "a.sh", "lib/b.bash"
    text = "def f():\n    return ('é', 2, 2)\n"
    first = len(text.splitlines()[1].split("2", 1)[0].encode()) + 1
    sources = {a: script(text), b: "# intro\n" + script(text)}
    q = world.preview_working_files(sources, instruction="switch 2 to 5", heredoc=PYTHON)
    sites = q["scope_options"]["groups"][0]["sites"]
    assert [(s["path"], s["line"], s["column"]) for s in sites] == [
        (a, 7, first), (a, 7, first + 3), (b, 8, first), (b, 8, first + 3)]
    reply = world.answer_working_files(sources, q["request_id"], "group-1", omit_sites=[f"{b}:8:{first}"])
    assert reply["heredoc"] == PYTHON
    assert reply["omitted_sites"] == [dict(path=b, line=8, column=first)]
    assert "+    return ('é', 5, 5)" in reply["patch"] and "+    return ('é', 2, 5)" in reply["patch"]
