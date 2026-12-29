"""Offline study. Only the parent and two demonstrations enter the agent."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("select",))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    select(args.siblings, args.folder)


if __name__ == "__main__":
    main()
