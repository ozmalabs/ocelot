"""Replay the inspected Studio implementation using taught edits and explicit positions.

The reviewer supplies all examples, units, positions and order. The agent
receives only those demonstrations and the file being previewed. Apply
patches with Git in scratch space. An optional independent check runs
the pinned Studio tests on a trusted archive after generation.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from . import binding_transfer as study
from .repair.fixtures import write
from .run import environment, execute, git, require, unpack
from .transfer.inputs import digest
from .transfer.studio import BROWSER, browser_outcomes, unit_checks

TARGET = "graph/studio/studio.mjs"
PARENT = "d95aa38a6561f064ea1bacdba1b0de3108298541"
REVISION = "ad76155ce4cff44302fac5e2946ccce6b2e59b67"

# Working coordinates before the corresponding step. Two insertions
# shift the second coordinate on replay.
STEPS = {
    "remember": ["901:58"], "move": ["908:3"], "arg": ["921:24"], "loss": ["921:1"],
    "access": ["922:6", "933:6"], "test": ["934:6"], "guard": ["921:52", "932:20"], "down": ["900:22"],
}


def demonstrations():
    def pair(name, unit, rows):
        return name, (unit, *("\n".join(column) + "\n" for column in zip(*rows, strict=True)))

    callbacks = ("u=event=>{\n  return go(event);\n};", "v=pt=>{\n  if(ok) stop(pt);\n};")
    for label, test in (("down", "drag"), ("guard", "drag?.id!=={}.pointerId")):
        yield pair(label, "arrow_function/*", [
            (x, x.replace("{\n", "{\n  if(" + test.format(p) + ")return;\n"))
            for x, p in zip(callbacks, ("event", "pt"), strict=True)])
    yield pair("remember", "object/*", [
        (x, x.replace("{x:", "{id:e.pointerId,x:"))
        for x in ("a={x:e.clientX,y:e.clientY,other};", "b={x:e.clientX,y:e.clientY,mode:99,view:preview};")])
    yield pair("move", "if_statement/*", [
        (f"if(!{a})return;", f"if({a}?.id!==e.pointerId)return;") for a in ("hold", "token")])
    yield pair("loss", "assignment_expression/assignment_expression", [
        (f"canvas.onpointercancel={b};", f"canvas.onpointercancel=canvas.onlostpointercapture={b};")
        for b in ("stop", "cancel")])
    yield pair("arg", "arrow_function/*", [
        (x, x.replace("()=", "e=")) for x in ("u=()=>{\n  start();\n};", "v=()=>{\n  return 2;\n};")])
    yield pair("access", "member_expression/*", [
        (f"{a}?.{b};", f"{a}.{b};") for a, b in (("p", "x"), ("q", "y"))])
    yield pair("test", "binary_expression/*", [
        (f"if(drag && {a})go();", f"if({a})go();") for a in ("n > 4", "x + y < 10")])


def checks(studio, actual):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = environment(root)
        unpack(studio, root, PARENT, ["graph"])
        unpack(studio, root, REVISION, [BROWSER])
        tests = study.version(studio, REVISION, BROWSER).encode()
        require((root / BROWSER).read_bytes() == tests, "test version changed")
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])

        def browser(*, webgl=False):
            options, args = env.copy(), ["node", "tests/browser.mjs"]
            if webgl:
                # Studio only checks lost capture on landmarks in this mode.
                options.update(STUDIO_TEST_GL="1", LIBGL_ALWAYS_SOFTWARE="1", LP_NUM_THREADS="4")
                args = ["xvfb-run", "-a", "-s", "-screen 0 1920x1200x24", *args]
            return execute(root / "graph", options, args, allow_failure=True)

        code, log = browser()
        require(code and "AssertionError" in log and BROWSER + ":45:46" in log, log[-1200:])
        (root / TARGET).write_bytes(actual)
        results = browser_outcomes(*browser())
        results["webgl"] = browser_outcomes(*browser(webgl=True))
        results.update(unit_checks(root, env))
        require((root / TARGET).read_bytes() == actual and (root / BROWSER).read_bytes() == tests,
                "source changed during verification")
        missing_capture = actual.replace(b"canvas.onlostpointercapture=", b"")
        require(missing_capture != actual, "missing control")
        (root / TARGET).write_bytes(missing_capture)
        code, log = browser(webgl=True)
        require(code and "AssertionError" in log and BROWSER + ":192:14" in log, log[-1200:])

        # A second pointerdown isn't exercised by the supplied regression.
        # Observe the attempt to capture it, independently of browser errors
        # for synthetic events, and leave subsequent test events unchanged.
        marker = b"    const pan=await cameraX();\n"
        extra = b"""    const firstOwner=await owner();
    await surface.evaluate(c=>{c.setPointerCapture=id=>window.secondCapture=id;});
    await otherPointer('pointerdown');
    assert.equal(await page.evaluate(()=>window.secondCapture),undefined,'second pointer captured');
    await surface.evaluate((c,id)=>{delete c.setPointerCapture;window.dragOwner=id;},firstOwner);
