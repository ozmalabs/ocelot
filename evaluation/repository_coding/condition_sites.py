"""Introduce boundary errors at real Python conditions. Never import or run a project."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from contextlib import closing
import json
import operator
from pathlib import Path
import re
import subprocess
import tempfile
import warnings

from domains.function_site import _check_condition, _conditions
from substrate.world_adapter import WorldAdapter
from .forward_history import read
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, git, version

OPS = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
       ast.Eq: operator.eq, ast.NotEq: operator.ne}
FLIP = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}
LIMIT = 2**31 - 1


def truth(node, inputs):
    """Independent truth-table grader for this restricted integer language."""
    if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
        combine = all if isinstance(node.op, ast.And) else any
        return combine(truth(child, inputs) for child in node.values)
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in OPS:
        return OPS[type(node.ops[0])](truth(node.left, inputs), truth(node.comparators[0], inputs))
    if isinstance(node, ast.Name) and node.id in inputs:
        return inputs[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -truth(node.operand, inputs)
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    raise ValueError("outside the comparison grammar")


def value(node, key, x):
    return truth(node, {key: x})


def occurrences(text):
    candidates = {}
    for node in sorted(_conditions(ast.parse(text)), key=lambda n: (n.lineno, n.col_offset)):
        if isinstance(node, ast.BoolOp) and not isinstance(node.op, ast.And):
            continue  # Keep the vocabulary at the first comparison's revision.
        names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        if len(names) != 1:
            continue
        key, = names
        if not re.fullmatch("[a-z][a-z0-9_]*", key) or key in {"sum", "min", "max"}:
            continue
        try:
            _check_condition(node, names)
        except ValueError:
            continue
        candidates.setdefault(key, []).append(node)
    return candidates


def make_case(text, blob, *, shift=False):
    data = text.encode()
    tasks = []
    for key, peers in occurrences(text).items():
        if len(peers) < 2:
            continue
        for node in peers:
            if not isinstance(node, ast.Compare) or node.lineno != node.end_lineno:
                continue
            parts = (node.left, node.comparators[0])
            if sum(isinstance(p, ast.Name) for p in parts) != 1:
                continue
            number = next(p for p in parts if not isinstance(p, ast.Name))
            boundary = value(number, key, 0)
            if abs(boundary) >= LIMIT - (17 if shift else 16):
                continue
            address = f"{node.lineno}:{node.col_offset + 1}"
            start = sum(len(line) + 1 for line in data.split(b"\n")[:node.lineno - 1]) + node.col_offset
            end = start + node.end_col_offset - node.col_offset
            original = data[start:end].decode()
            if shift:
                boundary += 1 if int(digest([blob, address]), 16) % 2 else -1
                before = number.col_offset - node.col_offset
                after = number.end_col_offset - node.col_offset
                damaged = (data[start:start + before] + str(boundary).encode() + data[start + after:end]).decode()
            else:
                damaged = re.sub(r"[<>]=?|[!=]=", lambda m: FLIP[m[0]], original, count=1)
            changed = ast.parse(damaged, mode="eval").body
            choices = [boundary - 1, boundary, boundary + 1] if shift else [boundary]
            points = range(min(choices) - 1, max(choices) + 2)

            def labels(expr):
                return [dict(inputs={key: x}, output=value(expr, key, x)) for x in points]

            working = (data[:start] + damaged.encode() + data[end:]).decode()
            if len(working.encode()) + len(damaged.encode()) + 20 > 256 * 1024:
                continue
            request = dict(name="check_value", parameters=[key], predicate=True, choices=choices,
                           examples=labels(node), observed=labels(changed), path="unit.py", working=working)
            require(request["observed"] != request["examples"], "unchanged comparison")
            held = dict(address=address, start=start, stop=start + len(damaged.encode()),
                        expression=original, damaged=damaged, correct=text)
            tasks.append((digest([blob, address]), request, held))
    return min(tasks, default=None)


def files(repo, tip):
    for row in git(repo, "ls-tree", "-rlz", tip).split("\0"):
        if not row.endswith(".py"):
            continue
        info, path = row.split("\t", 1)
        mode, kind, blob, size = info.split()
        if mode != "100644" or kind != "blob" or int(size) > 256 * 1024:
            continue
        if set(path.split("/")) & {"vendor", ".venv", "third_party", "generated", "build"}:
            continue
        yield digest(blob), blob, path


def prepare(root, folder, *, shift):
    folder.mkdir(mode=0o700)
    seen, cases = set(), {}
    if shift:
        earlier = Path(__file__).parents[1] / "reports" / "ocelot_native_20261229" / "conditions-first.json"
        seen.update(row["blob"] for row in json.loads(earlier.read_bytes())["cases"])
        require(len(seen) == 47, "wrong exclusion set")
    for name, tip in sorted(TIPS.items()):
        repo = root / name
        count = 0
        for _, blob, path in sorted(files(repo, tip)):
            if blob in seen:
                continue
            seen.add(blob)
            try:
                text = version(repo, tip, path)
                if text.startswith("\ufeff") or "\r" in text.replace("\r\n", ""):
                    continue
                task = make_case(text, blob, shift=shift)
            except (UnicodeError, SyntaxError, RecursionError):
                continue
            if not task:
                continue
            ticket, request, held = task
            work = folder / ticket
            work.mkdir()
            write(work / "request.json", request)
            write(work / "held.json", held)
            cases[ticket] = dict(project=name, blob=blob, request=digest(request), held=digest(held))
            count += 1
            if count == 12:
                break
    print(write(folder / "cases.json", dict(cases=cases, tips=TIPS)))


def ask(data):
    with closing(WorldAdapter(seeds=())) as world:
        try:
            return world.learn_function(**data)
        except ValueError:
            return dict(patch="", status="refused")


def attempt(folder, cases, label):
    receipts = {}
    for ticket, item in cases.items():
        work = folder / ticket
        proposal = ask(read(work, "request.json", item["request"]))
        write(work / f"{label}.json", proposal)
        receipts[ticket] = digest(proposal)
    print(write(folder / f"{label}.json", receipts))


def score(data, answer, proposal):
    if not proposal["patch"]:
        return "question" if proposal.get("question") else "withheld"
    work = data["working"].encode()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "unit.py"
        path.write_bytes(work)
        subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"],
                       cwd=tmp, input=proposal["patch"].encode(), check=True, timeout=20)
        out = path.read_bytes()
    left, right = answer["start"], answer["stop"]
    if out[:left] != work[:left] or not out.endswith(work[right:]):
        return "wrong_site"
    source = out[left:len(out) - len(work) + right].decode()
    actual = ast.parse(source, mode="eval").body
    target = ast.parse(answer["expression"], mode="eval").body
    key, = data["parameters"]
    boundary = data["choices"][len(data["choices"]) // 2]
    checks = {-LIMIT, LIMIT, -5, 0, 9} | {boundary + j for j in range(-16, 17)}
    checks -= {r["inputs"][key] for r in data["examples"]}
    if not all(value(target, key, n) is value(actual, key, n) for n in checks):
        return "wrong_output"
    if not all(value(actual, key, row["inputs"][key]) is row["output"] for row in data["examples"]):
        return "wrong_output"
    return "exact" if out.decode() == answer["correct"] else "equivalent"


def grade(folder, cases, label):
    receipts = json.loads((folder / f"{label}.json").read_bytes())
    require(cases.keys() == receipts.keys(), "incomplete submission")
    results = []
    for ticket, item in cases.items():
        work = folder / ticket
        data = read(work, "request.json", item["request"])
        answer = read(work, "held.json", item["held"])
        first = read(work, f"{label}.json", receipts[ticket])
        key, = data["parameters"]
        peers = occurrences(data["working"])[key]
        names = [f"{e.lineno}:{e.col_offset + 1}" for e in peers]
        require(len(peers) > 1 and answer["address"] in names, "lost the target or its peers")
        matches = [name for name, expr in zip(names, peers, strict=True)
                   if all(value(expr, key, row["inputs"][key]) is row["output"] for row in data["observed"])]
        require(answer["address"] in matches, "invalid observations")
        direct = ask(dict(data, observed=None, target_site=answer["address"]))
        repeat = ask(dict(data, working=answer["correct"]))
        twin = ask(dict(data, working=data["working"] + f"\nif {answer['damaged']}: pass\n"))
        location = first.get("location", {})
        results.append(dict(project=item["project"], blob=item["blob"], address=answer["address"],
                            peers=len(peers), first_at_target=names[0] == answer["address"], matches=len(matches),
                            location=location.get("status", first["status"]), initial=score(data, answer, first),
                            directed=score(data, answer, direct), repeat=bool(repeat["patch"]),
                            duplicate=bool(twin["patch"])))
    counts = {k: Counter(r[k] for r in results) for k in ("project", "location", "initial", "directed")}
    counts.update(first_correct=sum(r["first_at_target"] for r in results),
                  unique_names=sum(r["peers"] == 1 for r in results),
                  unique_observed=sum(r["matches"] == 1 for r in results),
                  repeat=sum(r["repeat"] for r in results), duplicate=sum(r["duplicate"] for r in results))
    report = dict(selection=digest(cases), submission=digest(receipts), counts=counts, cases=results)
    print(write(folder / f"{label}-grade.json", report))
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    mode.add_argument("--shift", type=Path, metavar="SIBLINGS",
                      help="use different blobs and shift a bound instead of changing a comparison")
    mode.add_argument("--run", metavar="LABEL")
    mode.add_argument("--grade", metavar="LABEL")
    args = parser.parse_args()
    warnings.simplefilter("ignore", SyntaxWarning)
    if args.prepare or args.shift:
        prepare(args.prepare or args.shift, args.folder, shift=args.shift is not None)
    else:
        key = args.run or args.grade
        require(re.fullmatch("[a-z][a-z0-9-]{0,48}", key) is not None and key != "cases", "use a short label")
        selection = json.loads((args.folder / "cases.json").read_bytes())
        require(selection["tips"] == TIPS, "wrong projects")
        (attempt if args.run else grade)(args.folder, selection["cases"], key)
