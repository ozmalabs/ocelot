"""I/O for explicitly trusted Node tests. No project installation or source discovery."""
from collections import Counter
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

from domains.repository_checks import corpus_id, isolated, sha
from domains.repository_snapshot import MAX_BYTES, MAX_PRACTICE_FILES


EXTENSIONS = (".js", ".mjs", ".cjs", ".ts", ".mts", ".cts")


def results(raw, status, folder, tests):
    """Read a complete Node JUnit report with stable names across temporary directories."""
    try:
        report = ET.fromstring(raw, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
    except ET.ParseError as error:
        raise ValueError("expected Node's JUnit test output") from error
    if report.tag != "testsuites" or report.find(".//skipped") is not None:
        raise ValueError("supply complete Node tests without skipped or todo cases")
    passed, failed, seen = [], [], set()
    counts = Counter()
    for row in report.iter("testcase"):
        file = Path(row.get("file", ""))
        name = row.get("name", "")
        # With no tests (including a module that failed to load),
        # node --test can report the file itself as a single case.
        if not file.is_relative_to(folder) or not name or Path(name).name == file.name:
            raise ValueError("use a Node version reporting file paths and supply named tests in each file")
        relative = file.relative_to(folder).as_posix()
        seen.add(relative)
        counts[relative, name] += 1
        key = f"{relative}::{name} #{counts[relative, name]}"
        failure = row.find("failure")
        if row.find("error") is not None or (failure is not None and failure.get("type") != "testCodeFailure"):
            raise ValueError("a Node check was interrupted or could not run")
        (failed if failure is not None else passed).append(key)
    # Node includes summary counters as direct comments. A parent test
    # with subtests may count as an extra pass without a testcase row.
    # Refuse reports for which we cannot account for every outcome.
    expected = {"tests": len(passed) + len(failed), "pass": len(passed), "fail": len(failed),
                "cancelled": 0, "skipped": 0, "todo": 0}
    comments = [(row.text or "").strip() for row in report if row.tag is ET.Comment]
    for name, value in expected.items():
        rows = [text for text in comments if text.startswith(name + " ")]
        if rows != [f"{name} {value}"]:
            raise ValueError("incomplete or unsupported Node test counts")
    if not seen or seen != set(tests) or status != int(bool(failed)):
        raise ValueError("Node did not finish all supplied test files")
    return dict(passed=sorted(passed), failed=sorted(failed))


def _tests(sources, paths):
    files, remaining = {}, MAX_BYTES
    roots = {name.split("/", 1)[0] for name in sources}
    for path in map(Path, paths):
        if (not path.name.endswith(EXTENSIONS) or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", path.name)
                or path.name in roots or path.name in files or path.is_symlink() or not path.is_file()):
            raise ValueError("supply distinct, regular trusted Node test files separate from the sources")
        with path.open("rb") as stream:
            data = stream.read(remaining + 1)
        remaining -= len(data)
        if remaining < 0 or b"\0" in data:
            raise ValueError("supply up to 4 MiB of UTF-8 Node tests")
        files[path.name] = data.decode("utf-8")
    if not 1 <= len(files) <= 128:
        raise ValueError("supply 1 to 128 Node test files")
    return files


def observer(sources, paths):
    """Measure a fresh, read-only snapshot of the supplied files on every call."""
    from domains.code_practice import source_files

    names = set(sources)
    tests = _tests(names, paths)
    suite = corpus_id(tests)
    node = shutil.which("node", path="/usr/bin:/usr/local/bin")
    if not node:
        raise ValueError("install Node under /usr to run these tests")

    def check(snapshot):
        if set(snapshot) != names or not all(key.endswith(EXTENSIONS) for key in snapshot):
            raise ValueError("supply the original Node source paths")
        source_files(snapshot, None, MAX_PRACTICE_FILES)
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryFile() as output:
            folder = Path(tmp).resolve()
            for key, text in {**snapshot, **tests}.items():
                path = folder / key
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(text.encode())
            try:
                command = [*isolated(folder), node, "--test", "--test-concurrency=1", "--test-reporter=junit", *tests]
                run = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=output,
                                     stderr=subprocess.DEVNULL, timeout=15)
            except subprocess.TimeoutExpired as error:
                raise ValueError("Node checks timed out") from error
            if output.tell() > 7 << 20:
                raise ValueError("Node report exceeds 7 MiB")
            output.seek(0)
            measured = results(output.read(), run.returncode, Path("/src"), tests)
        return dict(suite_sha256=suite, sources={key: sha(text.encode()) for key, text in snapshot.items()}, **measured)

    return check if len(names) != 1 else lambda path, text: check({path: text})