"""
        require(tests.count(marker) == 1, "ambiguous test position")
        (root / BROWSER).write_bytes(tests.replace(marker, marker + extra))
        (root / TARGET).write_bytes(actual.replace(b"  if(drag)return;\n", b""))
        code, log = browser()
        require(code and "AssertionError" in log and "second pointer captured" in log, log[-1200:])
        (root / TARGET).write_bytes(actual)
        results["second_down"] = browser_outcomes(*browser())
        return dict(parent_failed_at=BROWSER + ":45:46", test=study.sha(tests), generated=results,
                    without_capture_failed_at=BROWSER + ":192:14", without_down="second pointer captured",
                    additional_test=study.sha(extra))


def run(studio, scratch, *, check=False):
    require(git(studio, "rev-parse", REVISION + "^").decode().strip() == PARENT, "changed parent")
    folder = scratch / "work"
    target = folder / TARGET
    target.parent.mkdir(parents=True)
    original = study.version(studio, PARENT, TARGET)
    target.write_bytes(original.encode())
    lessons = dict(demonstrations())
    for label, (_, old, _) in lessons.items():
        (folder / (label + ".mjs")).write_bytes(old.encode())
    for command in (["init", "-q"], ["add", "."], ["commit", "-qm", "Original"]):
        subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.invalid",
                        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", *command],
                       cwd=folder, check=True)

    def cli(path, *options):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--json",
                   "--root", str(folder), "--file", path, *map(str, options)]
        result = subprocess.run(command, stdout=subprocess.PIPE, timeout=90)
        require(result.returncode in (0, 2) and result.stdout, "CLI failed")
        return json.loads(result.stdout)

    session, ids = [], {}
    for label, (unit, _, new) in lessons.items():
        file = label + ".mjs"
        (folder / file).write_bytes(new.encode())
        saved = scratch / label
        reply = cli(file, "--learn-edits", "--unit", unit, *session, "--save-session", saved)
        require(len(reply["given_sites"]) == 2 and not reply["patch"], "changed instruction")
        ids[label], = reply["lesson_ids"]
        session = ["--load-session", saved]

    def preview(label, sites):
        flags = [x for site in sites for x in ("--target-site", site)]
        before = target.read_bytes().decode()
        answer = cli(TARGET, *session, "--recall-edits", ids[label], *flags)
        require(target.read_bytes().decode() == before, "agent wrote to input")
        actual = study.apply(dict(path=TARGET, working=before), answer)
        return answer, actual

    first, untouched = preview("guard", [])
    require(untouched == original and not first["patch"], "unexpected unaddressed change")
    candidates = [p for question in first["questions"] for p in question.get("candidates", [])]
    records = []
    for label, sites in STEPS.items():
        answer, revised = preview(label, sites)
        require(len(sites) == len(answer["changed_sites"]) and answer["changed_sites"] == answer["target_sites"],
                f"unresolved instruction {label}")
        target.write_bytes(revised.encode())
        again, _ = preview(label, ["921:52", "933:20"] if label == "guard" else sites)
        require(not again["patch"] and again["status"] == "no_change", f"duplicate application of {label}")
        records.append(dict(lesson=label, unit=lessons[label][0], method=answer["method"],
                            sites=answer["changed_sites"], before=answer["before"], after=answer["after"],
                            repeated=again["status"]))

    actual = target.read_bytes()
    expected = study.version(studio, REVISION, TARGET).encode()
    require(actual == expected, "different implementation")
    report = dict(parent=PARENT, revision=REVISION, file=TARGET, initial=study.sha(original.encode()),
                  instructions=digest(lessons), examples=2 * len(lessons), candidate_guards=len(candidates),
                  example_bytes=sum(len(text.encode()) for _, old, new in lessons.values() for text in (old, new)),
                  steps=records, target=study.sha(expected), actual=study.sha(actual))
    if check:
        report["checks"] = checks(studio, actual)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="execute tests from a trusted Studio archive")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        print(write(args.report, run(args.studio, Path(work), check=args.check)))
