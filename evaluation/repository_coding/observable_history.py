"""Measure coverage of the return-expression grammar on changed Python definitions."""
import argparse
import ast
from collections import Counter
from pathlib import Path
import warnings

from domains import function_site
from domains.function_practice import _identifier
from .comparison_history import TIPS, blob, digest, inventory, write
from .computed_history import difference


def definitions(text):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        return {f.name: f for f in ast.parse(text).body if isinstance(f, ast.FunctionDef)}


def changes(repo, tip, counts):
    for item in inventory(repo, tip, "history"):
        path = item["path"]
        if not path.endswith(".py"):
            continue
        counts["pairs"] += 1
        try:
            versions = [blob(repo, item[key], path) for key in ("parent", "id")]
            parent, child = map(definitions, versions)
        except (RecursionError, ValueError, SyntaxError):
            counts["unavailable"] += 1
            continue
        for name in sorted(parent.keys() & child.keys()):
            fn = parent[name]
            if ast.dump(fn) == ast.dump(child[name]):
                continue
            counts["changed"] += 1
            args = [a.arg for a in fn.args.posonlyargs + fn.args.args]
            if not 1 <= len(args) <= 3:
                continue
            counts["arity"] += 1
            try:
                for arg in [name, *args]:
                    _identifier(arg)
                if len(fn.body) > 2 or not isinstance(fn.body[-1], ast.Return):
                    continue
                a, b = [function_site.locate(path, code, name, args) for code in versions]
            except (RecursionError, ValueError, SyntaxError):
                continue
            counts["readable"] += 1
            if a.expression == b.expression:
                continue
            counts["expression_changed"] += 1
            if edit := difference(a.expression, b.expression):
                counts["one_integer"] += 1
                copies = sum(isinstance(x, ast.Constant) and type(x.value) is int and x.value == edit[0]
                             for x in ast.walk(fn.body[-1]))
                counts["repeated_integer"] += int(copies > 1)
                yield dict(revision=item["id"], key=digest([path, name]), copies=copies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("siblings", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {}
    for project, tip in sorted(TIPS.items()):
        counts = Counter()
        cases = list(changes(args.siblings / project, tip, counts))
        results[project] = dict(counts=counts, cases=cases)
        print(project, dict(counts), flush=True)
    print(write(args.output, dict(tips=TIPS, projects=results)))


if __name__ == "__main__":
    main()
