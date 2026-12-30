"""Study renamed calls or fields from history. Supply the names and set the answer aside."""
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
from . import binding_transfer as study, field_transfer, instruction_review, method_history, mixed_history, syntax_units
from .forward_history import read
from .instructed_units import exercises
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest, git

BASE = "3b08c480"
FIELD_BASE = "836a78df"
TIPS = mixed_history.TIPS
NAME = re.compile(rb"[A-Za-z_]\w*(?:(?:\.|::)[A-Za-z_]\w*)*")


def heads(path, source, selected):
    language = code.LANGUAGE[Path(path).suffix]
    kind = syntax_units.UNITS[language].split("/")[0]
    raw, root = code._tree(source, language, "history")
    heads = {}
    todo = [root]
    while todo:
        node = todo.pop()
        todo.extend(node.named_children)
        if node.type != kind or node.start_point.row not in selected:
            continue
        fn = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        if (not fn or not args or fn.start_byte != node.start_byte or
                len(fn.text) > 200 or not NAME.fullmatch(fn.text)):
            continue
        row, col = fn.start_point
        heads[row, col] = (fn.text, raw[fn.end_byte:node.end_byte])
    return heads


def candidates(path, before, after, pairs):
    initial = heads(path, before, pairs)
    final = heads(path, after, set(pairs.values()))
    old, new = (s.encode().split(b"\n") for s in (before, after))
    for (row, col), (name, tail) in sorted(initial.items()):
        other = pairs[row]
        renamed, rest = final.get((other, col), (None, None))
        if name == renamed or tail != rest:
            continue
        replacement = old[row][:col] + renamed + old[row][col + len(name):]
        if replacement != new[other]:
            continue
        full = b"\n".join([*old[:row], replacement, *old[row + 1:]]).decode()
        # Retain the historical parent's surrounding structure.
        if heads(path, full, {row}).get((row, col)) != (renamed, tail):
            continue
        yield f"route {name.decode()} through {renamed.decode()}", f"{row + 1}:{col + 1}", full


def paired_lines(repo, entry):
    patch = git(repo, "diff", *mixed_history.OPTIONS, "--no-color", "--diff-algorithm=myers",
                "--no-indent-heuristic", "--unified=0", "--inter-hunk-context=0",
                entry["parent"], entry["id"], "--", entry["path"])
    pairs = {}
    for old, removed, new, added in mixed_history.HUNK.findall(patch):
        if int(removed or 1) == int(added or 1):
            for offset in range(int(removed or 1)):
                pairs[int(old) - 1 + offset] = int(new) - 1 + offset
    return pairs


def field_candidates(before, after, pairs):
    """Pair a plain read at the same byte column on two corresponding lines."""
    raw, edited = before.encode(), after.encode()
    reads = list(field_transfer.reads(raw))
    final = {(r.line, r.column): r for r in field_transfer.reads(edited)}
    target = edited.split(b"\n")
    for original in reads:
        other = pairs.get(original.line - 1)
        if other is None:
            continue
        changed = final.get((other + 1, original.column))
        if (not changed or changed.receiver != original.receiver or changed.kind != original.kind
                or changed.word == original.word):
            continue
        isolated = raw[:original.start] + changed.word.encode() + raw[original.end():]
        if isolated.split(b"\n")[original.line - 1] != target[other]:
            continue
        if not any(r.start == original.start and r.receiver == original.receiver and r.kind == original.kind
                   and r.word == changed.word for r in field_transfer.reads(isolated)):
            continue
        # A mechanical comparison for the grader. No held result enters the request.
        every = bytearray(raw)
        for r in sorted(reads, key=lambda r: r.start, reverse=True):
            if (r.kind, r.receiver, r.word) == (original.kind, original.receiver, original.word):
                every[r.start:r.end()] = changed.word.encode()
        words = field_transfer.phrase(original.kind, original.receiver, original.word, changed.word)
        yield words, f"{original.line}:{original.column + 1}", isolated.decode(), every.decode()


def prepare(siblings, folder, *, fields=False):
    folder.mkdir(mode=0o700, exist_ok=False)
    base = FIELD_BASE if fields else BASE
    seen = history.prior(base)
    selected, files, counts = {}, set(), {}
    for project, tip in sorted(TIPS.items()):
        stats, repo = Counter(), siblings / project
        counts[project] = stats
        for entry in syntax_units.inventory(repo, tip, "history"):
            revision, path = entry["id"], entry["path"]
            if revision in selected or (fields and not path.endswith(".py")):
                continue
            pairs = paired_lines(repo, entry)
            if not pairs:
                stats["unaligned"] += 1
                continue
            try:
                before = method_history.blob(repo, entry["parent"], path)
                after = method_history.blob(repo, revision, path)
                matches = (list(field_candidates(before, after, pairs)) if fields
                           else list(candidates(path, before, after, pairs)))
            except (ValueError, SyntaxError, RecursionError):
                stats["unavailable"] += 1
                continue
            if not matches:
                stats["no_pair"] += 1
                continue
            chosen = min(matches, key=lambda match: digest(match[:3]))
            words, site, isolated = chosen[:3]
            versions = {study.sha(s.encode()) for s in (before, isolated, after)}
            if versions & files:
                stats["duplicate"] += 1
                continue
            files.update(versions)
            exposure = "prior" if revision in seen else "unlisted"
            stats[exposure] += 1
            data = dict(path=path, working=before, words=words)
            held = dict(site=site, isolated=isolated, complete=after)
            if fields:
                held["every"] = chosen[3]
            selected[revision] = dict(project=project, exposure=exposure, language=code.LANGUAGE[Path(path).suffix],
                                      task=digest(data), reference=digest(held))
            write(folder / (revision + ".json"), data)
            write(folder / (revision + ".held"), held)
        print(project, stats, flush=True)
    manifest = dict(base=base, tips=TIPS, counts=counts, cases=selected)
    if fields:
        manifest["fields"] = True
    print(write(folder / "selection.json", manifest))


