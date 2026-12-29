"""Select reproducible Python changes by parentage, file roles and real test outcomes."""
import argparse
from collections import Counter
from contextlib import contextmanager
import ast
import json
from pathlib import Path
import re
import subprocess
import tempfile

from domains.repository_checks import corpus_id, sha, suite_checks
from domains.repository_pytest import pytest_checks
from domains.repository_snapshot import read_commit
from ..pilot.screen import TIPS as PILOT_TIPS
from ..repair.fixtures import write
from ..run import require
from . import updates
from .inputs import digest, git, tree, version


BASE = "be41d9c7f6b0d01052689c187f61b5cd97673ae2"
EDITOR = "5c54029bd75e373f56f9d0e50a9d091d7b58da4e"
ORDER = "ocelot-sibling-modules-1/"
ROOT = Path(__file__).resolve().parents[3]
TIPS = {**PILOT_TIPS, **{key: v[1] for key, v in updates.RANGES.items()},
        "ozma": "c10d1d44d5b36ccde29fcd6f56e7b0472c78b48e"}
# Implementation directory, usual import root, direct test directories.
PROJECTS = {
    "ozagia": ("src/ozagia", "src", ("tests",)),
    "ozma-sdk": ("python/ozma_sdk", "python", ("conformance/suites/python",)),
    "ozma": ("controller", "controller", ("tests/unit/controller", "tests/unit", "controller/tests")),
    "ozmaos": ("scripts", "scripts", ("scripts",)),
    "ozmastudio": ("tools", "tools", ("tools",)),
}
OUTSIDE = re.compile(
    r"(?i)\b(?:cve|aes|rsa|ecdh|dsa|ml.kem|diffie|keyring|vault|passwd|login|"
    r"credential|token|tls|ssl|ssh|privilege|intrusion|scanner|firewall|shellcode|"
    r"signatures?|signing|hashers?|integrity|trust|sandbox|botnet|virus|password|"
    r"secrets?|authentication|permissions?|authorization|auth|oauth|audit)\b|"
    r"crypt|pentest|malware|deobfuscat|exploit|vulnerab|reconnaissance|phish|"
    r"infecti|pathogen|biosafety|nucleic|genomic|weapon"
)


def outside(text):
    return updates.excluded(text) or bool(OUTSIDE.search(text.replace("_", " ")))


def prior(base=BASE):
    raw = git(ROOT, "grep", "-h", "-o", "-w", "-E", r"[a-f0-9]{40}", base, "--",
              "evaluation/reports/ocelot*", "evaluation/repository_coding", "docs/ocelot*.md", "README.md")
    return set(raw.splitlines())


def test_path(path, tests):
    directory, _, file = path.rpartition("/")
    return directory in tests and bool(re.fullmatch(r"test_\w+\.py", file, re.ASCII))


def classify(project, entries):
    prefix, _, directories = PROJECTS[project]
    sources = []
    tests = []
    for path, counts in entries.items():
        if test_path(path, directories):
            if counts and counts[0]:
                tests.append(path)
        elif (path.startswith(prefix + "/") and path.endswith(".py")
              and not re.search(r"/(?:tests?/|test_)", path)):
            sources.append(path)
    if not tests or len(sources) != 1:
        return "scope"
    path, = sources
    sizes = entries[path]
    if not sizes or not min(sizes) or sum(sizes) > 64:
        return "size"
    return dict(source=path, tests=sorted(tests), added=sizes[0], deleted=sizes[1],
                outside=len(entries.keys() - {path, *tests}))


def inventory(repo, project, seen, *, allowed=None):
    text = git(repo, "log", "--first-parent", "--no-ext-diff", "--no-textconv",
               "--no-renames", "--diff-merges=first-parent", "--numstat",
               "--format=%x00%H%x00%P%x00%s%x00", TIPS[project])
    parts = text.split("\0")[1:]
    require(len(parts) % 4 == 0, "unreadable Git history")
    counts = Counter()
    rows = []
    for i in range(0, len(parts), 4):
        revision, parents, title, stat = parts[i:i + 4]
        if len(parents.split()) != 1:
            counts["root_or_merge"] += 1
            continue
        if revision in seen:
            counts["previous_id"] += 1
            continue
        entries = {}
        for line in stat.splitlines():
            if line:
                add, sub, file = line.split("\t", 2)
                entries[file] = (int(add), int(sub)) if add.isdigit() and sub.isdigit() else None
        chosen = classify(project, entries)
        if isinstance(chosen, str):
            counts[chosen] += 1
            continue
        if allowed is not None and chosen["source"] not in allowed:
            counts["other_family"] += 1
            continue
        if outside(title) or any(outside(f) for f in entries):
            counts["excluded_domain"] += 1
            continue
        # Screen both roles before exposing anything to the coding process.
        change = git(repo, "diff", "--no-renames", "--no-ext-diff", "--no-textconv", "-U0",
                     parents, revision, "--", chosen["source"], *chosen["tests"])
        if outside(change):
            counts["excluded_domain"] += 1
            continue
        rows.append(dict(id=revision, parent=parents, project=project, **chosen))
    counts["eligible"] = len(rows)
    return sorted(rows, key=lambda row: sha((ORDER + row["id"]).encode())), dict(counts)


