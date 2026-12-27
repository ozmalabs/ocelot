"""Run from the Ocelot root with pinned local repositories."""
import argparse
from pathlib import Path

from . import counterchecks, grade, prepare, seal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "seal", "grade", "review"):
        action = actions.add_parser(name)
        for option in ("repo", "exercises", "six", "output"):
            action.add_argument("--" + option, type=Path, required=True)
        if name != "prepare":
            action.add_argument("--siblings", type=Path, required=name != "review")
            action.add_argument("--selection", type=Path, required=True)
            action.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
        if name == "seal":
            action.add_argument("--editor", type=Path, required=True)
            action.add_argument("--revision", required=True)
            action.add_argument("--baseline", type=Path, required=True)
        if name in ("grade", "review"):
            action.add_argument("--submissions", type=Path, required=True)
    args = parser.parse_args()
    if args.action == "prepare":
        print(prepare.prepare(args.repo, args.exercises, args.six, args.output))
    elif args.action == "seal":
        print(seal.seal(args))
    elif args.action == "review":
        print(counterchecks.review(args))
    else:
        print(grade.grade(args))


if __name__ == "__main__":
    main()
