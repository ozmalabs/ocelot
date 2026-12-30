"""Exercise the actual two Ozagia entry points in a disposable suite."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.repository_checks import suite_checks
from substrate.world_adapter import WorldAdapter
from ..binding_transfer import apply
from ..repair.fixtures import write
from .inputs import digest, git, sha, version
from .keyword_history import teach


REVISION = "c9107397baca653caf16b34174ec5190136ec56a"
PARENT = "ae7477aa39571a7ef290e56d20e6837cdec2cdaa"
MODULE = "ozagia/core/outcomes/worker.py"
IMPORTS = ("ozagia/__init__", "ozagia/config", "ozagia/core/__init__", "ozagia/core/contracts",
           "ozagia/core/evidence", "ozagia/core/evidence_store", "ozagia/edit/__init__", "ozagia/edit/txn")
SETUP = '''import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from ozagia.core.outcomes import OutcomeStore, WorkerResult, dispatch_once, run_once


class Job(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.store = OutcomeStore(root, state_dir=root / "state")
        self.intent = self.store.submit_intent("Correct a heading", intent_id="document")["intent_id"]
        self.store.add_work(self.intent, "Edit the title", work_id="title")

    def test_original(self):
        item = dispatch_once(self.store, self.intent, worker_ref="worker:old", assignment_ref="assignment:old")
        self.assertEqual(item["record"]["payload"]["assignment_ref"], "assignment:old")
        self.assertIsNone(item["record"]["payload"]["baseline_ref"])
'''
DISPATCH = '''
    def test_dispatch(self):
        item = dispatch_once(self.store, self.intent, worker_ref="worker:copy", baseline_ref="tree:alpha")
        self.assertEqual(item["record"]["payload"]["baseline_ref"], "tree:alpha")
'''
RUN = '''
    def test_run(self):
        result = run_once(self.store, self.intent, worker_ref="worker:run", assignment_ref="assignment:1",
                          executor=lambda item: WorkerResult("succeeded"), baseline_ref="tree:beta")
        self.assertEqual(result["attempt"]["record"]["payload"]["baseline_ref"], "tree:beta")
        self.assertEqual(result["finished"]["outcome"], "succeeded")
'''
EXTRA = '''
    def test_forward_once(self):
        seen = []
        def work(item):
            payload = item["record"]["payload"]
            seen.append((payload["assignment_ref"], payload["baseline_ref"]))
            return WorkerResult("succeeded")
        run_once(self.store, self.intent, worker_ref="worker:print", executor=work,
                 assignment_ref="assignment:2", baseline_ref="tree:gamma")
        self.assertIsNone(run_once(self.store, self.intent, worker_ref="worker:print", executor=work))
        self.assertEqual(seen, [("assignment:2", "tree:gamma")])
'''


def sources(repo):
    paths = git(repo, "ls-tree", "-r", "--name-only", PARENT, "src/ozagia/core/outcomes").splitlines()
    names = [*(f"{k}.py" for k in IMPORTS), *(p[4:] for p in paths if p.endswith(".py"))]
    return {name: version(repo, PARENT, f"src/{name}") for name in names}


class Observer:
    def __init__(self, suite, original, module, budget):
        self.module = module
        self.budget = budget
        self.suite = suite
        self.original = original
        self.trials = []

    def sample(self, name, source, trace):
        if name != self.module or len(self.trials) >= self.budget:
            raise ValueError("unexpected source or check count")
        change = None if source == self.original else dict(path=name, updated=source)
        result = self.suite.measure(change, trace=trace)
        if "invalid" in result:
            raise ValueError("incomplete measurement")
        report = dict(sources={name: sha(source.encode())}, suite_sha256=self.suite.suite_sha256,
                      passed=result["passed"], failed=result["failed"])
        self.trials.append(report)
        if trace:
            return report, [r for r in result["traces"] if r["path"] == name]
        return report

    def __call__(self, name, source):
        return self.sample(name, source, False)

    def coverage(self, name, source):
        return self.sample(name, source, True)


def attempt(snapshot, entry, state, *, joint=False, follow=False, module=MODULE, budget=10,
            locations=False):
    original = snapshot[module]
    with closing(WorldAdapter.load(state)) as w, suite_checks(snapshot, [entry], calls=True) as s:
        checks = Observer(s, original, module, budget)
        result = w.compare_working_lessons(module, original, checker=checks, coverage=checks.coverage,
                                           trial_budget=budget, rejected_keyword=True, joint_keyword=joint,
                                           follow_keyword=follow)
        comparison = result["lesson_comparison"]
        after = apply(dict(path=module, working=original), result)
        evidence = dict(keyword=comparison["rejected_keyword"], status=comparison["status"],
                        before=sha(original.encode()), after=sha(after.encode()), readings=digest(checks.trials),
                        instruction=result.get("instruction"), runs=len(checks.trials),
                        failures=[len(r["failed"]) for r in checks.trials])
        if follow:
            evidence.update(first=comparison.get("first", {}).get("rejected_keyword"),
                            next_rejection=comparison.get("next_rejection"),
                            intermediate=comparison.get("intermediate"))
        if locations:
            evidence["location"] = result.get("completion", {}).get("location")
        if joint or follow:
            evidence["checks"] = [dict(source=t["sources"][module], failed=t["failed"]) for t in checks.trials]
        return after, evidence


def outcomes(snapshot, entry):
    with suite_checks(snapshot, [entry]) as suite:
        report = suite.run(None)
    return dict(passed=sorted(report["passed"]), failed=sorted(report["failed"]))


def run(repo, output, candidate=None, *, joint=False, outer=False, follow=False):
    snapshot = sources(repo)
    parent = dict(snapshot)
    with TemporaryDirectory() as tmp:
        state, entry = Path(tmp) / "lessons", Path(tmp) / "test_worker.py"
        teach(state)
        steps = []
        requests = (DISPATCH + RUN,) if joint else (DISPATCH, DISPATCH + RUN)
        if outer or follow:
            requests = (RUN,)
        for check in requests:
            entry.write_text(SETUP + check)
            snapshot[MODULE], report = attempt(snapshot, entry, state, joint=joint, follow=follow,
                                                budget=16 if outer or follow else 10)
            steps.append(report)
        if candidate is not None:
            # Freeze the response before any held check or comparison.
            with candidate.open("xb") as f:
                f.write(snapshot[MODULE].encode())
        entry.write_text(SETUP + DISPATCH + RUN + EXTRA)
        controls = dict(parent=outcomes(parent, entry), candidate=outcomes(snapshot, entry))
        actual = version(repo, REVISION, "src/" + MODULE)
        controls["reference"] = outcomes({**snapshot, MODULE: actual}, entry)
    changed = git(repo, "diff", "--name-only", PARENT, REVISION).splitlines()
    if changed != ["src/" + MODULE] or len(controls["parent"]["failed"]) != 3 or controls["reference"]["failed"]:
        raise ValueError("changed controls")
    result = dict(parent=PARENT, revision=REVISION, files=changed, input=digest(parent), steps=steps,
                  candidate=sha(snapshot[MODULE].encode()), reference=sha(actual.encode()),
                  identical=snapshot[MODULE] == actual, outcomes=controls)
    if outer or follow:
        result.update(mode="follow" if follow else "outer", visible=sha((SETUP + RUN).encode()),
                      held=sha((DISPATCH + EXTRA).encode()))
    print(write(output, result))
    print([step["status"] for step in steps], result["identical"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--candidate", type=Path, help="save the proposed worker in a new file before grading")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--joint", action="store_true", help="supply both failed calls in a single comparison")
    mode.add_argument("--outer", action="store_true", help="withhold the direct check of the inner function")
    mode.add_argument("--follow", action="store_true", help="withhold the inner check and trace a failed change")
    args = parser.parse_args()
    run(args.repo, args.output, args.candidate, joint=args.joint, outer=args.outer, follow=args.follow)
