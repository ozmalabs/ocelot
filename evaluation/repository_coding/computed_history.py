"""Count aligned integer edits and replay them on private copies of fixed Git blobs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import subprocess
import tempfile

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter
from .comparison_history import TIPS, blob, digest, inventory, paired_lines, require, write

INTEGER = re.compile(r"(?<![\w.])(?:[1-9][0-9]{0,9}|0)(?![\w.])")
FUNCTIONS = dict(up=lambda x: x + 1, down=lambda x: x - 1, twice=lambda x: x * 2, square=lambda x: x * x)


def difference(a, b):
    if a == b or INTEGER.sub("#", a) != INTEGER.sub("#", b):
        return
    left, right = list(INTEGER.finditer(a)), list(INTEGER.finditer(b))
    if len(left) != len(right):
        return
    changes = [(x, y) for x, y in zip(left, right) if x[0] != y[0]]
    if len(changes) == 1:
        x, y = changes[0]
        if a[:x.start()] + y[0] + a[x.end():] == b and max(int(x[0]), int(y[0])) <= 2**31 - 1:
            return int(x[0]), int(y[0])


def find(repo, tip, stats):
    groups = defaultdict(list)
    for entry in inventory(repo, tip, "history"):
        path = entry["path"]
        if not (language := code.LANGUAGE.get(Path(path).suffix)):
            continue
        stats["entries"] += 1
        if not (pairs := paired_lines(repo, entry)):
            continue
        try:
            before, after = (blob(repo, entry[key], path) for key in ("parent", "id"))
            left, right = before.split("\n"), after.split("\n")
            stats["pairs"] += len(pairs)
            matches = [(i, j, n) for i, j in pairs.items() if (n := difference(left[i], right[j]))]
            if not matches:
                continue
            start, end = code.lines(before, language), code.lines(after, language)
        except (ValueError, SyntaxError, RecursionError):
            stats["unavailable"] += 1
            continue
        for i, j, (x, y) in matches:
            a, b = start[i].fields, end[j].fields
            diff = [(s, t) for s, t in zip(a, b) if s != t]
            if len(a) == len(b) and len(diff) == 1:
                ((kind, old), (other, new)), = diff
                if (kind == other and kind.split("/")[-1] in {"integer", "number", "integer_literal"}
                        and (old, new) == (str(x), str(y))):
                    groups[entry["id"]].append((path, before, after, i, right[j], x, y))
                    stats["changes"] += 1
    for revision, rows in groups.items():
        if len(rows) >= 3 and len({i[-2] for i in rows}) > 1 and len({i[-1] for i in rows}) > 1:
            yield revision, rows


def library(agent):
    def rows(xs):
        return [dict(inputs={"n": n}, output=function(n)) for n in xs]
    for name, function in FUNCTIONS.items():
        proposed = agent.learn_function(name, ["n"], rows([-6, -4, 0, 1, 2, 5, 10]))
        checked = agent.challenge_function(proposed["lesson_ids"][0], rows([-67, 67]))
        require(checked["reusable"], f"{name} was not confirmed")


def changed(sources, edits):
    raw = {p: s.split("\n") for p, s in sources.items()}
    for (path, line), text in edits.items():
        raw[path][line] = text
    return {p: "\n".join(lines) for p, lines in raw.items()}


def trial(parents, given, goals, complete, *, prior, addressed=False, unit=None, columns=None):
    working = changed(parents, given)
    targets = []
    if addressed:
        for p, i in goals:
            where = (p + ":" if len(parents) > 1 else "") + str(i + 1)
            targets.append(where if columns is None else f"{where}:{columns[p, i]}")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        with closing(WorldAdapter(seeds=())) as agent:
            if prior:
                library(agent)
            reply = agent.preview_working_files(working, parents=parents, unit=unit, target_sites=targets)
        for path, text in working.items():
            (folder / path).write_bytes(text.encode())
        if reply["patch"]:
            subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=folder,
                           input=reply["patch"].encode(), check=True, timeout=15)
        actual = {p: (folder / p).read_bytes().decode() for p in working}
    edits = {(p, i): row for p, s in working.items()
             for i, (left, row) in enumerate(zip(s.split("\n"), actual[p].split("\n"), strict=True)) if left != row}
    return dict(pattern=reply["pattern"], method=reply["method"], calculated=reply.get("calculations", []),
                unit=reply.get("unit"), missing_context=sum("missing_roles" in q for q in reply["questions"]),
                correct=sum(goals.get(k) == v for k, v in edits.items()),
                wrong=sum(k in goals and goals[k] != v for k, v in edits.items()),
                extra=len(edits.keys() - goals.keys()), questions=len(reply["questions"]),
                matched=edits == goals, complete=actual == complete, preview=digest(actual))


def score(rows):
    first = rows[0][-2:]
    second = next(i for i, r in enumerate(rows) if r[-2] != first[0] and r[-1] != first[1])
    names = {p: f"file{i}{Path(p).suffix}" for i, p in enumerate(dict.fromkeys(r[0] for r in rows))}
    parents, complete, given, goals, columns = {}, {}, {}, {}, {}
    for idx, (path, before, after, i, expected, x, y) in enumerate(rows):
        p = names[path]
        parents[p], complete[p] = before, after
        bucket = given if idx in (0, second) else goals
        bucket[p, i] = expected
        previous = before.split("\n")[i]
        column, = [m.start() for m in INTEGER.finditer(previous)
                   if previous[:m.start()] + str(y) + previous[m.end():] == expected]
        columns[p, i] = len(previous[:column].encode()) + 1
    unseen = [r[-2:] for i, r in enumerate(rows) if i not in (0, second)]
    controls = dict(copy=sum(y == first[1] for x, y in unseen),
                    shift=sum(y - x == first[1] - first[0] for x, y in unseen))
    selected = digest([parents, complete, [(i, x, y) for _, _, _, i, _, x, y in rows]])
    args = parents, given, goals, complete
    return dict(selected=selected, remaining=len(goals), controls=controls,
                new_inputs=sum(x not in (first[0], rows[second][-2]) for x, _ in unseen),
                direct=trial(*args, prior=False), library=trial(*args, prior=True),
                addressed=trial(*args, prior=True, addressed=True),
                cold=trial(*args, prior=False, unit="auto", addressed=True, columns=columns),
                automatic=trial(*args, prior=True, unit="auto"),
                selected_tokens=trial(*args, prior=True, unit="auto", addressed=True, columns=columns))


def comparisons(folder):
    """Reuse two of the earlier assertion studies, then try three familiar singletons."""
    from .comparison_transfer import apply

    spec = json.loads((folder / "selection.json").read_bytes())
    require(spec["tips"] == TIPS, "different histories")
    grouped = defaultdict(list)
    for key, row in spec["cases"].items():
        case = json.loads((folder / (key + ".json")).read_bytes())
        require(digest(case) == row["content"], "changed comparison")
        grouped[row["revision"]].append((row, case))
    for group in grouped.values():
        group.sort(key=lambda pair: pair[1]["start"])
    repeated = [group for _, group in sorted(grouped.items()) if len(group) > 1]
    require([len(g) for g in repeated] == [4, 4], "changed assertion groups")
    teaching = [repeated[0][0], repeated[1][-1]]
    parents = {f"t{i}.py": c["before"] for i, (_, c) in enumerate(teaching)}
    working = {f"t{i}.py": c["isolated"] for i, (_, c) in enumerate(teaching)}
    records = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with closing(WorldAdapter(seeds=())) as agent:
            library(agent)
            reply = agent.preview_working_files(working, parents=parents, unit="comparison_operator")
            lesson, = reply["lesson_ids"]
            wanted = {f"t{i}.py:" + row["address"].split(":")[0]
                      for i, group in enumerate(repeated) for row, case in group if (row, case) not in teaching}
            claimed = set(reply["changed"])
            training = dict(same_line=len(wanted & claimed), other_lines=len(claimed - wanted),
                            questions=len(reply["questions"]))
            agent.save(root / "lesson")
        for revision, group in sorted(grouped.items()):
            if len(group) != 1:
                continue
            (row, case), = group
            before = case["before"]
            for addressed in (False, True):
                with closing(WorldAdapter.load(root / "lesson")) as agent:
                    reply = agent.preview_working_edits("unit.py", before, lesson_id=lesson,
                                                        target_sites=[row["address"]] if addressed else [])
                actual = apply(root, before, reply["patch"])
                line = int(row["address"].split(":")[0]) - 1
                changes = {i: b for i, (a, b) in enumerate(zip(before.split("\n"), actual.split("\n"), strict=True))
                           if a != b}
                correct = changes.get(line) == case["isolated"].split("\n")[line]
                records.append(dict(revision=revision, project=row["project"], addressed=addressed,
                                    method=reply["method"], calculated=reply.get("calculations", []),
                                    correct=correct, wrong=line in changes and not correct,
                                    extra=len(set(changes) - {line}), matched=actual == case["isolated"],
                                    complete=digest(actual) == case["complete"], preview=digest(actual)))
    return dict(selection=digest(spec), teaching=[row["content"] for row, _ in teaching],
                training=training, trials=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("siblings", type=Path)
    parser.add_argument("comparisons", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    totals, records = {}, []
    for project, tip in sorted(TIPS.items()):
        counts = totals[project] = Counter()
        for revision, rows in find(args.siblings / project, tip, counts):
            result = score(rows)
            records.append(dict(project=project, revision=revision, **result))
            print(revision[:8], result["remaining"], result["selected_tokens"]["correct"], flush=True)
    print(write(args.output, dict(tips=TIPS, counts=totals, results=records, comparisons=comparisons(args.comparisons))))


if __name__ == "__main__":
    main()
