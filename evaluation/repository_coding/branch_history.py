"""One example per eligible side-branch change, with disjoint files and first examples."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer import worked_inputs as worked
from .transfer.inputs import digest, version

# The four additional references in the separate editor study at a6fbc0a0.
# The study need not be present in this checkout.
EARLIER = {
    "024c4519fd4949cad70efaf76fed6de410a85197",
    "1541fc90a300ec7580b7fbb58146055aa8d39ce6",
    "50f348a26ae605ca162b1dbe0598ed3c05ae80b9",
    "72851ff0beda7fd6bc20ecc1022adbd3aa0658f9",
}
SIZES = range(1, 65)


def history(siblings, development, out):
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = json.loads((study.REPORT / "single-first.json").read_bytes())
    earlier = units.checked(development / "selection.json", manifest["selection"])
    contents, examples, paths = set(), set(), set()
    prior = study.history.prior("b30541b6") | EARLIER
    for key, row in earlier.items():
        if not row["unit"]:
            item = units.checked(development / (key + ".json"), row["input"])
            target = units.checked(development / (key + ".held"), row["held"])
            example, = worked.pairs(item["parent"], item["working"], (1,), adjacent=True)
            examples.add(digest(example[1:]))
            contents.update([study.sha(t.encode()) for t in (item["parent"], target)])
            paths.add(item["path"])
    roster, counts, sources = {}, {}, {}
    for project, tip in sorted(study.TIPS.items()):
        repo = siblings / project
        rows, _ = worked.inventory(repo, tip, prior, SIZES, branches=True)
        tally = counts[project] = Counter()
        used = set()
        for row in rows:
            revision, path = row["id"], row["path"]
            tally["candidates"] += 1
            if revision in used:
                tally["repeated_commit"] += 1
                continue
            result = worked.load(repo, row, SIZES, adjacent=True)
            if isinstance(result, str):
                tally[result] += 1
                continue
            sample, expected = result
            before = sample["source"]
            old = study.sha(before.encode())
            example = (sample["line"], sample["old"], sample["new"])
            fingerprint = digest(example[1:])
            if old in contents or expected in contents:
                tally["same_file"] += 1
                continue
            if fingerprint in examples:
                tally["same_example"] += 1
                continue
            target = version(repo, revision, path)
            working = study.teach(before, [example])
            item = dict(path=path, parent=before, working=working)
            key = digest([revision, path])
            require(key not in roster and study.sha(target.encode()) == expected, "changed source")
            group = "controls" if target == working else "lines"
            roster[key] = dict(group=group, unit=None, input=write(out / (key + ".json"), item),
                               held=write(out / (key + ".held"), target))
            sources[key] = dict(project=project, revision=revision, path=digest(path),
                                seen_path=path in paths, group=group)
            tally[group] += 1
            contents.update([old, expected])
            examples.add(fingerprint)
            paths.add(path)
            used.add(revision)
        print(project, dict(tally))
    pin = write(out / "selection.json", roster)
    print(write(out / "history.json", dict(selection=pin, tips=study.TIPS, counts=counts, sources=sources)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("development", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    history(args.siblings, args.development, args.output)
