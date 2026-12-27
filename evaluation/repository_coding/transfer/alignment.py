"""Measure one verified formula on two existing helpers with an injected rounding error."""
import argparse
import ast
from contextlib import closing
from pathlib import Path
import re
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha, unittest_checks, verify_proposal
from domains.repository_snapshot import read_commit
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from .grade import patch
from .inputs import tree, version


SDK = ("ozma-sdk", "83fbca9419e943aa5746b320dc470bf4544e106b",
       "python/ozma_sdk/ozmapack_disk.py")
OZAGIA = ("ozagia", "bf25ddf64aea08094f6cefee16b8e56e2c7d5b53",
          "src/ozagia/integrations/ozma/_delta/ozmapack_disk.py")
TIPS = {
    SDK[0]: SDK[1], OZAGIA[0]: OZAGIA[1],
    "ozma": "c10d1d44d5b36ccde29fcd6f56e7b0472c78b48e",
    "ozmaos": "79a23f6cc4f7800079b5ab4be22eba131f2309a5",
    "ozmastudio": "805e3949e3739e7e486c21e04e598c496faf96ae",
}
OMIT = re.compile("crypt|security|cipher|credential|auth|decrypt|secret|signing|malware|attack|keyring"
                  "|test|benchmark|example|fixture|demo|vendor", re.I)
START = "n // alignment * alignment"
CORRECT = "(n + alignment - 1) // alignment * alignment"
LESSON = f"Replace `{START}` with `{CORRECT}`."
REQUEST = "Account for partially occupied space in the allocated size."
PUBLIC = """import unittest
from ozmapack_disk import _aligned

class Check(unittest.TestCase):
    def test_partial(self):
        self.assertEqual(_aligned(4097, 4096), 8192)

    def test_exact(self):
        self.assertEqual(_aligned(8192, 4096), 8192)

    def test_empty(self):
        self.assertEqual(_aligned(0, 4096), 0)
"""
INDEPENDENT = """import unittest
from ozmapack_disk import _aligned, ALIGNMENTS

class Boundaries(unittest.TestCase):
    def test_reservation(self):
        self.assertEqual(ALIGNMENTS, tuple(2**i for i in range(12, 25)))
        for width in ALIGNMENTS:
            for size in (0, 1, width//2, width-1, width, width+1, 2*width-1,
                         2*width, 2*width+1, 2**54+width//2):
                reserved = _aligned(size, width)
                self.assertEqual(reserved % width, 0)
                self.assertTrue(size <= reserved < size+width)

    def test_existing_boundary(self):
        self.assertEqual(_aligned(65536, 16384), 65536)
"""
METHODS = ["examples.Check.test_" + tag for tag in ("partial", "exact", "empty")]
HELD = ["limits.Boundaries.test_reservation", "limits.Boundaries.test_existing_boundary"]


def survey(root):
    """Count similar declarations in a fixed subset. This cannot authorize a transfer."""
    result = {}
    for project, commit in TIPS.items():
        _, sources, _ = read_commit(root / project, commit)
        counts = dict(commit=commit, python=0, parse_errors=0, functions=0, simple_returns=0,
                      operator_only=0, small_constants=0, plain=0)
        result[project] = counts
        for path, code in sources.items():
            if not path.endswith(".py") or OMIT.search(path):
                continue
            counts["python"] += 1
            try:
                module = tree(code)
            except SyntaxError:
                counts["parse_errors"] += 1
                continue
            for node in ast.walk(module):
                if isinstance(node, ast.FunctionDef):
                    count_shape(node, counts)
    return result


def count_shape(fn, counts):
    counts["functions"] += 1
    params = fn.args
    names = {a.arg for a in params.args}
    if (not 1 <= len(names) <= 6 or names & {"self", "cls"} or params.kwonlyargs or params.defaults
            or params.vararg or params.kwarg or params.posonlyargs):
        return
    body = fn.body[1:] if ast.get_docstring(fn) is not None else fn.body
    if len(body) != 1 or not isinstance(body[0], ast.Return) or not body[0].value:
        return
    counts["simple_returns"] += 1
    terms = list(ast.walk(body[0].value))
    operators = (ast.UnaryOp, ast.BinOp, ast.BoolOp, ast.Compare, ast.Name, ast.Constant,
                 ast.Load, ast.Lt, ast.Gt, ast.LtE, ast.GtE, ast.Eq, ast.NotEq, ast.Add, ast.Sub,
                 ast.Mult, ast.Div, ast.Mod, ast.FloorDiv, ast.And, ast.Or, ast.Not, ast.USub, ast.UAdd)
    if not all(isinstance(t, operators) for t in terms) or {t.id for t in terms if isinstance(t, ast.Name)} != names:
        return
    counts["operator_only"] += 1
    if any(repr(t.value) not in ("True", "False", "None", "0", "1", "2") for t in terms if isinstance(t, ast.Constant)):
        return
    counts["small_constants"] += 1
    if len(fn.body) == 1 and not any(a.annotation for a in params.args):
        counts["plain"] += 1


