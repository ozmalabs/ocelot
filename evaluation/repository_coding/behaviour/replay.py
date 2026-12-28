"""Repeat the exposed library exercise with both editors. This is development data."""
import argparse
from pathlib import Path

from ..run import require
from ..transfer import followup, grade, seal
from .cases import BASE

REVISED = "c2e04ca76a3d600cefa6b29556c35d95dcd7934c"
PRIOR = followup.PRIOR.parent / "holdout/selection.json"


def replay(args):
    groups = followup.selected(PRIOR)
    args.revision = REVISED
    args.submissions = args.output / "submissions.json"
    args.output.mkdir(mode=0o700)
    args.output = args.submissions
    revisions = {"baseline": BASE, "current": REVISED}
    require(len({m["binary_sha256"] for m in seal.editors(args, BASE).values()}) == 2,
            "use distinct builds of both specified revisions")
    print(seal.collect(args, groups, followup.SELECTION, BASE, followup.conditions))
    args.output = args.output.with_name("grade.json")
    return grade.evaluate(args, groups, followup.SELECTION, followup.conditions, revisions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name, revision in [("baseline", BASE), ("editor", REVISED)]:
        parser.add_argument("--" + name, type=Path, required=True, help="trusted editor built at " + revision)
    for name in ("repo", "six", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    print(replay(parser.parse_args()))


if __name__ == "__main__":
    main()
