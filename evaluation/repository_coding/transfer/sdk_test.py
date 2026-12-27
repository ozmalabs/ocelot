"""Supervised test construction and independent discrimination on a pinned SDK parent."""
import argparse
import ast
import json
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_checks import sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..repair.sdk_replay import observed, refusal
from .grade import patch
from .inputs import git, methods, version

HERE = Path(__file__).with_name("sdk-test.json")
BASE = "b05c3bd4feea648392fe526d986e45e49ade34b2"
REFERENCE = "83fbca9419e943aa5746b320dc470bf4544e106b"
TARGET = "conformance/suites/python/test_ozmapack_recovery_accounting.py"
SUPPORT = "conformance/suites/python/test_ozmapack_layouts.py"
ACCOUNTING = "python/ozma_sdk/ozmapack_recovery_accounting.py"


def exercise(files, test):
    suite = Path(TARGET).name
    names = methods(suite, test)
    support = {suite: test, Path(SUPPORT).name: files[SUPPORT]}
    normal = observed(files, support, names)
    # Change just the reported figure in an isolated in-memory copy. This
    # erroneous policy counts every readable byte if none were missing.
    code = files[ACCOUNTING]
    original = "tuple(rows), confirmed, missing, conflicting, None)"
    if code.count(original) != 1:
        raise ValueError("changed reporting contract")
    changed = code.replace(original, "tuple(rows), confirmed if missing else view.target_bytes, "
                           "missing, conflicting, None)")
    alternate = observed({**files, ACCOUNTING: changed}, support, names)
    if normal["failed"] or len(normal["passed"]) != len(names):
        raise ValueError("test does not pass on the unmodified SDK")
    return dict(passed=len(names), rejected=alternate["failed"], alternate_passed=len(alternate["passed"]),
                test_sha256=sha(test.encode()), alternate_sha256=sha(changed.encode()))


def one_addition(before, after):
    old = methods(Path(TARGET).name, before)
    new = methods(Path(TARGET).name, after)
    added, = set(new) - set(old)
    if len(old) != 7 or len(new) != 8 or not set(old) <= set(new):
        raise ValueError("existing test changed")
    root = ast.parse(after)
    cls, = (n for n in root.body if isinstance(n, ast.ClassDef) and n.name == added.split(".")[-2])
    extra, = (n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == added.split(".")[-1])
    cls.body.remove(extra)
    if ast.dump(root) != ast.dump(ast.parse(before)):
        raise ValueError("changes outside the new test")
    return added


def replay(repo):
    if (git(repo, "rev-parse", REFERENCE + "^").strip() != BASE
            or git(repo, "diff", "--name-only", BASE, REFERENCE).splitlines() != [TARGET]):
        raise ValueError("expected one SDK test change")
    subject = git(repo, "log", "-1", "--format=%s", REFERENCE).strip()
    files = read_commit(repo, BASE, include_html=True)[1]
    source = files[TARGET]
    reference = version(repo, REFERENCE, TARGET)
    plan = json.loads(HERE.read_bytes())
    instructions = coding.plan_text(plan)
    answer = coding.discover(subject, files, instructions=instructions)
    revision = patch(files, answer)
    if not revision or revision["path"] != TARGET:
        raise ValueError(answer.get("reason") or "expected one test file")
    text = revision["updated"]
    follow = coding.propose(instructions, {TARGET: text})
    if follow["status"] != "already_satisfied" or follow["patch"]:
        raise ValueError("second run differs")
    target = {TARGET: source}
    scenarios = {
        "missing_field": refusal(instructions.replace('"fixture":"new"', '"fixture":"missing"'), target),
        "helper_arity": refusal(instructions, {TARGET: source.replace("check(self,**", "check(self,extra,**")}),
        "conflict": refusal(instructions, {TARGET: source.replace(
            "test_wrong_identity_is_never_absence", plan["steps"][0]["regression"])}),
        "wrong_class": refusal(instructions, {TARGET: source.replace("class Recovery(", "class Other(")}),
        "production_file": refusal(instructions, {"lib/core.py": source}),
        "wrong_import": refusal(instructions.replace("ozmapack_reader.", "ozmapack_other."), target),
    }
    if not all(scenarios.values()):
        raise ValueError(f"stale instruction released a test: {scenarios}")
    results = {"prior": exercise(files, source)}
    if results["prior"]["rejected"]:
        raise ValueError("the previous suite already detects the reporting change")
    for name, test in (("upstream", reference), ("generated", text)):
        added = one_addition(source, test)
        results[name] = exercise(files, test)
        if results[name]["rejected"] != [added] or results[name]["alternate_passed"] != 7:
            raise ValueError(f"expected the added test alone to reject the alternate result: {name}")
    if exercise(files, text) != results["generated"]:
        raise ValueError("unreproducible generated result")
    return dict(schema="ocelot.transfer.supervised_test.v1", parent=BASE, reference=REFERENCE,
                snapshots=len(files), engine_sha256=sha(coding._ENGINE.read_bytes()),
                plan_sha256=sha(HERE.read_bytes()), instructions_bytes=len(instructions.encode()),
                patch_sha256=sha(answer["patch"].encode()), path=TARGET, control=scenarios,
                results=results, repeated=True, second=follow["status"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.repo)))


if __name__ == "__main__":
    main()
