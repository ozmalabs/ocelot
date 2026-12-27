"""Supervised transfer of an already inspected SDK change. No first-answer credit."""
import argparse
import ast
import io
import json
from pathlib import Path
import tokenize

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, unittest_checks
from domains.repository_snapshot import read_commit
from .fixtures import write
from .seal import git

BASE = "4d487926d7bf1ed1b6d592a0b8ef56e27b6c07d8"
REVISION = "497a5919f34d42a243dbb291ac02215588f324f9"
PLAN = Path(__file__).with_name("sdk-cache.json")
BATCH = "python/ozma_sdk/ozmapack_batch_comparison.py"
CACHE = "python/ozma_sdk/ozmapack_cache_context_comparison.py"
SUITES = ("batch_comparison", "cache_context_comparison", "repacked_history")


def contract(repo):
    paths = [f"conformance/suites/python/test_ozmapack_{name}.py" for name in SUITES]
    tests, names = {}, []
    for path, source in read_commit(repo, REVISION, paths)[1].items():
        module = Path(path)
        tests[module.name] = source
        for cls in ast.parse(source).body:
            if isinstance(cls, ast.ClassDef):
                names.extend(f"{module.stem}.{cls.name}.{method.name}" for method in cls.body
                             if isinstance(method, ast.FunctionDef) and method.name.startswith("test_"))
    support = "conformance/suites/python/test_ozmapack_layouts.py"
    tests[Path(support).name] = read_commit(repo, REVISION, [support])[1][support]
    if len(names) != 10 or len(names) != len(set(names)):
        raise ValueError("invalid test inventory")
    return tests, names


def observed(files, tests, methods):
    src = {k.removeprefix("python/"): v for k, v in files.items() if k.startswith("python/ozma_sdk/")}
    with unittest_checks({**src, **tests}, methods) as observer:
        result = observer.measure()
    if "invalid" in result or sorted(methods) != sorted([*result["failed"], *result["passed"]]):
        raise ValueError("incomplete comparison")
    return {k: sorted(result[k]) for k in ("passed", "failed")}


def refusal(text, files):
    result = coding.propose(text, files)
    return result["status"] == "needs_clarification" and not result["patch"] and not result["revisions"]


def renamed(text):
    # Vary internal names. Keep public signatures, labels, strings and comments.
    mapping = {"c": "setting", "m": "reading", "axis": "dimension", "fixed": "invariant_key"}
    items = list(tokenize.generate_tokens(io.StringIO(text).readline))
    return tokenize.untokenize([
        item._replace(string=mapping[item.string])
        if item.type == tokenize.NAME and item.string in mapping and items[i - 1].string != "." else item
        for i, item in enumerate(items)
    ])


def replay(repo):
    if git(repo, "rev-parse", REVISION + "^") != BASE:
        raise ValueError("wrong SDK parent")
    subject = git(repo, "show", "-s", "--format=%s", REVISION)
    files = read_commit(repo, BASE, include_html=False)[1]
    reference = read_commit(repo, REVISION, include_html=False)[1]
    tests, names = contract(repo)
    plan = json.loads(PLAN.read_bytes())
    instructions = coding.plan_text(plan)
    answer = coding.discover(subject, files, instructions=instructions)
    if answer["status"] != "proposed" or len(answer["revisions"]) != 2:
        raise ValueError(answer.get("reason") or "expected two production edits")
    updated = {r["path"]: r["updated"] for r in answer["revisions"]}
    if set(updated) != {BATCH, CACHE} or not all(updated.values()):
        raise ValueError("unexpected scope")
    for text in updated.values():
        ast.parse(text)
    second = coding.propose(instructions, updated)
    if second["status"] != "already_satisfied" or second["patch"]:
        raise ValueError("the second run should have no edits")
    parent = {path: files[path] for path in updated}
    wrong = {**parent, "elsewhere/" + BATCH: parent[BATCH]}
    del wrong[BATCH]
    negatives = dict(
        missing_definition=refusal(instructions, {CACHE: parent[CACHE]}),
        wrong_package=refusal(instructions, wrong),
        occupied_worker=refusal(instructions, {**parent, CACHE: parent[CACHE] + "\n_evaluate = 1\n"}),
        altered_tag=refusal(instructions.replace("inconsistent measured traffic", "missing message"), parent),
    )
    if not all(negatives.values()):
        raise ValueError("an ambiguous or stale plan released a patch")
    results = {k: observed(src, tests, names) for k, src in
               (("parent", files), ("reference", reference), ("proposal", {**files, **updated}))}
    if (not results["parent"]["failed"] or results["proposal"]["failed"] or results["reference"]["failed"]):
        raise ValueError(f"unresolved checks {[(k, v['failed']) for k, v in results.items()]}")
    varied = {path: renamed(text) for path, text in parent.items()}
    transfer = coding.propose(instructions, varied)
    if transfer["status"] != "proposed" or transfer["patch"] == answer["patch"]:
        raise ValueError(transfer.get("reason") or "no transfer")
    changes = {r["path"]: r["updated"] for r in transfer["revisions"]}
    results["renamed_parent"] = observed({**files, **varied}, tests, names)
    results["renamed_proposal"] = observed({**files, **changes}, tests, names)
    if (results["renamed_parent"] != results["parent"] or results["renamed_proposal"] != results["proposal"]
            or coding.propose(instructions, changes)["status"] != "already_satisfied"):
        raise ValueError("changed behavior after renaming")
    graph = answer["native_graph"]
    return dict(parent=BASE, target=REVISION, engine_sha256=sha(coding._ENGINE.read_bytes()),
                plan_sha256=sha(PLAN.read_bytes()), source_sha256=corpus_id(files), test_sha256=corpus_id(tests),
                files=len(files), revisions=[{k: v for k, v in rev.items() if k != "updated"}
                                             for rev in answer["revisions"]],
                examples=len(plan["lessons"]), instruction_bytes=len(instructions.encode()),
                imports=sum(e["type"] == "imports_function" for e in graph["edges"]),
                dependencies=sum(e["type"] == "uses_identifier" for e in graph["edges"]),
                patch_sha256=sha(answer["patch"].encode()), second=second["status"],
                renamed_sha256=sha(transfer["patch"].encode()),
                withheld=negatives, checks=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    write(options.output, replay(options.repo))
