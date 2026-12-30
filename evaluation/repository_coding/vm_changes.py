"""Replay the whole VM module from small lessons. Execute tests only on a trusted pinned checkout."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from .binding_transfer import apply
from .guided_ozma import cli, original
from .repair.fixtures import write
from .report_versions import KERNEL, PARENT, REVISION, VM, VM_CHECK, observer
from .run import digest, git, require


# The instructor has read the historical change. Demonstrate each
# insertion literally in a smaller context. No answer file is in the
# source tree or read by the learner.
STEPS = [
    ("setting", "module/*", 'import os\nRUN = @\nQUALIFICATION = "none"\nSTOP = @\n',
     'QUALIFICATION = "none"\n', 'CPU_MODEL = os.environ.get("OZMA_QEMU_CPU", "max")\n', False),
    ("fields", "set/*", 'COLUMNS = {"@", "qemu_version", "key"}\n',
     '"qemu_version"', '"cpu_model", ', True),
    ("launch", "list/*", 'def run_@(accel):\n    with lock:\n        argv = ["@", "-m", "256"]\n',
     '"-m"', '"-cpu", CPU_MODEL, ', True),
    ("render", "dictionary/*",
     'def run_@(accel):\n    report = {\n        "@": accel,\n        "qemu_version": qemu_version,\n'
     '        "tail": 12,\n    }\n',
     '"qemu_version": qemu_version,', '"cpu_model": CPU_MODEL,\n        ', True),
    ("validate", "function_definition.body/*",
     'def valid_@(report):\n    check_@(report)\n    if report["events"] != EVENTS:\n'
     '        raise ValueError("VM lifecycle event sequence differs from contract")\n    return report\n',
     'if report["events"] != EVENTS:\n        raise ValueError("VM lifecycle event sequence differs from contract")',
     'if not isinstance(report["cpu_model"], str) or not report["cpu_model"]:\n'
     '        raise ValueError("VM lifecycle CPU model is missing")\n    ', True),
]


# Two checks inspect syntax. Neither starts a VM nor claims to test
# a real launch or observe a real report.
ADDITIONAL = [
    '''
    def test_setting(self):
        import importlib, os
        from unittest.mock import patch
        self.assertEqual(getattr(vm, "CPU_MODEL", None), "max")
        with patch.dict(os.environ, OZMA_QEMU_CPU="example"):
            self.assertEqual(importlib.reload(vm).CPU_MODEL, "example")
        importlib.reload(vm)
''',
    '''
    def test_fields(self):
        self.assertIn("cpu_model", vm.REPORT_FIELDS)
''',
    '''
    def test_launch(self):
        import ast, inspect
        args, = [node.value for node in ast.walk(ast.parse(inspect.getsource(vm.run_lifecycle)))
                 if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                 and node.targets[0].id == "qemu_args"]
        flag, = [i for i, token in enumerate(args.elts) if isinstance(token, ast.Constant) and token.value == "-cpu"]
        self.assertEqual(ast.unparse(args.elts[flag + 1]), "CPU_MODEL")
''',
    '''
    def test_render(self):
        import ast, inspect
        report, = [node.value for node in ast.walk(ast.parse(inspect.getsource(vm.run_lifecycle)))
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                   and node.targets[0].id == "report"]
        values = [ast.unparse(v) for k, v in zip(report.keys, report.values)
                  if isinstance(k, ast.Constant) and k.value == "cpu_model"]
        self.assertEqual(values, ["CPU_MODEL"])
''',
    '''
    def test_validate(self):
        report = dict.fromkeys(vm.REPORT_FIELDS)
        report.update(report_version=2, classification="development-only", qualification="none", result="passed",
                      family_id="family-core-hypervisor", profile_id="core-hypervisor-dev-probe-x86_64",
                      scope="generic-qemu-process-lifecycle", acceleration="tcg")
        for wrong in ("", None, 1):
            report["cpu_model"] = wrong
            with self.assertRaisesRegex(ValueError, "CPU model"):
                vm.validate_report(report, None, verify_files=False)
''',
]


def substitution(step):
    _, _, _, anchor, addition, before = step
    return anchor, addition + anchor if before else anchor + addition


def replace_once(text, old, new):
    require(text.count(old) == 1, "expected one fixture occurrence")
    return text.replace(old, new)


def grade(check, text):
    result = check({VM: text})
    return dict(passed=len(result["passed"]), failed=sorted(result["failed"]))


def replay(root, parent, kernel, check, *, measured):
    # These are fixed teacher actions for the replay. The unmeasured
    # control supplies five addresses and three extra context approvals.
    work = root / "work"
    original(work, {VM: parent})
    source = work / VM
    state = None
    history, lessons = [], []
    suite = root / "test_settings.py"
    positions = [None, "1", "40:17", "346:21", "402:14", "227:5"]
    approvals = [True, False, measured, True, True, True]
    examples = 0

    def use(path):
        return ["--load-session", path] if path else []

    for i, step in enumerate([None, *STEPS]):
        if i == 0:
            name, unit, inside = "version", "integer", []
            samples = {KERNEL: kernel}
            change = ("REPORT_VERSION = 1", "REPORT_VERSION = 2")
        else:
            name, unit, template, *_ = step
            labels = ["alpha"] if measured and i > 1 else ["alpha", "beta"]
            samples = {f"{label}.py": template.replace("@", label) for label in labels}
            change = substitution(step)
            inside = ["--within"]
        teach = root / name
        original(teach, samples)
        for file, text in samples.items():
            (teach / file).write_text(replace_once(text, *change))
        examples += len(samples)
        files = [opt for path in samples for opt in ("--file", path)]
        saved = root / f"{i}.lesson"
        lesson = cli(teach, *files, "--learn-edits", "--unit", unit, *inside, *use(state), "--save-session", saved)
        require(not lesson["patch"], f"unexpected extra change in demonstration {name}")
        number, = lesson["lesson_ids"]
        lessons.append(dict(lesson_id=number))
        recall = ["--file", VM, *use(saved), "--recall-edits", number, *inside]
        question = root / f"{i}.question"
        state = root / f"{i}.done"
        current = source.read_text()
        tests = []
        if measured:
            suite.write_text(VM_CHECK + "".join(ADDITIONAL[:i]))
            tests = ["--test-edits", suite]
        if not measured and positions[i]:
            locations = cli(work, *recall)
            require(not locations["patch"] and locations["windows"], f"no location for {name}")
            recall.extend(["--target-site", positions[i]])
        # For each single-example insertion, supply the current suite
        # before reviewing a copy in a potentially different function.
        precheck = tests if inside and approvals[i] else []
        if approvals[i]:
            review = cli(work, *recall, *precheck, "--save-session", question)
            prompt, = review["questions"]
            require(prompt.get("trial") and not review["patch"], f"missing approval for {name}")
            if precheck:
                parent_check = review["checks"]
                require(prompt["check_suite"] == parent_check["suite_sha256"] and parent_check["failed"]
                        and not parent_check["tested"] and parent_check["status"] == "needs_confirmation",
                        f"expected a question on the failing parent for {name}")
            result = cli(work, "--file", VM, *use(question), "--answer-edit", review["request_id"], "use",
                         *tests, "--save-session", state)
            if measured:
                require(result["comparison"]["approved_question"] == review["request_id"], "wrong confirmation")
        else:
            result = cli(work, *recall, *tests, "--save-session", state)
        require(result["patch"] and source.read_text() == current and state.is_file(), f"no preview for {name}")
        revision = apply(dict(working=current, path=VM), result)
        source.write_text(revision)
        entry = dict(step=name, demonstrations=len(samples), approved=approvals[i],
                     site=None if measured else positions[i], changed=result["changed_sites"],
                     patch=digest(result["patch"].encode()), upstream=grade(check, revision))
        if measured:
            require(entry["patch"] == result["comparison"]["patch_sha256"], "wrong measurement")
            if precheck:
                require(parent_check["suite_sha256"] == result["checks"]["suite_sha256"], "changed suite")
                entry.update(question_runs=1, question_failures=parent_check["failed"])
            entry.update(fixed=result["comparison"]["fixed"], preserved=result["comparison"]["preserved"],
                         tested=len(result["checks"]["tested"]))
        history.append(entry)
    result = dict(examples=examples, confirmations=sum(approvals), locations=0 if measured else 5, steps=history)
    if measured:
        result["suite_runs"] = sum(1 + step["tested"] + step.get("question_runs", 0) for step in history)
    return source.read_text(), result, state, lessons


PHRASE = "add CPU selection"
DECOY = '''def old_format(qemu_version):
    preview = ["qemu", "-m", "2048"]
    record = {"name": "test", "qemu_version": qemu_version, "tail": 5}
    root = {"id", "qemu_version", "events"}
    return (1, preview, record, root)


'''
DRY_RUN = '''"""Dry run for collecting a launch request. Does not start a VM."""
import os

# A separate, compatible recorder
REPORT_VERSION = 1
QUALIFICATION = "none"
REPORT_FIELDS = {
    "result", "events", "report_version", "qemu_version",
}
EVENTS = ["started"]


@def run_lifecycle(exe, memory, qemu_version):
    qemu_args = [exe, "-m", str(memory), "-nographic"]
    report = {
        "events": EVENTS,
        "report_version": REPORT_VERSION,
        "qemu_version": qemu_version,
        "result": "passed",
    }
    return qemu_args, report


def validate_report(report, sink, verify_files=True):
    if report["report_version"] != REPORT_VERSION:
        raise ValueError("Bad schema")
    if report["events"] != EVENTS:
        raise ValueError("VM lifecycle event sequence differs from contract")
    return True
'''.replace("@", DECOY)

# Independent follow-up observations on a dry run. These aren't
# among the six checks available during the sequence.
PROBE = '''import unittest
from scripts import probe

class Preview(unittest.TestCase):
    def test_dry_run(self):
        args, report = probe.run_lifecycle("test", 377, "rev")
        self.assertEqual(args, ["test", "-cpu", "max", "-m", "377", "-nographic"])
        self.assertEqual(set(report), probe.REPORT_FIELDS)
        self.assertEqual(report, dict(report_version=2, result="passed", events=probe.EVENTS,
                                      qemu_version="rev", cpu_model="max"))
        self.assertTrue(probe.validate_report(report, None))

    def test_legacy(self):
        self.assertEqual(probe.old_format("other"),
                         (1, ["qemu", "-m", "2048"], dict(name="test", qemu_version="other", tail=5),
                          {"id", "qemu_version", "events"}))
'''


def transfer(root, parent, target, state, lessons):
    # Reopen the learned session in a separate CLI invocation at
    # every stage. Never send the grading target to a learner.
    root.mkdir()
    steps, reverse = root / "steps.json", root / "reverse.json"
    write(steps, lessons)
    write(reverse, lessons[::-1])
    report = {}

    def attempt(label, text, *, path=VM, request=("--ask-sequence", PHRASE), save=None):
        work = root / label
        original(work, {path: text})
        suite = root / f"test_{label}.py"
        suite.write_text((VM_CHECK + "".join(ADDITIONAL)).replace("qemu_vm_lifecycle", Path(path).stem))
        saved = ["--save-session", save] if save else []
        reply = cli(work, "--file", path, "--load-session", state, "--test-edits", suite, *request, *saved)
        require((work / path).read_text() == text and not reply["given"], "not an isolated preview")
        actual = apply(dict(working=text, path=path), reply) if reply["patch"] else text
        report[label] = dict(path=path, status=reply["pattern"], before=reply["before"], after=reply["after"],
                             changed=reply["changed"], order=reply["order"],
                             attempts=[[s["index"], s["checks"]["status"], len(s["checks"]["tested"])]
                                       for s in reply["steps"]])
        if reply["steps"] and reply["steps"][-1]["questions"]:
            report[label]["questions"] = reply["steps"][-1]["questions"]
        require(reply["after"] == digest(actual.encode()), "wrong final digest")
        return reply, actual

    def moved(text):
        return replace_once(text, "def validate_report", "def validate_input(x):\n"
                            "    return x in EVENTS\n\n\ndef validate_report")

    named = []
    for name, path, code, expected in [("history", VM, parent, target),
                                        ("moved", "scripts/another.py", moved(parent), moved(target))]:
        preview = root / f"{name}.preview"
        response, actual = attempt(name, code, path=path, request=("--sequence-edits", steps), save=preview)
        require(actual == expected and len(response["comparison"]["fixed"]) == 6, "failed combined preview")
        state = root / f"{name}.named"
        options = ["--routine", named[0]["routine_id"]] if named else []
        taught = cli(root / name, "--load-session", preview, "--teach-sequence", response["request_id"], PHRASE,
                     *options, "--save-session", state)
        require(taught["pattern"] == ("supported" if named else "need_examples"), "routine evidence differs")
        named.append(taught)
        report[name]["teaching"] = taught["pattern"]

    def distract(text):
        return replace_once(text, "REPORT_VERSION =", DECOY + "REPORT_VERSION =")

    held = distract(parent)
    expected = distract(target)
    reply, actual = attempt("phrase", held, path="scripts/unseen.py")
    require(actual == expected and reply["routine"]["examples"] == named[-1]["examples"], "named routine changed")
    retried, actual = attempt("reordered", held, request=("--sequence-edits", reverse, "--allow-reordering"))
    require(actual == expected and len(retried["steps"]) > 6, "expected a postponed step")
    conflict = replace_once(held, "REPORT_VERSION =", "CPU_MODEL = 'preserve'\nREPORT_VERSION =")
    missing = replace_once(parent, '"-m"', '"-memory"')
    probe = "scripts/probe.py"
    for name, path, code in [("conflict", VM, conflict), ("missing", VM, missing), ("dry", probe, DRY_RUN)]:
        response, actual = attempt(name, code, path=path)
        require(response["pattern"] == "no_alternative" and not response["patch"] and actual == code,
                "expected a withheld sequence")

    question, = report["dry"]["questions"]
    require(question.get("missing_roles") == ["with_statement"] and len(question["covers"]) == 2
            and "options" not in question, "expected a context question about both lists")

    # Show how the list change works without the enclosing statement
    # shared by both original examples. Do not re-use the old evidence
    # of a complete sequence after changing a lesson.
    example = 'def prepare(x):\n    args = [x, "-m", "4096"]\n'
    original(root / "contrast", {"example.py": example})
    (root / "contrast/example.py").write_text(replace_once(example, *substitution(STEPS[2])))
    revised = root / "revised"
    demo = cli(root / "contrast", "--file", "example.py", "--load-session", state, "--learn-edits",
               "--lesson", lessons[3]["lesson_id"], "--within", "--save-session", revised)
    require(demo["pattern"] == "supported" and not demo["patch"], "new example changed another site")
    state = revised
    outdated, _ = attempt("stale", DRY_RUN, path=probe)
    require(outdated["pattern"] == "stale" and not outdated["patch"], "old phrase survived changed evidence")
    response, actual = attempt("retaught", DRY_RUN, path=probe, request=("--sequence-edits", steps))
    require(response["patch"] and DECOY in actual, "dry run altered an unrelated helper")
    grade_probe = observer({"test_probe.py": PROBE}, {})
    for name, code in (("dry", DRY_RUN), ("retaught", actual)):
        result = grade_probe({probe: code})
        report[name]["followup"] = dict(passed=len(result["passed"]), failed=sorted(result["failed"]))
    require(report["dry"]["followup"]["passed"] == 1 and report["retaught"]["followup"]["passed"] == 2,
            "expected the follow-up observations to distinguish the dry runs")
    return report


def exercise(repo, root):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")

    def read(path, rev=PARENT):
        return git(repo, "show", f"{rev}:{path}").decode()

    parent, kernel = read(VM), read(KERNEL)
    path = "scripts/test_qemu_vm_lifecycle.py"
    tests = {path: read(path, REVISION)}
    upstream = observer(tests, {})
    more = observer({"test_settings.py": VM_CHECK + "".join(ADDITIONAL)}, {})
    measured, checked, state, lessons = replay(root / "checked", parent, kernel, upstream, measured=True)
    manual, guided, _, _ = replay(root / "guided", parent, kernel, upstream, measured=False)
    target = read(VM, REVISION)
    require(measured == manual == target, "module differs from the historical file")
    report = dict(parent=PARENT, revision=REVISION, path=VM, sha256=digest(measured.encode()),
                  checked=checked, guided=guided, controls={})
    # Only the grader removes historical changes. The learner never
    # receives the completed file or these omission results.
    cases = {"parent": parent, "complete": measured,
             "without_version": replace_once(measured, "REPORT_VERSION = 2", "REPORT_VERSION = 1")}
    for step in STEPS:
        old, new = substitution(step)
        cases[f"without_{step[0]}"] = replace_once(measured, new, old)
    for label, case in cases.items():
        report["controls"][label] = dict(upstream=grade(upstream, case), supplied=grade(more, case))
    report["reuse"] = transfer(root / "transfer", parent, target, state, lessons)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozmaos", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="run trusted pinned tests")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(write(args.report, exercise(args.ozmaos, Path(temp))))


if __name__ == "__main__":
    main()
