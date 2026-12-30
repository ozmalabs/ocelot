"""Exact single-substitution files. Keep assisted results separate. No sibling code is executed."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import tempfile

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, method_history, syntax_units
from .forward_history import read
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest

BASE = "9fa68580"
EXAMPLES = {
    "python": ("sample = {}\n", "def f():\n    return {}\n"),
    "javascript": ("const sample = {};\n", "function f() {{ return {}; }}\n"),
    "rust": ("const SAMPLE: usize = {};\n", "fn f() {{ return {}; }}\n"),
}
FORMS = {
    "identifier": ("apricot", "citrus", "lime", "pear"),
    "integer": ("31", "19", "47", "26"),
    "float": ("3.1", "1.9", "4.7", "2.6"),
}
UNITS = {
    "python": {"identifier": "{}", "integer": "{}", "float": "{}", "string_content": '"{}"'},
    "javascript": {"identifier": "{}", "property_identifier": "group.{}", "number": "{}", "string_fragment": '"{}"'},
    "rust": {"identifier": "{}", "integer_literal": "{}", "float_literal": "{}", "field_identifier": "group.{}",
             "string_content": '"{}"'},
}


def instruction(kind, old, new):
    return f"change {kind} {old} to {new}"


def teach(folder, languages=UNITS):
    for language in languages:
        units = UNITS[language]
        path = {"python": "sample.py", "javascript": "sample.js", "rust": "sample.rs"}[language]
        with closing(WorldAdapter(seeds=())) as world:
            for kind, fragment in units.items():
                form = {"number": "integer", "integer_literal": "integer", "float_literal": "float"}.get(kind, kind)
                a, b, c, d = FORMS.get(form, FORMS["identifier"])
                lesson = None
                for wrapper, (old, new) in zip(EXAMPLES[language], [(a, b), (c, d)], strict=True):
                    given = world.preview_working_edits(
                        path, wrapper.format(fragment.format(new)), parent=wrapper.format(fragment.format(old)),
                        unit=kind, lesson_id=lesson, instruction=instruction(kind, old, new))
                    lesson, = given["lesson_ids"]
                require(given["pattern"] == "supported", f"missing lesson {language}/{kind}")
            world.save(folder / language)


def leaves(root, language):
    pending = [root]
    while pending:
        node = pending.pop()
        if node.child_count:
            pending.extend(reversed(node.children))
        elif node.is_named and node.type in UNITS[language]:
            yield node


def changes(before, after, language):
    """Align named leaves, checking every intervening source byte."""
    left, first = code._tree(before, language, "parent")
    right, second = code._tree(after, language, "revision")
    old, new = list(leaves(first, language)), list(leaves(second, language))
    if len(old) != len(new):
        return None
    result = []
    i = j = 0
    for a, b in zip(old, new, strict=True):
        if a.type != b.type or left[i:a.start_byte] != right[j:b.start_byte]:
            return None
        i, j = a.end_byte, b.end_byte
        if a.text == b.text:
            continue
        triple = (a.type, a.text.decode(), b.text.decode())
        if len(result) == 64:
            return None
        if any(not re.fullmatch(r"\w+(?:\.\w+)*", value) or len(value.encode()) > 128 for value in triple[1:]):
            return None
        row, col = a.start_point
        result.append((triple, f"{row + 1}:{col + 1}", a.parent.type if a.parent else ""))
    return result if left[i:] == right[j:] and result else None


def match(before, after, language):
    edits = changes(before, after, language)
    if edits and len({row[0] for row in edits}) == 1:
        return edits[0][0], [row[1] for row in edits]
    return None


def prepare(folder, siblings):
    folder.mkdir(mode=0o700)
    earlier, seen, entries, counts = history.prior(BASE), set(), {}, {}
    for project, tip in sorted(TIPS.items()):
        stats, repo = Counter(), siblings / project
        counts[project] = stats
        for entry in syntax_units.inventory(repo, tip, "history"):
            revision, path = entry["id"], entry["path"]
            if revision in entries:
                continue
            language = code.LANGUAGE[Path(path).suffix]
            try:
                before = method_history.blob(repo, entry["parent"], path)
                after = method_history.blob(repo, revision, path)
                if before.count("\n") != after.count("\n"):
                    stats["length"] += 1
                    continue
                selected = match(before, after, language)
            except (ValueError, RecursionError):
                stats["unavailable"] += 1
                continue
            if not selected:
                stats["other"] += 1
                continue
            versions = {study.sha(text.encode()) for text in (before, after)}
            if versions & seen:
                stats["duplicate"] += 1
                continue
            seen.update(versions)
            exposure = "prior" if revision in earlier else "unlisted"
            stats[exposure] += 1
            tokens, positions = selected
            public = dict(path=path, working=before, words=instruction(*tokens))
            held = dict(expected=after, sites=positions, tokens=tokens)
            entries[revision] = dict(project=project, language=language, exposure=exposure,
                                     task=digest(public), reference=digest(held))
            write(folder / f"{revision}.json", public)
            write(folder / f"{revision}.held", held)
        print(project, stats, flush=True)
    print(write(folder / "selection.json", dict(base=BASE, tips=TIPS, counts=counts, cases=entries)))


def ask(checkpoint, data, sites=()):
    with closing(WorldAdapter.load(checkpoint)) as world:
        try:
            return world.preview_working_edits(data["path"], data["working"], instruction=data["words"],
                                               target_sites=sites)
        except ValueError:
            return dict(status="refusal", patch="")


def score(expected, working, actual):
    return "exact" if actual == expected else "withheld" if actual == working else "different"


def compare(checkpoint, data, held, reply):
    working = data["working"]
    expected = held["expected"]
    kind, old, new = held["tokens"]
    require(instruction(kind, old, new) == data["words"], "instruction mismatch")
    targeted = ask(checkpoint, data, held["sites"])
    repeat = ask(checkpoint, dict(data, working=expected))
    proposals = dict(graph=study.apply(data, reply), addressed=study.apply(data, targeted),
                     literal=working.replace(old, new),
                     word=re.sub(r"(?<!\w)" + re.escape(old) + r"(?!\w)", lambda _: new, working))
    return dict(kind=kind, count=len(held["sites"]), status=reply["status"], directed=targeted["status"],
                repeat=bool(repeat["patch"]), **{k: score(expected, working, v) for k, v in proposals.items()})


def measure(folder, label, *, grade):
    manifest = json.loads((folder / "selection.json").read_bytes())
    pin = digest(manifest)
    out = folder / label
    if grade:
        submitted = json.loads((out / "responses.json").read_bytes())
        require(submitted["selection"] == pin, "selection changed")
    else:
        out.mkdir(mode=0o700)
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        teach(Path(tmp))
        for revision, entry in manifest["cases"].items():
            checkpoint = Path(tmp) / entry["language"]
            name = revision + ".json"
            data = read(folder, name, entry["task"])
            if not grade:
                reply = ask(checkpoint, data)
                results[revision] = digest(reply)
                write(out / name, reply)
                continue
            reply = read(out, name, submitted["results"][revision])
            held = read(folder, revision + ".held", entry["reference"])
            results[revision] = compare(checkpoint, data, held, reply)
    if grade:
        for key in ("literal", "word", "graph", "addressed", "repeat"):
            print(key, Counter(row[key] for row in results.values()))
    print(write(out / ("grades.json" if grade else "responses.json"), dict(selection=pin, results=results)))


def review(folder, output):
    """A teacher may approve exactly the displayed set of historical sites on this closed sample."""
    manifest = json.loads((folder / "selection.json").read_bytes())
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        teach(Path(tmp))
        for revision, entry in manifest["cases"].items():
            data = read(folder, revision + ".json", entry["task"])
            model = Path(tmp) / entry["language"]
            path, working = data["path"], data["working"]
            with closing(WorldAdapter.load(model)) as world:
                try:
                    reply = world.preview_working_edits(path, working, instruction=data["words"])
                except ValueError:
                    reply = dict(status="refusal", patch="")
                options = reply.get("scope_options", {}).get("groups", [])
                if options:
                    world.save(Path(tmp) / revision)
            held = read(folder, revision + ".held", entry["reference"])
            expected = held["expected"]
            record = results[revision] = dict(
                without_answer=score(expected, working, study.apply(data, reply)),
                sizes=[len(option["sites"]) for option in options])
            for option in options:
                sites = [f"{s['line']}:{s['column']}" for s in option["sites"]]
                if sites != held["sites"]:
                    continue
                require(not reply["patch"], "unapproved change")
                with closing(WorldAdapter.load(Path(tmp) / revision)) as agent:
                    answer = agent.answer_working_edit(path, working, reply["request_id"], option["choice"])
                    require(answer["answered_sites"] == option["sites"], "different options on reload")
                    record.update(choice=option["choice"], assisted=score(expected, working, study.apply(data, answer)))
                    repeat = agent.preview_working_edits(path, expected, instruction=data["words"])
                    record["repeat"] = bool(repeat["patch"])
                break
    print(Counter(r["without_answer"] for r in results.values()), Counter(
        r["assisted"] for r in results.values() if "assisted" in r))
    print(write(output, dict(selection=digest(manifest), results=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    action.add_argument("--run", metavar="LABEL")
    action.add_argument("--grade", metavar="LABEL")
    action.add_argument("--review", type=Path, metavar="OUTPUT")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.folder, args.prepare)
    elif args.review:
        review(args.folder, args.review)
    else:
        measure(args.folder, args.run or args.grade, grade=bool(args.grade))
