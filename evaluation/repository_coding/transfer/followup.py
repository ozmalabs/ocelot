"""Final library comparison. Never inspect the private responses before sealing all four runs."""
import argparse
import json
from pathlib import Path

from domains.repository_checks import sha
from ..repair.fixtures import write
from . import grade, prepare, seal
from .inputs import ITERATORS, ORDER

PRIOR = Path(__file__).resolve().parents[2] / "reports/ocelot_transfer_20261227/selection.json"
BASELINE = "031edfe7b469504ccbaa08b7e82999616165f5b7"
CURRENT = "a3572c9c61097a7f7fe6fff59c9b922db9c798de"
# Pin the repeatable preflight before running either editor.
SELECTION = "9319eda7dcf68f6047cd2791fa05bc49f4a8a257aad21364536f93b0c7d5840c"


def previous():
    first = seal.selected(PRIOR)
    used = {row["id"] for row in first["library"]} | {key for key, reason in first["excluded"]}
    if len(used) != 20:
        raise ValueError("unexpected original inventory")
    return used


def preflight(args):
    rows, skipped = prepare.choose(args.repo, args.six, previous=previous())
    return write(args.output, dict(schema="ocelot.transfer.followup.v1", prior_sha256=seal.SELECTION,
                                   history=ITERATORS, order=ORDER, excluded=skipped, library=rows))


def selected(path):
    raw = path.read_bytes()
    if sha(raw) != SELECTION:
        raise ValueError("follow-up selection changed")
    data = json.loads(raw)
    keys = [r["id"] for r in data["library"]] + [key for key, reason in data["excluded"]]
    if (data["schema"] != "ocelot.transfer.followup.v1" or data["prior_sha256"] != seal.SELECTION
            or data["history"] != ITERATORS or data["order"] != ORDER or len(data["library"]) != 10
            or len(set(keys)) != len(keys) or previous().intersection(keys)):
        raise ValueError("unexpected or reused follow-up inputs")
    return {"library": data["library"]}


def conditions(group):
    if group != "library":
        raise ValueError("only library changes are in the follow-up")
    return [(mode, editor) for mode in ("ticket", "public") for editor in ("baseline", "current")]


def run(args):
    if args.action == "prepare":
        return preflight(args)
    groups = selected(args.selection)
    if args.action == "seal":
        if args.revision != CURRENT or args.baseline_revision != BASELINE:
            raise ValueError("unexpected editor revisions")
        if sha(args.baseline.read_bytes()) == sha(args.editor.read_bytes()):
            raise ValueError("expected distinct editors")
        return seal.collect(args, groups, SELECTION, BASELINE, conditions)
    return grade.evaluate(args, groups, SELECTION, conditions, {"baseline": BASELINE, "current": CURRENT})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "seal", "grade"):
        action = actions.add_parser(name)
        for option in ("repo", "six", "output"):
            action.add_argument("--" + option, type=Path, required=True)
        if name != "prepare":
            action.add_argument("--selection", type=Path, required=True)
            action.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
        if name == "seal":
            for prefix, option in (("", "editor"), ("baseline-", "baseline")):
                action.add_argument("--" + option, type=Path, required=True)
                action.add_argument("--" + prefix + "revision", required=True)
        if name == "grade":
            action.add_argument("--submissions", type=Path, required=True)
    print(run(parser.parse_args()))


if __name__ == "__main__":
    main()
