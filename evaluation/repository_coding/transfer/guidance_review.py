"""Open reference production files only after recording the proposed patches and their checks."""
import argparse
import json
from pathlib import Path
import tempfile

from domains.repository_checks import corpus_id, python_view, sha
from ..repair.fixtures import write
from ..run import execute, require, unpack
from . import guidance, guidance_checks as checks, sibling_history as history, studio, update_checks
from .inputs import version

PRIORITY = Path(__file__).with_name("append_priority.py")


def diagnostics(files, base, proposal, reference):
    tests = base | {"test_append_priority.py": PRIORITY.read_text()}
    with history.observe(files, tests, "unittest", "python") as suite:
        observed = {}
        for label, change in (("proposal", proposal), ("reference", reference)):
            results = history.results(suite.measure(change))
            observed[label] = {k.split(".")[-1]: ok for k, ok in results.items()
                               if k.startswith("test_append_priority.Priority.")}
            require(len(observed[label]) == 5 and len(results) == 13, "unexpected diagnostic cases")
        require(all(observed["reference"].values()), "reference failed diagnostic controls")
        return dict(source_sha256=sha(PRIORITY.read_bytes()), suite_sha256=suite.suite_sha256, **observed)


def sdk(repo, row, files, proposal, reference, trial):
    test, = row["tests"]
    base = {checks.LAYOUTS: version(repo, row["parent"], checks.SDK_ROOT + checks.LAYOUTS)}
    tests = base | {Path(test).name: version(repo, row["id"], test)}
    # Reproduce the CLI verification receipt over the same stripped import root.
    root = "python"
    with history.observe(python_view(files, root), tests, "unittest", ".") as suite:
        tested = checks.exercise(suite, dict(reference, path=reference["path"].removeprefix(root + "/")))
        identity = [corpus_id(files), root + "/", corpus_id(tests), suite.suite_sha256]
        tested["suite_sha256"] = sha(json.dumps(identity).encode())
        require(not tested.pop("failed"), "reference failed new checks")
    prior = checks.other_sdk_checks(repo, row, files, reference)
    for key, value in dict(verification=tested, **prior).items():
        require(value == trial[key], f"reference differed on {key}")
    return dict(matching_suites=["verification", "earlier", "additional", "file_limit"],
                diagnostics=diagnostics(files, base, proposal, reference))


def browser(repo, row, reference, trial):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = update_checks.browser_environment(root)
        unpack(repo, root, row["parent"], ["graph"])
        unpack(repo, root, row["id"], [studio.BROWSER, reference["path"]])
        require(sha((root / reference["path"]).read_bytes()) == reference["after"]
                and sha((root / studio.BROWSER).read_bytes()) == trial["browser_sha256"]
                and sha(checks.POINTER.read_bytes()) == trial["extra_sha256"], "inconsistent browser inputs")
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
        webgl = studio.browser_outcomes(*checks.browser(root, env))
        units = studio.unit_checks(root, env)
        extra = checks.extra(root, env)
        require(webgl == trial["webgl"] and extra == trial["proposal"]
                and all(v == trial[k] for k, v in units.items()), "different browser or Node results")
        return dict(webgl=webgl, **units, extra=extra)


def review(siblings, answers, observed, output):
    require(not output.exists(), "choose a fresh report")
    first = answers.read_bytes()
    log = observed.read_bytes()
    data, report = json.loads(first), json.loads(log)
    require(data["review_sha256"] == guidance.REVIEW_SHA and report["answers_sha256"] == sha(first)
            and data["engine_sha256"] == report["engine_sha256"], "unbound checks or different answer set")
    results = {}
    for project, row in guidance.selection().items():
        print("Reviewing", project, flush=True)
        meta, _, files, _ = guidance.inputs(siblings, project, row)
        sealed, trial = data["results"][project], report["results"][project]
        raw = (answers.with_suffix(".private") / (project + ".json")).read_bytes()
        reply = json.loads(raw)
        proposal, = reply["revisions"]
        path, = row["source"]
        require(all(sealed[k] == v for k, v in meta.items()) and sha(raw) == sealed["answer_sha256"]
                and sha(reply["patch"].encode()) == sealed["patch_sha256"] == trial["patch_sha256"]
                and proposal["path"] == path and sha(files[path].encode()) == proposal["before"]
                and sha(proposal["updated"].encode()) == proposal["after"] == trial["production_sha256"],
                "proposal and recorded trial differ")
        repo = siblings / project
        text = version(repo, row["id"], path)
        reference = dict(updated=text, before=proposal["before"], after=sha(text.encode()), path=path)
        outcome = (sdk(repo, row, files, proposal, reference, trial) if project == "ozma-sdk"
                   else browser(repo, row, reference, trial))
        results[project] = dict(reference_sha256=reference["after"], proposal_sha256=proposal["after"],
                                identical=text == proposal["updated"], **outcome)
        print("Reviewed", project, results[project]["identical"], flush=True)
    return write(output, dict(schema="ocelot.transfer.guidance_review.v1", answers_sha256=sha(first),
                              checks_sha256=sha(log), results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("siblings", "answers", "checks", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(review(args.siblings, args.answers, args.checks, args.output))
