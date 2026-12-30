"""Evaluate two supervised script changes. Read the historical code without executing it."""
import argparse
import ast
from contextlib import closing
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter

from .binding_transfer import apply
from .command_arguments import syntax
from .repair.fixtures import write
from .run import digest, git, require
from .vm_changes import PARENT, REVISION, replace_once, substitution


DEV = "scripts/qemu-dev-initramfs-smoke.sh"
GUEST = "scripts/qemu-ozmad-guest-manager-smoke.sh"
BODY = ("PY", "python")

STEPS = [
    ("default", "program/*", 'MODE=@\nCPUS="${OZMA_QEMU_CPUS:-2}"\n\nfinish_@\n',
     'CPUS="${OZMA_QEMU_CPUS:-2}"\n', 'CPU_MODEL="${OZMA_QEMU_CPU:-max}"\n', False),
    ("launch", "command/*", 'run_@ -machine @ -m "$@" -smp 8\n',
     '-m ', '-cpu "$CPU_MODEL" ', True),
    ("pass", "command/*", 'python3 - "$@" "$CPUS" <<\'PY\'\nprint(0)\nPY\n',
     '"$CPUS"', ' "$CPU_MODEL"', False),
    ("read", "module/*", 'import sys\n@ = 4\ncpus = sys.argv[8]\n\nfinish_@()\n',
     'cpus = sys.argv[8]\n', 'cpu_model = sys.argv[9]\n', False),
    ("list", "list/*", 'report = {"args": ["@", "-m", memory, "-smp", cpus]}\n',
     '"-m"', '"-cpu", cpu_model, ', True),
    ("report", "dictionary/*", 'report = {\n    "@": value,\n    "observation_timeout_seconds": seconds,\n}\n',
     '"observation_timeout_seconds": seconds,', '"cpu_model": cpu_model,\n    ', True),
]


GUEST_STEP = ("guest", "pair.value/*",
              "report = {\n    'qemu': {\n        'version': '@',\n        'acceleration': 'tcg',\n    },\n}\n",
              "'acceleration': 'tcg',", "\n        'cpu_model': 'max',", False)


def teach(world, steps=STEPS, *, redirect=False, quoted=True):
    result = []
    for step in steps:
        name, unit, template, *_ = step
        suffix = ".sh" if name in ("default", "launch", "pass") else ".py"
        if redirect and name == "launch":
            template = template.rstrip() + " >out\n"
        parents = {p + suffix: template.replace("@", p) for p in ("alpha", "beta")}
        old, new = substitution(step)
        if name == "launch" and not quoted:
            new = new.replace('"$CPU_MODEL"', '$CPU_MODEL')
        examples = {p: replace_once(s, old, new) for p, s in parents.items()}
        lesson = world.preview_working_files(examples, parents=parents, unit=unit, within=True)
        require(lesson["pattern"] == "supported" and not lesson["patch"] and len(lesson["given"]) == 2,
                f"unexpected lesson {step[0]}")
        key, = lesson["lesson_ids"]
        result.append(dict(lesson_id=key))
    return result


def body(text, marker="PY"):
    """Independent split for these two specific fixture formats."""
    _, code = text.split(f"<<'{marker}'\n")
    return code.split(f"\n{marker}\n")[0] + "\n"


def readings(text, marker="PY", *, quotes=True):
    # Strong, instructor-written structural checks. No interpolation, imports,
    # subprocess calls from the file or execution of the embedded program.
    syntax(text)
    prefix, _ = text.split(f"<<'{marker}'\n")
    lines = prefix.replace("\\\n", " ").splitlines()
    command, = [line for line in lines if line.startswith("timeout ")]
    launch, send = shlex.split(command), shlex.split(lines[-1])
    tree = ast.parse(body(text, marker))
    assigned = {ast.unparse(n.targets[0]): n.value for n in tree.body if isinstance(n, ast.Assign)}
    report = assigned["report"]
    fields = {k.value: v for k, v in zip(report.keys, report.values, strict=True)}
    args = [ast.unparse(v) for v in fields["qemu_arguments"].elts]

    def following(seq, token):
        return seq[seq.index(token) + 1] if seq.count(token) == 1 and seq[-1] != token else None

    tests = {
        "default": [s for s in lines if s.startswith("CPU_MODEL=")] == ['CPU_MODEL="${OZMA_QEMU_CPU:-max}"'],
        "launch": following(launch, "-cpu") == "$CPU_MODEL" and launch.count("$CPU_MODEL") == 1,
        "pass": send[:2] == ["python3", "-"] and send[10:] == ["$CPU_MODEL"],
        "read": "cpu_model" in assigned and ast.unparse(assigned["cpu_model"]) == "sys.argv[9]",
        "list": following(args, "'-cpu'") == "cpu_model",
        "report": "cpu_model" in fields and ast.unparse(fields["cpu_model"]) == "cpu_model",
    }
    if quotes:
        # The argument lists lose quote information. Inspect the original
        # tokens separately, including before either option was present.
        words = shlex.split(command, posix=False) + shlex.split(lines[-1], posix=False)
        tests["quoted"] = all(v == '"$CPU_MODEL"' for v in words if "$CPU_MODEL" in v)
    return tests