def example(root, pin, *, rename=False):
    project, commit, path = pin
    source = version(root / project, commit, path)
    signature = "def _aligned(n, alignment):\n    return "
    original = signature + CORRECT
    modified = signature + START
    require(source.count(original) == 1, "unexpected helper")
    expected = source
    if rename:
        def renamed(text):
            return re.sub(r"\bn\b", "length", text).replace("alignment", "block")
        expected = source.replace(original, renamed(original))
        modified = renamed(modified)
    broken = source.replace(original, modified)
    return {path: broken}, expected


def suite(template, pin):
    module = pin[2].removesuffix(".py").replace("/", ".")
    return template.replace("from ozmapack_disk import", f"from {module} import").encode()


def comparison(world, result, files, path, checks):
    recorded = verify_proposal(world, result["request_id"], result, files, checks, test_files=[path])
    require(recorded["status"] == "improved", "no independent improvement")
    return {k: recorded[k] for k in ("status", "fixed", "preserved")}


def exercise(checkpoint, files, expected, request, tests, limits):
    with closing(WorldAdapter.load(checkpoint)) as agent:
        with unittest_checks(files, METHODS, test_files=[tests]) as observations:
            result = agent.repair_code_change(REQUEST, files, checks=observations, repair_from=request)
        trial = {k: result[k] for k in ("status", "public_checks", "trials", "corpus_sha256")}
        nodes = result["native_graph"]["nodes"]
        trial["prior_records"] = sum(n["type"] == "CodePriorRepair" for n in nodes)
        change = patch(files, result)
        if change:
            trial.update(patch_sha256=sha(result["patch"].encode()), identical=change["updated"] == expected,
                         verification=comparison(agent, result, files, limits, HELD))
        return trial


def replay(root):
    inventory = survey(root)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        tests, limits, checkpoint = [folder / name for name in ("examples.py", "limits.py", "graph")]
        tests.write_bytes(suite(PUBLIC, SDK))
        limits.write_bytes(suite(INDEPENDENT, OZAGIA))
        broken, correct = example(root, SDK)
        with closing(WorldAdapter(seeds=())) as agent:
            agent.save(checkpoint)
            initial = checkpoint.stat().st_size
            source = agent.repair_code_change(LESSON, broken)
            change = patch(broken, source)
            require(change and change["updated"] == correct, "incorrect initial proposal")
            verified = comparison(agent, source, broken, tests, METHODS)
            agent.save(checkpoint)
            size = checkpoint.stat().st_size
        tests.write_bytes(suite(PUBLIC, OZAGIA))
        cases = {}
        for label, rename in (("shared", False), ("renamed", True)):
            files, original = example(root, OZAGIA, rename=rename)
            cases[label] = {mode: exercise(checkpoint, files, original, request, tests, limits)
                            for mode, request in (("ordinary", None), ("selected", source["request_id"]))}
        return dict(schema="ocelot.transfer.alignment.v1", engine_sha256=sha(coding._ENGINE.read_bytes()),
                    inventory=inventory, lesson_sha256=sha(LESSON.encode()), request_sha256=sha(REQUEST.encode()),
                    source_checks_sha256=sha(suite(PUBLIC, SDK)), source_patch_sha256=sha(source["patch"].encode()),
                    source=SDK, target=OZAGIA, lesson_bytes=len(LESSON.encode()), request_bytes=len(REQUEST.encode()),
                    public_sha256=sha(tests.read_bytes()), independent_sha256=sha(limits.read_bytes()),
                    initial_bytes=initial, saved_bytes=size, verified=verified, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.siblings)))


if __name__ == "__main__":
    main()
