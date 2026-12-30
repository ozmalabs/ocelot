"""Check two Ozagia callers and a test double against a separate, fixed suite."""
import argparse
from contextlib import closing
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from domains.repository_checks import unittest_checks
from substrate.world_adapter import WorldAdapter

from . import binding_transfer as study, working_files
from .repair.fixtures import write
from .run import digest, environment, execute, git, require, unpack


REVISION = "ba41b2fc4d80959643e08b99b2216d0018dc3af2"
PARENT = "1e2e816b86629ee1ce296a223f3c256884877c75"
PROACTIVE = "src/ozagia/core/proactive_context.py"
ROUTES = "src/ozagia/core/structural_intent.py"
TASKS = {
    "context": (PROACTIVE, "tests/test_proactive_context.py"),
    "lookup": ("src/ozagia/intent/structural.py", "tests/test_structural_intent_routing.py"),
}
LESSONS = [
    ("parameters", ("class Agent:\n    def ping(self): pass", "class Test:\n    def status(self): return True"),
     "(self)", "(self, *, force=False)"),
    ("call", ("def ask(cache): return cache.staleness()", "def updated(index):\n    answer = index.staleness()"),
     ".staleness()", ".staleness(force=True)"),
]

# The two checks are external to the editable files. Keep the original
# test doubles in the call path. Record a successful call only if the
# real implementation of the double actually accepted its arguments.
SUPPORT = '''
from pathlib import Path
import sys
import unittest

base = Path(__file__).parent
sys.path[:0] = [str(base / "src"), str(base / "tests")]
'''
USERS = {
    "context": '''
from ozagia.core.proactive_context import build_context, retrieve_proactive_context
from test_proactive_context import Memory

def sample(state):
    return Record({}, freshness=state)

def first(memory):
    return retrieve_proactive_context(memory, "example")["freshness"]

def second(memory):
    return build_context(memory, "Who calls trace?")["freshness"]
''',
    "lookup": '''
from ozagia.intent.structural import definition_hint, query
from test_structural_intent_routing import _Memory as Memory

def sample(state):
    return Record(freshness=state)

def first(memory):
    return definition_hint(memory, "^def sample")[0].split()[-1]

def second(memory):
    return query(memory, "resolve", "sample")["freshness"]
''',
}
TESTS = '''
class Record(Memory):
    def staleness(self, *args, **kwargs):
        result = super().staleness(*args, **kwargs)
        self.seen.append((args, kwargs))
        return result

class Checks(unittest.TestCase):
    def test_original(self):
        m = sample("stale")
        m.seen = []
        self.assertEqual(m.staleness(), {"freshness": "stale"})

    def check_path(self, run):
        m = sample("stale")
        m.seen = []
        self.assertEqual(run(m), "stale")
        self.assertEqual(m.seen, [((), {"force": True})])

    def test_first(self):
        self.check_path(first)

    def test_second(self):
        self.check_path(second)
'''
EXTRA = '''
class Other(unittest.TestCase):
    def test_default(self):
        import inspect
        option = inspect.signature(Memory.staleness).parameters.get("force")
        self.assertIsNotNone(option)
        self.assertIs(option.default, False)
        self.assertEqual(option.kind, inspect.Parameter.KEYWORD_ONLY)

    def test_next(self):
        m = sample("offline")
        m.seen = []
        self.assertEqual([second(m), first(m), first(m)], ["offline"] * 3)
        self.assertEqual(m.seen, [((), {"force": True})] * 3)

    def test_ordinary(self):
        m = sample("fresh")
        m.seen = []
        self.assertEqual(m.staleness(), {"freshness": "fresh"})
'''


def pins(sources):
    return {k: digest(v.encode()) for k, v in sources.items()}


def examples(session):
    steps = []
    with closing(WorldAdapter(seeds=())) as agent:
        for unit, snippets, before, after in LESSONS:
            original = {f"demo{i}.py": s + "\n" for i, s in enumerate(snippets)}
            changed = {p: t.replace(before, after) for p, t in original.items()}
            lesson = agent.preview_working_files(changed, parents=original, unit=unit)
            require(lesson["pattern"] == "supported" and not lesson["patch"], "incomplete teaching")
            number, = lesson["lesson_ids"]
            steps.append(dict(lesson_id=number))
        agent.save(session)
    return steps


def measure(task, sources, deps, mode):
    names = ["Checks.test_original", "Checks.test_first", "Checks.test_second"]
    if mode == "first":
        names.pop()
    if mode == "second":
        names.pop(1)
    if mode == "extra":
        names = ["Other.test_default", "Other.test_next", "Other.test_ordinary"]
    checks = SUPPORT + USERS[task] + TESTS + (EXTRA if mode == "extra" else "")
    methods = ["test_usage." + k for k in names]
    with unittest_checks({**deps, **sources, "test_usage.py": checks}, methods) as suite:
        grade = suite.run(None)
        require("invalid" not in grade, f"incomplete {task} run ({grade.get('invalid')})")
        return dict(sources=pins(sources), suite_sha256=study.digest([pins(deps), checks, methods]),
                    passed=grade["passed"], failed=grade["failed"])


