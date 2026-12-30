"""Ask for a coordinated Ozagia edit after teaching on unrelated short examples."""
import argparse
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter

from . import binding_transfer as study, working_files
from .checked_freshness import PARENT, PROACTIVE, REVISION, ROUTES, TASKS, measure, pins, project
from .repair.fixtures import write
from .run import digest, git, require


WORDS = "require force for staleness"
STEPS = ["accept force", "ask staleness for force"]
SIGNATURES = [("A", "ping", "deep"), ("B", "is_ready", "verify")]
CALLS = [("store", "read", "warm"), ("cache", "refresh", "local")]
REHEARSALS = [("listings", "newer"), ("amount", "complete")]


def teach(agent, *, tokens, vary):
    outcomes = []
    for unit, examples in (("parameters", SIGNATURES), ("call", CALLS)):
        lesson = None
        for i, (name, method, flag) in enumerate(examples):
            if unit == "parameters":
                before = f"class {name}:\n    def {method}(self): pass\n"
                after = before.replace("(self)", f"(self, *, {flag}=False)")
                words = f"accept {flag}"
            else:
                owner = f"check{i}" if vary else "check"
                start = "answer =" if vary and not i else "return"
                before = f"def {owner}({name}):\n    {start} {name}.{method}()\n"
                after = before.replace("()", f"({flag}=True)")
                words = f"ask {method} for {flag}"
            kind = unit + "/*" if tokens else unit
            edit = agent.preview_working_edits(f"x{i}.py", after, parent=before, instruction=words,
                                               unit=kind if lesson is None else None, lesson_id=lesson)
            lesson, = edit["lesson_ids"]
            outcomes.append(edit["pattern"])
    return outcomes


def rehearse(agent, method, flag, routine):
    # The teacher supplies the desired result in full at this stage.
    source = f"class Other:\n    def {method}(self): return 1\n\ndef see(obj):\n    return obj.{method}()\n"
    target = source.replace("(self)", f"(self, *, {flag}=False)").replace("()", f"({flag}=True)")
    versions = []

    def check(name, text):
        versions.append(digest(text.encode()))
        ok = text == target
        return dict(sources=pins({name: text}), suite_sha256=digest(target.encode()),
                    passed=["requested"] if ok else [], failed=[] if ok else ["requested"])

    steps = [f"accept {flag}", f"ask {method} for {flag}"]
    edit = agent.preview_edit_sequence("lesson.py", source, steps, checker=check, together=True)
    require(edit["patch"] and versions[-1] == digest(target.encode()), "rehearsal failed")
    label = agent.teach_edit_sequence(edit["request_id"], f"require {flag} for {method}", routine_id=routine)
    return label["routine_id"], dict(learned=label["pattern"], measurements=len(versions), observed=study.digest(versions))


def prepare(folder):
    outcomes = {}
    for label, tokens, vary in (("whole", False, False), ("tokens", True, False), ("varied", True, True)):
        with closing(WorldAdapter(seeds=())) as agent:
            outcomes[label] = teach(agent, tokens=tokens, vary=vary)
            agent.save(folder / label)
            if vary:
                routine, rows = None, []
                for method, flag in REHEARSALS:
                    routine, row = rehearse(agent, method, flag, routine)
                    rows.append(row)
                agent.save(folder / "trained")
                outcomes["rehearsals"] = rows
    return outcomes


def observe(tasks, files, support, modes):
    # Each measurement runs one external suite per task. No test
    # result for the original version is reused on a changed file.
    reports = [(name, measure(name, files, support, modes.get(name, "both"))) for name in tasks]
    outcomes = {key: [task + "." + item for task, result in reports for item in result[key]]
                for key in ("passed", "failed")}
    return dict(sources=pins(files), suite_sha256=study.digest([(k, r["suite_sha256"]) for k, r in reports]), **outcomes)


def trial(session, request, tasks, inputs, support, modes):
    observations, last = [], {}

    def check(files):
        last.clear()
        last.update(files)
        result = observe(tasks, files, support, modes)
        observations.append(result)
        return result

    with closing(WorldAdapter.load(session)) as world:
        if request in ("explicit", "reverse"):
            steps = STEPS if request == "explicit" else STEPS[::-1]
            edit = world.preview_file_sequence(inputs, steps, check_files=check, together=True)
        else:
            edit = world.preview_working_files(inputs, instruction=WORDS, check_files=check)
    applied = working_files.apply(inputs, edit)
    result = last if edit["patch"] else inputs
    require(pins(result) == applied, "unconfirmed result")
    if edit["patch"]:
        require(not observations[-1]["failed"] and observations[-1] == observations[-2], "confirmation changed")
    joint = edit.get("joint", {})
    row = dict(status=edit["pattern"], changed=edit["changed"], measured=len(observations),
               suites=len(tasks) * len(observations), observations=study.digest(observations),
               combinations=len(joint.get("tested", [])), selected=len(joint.get("selected", [])),
               substeps=edit.get("routine", {}).get("instructions"))
    if joint.get("unchanged_outcomes"):
        row["unchanged_outcomes"] = joint["unchanged_outcomes"]
    if joint.get("reasons"):
        row["reasons"] = {r["check"]: [f"{s['path']}:{s['start']}" for s in r["sites"]] for r in joint["reasons"]}
    return row, result


def exercise(repo, folder):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected Ozagia parent")
    teaching = prepare(folder)
    outcomes = {}
    for scope, tasks in (("context", ("context",)), ("lookup", ("lookup",)), ("all", tuple(TASKS))):
        inputs = {p: study.version(repo, PARENT, p) for name in tasks for p in TASKS[name]}
        support = {p: study.version(repo, PARENT, p) for p in (PROACTIVE, ROUTES) if p not in inputs}
        rows, material = {}, {}

        def run(label, session="trained", request="phrase", **modes):
            row, current = trial(folder / session, request, tasks, inputs, support, modes)
            rows[label], material[label] = row, current
            print(scope, label, row["status"], row["measured"], row["changed"], flush=True)

        run("phrase")
        run("explicit", "varied", "explicit")
        run("reverse", "varied", "reverse")
        run("untaught", "varied")
        if scope == "all":
            run("whole", "whole", "explicit")
            run("tokens", "tokens", "explicit")
            for name in tasks:
                for mode in ("first", "second"):
                    run(f"{name}_{mode}", **{name: mode})

        # Compare the proposed file sets only after all previews for this scope.
        target = {p: study.version(repo, REVISION, p) for p in inputs}
        grades, identities = {}, {}
        for key, current in dict(parent=inputs, target=target, **material).items():
            stamp = study.digest(pins(current))
            identities[key] = stamp
            if stamp not in grades:
                def failed(mode):
                    return [task + "." + n for task in tasks for n in measure(task, current, support, mode)["failed"]]

                grades[stamp] = dict(required=failed("both"), extra=failed("extra"),
                                     project=project(repo, folder / (scope + key), current))
        for key, row in rows.items():
            row.update(exact=material[key] == target)
        outcomes[scope] = dict(paths=list(inputs), identities=identities, grades=grades, trials=rows)
    return dict(parent=PARENT, revision=REVISION, instruction=WORDS, steps=STEPS, teaching=teaching, tasks=outcomes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozagia", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", required=True, help="run trusted Ozagia history")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(write(args.report, exercise(args.ozagia, Path(temp))))


if __name__ == "__main__":
    main()
