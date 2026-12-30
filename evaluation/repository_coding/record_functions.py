"""Restore two expressions in an inspected Ozagia file from examples. No project edits."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from .guided_ozma import cli
from .repair.fixtures import write
from .run import digest, environment, execute, require, unpack
from .transfer.inputs import version


COMMIT = "1b954697225837a25aee27239e46eceafc8d1e99"
MODULE = "tests/test_outcomes_project_workspace.py"
SEQUENCE = "_task_ids"
LOOKUP = "_tasks_by_id"
TARGETS = {
    SEQUENCE: ('[task["id"] for task in tasks]', "[]"),
    LOOKUP: ('{task["id"]: task for task in tasks}', "{}"),
}
SCHEMA = dict(record="task", fields=[["phase", "text"], ["project", "text"], ["id", "text"]])
TEACH = [
    [dict(id="init", project="red", phase="prep"), dict(phase="prep", id="read", project="red")],
    [dict(id="listen", phase="view", project="blue")],
]
REPEATED = [dict(id="unit", project="a", phase="create"), dict(id="other", project="a", phase="verify"),
            dict(phase="finish", project="b", id="unit")]
CHECKS = [[], REPEATED, REPEATED[::-1]]


def examples(name, samples):
    # The supervisor provides complete input/output pairs, without any term or code.
    def output(rows):
        if name == SEQUENCE:
            return [row["id"] for row in rows]
        return {row["id"]: row for row in rows}

    return [dict(inputs=dict(tasks=rows), output=output(rows)) for rows in samples]


def replace(text, name, expression):
    current = "    return " + TARGETS[name][0] + "\n"
    require(text.count(current) == 1, f"changed source for {name}")
    return text.replace(current, f"    return {expression}\n")


def restore(root, module, *, schema, observations, teaching):
    root.mkdir()
    work = root / "work"
    target = work / MODULE
    target.parent.mkdir(parents=True)
    blank_sequence = replace(module, SEQUENCE, TARGETS[SEQUENCE][1])
    blank_lookup = replace(module, LOOKUP, TARGETS[LOOKUP][1])
    start = replace(blank_sequence, LOOKUP, TARGETS[LOOKUP][1])
    target.write_bytes(start.encode())
    env = environment(root)
    session = ()
    records = {}
    for name, expected in [(SEQUENCE, blank_lookup), (LOOKUP, module)]:
        before = target.read_bytes()
        rows = observations[name]
        teach = root / f"{name}.json"
        teach.write_text(json.dumps(dict(name=name, parameters=["tasks"], collection=schema,
                                         examples=rows[:teaching])))
        more = root / f"{name}.checks.json"
        more.write_text(json.dumps(dict(examples=rows[teaching:])))
        first = root / f"{name}.first"
        checked = root / f"{name}.checked"
        draft = cli(work, "--file", MODULE, *session, "--learn-function", teach, "--save-session", first)
        require(draft["status"] == "draft" and draft["search"]["matches"] == 1
                and draft["baseline"]["failed"] == [0, 1] and not draft["validation"]["failed"],
                f"{name} did not produce one checked answer")
        lesson, = draft["lesson_ids"]
        challenge = cli(work, "--file", MODULE, "--load-session", first, "--lesson", lesson,
                        "--learn-function", more, "--save-session", checked)
        count = len(rows)
        require(challenge["status"] == "confirmed" and challenge["verification"]["count"] == count
                and not challenge["verification"]["failed"], f"{name} failed on new records")
        session = ("--load-session", checked)
        result = cli(work, "--file", MODULE, *session, "--recall-function", lesson)
        require(result["collection"] == draft["collection"] == challenge["collection"], "schema changed on recall")
        require(result["status"] == "recalled" and result["patch"] == draft["patch"] == challenge["patch"]
                and result["site"]["sha256"] == digest(before) and before == target.read_bytes(),
                f"{name} preview changed across processes")
        execute(work, env, ["git", "apply", "--no-index", "--whitespace=nowarn", "-"], data=result["patch"].encode())
        require(target.read_bytes() == expected.encode(), f"{name} changed the wrong bytes")
        records[name] = dict(tested=draft["search"]["tested"], matches=draft["search"]["matches"],
                             examples=teaching, further_checks=len(rows) - teaching, matched_after_reload=True,
                             patch_sha256=digest(result["patch"].encode()))
        if "fields" not in schema:
            records[name]["observed_fields"] = result["collection"]["fields"]
    return records, dict(both_empty=start, sequence_empty=blank_sequence, lookup_empty=blank_lookup,
                         restored=target.read_bytes().decode())


# The labels for this second exercise come from running the reference
# helpers on a real decompose_roadmap result. Only their JSON inputs and
# outputs reach the learner. Neither helper body is supplied as an example.
ROADMAP = """\
import json
from runpy import run_path