def measure(marker="PY", *, quotes=True):
    calls = []
    suite = digest(Path(__file__).read_bytes() + marker.encode() + bytes([quotes]))

    def check(name, source):
        results = readings(source, marker, quotes=quotes)
        calls.append(results)
        return dict(sources={name: digest(source.encode())}, suite_sha256=suite,
                    passed=sorted(k for k, v in results.items() if v),
                    failed=sorted(k for k, v in results.items() if not v))

    return check, calls


def transfer_guest(root, source):
    saved = root / "guest"
    with closing(WorldAdapter(seeds=())) as world:
        step, = teach(world, [GUEST_STEP])
        world.save(saved)
    records, outputs = {}, []
    for path, text, options in [("report.py", body(source), {}), (GUEST, source, dict(heredoc=BODY))]:
        with closing(WorldAdapter.load(saved)) as world:
            options.update(step, within=True)
            q = world.preview_working_edits(path, text, **options)
            require(not q["patch"] and len(q["windows"]) == 1, "expected one location to confirm")
            site, = q["windows"]
            address = f"{site['line']}:{site['column']}"
            reply = world.preview_working_edits(path, text, target_sites=[address], **options)
            actual = apply(dict(path=path, working=text), reply)
            again = world.preview_working_edits(path, actual, **options)
            require(actual != text and again["status"] == "no_change", "missing or repeated insertion")
            outputs.append(actual)
            records[path] = dict(window=site, after=digest(actual.encode()), repeated=again["changed"])
    fragment, script = outputs
    require(fragment == body(script), "inner and separate Python differ")
    syntax(script)
    ast.parse(fragment)
    return script, records


def inspected(root, source):
    # Record all six questions on the same unedited parent first. Then
    # approve the launch group and confirm the other five locations in order.
    current, offers = source, []
    with closing(WorldAdapter(seeds=())) as world:
        steps = teach(world)
        world.save(root / "initial")
    for i, step in enumerate(steps):
        with closing(WorldAdapter.load(root / "initial")) as world:
            opts = dict(**step, within=True, heredoc=BODY if i >= 3 else None)
            first = world.preview_working_edits(DEV, source, **opts)
            q = world.preview_working_edits(DEV, current, **opts)
            require(not first["patch"] and not q["patch"] and len(q["windows"]) == 1, "unexpected choices")
            site, = q["windows"]
            if i == 1:
                reply = world.answer_working_edit(DEV, current, q["request_id"], "group-1")
            else:
                reply = world.preview_working_edits(DEV, current, target_sites=[f"{site['line']}:{site['column']}"], **opts)
            require(reply["patch"], "location did not suffice")
            current = apply(dict(path=DEV, working=current), reply)
            offers.append(dict(step=STEPS[i][0], original=[s["first"] for s in first["windows"]],
                               chosen=site["first"], answer="group" if i == 1 else "site"))
    return current, offers, steps


PHRASE = "record the chosen cpu model"
SMALL = """#!/bin/bash
MODE=@
CPUS="${OZMA_QEMU_CPUS:-2}"

timeout 9 "$ENGINE" -machine @ -m "$MEMORY" -smp "$CPUS" >log
python3 - "$HOME" "$FILE" "$ENGINE" "$LIMIT" "$STATUS" "$SELF" "$MEMORY" "$CPUS" <<'TAG'
import sys
memory = sys.argv[7]
cpus = sys.argv[8]

seconds = 12
report = {
    "name": "@",
    "qemu_arguments": ["@", "-m", memory, "-smp", cpus],
    "observation_timeout_seconds": seconds,
}
TAG
"""


