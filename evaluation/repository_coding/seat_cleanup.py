"""Replay two reviewed instructions on the historical Ozma seat lifecycle test."""
import argparse
import json
from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree

from substrate.world_adapter import WorldAdapter
from .binding_transfer import apply
from .declaration_review import teach as teach_names
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, git, version

REVISION = "7e0c325f50822b5495388cfb7dd55c14ae8af0bc"
PARENT = "503508f6eb0bcb26facfa575f5cc44c622582b75"
# Before event creation was deferred until start(). The test file was identical.
PREVIOUS = "daf3ebf3647cf7683c527c38b0c5be8ebccbd4f8"
FILE = "tests/multiseat/test_seat.py"
OLD = "test_stop_cleans_up_runner"
NEW = "test_stop_cleans_up_http_server"
TOPIC = f"rename {OLD} as {NEW}"
BODY = "replace mock_runner AsyncMock _runner cleanup by mock_server MagicMock _http_server shutdown"


def teach(world):
    teach_names(world)
    lesson = None
    # Different mock objects, owners and operations. No seat, server,
    # lifecycle method or target file has been supplied to the learner.
    for receiver, action, first, last in (
        ("locker", "shut", "hinge Clock drive end", "pin Jaw case drop"),
        ("shelf", "close", "piece Felt wood wipe", "hook Wire rack pull"),
    ):
        def example(labels):
            local, factory, field, method = labels.split()
            return f"""async def test_{action}({receiver}):
    prepare()
    {local} = {factory}()
    {receiver}.{field} = {local}

    await {receiver}.{action}()
    {local}.{method}.assert_called_once()
    assert {receiver}.{field} is None
"""

        result = world.preview_working_edits(
            "sample.py", example(last), parent=example(first), unit="function_definition.body/*", within=True,
            lesson_id=lesson, instruction=f"replace {first} by {last}")
        lesson, = result["lesson_ids"]
    require(result["pattern"] == "supported", "body demonstrations did not agree")


def review(folder, session, source, phrase, name):
    pending, revised = folder / (name + "-pending"), folder / name
    with closing(WorldAdapter.load(session)) as w:
        offer = w.preview_working_edits(FILE, source, instruction=phrase, within=phrase == BODY)
        require(not offer["patch"] and offer.get("scope_options", {}).get("rename"), "missing review")
        change, = offer["scope_options"]["changes"]
        w.save(pending)
    with closing(WorldAdapter.load(pending)) as w:
        reply = w.answer_working_edit(FILE, source, offer["request_id"], "use")
        require(reply["status"] == "preview" and reply["patch"], "review yielded no change")
        revised_text = apply(dict(path=FILE, working=source), reply)
        w.save(revised)
    result = dict(request=phrase, unit=offer["unit"], line=change["line"], windows=offer.get("windows", []),
                  before=reply["before"], after=reply["after"], patch=reply["patch"])
    return revised, revised_text, result


def predict(source):
    # Try both orders independently. The reference comes into play
    # only after every patch has been produced and applied.
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        session = folder / "teaching"
        with closing(WorldAdapter(seeds=())) as w:
            teach(w)
            w.save(session)
        a, method, first = review(folder, session, source, TOPIC, "method")
        b, body, second = review(folder, session, source, BODY, "body")
        both, final, third = review(folder, a, method, BODY, "both")
        _, alternate, fourth = review(folder, b, body, TOPIC, "reverse")
        require(alternate == final, "edits disagreed across orders")
        with closing(WorldAdapter.load(both)) as w:
            for phrase in (TOPIC, BODY):
                again = w.preview_working_edits(FILE, final, instruction=phrase, within=phrase == BODY)
                require(not again["patch"] and not again.get("scope_options"), "repeated edit")
        with closing(WorldAdapter.load(session)) as w:
            for extra in ("# mock_runner\n", "mock_server = 1\n"):
                other = w.preview_working_files({FILE: source, "second.py": extra}, instruction=BODY, within=True)
                require(not other["patch"] and not other.get("scope_options"), "other file ignored")
        return (dict(original=source, method=method, body=body, both=final),
                dict(method=first, body=second, then_body=third, then_method=fourth))


IMPLEMENTATION = "agent/multiseat/seat.py"

# This plugin records all lines reached during each test call. No
# assertion, coverage location or exception type is chosen in advance.
TRACE = """\
import json
from pathlib import Path
import sys

import pytest

source = str(Path('agent/multiseat/seat.py').resolve())
seen = {}

@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    lines = seen[item.name] = set()
    def observe(frame, event, arg):
        if frame.f_code.co_filename == source:
            if event == 'line':
                lines.add(frame.f_lineno)
            return observe
    sys.settrace(observe)
    try:
        return (yield)
    finally:
        sys.settrace(None)

def pytest_sessionfinish():
    Path('traces.json').write_text(json.dumps({k: sorted(v) for k, v in seen.items()}))
"""


