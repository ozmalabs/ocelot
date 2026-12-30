"""A repeated short field can have several different uses in the same file."""
from contextlib import closing
import subprocess
import sys

import pytest
from substrate_rs import NodeID

from domains import binding_transfer, repository_snapshot
from evaluation.repository_coding.binding_transfer import apply
from evaluation.repository_coding.guided_ozma import cli, original
from scripts.ocelot_code import source_path
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def show(world, *, left="a", right="42", token="--fill", reverse=False, within=True):
    # None of the new values, variable names or filenames occurs in either example.
    before = {"a.sh": "limit 30 'tool' --from a -f 42 --limit 7\n",
              "b.sh": f'limit 33 "$TOOL" --from {left} -f {right} --limit 9\n'}
    if reverse:
        before = dict(reversed(list(before.items())))
    after = {p: s.replace(" -f ", f' {token} "${{VALUE:-safe}}" -f ') for p, s in before.items()}
    shown = world.preview_working_files(after, parents=before, unit="command/*" if within else None, within=within)
    assert not shown["patch"]
    return dict(lesson_id=shown["lesson_ids"][0], within=within)


def sample(world, reverse=False, *, within=True):
    return show(world, left="b", right="30", reverse=reverse, within=within)


SOURCE = '''# --from a -f 42 --limit
install -f one two
echo "tool --from x -f y --limit"
run "$APP" \\
    --from north -f "$COUNT" --limit 4
'''
END = SOURCE.replace(' -f "$COUNT"', ' --fill "${VALUE:-safe}" -f "$COUNT"')
NESTED = "limit 2 'job' --from 'east west' -f $(size -n 3) --limit 5\n"


@pytest.mark.parametrize("reverse", [False, True])
def test_two_sides_vary_but_their_outer_neighbours_support_one_group_review(world, tmp_path, reverse):
    steps = sample(world, reverse)
    code = {"x.sh": SOURCE, "sub/y.bash": NESTED}
    offer = world.preview_working_files(code, **steps)
    assert offer["status"] == "needs_clarification" and not offer["patch"]
    options = offer["scope_options"]
    assert [q["first"] for q in offer["windows"]] == [5, 1]
    assert [s["line"] for s in options["groups"][0]["sites"]] == [4, 1]
    assert all('--fill "${VALUE:-safe}" -f' in change["use"] for change in options["changes"])
    world.save(tmp_path / "review")
    with closing(WorldAdapter.load(tmp_path / "review")) as fresh:
        answer = fresh.answer_working_files(code, offer["request_id"], "group-1")
        assert answer["changed"] == ["x.sh:4", "sub/y.bash:1"] and len(answer["windows"]) == 2
        assert '+    --from north --fill "${VALUE:-safe}" -f "$COUNT" --limit 4' in answer["patch"]
        assert ' --fill "${VALUE:-safe}" -f $(size -n 3)' in answer["patch"]
        assert len(fresh.s.nodes("BindingExample")) == 2
        with pytest.raises(ValueError, match="no longer current"):
            fresh.answer_working_files(code, offer["request_id"], "group-1")
        asked = fresh.preview_working_files(code, **steps)
        assert not asked["patch"] and asked["scope_options"] == options


@pytest.mark.parametrize("fault", ["contents", "additional", "different_site", "old_lesson", "neighbours",
                                   "cue", "question", "choice", "different_group"])
def test_review_rechecks_documents_examples_and_proposals(world, fault):
    options = sample(world)
    code = {"run.sh": SOURCE, "other.sh": NESTED}
    asked = world.preview_working_files(code, **options)
    number = asked["request_id"]
    example = world.s.nodes("BindingExample")[0]
    if fault == "contents":
        code["run.sh"] = SOURCE.replace("COUNT", "OTHER")
    if fault == "additional":
        code["third.sh"] = NESTED
    if fault == "different_site":
        code["other.sh"] = "# offset\n" + NESTED
    if fault == "old_lesson":
        assert binding_transfer.withdraw(world, NodeID(options["lesson_id"]), example)
    if fault == "neighbours":
        world.s.set_attr(example, "neighbours", None)
    if fault in ("cue", "question"):
        q = world.s.node(NodeID(number))["attrs"]["question"]
        if fault == "cue":
            q["cue"] = None
        else:
            q["site_sets"][0]["covers"] = [0]
        world.s.set_attr(NodeID(number), "question", q)
    choice = {"choice": "use", "different_group": "group-99"}.get(fault, "group-1")
    with pytest.raises(ValueError, match="same working|no longer current"):
        world.answer_working_files(code, number, choice)


