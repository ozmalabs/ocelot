"""Pin a separate opportunity check. These repositories are read only as text."""
import argparse
import json
from pathlib import Path

from .keyword_history import select
from .sibling_history import prior


TIPS = {
    "boltons.git": "d31d821d56c8f7756af9c30a864077f2e5855321",
    "cachetools.git": "e1d6511a04d61a819c61691965b5bbdc7511418c",
    "click.git": "fb0a8e1a6283e5267478120a6cc0a01909fff3b0",
    "humanize.git": "5455ef847853c62582bcb03092e85b042ab45ad8",
    "lark.git": "68c8727e1ed13d07c267cd08b780c256b3fee63f",
    "markdown.git": "b0c93672fa16296f6b88c875f878eae93d981b20",
    "marshmallow.git": "3af05df9846b2727047b40b90df4c7e4e0b01095",
    "networkx.git": "48267e703e31b320b032213ee0a3ccc893a6e2d0",
    "packaging.git": "914ad35fce39be11e4c997aea03cfb57537f60aa",
    "parso.git": "eb39be03008100a707df6c361ced685c955fe154",
    "pydash.git": "462d2c1d962a12f5ac8be0aecfd17bbeae11ecb3",
    "pyparsing.git": "0c614e2d8a1d0d15e7b88b577dc71d0280210b0e",
    "sortedcontainers.git": "3ac358631f58c1347f1d6d2d92784117db0f38ed",
    "tinydb.git": "378f4af53c4f02fa70228fc21e2658fc2ec7c2db",
    "toolz.git": "451af60dec590a6010e2babdbf391ea8f815122f",
    "tqdm.git": "58cfdc637a73d96aa9b0869438727e6eb1e47585",
}


def included():
    exposed = prior("eacf9f76")

    def fresh(entry):
        path = Path(entry["path"])
        tests = {"tests", "test", "testing"}.intersection(path.parts)
        return not (tests or path.stem.startswith("test") or path.stem.endswith("_test")
                    or {entry["id"], entry["parent"]}.intersection(exposed))

    return fresh


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("libraries", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pins", type=Path, help="use an alternate JSON map of repository names to revisions")
    args = parser.parse_args()
    tips = json.loads(args.pins.read_bytes()) if args.pins else TIPS
    select(args.libraries, args.output, tips=tips, include=included())
