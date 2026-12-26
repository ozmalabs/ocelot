"""Compare two resource instructions with two scoped ast-grep rules.

The two tools get identical Python files, including the closing import. Only
the parser and compiler read sibling code. The comparison never executes it.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from domains.repository_coding import propose
from evaluation.repository_coding.run import CRATE, ROOT, digest, environment, execute, git, require

WINDOW = ROOT / "evaluation/reports/ocelot_coding_followup_20261226.json"
SEARCH = r"with[[:space:]]+sqlite3\.connect\("
PATTERN = "with sqlite3.connect($$$ARGS) as $DB:\n    $$$BODY"
REPLACEMENT = "closing(sqlite3.connect($$$ARGS)) as _managed_$DB, _managed_$DB as $DB"
GUARDED = {
    "id": "sqlite-close",
    "language": "Python",
    "rule": {"all": [
        {"pattern": {"context": PATTERN, "selector": "with_clause"}},
        {"not": {"has": {"kind": "with_item", "follows": {"kind": "with_item", "stopBy": "end"}}}},
        {"not": {"inside": {
            "stopBy": "end", "kind": "function_definition",
            "has": {"kind": "parameters", "has": {
                "stopBy": "end", "kind": "identifier", "regex": "^(closing$|_managed_)"}},
        }}},
    ]},
    "fix": REPLACEMENT,
}
INSTRUCTION = "Close direct handles from sqlite3.connect after use."
STANDALONE = "Close standalone handles from sqlite3.connect after use."
IMPORT = "from contextlib import closing\n"
# Separate controls exercise the limits of this single pattern. The rule
# has no extra constraints to check an enclosing function's parameters.
CONTROLS = {
    "other_owner": "with custom.connect(path) as db:\n    db.run()\n",
    "already_closed": "with closing(sqlite3.connect(path)) as db, db:\n    db.run()\n",
    "text_only": 'note = "with sqlite3.connect(path) as db:"\n',
    "shadowed_import": "def use(closing):\n    with sqlite3.connect(path) as db:\n        db.run()\n",
    "occupied_temporary": ("def use(_managed_db):\n    with sqlite3.connect(path) as db:\n"
                           "        db.run(_managed_db)\n"),
}


def prepare(text):
    tree = ast.parse(text)
    at = 0
    for index, node in enumerate(tree.body):
        if isinstance(node, ast.ImportFrom) and node.module == "contextlib" and any(
                alias.name == "closing" and alias.asname is None for alias in node.names):
            return text
        if (index == 0 and ast.get_docstring(tree) is not None
                or isinstance(node, ast.ImportFrom) and node.module == "__future__"):
            at = node.end_lineno
    lines = text.splitlines(keepends=True)
    lines.insert(at, IMPORT)
    return "".join(lines)


def expected(source):
    """Independent CPython byte offsets, with every other byte left intact."""
    tree = ast.parse(source)
    offsets = [0]
    data = source.encode()
    for line in data.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    changes = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.With) or len(node.items) != 1:
            continue
        item, = node.items
        call, binding = item.context_expr, item.optional_vars
        if not (isinstance(call, ast.Call) and ast.unparse(call.func) == "sqlite3.connect"
                and isinstance(binding, ast.Name)):
            continue
        name = binding.id
        start = offsets[call.lineno - 1] + call.col_offset
        end = offsets[binding.end_lineno - 1] + binding.end_col_offset
        raw = ast.get_source_segment(source, call)
        replacement = f"closing({raw}) as _managed_{name}, _managed_{name} as {name}"
        changes.append((start, end, replacement.encode()))
    for start, end, replacement in sorted(changes, reverse=True):
        data = data[:start] + replacement + data[end:]
    return data.decode(), len(changes)


def rewrite(binary, source, *, guarded=False):
    with TemporaryDirectory() as stage:
        root = Path(stage)
        candidate = root / "example.py"
        candidate.write_bytes(source.encode())
        args = (["scan", "--inline-rules", json.dumps(GUARDED)] if guarded else
                ["run", "--lang", "python", "--pattern", PATTERN, "--selector", "with_clause",
                 "--rewrite", REPLACEMENT])
        code, message = execute(root, environment(root), [
            binary, *args, "--update-all", "--threads", "1", "example.py"], allow_failure=True)
        require(code == 0 or (code == 1 and not message.strip()), message[-600:])
        return candidate.read_text()


def judge(before, wanted, actual):
    status = "changed" if actual != before else "unchanged"
    matches = actual == wanted
    try:
        compile(actual, "<candidate>", "exec", dont_inherit=True)
        if not matches:
            matches = ast.dump(ast.parse(actual)) == ast.dump(ast.parse(wanted))
    except SyntaxError:
        status = "invalid"
    return {"status": status, "sha256": digest(actual.encode()), "exact": actual == wanted,
            "syntax_match": matches}


def editor(command, path, source, target):
    result = propose(command, {path: source})
    candidate = source
    if result["status"] == "proposed":
        revision, = result["revisions"]
        candidate = revision["updated"]
        repeat = propose(command, {path: candidate})
        require(repeat["status"] == "already_satisfied", f"unstable edit in {path}")
    else:
        require(not result["patch"], "unexpected partial patch")
    row = {**judge(source, target, candidate), "response": result["status"],
           "reason": result.get("reason")}
    if not row["exact"] and IMPORT in candidate and IMPORT in target:
        row["import_position_only"] = (candidate.replace(IMPORT, "", 1)
                                       == target.replace(IMPORT, "", 1))
    return row


def trial(binary, path, original, *, control=False):
    source = prepare(original)
    compile(source, path, "exec", dont_inherit=True)
    target, count = (source, 0) if control else expected(source)
    compile(target, path, "exec", dont_inherit=True)
    baseline = rewrite(binary, source)
    guarded = rewrite(binary, source, guarded=True)
    # Also check a raw input, including import insertion. When there are
    # no eligible changes the source must stay completely unchanged.
    raw_target = target if count else original
    return {"path": path, "original_sha256": digest(original.encode()),
            "input_sha256": digest(source.encode()), "target_sha256": digest(target.encode()),
            "sites": count, "ast_grep": judge(source, target, baseline),
            "ast_grep_guarded": judge(source, target, guarded),
            "ocelot": editor(INSTRUCTION, path, source, target),
            "standalone": editor(STANDALONE, path, source, target),
            "raw_target_sha256": digest(raw_target.encode()),
            "raw_standalone": editor(STANDALONE, path, original, raw_target)}


def summary(rows):
    return {"files": len(rows), "sites": sum(row["sites"] for row in rows), **{
        key: {"exact": sum(row[key]["exact"] for row in rows),
              "syntax_match": sum(row[key]["syntax_match"] for row in rows),
              "statuses": dict(Counter(row[key]["status"] for row in rows))}
        for key in ("ast_grep", "ast_grep_guarded", "ocelot", "standalone", "raw_standalone")
        if rows and key in rows[0]}}


def compare(siblings, binary):
    version = subprocess.check_output([binary, "--version"], text=True, timeout=10).strip()
    require(version == "ast-grep 0.51.4", f"unexpected ast-grep version {version}")
    tips = {repo: pair[1] for repo, pair in json.loads(WINDOW.read_bytes())["windows"].items()}
    rows = []
    for repo, commit in sorted(tips.items()):
        location = siblings / repo
        cmd = ["git", "-C", location, "grep", "-l", "-E", "-e", SEARCH, commit, "--", "*.py"]
        search = subprocess.run(cmd, capture_output=True, check=False, timeout=90)
        require(search.returncode in (0, 1) and not search.stderr, str(search.stderr))
        for line in search.stdout.decode().splitlines():
            rev, path = line.split(":", 1)
            require(rev == commit, "unexpected revision")
            source = git(location, "show", line).decode()
            rows.append({"repo": repo, **trial(binary, path, source)})
    controls = [trial(binary, name + ".py", text, control=True) for name, text in CONTROLS.items()]
    files = [Path(__file__), WINDOW, Path(__file__).with_name("run.py"), ROOT / "domains/repository_coding.py",
             CRATE / "Cargo.lock", CRATE / "Cargo.toml", *sorted((CRATE / "src").rglob("*.rs"))]
    revision = git(ROOT, "rev-parse", "HEAD").decode().strip()
    return {"schema": "ocelot.repository_rewrite.v2", "editor_revision": revision, "tips": tips,
            "scope": "One syntax operation on every grep hit, with the closing import supplied. "
                     "Only parse, compile and exact source comparisons. No sibling execution. "
                     "The five separate controls require no change. Guards were added to the "
                     "second ast-grep rule after observing the first run. The standalone instruction "
                     "and import refinement followed inspection of the misses. The raw condition "
                     "also asks the editor to supply the import on the original source.",
            "ast_grep": {"version": version, "pattern": PATTERN, "selector": "with_clause",
                         "rewrite": REPLACEMENT, "guarded": GUARDED},
            "instruction": INSTRUCTION, "standalone_instruction": STANDALONE, "grep": SEARCH, "inputs": {
                str(path.relative_to(ROOT)): digest(path.read_bytes()) for path in files},
            "summary": summary(rows), "controls_summary": summary(controls),
            "cases": rows, "controls": controls}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--ast-grep", default="ast-grep")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    result = compare(args.siblings.resolve(), args.ast_grep)
    print(result["summary"], result["controls_summary"])
    args.report.write_text(json.dumps(result, indent=2) + "\n")
