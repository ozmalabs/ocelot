"""Preflight a disjoint cohort of the pinned iterator history without loading a learner."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess

from ..repair.fixtures import write
from . import inputs, prepare


INDEX = "123eea4d049fe152ff3c2bfaae9e57ee74ebf9f7b110df6c7271b137c1f7d7df"
EXPOSED = frozenset(range(66)) | {76, 143}
LIMIT = 10


def revisions(row):
    return {row["parent"], row["id"]}


def unused(rows, excluded):
    reserved = set().union(*(revisions(rows[i]) for i in sorted(excluded)))
    return [r for r in rows if reserved.isdisjoint(revisions(r))]


def select(repo, six, rows):
    selected, rejected, used = [], [], set()
    for row in rows:
        if not used.isdisjoint(revisions(row)):
            result = "reused revision"
        else:
            try:
                result = prepare.check(repo, row, six)
            except (ValueError, SyntaxError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                result = type(exc).__name__
        if isinstance(result, str):
            rejected.append([row["id"], result])
            continue
        selected.append(result)
        used.update(revisions(row))
        if len(selected) == LIMIT:
            break
    return selected, rejected


def preflight(repo, six, destination):
    rows = inputs.candidates(repo)
    if inputs.digest(rows) != INDEX or inputs.sha(six.read_bytes()) != inputs.SIX_SHA:
        raise ValueError("expected the pinned history and six module")
    pending = unused(rows, EXPOSED)
    selected, rejected = select(repo, six, pending)
    data = dict(schema="ocelot.native.library.v1", history=inputs.ITERATORS, order=inputs.ORDER,
                index=INDEX, omitted=sorted(EXPOSED), candidates=len(pending), library=selected, excluded=rejected)
    pin = write(destination, data)
    print(f"{len(selected)} selected of {len(pending)} candidates, {len(rejected)} skipped")
    print(dict(Counter(reason for _, reason in rejected)))
    print(pin)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("six", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    preflight(args.repo, args.six, args.output)
