"""Offline study. Only the parent and two demonstrations enter the agent."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile
import time

from domains.repository_checks import sha
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history, worked_inputs as worked
from .transfer.inputs import digest, version

TIPS = {
    "ozagia": "1b954697225837a25aee27239e46eceafc8d1e99",
    "ozma-sdk": "f2a1d5615802fe67c6188db119092d7d4c4ddb9c",
    "ozma": "25d5a2a239694fb02f7bd75661c095f02ecda65d",
    "ozmaos": "79a23f6cc4f7800079b5ab4be22eba131f2309a5",
    "ozmastudio": "ad76155ce4cff44302fac5e2946ccce6b2e59b67",
}
SIZES = range(2, 65)
REPORT = Path(__file__).resolve().parents[1] / "reports" / "ocelot_native_20261229"


def teach(before, examples):
    rows = before.split("\n")
    for line, old, new in examples:
        body = rows[line - 1]
        require(body.lstrip(" ") == old, "wrong example location")
        rows[line - 1] = body.removesuffix(old) + new
    return "\n".join(rows)


def select(siblings, folder):
    """Generate disposable inputs. No target count or later changes in those files."""
    saved = REPORT / "selection.json"
    # Once published, replay the original exposure labels with no dependency
    # on other branches or a moving inventory of previous studies.
    earlier = ({row["id"] for row in json.loads(saved.read_bytes())["files"] if row["prior"]}
               if saved.exists() else history.prior("a58ee2b8") | history.prior("a6fbc0a0"))
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    examples, contents, selected, counts = set(), set(), [], {}
    for name, tip in sorted(TIPS.items()):
        repo = siblings / name
        rows, _ = worked.inventory(repo, tip, set(), SIZES, window=2000)
        totals, commits = Counter(), set()
        for row in rows:
            if row["id"] in commits:
                totals["repeated_commit"] += 1
                continue
            result = worked.load(repo, row, SIZES, adjacent=True)
            if isinstance(result, str):
                totals[result] += 1
                continue
            item, expected = result
            before, path = item["source"], item["path"]
            key = (sha(before.encode()), expected)
            if key in contents:
                totals["duplicate_pair"] += 1
                continue
            edits = worked.pairs(before, version(repo, row["id"], path), SIZES, adjacent=True)
            given = edits[:2]
            fingerprint = digest([pair[1:] for pair in given])
            working = teach(before, given)
            pin = write(folder / (row["id"] + ".json"),
                        {"path": path, "parent": before, "working": working})
            selected.append(dict(row, project=name, prior=row["id"] in earlier,
                                 repeated_examples=fingerprint in examples, input_sha256=pin,
                                 target_sha256=expected,
                                 example_bytes=sum(len(s.encode()) for _, *pair in given for s in pair)))
            totals["selected"] += 1
            examples.add(fingerprint)
            contents.add(key)
            commits.add(row["id"])
        counts[name] = dict(totals)
        print(name, totals)
    result = {"tips": TIPS, "counts": counts, "files": selected}
    if saved.exists():
        require(result == json.loads(saved.read_bytes()), "changed selection")
    print(write(folder / "selection.json", result))


def case(folder, entry):
    raw = (folder / (entry["id"] + ".json")).read_bytes()
    require(sha(raw) == entry["input_sha256"], "changed demonstration")
    return json.loads(raw)


def attempt(item, checkpoint):
    from contextlib import closing
    from domains import binding_transfer, code_practice
    from substrate.world_adapter import WorldAdapter

    with closing(WorldAdapter(seeds=())) as agent:
        try:
            proposal = code_practice.preview(agent, **item)
        except ValueError as exc:
            return {"status": "refusal", "reason": str(exc), "patch": ""}
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        lesson, = agent.s.nodes("BindingPractice")
        old, = agent.s.nodes("BindingRequest")
        original = agent.s.node(old)["attrs"]
        receipt = original["document"]
        require(original["archived"] and receipt["sha256"] == sha(item["working"].encode()),
                "request lost its working input")
        lang = code_practice.LANGUAGE[Path(item["path"]).suffix]
        source = code_practice.lines(item["working"], lang)
        rows = [row for n, row in enumerate(source, 1) if n not in proposal["given"] and row.fields]
        trial = binding_transfer.request(agent, lesson, (row.fields for row in rows),
                                         contexts=(row.context for row in rows), document=receipt)
        response = agent.s.node(trial)["attrs"]
        proposal["stable"] = (
            original == response and len(agent.s.nodes("BindingPattern")) == 1
            and agent.s.neighbours(old, "used_binding_pattern")
            == agent.s.neighbours(trial, "used_binding_pattern"))
        proposal["bytes"] = checkpoint.stat().st_size
    return proposal


def submit(folder, output):
    selection = (REPORT / "selection.json").read_bytes()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    responses = {}
    with tempfile.TemporaryDirectory() as tmp:
        for entry in json.loads(selection)["files"]:
            item = case(folder, entry)
            start = time.monotonic()
            proposal = attempt(item, Path(tmp) / "checkpoint")
            elapsed = round(1000 * (time.monotonic() - start))
            responses[entry["id"]] = write(output / (entry["id"] + ".json"), proposal)
            print(len(responses), elapsed, "ms")
    print(write(output / "first.json", {"selection": sha(selection), "responses": responses}))


def apply(item, proposal):
    starting = item["working"]
    if proposal["status"] == "refusal":
        require(not proposal["patch"], "patch on parser refusal")
        return starting
    require(sha(starting.encode()) == proposal["before"], "changed starting file")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / item["path"]
        require(path.resolve().is_relative_to(tmp), "invalid source path")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(starting.encode())
        if proposal["patch"]:
            subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"],
                           cwd=tmp, input=proposal["patch"].encode(), check=True, timeout=20)
        actual = path.read_bytes()
    require(sha(actual) == proposal["after"], "wrong result after independent patch application")
    return actual.decode()


def literal(working, pair):
    rows = working.split("\n")
    for i, body in enumerate(rows, 1):
        key = body.lstrip(" ")
        options = {new for _, old, new in pair if key == old}
        if len(options) == 1 and i not in {pos for pos, _, _ in pair}:
            rows[i - 1] = body.removesuffix(key) + options.pop()
    return "\n".join(rows)


def score(working, actual, target, pair):
    lines = zip(working.split("\n"), actual.split("\n"), target.split("\n"), strict=True)
    correct = wrong = remaining = 0
    for index, (old, got, expected) in enumerate(lines, 1):
        if index in {pos for pos, _, _ in pair}:
            require(old == got == expected, "demonstration changed")
        remaining += old != expected
        correct += old != got == expected
        wrong += old != got != expected
    status = ("wrong" if wrong else "withheld" if not correct
              else "complete" if actual == target else "partial")
    return status, remaining, correct, wrong


def grade(siblings, folder, output):
    raw = (output / "first.json").read_bytes()
    seal = json.loads(raw)
    selected = (REPORT / "selection.json").read_bytes()
    require(seal["selection"] == sha(selected), "changed selection")
    totals, outcomes = {}, {}
    for entry in json.loads(selected)["files"]:
        key = entry["id"]
        item = case(folder, entry)
        receipt = (output / (key + ".json")).read_bytes()
        require(sha(receipt) == seal["responses"][key], "changed proposal")
        response = json.loads(receipt)
        working = item["working"]
        pair = worked.pairs(item["parent"], working, (2,), adjacent=True)
        target = version(siblings / entry["project"], key, entry["path"])
        require(sha(target.encode()) == entry["target_sha256"], "changed target")
        group = ("prior" if entry["prior"] else "other") + ("_control" if working == target else "")
        table = totals.setdefault(group, {"native": Counter(), "literal": Counter()})
        row = {"group": group, "pattern": response.get("pattern", response["status"])}
        for name, candidate in [("native", apply(item, response)), ("literal", literal(working, pair))]:
            status, required, correct, wrong = score(working, candidate, target, pair)
            table[name].update({status: 1, "files": 1, "remaining": required,
                                "correct_lines": correct, "wrong_lines": wrong})
            row[name] = [status, correct, wrong]
        outcomes[key] = row
    require(outcomes.keys() == seal["responses"].keys(), "incomplete comparison")
    print(json.dumps(totals, sort_keys=True, indent=1))
    print(write(output / "grade.json", {"submissions": sha(raw), "summary": totals,
                                        "outcomes": outcomes}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("select", "submit", "grade"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    if args.stage == "select":
        select(args.siblings, args.folder)
    elif not args.output:
        parser.error("--output is required after selection")
    elif args.stage == "submit":
        submit(args.folder, args.output)
    else:
        grade(args.siblings, args.folder, args.output)


if __name__ == "__main__":
    main()