@pytest.mark.parametrize("code", [
    END, "install -f one two", "tool --from north -f 40 --status 4", "tool --src north -f 40 --limit 4",
    "run 'tool' --from a -f x", "run 'tool' -f a --limit 5",
    "run 'tool' --from a b -f 40 --limit 5", "run 'tool' --from a -f b x --limit 4",
    "run 'tool' --from a '-f' b --limit 4", 'echo "tool --from u -f v --limit 9"',
    "cat <<'EOF'\ntool --from u -f v --limit 0\nEOF", "# tool --from u -f v --limit 0",
    "run 'tool' --fill custom --from a -f 5 --limit 30", "run 'tool' --from a -f 5 --limit 30 --fill custom",
    "run 'tool' --from a -f 5 --limit 30 --from b -f 6 --limit 40",
    "run 'tool' --from a -f 5 --limit 30 -f 6",
])
def test_wrong_or_duplicate_context_cannot_authorise_an_extra_argument(world, code):
    review = world.preview_working_edits("work.sh", code + "\n", **sample(world))
    assert not review.get("scope_options") and not review["patch"]


def test_an_unfamiliar_python_list_keeps_an_entire_call_between_stable_strings(world):
    before = {name + ".py": f'def item_{name}():\n    data = ["begin", "{name}", "mark", "{i}", "end"]\n'
              for i, name in enumerate(("red", "blue"))}
    after = {p: s.replace('"mark"', '"fill", "mark"') for p, s in before.items()}
    taught = world.preview_working_files(after, parents=before, unit="list/*", within=True)
    args = dict(lesson_id=taught["lesson_ids"][0], within=True)
    source = 'line = ["begin", factory("lot", n), "mark", "3", "end"]\n'
    q = world.preview_working_edits("new.py", source, **args)
    assert not q["patch"] and q["scope_options"]["groups"][0]["choice"] == "group-1"
    result = world.answer_working_edit("new.py", source, q["request_id"], "group-1")
    assert apply(dict(working=source, path="new.py"), result) == source.replace('"mark"', '"fill", "mark"')
    for altered in (source.replace("begin", "else"), source.replace("end", "else"), source.replace("n)", "n), n")):
        question = world.preview_working_edits("new.py", altered, **args)
        assert not question.get("scope_options") and not question["patch"]


@pytest.mark.parametrize("left,right", [("a", "42"), ("a", "30"), ("b", "42")])
@pytest.mark.parametrize("within", [False, True])
def test_independent_changes_are_needed_on_both_sides(world, left, right, within):
    query = show(world, left=left, right=right, within=within)
    result = world.preview_working_edits("later.sh", NESTED, **query)
    assert not result.get("scope_options") and not result["patch"]


@pytest.mark.parametrize("within", [False, True])
def test_an_unchanged_short_word_cannot_authorise_unrelated_commands(world, within):
    options = sample(world, within=within)
    inputs = (SOURCE + NESTED +
              "cat <<'END'\ntool --from a -f - --limit 4\nEND\n"
              "tool --from a -f 10 --limit 9 --fill manual\n"
              "tool --src a -f 30 --limit 4\n"
              "tool --from a -f 30 --status 4\n")
    q = world.preview_working_edits("source.bash", inputs, **options)
    assert not q["patch"] and len(q["scope_options"]["changes"]) == 2
    assert q["scope_options"]["fixed"] == ["--from ", " -f ", " --limit"]
    answer = world.answer_working_edit("source.bash", inputs, q["request_id"], "group-1")
    actual = apply(dict(path="source.bash", working=inputs), answer)
    expected = inputs.replace(SOURCE, END).replace(" -f $(", ' --fill "${VALUE:-safe}" -f $(')
    assert actual == expected
    again = world.preview_working_edits("source.bash", actual, **options)
    assert not again["patch"] and not again["questions"]


