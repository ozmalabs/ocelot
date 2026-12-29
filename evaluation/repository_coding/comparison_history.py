"""Replay supervised comparisons without importing a historical project."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
from itertools import product
from pathlib import Path
import subprocess
import tempfile
import warnings

from domains.function_site import _check_condition, _conditions
from .call_history import TIPS, paired_lines
from .condition_holes import teach
from .condition_sites import LIMIT, OPS, truth
from .method_history import blob
from .repair.fixtures import write
from .run import require
from .syntax_units import inventory
from .transfer.inputs import digest


def changed(before, after, pairs):
    def positions(source, rows):
        tree = ast.parse(source)
        assertions = {n.test for n in ast.walk(tree) if isinstance(n, ast.Assert)}
        return {(n.lineno - 1, n.col_offset): (n, n in assertions)
                for n in _conditions(tree) if n.lineno - 1 in rows}

    initial, final = positions(before, pairs), positions(after, set(pairs.values()))
    for (line, byte), (old, _) in initial.items():
        new, assertion = final.get((pairs[line], byte), (None, False))
        if new and ast.dump(old) != ast.dump(new):
            yield old, new, "assertion" if assertion else "condition"


def comparison(node):
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or type(node.ops[0]) not in OPS:
        raise ValueError("not a single comparison")
    value = truth(node.comparators[0], {})
    if type(value) is not int or abs(value) > LIMIT:
        raise ValueError("not an integer boundary")
    return OPS[type(node.ops[0])], value


def span(source, node):
    lines = source.encode().split(b"\n")
    def position(line, column):
        return sum(len(s) + 1 for s in lines[:line - 1]) + column
    return position(node.lineno, node.col_offset), position(node.end_lineno, node.end_col_offset)


def examples(old, new):
    op, n = comparison(new)
    x = comparison(old)[1]
    values = sorted({-LIMIT, x, LIMIT})
    if len({op(v, n) for v in values}) == 1:
        extra = [v for v in (n, n - 1, n + 1) if abs(v) <= LIMIT and op(v, n) != op(x, n)]
        require(bool(extra), "constant target")
        values.append(extra[0])
    return [dict(inputs={"reading": v}, output=op(v, n)) for v in values]


def prepare(siblings, folder):
    folder.mkdir(mode=0o700)
    cases, counts = {}, {}
    for project, tip in sorted(TIPS.items()):
        repo, stats = siblings / project, Counter()
        counts[project] = stats
        for entry in inventory(repo, tip, "history"):
            path, revision = entry["path"], entry["id"]
            if not path.endswith(".py"):
                continue
            stats["paths"] += 1
            try:
                pairs = paired_lines(repo, entry)
                if not pairs:
                    continue
                before, after = (blob(repo, rev, path) for rev in (entry["parent"], revision))
                changes = list(changed(before, after, pairs))
            except (ValueError, SyntaxError, RecursionError):
                stats["unavailable"] += 1
                continue
            for old, new, role in changes:
                stats[role] += 1
                names = {n.id for n in ast.walk(new) if isinstance(n, ast.Name)}
                try:
                    _check_condition(new, names)
                    stats["named_grammar"] += 1
                except ValueError:
                    pass
                try:
                    _, original = comparison(old)
                    _, target = comparison(new)
                except ValueError:
                    continue
                if original == target or ast.dump(old.left) != ast.dump(new.left):
                    continue
                start, end = span(before, old)
                source = before.encode()
                wanted = ast.get_source_segment(after, new)
                isolated = (source[:start] + wanted.encode() + source[end:]).decode()
                address = f"{old.lineno}:{old.col_offset + 1}"
                item = dict(before=before, isolated=isolated, complete=digest(after),
                            start=start, end=end, desired=wanted, examples=examples(old, new))
                key = digest([revision, path, address])
                write(folder / f"{key}.json", item)
                cases[key] = dict(project=project, revision=revision, file=digest(path),
                                  address=address, role=role, content=digest(item))
                stats["selected"] += 1
        print(project, stats, flush=True)
    print(write(folder / "selection.json", dict(tips=TIPS, counts=counts, cases=cases)))


def one_positive(original, labels):
    values = [r["inputs"]["reading"] for r in labels if r["output"]]
    if len(values) != 1:
        return None
    old = ast.parse(original, mode="eval").body
    i, j = span(original, old.comparators[0])
    return (original.encode()[:i] + str(values[0]).encode() + original.encode()[j:]).decode()


def grade(item, text):
    if not text:
        return "withheld"
    before = item["before"].encode()
    i, j = item["start"], item["end"]
    original = before[i:j].decode()
    old, new, attempt = [ast.parse(f"({s})", mode="eval").body for s in (original, item["desired"], text)]
    try:
        op, n = comparison(new)
        fn, candidate = comparison(attempt)
    except ValueError:
        return "unsupported"
    if (ast.dump(old.left) != ast.dump(attempt.left)
            or ast.get_source_segment(f"({original})", old.left) != ast.get_source_segment(f"({text})", attempt.left)):
        return "changed_reading"
    points = {-LIMIT, LIMIT}
    points.update(k + d for k in (n, candidate, comparison(old)[1]) for d in (-1, 0, 1)
                  if abs(k + d) <= LIMIT)
    if any(op(v, n) != fn(v, candidate) for v in points):
        return "wrong"
    return "exact" if text == item["desired"] else "equivalent"


def run(folder, output):
    data = json.loads((folder / "selection.json").read_bytes())
    require(data["tips"] == TIPS, "different revisions")
    rows = []
    for key, entry in sorted(data["cases"].items()):
        item = json.loads((folder / f"{key}.json").read_bytes())
        require(digest(item) == entry["content"], "changed case")
        op, n = comparison(ast.parse(f"({item['desired']})", mode="eval").body)
        prompt = dict(name="fits", parameters=["reading"], predicate=True, threshold=True,
                      examples=item["examples"])
        target = dict(path="unit.py", working=item["before"], target_site=entry["address"])

        def expected(p):
            return op(p["reading"], n)

        i, j = item["start"], item["end"]
        raw = item["before"].encode()
        copied = one_positive(raw[i:j].decode(), item["examples"])
        result = dict(entry, labels=len(item["examples"]), baseline=grade(item, copied), complete=False)
        with tempfile.TemporaryDirectory() as tmp:
            root, text = Path(tmp), None
            for mode, working in (("before", item["before"]), ("control", item["isolated"])):
                attempt = teach(root, prompt, dict(target, working=working), expected, budget=36)
                result[mode + "_answers"] = len(attempt["answers"])
                result[mode + "_status"] = attempt["status"]
                if mode == "control":
                    result["extra_patch"] = bool(attempt.get("patch"))
                    continue
                if not attempt.get("patch"):
                    continue
                path = root / "unit.py"
                path.write_bytes(raw)
                subprocess.run(["git", "apply", "--no-index", "-"], input=attempt["patch"].encode(),
                               cwd=root, timeout=15, check=True)
                actual = path.read_bytes()
                require(actual[:i] == raw[:i] and actual.endswith(raw[j:]), "outside selected expression")
                text = actual[i:len(actual) - len(raw[j:])].decode()
                result["complete"] = digest(actual.decode()) == item["complete"]
            result["grade"] = grade(item, text)
        rows.append(result)
    totals = {k: Counter(r[k] for r in rows) for k in ("role", "baseline", "grade")}
    totals.update({k: sum(r[k] for r in rows)
                   for k in ("labels", "before_answers", "control_answers", "extra_patch", "complete")})
    totals.update(revisions=len({r["revision"] for r in rows}),
                  files=len({(r["revision"], r["file"]) for r in rows}))
    print(write(output, dict(selection=digest(data), counts=data["counts"], totals=totals, results=rows)))
    print(json.dumps(totals, sort_keys=True))


def constructed(output):
    """Apply the same teaching budget to near and distant changes."""
    rows = []
    for symbol, distance, sign in product(("==", "!=", "<", "<=", ">", ">="), (1, 2, 3, 12, 1024, 10**7), (-1, 1)):
        delta = distance * sign
        initial = int(digest([symbol, delta])[:8], 16) % 8193 - 4096
        old, new = (f"read() {symbol} {k}" for k in (initial, initial + delta))
        before = f"if {old}: go()\n"
        a, b = (ast.parse(s, mode="eval").body for s in (old, new))
        op, n = comparison(b)
        prompt = dict(name="fits", parameters=["reading"], predicate=True, threshold=True,
                      examples=examples(a, b))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            answer = teach(root, prompt, dict(path="unit.py", working=before, target_site=1),
                           lambda p: op(p["reading"], n), budget=36)
            grade = "withheld"
            if answer.get("patch"):
                path = root / "unit.py"
                path.write_text(before)
                subprocess.run(["git", "apply", "--no-index", "-"], cwd=root, check=True, timeout=15,
                               input=answer["patch"].encode())
                grade = "exact" if path.read_bytes() == before.replace(old, new).encode() else "other"
        rows.append(dict(operator=symbol, start=initial, shift=delta, grade=grade,
                         answers=len(answer["answers"]), transcript=digest(answer["answers"])))
        if len(rows) % 12 == 0:
            print(symbol, Counter(row["grade"] for row in rows[-12:]), flush=True)
    print(write(output, dict(results=rows)))
    print(sum(r["answers"] for r in rows), max(r["answers"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    mode.add_argument("--run", type=Path, metavar="OUTPUT")
    mode.add_argument("--constructed", type=Path, metavar="OUTPUT")
    args = parser.parse_args()
    warnings.simplefilter("ignore", SyntaxWarning)
    if args.constructed:
        constructed(args.constructed)
    elif not args.folder:
        parser.error("supply a private folder for the history comparison")
    elif args.prepare:
        prepare(args.prepare, args.folder)
    else:
        run(args.folder, args.run)