def style(module):
    functions = any(isinstance(n, ast.FunctionDef) and n.name.startswith("test") for n in module.body)
    imports = {name.name.split(".")[0] for n in ast.walk(module) if isinstance(n, ast.Import)
               for name in n.names}
    imports.update(n.module.split(".")[0] for n in ast.walk(module)
                   if isinstance(n, ast.ImportFrom) and n.module)
    bases = {ast.unparse(b) for n in module.body if isinstance(n, ast.ClassDef) for b in n.bases}
    return functions, "pytest" in imports, bool(bases & {"TestCase", "unittest.TestCase"}), imports


def counts_at_tip(repo, project):
    _, _, tests = PROJECTS[project]
    files = read_commit(repo, TIPS[project], include_html=True)[1]
    total = Counter()
    for path, source in files.items():
        if not test_path(path, tests):
            continue
        funcs, uses, classes, _ = style(tree(source))
        total.update(files=1, functions=int(funcs), imports_pytest=int(uses), direct_unittest=int(classes))
    return dict(total)


def load(repo, row):
    prefix, root, _ = PROJECTS[row["project"]]
    require(git(repo, "rev-parse", row["id"] + "^").strip() == row["parent"], "wrong parent")
    tests = {Path(f).name: version(repo, row["id"], f) for f in row["tests"]}
    if len(tests) != len(row["tests"]):
        raise ValueError("colliding tests")
    styles = [style(tree(text)) for text in tests.values()]
    if root == prefix and any(root in imports for _, _, _, imports in styles):
        root = "."
    mode = "unittest" if all(unit and not funcs and not uses for funcs, uses, unit, _ in styles) else "pytest"
    files = updates.snapshot(repo, row)
    for path in row["tests"]:
        if path.rpartition("/")[0] == root:
            files.pop(path, None)
    require(row["source"] in files, "implementation absent from parent")
    return files, tests, mode, root


@contextmanager
def observe(files, tests, mode, root, *, records=False, conditions=False, assertions=False):
    factory = {"unittest": suite_checks, "pytest": pytest_checks}[mode]
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, text in tests.items():
            if not re.fullmatch(r"test_\w+\.py", name, re.ASCII):
                raise ValueError("unexpected module name")
            file = Path(tmp) / name
            file.write_bytes(text.encode())
            paths.append(file)
        with factory(files, paths, python_root=root, records=records, conditions=conditions, assertions=assertions) as checks:
            yield checks


def results(row):
    if "invalid" in row:
        raise ValueError("incomplete observation")
    names = row["passed"] + row["failed"]
    if not 1 <= len(names) <= 128 or len(names) != len(set(names)):
        raise ValueError("missing checks")
    return {name: name in row["passed"] for name in sorted(names)}


def identity(files, tests, mode, root, ticket):
    return dict(files=len(files), corpus_sha256=corpus_id(files), test_sha256=corpus_id(tests),
                framework=mode, python_root=root, ticket_sha256=sha(ticket.encode()))


def qualify(repo, row):
    files, tests, mode, root = load(repo, row)
    ticket = updates.subject(repo, row["id"])
    with observe(files, tests, mode, root) as checks:
        parent = results(checks.measure())
        if all(parent.values()):
            return "already_passes"
        if not any(parent.values()):
            return "no_passing_control"
        if results(checks.measure(trace=True)) != parent:
            return "unstable"
        reference = version(repo, row["id"], row["source"])
        after = results(checks.measure({"path": row["source"], "updated": reference}))
        if after.keys() != parent.keys() or not all(after.values()):
            return "reference_incomplete"
        return dict(**row, **identity(files, tests, mode, root, ticket), suite_sha256=checks.suite_sha256,
                    methods=len(parent), failures=len(parent) - sum(parent.values()),
                    outcomes_sha256=digest(parent), reference_sha256=sha(reference.encode()))


def select(siblings, output):
    require(not output.exists(), "choose a new selection file")
    seen = prior()
    projects = {}
    for name in PROJECTS:
        repo = siblings / name
        rows, counts = inventory(repo, name, seen)
        styles = counts_at_tip(repo, name)
        admissions, setup = [], Counter()
        for row in rows:
            if len(admissions) == 3:
                break
            try:
                result = qualify(repo, row)
            except (ValueError, SyntaxError, subprocess.SubprocessError, OSError) as exc:
                if "install pytest" in str(exc) or "bubblewrap" in str(exc):
                    raise
                result = "unavailable"
            if isinstance(result, str):
                setup[result] += 1
            else:
                admissions.append(result)
        projects[name] = dict(tip=TIPS[name], inventory=counts, styles=styles, setup=dict(setup),
                              untried=len(rows) - len(admissions) - sum(setup.values()), cases=admissions)
        print(name, "eligible", len(rows), "admitted", len(admissions), "setup", dict(setup), flush=True)
    return write(output, dict(schema="ocelot.sibling_history.selection.v1", base=BASE, editor=EDITOR,
                              previous_sha256=digest(sorted(seen)), order=ORDER, projects=projects))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(select(args.siblings, args.output))