def measured(world, path, src, steps=None, *, marker="PY", quotes=True, declare=True):
    check, calls = measure(marker, quotes=quotes)
    opts = dict(checker=check, heredoc=(marker, "python") if declare else None)
    if steps is None:
        answer = world.preview_taught_edits(path, src, PHRASE, **opts)
    else:
        answer = world.preview_edit_sequence(path, src, steps, **opts)
    result = apply(dict(path=path, working=src), answer)
    return result, answer, dict(status=answer["pattern"], measurements=len(calls), after=answer["after"],
                                passed=[sum(row.values()) for row in calls],
                                views=[s.get("view") for s in answer["steps"]])


def routine(root, src):
    info, routine_id = {}, None
    with closing(WorldAdapter(seeds=())) as world:
        steps = teach(world, redirect=True)
        world.save(root / "ready")
    with closing(WorldAdapter.load(root / "ready")) as world:
        for label, marker in (("orbit", "INFO"), ("star", "RECORD")):
            small = SMALL.replace("TAG", marker).replace("@", label)
            result, r, info[label] = measured(world, label + ".sh", small, steps, marker=marker)
            require(result != small and all(readings(result, marker).values()), "did not complete practice")
            named = world.teach_edit_sequence(r["request_id"], PHRASE, routine_id=routine_id)
            info[label]["naming"] = named["pattern"]
            routine_id = named["routine_id"]
        world.save(root / "trained")
    with closing(WorldAdapter.load(root / "trained")) as world:
        held, _, info["no_body"] = measured(world, DEV, src, declare=False)
        require(held == src and not info["no_body"]["measurements"], "incomplete set of views allowed work")
        actual, _, info["recalled"] = measured(world, DEV, src)
        unchanged, _, info["repeated"] = measured(world, DEV, actual)
        require(unchanged == actual, "the sequence repeated a change")
    return actual, info, steps


def exercise(repo, root):
    def read(path, rev=PARENT):
        return git(repo, "show", f"{rev}:{path}").decode()

    guest, views = transfer_guest(root, read(GUEST))
    source = read(DEV)
    manual, questions, original = inspected(root, source)
    trials = {}
    with closing(WorldAdapter.load(root / "initial")) as world:
        held, _, trials["no_redirect"] = measured(world, DEV, source, original)
        require(held == source and trials["no_redirect"]["status"] == "no_alternative", "context changed")
    recalled, practice, steps = routine(root, source)
    with closing(WorldAdapter.load(root / "ready")) as world:
        directed, _, trials["six_steps"] = measured(world, DEV, source, steps)
    with closing(WorldAdapter(seeds=())) as world:
        wrong = teach(world, redirect=True, quoted=False)
        world.save(root / "unquoted")
    with closing(WorldAdapter.load(root / "unquoted")) as world:
        loose, _, trials["weak"] = measured(world, DEV, source, wrong, quotes=False)
    with closing(WorldAdapter.load(root / "unquoted")) as world:
        refused, _, trials["strict"] = measured(world, DEV, source, wrong)

    # Grade files only after saving the outcomes. Check syntax on each
    # separate omission and require it to lose the corresponding observation.
    target = read(DEV, REVISION)
    require(guest == read(GUEST, REVISION), "guest script differs")
    require(directed == recalled == manual == target, "script differs")
    require(loose == replace_once(target, '-cpu "$CPU_MODEL"', '-cpu $CPU_MODEL'), "weak check changed")
    require(not readings(loose)["quoted"] and refused == source, "quoted argument check failed")
    omitted = {}
    for step in STEPS:
        old, new = substitution(step)
        results = readings(replace_once(target, new, old))
        omitted[step[0]] = [k for k, v in results.items() if not v]
        require(omitted[step[0]] == [step[0]], "unobserved omission")
    return dict(revision=REVISION, parent=PARENT, guest=views, path=DEV, offers=questions, checks=trials,
                missing=omitted, instruction=PHRASE, practice=practice, expected=digest(target.encode()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozmaos", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="check the two historical scripts")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(write(args.report, exercise(args.ozmaos, Path(temp))))


if __name__ == "__main__":
    main()
