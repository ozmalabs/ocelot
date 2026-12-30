"""Replay only the version edits in one OzmaOS change using full snapshots."""
import argparse
import ast
from contextlib import closing
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from domains.repository_checks import corpus_id, unittest_checks
from substrate.world_adapter import WorldAdapter

from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import digest, git, require


REVISION = "fdcdb357c25e77af8d4e1cdca59c15e5f1761eb8"
PARENT = "3884c1a13b1b4b0a9ab45358e59a881c34606cd2"
KERNEL, VM, IMAGE = ("scripts/" + name + ".py" for name in
                     ("kernel_module_probe_report", "qemu_vm_lifecycle", "core_appliance_image_report"))
DEMO = "FORMAT = 1\nLEVEL = 1\n"
CHECKS = """import unittest
from scripts import core_appliance_image_report as image
from scripts import kernel_module_probe_report as kernel
from scripts import qemu_vm_lifecycle as vm

class Versions(unittest.TestCase):
    def test_kernel(self): self.assertEqual(kernel.REPORT_VERSION, 2)
    def test_vm(self): self.assertEqual(vm.REPORT_VERSION, 2)
    def test_image(self): self.assertEqual(image.REPORT_VERSION, 1)
"""


VM_CHECK = """import unittest
from scripts import qemu_vm_lifecycle as vm

class Versions(unittest.TestCase):
    def test_vm(self): self.assertEqual(vm.REPORT_VERSION, 2)
"""


CONFLICT = """import unittest
from scripts import core_appliance_image_report as image
from scripts import qemu_vm_lifecycle as vm

class Versions(unittest.TestCase):
    def test_vm(self): self.assertEqual(vm.REPORT_VERSION, 1)
    def test_image(self): self.assertEqual(image.REPORT_VERSION, 2)
"""


RESOURCES = (
    "core/ozmad/profiles/core-appliance-dev.json",
    "core/ozmad/profiles/core-appliance-dev-capabilities.json",
    "core/ozmad/profiles/core-appliance-dev-provenance.json",
    "scripts/qemu-core-appliance-dev-smoke.sh",
    "scripts/render-core-appliance-image-report.py",
    "scripts/qemu-dev-initramfs-smoke.sh",
    "scripts/build-qemu-dev-initramfs.sh",
)


def observer(modules, resources):
    # These upstream test modules resolve assets from their own
    # package paths. Stage the original files and explicit resources.
    methods = [f"{path[:-3].replace('/', '.')}.{cls.name}.{method.name}"
               for path, text in modules.items() for cls in ast.parse(text).body if isinstance(cls, ast.ClassDef)
               for method in cls.body if isinstance(method, ast.FunctionDef) and method.name.startswith("test_")]

    def check(files):
        with unittest_checks({**files, **modules}, methods) as suite:
            original(suite.root, resources)
            result = suite.run(None)
            require("invalid" not in result, f"incomplete grade ({result.get('invalid')})")
            stamp = digest((suite.suite_sha256 + corpus_id({**modules, **resources})).encode())
            return dict(sources={p: digest(t.encode()) for p, t in files.items()}, suite_sha256=stamp,
                        passed=result["passed"], failed=result["failed"])

    return check


def confirm(root, parent, version, full):
    work = root / "confirm"
    original(work, parent)
    (work / KERNEL).write_text(version[KERNEL])
    lesson, question, saved = (root / name for name in ("example", "question", "accepted"))
    demo = cli(work, "--file", KERNEL, "--learn-edits", "--unit", "integer", "--save-session", lesson)
    number, = demo["lesson_ids"]
    files = ("--file", VM, "--file", IMAGE)
    request = cli(work, *files, "--load-session", lesson, "--recall-edits", number, "--save-session", question)
    prompt, = request["questions"]
    require(prompt["trial"] and prompt["path"] == VM and prompt["options"] == dict(use="2", keep="1")
            and not request["patch"], "expected a proposed VM example")
    answer = (*files, "--load-session", question, "--answer-edit", request["request_id"], "use")
    original_question = question.read_bytes()
    unchecked = cli(work, *answer)
    suite = root / "test_versions.py"
    suite.write_text(CONFLICT)
    conflict = cli(work, *answer, "--test-edits", suite, "--save-session", saved)
    require(not conflict["patch"] and not saved.exists() and not conflict["session_saved"]
            and any(not row["failed"] for row in conflict["checks"]["tested"]),
            "expected a pass outside the approved scope")
    suite.write_text(VM_CHECK)
    accepted = cli(work, *answer, "--test-edits", suite, "--save-session", saved)
    require(accepted["session_saved"] and saved.is_file() and question.read_bytes() == original_question,
            "expected a separate confirmed session")
    require(accepted["comparison"]["approved_question"] == request["request_id"]
            and accepted["comparison"]["patch_sha256"] == digest(accepted["patch"].encode()),
            "expected the measured change")
    require(all((work / p).read_text() == parent[p] for p in (VM, IMAGE)), "preview wrote to source files")
    subprocess.run(["git", "apply", "-"], cwd=work, input=accepted["patch"].encode(), check=True, timeout=30)
    actual = {p: (work / p).read_bytes().decode() for p in parent}
    require(actual == version, "expected just the two version edits")
    grade = full(actual)
    measurements = accepted["checks"]
    return dict(status=accepted["status"], taught=KERNEL, approved=accepted["answered_site"],
                offered=len(prompt["covers"]), unchecked=unchecked["changed"], changed=accepted["changed"],
                patch=accepted["comparison"]["patch_sha256"], selection=measurements["status"],
                options=measurements["count"], tested=len(measurements["tested"]), version_only=actual == version,
                warnings=measurements.get("unchanged_outcomes", []), conflict=conflict["checks"]["status"],
                blocked=not conflict["session_saved"], passed=len(grade["passed"]), failed=sorted(grade["failed"]))


