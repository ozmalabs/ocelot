"""Local sampling, answer collection and held-out grading for the repair study."""
import argparse
from pathlib import Path

from .development import replay
from .fixtures import fetch
from .grade import grade, sdk_grade
from .seal import run
from .select_cases import prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    options = {
        "select": "parquet public",
        "fetch": "public repo",
        "ticket": "public repo editor original output",
        "sdk": "repo editor original output",
        "assisted": "public repo editor first parquet python deps output",
        "grade": "public repo first assisted parquet python deps output",
        "development": "public repo editor parquet python deps output",
        "sdk-grade": "repo first output",
    }
    for action, flags in options.items():
        command = commands.add_parser(action)
        for name in flags.split():
            command.add_argument("--" + name, type=Path, required=True)
        if "editor" in flags:
            command.add_argument("--revision", required=True, help="frozen source commit for the editor")
        if action == "ticket":
            command.add_argument("--previous", type=Path, help="first repair editor for the next cohort")
        if action == "select":
            command.add_argument("--offset", type=int, choices=(0, 10), default=0)
        if "output" in flags and action != "sdk-grade":
            command.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    args = parser.parse_args()
    if args.action == "select":
        prepare(args.parquet, args.public, args.offset)
    elif args.action == "fetch":
        fetch(args.public, args.repo)
    elif args.action == "grade":
        grade(args)
    elif args.action == "development":
        replay(args)
    elif args.action == "sdk-grade":
        sdk_grade(args)
    else:
        run(args)


if __name__ == "__main__":
    main()
