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
    history = []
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
        if approvals[i]:
            review = cli(work, *recall, "--save-session", question)
            prompt, = review["questions"]
            require(prompt.get("trial") and not review["patch"], f"missing approval for {name}")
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
            entry.update(fixed=result["comparison"]["fixed"], preserved=result["comparison"]["preserved"],
                         tested=len(result["checks"]["tested"]))
        history.append(entry)
    return source.read_text(), dict(examples=examples, confirmations=sum(approvals), locations=0 if measured else 5,
                                    steps=history)


def exercise(repo, root):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")

    def read(path, rev=PARENT):
        return git(repo, "show", f"{rev}:{path}").decode()

    parent, kernel = read(VM), read(KERNEL)
    path = "scripts/test_qemu_vm_lifecycle.py"
    tests = {path: read(path, REVISION)}
    upstream = observer(tests, {})
    more = observer({"test_settings.py": VM_CHECK + "".join(ADDITIONAL)}, {})
    measured, checked = replay(root / "checked", parent, kernel, upstream, measured=True)
    manual, guided = replay(root / "guided", parent, kernel, upstream, measured=False)
    target = read(VM, REVISION)
    require(measured == manual == target, "module differs from the historical file")
    report = dict(parent=PARENT, revision=REVISION, path=VM, sha256=digest(measured.encode()),
                  checked=checked, guided=guided, controls={})
    # Only the grader removes historical changes. The learner never
    # receives the completed file, control inputs or grading results.
    cases = {"parent": parent, "complete": measured,
             "without_version": replace_once(measured, "REPORT_VERSION = 2", "REPORT_VERSION = 1")}
    for step in STEPS:
        old, new = substitution(step)
        cases[f"without_{step[0]}"] = replace_once(measured, new, old)
    for label, case in cases.items():
        report["controls"][label] = dict(upstream=grade(upstream, case), supplied=grade(more, case))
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