INTENT = [
    "test_structural_query_forces_freshness_after_immediate_source_edit",
    "test_structural_query_fails_closed_when_forced_verification_is_unknown",
    "test_definition_hint_forces_freshness_after_immediate_source_edit",
    "test_structural_prompt_router_forces_freshness_after_immediate_source_edit",
]


def project(repo, root, files):
    # For independent grading only, supply all other changes in the
    # project including the actual implementation of the new keyword.
    modules = [task[1] for task in TASKS.values()]
    root.mkdir()
    unpack(repo, root, REVISION, ["src/ozagia", "tests/conftest.py", "tests/test_intent.py", *modules])
    for path, text in files.items():
        (root / path).write_text(text)
    env = environment(root)
    env.update(PYTHONPATH=str(root / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    xml = root / "report.xml"
    tests = [*modules, *("tests/test_intent.py::" + k for k in INTENT)]
    code, log = execute(root, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                    "--tb=short", "--junitxml", str(xml), *tests], allow_failure=True)
    cases = list(ElementTree.parse(xml).iter("testcase"))
    require(code in (0, 1) and cases and all(c.find("error") is None and c.find("skipped") is None for c in cases),
            log[-800:])
    failed = sorted(c.get("name") for c in cases if c.find("failure") is not None)
    require(bool(code) == bool(failed) and set(INTENT) <= {c.get("name") for c in cases}, "incomplete project suite")
    return dict(passed=len(cases) - len(failed), failed=failed)


def trial(session, steps, task, original, deps, mode, *, single=None, path=None):
    inputs = {path: original[path]} if path else original
    observations = []
    last = {}

    def check(snapshot):
        last.clear()
        last.update(snapshot)
        report = measure(task, {**original, **snapshot}, deps, mode)
        observations.append(report)
        if path:
            return dict(report, sources=pins(snapshot),
                        suite_sha256=study.digest([report["suite_sha256"], pins(
                            {k: v for k, v in original.items() if k != path})]))
        return report

    with closing(WorldAdapter.load(session)) as agent:
        if single is not None:
            result = agent.preview_working_files(inputs, check_files=check, **steps[single])
        elif path:
            result = agent.preview_edit_sequence(path, inputs[path], steps, together=True,
                                                 checker=lambda name, text: check({name: text}))
        else:
            result = agent.preview_file_sequence(inputs, steps, together=True, check_files=check)
    applied = working_files.apply(inputs, result)
    if result["patch"]:
        require(applied == pins(last) and not observations[-1]["failed"], "not the confirmed file set")
    else:
        require(applied == pins(inputs), "change without a patch")
    current = {**original, **last} if result["patch"] else original
    row = dict(status=result["pattern"], outcome=result.get("checks", {}).get("status", result["pattern"]),
               runs=len(observations), after=pins(current), changed=result["changed"],
               observations=study.digest(observations))
    if "joint" in result:
        row.update(combinations=len(result["joint"]["tested"]), selected=result["joint"]["selected"])
    return current, row


def exercise(repo, root, *, baseline):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected Ozagia parent")
    session = root / "trained"
    steps = examples(session)
    outcomes = {}
    for task, parts in TASKS.items():
        original = {p: study.version(repo, PARENT, p) for p in parts}
        deps = {p: study.version(repo, PARENT, p) for p in (PROACTIVE, ROUTES) if p not in parts}
        rows, material = {}, {}

        def run(label, supplied, mode="both", **scope):
            current, row = trial(session, supplied, task, original, deps, mode, **scope)
            rows[label], material[label] = row, current
            print(task, label, row["outcome"], row["runs"], row["changed"], flush=True)

        if baseline:
            run("signature_only", steps, single=0)
            run("calls_only", steps, single=1)
            for i, path in enumerate(parts):
                run(f"file_{i}", steps, path=path)
                run(f"file_{i}_reverse", steps[::-1], path=path)
        else:
            for mode in ("both", "first", "second"):
                run(mode, steps, mode)
                run(mode + "_reverse", steps[::-1], mode)

        # Open the target after recording previews. Grade each distinct
        # version, including the two ways of changing only one file.
        target = {p: study.version(repo, REVISION, p) for p in parts}
        grades, identities = {}, {}
        controls = dict(parent=original, target=target, callers={**original, parts[0]: target[parts[0]]},
                        double={**original, parts[1]: target[parts[1]]})
        for key, current in {**controls, **material}.items():
            stamp = study.digest(pins(current))
            identities[key] = stamp
            if stamp not in grades:
                grades[stamp] = dict(extra=measure(task, current, deps, "extra")["failed"],
                                     project=project(repo, root / (task + key), current))
        for key, row in rows.items():
            row.update(exact=material[key] == target)
        outcomes[task] = dict(paths=parts, identities=identities, grades=grades, trials=rows)
    return dict(parent=PARENT, revision=REVISION, lessons=study.digest(LESSONS), tasks=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", required=True, help="run trusted Ozagia history")
    parser.add_argument("--baseline", action="store_true", help="try one lesson or one file at a time")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(write(args.report, exercise(args.ozagia, Path(temp), baseline=args.baseline)))


if __name__ == "__main__":
    main()
