"""Reproduce one known SDK test rename with a new local-name lesson and explicit review."""
import argparse
from contextlib import closing
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from .repair.fixtures import write
from .run import require
from .transfer.inputs import git, version

REVISION = "bd867c969449abc91d1b55bba915e287b2156192"
PARENT = "05ebf951180f7b2a18e675c0b0fb3ca76ee49441"
FILE = "conformance/suites/core/test_schema_migrations.py"
OLD = "test_pin_only_directory_residual_is_rejected_by_old_and_current_readers"
NEW = "test_directory_residual_accepted_by_old_and_current_rejected_by_downstream_pin"


def teach(world):
    lesson = None
    for name, old, new in [("Stock", "test_length", "test_count"), ("Rates", "test_cost", "test_total")]:
        def source(label):
            return f"class {name}:\n    def {label}(self):\n        pass\n"
        reply = world.preview_working_edits("demo.py", source(new), parent=source(old), lesson_id=lesson,
                                            unit="function_definition.name", instruction=f"rename {old} as {new}")
        lesson, = reply["lesson_ids"]
    require(reply["pattern"] == "supported", "lesson not learned")


def check(repo, path, old, new):
    subprocess.run(["git", "clone", "--quiet", "--local", "--no-hardlinks", "--no-checkout", str(repo), str(path)],
                   timeout=60, check=True)
    git(path, "checkout", "--quiet", "--detach", PARENT)
    require((path / FILE).read_bytes() == old.encode(), "checkout differs")
    results = {}
    for label, source, name in (("parent", old, OLD), ("proposed", new, NEW)):
        (path / FILE).write_bytes(source.encode())
        proc = subprocess.run([sys.executable, "-I", "-B", FILE, "-v"], cwd=path,
                              check=True, capture_output=True, timeout=60, text=True)
        tested = re.findall(r"^(test_\w+) .* \.\.\. ok$", proc.stderr, re.M)
        require(len(tested) == 4 and name in tested, "missing a test method")
        results[label] = tested
    require(git(path, "diff", "--name-only", PARENT).splitlines() == [FILE], "unexpected paths")
    require(not git(path, "diff", "--no-ext-diff", "--no-textconv", REVISION), "trees differ")
    return results


def run(sdk, execute):
    require(git(sdk, "rev-parse", REVISION + "^").strip() == PARENT, "parent changed")
    source = version(sdk, PARENT, FILE)
    words = f"rename {OLD} as {NEW}"
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        with closing(WorldAdapter(seeds=())) as agent:
            teach(agent)
            agent.save(folder / "first")
        with closing(WorldAdapter.load(folder / "first")) as reviewer:
            offer = reviewer.preview_working_edits(FILE, source, instruction=words)
            require(not offer["patch"], "unapproved rename")
            options = offer.get("scope_options", {})
            if not options.get("rename"):
                return dict(status="withheld", revision=REVISION)
            require(options["changes"] == [dict(line=59, column=9, before=OLD, use=NEW)], "incorrect question")
            reviewer.save(folder / "pending")
        with closing(WorldAdapter.load(folder / "pending")) as agent:
            accepted = agent.answer_working_edit(FILE, source, offer["request_id"], "use")
            actual = study.apply(dict(path=FILE, working=source), accepted)
            again = agent.preview_working_edits(FILE, actual, instruction=words)
            require(not again["patch"] and not again.get("scope_options"), "repeated proposal")
            for other in (f"x.{OLD}()\n", f"x.{NEW}()\n", f"# {OLD}\n", f"def {NEW}(): pass\n"):
                conflict = agent.preview_working_files({FILE: source, "extra.py": other}, instruction=words)
                require(not conflict["patch"] and not conflict.get("scope_options"), "conflicting use ignored")
        target = version(sdk, REVISION, FILE)
        require(actual == target and actual != source, "file mismatch")
        require(git(sdk, "diff", "--name-only", PARENT, REVISION).splitlines() == [FILE], "other edits needed")
        result = dict(revision=REVISION, parent=PARENT, path=FILE, status="exact", before=accepted["before"],
                      after=accepted["after"], unit=offer["unit"], controls=5, request=words, option=options,
                      examples=2, approvals=1)
        if execute:
            result["checks"] = check(sdk, folder / "check", source, actual)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="execute the pinned SDK tests in a local copy")
    args = parser.parse_args()
    print(write(args.output, run(args.sdk.resolve(), args.check)))
