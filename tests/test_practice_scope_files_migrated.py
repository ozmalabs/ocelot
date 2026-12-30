"""Find a repeated change in a declared scope, and review the whole snapshot."""
from contextlib import closing
import subprocess
import sys

import pytest

from domains.repository_snapshot import MAX_PRACTICE_FILES, tracked_paths
from evaluation.repository_coding.guided_ozma import cli, original
from substrate.world_adapter import WorldAdapter


@pytest.fixture
def world():
    with closing(WorldAdapter(seeds=())) as agent:
        yield agent


def test_tracked_pattern_reads_the_index_in_git_order_and_leaves_other_files_out(tmp_path):
    work = tmp_path / "project"
    files = {"lib/z.js": "x()\n", "lib/a.js": "y()\n", "lib/nest/x.js": "z()\n", "lib/util.py": "pass\n"}
    original(work, files)
    (work / "lib/untracked.js").write_text("extra()\n")
    (work / "lib/extra.js").write_text("staged()\n")
    subprocess.run(["git", "add", "lib/extra.js"], cwd=work, check=True)
    assert tracked_paths(work, "lib/*.js") == ["lib/a.js", "lib/extra.js", "lib/z.js"]
    assert tracked_paths(work, "lib/**/*.js") == ["lib/a.js", "lib/extra.js", "lib/nest/x.js", "lib/z.js"]
    assert tracked_paths(work, "lib/u?il.py") == ["lib/util.py"]
    for glob in ("", "../lib/*.js", "/lib/*.js", ".git/a", "lib//*.js", ":(exclude)lib", "lib/*.sh"):
        with pytest.raises(ValueError, match="--tracked"):
            tracked_paths(work, glob)
    with pytest.raises(ValueError, match="root"):
        tracked_paths(work / "lib", "*.py")
    (work / "lib/link.js").symlink_to("z.js")
    subprocess.run(["git", "add", "lib/link.js"], cwd=work, check=True)
    with pytest.raises(ValueError, match="link"):
        tracked_paths(work, "lib/*.js")


def test_the_whole_selection_must_fit_the_same_byte_budget(tmp_path, world):
    work = tmp_path / "project"
    too_many = {f"lib/{i}.py": "pass\n" for i in range(MAX_PRACTICE_FILES + 1)}
    original(work, too_many)
    with pytest.raises(ValueError, match="paths"):
        tracked_paths(work, "lib/*.py")
    with pytest.raises(ValueError, match="named files"):
        world.preview_working_files(too_many, parents=too_many)
    group = {f"lib/{i}.py": "pass\n" for i in range(17)}
    large = {name: "#" * (256 * 1024) for name in group}
    for sources, parents in [(large, group), (group, large)]:
        with pytest.raises(ValueError, match="4 MiB"):
            world.preview_working_files(sources, parents=parents)
    with pytest.raises(ValueError, match="16 named"):
        world.preview_working_files(group, check_files=lambda _: None)