@pytest.mark.parametrize("within", [False, True])
def test_local_evidence_does_not_decide_what_a_different_command_means(world, within):
    row = "job --from n -f 7 --limit 8\n"
    src = row + "echo " + row + row.replace("n -f", "m -f")
    q = world.preview_working_edits("x.sh", src, **sample(world, within=within))
    assert q["status"] == "needs_clarification" and not q["patch"]
    choices = q["scope_options"]["groups"]
    assert len(choices[0]["sites"]) == 3
    chosen, = [g["choice"] for g in choices if [s["line"] for s in g["sites"]] == [1, 3]]
    answer = world.answer_working_edit("x.sh", src, q["request_id"], chosen)
    assert answer["changed"] == [1, 3]
    assert apply(dict(path="x.sh", working=src), answer).splitlines()[1] == "echo " + row.strip()


def test_teaching_an_exception_revokes_the_offer_and_protects_a_partial_match(world):
    options = sample(world, within=False)
    echo = "echo tool --from new -f 2 --limit 4\n"
    shown = world.preview_working_edits("x.sh", echo, **options)
    assert shown["scope_options"]
    kept = world.preview_working_edits("x.sh", echo, keep_lines=[1], **options)
    assert kept["status"] == "no_change"
    with pytest.raises(ValueError, match="no longer current"):
        world.answer_working_edit("x.sh", echo, shown["request_id"], "group-1")
    new = world.preview_working_edits("y.sh", echo.replace("new", "west"), **options)
    assert not new["patch"] and not new.get("scope_options")
    assert new["questions"] == [{"line": 1, "exception": "partial_match"}]


def test_malformed_input_is_rejected_before_supplying_an_example(world):
    with pytest.raises(ValueError, match="cannot parse the bash"):
        world.preview_working_edits("x.sh", 'if true; then echo "end"\n', parent="echo start\n")
    assert not world.s.nodes("BindingExample")


def test_only_named_practice_files_gain_a_shell_reader(tmp_path):
    work = tmp_path / "workspace"
    original(work, {"go.sh": "echo old\n", "more.bash": "echo more\n", "f.py": "a = 1\n"})
    files = ["go.sh", "more.bash"]
    for kwargs in ({}, {"include_html": True}, {"practice": True}):
        _, sources, _ = repository_snapshot.read_commit(work, **kwargs)
        assert list(sources) == ["f.py"]
    with pytest.raises(ValueError, match="no eligible sources"):
        repository_snapshot.read_commit(work, files=files)
    _, sources, _ = repository_snapshot.read_commit(work, files=files, practice=True)
    assert sources == {"go.sh": "echo old\n", "more.bash": "echo more\n"}
    assert source_path(work, "go.sh", practice=True) == work / "go.sh"
    with pytest.raises(ValueError, match="relative source path"):
        source_path(work, "go.sh")
    (work / "link.sh").symlink_to("go.sh")
    for path in ("link.sh", ".git/go.sh", ".ozagia/more.bash", "../go.sh"):
        with pytest.raises(ValueError):
            source_path(work, path, practice=True)


def test_cli_can_review_across_sessions_but_never_executes_a_shell_file(tmp_path):
    work, state, review = (tmp_path / name for name in ("tree", "lesson", "question"))
    sentinel = tmp_path / "unwanted"
    intro = f"printf '%s' launched > '{sentinel}'\n"
    a, b = "run --from a -f 42 --limit 7\n", 'run "$TOOL" --from b -f 30 --limit 9\n'
    teacher = work / "go.sh"
    original(work, {"go.sh": intro + a + b, "other.bash": intro + NESTED})
    teacher.write_text(intro + (a + b).replace(" -f ", ' --fill "$X" -f '))
    t = cli(work, "--file", "go.sh", "--learn-edits", "--unit", "command/*", "--within", "--save-session", state)
    lesson, = t["lesson_ids"]
    q = cli(work, "--file", "other.bash", "--load-session", state, "--recall-edits", lesson,
            "--within", "--save-session", review)
    assert not q["patch"] and q["scope_options"]
    answer = cli(work, "--file", "other.bash", "--load-session", review,
                 "--answer-edit", q["request_id"], "group-1")
    assert answer["changed"] == [2] and ' --fill "$X" -f $(size' in answer["patch"]
    test = work / "test.py"
    test.write_text(f"open({str(sentinel)!r}, 'w').close()\n")
    cmd = [sys.executable, "-m", "scripts.ocelot_code", "--root", work, "--file", "other.bash",
           "--load-session", state, "--recall-edits", str(lesson), "--within"]
    pending = subprocess.run([*cmd, "--save-session", tmp_path / "shown"], text=True,
                             capture_output=True, timeout=60)
    assert pending.returncode == 2 and not pending.stdout
    assert "'--from ' [one item] ' -f ' [one item] ' --limit'" in pending.stderr
    assert " group-1 for one preview" in pending.stderr and "--target-site" not in pending.stderr
    for option in (["--test-edits", test], ["--apply"]):
        outcome = subprocess.run([*cmd, *option], text=True, capture_output=True, timeout=60)
        assert outcome.returncode and "Traceback" not in outcome.stderr
        if option[0] == "--test-edits":
            assert "Python source files" in outcome.stderr
    assert (work / "other.bash").read_text() == intro + NESTED
    assert not sentinel.exists()


