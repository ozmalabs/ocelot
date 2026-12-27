"""Local Git and test fixtures. No benchmark program runs in the host process."""
import ast
from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import tempfile
import warnings

from domains.repository_checks import corpus_id, isolated, sha, unittest_checks
from ..repair.select_cases import EXCLUDE

ITERATORS = "dee080e17b6f9130c3e381f49578caa258e08a36"
EXERCISES = "4257f44b0ff1181dedaedee6a447e133219fcebf"
SIX_SHA = "c51c91f703d3d4b3696c923cb5fec213e05e75d9215393befac7f2fa6a3904df"
ORDER = "ocelot-iterators-1/"
PROGRAMS = tuple("""
bucketsort find_first_in_sorted find_in_sorted flatten hanoi
is_valid_parenthesization kheapsort kth lcs_length lis
longest_common_subsequence max_sublist_sum mergesort next_palindrome next_permutation
pascal powerset quicksort rpn_eval wrap
""".split())
MODULES = ("more_itertools/more.py", "more_itertools/recipes.py")
LIBRARY = (*MODULES, "more_itertools/__init__.py")


def git(repo, *args):
    return subprocess.run(["git", "--no-replace-objects", "-C", repo, *args], check=True,
                          capture_output=True, timeout=45).stdout.decode()


def version(repo, commit, file):
    return git(repo, "cat-file", "blob", f"{commit}:{file}")


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())


def tree(code):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return ast.parse(code)


def executable(code):
    module = tree(code)
    for node in ast.walk(module):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node) is not None:
                del node.body[0]
    return ast.dump(module)


def candidates(repo):
    """Order within each predeclared line-count stratum, using first parents."""
    history = git(repo, "log", "--first-parent", "--diff-merges=first-parent", "--no-renames",
                  "--format=commit %H %P", "--numstat", ITERATORS)
    rows = []
    for block in history.split("commit ")[1:]:
        first, *lines = block.strip().splitlines()
        commit, *parents = first.split()
        if not parents:
            continue
        changed = {}
        for row in filter(None, lines):
            additions, deletions, file = row.split("\t")
            if additions.isdigit() and deletions.isdigit():
                changed[file] = (int(additions), int(deletions))
        code = changed.keys() & set(MODULES)
        if len(code) != 1:
            continue
        path, = code
        sizes = changed[path]
        limit = next((cap for cap in (16, 32, 64) if max(sizes) <= cap), None)
        if not limit or not min(sizes):
            continue
        tests = [p for p in changed if p.split("/")[-1] == "test_" + Path(path).name
                 and re.fullmatch(r"(?:[A-Za-z_]\w*/)*test_\w+\.py", p)]
        if len(tests) == 1 and changed[tests[0]][0]:
            rows.append((limit, sha((ORDER + commit).encode()), dict(
                id=commit, parent=parents[0], module=path, test=tests[0], stratum=limit,
                merge=len(parents) > 1)))
    return [c for _, _, c in sorted(rows)]


def methods(path, text):
    """Named test methods defined directly on a class, in a deterministic order."""
    names = []
    module = path.removesuffix(".py").replace("/", ".")
    for cls in tree(text).body:
        if isinstance(cls, ast.ClassDef):
            for fn in cls.body:
                if isinstance(fn, ast.FunctionDef) and fn.name.startswith("test"):
                    names.append(f"{module}.{cls.name}.{fn.name}")
    if len(names) != len(set(names)):
        raise ValueError("duplicate method ID")
    return sorted(names)