def error(work, *args):
    proc = subprocess.run([sys.executable, "-m", "scripts.ocelot_code", "--root", work, *args],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 2 and not proc.stdout and "Traceback" not in proc.stderr
    return proc.stderr


def test_cli_scope_cannot_write_or_read_an_unlinked_replacement(tmp_path):
    work = tmp_path / "project"
    original(work, {"a.py": "pass\n", "b.py": "pass\n"})
    assert "--tracked needs" in error(work, "--tracked", "*.py", "--ticket", "read")
    assert "not allowed with" in error(work, "--tracked", "*.py", "--learn-edits", "--file", "a.py")
    assert "writes" in error(work, "--tracked", "*.py", "--learn-edits", "--apply")
    (work / "a.py").rename(work / "old.py")
    (work / "a.py").symlink_to("old.py")
    assert "unlinked" in error(work, "--tracked", "*.py", "--learn-edits")
    assert (work / "old.py").read_text() == "pass\n"


def teach(teacher):
    shown = {
        "one.sh": "find_path --start low -j 4 --mode fast\n",
        "two.sh": 'run "$APP" --start east -j 6 --mode quiet\n',
    }
    original(teacher, shown)
    for name, text in shown.items():
        (teacher / name).write_text(text.replace(" -j ", ' --step "$STEP" -j '))


def sources():
    # The only matches are separated by more than sixteen tracked paths.
    items = {f"work/{i:02d}.sh": "unrelated -j 5 --mode slow\n" for i in range(21)}
    items["work/01.sh"] = 'tool --start "$ROOT" -j 5 --mode slow\n'
    items["work/19.sh"] = 'tool --start left -j "$CPUS" --mode quick\n'
    items["work/20.sh"] = 'display --start right -j 7 --mode quick\n'
    return items


def test_expanding_a_pattern_and_naming_the_same_files_give_one_identical_question(tmp_path):
    teacher, taught = tmp_path / "demo", tmp_path / "taught"
    teach(teacher)
    lesson = cli(teacher, "--tracked", "*.sh", "--unit", "command/*", "--within",
                 "--learn-edits", "--save-session", taught)
    work, question = tmp_path / "project", tmp_path / "question"
    files = sources()
    original(work, files)
    (work / "work/copied.sh").write_text(files["work/19.sh"])
    options = ["--within", "--load-session", taught, "--recall-edits", lesson["lesson_ids"][0]]
    scope = ["--tracked", "work/*.sh"]
    review = cli(work, *scope, *options, "--save-session", question)
    given = cli(work, *[arg for name in files for arg in ("--file", name)], *options)
    assert review == given and not review["patch"] and len(review["files"]) == 21
    assert [s["path"] for s in review["scope_options"]["changes"]] == ["work/01.sh", "work/19.sh", "work/20.sh"]
    cmd = [*scope, "--load-session", question, "--answer-edit", str(review["request_id"]), "group-1"]
    # Untracked files stay out. Even an unrelated tracked file matters to the approval.
    plain = work / "work/03.sh"
    plain.write_text("changed\n")
    assert "same working" in error(work, *cmd)
    plain.write_text(files["work/03.sh"])
    allowed = cli(work, *cmd)
    assert allowed["changed"] == ["work/01.sh:1", "work/19.sh:1", "work/20.sh:1"]
    assert "--omit-site needs" in error(work, *scope, "--learn-edits", "--omit-site", "work/01.sh:1")
    assert "valid subset" in error(work, *cmd, "--omit-site", "work/03.sh:1")
    approved = cli(work, *cmd, "--omit-site", "work/01.sh:1", "--omit-site", "work/20.sh:1")
    assert approved["changed"] == ["work/19.sh:1"] and approved["answered_sites"] == approved["changed_sites"]
    assert all((work / name).read_text() == text for name, text in files.items())
    subprocess.run(["git", "add", "work/copied.sh"], cwd=work, check=True)
    assert "same working" in error(work, *cmd)


def sample(world):
    before = {"red.sh": "take a --start s -j 3 --mode east\n", "blue.sh": "take b --start n -j 8 --mode west\n"}
    after = {p: text.replace(" -j ", ' --step "$STEP" -j ') for p, text in before.items()}
    lesson = world.preview_working_files(after, parents=before, unit="command/*", within=True)
    return dict(lesson_id=lesson["lesson_ids"][0], within=True)


@pytest.mark.parametrize("omit", [
    ["work/01.sh:1:1", "work/01.sh:1"], ["work/19.sh:4"], ["1"], ["work/03.sh:1"],
    ["work/20.sh:1"], ["work/01.sh:1", "work/19.sh:1"],
])
def test_an_omission_must_name_a_distinct_member_and_leave_a_nonempty_subset(world, omit):
    files = sources()
    q = world.preview_working_files(files, **sample(world))
    assert [len(g["sites"]) for g in q["scope_options"]["groups"]] == [3, 2]
    with pytest.raises(ValueError, match="omitted|valid subset"):
        world.answer_working_files(files, q["request_id"], "group-2", omit_sites=omit)
    answer = world.answer_working_files(files, q["request_id"], "group-2", omit_sites=["work/19.sh:1"])
    assert answer["changed"] == ["work/01.sh:1"]
    assert answer["omitted_sites"] == [dict(path="work/19.sh", line=1, column=1)]


def test_omitting_two_sites_is_not_a_new_exception_or_a_second_ticket_to_use_the_group(world, tmp_path):
    files, args = sources(), sample(world)
    q = world.preview_working_files(files, **args)
    world.save(tmp_path / "asked")
    with closing(WorldAdapter.load(tmp_path / "asked")) as other:
        declined = ["work/01.sh:1", "work/20.sh:1"]
        answer = other.answer_working_files(files, q["request_id"], "group-1", omit_sites=declined)
        assert answer["changed"] == ["work/19.sh:1"] and not answer["kept"]
        assert answer["answered_sites"] == answer["changed_sites"] == [
            dict(path="work/19.sh", line=1, column=1)]
        assert "work/01.sh" not in answer["patch"] and "work/20.sh" not in answer["patch"]
        assert [r["path"] for r in answer["files"] if r["before"] != r["after"]] == ["work/19.sh"]
        assert len(other.s.nodes("BindingExample")) == 2
        with pytest.raises(ValueError, match="no longer current"):
            other.answer_working_files(files, q["request_id"], "group-1")
        again = other.preview_working_files(files, **args)
        assert again["scope_options"] == q["scope_options"]


def test_precise_columns_disambiguate_same_line_sites_for_instructed_edits(world):
    lesson = None
    for name, before, after in (("a", "1", "7"), ("b", "3", "9")):
        prefix = "def f():\n    return " if name == "b" else "x = "
        demo = world.preview_working_edits(f"{name}.py", f"{prefix}{after}\n", parent=f"{prefix}{before}\n",
                                           unit="integer", instruction=f"switch {before} to {after}", lesson_id=lesson)
        lesson, = demo["lesson_ids"]
    name, source = "c.py", "def f():\n    return (2, 2)\n"
    q = world.preview_working_edits(name, source, instruction="switch 2 to 5")
    with pytest.raises(ValueError, match="distinct eligible occurrence"):
        world.answer_working_edit(name, source, q["request_id"], "group-1", omit_sites=["2"])
    answer = world.answer_working_edit(name, source, q["request_id"], "group-1", omit_sites=["2:13"])
    assert "+    return (2, 5)" in answer["patch"]
    assert answer["omitted_sites"] == [dict(line=2, column=13)]


def test_no_omissions_with_an_old_question_or_a_different_kind_of_answer(world):
    from substrate_rs import NodeID

    files = sources()
    q = world.preview_working_files(files, **sample(world))
    number = q["request_id"]
    skip = ["work/01.sh:1"]
    with pytest.raises(ValueError, match="displayed group"):
        world.answer_working_files(files, number, "use", omit_sites=skip)
    question = world.s.node(NodeID(number))["attrs"]["question"]
    del question["can_omit"]
    world.s.set_attr(NodeID(number), "question", question)
    with pytest.raises(ValueError, match="does not support"):
        world.answer_working_files(files, number, "group-1", omit_sites=skip)