def support(repo, revision):
    files = git(repo, "ls-tree", "-r", "--name-only", revision, "--", "agent/multiseat").splitlines()
    return {f: version(repo, revision, f) for f in files if f.endswith(".py")}


def run_tests(package, source, *, trace=False, extra_checks=0, trace_module=TRACE):
    # Use an isolated copy of the actual package. Exclude the address
    # discovery test. None of the remaining tests starts a seat.
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for path, text in {**package, FILE: source}.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_bytes(text.encode())
        env = dict(os.environ, PYTHONPATH=str(root), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTEST_ADDOPTS="")
        args = [sys.executable, "-B", "-m", "pytest", "-q", "--noconftest", "-p", "no:cacheprovider",
                "-p", "pytest_asyncio.plugin", "-k", "not TestResolveIP", "--junitxml", "results.xml", FILE]
        if trace:
            (root / "observe_lines.py").write_text(trace_module)
            args.extend(["-p", "observe_lines"])
        proc = subprocess.run(args, cwd=root, env=env, capture_output=True, text=True, timeout=45)
        tested = list(ElementTree.parse(root / "results.xml").iter("testcase"))
        failure = {t.attrib["name"]: t.find("failure") for t in tested if t.find("failure") is not None}
        visits = json.loads((root / "traces.json").read_bytes()) if trace else {}
        require(len(tested) == len({t.attrib["name"] for t in tested}) == 22 + extra_checks
                and all(t.find("skipped") is None and t.find("error") is None for t in tested)
                and proc.returncode == int(bool(failure))
                and (not trace or visits.keys() == {t.attrib["name"] for t in tested}),
                f"{proc.stdout[-1500:]} {proc.stderr[-300:]}")
        return tested, failure, visits


def measure(repo, revision, variants):
    package = support(repo, revision)
    rows = {}
    for label, source in variants.items():
        tested, failure, _ = run_tests(package, source)
        name = NEW if label in ("method", "both") else OLD
        correct = (revision == REVISION) == (label in ("body", "both"))
        common = revision == PARENT
        expected = ([t.attrib["name"] for t in tested if t.attrib["classname"].endswith(".TestSeatLifecycle")]
                    if common else [] if correct else [name])
        require(sum(t.attrib["name"] == name for t in tested) == 1 and list(failure) == expected,
                f"unexpected failures for {revision} {label}: {list(failure)}")
        if common:
            require(len(failure) == 6 and all("self._stop_event.set()" in error.text
                    and "has no attribute 'set'" in error.attrib["message"] for error in failure.values()),
                    "expected the pre-existing lifecycle failure")
        elif failure:
            action = "shutdown" if revision == PREVIOUS else "cleanup"
            message = failure[name].attrib["message"]
            require(action in message and "once" in message, message)
        rows[label] = dict(passed=len(tested) - len(failure), failed=list(failure), test=name,
                           failure="uninitialised_event" if common else "mock" if failure else None)
    return dict(package=digest(package), variants=rows)


def run(repo, execute):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong starting point")
    source = version(repo, PARENT, FILE)
    variants, previews = predict(source)
    target = version(repo, REVISION, FILE)
    changed = git(repo, "diff", "--name-only", PARENT, REVISION).splitlines()
    require(len(changed) == 5 and FILE in changed and source.count(OLD) == target.count(NEW) == 1,
            "unexpected historical change")
    require(variants["both"] == target and variants["method"] == source.replace(OLD, NEW)
            and variants["body"] == target.replace(NEW, OLD), "unexpected test changes")
    result = dict(revision=REVISION, parent=PARENT, path=FILE, untouched=[p for p in changed if p != FILE],
                  examples=4, approvals_per_order=2, requests=previews, status="exact", repeat_withheld=2,
                  other_file_withheld=2)
    if execute:
        require(git(repo, "merge-base", PREVIOUS, PARENT).strip() == PREVIOUS and
                version(repo, PREVIOUS, FILE) == source, "the older control needs the identical test file")
        result["previous"] = PREVIOUS
        result["checks"] = dict(parent=measure(repo, PARENT, variants), revised=measure(repo, REVISION, variants),
                                previous=measure(repo, PREVIOUS, variants))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="run the trusted historical tests on each version")
    args = parser.parse_args()
    print(write(args.output, run(args.repo.resolve(), args.check)))
