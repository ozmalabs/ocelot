"""Compare historical callers after teaching the graph to parameterize one literal."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from .inputs import digest, git, sha, version
from .keyword_constructor import substitute
from .keyword_worker import attempt, outcomes


SDK = "02be9ca1186228ec2cdf96c12315a1a780c2989f"
BASE = "87cdc8dff82478fa6478d681fcad2579b2bcba7e"
FUNCY = "441d6ced845ae493659b13ba61cb1123892631c7"
OLDER = "dd6a7e06e51ce466161568e934cfacf816b30796"
FUNCTIONS = (("requirements", "_validated_requests"), ("schedule_live", "_validate_trial"),
             ("dependencies", "_dependencies"))
SUITE = "test_ozmapack_owner_scale.py"
CASES = (("order", "items", "total", ""), ("move", "data", "bound", "source, "))


def teach(state, *, reverse=False, equal=False, ordinary=False):
    with closing(WorldAdapter(seeds=())) as world:
        lesson = None
        for fn, arg, option, prefix in reversed(CASES) if reverse else CASES:
            def example(revised):
                if ordinary:
                    param = f", {option}=None" if revised else ""
                    term = option if revised else "None"
                    use = f"wrap({arg}, [{term}])"
                else:
                    param = f", *, {option}=128" if revised else ""
                    term = option if revised else "128"
                    use = f"1 <= len({arg}) <= {term}"
                return f"def {fn}({'' if equal else prefix}{arg}{param}):\n    return {use}\n"

            result = world.preview_working_edits("sample.py", example(True), parent=example(False),
                                                unit="function_definition/*", within=True,
                                                instruction=f"vary {option}", lesson_id=lesson)
            lesson, = result["lesson_ids"]
        world.save(state)
        return result["pattern"]


def sdk_sources(repo, revision=SDK):
    tree = git(repo, "ls-tree", "-r", "--name-only", revision, "python/ozma_sdk").splitlines()
    return {p[7:]: version(repo, revision, p) for p in tree if p.endswith(".py")}


def sdk(repo, base, state):
    files = sdk_sources(repo)
    entry = base / SUITE
    entry.write_text(version(repo, SDK, "conformance/suites/python/" + SUITE))
    reference = outcomes(files, entry)
    require(len(reference["passed"]) == 7 and not reference["failed"], "changed SDK control")
    results = {}
    for suffix, fn in FUNCTIONS:
        path = "ozma_sdk/ozmapack_" + suffix + ".py"
        parent = version(repo, BASE, "python/" + path)
        restored = substitute(files[path], parent, fn)
        require(restored != files[path], "no gap in the supplied module")
        snapshot = {**files, path: restored}
        change, record = attempt(snapshot, entry, state, module=path, budget=6)
        measurements = outcomes({**snapshot, path: change}, entry)
        results[fn] = dict(path=path, target_was_parent=restored == parent, exact=change == files[path],
                           record=record, checks=measurements)
    return dict(parent=BASE, revision=SDK, files=digest(files), suite=sha(entry.read_bytes()),
                reference=reference, results=results)


# This release of Funcy imports Python 2 names. Run the unchanged function
# with those three dependencies bound and the original line numbers intact.
VISIBLE = """import ast
from itertools import chain, tee
from pathlib import Path
import unittest

source = Path(__file__).with_name("seqs.py")
fn, = [n for n in ast.parse(source.read_text()).body
       if isinstance(n, ast.FunctionDef) and n.name == "with_prev"]
izip = zip
exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), "exec"))


class Previous(unittest.TestCase):
    def test_old(self):
        self.assertEqual(list(with_prev([1, 3])), [(1, None), (3, 1)])

    def test_option(self):
        self.assertEqual(list(with_prev([2, 7], fill=0)), [(2, 0), (7, 2)])
"""
HELD = """
    def test_iterator(self):
        sentinel = object()
        values = list(with_prev(iter(["a", "b", "c"]), sentinel))
        self.assertEqual(values, [("a", sentinel), ("b", "a"), ("c", "b")])

    def test_empty(self):
        self.assertEqual(list(with_prev([], fill="start")), [])
"""


def funcy(repo, base, state):
    path = "funcy/seqs.py"
    module = "seqs.py"
    text = version(repo, OLDER, path)
    entry = base / "test_previous.py"
    entry.write_text(VISIBLE)
    change, record = attempt({module: text}, entry, state, module=module, budget=6)
    reference = version(repo, FUNCY, path)
    entry.write_text(VISIBLE + HELD)
    checks = {k: outcomes({module: v}, entry) for k, v in
              (("original", text), ("proposal", change), ("reference", reference))}
    require(len(checks["reference"]["passed"]) == 4 and len(checks["original"]["failed"]) == 3,
            "changed Funcy controls")
    return dict(parent=OLDER, revision=FUNCY, path=path, visible=sha(VISIBLE.encode()), held=sha(HELD.encode()),
                reference=sha(reference.encode()), exact=reference == change, record=record, checks=checks)


def run(repo, *, reverse=False, equal=False, ordinary=False):
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        state = base / "trained"
        pattern = teach(state, reverse=reverse, equal=equal, ordinary=ordinary)
        study = funcy if ordinary else sdk
        return dict(pattern=pattern, **study(repo, base, state))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--equal", action="store_true", help="omit the extra parameter in the second example")
    parser.add_argument("--funcy", action="store_true", help="show an ordinary argument and a list element")
    args = parser.parse_args()
    print(write(args.output, run(args.repo, reverse=args.reverse, equal=args.equal, ordinary=args.funcy)))
