"""Measure proposed bytes on inspected history with no feedback about the held changes."""
import argparse
import ast
from collections import Counter
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.practice_keywords import declarations
from substrate.world_adapter import WorldAdapter
from .. import method_history, mixed_history, syntax_units
from ..repair.fixtures import write
from .inputs import digest, sha, tree, version


def functions(text):
    definitions = [n for n in tree(text).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    names = Counter(n.name for n in definitions)
    return {n.name: n for n in definitions if isinstance(n, ast.FunctionDef) and not n.decorator_list
            and names[n.name] == 1 and not (n.args.posonlyargs or n.args.vararg or n.args.kwarg)}


def forwarding(before, after, key):
    revised = deepcopy(after)
    for call in ast.walk(revised):
        if isinstance(call, ast.Call):
            call.keywords = [k for k in call.keywords if not (isinstance(k.value, ast.Name) and k.value.id == key)]
            call.args = [v for v in call.args if not (isinstance(v, ast.Name) and v.id == key)]
    return [ast.dump(n) for n in revised.body] == [ast.dump(n) for n in before.body]


def changes(left, right):
    old, new = functions(left), functions(right)

    def names(node):
        return [a.arg for a in node.args.args + node.args.kwonlyargs]

    for name in sorted(old.keys() & new.keys()):
        before, after = old[name], new[name]
        original, revised = names(before), names(after)
        extra = set(revised) - set(original)
        if len(extra) != 1:
            continue
        key, = extra
        args = after.args
        optional = [a.arg for a in args.args[len(args.args) - len(args.defaults):]]
        optional += [a.arg for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None]
        used = any(isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id == key
                   for s in after.body for n in ast.walk(s))
        if key in optional and used and [v for v in revised if v != key] == original:
            yield dict(name=name, keyword=key, line=before.lineno, forwarding=forwarding(before, after, key))


def select(siblings, output):
    cases, counts = [], Counter()
    for project, tip in sorted(mixed_history.TIPS.items()):
        repo = siblings / project
        for entry in syntax_units.inventory(repo, tip, "history"):
            if not entry["path"].endswith(".py"):
                continue
            counts[project] += 1
            try:
                a, b = (method_history.blob(repo, entry[key], entry["path"]) for key in ("parent", "id"))
                for case in changes(a, b):
                    cases.append(dict(**entry, project=project, **case))
            except (ValueError, SyntaxError, RecursionError):
                continue
    print(write(output, dict(tips=mixed_history.TIPS, inspected=counts, cases=cases)))


def teach(state):
    with closing(WorldAdapter(seeds=())) as w:
        for verb, shape in (("send", "=None"), ("relay", ": str | None = None")):
            lesson = None
            for name, obj, field, word, func in [("produce", "offer", "price", "units", "square"),
                                                  ("publish", "name", "team", "badge", "show")]:
                def example(changed):
                    params = f"{obj}, *, {field}{shape}" + (f", {word}{shape}" if changed else "")
                    args = f"{obj}, {field}={field}" + (f", {word}={word}" if changed else "")
                    return f"def {name}({params}):\n    return {func}({args})\n"

                reply = w.preview_working_edits("first.py", example(True), parent=example(False),
                                                lesson_id=lesson, unit="function_definition/*", within=True,
                                                instruction=f"{verb} {word}")
                lesson, = reply["lesson_ids"]
            if reply["pattern"] != "supported":
                raise ValueError("expected two demonstrated operations")
        w.save(state)


def probe(w, module, parent, name, keyword):
    # Simulated call to the specified function. Supply the new keyword
    # as well as each existing mandatory argument, with no argument values.
    header, = [d for d in declarations(parent) if d["name"] == name]
    del header["decorated"]
    positional = header["positional"]
    required = [k for k in header["formal"][positional:] if k not in header["named_defaults"]]
    call = dict(**header, qualified=name, error="TypeError", supplied=positional, keywords=[*required, keyword])
    visits = [dict(path=module, check="example", lines=[], call=call)]
    observations = []

    def check(path, source):
        if path != module or len(observations) >= 10:
            raise ValueError("unexpected scope or cost")
        observations.append(sha(source.encode()))
        return dict(sources={path: observations[-1]}, suite_sha256=digest(visits), passed=[], failed=["example"])

    def trace(path, source):
        if source != parent:
            raise ValueError("expected the parent")
        return check(path, source), visits

    reply = w.compare_working_lessons(module, parent, checker=check, coverage=trace,
                                      trial_budget=10, rejected_keyword=True)
    report = reply["lesson_comparison"]
    if reply["patch"] or len(observations) != report["runs"]:
        raise AssertionError("a constant failure cannot justify a patch")
    candidates = Counter(value for value in observations if value != sha(parent.encode()))
    if any(count < 2 for count in candidates.values()):
        raise AssertionError("incomplete repeated attempt")
    return dict(attempts=candidates, runs=len(observations), eligible=report["eligible"], status=report["status"])


def collect(siblings, selection, output):
    records = []
    with TemporaryDirectory() as tmp:
        state = Path(tmp) / "teacher"
        teach(state)
        for row in json.loads(selection.read_bytes())["cases"]:
            path = row["path"]
            parent = version(siblings / row["project"], row["parent"], path)
            with closing(WorldAdapter.load(state)) as w:
                response = probe(w, path, parent, row["name"], row["keyword"])
            records.append(dict(task=digest(row), **response))
            if len(records) % 10 == 0:
                print(len(records), flush=True)
    print(write(output, dict(selection=sha(selection.read_bytes()), answers=records)))


def assess(siblings, selection, answers, output):
    first = json.loads(answers.read_bytes())
    if first["selection"] != sha(selection.read_bytes()):
        raise ValueError("selection changed")
    results = []
    for row, record in zip(json.loads(selection.read_bytes())["cases"], first["answers"], strict=True):
        if record["task"] != digest(row):
            raise ValueError("mismatched answer")
        path = row["path"]
        before, after = (version(siblings / row["project"], row[key], path) for key in ("parent", "id"))
        a, b = functions(before)[row["name"]], functions(after)[row["name"]]
        original = before.splitlines(keepends=True)
        original[a.lineno - 1:a.end_lineno] = after.splitlines(keepends=True)[b.lineno - 1:b.end_lineno]
        isolated = sha("".join(original).encode())
        proposed = record["attempts"]
        results.append(dict(task=digest(row), project=row["project"], revision=row["id"], name=row["name"],
                            attempted=bool(proposed), forwarding=row["forwarding"], isolated=isolated in proposed,
                            complete=sha(after.encode()) in proposed))
    counts = {k: sum(r[k] for r in results) for k in ("attempted", "forwarding", "isolated", "complete")}
    print(counts)
    print(write(output, dict(answers=sha(answers.read_bytes()), counts=counts, results=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("siblings", type=Path)
    parser.add_argument("selection", type=Path)
    parser.add_argument("answers", type=Path, nargs="?")
    parser.add_argument("grade", type=Path, nargs="?")
    args = parser.parse_args()
    if not args.answers:
        select(args.siblings, args.selection)
    elif args.grade:
        assess(args.siblings, args.selection, args.answers, args.grade)
    else:
        collect(args.siblings, args.selection, args.answers)