def exercise(repo, root):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")
    paths = (KERNEL, VM, IMAGE)
    parent, target = ({p: git(repo, "show", f"{rev}:{p}").decode() for p in paths} for rev in (PARENT, REVISION))
    version = dict(parent)
    rest = dict(target)
    for p in (KERNEL, VM):
        for sources, old, new in ((version, "1", "2"), (rest, "2", "1")):
            label = "REPORT_VERSION = "
            require(sources[p].count(label + old + "\n") == 1, "expected one version")
            sources[p] = sources[p].replace(label + old + "\n", label + new + "\n")
    modules = {"scripts/test_" + Path(p).name: git(repo, "show", f"{REVISION}:scripts/test_{Path(p).name}").decode()
               for p in paths}
    resources = {p: git(repo, "show", f"{REVISION}:{p}").decode() for p in RESOURCES}
    checks = {"test_versions.py": CHECKS}
    upstream = observer(modules, resources)
    full = observer({**modules, **checks}, resources)
    vm_only = observer({**modules, "test_versions.py": VM_CHECK}, resources)
    with closing(WorldAdapter(seeds=())) as agent:
        demo = agent.preview_working_edits("formats.py", DEMO.replace("1", "2"), parent=DEMO, unit="integer")
        opts = dict(lesson_id=demo["lesson_ids"][0])
        agent.save(root / "saved")

    def run(name, sources, tests, *, ablate=False):
        with closing(WorldAdapter.load(root / "saved")) as agent:
            if ablate:
                index = agent.inner.rule_names().index("binding_check_placements")
                require(agent.inner.remove_rule(index), "cannot remove placement rule")
            try:
                result = agent.preview_working_files(sources, check_files=tests, **opts)
            except ValueError as exc:
                return dict(error=str(exc))
        checkout = root / name
        original(checkout, sources)
        if result["patch"]:
            subprocess.run(["git", "apply", "--no-index", "-"], cwd=checkout, input=result["patch"].encode(),
                           check=True, timeout=30)
        actual = {path: (checkout / path).read_bytes().decode() for path in paths}
        require({f["path"]: f["after"] for f in result["files"]} ==
                {p: digest(text.encode()) for p, text in actual.items()}, "wrong rendered file")
        grade = full(actual)
        report = result.get("checks", {})
        return dict(status=result["status"], changed=result["changed"], exact=actual == target,
                    version_only=actual == version, unchanged=actual == sources, patch=digest(result["patch"].encode()),
                    selection=report.get("status"), options=report.get("count"), tested=len(report.get("tested", ())),
                    warnings=report.get("unchanged_outcomes", []), originally_failed=report.get("failed"),
                    passed=len(grade["passed"]), failed=sorted(grade["failed"]))

    return dict(unchecked=run("unchecked", parent, None), parent=run("parent", parent, observer(checks, {})),
                upstream=run("upstream", rest, upstream), combined=run("combined", rest, full),
                complete=run("complete", target, full), ablated=run("ablated", rest, full, ablate=True),
                one_more=run("one_more", rest, vm_only), one_example=confirm(root, parent, version, full))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozmaos", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", required=True, help="run trusted pinned report tests")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        print(write(args.report, exercise(args.ozmaos, Path(tmp))))


if __name__ == "__main__":
    main()
