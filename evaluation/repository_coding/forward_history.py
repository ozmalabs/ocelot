"""One added Python keyword from a real change, with the names supplied. No imports of sibling code."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import tempfile
import warnings

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, forward_option, method_history, syntax_units
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest

BASE = "c9e55fc5"
VARIANTS = ("initial", "varied")


def calls(source):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        tree = ast.parse(source)
    index = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            index.setdefault(ast.dump(node), []).append(node)
    return index


def additions(before, after):
    old, new = calls(before), calls(after)
    raw = before.encode().splitlines(keepends=True)
    for key, group in new.items():
        if len(group) != 1 or key in old:
            continue
        call, = group
        name = ast.get_source_segment(after, call.func)
        if not call.keywords or not re.fullmatch(r"\w+(?:\.\w+)*", name):
            continue
        end = call.keywords[-1]
        if not end.arg or not isinstance(end.value, ast.Name):
            continue
        reverted = ast.dump(ast.Call(func=call.func, args=call.args, keywords=call.keywords[:-1]))
        if reverted in new or len(old.get(reverted, [])) != 1:
            continue
        previous, = old[reverted]
        left = b"".join(raw[:previous.lineno - 1]) + raw[previous.lineno - 1][:previous.col_offset]
        right = raw[previous.end_lineno - 1][previous.end_col_offset:] + b"".join(raw[previous.end_lineno:])
        isolated = left.decode() + ast.get_source_segment(after, call) + right.decode()
        # Skip a change that cannot be transplanted unambiguously to its parent.
        if len(calls(isolated).get(key, [])) != 1:
            continue
        request = f"forward {end.value.id} to {name}"
        if end.arg != end.value.id:
            request += f" as {end.arg}"
        yield request, isolated, end.arg == end.value.id


def prepare(siblings, folder):
    folder.mkdir(mode=0o700, exist_ok=False)
    seen = history.prior(BASE)
    selected, files, counts = {}, set(), {}
    for project, tip in sorted(TIPS.items()):
        stats, repo = Counter(), siblings / project
        counts[project] = stats
        for entry in syntax_units.inventory(repo, tip, "history"):
            path, revision = entry["path"], entry["id"]
            if not path.endswith(".py") or revision in selected or revision == forward_option.REVISION:
                continue
            try:
                before = method_history.blob(repo, entry["parent"], path)
                after = method_history.blob(repo, revision, path)
                options = list(additions(before, after))
            except (ValueError, SyntaxError, RecursionError):
                stats["unavailable"] += 1
                continue
            if not options:
                stats["no_pair"] += 1
                continue
            request, isolated, same = min(options, key=lambda item: digest(item))
            versions = {study.sha(s.encode()) for s in (before, isolated, after)}
            if versions & files:
                stats["duplicate"] += 1
                continue
            files.update(versions)
            category = "prior" if revision in seen else "unlisted"
            stats[category] += 1
            data = dict(path=path, working=before, words=request)
            held = dict(isolated=isolated, complete=after)
            selected[revision] = dict(project=project, exposure=category, identical_names=same,
                                      task=digest(data), reference=digest(held))
            write(folder / (revision + ".json"), data)
            write(folder / (revision + ".held"), held)
        print(project, stats, flush=True)
    print(write(folder / "selection.json", dict(base=BASE, tips=TIPS, counts=counts, cases=selected)))


def teach(checkpoint, varied):
    with closing(WorldAdapter(seeds=())) as agent:
        for alias in (False, True):
            lesson = None
            for i, (words, old, new) in enumerate(forward_option.calls()):
                if alias:
                    key = words.split()[1]
                    label = ("capacity", "table")[i]
                    words += f" as {label}"
                    new = new.replace(f"{key}={key}", f"{label}={key}")
                if varied and not i:
                    words = words.replace("storage.get", "get")
                    old, new = (item.replace("result = storage.get(\n        ", "return get(")
                                .replace("    return result\n", "") for item in (old, new))
                taught = agent.preview_working_edits("demo.py", new, parent=old, lesson_id=lesson,
                                                     unit=forward_option.CALL, instruction=words)
                lesson, = taught["lesson_ids"]
            require(taught["pattern"] == "supported", "unsupported instruction")
        agent.save(checkpoint)


def proposal(checkpoint, path, source, words):
    with closing(WorldAdapter.load(checkpoint)) as agent:
        try:
            reply = agent.preview_working_edits(path, source, instruction=words)
        except ValueError:
            return dict(status="refusal", patch="")
    return reply


def read(folder, file, expected):
    obj = json.loads((folder / file).read_bytes())
    require(digest(obj) == expected, "input has changed")
    return obj


def assess(working, actual, expected):
    if actual == working:
        return "withheld"
    if actual == expected:
        return "exact"
    try:
        from .transfer.inputs import tree
        same = ast.dump(tree(actual)) == ast.dump(tree(expected))
    except (ValueError, SyntaxError, RecursionError):
        same = False
    return "tree" if same else "different"


def evaluate(folder, label, *, grade):
    manifest = json.loads((folder / "selection.json").read_bytes())
    destination = folder / label
    if grade:
        proposals = json.loads((destination / "responses.json").read_bytes())
        require(proposals["selection"] == digest(manifest), "changed selection")
    else:
        destination.mkdir(mode=0o700)
    details = {"selection": digest(manifest)}
    for name in VARIANTS:
        counts, results = {}, {}
        with tempfile.TemporaryDirectory() as tmp:
            session = Path(tmp) / "taught"
            teach(session, name == "varied")
            for key, entry in manifest["cases"].items():
                data = read(folder, key + ".json", entry["task"])
                path, source, words = data["path"], data["working"], data["words"]
                bucket = counts.setdefault(entry["exposure"], Counter())
                result = results[key] = {}
                if grade:
                    file = f"{name}-{key}.json"
                    saved = read(destination, file, proposals[name]["results"][key]["digest"])
                    actual = study.apply(data, saved)
                    held = read(folder, key + ".held", entry["reference"])
                    expected = held["isolated"]
                    control = proposal(session, path, expected, words)
                    score = assess(source, actual, expected)
                    result.update(score=score, complete=actual == held["complete"], control=bool(control["patch"]))
                    bucket[score] += 1
                    bucket["exact_file"] += result["complete"]
                    bucket["changed_controls"] += result["control"]
                else:
                    reply = proposal(session, path, source, words)
                    status = reply["status"]
                    bucket[status] += 1
                    write(destination / f"{name}-{key}.json", reply)
                    questions = [q.get("exception", "other") for q in reply.get("questions", [])]
                    result.update(status=status, digest=digest(reply), questions=questions)
        details[name] = dict(counts=counts, results=results)
        print(name, counts, flush=True)
    print(write(destination / ("grade.json" if grade else "responses.json"), details))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "submit", "grade"])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path)
    parser.add_argument("--run", default="first")
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.siblings, args.folder)
    else:
        evaluate(args.folder, args.run, grade=args.action == "grade")
