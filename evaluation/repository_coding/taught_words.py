"""Two inspected lines. Teach novel words in scratch files, then ask on the original parents."""
from __future__ import annotations

import argparse
from difflib import SequenceMatcher
from pathlib import Path
import tempfile

from . import binding_transfer as study, guided_studio as studio
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import git, require


def parameters():
    for typ, old, item, new, body in (("Controller", "make", "spec", "ratio", "return setup(spec)"),
                                     ("Array", "fetch", "item", "offset", "pass")):
        before = f"class {typ}:\n    def {old}(self, {item}):\n        {body}\n"
        yield f"let {old} accept {new}", before, before.replace("):", f", *, {new}=None):")


def keywords():
    for name, args, option, default in [("sample", "data", "quality", "None"),
                                       ("count", "catalog, label, size", "trim", "False")]:
        source = f"def {name}({args}): pass\n"
        yield (f"give {name} keyword {option} default {default}", source,
               source.replace("):", f", *, {option}={default}):"))


def guards():
    for old, ev, key in (("hold", "cursor", "number"), ("token", "touch", "idx")):
        before = f"action={ev}=>{{\n  if(!{old})return;\n}};\n"
        after = before.replace(f"!{old}", f"{old}?.id!=={ev}.{key}")
        yield f"check {old} against {ev} field {key}", before, after


def teach(folder, state, unit, suffix, examples):
    lesson, total, descriptions = [], 0, []
    checkpoints = Path(tempfile.mkdtemp(dir=folder.parent))
    for i, (words, _, revised) in enumerate(examples):
        path = f"{i}{suffix}"
        (folder / path).write_text(revised)
        saved = checkpoints / f"step-{i}"
        selector = ["--unit", unit] if not i or unit != "auto" else []
        result = cli(folder, "--file", path, "--learn-edits", *selector,
                     "--describe-edit", words, *state, *lesson, "--save-session", saved)
        require(not result["patch"] and len(result["given"]) == 1, "unexpected demonstration")
        if i:
            require(result["lesson_ids"] == [lesson[1]], "lost lesson")
        lesson = ["--lesson", result["lesson_ids"][0]]
        state = ["--load-session", saved]
        total += len(revised.encode())
        descriptions.append(words)
    return state, dict(unit=result["unit"], supplied_bytes=total, descriptions=descriptions,
                       last_status=result["pattern"], word_roles=result["word_roles"])


def run(siblings, scratch, *, auto=False):
    state, report = [], {}
    for project, rev, path, line, lessons, units, query, absent in [
        ("ozma-sdk", "9ad770166405f90ca09c5ea48d93dc02ffb4818b", "python/ozma_sdk/maintenance_provider.py",
         82, list(parameters()), ["function_definition/parameters", "function_definition/parameters/default_parameter"],
         "let lookup accept descriptor", "let missing_target accept descriptor"),
        ("ozmastudio", studio.REVISION, studio.TARGET, 908, list(guards()), ["if_statement/*"],
         "check drag against e field pointerId", "check missing_target against e field pointerId"),
    ]:
        repo, work = siblings / project, scratch / project
        work.mkdir()
        parent = git(repo, "rev-parse", rev + "^").decode().strip()
        text = study.version(repo, parent, path)
        suffix = Path(path).suffix
        original(work, {path: text, **{f"{i}{suffix}": before for i, (_, before, _) in enumerate(lessons)}})
        attempts = []
        for unit in (["auto"] if auto else units):
            # Re-open the same initial agent for each ablation.
            session, result = teach(work, state, unit, suffix, lessons)
            response = cli(work, "--file", path, *session, "--ask-edit", query)
            actual = study.apply(dict(path=path, working=text), response)
            controls = [cli(work, "--file", path, *session, "--ask-edit", cue)
                        for cue in (absent, "unknown " + query)]
            require(not any(c["patch"] for c in controls), "changed a control")
            require((work / path).read_bytes() == text.encode(), "edited source")
            attempts.append(dict(**result, controls=[c["status"] for c in controls],
                                 changed=response["changed"], digest=response["after"], pattern=response["pattern"]))
        state = session
        expected = study.version(repo, rev, path)
        lines = text.splitlines(keepends=True)
        # Another edit can shift the reference line. Locate this
        # replacement by its block in the full diff before grading.
        revised = expected.splitlines(keepends=True)
        hunks = SequenceMatcher(None, lines, revised, autojunk=False).get_opcodes()
        target, = (j for op, a, b, j, k in hunks if op == "replace" and a == line - 1 and b == line and k == j + 1)
        lines[line - 1] = revised[target]
        require(text != "".join(lines) != expected, "bad target")
        report[project] = dict(parent=parent, revision=rev, path=path, reviewed_line=line, reference_line=target + 1,
                               request=query,
                               attempts=attempts, line_only=actual == "".join(lines), full_file=actual == expected,
                               supplied_locations=0, request_bytes=len(query.encode()))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("siblings", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--auto", action="store_true", help="Infer each unit from the first demonstration")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        print(write(args.output, run(args.siblings.resolve(), Path(tmp), auto=args.auto)))