api = run_path("tests/test_outcomes_project_workspace.py")
row, tasks = api["_roadmap_outcome"], api["_decompose"]
start = tasks([row("start")])
chain = tasks([row("a"), row("b", depends_on=("a",))])
joined = tasks([row("one"), row("two"), row("three", project="beta", depends_on=("one", "two"))])
repeat = (*joined, dict(joined[0], description="revised", project="beta"))
samples = [start, chain, joined, (), repeat, repeat[::-1]]
print(json.dumps({name: [dict(inputs=dict(tasks=rows), output=api[name](rows)) for rows in samples]
                  for name in ("_task_ids", "_tasks_by_id")}))
"""


def roadmap(repo, root):
    root.mkdir()
    unpack(repo, root, COMMIT, ["src/ozagia", "tests/agent_harness.py", MODULE])
    env = environment(root)
    env.update(PYTHONPATH=str(root / "src"))
    _, log = execute(root, env, [sys.executable, "-B", "-c", ROADMAP])
    return json.loads(log)


# In the project the records have two further fields. Deliberately keep
# those outside the examples. Exercise both functions on five fields and
# a repeated ID that the project's original tests need not cover.
EXTRA = """\
from runpy import run_path

functions = run_path("tests/test_outcomes_project_workspace.py")
first = dict(id="one", project="red", description="a", phase="implement", depends_on=())
other = dict(id="two", project="red", description="b", phase="test", depends_on=("one",))
last = dict(id="one", project="blue", description="c", phase="review", depends_on=("two",))


def test_sequence():
    ids = functions["_task_ids"]
    assert ids(()) == []
    assert ids((first, other, last)) == ["one", "two", "one"]


def test_lookup():
    index = functions["_tasks_by_id"]
    assert index(()) == {}
    assert index((first, other, last)) == {"one": last, "two": other}
    assert index((last, other, first)) == {"one": first, "two": other}
"""


# Only the two instrumented parent runs need this pytest hook. Use
# the same trace collector as the ordinary unittest observer.
TRACE_PLUGIN = """import json
from pathlib import Path
import sys
import pytest
from line_observer import Trace

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    event = Trace(Path.cwd())
    prior = sys.gettrace()
    try:
        sys.settrace(event)
        yield
    finally:
        sys.settrace(prior)
        with open("trace.jsonl", "a") as handle:
            print(json.dumps(event.records(item.name)), file=handle)
