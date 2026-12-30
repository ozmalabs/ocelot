"""A guided edit of a Python path calculation in an inspected Ozagia revision."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from . import binding_transfer as study
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import environment, execute, require, unpack

REVISION = "8267c65b9c7d31cf85db1e7fb65e74627496bd06"
PARENT = "ea0ca5692f6a4056d3ac9edaedb938c587070f91"
FILE = "src/ozagia/core/rust_modules.py"
SUITE = "tests/test_rust_modules.py"

# These two edits are already visible in the recorded working snapshot.
START = 'Path(manifest_dir) / "src" / "bin"'
END = 'Path("src") / "bin"'


def lesson():
    pairs = [("entry", "tail"), ("column", "rest")]
    return tuple("".join(f"use({form.format(value)} / {last})\n" for value, last in pairs)
                 for form in ("Path(manifest_dir) / {}", "Path({})"))


def from_working_tree(folder, parent, working):
    # Do not supply syntax names, extra examples or coordinates. Inspect the
    # first offered candidate. Track explicit approval separately from reuse.
    work, state, asked, accepted = (folder / name for name in ("example", "initial", "asked", "accepted"))
    original(work, {FILE: parent})
    path = work / FILE
    path.write_text(working)
    file = ("--file", FILE)
    initial = cli(work, *file, "--learn-edits", "--within", "--save-session", state)
    key, = initial["lesson_ids"]
    args = (*file, "--recall-edits", key, "--within")
    first = cli(work, *args, "--load-session", state)
    require(not initial["patch"] and not first["patch"], "unexpected unconfirmed change")
    report = dict(examples=len(initial["given_sites"]), extra_bytes=0, unit=initial["unit"],
                  pattern=initial["pattern"], offered=first["windows"], asked=None, chosen=[],
                  changed=[], reused=[], repeated=[])

    def address(site):
        return f"{site['line']}:{site['column']}"

    actual = working
    if first["windows"]:
        site = address(first["windows"][0])
        query = cli(work, *args, "--load-session", state, "--target-site", site, "--save-session", asked)
        require(not query["patch"], "selection alone authorised a new binding")
        prompt, = query["questions"]
        report["asked"] = prompt["options"]
        decide = (*file, "--load-session", asked, "--answer-edit", query["request_id"])
        declined = cli(work, *decide, "keep")
        require(not declined["patch"], "a declined proposal produced an edit")
        reply = cli(work, *decide, "use", "--save-session", accepted)
        require(path.read_text() == working, "answer wrote to the input")
        report["chosen"].append(site)
        report["changed"].extend(reply["changed_sites"])
        actual = study.apply(dict(path=FILE, working=working), reply)
        path.write_text(actual)
        again = (*args, "--load-session", accepted)
        remaining = cli(work, *again)
        require(not remaining["patch"], "unconfirmed reuse")
        for window in remaining["windows"]:
            site = address(window)
            next_reply = cli(work, *again, "--target-site", site)
            require(path.read_text() == actual, "reuse wrote to the input")
            report["chosen"].append(site)
            report["reused"].extend(next_reply["changed_sites"])
            actual = study.apply(dict(path=FILE, working=actual), next_reply)
            path.write_text(actual)
        report["repeated"] = cli(work, *again)["windows"]
    report["output"] = study.sha(actual.encode())
    return report, actual


def preview(folder, parent, working):
    work = folder / "example"
    session = folder / "saved"
    before, after = lesson()
    original(work, {"show.py": before, FILE: parent})
    (work / "show.py").write_text(after)
    (work / FILE).write_text(working)
    given = cli(work, "--file", FILE, "--learn-edits", "--within")
    require(not given["patch"], "unexpected unconfirmed change")
    learned = cli(work, "--file", "show.py", "--learn-edits", "--within", "--save-session", session)
    key, = learned["lesson_ids"]
    require(len(learned["given_sites"]) == 2 and not learned["patch"], "unexpected teaching result")
    args = ("--file", FILE, "--load-session", session, "--recall-edits", key, "--within")
    first = cli(work, *args)
    require(not first["patch"], "applied an unconfirmed change")
    sites = [f"{w['line']}:{w['column']}" for w in first.get("windows", [])]
    approved = [arg for site in sites for arg in ("--target-site", site)]
    reply = cli(work, *args, *approved) if approved else first
    require((work / FILE).read_text() == working, "preview wrote to the input")
    actual = study.apply(dict(path=FILE, working=working), reply)
    (work / FILE).write_text(actual)
    again = cli(work, *args)
    record = dict(examples=len(learned["given_sites"]), bytes=len((before + after).encode()),
                  teaching=study.sha((before + after).encode()), unit=learned["unit"],
                  original=dict(pattern=given["pattern"], windows=given.get("windows", [])),
                  pattern=learned["pattern"], offered=first.get("windows", []), confirmed=sites,
                  changed=reply["changed_sites"], repeated=again.get("windows", []),
                  patch=study.sha(reply["patch"].encode()), output=study.sha(actual.encode()))
    return record, actual


# A second measurement distinguishes the two missing calls. An empty file
# is enough for target discovery. No Rust compiler or project build is used.
NESTED = '''
import pytest
from ozagia.core.rust_modules import _target_specs


@pytest.mark.parametrize("group", ["src/bin", "tests", "benches"])
@pytest.mark.parametrize("name", ["item.rs", "folder/main.rs"])
def test_nested_package(tmp_path, group, name):
    rel = f"area/component/{group}/{name}"
    target = tmp_path / rel
    target.parent.mkdir(parents=True)
    target.touch()
    manifest = "area/component/Cargo.toml"
    text = '[package]\\nname = "demo"\\n'
    (tmp_path / manifest).write_text(text)
    expected = {"src/bin": "bin", "tests": "test", "benches": "bench"}[group]
    actual = _target_specs(manifest, text, tmp_path)
    assert [(t.kind, t.root) for t in actual] == [(expected, rel)]
'''


def check(repo, root, source):
    root.mkdir()
    unpack(repo, root, REVISION, ["src/ozagia", SUITE])
    (root / FILE).write_text(source)
    (root / "test_nested.py").write_text(NESTED)
    env = environment(root)
    env.update(PYTHONPATH=str(root / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", OZAGIA_HOME=str(root / "state"))
    xml = root / "checks.xml"
    status, log = execute(root, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                      "--tb=short", "--junitxml", str(xml), SUITE, "test_nested.py"], allow_failure=True)
    tests = list(ElementTree.parse(xml).iter("testcase"))
    require(status in (0, 1) and len(tests) == 11 and not any(t.find("error") is not None
            or t.find("skipped") is not None for t in tests), log[-1000:])
    upstream = [t for t in tests if t.get("classname").endswith("test_rust_modules")]
    nested = [t for t in tests if t.get("classname") == "test_nested"]
    require(len(upstream) == 5 and len(nested) == 6, log[-1000:])
    failed = sorted(t.get("name") for t in tests if t.find("failure") is not None)
    require(bool(status) == bool(failed), log[-1000:])
    return dict(upstream=sum(t.find("failure") is None for t in upstream),
                nested=sum(t.find("failure") is None for t in nested), failed=failed, source=study.sha(source.encode()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="test trusted pinned variants in temporary directories")
    parser.add_argument("--original-only", action="store_true", help="use only the two existing edits and a yes/no answer")
    args = parser.parse_args()
    parent = study.version(args.ozagia, PARENT, FILE)
    require(parent.count(START) == 2, "changed working input")
    working = parent.replace(START, END)
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        run = from_working_tree if args.original_only else preview
        result, actual = run(root, parent, working)
        target = study.version(args.ozagia, REVISION, FILE)
        result.update(revision=REVISION, parent=PARENT, path=FILE, exact=actual == target)
        if args.check:
            a, b = "Path(manifest_dir) / default_dir", "Path(default_dir)"
            prefix, first, tail = working.partition(a)
            middle, second, rest = tail.partition(a)
            require(first and second and working.replace(a, b) == target, "changed reference")
            variants = dict(parent=parent, working=working, first=prefix + b + middle + second + rest,
                            second=prefix + first + middle + b + rest, complete=target)
            require(actual in variants.values(), "unrecognised proposal, review before execution")
            result["matches"] = next(k for k, v in variants.items() if actual == v)
            result["checks"] = {k: check(args.ozagia, root / k, v) for k, v in variants.items()}
    print(write(args.report, result))


if __name__ == "__main__":
    main()
