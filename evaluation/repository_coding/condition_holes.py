"""Teach from truth values of missing conditions. No sibling code is executed."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from contextlib import closing
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import tempfile
import warnings

from domains.function_site import _check_condition, _conditions
from substrate.world_adapter import WorldAdapter
from .binding_transfer import REPORT
from .condition_sites import LIMIT, files, truth
from .mixed_history import TIPS
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest, version


def grid(names, constants):
    # Include several witnesses for every interval and each tail.
    pool = {-LIMIT, -1, 0, 1, LIMIT}
    pool.update(k + i for k in constants for i in range(-3, 4) if abs(k + i) <= LIMIT)
    return [dict(zip(names, p, strict=True)) for p in product(sorted(pool), repeat=len(names))]


def cases(blob, text):
    raw = text.encode()
    lines = [0]
    for row in raw.split(b"\n"):
        lines.append(lines[-1] + len(row) + 1)
    for guard in _conditions(ast.parse(text)):
        if not isinstance(guard, ast.BoolOp) or len(guard.values) != 2:
            continue
        names = sorted({n.id for n in ast.walk(guard) if isinstance(n, ast.Name)})
        if not 1 <= len(names) <= 3 or not all(re.fullmatch("[a-z][a-z0-9_]*", key) and
                                                 key not in {"sum", "min", "max"} for key in names):
            continue
        try:
            _check_condition(guard, names)
        except ValueError:
            continue
        constants = sorted({truth(part, {}) for c in guard.values for part in (c.left, c.comparators[0])
                            if not isinstance(part, ast.Name)})
        if len(constants) > 3:
            continue
        start = lines[guard.lineno - 1] + guard.col_offset
        end = lines[guard.end_lineno - 1] + guard.end_col_offset
        if b"#" in raw[start:end]:
            continue
        points = grid(names, constants)
        result = [truth(guard, p) for p in points]
        if (len(set(result)) < 2 or any(result == [truth(c, p) for p in points] for c in guard.values)):
            continue
        address = f"{guard.lineno}:{guard.col_offset + 1}"
        key = digest([blob, address])
        order = sorted(range(len(points)), key=lambda i: digest([key, points[i]]))
        chosen = [next(i for i in order if result[i] is b) for b in (False, True)]
        chosen += [i for i in order if i not in chosen][:2]
        prompt = dict(name="limit", parameters=names, choices=constants, predicate=True,
                      examples=[dict(inputs=points[i], output=result[i]) for i in sorted(chosen)])
        target = dict(working=(raw[:start] + b"False" + raw[end:]).decode(), path="unit.py", target_site=address)
        held = dict(form=type(guard.op).__name__, address=address, start=start, end=end,
                    expression=raw[start:end].decode())
        yield key, prompt, target, held


def prepare(root, folder):
    folder.mkdir(mode=0o700)
    seen = {r["blob"] for name in ("first", "shift")
            for r in json.loads((REPORT / f"conditions-{name}.json").read_bytes())["cases"]}
    require(len(seen) == 82, "wrong exclusions")
    selected = {}
    counts = Counter()
    items = sorted((order, blob, name, path) for name, tip in TIPS.items()
                   for order, blob, path in files(root / name, tip))
    for _, blob, name, path in items:
        if blob in seen:
            continue
        seen.add(blob)
        try:
            source = version(root / name, TIPS[name], path)
            if source.startswith("\ufeff") or "\r" in source.replace("\r\n", ""):
                continue
            case = min(cases(blob, source), default=None)
        except (UnicodeError, SyntaxError, RecursionError):
            continue
        if not case:
            continue
        key, prompt, target, held = case
        if counts[held["form"]] >= 24:
            continue
        counts[held["form"]] += 1
        sample = dict(prompt=prompt, target=target, held=held)
        write(folder / f"{key}.json", sample)
        selected[key] = dict(blob=blob, project=name, content=digest(sample))
        if sum(counts.values()) == 48:
            break
    print(write(folder / "selection.json", dict(tips=TIPS, cases=selected)))


def teach(folder, prompt, target, teacher, *, budget=12):
    checkpoint = folder / "study"
    with closing(WorldAdapter(seeds=())) as agent:
        try:
            reply = agent.learn_function(**prompt, **target)
        except ValueError as error:
            return dict(status="unavailable", message=str(error), answers=[])
        agent.save(checkpoint)
    answers = []
    while reply.get("question") and len(answers) < budget:
        point = reply["question"]["inputs"]
        output = teacher(point)
        answers.append(dict(inputs=point, output=output))
        with closing(WorldAdapter.load(checkpoint)) as agent:
            reply = agent.answer_function(reply["request_id"], output, **target)
            agent.save(checkpoint)
    result = dict(status=reply["status"], answers=answers, pending=bool(reply["question"]),
                  patch=reply.get("patch", ""), source=reply["source"])
    require(not (result["patch"] and result["pending"]), "open question")
    return result


def check(folder, answer, target, correct, held, points):
    if answer["status"] == "unavailable":
        return "unavailable"
    if answer["pending"]:
        return "question"
    if target:
        if not answer["patch"]:
            return "withheld"
        path = folder / "unit.py"
        raw = target["working"].encode()
        path.write_bytes(raw)
        subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=folder,
                       input=answer["patch"].encode(), check=True, timeout=15)
        actual = path.read_bytes()
        start = held["start"]
        require(raw[start:start + 5] == b"False", "missing placeholder")
        suffix = raw[start + 5:]
        if actual[:start] != raw[:start] or not actual.endswith(suffix):
            return "outside"
        replacement = actual[start:len(actual) - len(suffix)].decode()
        expr = ast.parse(f"({replacement})", mode="eval").body
    else:
        if not answer["source"]:
            return "withheld"
        expr = ast.parse(answer["source"]).body[0].body[0].value
    if not all(truth(expr, p) is truth(correct, p) for p in points):
        return "wrong"
    return "exact" if target and replacement == held["expression"] else "correct"


def run(folder, output):
    selection = json.loads((folder / "selection.json").read_bytes())
    require(selection["tips"] == TIPS, "wrong tips")
    results = []
    for key, item in selection["cases"].items():
        data = json.loads((folder / f"{key}.json").read_bytes())
        require(digest(data) == item["content"], "wrong exercise")
        prompt, target, held = (data[k] for k in ("prompt", "target", "held"))
        correct = ast.parse(f"({held['expression']})", mode="eval").body
        points = grid(prompt["parameters"], prompt["choices"])
        row = dict(project=item["project"], blob=item["blob"], form=held["form"],
                   inputs=len(points), address=held["address"])
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            for mode, context in (("file", target), ("alone", {})):
                attempt = teach(directory, prompt, context, lambda p: truth(correct, p))
                row[mode] = check(directory, attempt, context, correct, held, points)
                row[mode + "_answers"] = len(attempt["answers"])
                if mode == "file" and row[mode] in ("exact", "correct"):
                    filled = dict(target, working=(directory / "unit.py").read_bytes().decode())
                    repeat = teach(directory, prompt, filled, lambda p: truth(correct, p))
                    require(repeat.get("status") != "unavailable" and not repeat["patch"], "repeat")
                    row["repeat_answers"] = len(repeat["answers"])
        results.append(row)
        print(len(results), row["form"], row["file"], row["alone"], flush=True)
    counts = {k: Counter(row[k] for row in results) for k in ("project", "form", "file", "alone")}
    counts.update({k: sum(r.get(k, 0) for r in results) for k in ("file_answers", "alone_answers", "repeat_answers")})
    print(write(output, dict(selection=digest(selection), counts=counts, results=results)))
    print(json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    mode.add_argument("--run", type=Path, metavar="OUTPUT")
    args = parser.parse_args()
    warnings.simplefilter("ignore", SyntaxWarning)
    if args.prepare:
        prepare(args.prepare, args.folder)
    else:
        run(args.folder, args.run)
