"""Do the pinned Ozagia checks notice the omission of a reproduced file?"""
import argparse
import json
from pathlib import Path
import site
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from domains.repository_checks import isolated, sha
from .directory_history import digest, pages, read, version
from .repair.fixtures import write
from .run import require, unpack
from .working_files import apply


ROUTING = "tests/test_structural_intent_routing.py"
EDIT = "tests/test_json_edit.py"
STATIC = "src/ozagia/core/deep_review/analyzers/static.py"
EXERCISES = (
    ("ba41b2fc4d80959643e08b99b2216d0018dc3af2", ROUTING, "auto", ROUTING, 3),
    ("48c7471296d700f98d53b23e3bfa8416cde96baf", EDIT, "within", EDIT, 11),
    ("a12c50275205008c7ae0cb1ea72c9eee6736e28d", STATIC, "carry",
     "tests/test_deep_review_bounded_read.py::test_analyzers_disclose_files_over_read_cap", 1),
)

# An extra observation after the size check passed with both versions.
OBSERVE = '''
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from ozagia.core.deep_review.analyzers import static

with TemporaryDirectory() as temp:
    root = Path(temp).resolve()
    sample = root / "sample.py"
    sample.write_text("value = 1\\n")
    with patch.object(static, "_read_text", wraps=static._read_text) as read:
        static.analyze(root)
    assert read.call_count == 1 and read.call_args.args[0] == sample
    print(int(read.call_args.kwargs.get("root") == root))
'''


def confirm(item, replies, method, path, before, after):
    """Check all bytes from the page. Never run a patch from a report."""
    inputs = list(pages(item["inputs"]))
    i, = (j for j, page in enumerate(inputs) if path in page)
    page = inputs[i]
    require(page[path] == before and before != after, "wrong target")
    report = replies[method]
    if method == "carry":
        require(report["outcome"] == "answered" and report["index"] == i, "missing answer")
    require(len(report["pages"]) == len(inputs), "missing pages")
    patch = report["pages"][i]
    wanted = {p: sha((after if p == path else source).encode()) for p, source in page.items()}
    require(patch.get("after") == wanted, "wrong page")
    files = [dict(path=p, before=sha(text.encode()), after=wanted[p]) for p, text in page.items()]
    require(apply(page, dict(files=files, patch=patch["patch"])) == wanted, "wrong result")
    return dict(method=method, files=len(page), before=sha(before.encode()), after=wanted[path],
                patch=sha(patch["patch"].encode()))


def measure(tree, overlay, test, size, observe):
    with TemporaryDirectory() as output:
        root = Path(output)
        command = isolated(tree, overlay)
        command += ["--bind", output, "/output", "--setenv", "PYTHONPATH", "/src/src",
                    "--setenv", "PYTEST_DISABLE_PLUGIN_AUTOLOAD", "1", "--setenv", "OZAGIA_EVAL_LIVE", "0",
                    "--setenv", "OZMA_NO_LLM", "1", "--setenv", "OZMA_SEED_PERSIST_DISABLED", "1"]
        packages = Path(site.getusersitepackages())
        if packages.is_dir():
            command += ["--ro-bind", str(packages), "/packages", "--setenv", "PYTHONPATH", "/src/src:/packages"]
        command += ["python", "-B"]
        result = subprocess.run([*command, "-m", "pytest", "-q", "--tb=short", "-p", "no:cacheprovider",
                                 "--junitxml=/output/results.xml", test], capture_output=True, timeout=150)
        require(result.returncode in (0, 1), (result.stderr + result.stdout).decode(errors="replace")[-800:])
        cases = list(ElementTree.parse(root / "results.xml").iter("testcase"))
        require(len(cases) == size and not any(c.find("skipped") is not None or c.find("error") is not None
                                              for c in cases), "incomplete test run")
        failures = sorted(c.get("name") for c in cases if c.find("failure") is not None)
        require(bool(failures) == bool(result.returncode), "wrong exit status")
        data = dict(passed=len(cases) - len(failures), failures=failures)
        if observe:
            seen = subprocess.check_output([*command, "-c", OBSERVE], timeout=60).strip()
            require(seen in (b"0", b"1"), "unexpected observation")
            data["forwarded_root"] = seen == b"1"
        return data


def controls(repo, inputs, run, *, check):
    keys, tasks, seal = read(inputs / "keys.json"), read(inputs / "inputs.json"), read(run / "seal.json")
    require(digest(tasks) == seal["inputs"] and "initial" in seal, "expected a sealed answer run")
    rows = []
    for rev, path, method, test, count in EXERCISES:
        name, = (n for n, k in keys.items() if k["project"] == "ozagia" and k["id"] == rev
                 and k["part"] == "earlier" and path in k["goals"])
        raw, result = (inputs / name).read_bytes(), (run / name).read_bytes()
        require(sha(raw) == tasks[name] and sha(result) == seal["reports"][name], "changed input or result")
        before, after = version(repo, rev + "^", path), version(repo, rev, path)
        proof = confirm(json.loads(raw), json.loads(result), method, path, before, after)
        row = dict(revision=rev, path=path, group=name, **proof)
        rows.append(row)
        if check:
            with TemporaryDirectory() as temp:
                tree = Path(temp) / "tree"
                tree.mkdir()
                unpack(repo, tree, rev, ["pyproject.toml", "tests", "src"])
                require((tree / path).read_bytes() == after.encode(), "different archived source")
                old = tree.parent / "original"
                old.write_bytes(before.encode())
                row.update(test=test, omitted=measure(tree, (old, path), test, count, path == STATIC),
                           reproduced=measure(tree, None, test, count, path == STATIC))
    return dict(predictions=digest(seal), exercises=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("ozagia", "inputs", "answers", "report"):
        parser.add_argument(field, type=Path)
    parser.add_argument("--check", action="store_true", help="run the trusted pinned tests with Bubblewrap")
    args = parser.parse_args()
    print(write(args.report, controls(args.ozagia, args.inputs, args.answers, check=args.check)))
