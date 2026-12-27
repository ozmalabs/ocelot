"""Supervised arithmetic controls on isolated, intentionally modified definitions."""
import argparse
import ast
from contextlib import closing
from pathlib import Path
import tempfile
from unittest.mock import patch as select_engine

from domains import repository_coding as coding
from domains.repository_checks import sha, unittest_checks, verify_proposal
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from .alignment import TIPS
from .grade import patch
from .inputs import tree, version


CASES = {
    "parts": dict(project="ozma-sdk", path="tools/controller_capability.py", function="application_parts",
                  error="size // max_message_bytes",
                  example="items // limit", fix="-(-items // limit)", params="items, limit",
                  failure=((9, 4), 3), control=((12, 4), 3),
                  grid="""        for width in (1, 2, 7, 1024):
            for size in (*range(20), 2**60 + 1):
                n = solve(size, width)
                self.assertTrue((n-1)*width < size <= n*width)"""),
    "bandwidth": dict(project="ozma", path="controller/routing/formats.py", function="audio_bandwidth_uncompressed",
                      error="sample_rate * channels + bit_depth",
                      example="rows * columns + layers", fix="rows * columns * layers", params="rows, columns, layers",
                      failure=((48000, 2, 16), 1536000), control=((1, 2, 2), 4),
                      grid="""        for rate in (8000, 44100, 96000):
            for tracks in (1, 2, 8):
                for depth in (8, 16, 24, 32):
                    self.assertEqual(solve(rate, tracks, depth), rate * (tracks * depth))"""),
}

FILE = "example/helper.py"
SHOWN = ["shown.Test.test_failure", "shown.Test.test_control"]
HELD = ["held.Test.test_grid"]
REQUEST = "Fix the calculation on the supplied cases."


def extract(root, case):
    project = case["project"]
    text = version(root / project, TIPS[project], case["path"])
    fn, = (n for n in tree(text).body if isinstance(n, ast.FunctionDef) and n.name == case["function"])
    require(ast.get_docstring(fn) and not fn.decorator_list, "expected a documented function")
    source = ast.get_source_segment(text, fn) + "\n"
    head, _, _ = source.rpartition("\n    return ")
    require(head and source.count("\n    return ") == 1, "expected a single return")
    return source, head + "\n    return " + case["error"] + "\n"


def shown(case, name):
    failure, expected = case["failure"]
    passing, retained = case["control"]
    return f"""import unittest
from example.helper import {name} as solve

class Test(unittest.TestCase):
    def test_failure(self):
        self.assertEqual(solve{failure}, {expected})

    def test_control(self):
        self.assertEqual(solve{passing}, {retained})
"""


def teach(agent, case, path):
    source = {FILE: f"def calculate({case['params']}):\n    return {case['example']}\n"}
    ticket = f"Replace `{case['example']}` with `{case['fix']}`."
    example = agent.repair_code_change(ticket, source)
    require(patch(source, example), "missing example")
    path.write_bytes(shown(case, "calculate").encode())
    key = example["request_id"]
    proof = verify_proposal(agent, key, example, source, SHOWN, test_files=[path])
    require(proof["status"] == "improved" and proof["preserved"] == 1, "unverified instruction")
    return key, sha(example["patch"].encode())


def grid(files, held):
    with unittest_checks(files, HELD, test_files=[held]) as checks:
        result = checks.measure()
        require("invalid" not in result and result["passed"] + result["failed"] == HELD, "invalid grid")
        return result["passed"] == HELD


def attempt(checkpoint, request, original, source, tests, held):
    with closing(WorldAdapter.load(checkpoint)) as agent:
        with unittest_checks(source, SHOWN, test_files=[tests]) as checks:
            answer = agent.repair_code_change(REQUEST, source, checks=checks, repair_from=request)
        graph = answer["native_graph"]
        nodes = {n["id"]: n for n in graph["nodes"]}
        result = dict(status=answer["status"], trials=answer["trials"], public_checks=answer["public_checks"],
                      prior=sum(n["type"] == "CodePriorRepair" for n in nodes.values()))
        change = patch(source, answer)
        if change:
            chosen, = (e["tgt"] for e in graph["edges"] if e["type"] == "implements_repair")
            text = change["updated"]
            result.update(patch_sha256=sha(answer["patch"].encode()), operation=nodes[chosen]["attrs"]["operation"],
                          grid=grid({FILE: text}, held), identical=text == original,
                          same_syntax=ast.dump(tree(text)) == ast.dump(tree(original)),
                          preserved_header=text.rpartition("\n    return ")[0] == original.rpartition("\n    return ")[0])
        return result


def exercise(root, case):
    original, changed = extract(root, case)
    with tempfile.TemporaryDirectory() as tmp:
        tests, held, checkpoint = (Path(tmp) / n for n in ("shown.py", "held.py", "graph"))
        with closing(WorldAdapter(seeds=())) as agent:
            key, patch_sha = teach(agent, case, tests)
            agent.save(checkpoint)
        tests.write_bytes(shown(case, case["function"]).encode())
        held.write_bytes(("import unittest\nfrom example.helper import " + case["function"]
                          + " as solve\n\nclass Test(unittest.TestCase):\n    def test_grid(self):\n"
                          + case["grid"] + "\n").encode())
        files = {FILE: changed}
        require(grid({FILE: original}, held) and not grid(files, held), "incorrect grid or mutation")
        return dict(project=case["project"], commit=TIPS[case["project"]], path=case["path"], function=case["function"],
                    original_sha256=sha(original.encode()), changed_sha256=sha(changed.encode()),
                    lesson_sha256=patch_sha, public_sha256=sha(tests.read_bytes()), grid_sha256=sha(held.read_bytes()),
                    ordinary=attempt(checkpoint, None, original, files, tests, held),
                    selected=attempt(checkpoint, key, original, files, tests, held))


def replay(root, engine):
    binary = sha(engine.read_bytes())
    with select_engine.object(coding, "_ENGINE", engine):
        result = {k: exercise(root, case) for k, case in CASES.items()}
    require(sha(engine.read_bytes()) == binary, "changed editor")
    return dict(schema="ocelot.transfer.documented.v1", engine_sha256=binary, cases=result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--editor", type=Path, default=coding._ENGINE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.siblings, args.editor)))


if __name__ == "__main__":
    main()
