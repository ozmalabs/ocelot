"""Check the two failed follow-up controls on compatible local Python builds.

No editor calls, new submissions or changes to either historical score.
"""
import argparse
import ast
from copy import copy
from pathlib import Path
import re
import tempfile

from .fixtures import apply, checkout, public, write
from .grade import grade_case
from .seal import pinned, sealed
from .select_cases import sha

OLD = "django__django-7530"
RESPONSE = "django__django-11133"


def changed_test(tree, patch):
    """Resolve the sole test containing additions, ignoring neighbouring context."""
    paths = re.findall(r"^\+\+\+ b/tests/(\S+\.py)$", patch, re.M)
    if len(paths) != 1:
        raise ValueError("expected a single patched test file")
    changed = set()
    line = None
    for row in patch.splitlines():
        if header := re.match(r"^@@ -[0-9,]+ \+(\d+)", row):
            line = int(header[1])
        elif line is not None and row.startswith((" ", "+")):
            if row.startswith("+") and row[1:].strip():
                changed.add(line)
            line += 1
    module = paths[0][:-3].replace("/", ".")
    source = ast.parse((tree / "tests" / paths[0]).read_bytes())
    owners = [(c.name, m.name) for c in source.body if isinstance(c, ast.ClassDef)
              for m in c.body if isinstance(m, ast.FunctionDef) and m.name.startswith("test_")
              and changed and min([m.lineno] + [d.lineno for d in m.decorator_list]) <= min(changed)
              and m.end_lineno >= max(changed)]
    if len(owners) != 1:
        raise ValueError("test declaration must have a unique owner")
    return ".".join([module, *owners[0]])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for flag in ("repo", "public", "parquet", "first", "assisted", "python", "deps",
                 "older-python", "older-deps", "output"):
        cli.add_argument("--" + flag, type=Path, required=True)
    args = cli.parse_args()
    rows = [r for r, _ in public(args.public)]
    _, unaided = sealed(args.first, "ticket", rows)
    check, assisted = sealed(args.assisted, "assisted", rows)
    first_sha = sha((args.first / "seal.json").read_bytes())
    if check["config"]["first_seal_sha256"] != first_sha:
        raise ValueError("wrong pair of seals")
    lookup = pinned(args.parquet, rows)
    if not {OLD, RESPONSE} <= lookup.keys():
        raise ValueError("expected the follow-up sample")
    results = {}
    for row in rows:
        identity = row["id"]
        if identity not in (OLD, RESPONSE):
            continue
        case = lookup[identity]
        env = copy(args)
        if identity == OLD:
            env.python, env.deps = args.older_python, args.older_deps
        version = "python3.7" if identity == OLD else "python3.9"
        if not (env.python / "bin" / version).is_file():
            raise ValueError(f"expected {version}")

        def measure(contract):
            with tempfile.TemporaryDirectory(dir=args.output.parent) as scratch:
                return grade_case(env, row, contract, unaided[identity], assisted[identity], Path(scratch))

        result = {"interpreter": version, "original_labels": measure(case)}
        if identity == OLD:
            with checkout(args.repo, row["base"], args.output.parent) as tree:
                apply(tree, case["test_patch"], "tests")
                method = changed_test(tree, case["test_patch"])
            result["changed_test_sha256"] = sha(method.encode())
            result["supplementary_only"] = measure({**case, "FAIL_TO_PASS": [method]})
        results[identity] = result
    write(args.output, dict(first_seal_sha256=first_sha, mode="post_review_compatibility",
                            assisted_seal_sha256=sha((args.assisted / "seal.json").read_bytes()),
                            cases=results))


if __name__ == "__main__":
    main()