def test_whole_commands_with_different_widths_also_check_both_neighbours(world):
    before = {"job.sh": 'take x --from a -f 24 --limit 4 >>out || exit 1\n'
                        'take x y --from b -f 30 --limit 6 >>out || exit 1\n'}
    after = {p: s.replace(" -f ", " --add z -f ") for p, s in before.items()}
    taught = world.preview_working_files(after, parents=before, unit="command")
    rows = ("take w --from c -f 42 --limit 8", "install -f 42 file", "take --from c -f 42 --to 8",
            "take --from c -f 42 --limit 8 --add old", "take --from a --add old -f 42 --limit 8")
    src = "".join(row + " >>out || exit 1\n" for row in rows)
    q = world.preview_working_edits("job.sh", src, lesson_id=taught["lesson_ids"][0])
    assert not q["patch"] and len(q["scope_options"]["changes"]) == 1
    answer = world.answer_working_edit("job.sh", src, q["request_id"], "group-1")
    assert answer["changed"] == [1]
    assert apply(dict(path="job.sh", working=src), answer) == src.replace(" -f ", " --add z -f ", 1)


def reading(label, start, end, finish="next", *, replacement=False):
    front = [label, "from", *start]
    rear = [*end, finish, "stamp"]

    def row(inner):
        words = front + inner + rear
        i, j = len(front), len(front) + len(inner)
        groups = [(0, len(words), "log"), (0, 1, "kind"), (1, 2, "field"), (2, i, "value")]
        groups += [(n, n + 1, "field") for n in range(i, j)]
        groups += [(j, j + len(end), "value"), (len(words) - 2, len(words) - 1, "field"),
                   (len(words) - 1, len(words), "stamp")]
        return [("word", v) for v in words], groups

    before, groups = row(["until"])
    after, revised = row(["checked", "through" if replacement else "until"])
    return dict(before=before, after=after, groups=groups, result_groups=revised)


@pytest.mark.parametrize("replace,finish", [(False, "next"), (False, "other"), (True, "next")])
def test_two_variable_readings_transfer_to_an_unfamiliar_log_only_for_a_pure_insertion(world, replace, finish):
    lesson = binding_transfer.practice(world, unit="log")
    for site, a, b in [("first", 1, 3), ("second", 2, 6)]:
        binding_transfer.observe(world, lesson, **reading(site, [a], [b], replacement=replace),
                                 context=("home",), site=site, source=site, isolate=True)
    log = reading("third", [12, 34], [20, 17], finish)
    args = dict(groups=[log["groups"]], contexts=[("away",)], within=True)
    asked = binding_transfer.request(world, lesson, [log["before"]], **args)
    q = world.s.node(asked)["attrs"]
    assert not q["predictions"]
    if replace or finish != "next":
        assert not q["question"]
        if replace:
            assert q["uncertain"][0]["roles"] == ["home"]
        return
    assert q["question"]["site_sets"] == [dict(choice="group-1", covers=[0])]
    answer = binding_transfer.request(world, lesson, [log["before"]], **args, answer_to=asked, choice="group-1")
    assert world.s.node(answer)["attrs"]["predictions"] == [dict(index=0, output=log["after"])]
