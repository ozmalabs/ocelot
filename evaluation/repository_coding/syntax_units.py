"""Pin call-site examples and compare two views of the same source. No imports of sibling code."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re

from domains import code_practice as code
from . import binding_transfer as study
from .repair.fixtures import write
from .run import require
from .transfer import worked_inputs as worked, sibling_history as history
from .transfer.inputs import digest, git, version

UNITS = {"python": "call/argument_list", "javascript": "call_expression/arguments",
         "rust": "call_expression/arguments"}


def inventory(repo, tip, mode):
    if mode == "constructed":
        for path in sorted(git(repo, "ls-tree", "-r", "--name-only", tip).splitlines(),
                           key=lambda p: digest([tip, p])):
            if (worked.CODE.fullmatch(path) and not history.outside(path)
                    and not {".ozagia", ".git"} & set(path.split("/"))):
                yield dict(id=tip, parent=tip, path=path)
        return
    # Include edits where the number of changed physical lines differs.
    raw = git(repo, "log", "--first-parent", "-n", "2000", "--no-ext-diff", "--no-textconv",
              "--no-renames", "--diff-merges=first-parent", "--numstat", "--format=%x00%H%x00%P%x00%s%x00", tip)
    parts = raw.split("\0")[1:]
    candidates = []
    for i in range(0, len(parts), 4):
        revision, parents, title, stat = parts[i:i + 4]
        if len(parents.split()) != 1 or history.outside(title):
            continue
        for line in stat.splitlines():
            if not line:
                continue
            added, removed, path = line.split("\t", 2)
            if (worked.CODE.fullmatch(path) and not {".ozagia", ".git"} & set(path.split("/"))
                    and not history.outside(path)
                    and all(n.isdigit() and 1 <= int(n) <= 128 for n in (added, removed))):
                candidates.append(dict(id=revision, parent=parents, path=path))
    yield from sorted(candidates, key=worked.order)


def read(repo, rev, path, language, kind):
    info = git(repo, "ls-tree", "-l", rev, "--", path).split()
    if (len(info) != 5 or info[0] not in {"100644", "100755"} or info[1] != "blob"
            or int(info[3]) > worked.MAX_SIZE or info[4] != path):
        raise ValueError("size or mode")
    raw, root = code._tree(version(repo, rev, path), language, "test input")
    return raw, list(code._selected(root, kind))


def recorded(before, old, after, new):
    if len(old) != len(new):
        return []
    i = j = 0
    edits = []
    for a, b in zip(old, new, strict=True):
        if before[i:a.start_byte] != after[j:b.start_byte]:
            return []
        i, j = a.end_byte, b.end_byte
        if a.text != b.text:
            edits.append((a.start_byte, i, b.text.decode()))
    return edits if before[i:] == after[j:] else []


def constructed(raw, nodes):
    groups = defaultdict(list)
    for node in nodes:
        head = node.child_by_field_name("function")
        args = node.child_by_field_name("arguments")
        if head is None or args is None or not re.fullmatch(rb"\w+(?:(?:\.|::)\w+)*", head.text):
            continue
        children = args.named_children
        if len(children) != 2 or any(c.is_extra or c.type in {
                "keyword_argument", "list_splat", "dictionary_splat", "spread_element"} for c in children):
            continue
        a, b = children
        stem = re.sub(rb"\w+$", lambda m: b"revised_" + m[0], head.text)
        replacement = (raw[node.start_byte:head.start_byte] + stem + raw[head.end_byte:a.start_byte]
                       + b.text + raw[a.end_byte:b.start_byte] + a.text + raw[b.end_byte:node.end_byte])
        groups[head.text].append((node.start_byte, node.end_byte, replacement.decode()))
    for key in sorted(groups, key=lambda k: digest(k.decode())):
        group = groups[key]
        if 2 <= len(group) <= 64 and len({s for _, _, s in group}) >= 2:
            # Pick the first two distinct calls without changing any ordering in the file.
            j = next(i for i, item in enumerate(group) if item[2] != group[0][2])
            return [group[0], group[j], *group[1:j], *group[j + 1:]]
    return []


def replace(raw, edits):
    for start, end, text in sorted(edits, reverse=True):
        raw = raw[:start] + text.encode() + raw[end:]
    return raw


def selection(siblings, mode, folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    prior = history.prior("97da6341")
    seen, files, counts = set(), {}, {}
    for project, tip in sorted(study.TIPS.items()):
        repo = siblings / project
        tally = counts[project] = Counter()
        commits = set()
        for row in inventory(repo, tip, mode):
            if tally["inspected"] >= 500 or min(tally["control"], tally["changed"]) >= 12:
                break
            if mode == "recorded" and row["id"] in commits:
                continue
            path = row["path"]
            language = code.LANGUAGE[Path(path).suffix]
            unit = UNITS[language]
            kind = unit.split("/")[0]
            tally["inspected"] += 1
            try:
                raw, nodes = read(repo, row["parent"], path, language, kind)
                edits = (constructed(raw, nodes) if mode == "constructed" else
                         recorded(raw, nodes, *read(repo, row["id"], path, language, kind)))
                if not 2 <= len(edits) <= 64:
                    continue
                if any(history.outside(s) or history.outside(raw[i:j].decode()) for i, j, s in edits):
                    continue
                working, expected = replace(raw, edits[:2]), replace(raw, edits)
                code._tree(working.decode(), language, "examples")
                code._tree(expected.decode(), language, "target")
            except ValueError:
                tally["unusable"] += 1
                continue
            group = "control" if working == expected else "changed"
            if (raw, expected) in seen or tally[group] >= 12:
                continue
            seen.add((raw, expected))
            commits.add(row["id"])
            tally[group] += 1
            pin = digest([project, row])
            item = dict(path=path, parent=raw.decode(), working=working.decode())
            before = write(folder / f"{pin}.json", item)
            after = write(folder / f"{pin}.held", edits)
            files[pin] = dict(project=project, revision=row["id"], unit=unit, group=group, input=before,
                              held=after, overlap=mode == "recorded" and row["id"] in prior)
        print(project, dict(tally), flush=True)
    print(write(folder / "selection.json", dict(mode=mode, files=files, counts=counts, tips=study.TIPS)))


def checked(path, expected):
    data = path.read_bytes()
    require(study.sha(data) == expected, "changed input")
    return json.loads(data)


def submit(folder, terminals=False):
    from substrate.world_adapter import WorldAdapter
    manifest = (folder / "selection.json").read_bytes()
    pins = {}
    for key, row in json.loads(manifest)["files"].items():
        item = checked(folder / f"{key}.json", row["input"])
        pins[key] = {}
        view = row["unit"].split("/")[0] + "/*" if terminals else row["unit"]
        for label, unit in (("lines", None), ("syntax", view)):
            with closing(WorldAdapter(seeds=())) as agent:
                try:
                    reply = agent.preview_working_edits(**item, unit=unit)
                except ValueError as exc:
                    reply = dict(status="refusal", reason=str(exc), patch="")
            pins[key][label] = write(folder / f"{key}.{label}", reply)
    seal = dict(selection=study.sha(manifest), responses=pins)
    if terminals:
        seal["terminals"] = True
    print(write(folder / "submissions.json", seal))


def score(raw, actual, edits, given=2):
    """Accept a partial result only if it is exactly a subset of expected replacements."""
    got = actual.encode()
    if got == replace(raw, edits[:given]):
        return "withheld", 0
    if got == replace(raw, edits):
        return "complete", len(edits) - given
    taught = {i for i, _, _ in edits[:given]}
    # Keep both alignments if a complete new expression starts with the old one.
    states = {0: 0}
    last = 0
    for i, j, new in sorted(edits):
        gap = raw[last:i]
        choices = [(new.encode(), int(i not in taught))]
        if i not in taught:
            choices.append((raw[i:j], 0))
        states = {pos + len(gap) + len(text): matches + gain
                  for pos, matches in states.items() for text, gain in choices
                  if got.startswith(gap, pos) and got.startswith(text, pos + len(gap))}
        last = j
    for pos, matches in states.items():
        if got[pos:] == raw[last:]:
            return "partial", matches
    return "wrong", 0


def grade(folder):
    saved = (folder / "submissions.json").read_bytes()
    seal = json.loads(saved)
    selection = checked(folder / "selection.json", seal["selection"])
    results, scores = {}, {}
    require(set(seal["responses"]) == set(selection["files"]), "incomplete submissions")
    for key, row in selection["files"].items():
        item = checked(folder / f"{key}.json", row["input"])
        edits = checked(folder / f"{key}.held", row["held"])
        raw = item["parent"].encode()
        require(replace(raw, edits[:2]) == item["working"].encode(), "changed demonstrations")
        results[key] = {}
        for label in ("lines", "syntax"):
            reply = checked(folder / f"{key}.{label}", seal["responses"][key][label])
            actual = study.apply(item, reply)
            status, correct = score(raw, actual, edits)
            group = scores.setdefault(row["project"], {}).setdefault(row["group"], {})
            counts = group.setdefault(label, Counter())
            counts.update({status: 1, "files": 1, "remaining": len(edits) - 2,
                           "correct": correct, "questions": len(reply.get("questions", ())),
                           "refusal": int(reply["status"] == "refusal")})
            results[key][label] = [status, correct]
    print(write(folder / "result.json", dict(submissions=study.sha(saved), counts=scores, outcomes=results)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("select", "submit", "grade"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--mode", choices=("recorded", "constructed"), default="recorded")
    parser.add_argument("--terminals", action="store_true",
                        help="submit the same records opened down to terminal tokens")
    args = parser.parse_args()
    if args.terminals and args.operation != "submit":
        parser.error("--terminals only applies to submit")
    if args.operation == "select":
        selection(args.siblings, args.mode, args.folder)
    elif args.operation == "submit":
        submit(args.folder, args.terminals)
    else:
        grade(args.folder)
