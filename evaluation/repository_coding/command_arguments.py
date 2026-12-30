"""Review two actual edits, then grade the other ten scripts. Never run a script."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from domains.code_practice import units

from .guided_ozma import cli, original
from .repair.fixtures import write
from .report_versions import PARENT, REVISION
from .run import digest, git, require


def files(paths):
    return [arg for path in paths for arg in ("--file", path)]


def syntax(source):
    # Read from stdin, without a startup environment, even for the controls.
    subprocess.run(["/bin/bash", "--noprofile", "--norc", "-n"], input=source.encode(),
                   env={}, check=True, timeout=10)


def review(folder, demo, examples, sources, *reading):
    work, taught, asked, reviewed = (folder / name for name in ("work", "taught", "asked", "reviewed"))
    original(work, sources)
    lesson = cli(demo, *files(examples), "--learn-edits", *reading, "--save-session", taught)
    require(len(lesson["given"]) == 2 and not lesson["patch"], "unexpected teaching edit")
    number, = lesson["lesson_ids"]
    recall = ["--recall-edits", number, *(["--within"] if "--within" in reading else [])]
    q = cli(work, *files(sources), "--load-session", taught, *recall, "--save-session", asked)
    require(not q["patch"] and not q["changed"] and q["status"] == "needs_clarification", "expected a question")
    groups = q["scope_options"]["groups"]
    require([s["path"] for s in groups[0]["sites"]] == list(sources), "review did not cover ten whole files")
    approved = cli(work, *files(sources), "--load-session", asked, "--answer-edit", q["request_id"],
                   groups[0]["choice"], "--save-session", reviewed)
    require(approved["patch"] and len(approved["changed"]) == len(sources), "wrong number of changes")
    result = apply_review(work, sources, approved)
    again = cli(work, *files(sources), "--load-session", reviewed, *recall)
    require(again["status"] == "no_change" and not again["patch"] and not again["questions"],
            "repeated the same addition")
    evidence = dict(arguments=reading, method=q["method"], demonstrations=lesson["given"],
                    automatic=q["changed"], fixed=q["scope_options"]["fixed"],
                    choices=[len(g["sites"]) for g in groups],
                    approved=groups[0]["choice"], changed=approved["changed"], repeat=again["status"],
                    preview_sha256=digest(approved["patch"].encode()))
    return evidence, result, (taught, recall)


def controls(folder, taught, recall):
    base = 'runner -machine board -m "$SIZE" -smp 4'
    rows = {
        "comment": "# " + base, "quoted": f"echo '{base}'", "here": "cat <<'END'\n" + base + "\nEND",
        "already": base + " -cpu other", "left": base.replace("-machine", "-test"),
        "right": base.replace("-smp", "-status"), "second": base + " -m 8", "other_head": "echo " + base,
    }
    results = {}
    for label, row in rows.items():
        (folder / "control.sh").write_text(row + "\n")
        result = cli(folder, "--file", "control.sh", "--load-session", taught, *recall)
        require(not result["patch"] and not result["changed"], f"automatic change in control {label}")
        results[label] = dict(input=row, status=result["status"], group=bool(result.get("scope_options")))
    require([k for k, row in results.items() if row["group"]] == ["other_head"],
            "review the control questions")
    return results


def apply_review(work, sources, answer):
    require(all((work / p).read_bytes() == s.encode() for p, s in sources.items()), "preview wrote a file")
    subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], cwd=work, input=answer["patch"].encode(),
                   timeout=20, check=True)
    return {p: (work / p).read_bytes().decode() for p in sources}


def directory(repo, root, examples, read, named, taught, recall):
    """Repeat with every tracked script, including demonstrations and unchanged files."""
    paths = git(repo, "ls-tree", "-r", "--name-only", PARENT, "--", "scripts").decode().splitlines()
    sources = {p: read(p, REVISION if p in examples else PARENT) for p in paths if p.endswith(".sh")}
    work, asked, accepted = (root / name for name in ("tracked", "review", "accepted"))
    original(work, {**sources, **{p: read(p) for p in examples}})
    for p in examples:
        (work / p).write_bytes(sources[p].encode())
    scope = ("--tracked", "scripts/*.sh")
    q = cli(work, *scope, "--load-session", taught, *recall, "--save-session", asked)
    require(len(q["files"]) == len(sources) == 23 and not q["patch"], "unexpected directory selection")
    groups = q["scope_options"]["groups"]
    approve = (*scope, "--load-session", asked, "--answer-edit", q["request_id"], groups[0]["choice"])
    all_sites = cli(work, *approve)
    # The instructor inspected the first results before proposing these exclusions.
    omit = ["scripts/qemu-dev-initramfs-smoke.sh:41", "scripts/qemu-kernel-module-probe.sh:128"]
    limited = cli(work, *approve, "--omit-site", omit[0], "--omit-site", omit[1], "--save-session", accepted)
    # Review both demonstrations and every potential match in a single working tree.
    combined = root / "combined"
    same = cli(work, *scope, "--unit", "command/*", "--within", "--learn-edits", "--save-session", combined)
    require(same["scope_options"] == q["scope_options"] and not same["patch"], "fresh and recalled questions disagree")
    answer = cli(work, *scope, "--load-session", combined, "--answer-edit", same["request_id"], groups[0]["choice"],
                 "--omit-site", omit[0], "--omit-site", omit[1])
    require(answer["patch"] == limited["patch"], "fresh and recalled reviews disagree")
    reviewed = apply_review(work, sources, limited)
    require(reviewed == {**sources, **named}, "two omissions did not reproduce the named-file results")
    again = cli(work, *scope, "--load-session", accepted, *recall)
    remaining = [f"{s['path']}:{s['line']}" for s in again["scope_options"]["changes"]]
    require(not again["patch"] and remaining == omit, "an omission became permanent or an edit was repeated")
    # Apply the unfiltered approval in a fresh copy. Read the reference results only now.
    trial = root / "all"
    original(trial, sources)
    full = apply_review(trial, sources, all_sites)
    grades = Counter()
    for p, src in sources.items():
        if p in examples:
            require(full[p] == src, "repeated a demonstration")
            continue
        actual, expected = full[p], read(p, REVISION)
        if src == actual:
            grades["unchanged" if expected == src else "missed"] += 1
            continue
        syntax(actual)
        rows = [b for a, b in zip(src.splitlines(), actual.splitlines(), strict=True) if a != b]
        line, = rows
        matched = line.lstrip(" ") in {s.lstrip(" ") for s in expected.splitlines()}
        grades["exact" if actual == expected else "matching_line" if matched else "different_line"] += 1
    return dict(pattern=scope[1], files=len(sources), choices=[len(g["sites"]) for g in groups],
                automatic=q["changed"], all_sites=all_sites["changed"], excluding_examples=grades,
                combined_examples=same["given"], combined_preview_sha256=digest(answer["patch"].encode()),
                after_inspection=dict(omit=omit, selected=limited["changed"], later_questions=remaining,
                                      preview_sha256=digest(limited["patch"].encode())))


def grade(path, parent, proposed, expected):
    syntax(proposed)
    old, new, target = (s.splitlines(keepends=True) for s in (parent, proposed, expected))
    require(len(old) == len(new) == len(target), f"line count changed in {path}")
    line, = [i for i in range(len(new)) if new[i] != old[i] or new[i] != target[i]]
    require(new[line].lstrip(" ") == target[line].lstrip(" "), f"wrong arguments in {path}")
    indent = [len(s[line]) - len(s[line].lstrip(" ")) for s in (old, new, target)]
    require(indent[0] == indent[1], f"changed the instructor's original indentation in {path}")
    return dict(line=line + 1, exact=proposed == expected, leading_spaces=indent, bash_syntax=True,
                proposed=digest(proposed.encode()), historical=digest(expected.encode()))


def exercise(repo, root):
    require(git(repo, "rev-parse", REVISION + "^").decode().strip() == PARENT, "unexpected parent")
    changes = git(repo, "diff", "--numstat", PARENT, REVISION, "--", "scripts/*.sh").decode().splitlines()
    paths = sorted(row.split("\t")[2] for row in changes if row.startswith("1\t1\t"))
    require(len(changes) == 16 and len(paths) == 12, "unexpected file selection")

    def read(path, revision=PARENT):
        return git(repo, "show", f"{revision}:{path}").decode()

    demo = root / "demo"
    examples, sources = paths[:2], {path: read(path) for path in paths[2:]}
    original(demo, {p: read(p) for p in examples})
    for name in examples:
        (demo / name).write_bytes(read(name, REVISION).encode())
    auto = cli(demo, *files(examples), "--learn-edits", "--within")
    require(not auto["patch"] and not auto["lesson_ids"], "review the automatic choice of unit")
    readings = {"lines": (), "children": ("--unit", "command"), "inside": ("--unit", "command/*", "--within")}
    runs, outputs, saved = {}, {}, {}
    for label, options in readings.items():
        runs[label], outputs[label], saved[label] = review(root / label, demo, examples, sources, *options)
    require(outputs["lines"] == outputs["children"] == outputs["inside"], "readings disagreed")
    checks = controls(demo, *saved["inside"])
    tracked = directory(repo, root, examples, read, outputs["inside"], *saved["inside"])
    scores = {p: grade(p, src, outputs["inside"][p], read(p, REVISION)) for p, src in sources.items()}
    counts = Counter(row.fields[0][1] for src in sources.values() for row in units(src, "bash", "command")
                     if any(v == "-m" for _, v in row.fields))
    return dict(revision=REVISION, parent=PARENT, scripts=len(changes), examples=examples,
                automatically_selected_unit=auto["selection"], commands_with_same_argument=counts,
                readings=runs, controls=checks, files=scores, directory=tracked,
                exact=sum(v["exact"] for v in scores.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ozmaos", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", required=True, action="store_true", help="check syntax with bash -n")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        print(write(args.report, exercise(args.ozmaos, Path(temp))))


if __name__ == "__main__":
    main()
