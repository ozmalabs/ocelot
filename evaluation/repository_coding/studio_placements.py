"""Trusted Studio exercise. Let the graph place two guards using observations of drag state."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import subprocess
import tempfile

from substrate.world_adapter import WorldAdapter
from .guided_studio import PARENT, REVISION, STEPS, TARGET, checks, demonstrations, digest, require, study, write


SETUP = """
"use strict";
const world = {hidden:true}, camera = {}, orientation = {}, captured = [];
const canvas = {
  setPointerCapture(id) { captured.push(id); },
  getBoundingClientRect() { return {left:0, top:0}; }
};
function interrupt() {}
let drag;
"""
PRESS = """
const results = {};
function event(id, x=17) { return {pointerId:id, clientX:x, clientY:12}; }
function check(name, trial) {
  captured.length = 0;
  drag = undefined;
  try { results[name] = trial() === true; } catch { results[name] = false; }
}
check("owner", () => {
  canvas.onpointerdown(event(7));
  return captured.length === 1 && captured[0] === 7 && !!drag;
});
"""
SECOND = """check("second down", () => {
  canvas.onpointerdown(event(7));
  const initial = drag;
  canvas.onpointerdown(event(9));
  return drag === initial && captured.length === 1;
});
"""
RELEASE = """for (const name of ["onpointercancel", "onpointerup", "onlostpointercapture"]) {
  check(name+" other", () => {
    canvas.onpointerdown(event(7));
    const initial = drag;
    canvas[name](event(9, 50));
    return !!initial && initial === drag;
  });
  check(name+" owner", () => {
    canvas.onpointerdown(event(7));
    if (!drag) return false;
    canvas[name](event(7, 50));
    return !drag;
  });
  check(name+" idle", () => {
    canvas[name](event(9, 50));
    return !drag;
  });
}
"""
PRINT = """console.log(JSON.stringify(results));
"""
EVENTS = PRESS + SECOND + RELEASE + PRINT
START, STOP = "canvas.onpointerdown=", "new ResizeObserver(()=>draw()).observe(canvas)"
GUARD = "  if(drag?.id!==e.pointerId)return;\n"


def observe(original, path, source):
    # Execute only the pinned excerpt with the reviewed guard insertion.
    require(path == TARGET and source.replace(GUARD, "") == original.replace(GUARD, ""), "unexpected code")
    return measure(path, source, SETUP, EVENTS, 11)


def measure(path, source, setup, events, size):
    require(source.count(START) == source.count(STOP) == 1, "ambiguous handler boundaries")
    excerpt = source[source.index(START):source.index(STOP)]
    result = subprocess.run(["node", "-"], input=(setup + excerpt + events).encode(),
                            capture_output=True, check=True, timeout=10)
    tests = json.loads(result.stdout)
    require(len(tests) == size, "incomplete checks")
    return dict(sources={path: study.sha(source.encode())}, suite_sha256=digest([START, STOP, setup, events]),
                passed=[k for k, ok in tests.items() if ok], failed=[k for k, ok in tests.items() if not ok])


def replay(studio, session):
    original = study.version(studio, PARENT, TARGET)
    lessons = dict(demonstrations())
    before, ids = original, {}
    with closing(WorldAdapter(seeds=())) as agent:
        for name, (unit, old, new) in lessons.items():
            taught = agent.preview_working_edits(name + ".mjs", new, parent=old, unit=unit)
            ids[name], = taught["lesson_ids"]
        inputs = {}
        for name, sites in STEPS.items():
            if name == "guard":
                continue
            edit = agent.preview_working_edits(TARGET, before, lesson_id=ids[name], target_sites=sites)
            require(len(edit["changed_sites"]) == len(sites), "missing prerequisite")
            before = study.apply(dict(path=TARGET, working=before), edit)
            inputs[name] = sites
        agent.save(session)

    args = dict(path=TARGET, working=before, lesson_id=ids["guard"])
    with closing(WorldAdapter.load(session)) as agent:
        initial = agent.preview_working_edits(**args)
        require(not initial["patch"], "already resolved")
    measured = []

    def checker(path, text):
        result = observe(before, path, text)
        measured.append(result)
        return result

    with closing(WorldAdapter.load(session)) as agent:
        chosen = agent.preview_working_edits(**args, checker=checker)
    effect = chosen["checks"]
    print(effect["status"], effect["count"], len(measured), chosen["changed"], flush=True)
    require(len(measured) == 1 + len(effect["tested"]), "missing test run")
    actual = study.apply(args, chosen)
    require(actual == study.version(studio, REVISION, TARGET), "different implementation")
    require(not observe(before, TARGET, actual)["failed"], "selected version still fails")

    # Control after selection. Use all the sites the graph actually
    # offered for a single change. A broad edit can break pointer down.
    sites = [t["sites"][0] for t in effect["tested"] if len(t["sites"]) == 1]
    with closing(WorldAdapter.load(session)) as agent:
        broad = agent.preview_working_edits(**args, target_sites=[f"{s['line']}:{s['column']}" for s in sites])
        all_changed = study.apply(args, broad)
        require(len(broad["changed_sites"]) == len(sites), "incomplete broad control")
    report = dict(revision=REVISION, parent=PARENT, file=TARGET, lessons=digest(lessons), supplied=inputs,
                  initial=initial["questions"], working=initial["before"], observations=effect,
                  calls=len(measured), chosen=chosen["changed_sites"], actual=chosen["after"],
                  comparison=chosen["comparison"],
                  broad=observe(before, TARGET, all_changed))
    return report, actual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--browser", action="store_true", help="also run trusted Studio tests on the result")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        data, actual = replay(args.studio, Path(tmp) / "prepared")
    if args.browser:
        data["independent"] = checks(args.studio, actual.encode())
    print(write(args.report, data))


if __name__ == "__main__":
    main()