"""


def project_cases(repo, root, text, selectors, count, *, traces=None):
    root.mkdir()
    unpack(repo, root, COMMIT, ["src/ozagia", "tests/conftest.py", "tests/agent_harness.py", MODULE])
    (root / MODULE).write_bytes(text.encode())
    if "extra.py" in selectors:
        (root / "extra.py").write_text(EXTRA)
    env = environment(root)
    env.update(PYTHONPATH=str(root / "src"), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    xml = root / "report.xml"
    plugins = []
    if traces is not None:
        observer = Path(__file__).resolve().parents[2] / "scripts" / "ocelot_unittest.py"
        (root / "line_observer.py").write_bytes(observer.read_bytes())
        (root / "observe.py").write_text(TRACE_PLUGIN)
        plugins = ["-p", "observe"]
    status, log = execute(root, env, [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", *plugins,
                                     "--tb=short", "--junitxml", str(xml), *selectors], allow_failure=True)
    cases = list(ElementTree.parse(xml).iter("testcase"))
    require(status in (0, 1) and len(cases) == count
            and all(c.find("error") is None and c.find("skipped") is None for c in cases), log[-800:])
    require(bool(status) == any(c.find("failure") is not None for c in cases), "unexpected test result")
    if traces is not None:
        events = (root / "trace.jsonl").read_text().splitlines()
        require(len(events) == count, "lost test observations")
        traces.extend(t for event in events for t in json.loads(event) if t["path"] == MODULE)
    return cases


def measure(repo, root, text):
    cases = project_cases(repo, root, text, [MODULE, "extra.py"], 38)
    extra = [c for c in cases if c.get("classname") == "extra"]
    require(len(extra) == 2, "lost additional tests")
    failed = [c for c in cases if c.find("failure") is not None]
    return dict(project_failed=sum(c not in extra for c in failed),
                additional_failed=sorted(c.get("name") for c in failed if c in extra))


def project(repo, root, module, variants):
    alternatives = dict(variants)
    for name, (expression, _) in TARGETS.items():
        for key in ("phase", "project"):
            alternatives[name + "_" + key] = replace(module, name, expression.replace('"id"', f'"{key}"'))
    alternatives["lookup_value"] = replace(module, LOOKUP, '{task["id"]: task["phase"] for task in tasks}')
    alternatives["deduplicated"] = replace(module, SEQUENCE, 'list(dict.fromkeys(task["id"] for task in tasks))')
    alternatives["first_wins"] = replace(module, LOOKUP, '{task["id"]: task for task in reversed(tasks)}')
    runs = {name: measure(repo, root / name, text) for name, text in alternatives.items()}
    for name, run in runs.items():
        if name == "restored":
            require(not run["project_failed"] and not run["additional_failed"], "the checked patch failed")
        else:
            require(run["additional_failed"], f"additional checks missed {name}")
            if name not in ("deduplicated", "first_wins"):
                require(run["project_failed"], f"project tests missed {name}")
    return dict(project_tests=36, additional_tests=2, outcomes=runs)


# Both fields agree on the teaching data. The current code therefore
# satisfies every label. Only project tests can distinguish the two here.
TIED = [[dict(id=value, phase=value, project="demo")] for value in ("read", "write")]
WEAK = [MODULE + "::test_decompose_rejects_cycles", MODULE + "::test_decompose_rejects_malformed_inputs"]


def project_runner(repo, root, names, selectors, count, allowed, calls):
    signature = digest(json.dumps([COMMIT, names, selectors]).encode())

    def check(path, source, *, traces=None):
        require(path == MODULE and source in allowed, "candidate outside the trusted inputs")
        cases = project_cases(repo, root / str(len(calls)), source, selectors, count, traces=traces)
        calls.append(digest(source.encode()))
        passed = sorted(c.get("name") for c in cases if c.find("failure") is None)
        failed = sorted(c.get("name") for c in cases if c.find("failure") is not None)
        return dict(suite_sha256=signature, sources={path: calls[-1]}, passed=passed, failed=failed)

    return check


def verify_patch(root, current, module, patch):
    work = root / "work"
    file = work / MODULE
    file.parent.mkdir(parents=True)
    file.write_bytes(current.encode())
    execute(work, environment(work), ["git", "apply", "--no-index", "-"], data=patch.encode())
    require(file.read_bytes() == module.encode(), "unexpected change to the inspected module")
    return file.read_bytes().decode()


def disambiguate(repo, root, module, name):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    root.mkdir()
    target = TARGETS[name][0]
    wrong = target.replace('"id"', '"phase"')
    current = replace(module, name, wrong)
    calls = []

    def run(selectors, count):
        check = project_runner(repo, root, name, selectors, count, (current, module), calls)
        with closing(WorldAdapter(seeds=())) as student:
            return student.learn_function(name, ["tasks"], examples(name, TIED),
                                          collection=dict(record="task"), path=MODULE, working=current,
                                          checker=check if selectors else None)

    ordinary = run([], 0)
    weak = run(WEAK, 2)
    full = run([MODULE], 36)
    for trial in (ordinary, weak, full):
        require(not trial["baseline"]["failed"] and trial["search"]["matches"] == 2,
                "expected two programs including the original")
    for trial in (ordinary, weak):
        require(trial["status"] == "ambiguous" and not trial["patch"]
                and trial["question"]["behaviours"] == 2, "weak evidence selected a key")
    require(len(calls) == 12 and calls[:6] == calls[6:] == calls[:6][::-1],
            "expected two identical schedules with reversed repeats")
    require(full["status"] == "draft" and full["patch"] and not full["question"]
            and full["checks"]["status"] == "selected" and full["validation"]["count"] == 2,
            "project checks did not distinguish the compatible expressions")
    verify_patch(root, current, module, full["patch"])
    return dict(before_passed_all_examples=True, compatible=2, without_checks=ordinary["status"],
                two_tests=weak["checks"]["status"], all_tests=full["checks"]["status"],
                calls=len(calls), tests_per_candidate=36, exact=True, patch_sha256=digest(full["patch"].encode()),
                outcomes=[dict(key="id" if o["inline"] == target else "phase", status=o["change"]["status"],
                               fixed=len(o["change"]["fixed"]), remaining=len(o["change"]["still_failing"]),
                               regressed=len(o["change"]["regressed"])) for o in full["checks"]["outcomes"]])


def joint(repo, root, module):
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    root.mkdir()
    wrong = {n: expr.replace('"id"', '"phase"') for n, (expr, _) in TARGETS.items()}
    list_wrong = replace(module, SEQUENCE, wrong[SEQUENCE])
    index_wrong = replace(module, LOOKUP, wrong[LOOKUP])
    current = replace(list_wrong, LOOKUP, wrong[LOOKUP])
    versions = (current, list_wrong, index_wrong, module)
    specs = [dict(name=name, parameters=["tasks"], collection=dict(record="task"), examples=examples(name, TIED))
             for name in TARGETS]
    calls = []
    check = project_runner(repo, root, list(TARGETS), [MODULE], 36, versions, calls)
    singles = {}
    for spec in specs:
        with closing(WorldAdapter(seeds=())) as student:
            trial = student.learn_function(**spec, path=MODULE, working=current, checker=check)
            require(trial["status"] == "failed_checks" and not trial["patch"], "single repair unexpectedly passed")
            singles[spec["name"]] = trial["status"]

    weak = project_runner(repo, root, list(TARGETS), WEAK, 2, versions, calls)
    with closing(WorldAdapter(seeds=())) as student:
        answer = student.learn_functions(specs, path=MODULE, working=current, checker=weak)
        require(answer["status"] == "ambiguous" and not answer["lesson_ids"] and not answer["patch"],
                "weak checks published a joint result")
    with closing(WorldAdapter(seeds=())) as student:
        result = student.learn_functions(specs, path=MODULE, working=current, checker=check)
        require(result["status"] == "draft" and result["combinations"] == 4 and len(result["lesson_ids"]) == 2,
                "expected a single passing pair")
        require(all(not f["baseline"]["failed"] and not f["validation"]["failed"] for f in result["functions"]),
                "both the wrong and right versions should pass the labels")
        student.save(root / "lessons")

    require(len(calls) == 32 and calls[12:22] == calls[22:] == calls[22:][::-1], "unexpected check schedule")
    applied = verify_patch(root, current, module, result["patch"])
    extra = measure(repo, root / "verification", applied)
    require(not extra["project_failed"] and not extra["additional_failed"], "failed after application")
    with closing(WorldAdapter.load(root / "lessons")) as student:
        for name, lesson in zip(TARGETS, result["lesson_ids"], strict=True):
            more = student.challenge_function(lesson, examples(name, CHECKS))
            again = student.recall_function(lesson, path=MODULE, working=current)
            require(more["status"] == "confirmed" and again["status"] == "recalled"
                    and TARGETS[name][0] in again["source"], "lesson changed after restart")

    outcomes = []
    for option in result["checks"]["outcomes"]:
        keys = ["id" if expression == TARGETS[name][0] else "phase"
                for expression, name in zip(option["inline"], TARGETS, strict=True)]
        change = option["change"]
        outcomes.append(dict(keys=keys, remaining=len(change["still_failing"]), fixed=len(change["fixed"]),
                             regressed=len(change["regressed"])))
    return dict(order=list(TARGETS), singles=singles, weak=answer["status"], combinations=result["combinations"],
                joint_calls=result["checks"]["runs"], all_calls=len(calls), outcomes=outcomes, exact=True,
                patch_sha256=digest(result["patch"].encode()), repeated_ids_passed=True, confirmed_after_reload=2)


def complete_instruction(repo, root, module):
    """One untargeted request on the same fault. The student sees no function specifications."""
    from contextlib import closing
    from substrate.world_adapter import WorldAdapter

    root.mkdir()

    def version_with(a, b):
        text = module
        for name, key in zip(TARGETS, (a, b), strict=True):
            text = replace(text, name, TARGETS[name][0].replace('"id"', json.dumps(key)))
        return text

    # Bound the trusted runner to the inspected field reads. No changes
    # to assertions, other calls or test data can enter the comparison.
    candidates = ["depends_on", "description", "id", "project"]
    allowed = {version_with(a, b) for word in candidates for a in ("phase", word) for b in ("phase", word)}
    damaged = version_with("phase", "phase")
    calls = []
    full = project_runner(repo, root, [], [MODULE], 36, allowed, calls)
    weak = project_runner(repo, root, [], WEAK, 2, allowed, calls)

    def demonstrate(filename, name_object, *, keep_assertion=False):
        with closing(WorldAdapter(seeds=())) as teacher:
            lesson = None
            for name, old, new, prefix in (("bag", "original", "wanted", "sample = "),
                                            ("row", "old", "new", "def pick(row):\n    return ")):
                keep = f'assert {name}["{old}"]\n' if keep_assertion and lesson is None else ""
                given = teacher.preview_working_edits(
                    "other.py", f'{prefix}{name}["{new}"]\n{keep}', parent=f'{prefix}{name}["{old}"]\n{keep}',
                    keep_lines=[2] if keep else [],
                    unit="auto" if lesson is None else None, lesson_id=lesson,
                    instruction="read " + (name + " " if name_object else "") + f"{old} as {new}")
                lesson, = given["lesson_ids"]
            require(given["pattern"] == "supported", "instruction not learned")
            teacher.save(root / filename)
            return given["unit"]

    def solve(check, text, lesson="named", *, locate=False):
        def coverage(path, source):
            traces = []
            return check(path, source, traces=traces), traces

        phrase = "read task phase as ?" if lesson == "named" else "read phase as ?"
        with closing(WorldAdapter.load(root / lesson)) as student:
            return student.complete_working_edit(MODULE, text, "read task ? as ?" if locate else phrase,
                                                 checker=check, coverage=coverage if locate else None)

    broad_unit = demonstrate("broad", False)
    broad = solve(full, damaged, "broad")
    require(broad["pattern"] == "too_many_words" and not calls and not broad["patch"], "unbounded search")
    # Inspect the proposals without running unapproved changes to the checks.
    def sites(filename):
        with closing(WorldAdapter.load(root / filename)) as student:
            preview = student.preview_working_edits(MODULE, damaged, instruction="read task phase as id")
        return [c["line"] for q in preview["questions"] for c in q.get("candidates", ())]

    demonstrate("unprotected", True)
    before = sites("unprotected")
    unit = demonstrate("named", True, keep_assertion=True)
    after = sites("named")
    require(before == [450, 454, 465, 468] and after == [450, 454], "unexpected scope of the instruction")
    scope = dict(keep='assert bag["original"]', before=before, after=after)
    with closing(WorldAdapter.load(root / "named")) as student:
        explicit = student.preview_working_edits(MODULE, damaged, instruction="read task phase as id", checker=full)
    require(len(calls) == 4 and explicit["patch"], "explicit instruction could not locate both expressions")
    first = len(calls)
    answer = solve(full, damaged)
    attempts = calls[first:]
    summary = answer["completion"]
    require(summary["words"] == candidates and summary["outcomes"] == ["no_match", "no_match", "selected", "no_match"],
            "different alternatives or test verdicts")
    require(summary["runs"] == len(attempts) == 32 and set(attempts) == {digest(s.encode()) for s in allowed},
            "not every inspected single and pair was measured")
    require(all(attempts[i:i+4] == attempts[28-i:32-i] for i in range(0, 16, 4)), "unrepeated comparison")
    require(answer["instruction"] == "read task phase as id" and answer["patch"] == explicit["patch"],
            "wrong instruction or patch")
    fixed = verify_patch(root, damaged, module, answer["patch"])
    independent = measure(repo, root / "verification", fixed)
    require(not independent["project_failed"] and not independent["additional_failed"], "incomplete repair")
    weak_answer = solve(weak, damaged)
    again = solve(full, fixed)
    require(all(r["pattern"] == "already_satisfied" and not r["patch"] for r in (again, weak_answer)),
            "a passing parent cannot justify another change")
    start = len(calls)
    found = solve(full, damaged, locate=True)
    detail = found["completion"]
    require(found["patch"] == answer["patch"] and found["instruction"] == answer["instruction"],
            "the two-word request did not find the same change")
    require(detail["location"] == dict(word="phase", failed=6, lines=[450, 465, 468])
            and found["changed"] == [450, 454], f"unexpected evidence or edit {detail['location']}, {found['changed']}")
    require(detail["runs"] == len(calls) - start == 34 and calls[start:] == [digest(damaged.encode())] * 2 + attempts,
            "coverage should add two original runs and preserve the comparison")
    controls = [solve(weak, damaged, locate=True), solve(full, fixed, locate=True)]
    require(all(r["pattern"] == "already_satisfied" and r["completion"]["runs"] == 2
                and not r["patch"] for r in controls), "changed a passing parent after collecting coverage")
    location = dict(instruction=detail["instruction"], evidence=detail["location"], calls=detail["runs"],
                    completed=found["instruction"], lines=found["changed"], same_comparison=True,
                    exact=True, weak=controls[0]["pattern"], repeat=controls[1]["pattern"])
    return dict(unit=unit, scope=scope, broader_unit=broad_unit, broader_candidates=broad["completion"]["count"],
                broader_status=broad["pattern"], explicit_calls=first, comparison_calls=len(attempts),
                instruction=summary["instruction"], words=summary["words"], outcomes=summary["outcomes"],
                completed=answer["instruction"], lines=answer["changed"], tests=36, distinct_sources=len(allowed),
                location=location, repeated_ids_passed=True, weak=weak_answer["pattern"], repeat=again["pattern"],
                exact=True, patch_sha256=digest(answer["patch"].encode()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--check", action="store_true", help="run trusted project code in temporary copies")
    args = parser.parse_args()
    repo = args.repo.resolve()
    module = version(repo, COMMIT, MODULE)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        labels = {name: examples(name, TEACH + CHECKS) for name in TARGETS}
        records, variants = restore(root / "declared", module, schema=SCHEMA, observations=labels, teaching=len(TEACH))
        report = dict(commit=COMMIT, file=MODULE, exercise="two guided expressions in inspected code",
                      schema=SCHEMA, learned=records, exact=variants["restored"] == module,
                      file_sha256=digest(module.encode()), independent_issue=False)
        if args.check:
            observed = roadmap(repo, root / "producer")
            inferred, full = restore(root / "inferred", module, schema=dict(record="task"),
                                     observations=observed, teaching=2)
            lengths = [len(row["inputs"]["tasks"]) for row in observed[SEQUENCE]]
            require(full == variants and lengths == [3, 6, 9, 0, 10, 10], "unexpected observations or patch")
            for name in TARGETS:
                require(inferred[name]["patch_sha256"] == records[name]["patch_sha256"],
                        f"{name} patch differs between full observations and explicit fields")
                require(len(inferred[name]["observed_fields"]) == 5, f"{name} did not infer the full record")
            report["roadmap"] = dict(supplied=dict(record="task"), learned=inferred, rows=lengths,
                                     same_patches=True, labels="observed in the complete reference module")
            report["disambiguation"] = {n: disambiguate(repo, root / n, module, n) for n in TARGETS}
            report["joint"] = joint(repo, root / "joint", module)
            report["instruction"] = complete_instruction(repo, root / "instruction", module)
            require(report["instruction"]["patch_sha256"] == report["joint"]["patch_sha256"],
                    "the two learning paths disagree")
            report["checks"] = project(repo, root, module, full)
        print(write(args.output, report))


if __name__ == "__main__":
    main()
