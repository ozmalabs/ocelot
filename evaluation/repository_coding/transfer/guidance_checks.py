"""Verify guided work before reading any reference implementation."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import apply, write
from ..run import execute, require, unpack
from . import grade, guidance, method_checks, modules, sibling_history as history, studio, update_checks
from .inputs import version

SDK_ROOT = "conformance/suites/python/"
LAYOUTS = "test_ozmapack_layouts.py"
CASES = Path(__file__).with_name("append_cases.py")
POINTER = CASES.with_name("pointer_effects.mjs")
LARGE = "test_ozmapack_append_estimate.AppendEstimates.test_boundaries_and_repeated_source"
CONTROL = """import resource, sys, unittest
for key, limit in [(resource.RLIMIT_CPU, 4), (resource.RLIMIT_AS, 512 << 20),
                   (resource.RLIMIT_FSIZE, int(sys.argv[1]) << 20), (resource.RLIMIT_CORE, 0)]:
    resource.setrlimit(key, (limit, limit))
sys.path.insert(0, '/src')
unittest.main(module=None, argv=['test', sys.argv[2]])
"""


def file_limit(checks, change):
    """An additional isolated run of the unchanged failing test. No change to runner policy."""
    results = {}
    for label, patch in [("parent", None), ("proposal", change)]:
        for mib in (8, 32):
            run = subprocess.run([*checks.command(patch), "/usr/bin/python3", "-IBS", "-c", CONTROL, str(mib), LARGE],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=8)
            require(b"Ran 1 test" in run.stdout, "missing file limit control")
            if mib == 8:
                require(run.returncode == 1 and b"invalid OzmaPack volume" in run.stdout,
                        "expected a short write with 8 MiB")
            else:
                require(not run.returncode and run.stdout.rstrip().endswith(b"OK"), "file limit control failed")
            results[f"{label}_{mib}_mib"] = run.returncode
    return dict(test=LARGE, exit_codes=results, control_sha256=sha(CONTROL.encode()))


def exercise(checks, change):
    parent = history.results(checks.measure())
    candidate = history.results(checks.measure(change))
    return dict(suite_sha256=checks.suite_sha256, checks=grade.outcome(parent, candidate, []),
                failed=[n for n in parent if not candidate[n]], total=len(parent))


def review_sdk(repo, row, ticket, reply, plan):
    test, = row["tests"]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        saved, proposal, verified = [folder / name for name in ("before", "proposal.json", "verified")]
        result = method_checks.cli(repo, "--revision", row["parent"], "--ticket", ticket,
                                   "--instructions-file", str(plan), "--save-session", str(saved), "--json")
        require(result["patch"] == reply["patch"] and result["corpus_sha256"] == reply["corpus_sha256"],
                "CLI did not reproduce the proposal")
        write(proposal, result)
        before = sha(saved.read_bytes())
        tests = [SDK_ROOT + LAYOUTS, test]
        report = modules.cli(repo, tests, "--verify-suite", "--load-session", str(saved), "--record-checks",
                             str(result["request_id"]), "--proposal-json", str(proposal),
                             "--tests-at", row["id"], "--save-session", str(verified))
        require(report["commit"] == row["parent"] and report["test_commit"] == row["id"]
                and report["test_files"] == tests and not report["separated_tests"] and verified.is_file()
                and sha(saved.read_bytes()) == before and report["status"] == "improved", "review state changed")
        parent, candidate = (history.results(report["observations"][k]) for k in ("parent", "candidate"))
        require(len(parent) == 14 and sum(parent.values()) == 8 and all(candidate.values())
                and all(v == k.startswith(Path(LAYOUTS).stem + ".") for k, v in parent.items()),
                "unexpected SDK suite")
        return dict(suite_sha256=report["observations"]["parent"]["suite_sha256"],
                    checks=grade.outcome(parent, candidate, []), total=len(parent))


def sdk(repo, row, ticket, files, reply, *, plan=Path(__file__).with_name(guidance.PLANS["ozma-sdk"])):
    change = grade.patch(files, reply)
    tested = review_sdk(repo, row, ticket, reply, plan)
    return dict(verification=tested, **other_sdk_checks(repo, row, files, change))


def other_sdk_checks(repo, row, files, change):
    base = {LAYOUTS: version(repo, row["parent"], SDK_ROOT + LAYOUTS)}
    older = {f"test_ozmapack_{stem}.py": version(repo, row["parent"], f"{SDK_ROOT}test_ozmapack_{stem}.py")
             for stem in ("append", "append_estimate", "checked_append", "strict_layout")}
    with history.observe(files, base | older, "unittest", "python") as checks:
        prior = exercise(checks, change)
        require(prior["total"] == 26 and prior["checks"]["preserved"] == 25 and prior["failed"] == [LARGE]
                and prior["checks"]["unresolved"] == 1, "unexpected older tests")
        diagnostic = file_limit(checks, change)
    with history.observe(files, base | {"test_append_cases.py": CASES.read_text()}, "unittest", "python") as checks:
        extra = exercise(checks, change)
        require(extra["total"] == 16 and extra["checks"]["all_passed"] and extra["checks"]["fixed"] == 7,
                "additional read and write checks failed")
    return dict(earlier=prior, additional=extra, file_limit=diagnostic,
                extra_sha256=sha(CASES.read_bytes()))


def browser(root, env):
    return execute(root / "graph", env, [*update_checks.FIREFOX, "tests/browser.mjs"], allow_failure=True)


def extra(root, env):
    (root / "graph/tests/pointer_effects.mjs").write_bytes(POINTER.read_bytes())
    _, result = execute(root / "graph", env, [*update_checks.FIREFOX, "tests/pointer_effects.mjs"])
    observed = json.loads(result.splitlines()[-1])
    require(set(observed) == {"unchanged", "continued", "edited", "restored", "committed", "noErrors"}
            and all(type(v) is bool for v in observed.values()), "missing pointer results")
    return observed


def browser_review(repo, row, files, reply):
    path, = row["source"]
    change, = reply["revisions"]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = update_checks.browser_environment(root)
        unpack(repo, root, row["parent"], ["graph"])
        unpack(repo, root, row["id"], [studio.BROWSER])
        require((root / path).read_bytes() == files[path].encode(), "unexpected Studio parent")
        test = version(repo, row["id"], studio.BROWSER).encode()
        require((root / studio.BROWSER).read_bytes() == test, "unexpected browser checks")
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
        code, log = browser(root, env)
        require(code and "AssertionError" in log and "browser.mjs:45:" in log, log[-1200:])
        parent = extra(root, env)
        require(not parent["unchanged"] and not parent["noErrors"], "parent accepted other pointer")
        apply(root, f"diff --git a/{path} b/{path}\n" + reply["patch"], "graph")
        require((root / path).read_bytes() == change["updated"].encode() and (root / studio.BROWSER).read_bytes() == test,
                "unapplied proposal or changed checks")
        passed = studio.browser_outcomes(*browser(root, env))
        units = studio.unit_checks(root, env)
        observed = extra(root, env)
        require(all(observed.values()), f"pointer checks failed: {observed}")
        # Remove only the second-down guard. Can the issued browser test detect its absence?
        guard = "  if(drag)return;\n"
        require(change["updated"].count(guard) == 1, "ambiguous omission")
        partial = change["updated"].replace(guard, "")
        (root / path).write_bytes(partial.encode())
        incomplete = studio.browser_outcomes(*browser(root, env))
        other = extra(root, env)
        require(other == {**observed, "noErrors": False}, "the missing start guard should cause a browser error")
        return dict(browser_sha256=sha(test), extra_sha256=sha(POINTER.read_bytes()), parent_failed_line=45,
                    webgl=passed, **units, parent=parent, proposal=observed,
                    omitted_start=dict(production_sha256=sha(partial.encode()), webgl=incomplete, additional=other))


def check(siblings, answers, output):
    data = json.loads(answers.read_bytes())
    require(not output.exists() and data["review_sha256"] == guidance.REVIEW_SHA
            and sha(coding._ENGINE.read_bytes()) == data["engine_sha256"], "use the proposing editor and fresh output")
    results = {}
    for project, row in guidance.selection().items():
        print("Checking", project, flush=True)
        meta, ticket, files, plan = guidance.inputs(siblings, project, row)
        sealed = data["results"][project]
        raw = (answers.with_suffix(".private") / (project + ".json")).read_bytes()
        reply = json.loads(raw)
        require(sealed["answer_sha256"] == sha(raw) and all(sealed[k] == v for k, v in meta.items())
                and reply["status"] == sealed["status"] == "proposed"
                and reply["corpus_sha256"] == meta["corpus_sha256"]
                and sha(reply["patch"].encode()) == sealed["patch_sha256"], "proposal changed")
        change, = reply["revisions"]
        path, = row["source"]
        require(change["path"] == path and sha(files[path].encode()) == change["before"]
                and sha(change["updated"].encode()) == change["after"]
                and reply["patch"].startswith(f"--- a/{path}\n+++ b/{path}\n")
                and reply["patch"].count("\n--- a/") == 0 and "\ndiff --git " not in reply["patch"],
                "unbound revision")
        again = coding.discover(ticket, files | {path: change["updated"]}, instructions=plan)
        require(again["status"] == "already_satisfied" and not again["patch"], "second edit")
        proof = [n for n in reply["native_graph"]["nodes"] if n["type"] in
                 ("CodePointerOwner", "CodeBoundedVariant", "CodeMeteredRead", "CodeReadBudget", "CodeInspectionCost")]
        require(len(proof) == (8 if project == "ozma-sdk" else 2), "missing syntax evidence")
        repo = siblings / project
        tested = (sdk(repo, row, ticket, files, reply) if project == "ozma-sdk"
                  else browser_review(repo, row, files, reply))
        diff = reply["patch"].splitlines(keepends=True)[2:]
        results[project] = dict(patch_sha256=sealed["patch_sha256"], production_sha256=change["after"],
                                scheduled_bytes=len(reply["instructions"].encode()), repeat=again["status"],
                                added_bytes=sum(len(line[1:].encode()) for line in diff if line.startswith("+")),
                                added_lines=sum(line.startswith("+") for line in diff),
                                deleted_lines=sum(line.startswith("-") for line in diff),
                                evidence=[dict(type=n["type"], **n["attrs"]) for n in proof], **tested)
        print("Checked", project, change["after"], flush=True)
    require(sha(coding._ENGINE.read_bytes()) == data["engine_sha256"], "editor changed during review")
    return write(output, dict(schema="ocelot.transfer.guidance_checks.v1", answers_sha256=sha(answers.read_bytes()),
                              engine_sha256=data["engine_sha256"], results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(check(args.siblings, args.answers, args.output))
