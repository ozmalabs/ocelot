"""Learn the expected layouts calculation and compare two boundary answers on a trusted SDK snapshot."""
import argparse
from contextlib import closing
from itertools import permutations
from pathlib import Path
import random
import re
import sys
from tempfile import TemporaryDirectory

from scripts.measure_ocelot_utilisation import checked_values
from substrate.world_adapter import WorldAdapter
from .repair.fixtures import write
from .run import environment, execute, require, unpack
from .transfer.inputs import digest


REVISION = "f2a1d5615802fe67c6188db119092d7d4c4ddb9c"
MODULE = "conformance/suites/python/test_ozmapack_aligned_output.py"
PARAMS = ["layouts", "ends", "cap"]
CONFIG = dict(fields=[["layout", "text"], ["end", "integer"]], zipped=True, tuple=True)
CASES = [
    dict(inputs=dict(layouts=["bay", "oak", "fir"], ends=[3, 8, 17], cap=6), output=["bay"]),
    dict(inputs=dict(layouts=["yew", "gum", "elm"], ends=[8, 1, 3], cap=5), output=["gum", "elm"]),
    dict(inputs=dict(layouts=[], ends=[], cap=2), output=[]),
]
INVENTORY = dict(fields=[["part", "text"], ["stock", "integer"], ["requested", "integer"]])
ORDERS = [dict(inputs=dict(rows=[["cup", 4, 9], ["pen", 7, 2], ["cup", 6, 2]]), output=["pen", "cup"]),
          dict(inputs=dict(rows=[["mat", 8, 2], ["mat", 5, 1], ["pen", 9, 20]]), output=["mat", "mat"])]
EDGE = dict(rows=[["pad", 7, 7], ["pen", 2, 6]])


def prepare(folder, sdk):
    unpack(sdk, folder, REVISION, ["python/ozma_sdk", MODULE])
    original = (folder / MODULE).read_text()
    start = original.index("tuple(layout for layout, end in zip(self.q.output.layouts, ends)")
    stop = original.index("if end <= cap)", start) + len("if end <= cap)")
    # The historical test supplies the loops, assertion and inputs.
    # Only the return expression is left for the graph.
    exercise = original[:start] + "finished(self.q.output.layouts, ends, cap)" + original[stop:]
    exercise += "\n\ndef finished(layouts, ends, cap):\n    return ()\n"
    return original, exercise


def suite(folder, env, code, patch=""):
    target = folder / MODULE
    target.write_text(code)
    if patch:
        execute(folder, env, ["git", "apply", "--no-index", "-"], data=patch.encode())
    expected = target.read_bytes()
    rc, log = execute(folder, env, [sys.executable, "-B", "-m", "unittest", "discover",
                                  "-s", str(target.parent), "-p", target.name], allow_failure=True)
    require(target.read_bytes() == expected and "Ran 12 tests" in log and "ERROR" not in log, log[-1200:])
    failures = log.count("FAIL: ")
    require((rc == 0 and log.rstrip().endswith("OK")) or (rc == 1 and failures > 0), log[-1200:])
    return dict(tests=12, failed_subtests=failures, status=rc, version=digest(expected.decode()))


def check_generated(world, result, points, allowed):
    # This is an independent test of a fixed, reviewed exercise. Never
    # execute user-supplied code or an arbitrary generated fragment here.
    source = result["source"]
    require(re.fullmatch(allowed, source) is not None, "outside the reviewed expression grammar")
    namespace = {"__builtins__": {"tuple": tuple, "zip": zip}}
    exec(compile(source, "observed.py", "exec"), namespace)
    function = namespace[result["name"]]
    same = 0
    for args, expected in points:
        actual = function(*args)
        same += type(actual) is type(expected) and actual == expected
    require(checked_values(world, result["request_id"], points), "native function disagreed with specification")
    return dict(cases=len(points), python_matches=same, native_matches=len(points), observations=digest(points))


