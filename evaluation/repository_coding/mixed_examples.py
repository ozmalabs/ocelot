"""Controlled mixed edit comparison on private snapshots. Sibling code never runs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re

from domains import code_practice as code
from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest

METHODS = ("before", "after", "marked")
TASKS = ("rename", "swap")


def named(nodes):
    groups = defaultdict(list)
    for i, node in enumerate(nodes):
        head = node.child_by_field_name("function")
        if head and re.fullmatch(rb"\w+(?:(?:\.|::)\w+)*", head.text):
            groups[head.text].append(i)
    return groups


def positional(node, count):
    args = node.child_by_field_name("arguments")
    children = args.named_children if args else []
    if len(children) != count or any(c.is_extra or c.type in {
            "keyword_argument", "list_splat", "dictionary_splat", "spread_element"} for c in children):
        return []
    return children


def construct(raw, nodes):
    groups = named(nodes)
    for name in sorted(groups, key=lambda text: digest(text.decode())):
        group = groups[name]
        if not 2 <= len(group) <= 64:
            continue
        edits = {task: {} for task in TASKS}
        for i in group:
            node = nodes[i]
            children = positional(node, 2)
            if not children:
                break
            a, b = children
            head = node.child_by_field_name("function")
            stem = re.sub(rb"\w+$", lambda m: b"revised_" + m[0], name)
            lead = raw[node.start_byte:head.start_byte] + stem + raw[head.end_byte:a.start_byte]
            for task, x, y in (("rename", a, b), ("swap", b, a)):
                replacement = lead + x.text + raw[a.end_byte:b.start_byte] + y.text + raw[b.end_byte:node.end_byte]
                edits[task][i] = (node.start_byte, node.end_byte, replacement.decode())
        if len(edits["rename"]) != len(group):
            continue
        one = group[0]
        two = next((i for i in group if nodes[i].text != nodes[one].text), None)
        alternatives = [i for head, sites in groups.items() if head != name for i in sites]
        if two is None or not alternatives:
            continue
        other = min(alternatives, key=lambda i: digest([i, nodes[i].text.decode()]))
        node = nodes[other]
        extra = (node.start_byte, node.end_byte, "inspected(" + node.text.decode() + ")")
        order = [one, two, *[i for i in group if i != one and i != two]]
        return [one, two], other, {task: [extra, *(table[i] for i in order)] for task, table in edits.items()}
    return None


def rotations(raw, nodes, teacher="carry"):
    groups = named(nodes)
    triples = {i: positional(node, 3) for i, node in enumerate(nodes)}

    def edit(i, prefix, order, constants=None):
        node = nodes[i]
        head = node.child_by_field_name("function")
        name = re.sub(rb"\w+$", lambda m: prefix + m[0], head.text)
        args = triples[i]
        pieces = [raw[node.start_byte:head.start_byte], name]
        last = head.end_byte
        for slot, source in zip(args, order, strict=True):
            pieces.extend([raw[last:slot.start_byte], (constants or {}).get(source, args[source].text)])
            last = slot.end_byte
        pieces.append(raw[last:node.end_byte])
        return node.start_byte, node.end_byte, b"".join(pieces).decode()

    for name in sorted(groups, key=lambda text: digest(text.decode())):
        group = groups[name]
        if not 3 <= len(group) <= 64 or any(not triples[i] for i in group):
            continue
        sites = [i for i in group if len({c.text for c in triples[i]}) == 3]
        if not sites:
            continue
        one = sites[0]
        two = next((i for i in sites if nodes[i].text != nodes[one].text), None)
        extras = [i for head, items in groups.items() if head != name for i in items if triples[i]]
        if two is None or not extras:
            continue
        other = min(extras, key=lambda i: digest([i, nodes[i].text.decode()]))
        pair = [one, two]
        forward = [edit(other, b"observed_", (0, 1, 2))]
        fixed = {i: a.text for i, (a, b) in enumerate(zip(triples[one], triples[two], strict=True))
                 if a.text == b.text}
        for i in pair + [j for j in group if j not in pair]:
            if teacher == "keep" and any(triples[i][j].text != value for j, value in fixed.items()):
                continue
            forward.append(edit(i, b"revised_", (1, 2, 0), fixed if teacher == "fixed" else None))
        conflict = forward[:2] + [edit(two, b"revised_", (2, 0, 1))]
        return pair, other, dict(rotate=forward, conflict=conflict)
    return None


def select(siblings, folder, exclude=None):
    previous = json.loads((study.REPORT / "units-constructed-selection.json").read_bytes())["files"]
    if exclude:
        first = json.loads((study.REPORT / "grouping-first.json").read_bytes())
        previous.update(units.checked(exclude / "selection.json", first["selection"])["files"])
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    files, seen, counts = {}, set(), {}
    for project, tip in sorted(study.TIPS.items()):
        tally = counts[project] = Counter()
        repo = siblings / project
        for row in units.inventory(repo, tip, "constructed"):
            full = tally["changed"] if exclude else min(tally["changed"], tally["control"])
            if tally["inspected"] >= 1000 or full >= 12:
                break
            pin = digest([project, row])
            if pin in previous:
                continue
            tally["inspected"] += 1
            path = row["path"]
            language = code.LANGUAGE[Path(path).suffix]
            unit = units.UNITS[language]
            try:
                raw, nodes = units.read(repo, tip, path, language, unit.split("/")[0])
                if study.sha(raw) in seen:
                    continue
                example = rotations(raw, nodes) if exclude else construct(raw, nodes)
                if not example:
                    continue
                pair, other, changes = example
                group = "control" if len(next(iter(changes.values()))) == 3 else "changed"
                if tally[group] >= 12:
                    continue
                inputs = {}
                for task, edits in changes.items():
                    if any(history.outside(s) or history.outside(raw[i:j].decode()) for i, j, s in edits):
                        raise ValueError("ineligible edits")
                    working = units.replace(raw, edits[:3]).decode()
                    inputs[task] = dict(parent=raw.decode(), path=path, working=working)
                    if len(code.units(working, language, unit)) != len(nodes):
                        raise ValueError("changed units")
                    code._tree(units.replace(raw, edits).decode(), language, "target")
            except ValueError:
                tally["unusable"] += 1
                continue
            seen.add(study.sha(raw))
            tally[group] += 1
            order = "early" if other < pair[0] else "late" if other > pair[1] else "middle"
            hashes = {task: write(folder / f"{pin}.{task}", item) for task, item in inputs.items()}
            held = write(folder / f"{pin}.held", changes)
            files[pin] = dict(project=project, group=group, unit=unit, order=order, inputs=hashes,
                              pair=pair, held=held)
        print(project, dict(tally), flush=True)
    print(write(folder / "selection.json", dict(counts=counts, tips=study.TIPS, files=files)))


def submit(folder, method):
    from substrate.world_adapter import WorldAdapter
    path = folder / method
    path.mkdir(mode=0o700)
    selection = (folder / "selection.json").read_bytes()
    pins = {}
    for key, record in json.loads(selection)["files"].items():
        for task in record["inputs"]:
            name = f"{key}.{task}"
            item = units.checked(folder / name, record["inputs"][task])
            viewed = record["unit"]
            with closing(WorldAdapter(seeds=())) as agent:
                sites = []
                if method == "marked":
                    language = code.LANGUAGE[Path(item["path"]).suffix]
                    rows = code.units(item["working"], language, viewed)
                    sites = [f"{rows[i].line}:{rows[i].column}" for i in record["pair"]]
                try:
                    reply = agent.preview_working_edits(**item, unit=viewed, teach_sites=sites)
                except ValueError as exc:
                    reply = dict(status="refusal", reason=str(exc), patch="")
                pins[name] = write(path / name, reply)
    seed = Path(code.__file__).resolve().parents[1] / "seeds/binding_transfer.json"
    print(write(path / "submissions.json", dict(seed=study.sha(seed.read_bytes()),
                selection=study.sha(selection), responses=pins)))


def grade(folder):
    saved = {m: (folder / m / "submissions.json").read_bytes() for m in METHODS}
    seals = {m: json.loads(data) for m, data in saved.items()}
    require(len({s["selection"] for s in seals.values()}) == 1, "different selections")
    require(seals["after"]["seed"] == seals["marked"]["seed"] != seals["before"]["seed"], "check seeds")
    roster = units.checked(folder / "selection.json", seals["before"]["selection"])
    counts, results, order = {}, {}, Counter()
    for key, record in roster["files"].items():
        order[record["order"]] += 1
        for task, edits in units.checked(folder / f"{key}.held", record["held"]).items():
            name = f"{key}.{task}"
            item = units.checked(folder / name, record["inputs"][task])
            raw = item["parent"].encode()
            require(units.replace(raw, edits[:3]) == item["working"].encode(), "changed demonstrations")
            group = "control" if len(edits) == 3 else "changed"
            scores = counts.setdefault(task, {}).setdefault(group, {})
            results[name] = {}
            for method, seal in seals.items():
                reply = units.checked(folder / method / name, seal["responses"][name])
                actual = study.apply(item, reply)
                decision, correct = units.score(raw, actual, edits, given=3)
                results[name][method] = [decision, correct, study.sha(actual.encode())]
                scores.setdefault(method, Counter()).update({
                    decision: 1, "files": 1, "correct": correct, "remaining": len(edits) - 3,
                    "grouped": int(bool(reply.get("grouping"))), "refusal": int(reply["status"] == "refusal")})
    print(write(folder / "result.json", dict(
        selection=seals["before"]["selection"], inventory=roster["counts"], order=order,
        submissions={m: study.sha(data) for m, data in saved.items()},
        seeds={m: s["seed"] for m, s in seals.items()}, counts=counts, outcomes=digest(results))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("select", "grade", *METHODS))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--triples", type=Path, help="select rotations and exclude the earlier two-argument folder")
    args = parser.parse_args()
    if args.triples and args.operation != "select":
        parser.error("--triples applies only to selection")
    if args.operation == "select":
        select(args.siblings, args.folder, args.triples)
    elif args.operation == "grade":
        grade(args.folder)
    else:
        submit(args.folder, args.operation)
