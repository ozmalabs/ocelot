"""Offline grading. Only enter after every first answer has been sealed."""
import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import tempfile

from domains.repository_checks import corpus_id
from domains.repository_snapshot import read_commit

from .fixtures import apply, apps, checkout, public, sources, write
from .observe import DjangoChecks, GuestError
from .seal import git, hashed, pinned, sdk, sealed
from .select_cases import sha


def rank(answer, paths):
    return next((i for i, item in enumerate(answer.get("leads", []), 1) if item["path"] in paths), None)


def proposal(files, answer, folder):
    """Verify the displayed patch, source and one revision are the same change."""
    if answer["status"] != "proposed":
        if answer.get("patch") or answer.get("revisions"):
            raise ValueError("unexpected release on a refusal")
        return None
    revision, = answer["revisions"]
    path = revision["path"]
    if path not in files or not path.startswith("django/") or not path.endswith(".py"):
        raise ValueError("out-of-scope release")
    if (revision["before"] == revision["after"] or sha(files[path].encode()) != revision["before"]
            or sha(revision["updated"].encode()) != revision["after"]):
        raise ValueError("invalid snapshot")
    patch = answer["patch"]
    if not patch.startswith(f"--- a/{path}\n+++ b/{path}\n") or "\ndiff --git " in patch:
        raise ValueError("unexpected patch header")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tree = Path(tmp).resolve()
        target = tree / path
        target.parent.mkdir(parents=True)
        target.write_bytes(files[path].encode())
        apply(tree, f"diff --git a/{path} b/{path}\n" + patch, "django")
        if target.read_bytes() != revision["updated"].encode():
            raise ValueError("displayed patch disagrees with the returned file")
    return revision


def measure(checks, case, revision=None):
    try:
        data = checks.measure(revision)
    except GuestError as exc:
        # Preserve diagnostics locally without putting them in the public ledger.
        return {"status": "unavailable", "error_sha256": sha(str(exc).encode())}, str(exc)
    passed, failed = set(data["passed"]), set(data["failed"])
    issues, controls = set(case["FAIL_TO_PASS"]), set(case["PASS_TO_PASS"])
    result = dict(status="measured", reproduced=len(issues & failed), fixed=len(issues & passed),
                  preserved=len(controls & passed), regressed=len(controls & failed),
                  skipped=len(data["skipped"]), outcome_sha256=hashed(data),
                  methods=len(data["methods"]), methods_sha256=hashed(data["methods"]))
    return result, data


def valid(row, case, parent):
    return (row["status"] == "measured" and row["skipped"] == 0
            and row["preserved"] == len(case["PASS_TO_PASS"])
            and row["reproduced" if parent else "fixed"] == len(case["FAIL_TO_PASS"]))


def compare(revision, name, reference):
    if revision["path"] != name:
        return "different_source"
    proposed = revision["updated"]
    if proposed == reference:
        return "identical"
    try:
        if ast.dump(ast.parse(proposed)) == ast.dump(ast.parse(reference)):
            return "same_syntax"
    except SyntaxError:
        return "parse_error"
    return "different_syntax"


