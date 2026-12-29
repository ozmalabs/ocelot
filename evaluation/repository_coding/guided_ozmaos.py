"""Rehearse the inspected OzmaOS writer change. Only --check runs synthetic file tests."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import tempfile

from . import binding_transfer as study
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import environment, execute, git, require

TIP = study.TIPS["ozmaos"]
PARENT = "38384fa1b0311e59e8445b5f90a3f7168110b5d0"
SCRIPT = "scripts/refresh-pinned-digests.py"
TEST = "scripts/test_refresh_pinned_digests.py"

# The teacher supplies the new algorithm including the names of
# the two documents, the serialization policy and the comment.
WRITER = '''    # Records sharing an old digest can point at different sources.
    changed = {path for path, *_ in updates}
    for path, document in ((THREAT, threat), (MESH, mesh)):
        if path in changed:
            path.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")
'''


def instructions(before):
    def notice(key, variable, new, old, label):
        start = (f'if {new} != {old}:\n'
                 f'    updates.append(({key}, {old}, {new}, {label}))\n')
        return start, start + f'    {variable}["normative_source_sha256"] = {new}\n'

    def combine(*examples):
        return tuple("".join(column) for column in zip(*examples, strict=True))

    # Mark an old region in the parent. Include its preceding guard so
    # that both body samples can include the new comment inside the unit.
    lines = before.splitlines(keepends=True)
    guard = "".join(lines[73:77])
    region = "".join(lines[77:90])
    require("if args.check:" in guard and region.startswith("    by_file:"), "wrong teaching region")

    def writer(name, dest, jobs):
        def sample(body):
            aliases = {"path": dest, "updates": jobs}
            block = re.sub(r"\b(path|updates)\b", lambda m: aliases[m[1]], guard + body)
            return f"def {name}(threat, mesh):\n{block}\n"
        return sample(region), sample(WRITER)

    return {
        "row": ("if_statement/*", combine(
            notice("BOOK", "row", "found", "old", 'row["id"]'),
            notice("TABLE", "item", "value", "previous", 'item["id"]'))),
        "map": ("if_statement/*", combine(
            notice("RECORD", "card", "found", 'card["normative_source_sha256"]', '"blue"'),
            notice("INDEX", "page", "value", 'page["normative_source_sha256"]', '"green"'))),
        "writer": ("block/*", combine(writer("store", "dest", "pending"), writer("write", "file", "edits"))),
    }


def learn(scratch, before):
    work = scratch / "work"
    examples = instructions(before)
    original(work, {SCRIPT: before, **{k + ".py": a for k, (_, (a, _)) in examples.items()}})
    ids, flags, sizes = {}, [], {}
    for name, (unit, (old, change)) in examples.items():
        file = name + ".py"
        (work / file).write_text(change)
        state = scratch / name
        result = cli(work, "--file", file, "--learn-edits", "--unit", unit, *flags, "--save-session", state)
        require(result["pattern"] == "supported" and len(result["given"]) == 2 and not result["patch"],
                "failed to learn " + name)
        sizes[name] = len((old + change).encode())
        ids[name], = result["lesson_ids"]
        flags = ["--load-session", state]
    return ids, flags, sizes


def apply(work, ids, session, before, skip=None):
    current = before
    path = work / SCRIPT
    steps = {}
    for name, lesson in ids.items():
        if name == skip:
            continue
        path.write_text(current)
        args = ["--file", SCRIPT, "--recall-edits", lesson, *session]
        if name == "writer":
            require(not cli(work, *args)["patch"], "ordinary recall also matched")
            args.append("--within")
            asked = cli(work, *args)
            require(not asked["patch"] and len(asked["windows"]) == 1, "expected one candidate")
            args.extend(["--target-site", 35])
        answer = cli(work, *args)
        require(answer["status"] == "preview" and not answer["questions"] and path.read_text() == current,
                "expected a single preview")
        require(len(answer["changed"]) == 1, "unexpected scope")
        steps[name] = dict(changed=answer["changed"], windows=answer.get("windows", []), after=answer["after"])
        current = study.apply(dict(path=SCRIPT, working=current), answer)
        path.write_text(current)
        require(not cli(work, *args)["patch"], "second application of " + name)
    return current, steps


def verify(repo, scratch, before, actual, ids, session):
    source = git(repo, "show", TIP + ":" + TEST)
    checks = scratch / "probe"
    (checks / "scripts").mkdir(parents=True)
    (checks / TEST).write_bytes(source)
    env = environment(checks)

    def test(code, *, passes=False):
        (checks / SCRIPT).write_text(code)
        rc, log = execute(checks, env, [sys.executable, "-IB", TEST], allow_failure=True)
        require("Ran 1 test" in log and not (checks / "docs").exists(), log[-1000:])
        if passes:
            require(rc == 0 and "\nOK" in log, log[-1000:])
            return "passed"
        require(rc == 1 and "AssertionError" in log and "FAILED (failures=1)" in log, log[-900:])
        return "failed"

    outcomes = dict(test_sha256=study.sha(source), parent=test(before), preview=test(actual, passes=True))
    for label in ids:
        partial, _ = apply(scratch / "work", ids, session, before, skip=label)
        outcomes["without_" + label] = test(partial)
    return outcomes


def run(repo, output, check):
    require(git(repo, "rev-parse", TIP + "^").decode().strip() == PARENT, "unexpected parent")
    before = study.version(repo, PARENT, SCRIPT)
    with tempfile.TemporaryDirectory() as folder:
        scratch = Path(folder)
        ids, session, sizes = learn(scratch, before)
        actual, steps = apply(scratch / "work", ids, session, before)
        require(actual == study.version(repo, TIP, SCRIPT), "different script")
        report = dict(parent=PARENT, commit=TIP, steps=steps, exact=True, examples=6, example_bytes=sizes,
                      algorithm_bytes=len(WRITER.encode()), given_parent_lines=[74, 90], confirmations=1)
        if check:
            report["checks"] = verify(repo, scratch, before, actual, ids, session)
        print(write(output, report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ozmaos", type=Path, default=Path("../ozmaos"))
    parser.add_argument("--check", action="store_true", help="run the trusted upstream synthetic regression")
    args = parser.parse_args()
    run(args.ozmaos, args.output, args.check)
