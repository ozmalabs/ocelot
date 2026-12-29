"""Which other method bodies can a graph edit after one actual change? Offline, no code execution."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import tempfile
import warnings

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study, syntax_units
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history, worked_inputs as worked
from .transfer.inputs import digest, git, version

BASE = "71788ef8"
LIMITS = {"one": 32, "two": 32, "many": 64}
UNITS = {"python": ("function_definition", "class_definition"),
         "javascript": ("function_declaration", "method_definition"),
         "rust": ("function_item",)}
# The two known guided cases bypass exclusions. Score them separately.
GUIDED = [
    ("ba41b2fc4d80959643e08b99b2216d0018dc3af2", "tests/test_infra_context.py"),
    ("0e4a7a4a758866db7a674e2f676d11ef8d0ba7a7", "tests/test_attention.py"),
]


def blob(repo, rev, path):
    entry = git(repo, "ls-tree", "-l", rev, "--", path).split()
    if (len(entry) != 5 or entry[0] not in {"100644", "100755"} or entry[1] != "blob"
            or int(entry[3]) > worked.MAX_SIZE or entry[4] != path):
        raise ValueError("size or mode")
    source = version(repo, rev, path)
    if "\x00" in source or "\r" in source or history.outside(source):
        raise ValueError("content")
    return source


def bodies(path, source, unit):
    return code.units(source, code.LANGUAGE[Path(path).suffix], unit)


def parts(path, before, after, unit):
    old, new = (bodies(path, s, unit) for s in (before, after))
    if len(old) != len(new) or not 2 <= len(old) <= 256:
        return None
    if any((a.prefix, a.ending) != (b.prefix, b.ending) for a, b in zip(old, new)):
        return None
    changed = [i for i, (a, b) in enumerate(zip(old, new)) if a.render(a.fields) != b.render(b.fields)]
    if not 1 <= len(changed) <= 64:
        return None
    first = changed[0]
    pair = [r.body(r.fields) for r in (old[first], new[first])]
    rows = old[:first] + [new[first]] + old[first + 1:]
    working = "".join(r.render(r.fields) for r in rows)
    current = bodies(path, working, unit)
    if body_text(current) != body_text(rows):
        return None
    public = dict(path=path, unit=unit, parent=before, working=working)
    return dict(public=public, count=len(changed), size=len(old), example=digest(pair),
                teaching_bytes=len(pair[1].encode()))


def body_text(rows):
    return [r.body(r.fields) for r in rows]


def load(repo, entry):
    path = entry["path"]
    try:
        before = blob(repo, entry["parent"], path)
        after = blob(repo, entry["id"], path)
        units = [k + ".body/*" for k in UNITS[code.LANGUAGE[Path(path).suffix]]]
        variants = [parts(path, before, after, u) for u in units]
    except (ValueError, RecursionError):
        return "unavailable"
    # Prefer the view with the most work left. Resolve ties by unit order.
    valid = [v for v in variants if v]
    if not valid:
        return "unaligned"
    return max(valid, key=lambda v: v["count"]), after


def prepare(siblings, folder, *, loader=load, base=BASE):
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    seen = history.prior(base)
    roster, private, counts = {}, {}, {}
    revisions, examples, files = set(), set(), set()
    for project, tip in sorted(TIPS.items()):
        repo = siblings / project
        stats = counts[project] = Counter()
        for entry in syntax_units.inventory(repo, tip, "history"):
            rev, path = entry["id"], entry["path"]
            if rev in seen or rev in revisions:
                stats["already_seen"] += 1
                continue
            item = loader(repo, entry)
            if isinstance(item, str):
                stats[item] += 1
                continue
            info, after = item
            bucket = ("one", "two", "many")[min(3, info["count"]) - 1]
            if stats[bucket] >= LIMITS[bucket]:
                stats["quota"] += 1
                continue
            public = info.pop("public")
            hashes = {study.sha(text.encode()) for text in (public["parent"], public["working"], after)}
            if info["example"] in examples or files & hashes:
                stats["duplicate"] += 1
                continue
            revisions.add(rev)
            examples.add(info["example"])
            files.update(hashes)
            key = digest([rev, path])
            roster[key] = write(folder / (key + ".json"), public)
            private[key] = dict(project=project, revision=rev, path=digest(path), group=bucket,
                                held=write(folder / (key + ".held"), after), unit=public["unit"], **info)
            stats[bucket] += 1
        print(project, dict(stats), flush=True)
    pin = write(folder / "public.json", roster)
    print(write(folder / "selection.json", dict(public=pin, tips=TIPS, counts=counts, cases=private)))


def address(row):
    return f"{row['line']}:{row['column']}"


def compare(public, text):
    """Index changes by the original working coordinates even if the new lengths differ."""
    path, unit = public["path"], public["unit"]
    old, new = (bodies(path, s, unit) for s in (public["working"], text))
    require(len(old) == len(new), "lost a body")
    changes = {}
    for a, b in zip(old, new):
        require((a.prefix, a.ending) == (b.prefix, b.ending), "modified surroundings")
        if a.body(a.fields) != b.body(b.fields):
            changes[f"{a.line}:{a.column}"] = digest(b.body(b.fields))
    return changes


def attempt(public, folder, within):
    path, source = public["path"], public["working"]
    saved = folder / "state"
    answered = []
    with closing(WorldAdapter(seeds=())) as world:
        start = world.preview_working_edits(path, source, parent=public["parent"], unit=public["unit"], within=within)
        world.save(saved)
    lesson, = start["lesson_ids"]
    sites = [address(row) for row in start.get("windows", [])][:64]
    require(not start["patch"], "patch on just one demonstration")
    if not within:
        sites = [address(p) for p in start["questions"] if "use" in p.get("options", {})]
    result = start
    for step in range(2):
        # Blind approval policy. In the inner view, request a review of
        # the first offered site, then of the next only if necessary.
        with closing(WorldAdapter.load(saved)) as world:
            if within:
                if step >= len(sites):
                    break
                ask = world.preview_working_edits(path, source, lesson_id=lesson, within=True,
                                                  target_sites=sites[step:step + 1])
            else:
                ask = result
            prompts = [p for p in ask["questions"] if "use" in p.get("options", {})]
            if not prompts:
                break
            prompt, = prompts
            require(not ask["patch"], "review accompanied by a patch")
            world.save(saved)
        with closing(WorldAdapter.load(saved)) as world:
            approved = world.answer_working_edit(path, source, ask["request_id"], "use")
            item = address(prompt)
            edits = compare(public, study.apply(public, approved))
            require(set(edits) <= {item} or not within, "inner approval broadened its scope")
            answered.append(dict(site=item, change=edits.get(item), new_context=prompt.get("new_context", False)))
            world.save(saved)
        result = approved
        if within:
            with closing(WorldAdapter.load(saved)) as world:
                result = world.preview_working_edits(path, source, lesson_id=lesson, within=True,
                                                     target_sites=sites)
        if not edits or not within or len(result["changed_sites"]) == len(sites):
            break
    actual = study.apply(public, result)
    return dict(initial=start["pattern"], parts=start.get("taught_parts", []), matched=sites,
                approvals=answered, predictions=compare(public, actual), preview=digest(actual))


def submit(folder, output):
    # No access to the .held files or selection metadata in this step.
    answers = {}
    public_index = (folder / "public.json").read_bytes()
    for key, pin in json.loads(public_index).items():
        public = syntax_units.checked(folder / (key + ".json"), pin)
        cases = answers[key] = {}
        for mode in ("whole", "within"):
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    cases[mode] = attempt(public, Path(tmp), mode == "within")
                except ValueError as error:
                    cases[mode] = dict(refusal=str(error), matched=[], approvals=[], predictions={})
        print(len(answers), key[:10], flush=True)
    print(write(output, dict(public=study.sha(public_index), answers=answers)))


def score(expected, attempt):
    """Never credit a choice. Reject the first wrong approval and any dependent edits."""
    remaining = expected.copy()
    selected = set(attempt["matched"])
    counts = Counter(files=1, offered=len(selected), useful=len(selected & expected.keys()),
                     unrelated=len(selected - expected.keys()), possible=len(expected))
    if "refusal" in attempt:
        counts["refusals"] += 1
    for answer in attempt["approvals"]:
        counts["asked"] += 1
        key = answer["site"]
        if key not in remaining or remaining[key] != answer["change"]:
            counts["rejected"] += 1
            counts["left"] += len(remaining)
            return counts
        counts["accepted"] += 1
        del remaining[key]
    counts["left"] += len(remaining)
    proposed = dict(attempt["predictions"])
    for answer in attempt["approvals"]:
        require(proposed.pop(answer["site"], None) == answer["change"], "approval changed during recall")
    counts["correct"] += sum(remaining.get(k) == v for k, v in proposed.items())
    counts["wrong"] += len(proposed) - counts["correct"]
    counts["finished"] += int(bool(remaining) and proposed == remaining)
    return counts


def grade(folder, output, report):
    index = json.loads((folder / "selection.json").read_bytes())
    answers = json.loads(output.read_bytes())
    roster = syntax_units.checked(folder / "public.json", index["public"])
    require(answers["public"] == index["public"] and answers["answers"].keys() == roster.keys(), "bad inputs")
    totals = {mode: {key: Counter() for key in LIMITS} for mode in ("whole", "within")}
    rows = {}
    for key, pin in roster.items():
        public = syntax_units.checked(folder / (key + ".json"), pin)
        meta = index["cases"][key]
        expected = compare(public, syntax_units.checked(folder / (key + ".held"), meta["held"]))
        require(len(expected) + 1 == meta["count"], "incorrect held count")
        rows[key] = {}
        for mode, values in totals.items():
            points = rows[key][mode] = score(expected, answers["answers"][key][mode])
            values[meta["group"]].update(points)
    print(json.dumps(totals, sort_keys=True))
    print(write(report, dict(selection=study.sha((folder / "selection.json").read_bytes()),
                             answers=study.sha(output.read_bytes()), totals=totals, cases=rows)))


def guided(repo, report):
    results = []
    for rev, path in GUIDED:
        before, after = (version(repo, key, path) for key in (rev + "^", rev))
        public = parts(path, before, after, "block/*")["public"]
        with tempfile.TemporaryDirectory() as folder:
            result = attempt(public, Path(folder), True)
        require(digest(after) == result["preview"], "lost guided change")
        grade = score(compare(public, after), result)
        delta = [(a, b) for a, b in zip(before.splitlines(), public["working"].splitlines(), strict=True) if a != b]
        require(len(delta) == 1, "gave more than one line")
        results.append(dict(revision=rev, new_line_bytes=len(delta[0][1].encode()), result=result, grade=grade))
    print(write(report, results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    parser.add_argument("--submit", type=Path)
    parser.add_argument("--grade", type=Path)
    parser.add_argument("--guided", action="store_true")
    args = parser.parse_args()
    if args.grade and not args.submit:
        parser.error("--grade needs --submit with the saved answers")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        if args.guided:
            guided(args.siblings / "ozagia", args.folder)
        elif args.grade:
            grade(args.folder, args.submit, args.grade)
        elif args.submit:
            submit(args.folder, args.submit)
        else:
            prepare(args.siblings, args.folder)
