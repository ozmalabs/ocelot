"""Measure transfer from two real edits to a named grammar field. Offline, text only."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from .. import binding_transfer, method_history, mixed_history, syntax_units
from ..repair.fixtures import write
from ..run import require
from . import keyword_libraries, sibling_history, worked_inputs
from .inputs import digest, sha


def declarations(root, language):
    kind = {"python": "function_definition", "javascript": "function_declaration"}[language]
    nodes = [(node.child_by_field_name("name"), node) for node in root.named_children if node.type == kind]
    names = Counter(key.text for key, _ in nodes if key is not None)
    return {key.text.decode(): node for key, node in nodes if key is not None and names[key.text] == 1}


def methods(root, language):
    """Inventory direct class members, excluding ambiguous names for this comparison."""
    outer, inner = {"python": ("class_definition", "function_definition"),
                    "javascript": ("class_declaration", "method_definition")}[language]

    def unique(parent, kind):
        pairs = [(n.child_by_field_name("name"), n) for n in parent.named_children if n.type == kind]
        names = Counter(key.text for key, _ in pairs if key is not None)
        for key, node in pairs:
            if key and names[key.text] == 1 and key.text.decode().isidentifier():
                yield key.text.decode(), node

    pairs = {}
    for owner, entry in unique(root, outer):
        body = entry.child_by_field_name("body")
        if body:
            for name, method in unique(body, inner):
                pairs[f"{owner}.{name}"] = method
    return pairs


def roles(node):
    stack = [node]
    while stack:
        current = stack.pop()
        stack.extend(reversed(current.named_children))
        for i, item in enumerate(current.named_children):
            field = current.field_name_for_named_child(i)
            if field and 0 < item.end_byte - item.start_byte <= 64:
                word = item.text.decode()
                if word.isprintable() and not any(c.isspace() for c in word):
                    key = (f"{current.type}.{field}", item.start_byte - node.start_byte, node.end_byte - item.end_byte)
                    yield key, (word, item.start_point, current.start_point)


def changes(path, old, new, *, members=False):
    language = code.LANGUAGE[Path(path).suffix]
    read = methods if members else declarations
    left, right = (read(code._tree(source, language, "history")[1], language) for source in (old, new))
    for name in sorted(left.keys() & right.keys()):
        before, after = left[name], right[name]
        if before.text == after.text:
            continue
        target = dict(roles(after))
        for key, (first, point, parent) in roles(before):
            second, _, _ = target.get(key, (None, None, None))
            if not second or first == second or not any(c.isalpha() for c in first + second):
                continue
            role, start, tail = key
            original = before.text
            replacement = original[:start] + second.encode() + original[len(original) - tail:]
            if replacement != after.text:
                continue
            body = old.encode()
            isolated = body[:before.start_byte] + replacement + body[before.end_byte:]
            yield dict(name=name, language=language, role=role, site=f"{point.row + 1}:{point.column + 1}",
                       unit_site=f"{parent.row + 1}:{parent.column + 1}",
                       declaration_site=f"{before.start_point.row + 1}:{before.start_point.column + 1}",
                       old=first, new=second, pair=[sha(original), sha(replacement)], isolated=sha(isolated))


def split(rows):
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        groups[row["language"], row["role"]].append(i)
    for (language, role), candidates in sorted(groups.items()):
        teaching, testing, excluded = [], [], []
        versions, commits = set(), set()
        for i in candidates:
            row = rows[i]
            if versions.intersection(row["files"]) or commits.intersection((row["id"], row["parent"])):
                excluded.append(i)
                continue
            if len(teaching) < 2 and all(row["old"] != rows[j]["old"] and row["new"] != rows[j]["new"]
                                         for j in teaching):
                teaching.append(i)
                versions.update(row["files"])
                commits.update((row["id"], row["parent"]))
            elif len(teaching) == 2:
                testing.append(i)
            else:
                excluded.append(i)
        yield dict(language=language, role=role, teaching=teaching, testing=testing, excluded=excluded)


def select(root, folder, *, libraries=False, pins=None, members=False):
    folder.mkdir(mode=0o700, exist_ok=False)
    if pins and not libraries:
        raise ValueError("alternate library pins require --libraries")
    tips = keyword_libraries.TIPS if libraries else mixed_history.TIPS
    if pins:
        tips = json.loads(pins.read_bytes())
    seen = sibling_history.prior("e12e757f")
    rows, commits, bodies, counts = [], set(), set(), {}
    for project, tip in sorted(tips.items()):
        counts[project] = count = Counter()
        for entry in syntax_units.inventory(root / project, tip, "history"):
            path = entry["path"]
            if not path.endswith((".py", ".js", ".mjs")) or entry["id"] in commits:
                continue
            exposed = entry["id"] in seen or entry["parent"] in seen
            if libraries and (exposed or worked_inputs.TEST.search(path)):
                continue
            count["considered"] += 1
            try:
                a, b = (method_history.blob(root / project, entry[key], path) for key in ("parent", "id"))
                # Preserve the original choice ordering when recording the two extra addresses.
                def order(change):
                    return digest({k: v for k, v in change.items() if k not in {"unit_site", "declaration_site"}})

                choices = sorted(changes(path, a, b, members=members), key=order)
            except (ValueError, SyntaxError, RecursionError):
                count["unavailable"] += 1
                continue
            for item in choices:
                if tuple(item["pair"]) in bodies:
                    continue
                bodies.add(tuple(item["pair"]))
                commits.add(entry["id"])
                count["selected"] += 1
                rows.append(dict(**entry, **item, project=project, exposed=exposed, files=[sha(a.encode()), sha(b.encode())]))
                break
    groups = list(split(rows))
    public = [{**row, "old": sha(row["old"].encode()), "new": sha(row["new"].encode())} for row in rows]
    write(folder / "words.json", [[row["old"], row["new"]] for row in rows])
    print(write(folder / "selection.json", dict(counts=counts, cases=public, groups=groups, tips=tips)))
    print(len(rows), "eligible,", sum(len(group["testing"]) for group in groups), "after teaching")


def ask(model, path, source, phrase, *, site=None, within=False):
    data = dict(path=path, working=source)
    if model is None:
        return dict(status="no_lesson", sha256=sha(source.encode()))
    with closing(WorldAdapter.load(model)) as w:
        try:
            answer = w.preview_working_edits(path, source, instruction=phrase, within=within,
                                             target_sites=([site] if site else []))
        except ValueError:
            return dict(status="refusal", sha256=sha(source.encode()))
    actual = binding_transfer.apply(data, answer)
    return dict(status=answer["status"], pattern=answer["pattern"], sha256=sha(actual.encode()))


def teach(root, rows, group, model, *, auto, reverse):
    samples = list(group["teaching"])
    if reverse:
        samples.reverse()
    details, lesson = [], None
    for index in samples:
        r = rows[index]
        with closing(WorldAdapter(seeds=()) if lesson is None else WorldAdapter.load(model)) as w:
            try:
                extra = {"infer_unit": True} if auto else {}
                answer = w.learn_committed_edit(root / r["project"], r["id"], r["path"], r["name"],
                                                r["phrase"], lesson_id=lesson, **extra)
            except ValueError:
                details.append(dict(index=index, decision="refusal"))
                return details, False
            receipt = answer["example"]
            require([receipt["before"], receipt["after"]] == r["files"] and not answer["patch"],
                    "unexpected teaching file or edit")
            details.append(dict(index=index, decision=answer["pattern"], unit=receipt.get("unit")))
            if not answer["lesson_ids"]:
                return details, False
            lesson, = answer["lesson_ids"]
            w.save(model)
    return details, details[-1]["decision"] == "supported"


def inputs(folder, *, named=False):
    selection = json.loads((folder / "selection.json").read_bytes())
    rows = selection["cases"]
    words = json.loads((folder / "words.json").read_bytes())
    pin = digest(selection)
    for r, (a, b) in zip(rows, words, strict=True):
        require([sha(a.encode()), sha(b.encode())] == [r["old"], r["new"]], "changed words")
        prefix = f"in {r['name']} " if named else ""
        r["phrase"] = f"{prefix}change {a} into {b}"
    return rows, words, selection["groups"], pin


def run(root, folder, label, *, auto=False, reverse=False, teachers=None, named=False):
    rows, words, selection, pin = inputs(folder, named=named)
    groups, auxiliary = [], {"named": True} if named else {}
    if teachers:
        source_root, source_folder = teachers
        examples, vocabulary, offers, extra = inputs(source_folder, named=named)
        original = json.loads((folder / "fields.json").read_bytes())
        require(original["selection"] == pin and original["auto"] and not original["reverse"],
                "use the original field selection result")
        refused = {g["teaching"][-1]["index"] for g in original["groups"]
                   if g["teaching"][-1]["decision"] == "refusal"}
        auxiliary.update(examples=extra, earlier=digest(original))
        offered = {(g["language"], g["role"]): g for g in offers if len(g["teaching"]) == 2}
    for group in selection:
        if not group["testing"]:
            continue
        supplied = (teachers and (group["language"], group["role"]) in offered
                    and refused.intersection(group["teaching"]))
        if supplied:
            source = source_root, examples, offered[group["language"], group["role"]]
            names = vocabulary
        else:
            source, names = (root, rows, group), words
        with TemporaryDirectory() as scratch:
            state = Path(scratch) / "lesson"
            taught, supported = teach(*source, state, auto=auto, reverse=reverse)
            outcomes = []
            for index in group["testing"]:
                r = rows[index]
                before, after = (method_history.blob(root / r["project"], r[k], r["path"]) for k in ("parent", "id"))
                require([sha(s.encode()) for s in (before, after)] == r["files"], "changed history")
                first, second = words[index]
                seen = {word for i in source[2]["teaching"] for word in names[i]}
                query = dict(path=r["path"], phrase=r["phrase"], model=state if supported else None, within=not auto)
                literal = before.replace(first, second)
                location = r["unit_site"] if auto else r["declaration_site"]
                outcomes.append(dict(index=index, seen=[first in seen, second in seen],
                                     directed=ask(**query, source=before),
                                     located=ask(**query, source=before, site=location),
                                     repeat=ask(**query, source=after),
                                     literal=sha(literal.encode())))
            groups.append(dict(teaching=taught, outcomes=outcomes, **({"external": True} if supplied else {})))
    result = dict(selection=pin, auto=auto, reverse=reverse, groups=groups, **auxiliary)
    print(write(folder / f"{label}.json", result))


def grade(folder, label):
    selection = json.loads((folder / "selection.json").read_bytes())
    answers = json.loads((folder / f"{label}.json").read_bytes())
    require(answers["selection"] == digest(selection), "changed selection")
    scores = {key: Counter() for key in ("directed", "located", "literal", "unchanged")}
    total = changed = 0
    expected = [i for g in selection["groups"] for i in g["testing"]]
    observed = [answer["index"] for g in answers["groups"] for answer in g["outcomes"]]
    require(observed == expected, "incomplete answer set")
    for group in answers["groups"]:
        for answer in group["outcomes"]:
            row = selection["cases"][answer["index"]]
            previous, revised = row["files"]
            total += 1
            changed += int(answer["repeat"]["sha256"] != revised)
            for key, count in scores.items():
                simulated = {"unchanged": previous, "literal": answer["literal"]}
                observed = simulated[key] if key in simulated else answer[key]["sha256"]
                count["exact"] += int(observed == row["isolated"])
                count["whole"] += int(observed == revised)
                count["withheld"] += int(observed == previous)
                count["different"] += int(observed not in (previous, row["isolated"]))
    report = dict(selection=digest(selection), answers=digest(answers), cases=total, repeated=changed, scores=scores)
    print(write(folder / f"{label}-grade.json", report))
    print(total, changed, scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--libraries", action="store_true")
    parser.add_argument("--pins", type=Path, help="an alternate map for --libraries")
    parser.add_argument("--members", action="store_true", help="select direct class members by qualified name")
    parser.add_argument("--run")
    parser.add_argument("--grade")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--named", action="store_true", help="name the enclosing declaration in every instruction")
    parser.add_argument("--teachers", type=Path, nargs=2, metavar=("SIBLINGS", "SELECTION"))
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.grade:
        grade(args.folder, args.grade)
    elif args.run:
        run(args.root, args.folder, args.run, auto=args.auto, reverse=args.reverse, teachers=args.teachers, named=args.named)
    else:
        select(args.root, args.folder, libraries=args.libraries, pins=args.pins, members=args.members)
