"""Library comparisons with pinned support and whole-function batches."""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from importlib import metadata
import json
from pathlib import Path
import re
import subprocess

from domains.repository_checks import _pinned_suite, corpus_id, sha
from domains.repository_pytest import framework
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..run import require
from ..transfer.sibling_history import results
from . import cases, select

EXTENSIONS = "4040ca1a1ecbee00d1385c12a93084d1c5bd46f0b774f07e5ae7e91c4f55e696"
TIPS = {"pydash": cases.TIPS["pydash"]}
CROSS = {
    "packaging": "914ad35fce39be11e4c997aea03cfb57537f60aa",
    "marshmallow": "3af05df9846b2727047b40b90df4c7e4e0b01095",
    "networkx": "48267e703e31b320b032213ee0a3ccc893a6e2d0",
}
GENERAL = {
    "tinydb": "378f4af53c4f02fa70228fc21e2658fc2ec7c2db",
    "sortedcontainers": "3ac358631f58c1347f1d6d2d92784117db0f38ed",
    "jmespath": "2812594e69d43098ef60f81f4efc404c071b0418",
    "lark": "68c8727e1ed13d07c267cd08b780c256b3fee63f",
    "markdown": "b0c93672fa16296f6b88c875f878eae93d981b20",
    "pyparsing": "0c614e2d8a1d0d15e7b88b577dc71d0280210b0e",
    "dotenv": "3343253353f8a1a3acef6b2563c8f9a5d3206a4c",
    "parso": "eb39be03008100a707df6c361ced685c955fe154",
    "pygments": "20a546bcd3567d637bac057203fc156a9e5823a6",
    "tqdm": "58cfdc637a73d96aa9b0869438727e6eb1e47585",
    "jsonpath": "3ec9eadd13bb43f2a309b580b1acaa0d2260e68a",
}
BATCH = 8


def installed():
    entry = metadata.distribution("typing_extensions").locate_file("typing_extensions.py")
    raw = Path(entry).read_bytes()
    require(sha(raw) == EXTENSIONS, "use the pinned typing_extensions 4.16.0 module")
    return raw.decode()


def methods(name, code):
    declared = []

    def visit(body, owner):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, owner + "::" + node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                declared.append(owner + "::" + node.name)

    visit(cases.tree(code).body, name)
    if not declared or len(declared) > 512 or len(declared) != len(set(declared)):
        raise ValueError("expected distinct declared functions")
    return declared


@dataclass
class Batched(cases.Case):
    support: dict

    def observer(self, tests, *, conditions=False, failures_first=False):
        return self._stage(self.files, tests, conditions, failures_first)

    def _stage(self, files, tests, conditions=False, failures_first=False):
        runtime = framework()
        require(not (runtime.keys() & self.support.keys()), "support shadows pytest")
        return _pinned_suite(files, tests, python_root=self.root, runtime={**runtime, **self.support},
                             conditions=conditions, failures_first=failures_first)

    def check(self, files=None):
        (name, code), = self.tests.items()
        functions = methods(name, code)
        outcomes = {}
        for offset in range(0, len(functions), BATCH):
            wanted = set(functions[offset:offset + BATCH])
            part = {name: cases.reduce_module(name, code, wanted)}
            with self._stage(self.files if files is None else files, part) as checks:
                current = results(checks.measure())
            if {cases.function(k) for k in current} != wanted or outcomes.keys() & current.keys():
                raise ValueError("missing, duplicated or extra test functions")
            outcomes.update(current)
        return dict(sorted(outcomes.items()))

    def identity(self, exposed):
        return dict(**super().identity(exposed), support_sha256=corpus_id(self.support), batch=BATCH)


def supported(repo, row, case):
    (name, source), = case.tests.items()
    if not re.fullmatch(r"test_\w+\.py", name, re.ASCII):
        raise ValueError("unexpected test name")
    support = {"typing_extensions.py": installed()}
    if row.get("profile") == "cross-batches":
        require(row["project"] in CROSS or row["project"] in GENERAL, "unexpected new project")
        return Batched(case.ticket, case.files, case.tests, case.root, support)
    require(row["project"] == "pydash", "unexpected support project")
    # Only the explicitly declared helper may accompany the tests. No
    # conftest, plugins or host packages are imported into a guest.
    source, count = re.subn(r"(?m)^from \. import helpers[ \t]*(?=\r?$)", "import helpers", source)
    if count:
        if count != 1 or row["test"] != "tests/" + name:
            raise ValueError("ambiguous helper")
        support["helpers.py"] = read_commit(repo, row["id"], ["tests/helpers.py"])[1]["tests/helpers.py"]
    return Batched(case.ticket, case.files, {name: source}, case.root, support)


def qualify(item):
    root, row = item
    try:
        profile = "cross-batches" if row["project"] in CROSS or row["project"] in GENERAL else "pydash-batches"
        return cases.qualify(root, dict(row, profile=profile))
    except (ValueError, SyntaxError, OSError, subprocess.SubprocessError, RecursionError):
        return "setup"


def prepare(root, jobs, *, cross=False, general=False):
    installed()
    require(not (general and cross), "choose one comparison")
    tips = GENERAL if general else CROSS if cross else TIPS
    rows, inventory = cases.ordered(root, tips)
    counts = Counter()
    chosen, screening = [], []
    # Limit speculative work to one wave. Selection consumes results in
    # their original order, independent of worker completion times.
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        for start in range(0, len(rows), jobs):
            if all(counts[group] == 10 for group in cases.GROUPS):
                break
            wave = [r for r in rows[start:start + jobs] if counts[r["group"]] < 10]
            for row, result in zip(wave, pool.map(qualify, [(root, r) for r in wave]), strict=True):
                group = row["group"]
                if counts[group] >= 10:
                    continue
                reason = result if isinstance(result, str) else "selected"
                screening.append(dict(id=row["id"], group=group, reason=reason))
                if reason == "selected":
                    counts[group] += 1
                    chosen.append(result)
            if start % (jobs * 5) == 0:
                print(len(screening), dict(counts), flush=True)
    return dict(schema="ocelot.behaviour.selection.v1", order=cases.ORDER, tips=tips, inventory=inventory,
                screening=screening, cases=chosen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libraries", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 5), default=1)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--cross", action="store_true", help="use the three packages from the first transfer trial")
    group.add_argument("--general", action="store_true", help="try a separate set of package histories")
    args = parser.parse_args()
    require(not args.output.exists(), "choose a new file")
    answer = prepare(args.libraries, args.jobs, cross=args.cross, general=args.general)
    print(write(args.output, answer), json.dumps(select.summary(answer), sort_keys=True))


if __name__ == "__main__":
    main()
