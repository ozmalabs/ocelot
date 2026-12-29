"""Compare the sealed first proposal and later policy against the published change."""
import argparse
import json
from pathlib import Path

from .focus import (
    COMMAND, EXTRA, NEW, PARENT, REVISION, SMOKE, STATE, TESTS, apply, check, check_creations, coding, corpus_id,
    fixture, git, require, sha, version, write,
)

FIRST = "4f1558f9bbd62b1b177a3d7efc79268993f4a6785bc1dc4ebc0ba51ec8457f76"
POLICY = Path(__file__).with_name("focus_policy.py")
DETAIL = (COMMAND.replace("128", "255") + "\nRequire printable owners and items"
          "\nKeep the owner on repeat selections\nSerialize through completion")


def checks(files):
    # A callback in the first model can re-enter an async lock. Bound the
    # call for *every* implementation. This is the only change to that model.
    call = '        await choose(app, "c")\n    assert app.active_node_id is None'
    model = EXTRA.read_text()
    require(model.count(call) == 1, "unexpected removal case")
    limited = model.replace(call, call.replace('await choose(app, "c")',
                                               'await asyncio.wait_for(choose(app, "c"), 2)'))
    result = check({**files, "tests/test_smoke.py": SMOKE, "tests/test_model.py": limited,
                    "tests/test_policy.py": POLICY.read_text()})
    rows = result["results"]
    groups = {}
    for path, n in [(TESTS, 10), ("tests/test_smoke.py", 1), ("tests/test_model.py", 10),
                    ("tests/test_policy.py", 18)]:
        tests = {k.removeprefix(path + "::"): v for k, v in rows.items() if k.startswith(path + "::")}
        require(len(tests) == n, "incomplete controller suite")
        groups[path] = dict(count=len(tests), failed=sorted(k for k, v in tests.items() if v != "passed"))
    require(len(rows) == 39, "unexpected check")
    return groups


def generate(repo, files, command, expected=None):
    inputs = {name: files[name] for name in (STATE, TESTS)}
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    response = coding.discover(ticket, inputs, instructions=command)
    require(response["status"] == "proposed", response.get("reason") or "no proposal")
    patch = sha(response["patch"].encode())
    require(expected is None or expected == patch, "editor changed its earlier proposal")
    check_creations(repo, response, commit=PARENT)
    edited = apply(files, response)
    replay = coding.propose(command, {k: edited[k] for k in [STATE, NEW, TESTS]})
    require(replay["status"] == "already_satisfied" and not replay["patch"], "history replay drift")
    return edited, dict(patch_sha256=patch, command=command, instruction_bytes=len(command.encode()),
                        replay=replay["status"])


def published(repo, files):
    return {**files, **{k: version(repo, REVISION, k) for k in [STATE, NEW]}}
