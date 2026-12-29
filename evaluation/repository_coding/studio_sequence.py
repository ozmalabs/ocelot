"""Replay an inspected Studio change with no supplied target sites. Trusted Node code only."""
import argparse
from contextlib import closing
import difflib
from pathlib import Path
import re
import tempfile

from substrate.world_adapter import WorldAdapter
from .guided_studio import PARENT, REVISION, TARGET, checks, demonstrations, digest, require, study, write
from .studio_placements import GUARD, PRESS, PRINT, RELEASE, SECOND, SETUP, measure


SCENE = SETUP + """
const preset = {experience:{layout:"flat"}};
let edits = 0;
function editedView() { edits += 1; }
function draw() {}
"""
MOVE = """
check("remembered", () => {
  canvas.onpointerdown(event(7));
  return drag.id === 7;
});
for (const kind of ["idle", "same", "other"]) {
  check("move "+kind, () => {
    edits = 0;
    camera.x = camera.y = 0;
    if (kind !== "idle") canvas.onpointerdown(event(7));
    canvas.onpointermove(event(kind === "other" ? 9 : 7, 27));
    return kind === "same" ? edits === 1 && camera.x === 10 : edits === 0 && camera.x === 0;
  });
}
"""
SUITES = {
    "move": (PRESS + MOVE + PRINT, 5),
    "down": (PRESS + MOVE + SECOND + PRINT, 6),
    "guard": (PRESS + MOVE + SECOND + RELEASE + PRINT, 15),
}
ORDER = ("remember", "move", "arg", "loss", "down", "guard")
DOWN = "  if(drag)return;\n"


def examples():
    lessons = dict(demonstrations())
    before = "canvas.onpointercancel=()=>{\n  start();\n};\ncanvas.onpointercancel=()=>{\n  return 2;\n};\n"
    lessons["arg"] = ("assignment_expression/*", before, before.replace("=()=>", "=e=>"))
    return {key: lessons[key] for key in ORDER}


def observer(step, original):
    def strip(source):
        if step == "move":
            return re.sub(r"if\((\w+)\?\.id!==e\.pointerId\)return;", r"if(!\1)return;", source)
        return source.replace(DOWN if step == "down" else GUARD, "")

    def check(path, source):
        require(path == TARGET and strip(source) == strip(original), "unexpected alteration")
        return measure(path, source, SCENE, *SUITES[step])

    return check


def replay(studio, session):
    original = study.version(studio, PARENT, TARGET)
    lessons, ids = examples(), {}
    with closing(WorldAdapter(seeds=())) as agent:
        for name, (unit, old, new) in lessons.items():
            taught = agent.preview_working_edits(name + ".mjs", new, parent=old, unit=unit)
            ids[name], = taught["lesson_ids"]
        agent.save(session)

    source = original
    steps = {}
    with closing(WorldAdapter.load(session)) as agent:
        for name in ORDER:
            checker = observer(name, source) if name in SUITES else None
            result = agent.preview_working_edits(TARGET, source, lesson_id=ids[name], checker=checker)
            print(name, result["status"], result["changed"], result.get("checks", {}).get("status"), flush=True)
            require(result["patch"], f"no preview for {name}")
            source = study.apply(dict(path=TARGET, working=source), result)
            steps[name] = {k: result[k] for k in (
                "changed_sites", "checks", "comparison", "before", "after") if k in result}
            steps[name]["questions"] = len(result["questions"])
    return original, source, steps


def controls(source):
    switches = {
        "remember": ("drag={id:e.pointerId,x:e.clientX", "drag={x:e.clientX"),
        "move": ("  if(drag?.id!==e.pointerId)return;\n  editedView();", "  if(!drag)return;\n  editedView();"),
        "arg": ("canvas.onlostpointercapture=e=>", "canvas.onlostpointercapture=()=>"),
        "loss": ("canvas.onlostpointercapture=", ""),
        "down": (DOWN, ""),
        "cancel": ("canvas.onlostpointercapture=e=>{\n" + GUARD, "canvas.onlostpointercapture=e=>{\n"),
        "up": ("canvas.onpointerup=e=>{\n" + GUARD, "canvas.onpointerup=e=>{\n"),
    }
    failed = {}
    for name, (addition, old) in switches.items():
        require(source.count(addition) == 1, f"cannot remove {name}")
        changed = source.replace(addition, old)
        failed[name] = measure(TARGET, changed, SCENE, *SUITES["guard"])["failed"]
    return failed


def grade(studio, parent, source, steps):
    target = study.version(studio, REVISION, TARGET)
    full = SUITES["guard"]
    result = measure(TARGET, source, SCENE, *full)
    delta = list(difflib.unified_diff(target.splitlines(), source.splitlines(), n=0, lineterm=""))
    return dict(file=TARGET, parent=PARENT, revision=REVISION, lessons=digest(examples()), order=list(ORDER),
                original=measure(TARGET, parent, SCENE, *full), selected=result, steps=steps,
                recorded=measure(TARGET, target, SCENE, *full), exact=source == target, difference=delta,
                removed=controls(source), runs=sum(1 + len(steps[k]["checks"]["tested"]) for k in SUITES))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--browser", action="store_true", help="run trusted Studio checks on the generated file")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        parent, source, steps = replay(args.studio, Path(tmp) / "taught")
    data = grade(args.studio, parent, source, steps)
    if args.browser:
        data["independent"] = checks(args.studio, source.encode())
    print(write(args.report, data))


if __name__ == "__main__":
    main()
