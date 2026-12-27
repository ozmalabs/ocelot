"""Evaluate test additions on a working parent and on four disposable variants."""
import argparse
import ast
import json
from pathlib import Path
import re

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from . import grade, leaf_summary as trial, sibling_history as history, updates
from .inputs import version

PLAN = Path(__file__).with_name("rollback.json")
REVIEW = "3aa6bf6ef8ed75f822a69a1eb30fbad94de6d63b709427906294308ca1062953"
CONTROLS = "09ef2966ccfef44a89a06c40b2930c04fccc240eab7971c55d2a3c18b1f3c194"
START = "0c106d4bae5d78e3dcef2502084b82179c706d9d"
END = "5a5bf6572bfb0e44406724ae80eb81815c79d296"


def selection():
    reviewed = trial.PROTOCOL.with_name("nine-review.json").read_bytes()
    controls = trial.PROTOCOL.with_name("nine-tests.json").read_bytes()
    require(sha(reviewed) == REVIEW and sha(controls) == CONTROLS, "use the original test selection")
    row = json.loads(reviewed)["selected"]["ozma-sdk"]
    base = json.loads(controls)
    require(row["id"] == base["id"] and row["parent"] == base["parent"]
            and base["review_sha256"] == REVIEW, "inconsistent test selection")
    return row, base


def faults(text):
    # These replacements are made in materialized guest inputs only. Never
    # put any of these changes into the sibling checkout or the proposal.
    start = text.index("    def paged_sparse_write(")
    end = text.index("\n    def ", start + 1)
    method = text[start:end]

    def once(source, before, after):
        require(source.count(before) == 1, "fault no longer has a unique target")
        return source.replace(before, after)

    def change_write(before, after):
        return text[:start] + once(method, before, after) + text[end:]

    limit = "max_new_blocks=max_new_blocks,"
    payload = "len(data), data,"
    charge = "                _require(max_new_blocks > 0, 'new block count limit')"
    abort = "if self.writable:\n                self.db.rollback()\n            raise\n        finally:\n            self._batch"
    return {
        "original": text,
        "refuse_early": change_write(limit, "max_new_blocks=max_new_blocks and max_new_blocks - 1,"),
        "zero_payload": change_write(payload, "len(data), bytes(len(data)),"),
        "drop_pending": once(text, charge, "                if max_new_blocks == 0:\n"
                             "                    self.pending.clear()\n" + charge),
        "commit_on_error": once(text, abort, abort.replace("rollback()", "commit()")),
    }


def proposal(ticket, files, path, test):
    plan = json.loads(PLAN.read_bytes())
    instruction = coding.plan_text(plan)
    reply = coding.discover(ticket, files, instructions=instruction)
    require(reply["status"] == "proposed" and reply["corpus_sha256"] == corpus_id(files),
            reply.get("reason") or "incorrect proposal")
    changes = {}
    sections = re.split(r"(?m)(?=^--- a/)", reply["patch"])
    require(sections[0] == "" and len(sections) == 3, "expected two files")
    for section, change in zip(sections[1:], reply["revisions"], strict=True):
        applied = grade.patch(files, {**reply, "patch": section, "revisions": [change]})
        changes[change["path"]] = applied["updated"]
    require(set(changes) == {path, test}, "unexpected changes")
    require(ast.dump(ast.parse(changes[path])) == ast.dump(ast.parse(files[path])),
            "the comment changed production syntax")
    scenario = plan["steps"][-1]
    tree = ast.parse(changes[test])
    owner, = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == scenario["in"]]
    added, = [node for node in owner.body if isinstance(node, ast.FunctionDef) and node.name == scenario["regression"]]
    owner.body.remove(added)
    require(ast.dump(tree) == ast.dump(ast.parse(files[test])), "changed the original checks")
    # A reader who only asks for a test should still get the production
    # signature checks and the identical test, with no other proposed edits.
    short = coding.plan_text(dict(lessons={}, steps=[scenario]))
    alone = coding.discover(ticket, files, instructions=short)
    require(alone["status"] == "proposed" and alone["patch"] == sections[1] and
            {r["path"]: r.get("updated") for r in alone["revisions"]} == {path: None, test: changes[test]},
            "the test step depends on the comment edit")
    again = coding.discover(ticket, {**files, **changes}, instructions=instruction)
    require(again["status"] == "already_satisfied" and not again["patch"], "unstable regression")
    facts = dict(instruction_sha256=sha(instruction.encode()), instruction_bytes=len(instruction.encode()),
                 patch_sha256=sha(reply["patch"].encode()), second_pass=again["status"],
                 test_only=dict(instruction_bytes=len(short.encode()), patch_sha256=sha(alone["patch"].encode())),
                 updated={k: sha(v.encode()) for k, v in changes.items()})
    return changes, facts


def observe(files, tests, path):
    result = {}
    for name, text in faults(files[path]).items():
        with history.observe({**files, path: text}, tests, "unittest", "python") as observer:
            reading = observer.measure()
            status = history.results(reading)
            suite = observer.suite_sha256
        result[name] = dict(source_sha256=sha(text.encode()), passed=len(reading["passed"]),
                            failed=sorted(reading["failed"]))
        if name == "original":
            require(all(status.values()), "a test failed before introducing a fault")
            baseline = sorted(status)
        require(sorted(status) == baseline, "a fault changed the test inventory")
    return dict(suite_sha256=suite, methods=baseline, outcomes=result)


def run(siblings, output):
    require(not output.exists(), "use a fresh output")
    row, controls = selection()
    repo = siblings / "ozma-sdk"
    files = updates.snapshot(repo, row)
    ticket = updates.subject(repo, row["id"])
    path, = row["source"]
    test, = row["tests"]
    layout = trial.SDK_ROOT + trial.LAYOUTS
    engine = sha(coding._ENGINE.read_bytes())
    changes, facts = proposal(ticket, files, path, test)
    published = version(repo, row["id"], test)
    tests = {trial.LAYOUTS: version(repo, row["id"], layout), Path(test).name: published}
    identity = history.identity(files, tests, "unittest", "python", ticket)
    require(all(controls[k] == v for k, v in identity.items()) and controls["tests"] == [layout, test],
            "changed inputs")
    require(tests[trial.LAYOUTS] == files[layout] and ast.dump(ast.parse(version(repo, row["id"], path)))
            == ast.dump(ast.parse(files[path])), "upstream code changed more than a comment")
    # Keep production bytes exactly the same across all three suites.
    results = {}
    for label, assertions in (("parent", files[test]), ("generated", changes[test]), ("upstream", published)):
        report = observe(files, {**tests, Path(test).name: assertions}, path)
        names = set(report["methods"])
        if label == "parent":
            original = names
            require(len(original) == 14, "different original test set")
        else:
            require(original < names and len(names) == len(original) + 1, "expected a single new test")
            added, = names - original
            report["added"] = added
            report["detected"] = sorted(k for k, r in report["outcomes"].items() if added in r["failed"])
        results[label] = report
        print(label, len(names), "checks, failures per condition",
              {k: len(v["failed"]) for k, v in report["outcomes"].items()})
    require(controls["suite_sha256"] == results["upstream"]["suite_sha256"], "different upstream suite")
    require(sha(coding._ENGINE.read_bytes()) == engine, "editor changed during the experiment")
    return write(output, dict(schema="ocelot.transfer.rollback.v1", engine_sha256=engine, review_sha256=REVIEW,
                              controls_sha256=CONTROLS, id=row["id"], parent=row["parent"], **identity, **facts,
                              plan_sha256=sha(PLAN.read_bytes()), results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
