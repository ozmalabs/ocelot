"""Try an ordered series from the Studio parent with one fixed suite. Trusted Node code only."""
import argparse
from contextlib import closing
from pathlib import Path
import re
import tempfile

from substrate.world_adapter import WorldAdapter
from .guided_studio import PARENT, REVISION, TARGET, checks, digest, require, study, write
from .studio_placements import GUARD, measure
from .studio_sequence import DOWN, SCENE, SUITES, controls, examples


def teaching():
    earlier = examples()
    unit, old, new = earlier["arg"]
    registered = new.replace("canvas.onpointercancel=", "canvas.onpointercancel=canvas.onlostpointercapture=")
    earlier["register"] = unit, old, registered
    return earlier


# These are teacher instructions. The observer always runs the same tests.
PLAN = ["remember", "move", "register", "down", "guard"]
CONTROLS = {
    "split": ["remember", "move", "arg", "loss", "down", "guard"],
    "wrong_order": ["move", "remember", "register", "down", "guard"],
    "incomplete": PLAN[:-1],
}


def strip(code):
    # Refuse to run changes outside the reviewed exercise. The guard
    # on movement replaces a condition. The other guards are additions.
    code = code.replace(GUARD + "  editedView();", "  if(!drag)return;\n  editedView();")
    code = code.replace("canvas.onpointercancel=canvas.onlostpointercapture=e=>", "canvas.onpointercancel=e=>")
    code = code.replace("canvas.onpointercancel=e=>", "canvas.onpointercancel=()=>")
    code = code.replace("id:e.pointerId,x:e.clientX", "x:e.clientX").replace(DOWN, "").replace(GUARD, "")
    return re.sub(r"if\((\w+)\?\.id!==e\.pointerId\)return;", r"if(!\1)return;", code)


def attempt(session, ids, order, parent, *, reorder=False):
    observed = []

    def observe(path, source):
        require(path == TARGET and strip(source) == strip(parent), "unreviewed version")
        result = measure(path, source, SCENE, *SUITES["guard"])
        observed.append(result)
        return result

    with closing(WorldAdapter.load(session)) as agent:
        steps = [dict(lesson_id=ids[name]) for name in order]
        preview = agent.preview_edit_sequence(TARGET, parent, steps, checker=observe, reorder=reorder)
    actual = study.apply(dict(path=TARGET, working=parent), preview)
    progress = []
    for step in preview["steps"]:
        name = order[step["index"]]
        report = step["checks"]
        progress.append(dict(lesson=name, before=step["before"], after=step["after"],
                             failed=report["failed"], status=report["status"],
                             count=report["count"], tested=len(report["tested"]), sites=report["matches"]))
    require(len({r["suite_sha256"] for r in observed}) == 1, "inconsistent tests")
    trials = sum(s["tested"] + 1 for s in progress)
    require(len(observed) == trials + bool(preview["patch"]), "inconsistent run count")
    print(order, preview["pattern"], len(observed), flush=True)
    report = dict(order=order, status=preview["pattern"], steps=progress, runs=len(observed),
                  comparison=preview["comparison"], observation_digest=digest(observed),
                  patch_sha256=study.sha(preview["patch"].encode()), final=preview["after"])
    if preview["order_evidence"]:
        report["order_evidence"] = preview["order_evidence"]
    return actual, report


def teach(lessons, session):
    ids = {}
    with closing(WorldAdapter(seeds=())) as agent:
        for name, (unit, old, new) in lessons.items():
            taught = agent.preview_working_edits(name + ".mjs", new, parent=old, unit=unit)
            ids[name], = taught["lesson_ids"]
        agent.save(session)
    return ids


def experiment(studio, session):
    parent = study.version(studio, PARENT, TARGET)
    lessons = teaching()
    ids = teach(lessons, session)
    actual, result = attempt(session, ids, PLAN, parent)
    other = {}
    for name, order in CONTROLS.items():
        observed, other[name] = attempt(session, ids, order, parent)
        require(parent == observed, "partial change escaped")
    require(result["status"] == "preview", "no complete proposal")
    original = measure(TARGET, parent, SCENE, *SUITES["guard"])
    selected = measure(TARGET, actual, SCENE, *SUITES["guard"])
    target = study.version(studio, REVISION, TARGET)
    require(not selected["failed"] and original["failed"], "no change to the failure")
    removed = controls(actual)
    require(all(removed.values()), "unchecked changes")
    return actual, dict(file=TARGET, parent=PARENT, revision=REVISION, original=original, selected=selected,
                        exact=actual == target, taught=digest(lessons), main=result, alternatives=other, removed=removed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--browser", action="store_true", help="also run the trusted Studio checks")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        actual, report = experiment(args.studio, Path(folder) / "taught")
    if args.browser:
        report["independent"] = checks(args.studio, actual.encode())
    print(write(args.report, report))


if __name__ == "__main__":
    main()