def grade_case(args, row, case, ticket, assisted, scratch):
    files = sources(args.repo, row["base"])
    if ticket["corpus_sha256"] != assisted["corpus_sha256"] or ticket["corpus_sha256"] != corpus_id(files):
        raise ValueError("graded source is different from the sealed one")
    target, = re.findall(r"^\+\+\+ b/(\S+)$", case["patch"], re.M)
    labels = [*case["FAIL_TO_PASS"], *case["PASS_TO_PASS"]]
    if len(set(labels)) != len(labels):
        raise ValueError("test inventory repeated a check")
    summary = {"id": row["id"], "fail_to_pass": len(case["FAIL_TO_PASS"]),
               "pass_to_pass": len(case["PASS_TO_PASS"]), "runs": {}}
    diagnostics = {}
    with checkout(args.repo, row["base"], scratch) as tree:
        apply(tree, case["test_patch"], "tests")
        checks = DjangoChecks(files, tree, args.python, args.deps, labels,
                              apps(case["test_patch"]), sha(case["test_patch"].encode()), grading=True)
        summary["suite_sha256"] = checks.suite_sha256
        summary["parent"], diagnostics["parent"] = measure(checks, case)
        released = {}
        for method, entry in {**ticket["runs"], **assisted["runs"]}.items():
            answer = entry["answer"]
            result = dict(status=answer["status"], relevant_file_rank=rank(answer, {target}))
            revision = proposal(files, answer, scratch)
            if revision is not None:
                result["outcome"], diagnostics[method] = measure(checks, case, revision)
                released[method] = revision
            summary["runs"][method] = result
        checks.check_source()
        apply(tree, case["patch"], "django")
        reference = (tree / target).read_bytes().decode()
        if reference == files[target]:
            raise ValueError("upstream patch did not change the implementation")
        for path, original in files.items():
            if path != target and (tree / path).read_bytes() != original.encode():
                raise ValueError("unexpected upstream change")
        summary["reference"], diagnostics["reference"] = measure(checks, case)
        methods = summary["parent"].get("methods_sha256")
        summary["controls_valid"] = (valid(summary["parent"], case, True)
                                     and valid(summary["reference"], case, False)
                                     and methods == summary["reference"]["methods_sha256"])
        for method, revision in released.items():
            result = summary["runs"][method]
            result["agreement"] = compare(revision, target, reference)
            result["all_checks"] = (summary["controls_valid"] and valid(result["outcome"], case, False)
                                    and methods == result["outcome"]["methods_sha256"])
            # A manual review of scope and effect is still required.
    write(scratch / (row["id"] + ".json"), diagnostics)
    return summary


def grade(args):
    cases = [row for row, _ in public(args.public)]
    first, tickets = sealed(args.first, "ticket", cases)
    assisted, with_check = sealed(args.assisted, "assisted", cases)
    first_hash = sha((args.first / "seal.json").read_bytes())
    if (assisted["config"]["first_seal_sha256"] != first_hash or
            first["config"]["editor_sha256"] != assisted["config"]["editor_sha256"]):
        raise ValueError("wrong pair of seals")
    lookup = pinned(args.parquet, cases)
    scratch = args.output.with_name(args.output.name + ".private")
    scratch.mkdir(exist_ok=False, parents=True)

    def check(row):
        identity = row["id"]
        data = grade_case(args, row, lookup[identity], tickets[identity], with_check[identity], scratch)
        print("Graded", identity, flush=True)
        return data

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(check, cases))
    write(args.output, {"first_seal_sha256": first_hash,
                        "assisted_seal_sha256": sha((args.assisted / "seal.json").read_bytes()), "cases": results})


def sdk_grade(args):
    cases = [row for row, _ in sdk(args.repo)]
    _, answers = sealed(args.first, "sdk", cases)
    results = []
    for row in cases:
        identity = row["id"]
        record = answers[identity]
        item = {"id": identity, "excluded": row["excluded"]}
        if not row["excluded"]:
            files = read_commit(args.repo, row["base"], include_html=False)[1]
            if record["corpus_sha256"] != corpus_id(files):
                raise ValueError("unexpected SDK inputs")
            paths = git(args.repo, "diff", "--no-renames", "--name-only", row["base"], identity).splitlines()
            common = files.keys() & set(paths)
            item.update(changed=len(paths), eligible=len(common), python=sum(p.endswith(".py") for p in common))
            for mode, run in record["runs"].items():
                answer = run["answer"]
                item[mode] = {"status": answer["status"], "rank": rank(answer, common)}
                if answer["status"] == "proposed":
                    actual = read_commit(args.repo, identity, include_html=False)[1]
                    predicted = {r["path"]: r["updated"] for r in answer["revisions"]}
                    item[mode]["exact_all_files"] = (set(paths) == predicted.keys() and
                                                     all(actual.get(k) == v for k, v in predicted.items()))
        results.append(item)
    write(args.output, dict(sdk_seal_sha256=sha((args.first / "seal.json").read_bytes()), cases=results))
