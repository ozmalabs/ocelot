"""A post-review control for the global condition change on the first trial."""
import argparse
from pathlib import Path

from .fixtures import apply, checkout, public, sources, write
from .observe import DjangoChecks
from .seal import pinned, sealed
from .select_cases import sha

ISSUE = "django__django-11119"
EXTRA = '''from django.template import Engine
from django.test import SimpleTestCase


class Formatting(SimpleTestCase):
    def render(self, **kwargs):
        config = [("django.template.loaders.locmem.Loader", {"name": "{{ label }}"})]
        engine = Engine(loaders=config, **kwargs)
        return engine.render_to_string("name", {"label": "Fish & Chips"})

    def test_default(self):
        self.assertEqual(self.render(), "Fish &amp; Chips")

    def test_literal(self):
        self.assertEqual(self.render(autoescape=False), "Fish & Chips")
'''
NAMES = ["formatting.tests.Formatting.test_default", "formatting.tests.Formatting.test_literal"]


def exercise(files, case, tree, python, deps, revisions):
    test = tree / "tests/formatting"
    test.mkdir()
    (test / "__init__.py").touch()
    (test / "tests.py").write_text(EXTRA)
    checks = DjangoChecks(files, tree, python, deps, NAMES, ["formatting"], sha(EXTRA.encode()), grading=True)

    def run(revision=None):
        outcomes = checks.measure(revision)
        if outcomes["skipped"]:
            raise ValueError("unexpected skipped check")
        return {key: outcomes[key] for key in ("passed", "failed")}

    data = {"parent": run(), **{name: run(value) for name, value in revisions.items()}}
    checks.check_source()
    apply(tree, case["patch"], "django")
    data["reference"] = run()
    if data["parent"]["failed"] != NAMES[1:] or data["reference"]["failed"]:
        raise ValueError("counterexample no longer distinguishes the original defect")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("public", "repo", "parquet", "assisted", "python", "deps", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    cases = [row for row, _ in public(args.public)]
    _, answers = sealed(args.assisted, "assisted", cases)
    case = pinned(args.parquet, cases)[ISSUE]
    files = sources(args.repo, case["base_commit"])
    answer = answers[ISSUE]["runs"]["assisted"]["answer"]
    proposal, = answer["revisions"]
    with checkout(args.repo, case["base_commit"], args.output.parent) as tree:
        results = exercise(files, case, tree, args.python, args.deps, {"first_assisted": proposal})
    write(args.output, {"case": ISSUE, "checks": results, "extra_sha256": sha(EXTRA.encode()),
                        "patch_sha256": sha(answer["patch"].encode())})


if __name__ == "__main__":
    main()
