"""Give two different lessons and observe only the call through the outer function."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from ..repair.fixtures import write
from ..run import require
from .inputs import digest, sha, version
from .keyword_constructor import substitute
from .keyword_worker import attempt, outcomes
from .parameter_defaults import BASE, SDK, SUITE, sdk_sources
from .validated_option import BOUNDARIES, MODULE, PAIR, sequence, teach


FRONT = """import unittest
from types import SimpleNamespace
from ozma_sdk import ozmapack_dependencies as dep


class Front(unittest.TestCase):
    def test_forward(self):
        for limit in (1, 1152):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "invalid pin count"):
                dep._large_inventory(SimpleNamespace(id='demo'), 'demo', [None] * (limit + 1),
                                     1, 1, 1, owner_limit=limit)
"""
DEFAULT = """
    def test_original(self):
        with self.assertRaisesRegex(ValueError, "invalid pin count"):
            dep._large_inventory(SimpleNamespace(id='demo'), 'demo', [None] * 129, 1, 1, 1)
"""
IDENTITY = """
    def test_package(self):
        with self.assertRaisesRegex(ValueError, "wrong package"):
            dep._large_inventory(SimpleNamespace(id='other'), 'demo', [None] * 129, 1, 1, 1)
"""


def run(repo, *, reverse=False, equal=False):
    files = sdk_sources(repo)
    original = version(repo, BASE, "python/" + MODULE)
    before = substitute(files[MODULE], original, "_large_inventory", "_dependencies")
    snapshot = {**files, MODULE: before}
    results = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        state = root / "class"
        entry, outer, limits = root / SUITE, root / "test_front.py", root / "test_limits.py"
        entry.write_text(version(repo, SDK, "conformance/suites/python/" + SUITE))
        limits.write_text(BOUNDARIES)
        teach(state, reverse=reverse, equal=equal)
        initial = outcomes(snapshot, entry)
        reference = outcomes(files, entry)
        require(len(reference["passed"]) == len(initial["failed"]) == 7, "changed SDK controls")

        def score(key, answer, tests):
            updated, record = answer
            candidate = {**files, MODULE: updated}
            results[key] = dict(record=record, exact=updated == files[MODULE], visible=sha(tests.read_bytes()),
                                boundaries=outcomes(candidate, limits), upstream=outcomes(candidate, entry))

        def infer(tests, follow=True):
            return attempt(snapshot, tests, state, follow=follow, module=MODULE, budget=16, locations=True)

        outer.write_text(FRONT + DEFAULT)
        score("legacy", infer(outer), outer)
        outer.write_text(FRONT + IDENTITY)
        score("direct", infer(outer, False), outer)
        score("outer", infer(outer), outer)
        score("upstream", infer(entry), entry)
        score("instructed", sequence(snapshot, entry, state, PAIR, together=True), entry)
    return dict(parent=BASE, revision=SDK, module=MODULE, input=digest(snapshot), budget=16,
                initial=initial, reference=reference, target=sha(files[MODULE].encode()), results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true", help="reverse each pair of examples")
    parser.add_argument("--equal", action="store_true", help="use equally short examples")
    args = parser.parse_args()
    print(write(args.output, run(args.repo, reverse=args.reverse, equal=args.equal)))
