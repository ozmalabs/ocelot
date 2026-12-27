"""Blind setup. Report only counts until submissions have been frozen."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from ..repair.fixtures import write
from . import cases


def select(root, tips):
    rows, inventory = cases.ordered(root, tips)
    counts = Counter()
    chosen, screening = [], []
    for row in rows:
        group = row["group"]
        if counts[group] >= 10:
            continue
        try:
            result = cases.qualify(root, row)
        except (ValueError, SyntaxError, OSError, subprocess.SubprocessError, RecursionError):
            result = "setup"
        reason = result if isinstance(result, str) else "selected"
        screening.append(dict(id=row["id"], group=group, reason=reason))
        if reason == "selected":
            chosen.append(result)
            counts[group] += 1
    return dict(schema="ocelot.behaviour.selection.v1", order=cases.ORDER, tips=tips, inventory=inventory,
                screening=screening, cases=chosen)


def summary(manifest):
    return {group: dict(Counter(r["reason"] for r in manifest["screening"] if r["group"] == group))
            for group in cases.GROUPS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libraries", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--calibration", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("use a new file")
    manifest = select(args.libraries, cases.CALIBRATION if args.calibration else cases.TIPS)
    print(write(args.output, manifest), json.dumps(summary(manifest), sort_keys=True))


if __name__ == "__main__":
    main()