def fresh(inclusive):
    rng = random.Random(9143)
    for i in range(256):
        labels = [rng.choice(["wax", "é", "ο", "水", "wax"]) for _ in range(i % 13)]
        sizes = [rng.randint(-4, 15) for _ in range((i * 7) % 14)]
        cap = rng.randint(-2, 10)
        if i % 2 and sizes:
            cap = sizes[0]
        args = (labels, sizes, cap)
        # An independent index-based computation with a strict or
        # inclusive upper bound on integer sizes.
        yield args, tuple(labels[j] for j in range(min(len(labels), len(sizes))) if sizes[j] < cap + int(inclusive))


def describe(result):
    return dict(status=result["status"], tests=result["search"]["tested"], matches=result["search"]["matches"],
                source=result["source"], question=result["question"], validation=result["validation"])


def sdk_exercise(folder, sdk):
    original, working = prepare(folder, sdk)
    env = environment(folder)
    env["PYTHONPATH"] = str(folder / "python")
    results = dict(original=suite(folder, env, original), empty=suite(folder, env, working))
    target = dict(path=MODULE, working=working)
    with closing(WorldAdapter(seeds=())) as agent:
        initial = agent.learn_function("finished", PARAMS, CASES[:2], collection=CONFIG, **target)
        require(initial["question"] and not initial["patch"], "no initial question")
        agent.save(folder / "question")
    point = initial["question"]["inputs"]
    for inclusive in (False, True):
        keep = [x for x, y in zip(point["layouts"], point["ends"]) if y < point["cap"] + int(inclusive)]
        with closing(WorldAdapter.load(folder / "question")) as agent:
            reply = agent.answer_function(initial["request_id"], keep, **target)
            allowed = (r"def finished\(layouts, ends, cap\):\n    return tuple\(layout for layout, end "
                       r"in zip\(layouts, ends\) if end <=? cap\)\n")
            tests = check_generated(agent, reply, list(fresh(inclusive)), allowed)
            require(reply["patch"] and reply["file_status"] == "preview", "no completed helper")
            actual = suite(folder, env, working, reply["patch"])
            results["inclusive" if inclusive else "strict"] = dict(answer=keep, trials=tests, module=actual,
                                                                    edit=reply["patch"], result=describe(reply))
    orders = []
    for order in permutations(range(3)):
        with closing(WorldAdapter(seeds=())) as agent:
            result = agent.learn_function("finished", PARAMS, [CASES[i] for i in order], collection=CONFIG)
        orders.append(dict(order=order, result=describe(result)))
    return dict(revision=REVISION, path=MODULE, examples=CASES[:2], initial=describe(initial),
                results=results, order_trials=orders)


def stock():
    rng = random.Random(1142)
    for i in range(256):
        rows = [[rng.choice(["a", "a", "b", "pencils"]), rng.randrange(6), rng.randrange(6)] for _ in range(i % 11)]
        selected = []
        for item, total, asked in rows:
            if asked <= total:
                selected.append(item)
        yield (rows,), selected


def inventory():
    trials = {}
    for label, probes in [("default", None), ("supplied", [EDGE])]:
        with closing(WorldAdapter(seeds=())) as agent:
            first = agent.learn_function("in_stock", ["rows"], ORDERS, collection=INVENTORY, probes=probes)
            row = trials[label] = dict(initial=describe(first))
            if question := first["question"]:
                answer = [p for p, count, need in question["inputs"]["rows"] if count >= need]
                result = agent.answer_function(first["request_id"], answer)
                row.update(answer=answer, result=describe(result))
                allowed = r"def in_stock\(rows\):\n    return \[part for part, stock, requested in rows if stock >= requested\]\n"
                row["trials"] = check_generated(agent, result, list(stock()), allowed)
    return dict(examples=ORDERS, trials=trials)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        results = dict(layouts=sdk_exercise(Path(tmp), args.sdk), stock=inventory())
    print(write(args.output, results))


if __name__ == "__main__":
    main()
