"""Select sites using checks of a trusted Python module, then grade the resulting file."""
import argparse
from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from substrate.world_adapter import WorldAdapter

from . import binding_transfer as study
from .repeated_groups import END, FILE, PARENT, REVISION, START, check
from .repair.fixtures import write
from .run import environment, execute, require, unpack

# These checks see the package's discovery results. They have no access
# to the proposed diff, the historical revision or the evaluation suite.
SELECTION = '''
import pytest

from ozagia.core.rust_modules import _target_specs


@pytest.mark.parametrize("directory,filename,kind", [
    ("src/bin", "sample.rs", "bin"),
    ("tests", "smoke.rs", "test"),
    ("tests", "service/main.rs", "test"),
])
def test_registered_target(tmp_path, directory, filename, kind):
    package = tmp_path / "clients/demo"
    path = package / directory / filename
    path.parent.mkdir(parents=True)
    path.touch()
    manifest = package / "Cargo.toml"
    text = '[package]\\nname = "client"\\n'
    manifest.write_text(text)
    targets = _target_specs(manifest.relative_to(tmp_path).as_posix(), text, tmp_path)
    assert (kind, path.relative_to(tmp_path).as_posix()) in [(t.kind, t.root) for t in targets]
'''


def measure(repo, root, path, text, suite, total):
    require(path == FILE, "unexpected input path")
    root.mkdir()
    unpack(repo, root, PARENT, ["src/ozagia"])
    (root / path).write_text(text)
    (root / "test_selection.py").write_text(suite)
    env = environment(root)
    env.update(PYTHONPATH=str(root / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", OZAGIA_HOME=str(root / "state"))
    xml = root / "tests.xml"
    status, log = execute(root, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                      "--tb=short", "--junitxml", str(xml), "test_selection.py"], allow_failure=True)
    results = list(ElementTree.parse(xml).iter("testcase"))
    require(status in (0, 1) and len(results) == total and not any(t.find("error") is not None
            or t.find("skipped") is not None for t in results), log[-1000:])
    passed = [t.get("name") for t in results if t.find("failure") is None]
    failed = [t.get("name") for t in results if t.find("failure") is not None]
    require(bool(status) == bool(failed), log[-1000:])
    return dict(sources={path: study.sha(text.encode())}, suite_sha256=study.sha((PARENT + suite).encode()),
                passed=passed, failed=failed)


def exercise(repo, root, *, weak):
    parent = study.version(repo, PARENT, FILE)
    require(parent.count(START) == 2, "changed working input")
    text = parent.replace(START, END)
    with closing(WorldAdapter(seeds=())) as world:
        teacher = world.preview_working_edits(FILE, text, parent=parent, within=True)
        lesson, = teacher["lesson_ids"]
        require(not teacher["patch"] and len(teacher["given_sites"]) == 2, "unexpected demonstration")
        world.save(root / "saved")
    calls = []
    suite = "".join(line for line in SELECTION.splitlines(True) if not weak or "service/main.rs" not in line)

    def checker(path, source):
        result = measure(repo, root / f"trial-{len(calls)}", path, source, suite, 2 if weak else 3)
        calls.append(result)
        return result

    opts = dict(lesson_id=lesson, within=True)
    with closing(WorldAdapter.load(root / "saved")) as restored:
        before = restored.preview_working_edits(FILE, text, **opts)
        selected = restored.preview_working_edits(FILE, text, checker=checker, **opts)
        after = restored.preview_working_edits(FILE, text, **opts)
        require(not before["patch"] and not after["patch"] and before["windows"] == after["windows"],
                "measurement granted implicit approval")
        restored.save(root / "measured")
    with closing(WorldAdapter.load(root / "measured")) as later:
        window = before["windows"][0]
        site = f"{window['line']}:{window['column']}"
        question = later.preview_working_edits(FILE, text, **opts, target_sites=[site])
        require(not question["patch"] and question["questions"][0].get("trial"), "accepted a test result as an example")
    actual = study.apply(dict(path=FILE, working=text), selected)
    # The reference file, pinned module tests and nested cases are
    # available only to this grader, after selection is complete.
    target = study.version(repo, REVISION, FILE)
    return dict(revision=REVISION, parent=PARENT, file=FILE, examples=len(teacher["given_sites"]),
                unit=teacher["unit"], original=before["windows"], changed=selected["changed_sites"],
                checks=selected["checks"], calls=len(calls), exact=actual == target,
                evaluation=check(repo, root / "grade", actual))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", required=True, help="run the trusted pinned Python module")
    args = parser.parse_args()
    results = {}
    for name in ("weak", "full"):
        with TemporaryDirectory() as tmp:
            results[name] = exercise(args.ozagia, Path(tmp), weak=name == "weak")
    print(write(args.report, results))


if __name__ == "__main__":
    main()
