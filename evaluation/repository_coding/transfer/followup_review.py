"""Post-submission check of the sole proposed change. No effect on automatic credit."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from domains.repository_checks import sha
from ..repair.fixtures import write
from . import followup, grade, seal
from .inputs import methods


PROBES = """import unittest
from itertools import product
from more_itertools import product_index


class Review(unittest.TestCase):
    def test_all_positions(self):
        for n in range(5):
            axes = [range(3)] * n
            for expected, item in enumerate(product(*axes)):
                self.assertEqual(product_index(iter(item), *map(iter, axes)), expected)

    def test_duplicate_choices(self):
        self.assertEqual(product_index(iter('aa'), 'baab', 'ca'), 3)

    def test_absent(self):
        with self.assertRaises(ValueError):
            product_index(iter((9,)), range(4))

    def test_empty_pool(self):
        with self.assertRaises(ValueError):
            product_index(iter((1,)), iter(()))

    def test_wrong_arity(self):
        for choices in ([], [1, 2]):
            with self.assertRaises(ValueError):
                product_index(iter(choices), [1])

    def test_single_pass(self):
        class Once:
            def __iter__(self):
                if hasattr(self, 'opened'):
                    raise AssertionError("reused")
                self.opened = True
                return iter((3, 1))
        self.assertEqual(product_index(Once(), Once(), Once()), 1)

    def test_sequence(self):
        self.assertEqual(product_index((2, 3), [1, 2], [3, 4]), 2)
"""
# Deliberately outside the ordinary contract. An invalid __iter__ can
# terminate map(tuple, args) early instead of producing one pool per argument.
EDGE = """
    def test_truncates_before_the_last_pool(self):
        class Invalid:
            def __iter__(self):
                raise StopIteration
        self.assertEqual(product_index((2,), (2,), Invalid()), 0)
"""


def observe(case, files):
    path = "review_product.py"
    code = PROBES + EDGE
    probe = replace(case, fixtures={**case.fixtures, path: code}, names=methods(path, code))
    outcomes = probe.measure(files)
    truncated = outcomes.pop("review_product.Review.test_truncates_before_the_last_pool")
    return dict(ordinary=outcomes, accepts_truncated_pools=truncated)


def review(args):
    inputs = followup.selected(args.selection)
    sealed = args.submissions.read_bytes()
    manifest = json.loads(sealed)
    report = json.loads(args.grade.read_bytes())
    if manifest["selection_sha256"] != followup.SELECTION or report["submissions_sha256"] != sha(sealed):
        raise ValueError("measure the sealed comparison first")
    rows = inputs["library"]
    entries = manifest["groups"]["library"]
    assessed = report["groups"]["library"]["cases"]
    proposals = []
    for row, entry, result in zip(rows, entries, assessed, strict=True):
        if entry["id"] != row["id"] or result["id"] != row["id"]:
            raise ValueError("different tasks")
        if any(r["status"] == "proposed" for r in result["runs"].values()):
            proposals.append((row, entry))
    (row, entry), = proposals
    if not row["id"].startswith("5a1d64d1"):
        raise ValueError("the additional checks only concern product_index")
    case = seal.load_case(args, "library", row, reference=True)
    result = dict(schema="ocelot.transfer.followup.review.v1", id=row["id"],
                  submissions_sha256=sha(sealed), probes_sha256=sha((PROBES + EDGE).encode()),
                  parent=observe(case, case.source), reference=observe(case, case.reference), candidates={})
    folder = args.submissions.with_suffix(".private")
    for _, key, answer in grade.runs(entry, "library", folder, case.ticket, case.source, followup.conditions):
        change = grade.patch(case.source, answer)
        if change:
            files = {**case.source, change["path"]: change["updated"]}
            result["candidates"][key] = dict(patch_sha256=sha(answer["patch"].encode()), **observe(case, files))
    return write(args.output, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "six", "selection", "grade", "submissions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    print(review(parser.parse_args()))


if __name__ == "__main__":
    main()
