"""Assemble reproducible, separate Python package, public and private test snapshots."""
import ast
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import re

from domains.repository_checks import corpus_id, sha
from domains.repository_snapshot import read_commit
from ..run import require
from ..transfer.inputs import digest, executable, git, tree
from ..transfer.sibling_history import observe, outside, results

BASE = "a58ee2b88c522fabd2797c3dd86d3fd1948856f2"
ORDER = "ocelot-behaviour-1/"
TIPS = {
    "boltons": "d31d821d56c8f7756af9c30a864077f2e5855321",
    "toolz": "451af60dec590a6010e2babdbf391ea8f815122f",
    "humanize": "5455ef847853c62582bcb03092e85b042ab45ad8",
    "pydash": "462d2c1d962a12f5ac8be0aecfd17bbeae11ecb3",
}
CALIBRATION = {"click": "fb0a8e1a6283e5267478120a6cc0a01909fff3b0"}
GROUPS = ("one", "broader")


def implementation(project, path):
    parts = path.removeprefix("src/").split("/")
    return (len(parts) > 1 and parts[0] == project and parts[-1].endswith(".py")
            and not parts[-1].startswith("test_") and not {"tests", "test"} & set(parts))


def roles(project, entries):
    modules = [p for p in entries if implementation(project, p)]
    tests = [p for p in entries if re.fullmatch(r"(?:\w+/)*test_\w+\.py", p, re.ASCII)]
    if len(modules) != 1 or len(tests) != 1:
        return "scope"
    path, test = modules[0], tests[0]
    sizes = entries[path]
    if (not sizes or not 1 <= max(sizes) <= 16 or not entries[test]
            or not entries[test][0]):
        return "size"
    return dict(module=path, test=test, group="one" if sizes == (1, 1) else "broader")


def inventory(root, project, tip):
    repo = root / (project + ".git")
    history = git(repo, "log", "--first-parent", "--no-renames", "--no-ext-diff", "--no-textconv",
                  "--diff-merges=first-parent", "--numstat", "--format=%x00%H%x00%P%x00%B%x00", tip)
    parts = history.split("\0")[1:]
    require(len(parts) % 4 == 0, "unexpected Git history")
    counts = Counter()
    candidates = []
    for i in range(0, len(parts), 4):
        id_, parents, ticket, stats = parts[i:i + 4]
        if not parents:
            counts["root"] += 1
            continue
        entries = {}
        for line in filter(None, stats.splitlines()):
            add, sub, path = line.split("\t", 2)
            entries[path] = (int(add), int(sub)) if add.isdigit() and sub.isdigit() else None
        choice = roles(project, entries)
        if isinstance(choice, str):
            counts[choice] += 1
            continue
        if (not 1 <= len(ticket.strip().encode()) <= 65536 or outside(ticket)
                or any(outside(k) for k in entries)):
            counts["excluded"] += 1
            continue
        parent = parents.split()[0]
        change = git(repo, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", "-U0",
                     parent, id_, "--", choice["module"], choice["test"])
        if outside(change):
            counts["excluded"] += 1
            continue
        candidates.append(dict(id=id_, parent=parent, project=project, **choice))
        counts[choice["group"]] += 1
    return candidates, dict(counts)


def ordered(root, tips):
    rows, counts = [], {}
    for project, tip in tips.items():
        current, counts[project] = inventory(root, project, tip)
        rows.extend(current)
    require(len({r["id"] for r in rows}) == len(rows), "a commit appeared twice")
    return sorted(rows, key=lambda r: sha((ORDER + r["id"]).encode())), counts


def function(name):
    """Parametrizations of a test function must stay together."""
    return name.partition("[")[0]


def split(parent):
    failing = {function(n) for n, ok in parent.items() if not ok}
    controls = {function(n) for n in parent} - failing
    if not failing or len(controls) < 3:
        return None
    show = {min(failing), *sorted(controls)[:2]}
    return {n: ok for n, ok in parent.items() if function(n) in show}


def reduce_module(name, source, public):
    """Strip whole test declarations before the public file enters a trial.

    Keep line numbers stable for diagnostics. Leave helpers and fixtures in
    place. Reject hidden or generated collection that cannot be accounted for.
    """
    wanted = {function(n) for n in public}
    declared = set()
    lines = source.splitlines(keepends=True)
    module = tree(source)

    def visit(body, owner):
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, owner + "::" + node.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                key = owner + "::" + node.name
                if key in declared:
                    raise ValueError("ambiguous test name")
                declared.add(key)
                if key not in wanted:
                    start = min(x.lineno for x in (node, *node.decorator_list)) - 1
                    indent = re.match(r"[ \t]*", lines[start])[0]
                    lines[start:node.end_lineno] = [indent + "pass\n"] + ["\n"] * (node.end_lineno - start - 1)

    visit(module.body, name)
    if not wanted <= declared:
        raise ValueError("cannot bind test function names")
    return "".join(lines)


@dataclass
class Case:
    ticket: str
    files: dict
    tests: dict
    root: str

    def check(self, files=None):
        with observe(self.files if files is None else files, self.tests, "pytest", self.root) as checks:
            return results(checks.measure())

    def observer(self, tests, *, conditions=False, records=False, assertions=False):
        return observe(self.files, tests, "pytest", self.root, conditions=conditions, records=records,
                       assertions=assertions)

    def public(self, exposed):
        (name, text), = self.tests.items()
        return {name: reduce_module(name, text, exposed)}

    def identity(self, exposed):
        return dict(corpus_sha256=corpus_id(self.files), ticket_sha256=sha(self.ticket.encode()),
                    tests_sha256=corpus_id(self.tests), public_sha256=corpus_id(self.public(exposed)),
                    python_root=self.root)


def load(root, row):
    project, path, test = row["project"], row["module"], row["test"]
    repo = root / (project + ".git")
    parent, commit = row["parent"], row["id"]
    require(git(repo, "rev-parse", commit + "^").strip() == parent, "wrong parent")
    ticket = git(repo, "log", "-1", "--format=%B", commit).strip()
    files = {p: v for p, v in read_commit(repo, parent)[1].items() if implementation(project, p)}
    if path not in files:
        raise ValueError("missing implementation")
    tests = {Path(test).name: read_commit(repo, commit, [test])[1][test]}
    case = Case(ticket, files, tests, "src" if path.startswith("src/") else ".")
    if row.get("profile") in {"pydash-batches", "cross-batches"}:
        from .large import supported
        return supported(repo, row, case)
    return case


def reference(root, row, case):
    path = row["module"]
    changed = read_commit(root / (row["project"] + ".git"), row["id"], [path])[1]
    if executable(case.files[path]) == executable(changed[path]):
        return None
    return {**case.files, **changed}


def qualify(root, row):
    case = load(root, row)
    revised = reference(root, row, case)
    if revised is None:
        return "no_code_change"
    parent = case.check()
    public = split(parent)
    if not public:
        return "no_failure" if all(parent.values()) else "too_few_controls"
    target = case.check(revised)
    if target.keys() != parent.keys() or not all(target.values()):
        return "reference"
    if case.check() != parent:
        return "unstable"
    with case.observer(case.public(public)) as checks:
        if results(checks.measure(trace=True)) != public:
            return "public_mismatch"
    return dict(**row, **case.identity(public), parent_sha256=digest(parent),
                reference_sha256=digest(target), public=public)
