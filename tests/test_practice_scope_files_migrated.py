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
    assert all((work / name).read_text() == text for name, text in files.items())
    subprocess.run(["git", "add", "work/copied.sh"], cwd=work, check=True)
    assert "same working" in error(work, *cmd)
