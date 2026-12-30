"""Test a taught change on trusted Studio browser code in disposable copies.

The teacher has read Studio. Record the unaided sites before the teacher
specifies three active writes. The grader checks the complete file before
any browser runs. No project tests or output strings enter the lesson.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

from .guided_ozma import cli, original
from .guided_studio import BROWSER, REVISION, browser_outcomes, study, write
from .run import environment, execute, require, unpack

UPDATES = (531, 536, 549)
ALL = (522, 523, 531, 536, 542, 549)


def imports():
    return [
        (f"import {{{a},writeFile,rm,{b}}} from 'node:fs/promises';\n",
         f"import {{{a},writeFile,rm,{b},rename}} from 'node:fs/promises';\n")
        for a, b in [("appendFile", "readdir"), ("readlink", "stat")]
    ]


def writes(fixed):
    return [
        (f"await writeFile({p},JSON.stringify({x}));\n",
         f"await writeFile({p}+'.part',JSON.stringify({x})).then(()=>rename({p}+'.part',{p}));\n")
        for p, x in [("dest", "payload"), ("output", "event" if fixed else "make(event,4)")]
    ]


def teach(folder, unit, examples, options=()):
    folder.mkdir()
    repo, session = folder / "repo", folder / "saved"
    repo.mkdir()
    paths = [f"lesson{i}.mjs" for i in range(len(examples))]
    original(repo, {p: old for p, (old, _) in zip(paths, examples, strict=True)})
    for p, (_, new) in zip(paths, examples, strict=True):
        (repo / p).write_text(new)
    args = [s for p in paths for s in ("--file", p)]
    taught = cli(repo, *args, "--unit", unit, "--learn-edits", *options, "--save-session", session)
    lesson, = taught["lesson_ids"]
    require(not taught["patch"], "proposal in the demonstrations")
    evidence = dict(count=len(examples), bytes=sum(len(s.encode()) for pair in examples for s in pair),
                    unit=unit, pattern=taught["pattern"])

    def recall(text, selected=()):
        path = repo / BROWSER
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(text.encode())
        sites = [s for i in selected for s in ("--target-site", f"{i}:5")]
        ans = cli(repo, "--file", BROWSER, "--load-session", session, "--recall-edits", lesson, *options, *sites)
        require(path.read_bytes() == text.encode(), "source changed during preview")
        actual = study.apply(dict(path=BROWSER, working=text), ans)
        return actual, dict(status=ans["status"], changed=ans["changed"], after=ans["after"],
                            offered=[w["line"] for w in ans.get("windows", [])])

    return evidence, recall


def grade(text, sites):
    # Verify every byte separately from the generation. Preserve the extra
    # assertion on line 536 and every setup and teardown instruction.
    rows = text.splitlines(True)
    rows[2] = "import {readFile,writeFile,rm,mkdtemp,rename} from 'node:fs/promises';\n"
    for i in sites:
        key = "other" if i == 531 else "livePath"
        statement, rest = rows[i - 1].split(";", 1)
        require(statement.startswith(f"    await writeFile({key},"), "wrong fixture version")
        staged = statement.replace(key, key + "+'.part'", 1)
        rows[i - 1] = staged + f".then(()=>rename({key}+'.part',{key}));" + rest
    return "".join(rows)


def previews(studio, folder):
    parent = study.version(studio, REVISION, BROWSER)
    record, apply_import = teach(folder / "imports", "named_imports/*", imports())
    before, record["proposal"] = apply_import(parent)
    require(before == grade(parent, []), "did not add the import")
    fixed, simple = teach(folder / "fixed", "expression_statement/*", writes(True))
    _, fixed["unspecified"] = simple(before)
    partial, fixed["selected"] = simple(before, UPDATES)
    require(partial == grade(parent, (536, 549)), "changed the fixed comparison")
    lesson, recall = teach(folder / "group", "expression_statement/*", writes(False), ("--within",))
    first, lesson["unspecified"] = recall(before)
    require(first == before, "edited without confirmation")
    full, lesson["selected"] = recall(before, UPDATES)
    result = dict(revision=REVISION, source=study.sha(parent.encode()), import_lesson=record,
                  simple=fixed, varying=lesson, confirmed=UPDATES, exact=full == grade(parent, UPDATES))
    if result["exact"]:
        require(lesson["unspecified"]["offered"] == list(ALL), "different candidates")
        again, lesson["repeated"] = recall(full, UPDATES)
        require(again == full, "reapplied an update")
    return result, parent, partial, full


def attempt(studio, folder, *, check):
    result, parent, partial, full = previews(studio, folder)
    if check:
        require(result["exact"], "review the proposal before running the suite")
        result["checks"] = browser(studio, parent, partial, full)
    return result


# Change the timing of the write, never the assertion. The file being
# written depends on the generated code. Confirm the delay happened.
PAUSE = """import fs from 'node:fs/promises';
import {syncBuiltinESMExports} from 'node:module';
import {basename} from 'node:path';
const write=fs.writeFile;
let publications=0;
fs.writeFile=async function(path,data,...options){
  if(typeof path==='string' && ['second.json','second.json.part'].includes(basename(path)) &&
     ++publications===2){
    await write(path,'',...options);
    console.log('Paused during write to',basename(path));
    await new Promise(resolve=>setTimeout(resolve,220));
  }
  return write(path,data,...options);
};
syncBuiltinESMExports();
"""


def browser(studio, parent, partial, full, *, reader=None):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        env = environment(root)
        unpack(studio, root, REVISION, ["graph"])
        graph = root / "graph"
        require((root / BROWSER).read_bytes() == parent.encode(), "test version changed")
        if reader is not None:
            (graph / "multi-live.mjs").write_text(reader)
        execute(graph, env, ["tsc", "-p", "tsconfig.json"])
        (graph / "delay.mjs").write_text(PAUSE)
        results = {}
        for name, code, delayed in (("parent", parent, True), ("partial", partial, True),
                                    ("updated", full, True), ("ordinary", full, False)):
            (root / BROWSER).write_bytes(code.encode())
            options = ["--import", "./delay.mjs"] if delayed else []
            rc, log = execute(graph, env, ["node", *options, "tests/browser.mjs"], allow_failure=True)
            require((root / BROWSER).read_bytes() == code.encode(), "test changed during run")
            paused = [s for s in log.splitlines() if s.startswith("Paused during write to ")]
            wanted = "second.json.part" if name == "updated" else "second.json"
            require(paused == (["Paused during write to " + wanted] if delayed else []), log[-1100:])
            if name in ("parent", "partial"):
                require(rc and BROWSER + ":533:" in log and "actual: ''" in log and "/2 observations/" in log,
                        log[-1100:])
                results[name] = dict(failed_at=533, paused=wanted)
            else:
                results[name] = dict(browser_outcomes(rc, log), paused=wanted if delayed else None)
            print(name, results[name], flush=True)
        return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="run browser tests from the trusted Studio checkout")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        print(write(args.report, attempt(args.studio, Path(scratch), check=args.check)))