def teach(folder, varied=False):
    for path, _, examples, *_ in exercises():
        if not path.startswith("callee."):
            continue
        language = code.LANGUAGE[Path(path).suffix]
        (words, original, edited), (follow, before, after) = examples
        with closing(WorldAdapter(seeds=())) as agent:
            first = agent.preview_working_edits(path, edited, parent=original, unit="auto", instruction=words)
            lesson, = first["lesson_ids"]
            offer = agent.preview_working_edits(path, before, lesson_id=lesson, instruction=follow)
            question, = offer["questions"]
            require(not offer["patch"] and instruction_review.shown(path, before, question, first["unit"]) == after,
                    "incorrect second example")
            approval = agent.answer_working_edit(path, before, offer["request_id"], "use")
            require(study.apply(dict(path=path, working=before), approval) == after, "preview differs")
            if varied:
                examples = {
                    "python": "def demo(row):\n    return desk.select(row)\n",
                    "javascript": "function demo(row) { return desk.select(row); }\n",
                    "rust": original.replace("send(user)", "let entry = desk.select(row)"),
                }
                third = examples[language]
                given = agent.preview_working_edits(path, third.replace("desk.select", "table.fetch"), parent=third,
                                                    lesson_id=lesson, instruction="route desk.select through table.fetch")
                require(given["pattern"] == "supported", "inconsistent third demonstration")
            agent.save(folder / language)


def ask(model, data, *, site=None):
    with closing(WorldAdapter.load(model)) as agent:
        try:
            return agent.preview_working_edits(data["path"], data["working"], instruction=data["words"],
                                               target_sites=[site] if site else ())
        except ValueError:
            return dict(status="refusal", patch="")


def score(data, reply, held):
    actual = study.apply(data, reply)
    status = ("exact" if actual == held["isolated"] else "withheld" if actual == data["working"] else "different")
    return dict(edit=status, whole=actual == held["complete"], status=reply["status"])


def run(folder, label, *, grade, varied):
    manifest = json.loads((folder / "selection.json").read_bytes())
    out = folder / label
    pin = digest(manifest)
    fields = manifest.get("fields", False)
    require(not (fields and varied), "the field comparison uses four fixed demonstrations")
    if not grade:
        out.mkdir(mode=0o700)
    else:
        stored = json.loads((out / "responses.json").read_bytes())
        require(stored["selection"] == pin and bool(stored.get("varied")) == varied, "selection or lesson changed")
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        if fields:
            field_transfer.demonstrate(Path(tmp) / "python", vary_quotes=True)
        else:
            teach(Path(tmp), varied)
        for revision, entry in manifest["cases"].items():
            data = read(folder, revision + ".json", entry["task"])
            model = Path(tmp) / entry["language"]
            file = revision + ".json"
            if not grade:
                results[revision] = write(out / file, ask(model, data))
                continue
            raw = (out / file).read_bytes()
            require(study.sha(raw) == stored["results"][revision], "response file changed")
            reply = json.loads(raw)
            held = read(folder, revision + ".held", entry["reference"])
            direct = ask(model, data, site=held["site"])
            control = dict(data, working=held["isolated"])
            results[revision] = dict(names=score(data, reply, held), address=score(data, direct, held),
                                     repeat=bool(ask(model, control)["patch"]))
            if fields:
                results[revision]["every"] = dict(edit="exact" if held["every"] == held["isolated"] else "different",
                                                  whole=held["every"] == held["complete"])
    report = dict(selection=pin, results=results)
    if varied:
        report["varied"] = True
    if grade:
        for mode in (("names", "address", "every") if fields else ("names", "address")):
            print(mode, Counter(v[mode]["edit"] for v in results.values()), "whole",
                  sum(v[mode]["whole"] for v in results.values()))
        print("control patches", sum(v["repeat"] for v in results.values()))
    print(write(out / ("grades.json" if grade else "responses.json"), report))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--fields", action="store_true", help="select Python field reads during --prepare")
    parser.add_argument("--varied", action="store_true", help="include a third example on a member")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    action.add_argument("--run", metavar="LABEL")
    action.add_argument("--grade", metavar="LABEL")
    args = parser.parse_args()
    if args.fields and not args.prepare:
        parser.error("--fields is recorded during --prepare")
    if args.prepare:
        prepare(args.prepare, args.folder, fields=args.fields)
    else:
        run(args.folder, args.run or args.grade, grade=bool(args.grade), varied=args.varied)
