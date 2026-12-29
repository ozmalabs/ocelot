"""Measure the first guided answer before the three published changes are opened."""
import argparse
from pathlib import Path
import subprocess
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import git
from .focus import materialize
from .presets import COMMAND, FILES, PARENT, READERS, REVISION, TESTS, check, fixture


PROBES = Path(__file__).with_name("preset_checks.py")
EXTRA = "controller/tests/test_options.py"


def apply(files, response, *, consumers=None):
    selected = {**{k: files[k] for k in (*FILES, *READERS)}, **(consumers or {})}
    revisions = response["revisions"]
    require(len(revisions) == len(selected) and {r["path"] for r in revisions} == set(selected), "unexpected scope")
    changes = {r["path"]: r["updated"] for r in revisions if "updated" in r}
    require(set(changes) == set(FILES), "the three changes must be made together")
    expected = {**selected, **changes}
    for row in revisions:
        name = row["path"]
        require(row["before"] == sha(selected[name].encode()) and row["after"] == sha(expected[name].encode()),
                "incorrect revision digest")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        materialize(root, selected)
        subprocess.run(["git", "apply", "--whitespace=error", "-"], input=response["patch"].encode(),
                       check=True, cwd=root, timeout=10)
        disk = {p.relative_to(root).as_posix(): p.read_bytes().decode() for p in root.rglob("*") if p.is_file()}
        require(disk == expected, "disk and proposed bytes differ")
    return {**files, **changes}


def assess(files, tests):
    before = check(files, "test_mesh_*.py")
    revised = {**files, TESTS: tests}
    public = check(revised)
    repeat = check(revised)
    extra = check({**revised, EXTRA: PROBES.read_text()}, "test_options.py")
    require([len(run["results"]) for run in [before, public, repeat, extra]] == [58, 23, 23, 17],
            "unexpected check inventory")
    return dict(compatibility=before, public=public, repeat=repeat, additional=extra)


def trial(repo, folder, output, command=COMMAND):
    files, tests = fixture(repo)
    engine = sha(coding._ENGINE.read_bytes())
    selected = {k: files[k] for k in (*FILES, *READERS)}
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    answer = coding.discover(ticket, selected, instructions=command)
    folder.mkdir(parents=True, exist_ok=True)
    raw = write(folder / "answer.json", answer)
    report = dict(schema="ocelot.behaviour.presets.proposal.v1", id=REVISION, parent=PARENT, ticket=ticket,
                  engine_sha256=engine, status=answer["status"], reason=answer["reason"],
                  command=command, instruction_bytes=len(command.encode()), git_inputs_sha256=corpus_id(selected),
                  guest_inputs_sha256=corpus_id(files), additional_sha256=sha(PROBES.read_bytes()),
                  answer_sha256=raw)
    if answer["status"] == "proposed":
        updated = apply(files, answer)
        repeated = coding.propose(command, {k: updated[k] for k in selected})
        report.update(patch_sha256=sha(answer["patch"].encode()), repeat_status=repeated["status"],
                      outputs={k: sha(updated[k].encode()) for k in FILES}, **assess(updated, tests))
    require(engine == sha(coding._ENGINE.read_bytes()), "editor changed during trial")
    return write(output, report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--folder", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(trial(args.siblings / "ozma", args.folder, args.output))
