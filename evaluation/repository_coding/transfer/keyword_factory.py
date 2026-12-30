"""Try one nested edit on a library with and without its updated callee."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from ..repair.fixtures import write
from ..run import require
from .inputs import digest, sha, version
from .keyword_history import BASIC, MORE, FACTORIES, teach
from .keyword_worker import attempt, outcomes

PARENT = "91d5429503af797adf2b6baf360b20a6ced5d675"
REVISION = "da5819a863791ea6d272261d95743728e4f7a942"
MODULE = "cachetools/__init__.py"
HELPER = "cachetools/_cachedmethod.py"
SUITE = """import unittest
from threading import Condition
from cachetools import cachedmethod


class Counter:
    def __init__(self):
        self.cache = {}
        self.lock = Condition()
        self.misses = 0
        self.observed = 0

    def read(self, value):
        self.misses += 1
        return value + 1

    def signal(self):
        self.observed += 1
        return self.lock


class Exercise(unittest.TestCase):
    def check(self, factory):
        read = factory(Counter.read)
        item = Counter()
        self.assertEqual(read(item, 7), 8)
        self.assertEqual(read(item, 7), 8)
        self.assertEqual(item.misses, 1)
        return item.observed

    def test_ordinary(self):
        decorator = cachedmethod(lambda item: item.cache)
        self.assertEqual(self.check(decorator), 0)

    def test_condition(self):
        decorator = cachedmethod(lambda item: item.cache, condition=Counter.signal)
        self.assertGreater(self.check(decorator), 0)
"""


def run(repo):
    original = {f"cachetools/{name}.py": version(repo, PARENT, f"src/cachetools/{name}.py")
                for name in ("__init__", "_cached", "_cachedmethod", "keys", "func")}
    supplied = {**original, HELPER: version(repo, REVISION, "src/" + HELPER)}
    with TemporaryDirectory() as tmp:
        state = Path(tmp) / "teaching"
        visible, held = Path(tmp) / "test_signal.py", Path(tmp) / "test_cachedmethod.py"
        visible.write_text(SUITE)
        teach(state, lessons=BASIC + MORE, factories=FACTORIES)
        withheld, no_helper = attempt(original, visible, state, module=MODULE, budget=22)
        proposed, ready = attempt(supplied, visible, state, module=MODULE, budget=22)
        reference = version(repo, REVISION, "src/" + MODULE)
        require(withheld == original[MODULE] and no_helper["status"] == "no_match", "unready helper")
        require(proposed == reference and ready["status"] == "selected", "unexpected checked proposal")
        held.write_text(version(repo, REVISION, "tests/" + held.name))
        checks = dict(parent=outcomes(original, visible), supplied=outcomes(supplied, visible),
                      missing=outcomes({**original, MODULE: proposed}, visible),
                      proposed=outcomes({**supplied, MODULE: proposed}, visible))
        for name in ("parent", "supplied"):
            require(len(checks[name]["passed"]) == len(checks[name]["failed"]) == 1, "unexpected baseline")
        require(checks["missing"]["failed"] and not checks["proposed"]["failed"]
                and len(checks["proposed"]["passed"]) == 2, "expected a dependency on the helper")
        upstream = outcomes({**supplied, MODULE: proposed}, held)
        require(len(upstream["passed"]) == 20 and not upstream["failed"], "upstream test failure")
        return dict(parent=PARENT, revision=REVISION, target=MODULE, helper=HELPER, supplied=digest(supplied),
                    target_sha256=sha(reference.encode()), entry_sha256=sha(visible.read_bytes()), visible=checks,
                    original_helper=no_helper, updated_helper=ready, upstream=upstream, held_sha256=sha(held.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(write(args.output, run(args.repo)))