def discover(path, files):
    """Let unittest identify concrete test classes, including inherited methods."""
    module = path.removesuffix(".py").replace("/", ".")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, text in files.items():
            if not re.fullmatch(r"(?:[a-zA-Z_]\w*/)*[a-zA-Z_]\w*\.py", name):
                raise ValueError("invalid test path")
            dest = root / name
            dest.parent.mkdir(exist_ok=True, parents=True)
            dest.write_bytes(text.encode())
        runner = Path(__file__).with_name("inventory.py").resolve()
        cmd = [*isolated(root), "--ro-bind", str(runner), "/inventory.py",
               "/usr/bin/python3", "-IBS", "/inventory.py", module]
        raw = subprocess.run(cmd, check=True, capture_output=True, stdin=subprocess.DEVNULL,
                             timeout=8).stdout
    names = json.loads(raw)
    if (not isinstance(names, list) or not 1 <= len(names) <= 4096 or len(set(names)) != len(names)
            or not all(isinstance(k, str) and k.rsplit(".", 2)[0] == module for k in names)):
        raise ValueError("expected distinct named methods in the selected module")
    return sorted(names)


@dataclass
class Case:
    ticket: str
    source: dict
    fixtures: dict
    names: list
    reference: dict | None = None

    def identity(self):
        return dict(ticket_sha256=sha(self.ticket.encode()), corpus_sha256=corpus_id(self.source),
                    fixture_sha256=corpus_id(self.fixtures), methods_sha256=digest(self.names))

    def measure(self, files):
        if files.keys() & self.fixtures.keys() or not self.names:
            raise ValueError("empty or overlapping inputs")
        outcomes = {}
        for i in range(0, len(self.names), 96):
            batch = self.names[i:i + 96]
            with unittest_checks({**files, **self.fixtures}, batch) as observer:
                result = observer.measure()
            if ("invalid" in result
                    or sorted(result["passed"] + result["failed"]) != sorted(batch)):
                raise ValueError("incomplete grade")
            outcomes.update({name: name in result["passed"] for name in batch})
        return outcomes


def library(repo, row, six, *, reference=False):
    head = row["id"]
    source = {k: version(repo, row["parent"], k) for k in LIBRARY}
    message = git(repo, "log", "-1", "--format=" + ("%B" if row["merge"] else "%s"), head).strip()
    if not message or len(message.encode()) > 65536 or EXCLUDE.search(message):
        raise ValueError("out of scope")
    path = row["test"]
    fixtures = {path: version(repo, head, path)}
    # A package marker keeps a nested tests directory importable in isolation.
    if "/" in path:
        marker = str(Path(path).parent / "__init__.py")
        if marker not in source:
            fixtures[marker] = ""
    if six is not None:
        data = six.read_bytes()
        if sha(data) != SIX_SHA:
            raise ValueError("expected the pinned six.py")
        fixtures["six.py"] = data.decode()
    answer = {k: version(repo, head, k) for k in LIBRARY} if reference else None
    return Case(message, source, fixtures, discover(path, {**source, **fixtures}), answer)


# The upstream driver treats a list of inputs as positional arguments.
# JSON array results may be Python lists, tuples or finite generators.
_TEMPLATE = """import importlib
import json
import types
import unittest
run = getattr(importlib.import_module('python_programs.{name}'), '{name}')

class Examples(unittest.TestCase):
    def compare(self, row):
        args, expected = json.loads(row)
        result = run(*(args if type(args) is list else [args]))
        if isinstance(result, types.GeneratorType):
            result = list(result)
        self.assertEqual(json.dumps(result, sort_keys=True, allow_nan=False),
                         json.dumps(expected, sort_keys=True, allow_nan=False))
"""


def exercise(repo, name, *, reference=False):
    if name not in PROGRAMS:
        raise ValueError("unknown exercise")
    path = f"python_programs/{name}.py"
    source = {path: version(repo, EXERCISES, path)}
    lines = version(repo, EXERCISES, f"json_testcases/{name}.json").splitlines()
    suite = _TEMPLATE.format(name=name)
    keys = set()
    for i, line in enumerate(lines):
        args, _ = json.loads(line)
        key = digest(args if type(args) is list else [args])
        if key in keys:
            continue
        keys.add(key)
        suite += f"\n    def test_row_{i:04}(self):\n        self.compare({line!r})\n"
    tests = "exercise_cases.py"
    answer = {path: version(repo, EXERCISES, "correct_" + path)} if reference else None
    return Case(f"Repair {name} so it satisfies the example cases.", source,
                {tests: suite}, methods(tests, suite), answer)
