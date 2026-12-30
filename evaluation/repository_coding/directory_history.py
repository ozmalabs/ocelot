"""Two worked files and the rest of their directory. No model or project execution."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from domains.repository_checks import sha
from .mixed_history import OPTIONS, TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest, git, version
from .working_files import apply

PRIOR = "cc13b469f24a8c735202defc52396c39975fe842"
SOURCE = re.compile(r"[0-9a-zA-Z_.+/\-]+\.(py|rs|[cm]?js|sh|bash)")


def read(path):
    return json.loads(path.read_bytes())


def ordinary(path):
    return (len(path) <= 512 and SOURCE.fullmatch(path)
            and all(s.lower() not in {"", ".", "..", ".git", ".ozagia"} for s in path.split("/"))
            and not history.outside(path))


def directory(repo, ref, parent, suffix):
    path = [str(parent) + "/"] if parent != Path(".") else []
    names = set()
    for row in git(repo, "ls-tree", "-lz", ref, "--", *path).split("\0"):
        if row:
            head, name = row.split("\t", 1)
            mode, kind, _, size = head.split()
            if (mode in {"100644", "100755"} and kind == "blob" and int(size) <= 262144
                    and ordinary(name) and Path(name).suffix == suffix and Path(name).parent == parent):
                names.add(name)
    return names


def changes(repo, tip):
    """Recent eligible single-parent commits, newest first."""
    args = ["git", "--no-replace-objects", "-C", repo, "log", "--first-parent", "--max-count=1500",
            *OPTIONS, "--numstat", "--format=%x00%H%x00%P%x00%s%x00", tip]
    fields = subprocess.check_output(args, timeout=600).decode().split("\0")[1:]
    require(len(fields) % 4 == 0, "invalid history")
    for i in range(0, len(fields), 4):
        key, base, title, stat = fields[i:i + 4]
        if len(base.split()) != 1 or history.outside(title):
            continue
        rows = [line.split("\t", 2) for line in stat.splitlines() if line]
        if any(history.outside(path) for _, _, path in rows):
            continue
        yield key, base, rows


def groups(repo, tip):
    for key, base, rows in changes(repo, tip):
        small = defaultdict(list)
        for added, removed, path in rows:
            if added.isdigit() and removed.isdigit() and 1 <= max(int(added), int(removed)) <= 6 and ordinary(path):
                small[Path(path).parent, Path(path).suffix].append(path)
        for (parent, suffix), paths in sorted(small.items()):
            if len(paths) < 3:
                continue
            before = directory(repo, base, parent, suffix)
            live = sorted(set(paths) & before & directory(repo, key, parent, suffix))
            if len(live) >= 3:
                changed = before & {name for _, _, name in rows}
                yield dict(id=key, base=base, demos=live[:2], goals=live[2:],
                           inputs=sorted(before - set(live[:2])), other=sorted(changed - set(live)))


def example(repo, item):
    base, key = item["base"], item["id"]
    diff = git(repo, "diff", *OPTIONS, "--no-color", "-U0", base, key, "--", *item["demos"])
    if any(history.outside(s) for s in diff.splitlines() if s.startswith(("+", "-"))):
        return {"exclude": "example_lines"}
    try:
        return dict(before={p: version(repo, base, p) for p in item["demos"]},
                    after={p: version(repo, key, p) for p in item["demos"]},
                    inputs={p: version(repo, base, p) for p in item["inputs"]})
    except UnicodeDecodeError:
        return {"exclude": "encoding"}


def prepare(siblings, folder):
    folder.mkdir(mode=0o700)
    seen = history.prior(PRIOR)
    tasks, keys = {}, {}
    for project, tip in sorted(TIPS.items()):
        repo = siblings / project
        roster = list(groups(repo, tip))
        commits = list(dict.fromkeys(r["id"] for r in roster))
        later = set(commits[:(len(commits) + 2) // 3])
        for r in roster:
            name = digest([project, r["id"], r["demos"]])
            part = "later" if r["id"] in later else "earlier"
            tasks[name] = write(folder / name, example(repo, r))
            keys[name] = dict(**r, project=project, part=part, prior=r["id"] in seen)
        print(project, len(roster), len(commits), len(later), flush=True)
    print(write(folder / "keys.json", keys))
    print(write(folder / "inputs.json", tasks))


def pages(sources):
    page, size = {}, 0
    for name, text in sorted(sources.items()):
        n = len(text.encode())
        if page and (len(page) == 8 or size + n > 128 * 1024):
            yield page
            page, size = {}, 0
        page[name] = text
        size += n
    if page:
        yield page


def trim(before, after):
    start = 0
    while start < min(len(before), len(after)) and before[start] == after[start]:
        start += 1
    n, m = len(before), len(after)
    while min(n, m) > start and before[n - 1] == after[m - 1]:
        n -= 1
        m -= 1
    return before[start:n], after[start:m]


def literal(item):
    pairs = [(old, item["after"][p]) for p, old in item["before"].items()]
    old, new = trim(*pairs[0])
    works = old and all(trim(a, b) == (old, new) and a.replace(old, new) == b for a, b in pairs)
    if not works:
        return {"status": "no_common_replacement"}
    return dict(status="replace", after={p: sha(s.replace(old, new).encode()) for p, s in item["inputs"].items()})


def record(sources, reply):
    groups = reply.get("scope_options", {}).get("groups", [])
    return dict(status=reply["status"], pattern=reply["pattern"], unit=reply.get("unit"),
                windows=len(reply.get("windows", [])), questions=len(reply["questions"]), groups=len(groups),
                patch=reply["patch"], after=apply(sources, reply))


def request(state, method, sources, before=None, lessons=None, carry=False, trial=False):
    from substrate.world_adapter import WorldAdapter

    teaching = before is not None
    with closing(WorldAdapter(seeds=()) if teaching else WorldAdapter.load(state)) as world:
        options = dict(within=method == "within")
        if teaching:
            options["parents"] = before
            if method == "auto":
                options["unit"] = "auto"
        else:
            options["lesson_ids"] = lessons
        try:
            first = world.preview_working_files(sources, **options)
        except ValueError as exc:
            return dict(status="refused", reason=str(exc))
        result = record(sources, first)
        if teaching:
            result["lessons"] = first["lesson_ids"]
            if result["lessons"]:
                world.save(state)
        elif carry:
            if first["questions"] and "carry" in first["questions"][0].get("options", {}):
                try:
                    approved = world.answer_working_files(sources, first["request_id"], "carry")
                except ValueError:
                    result["carried"] = dict(status="refused")
                else:
                    result["carried"] = record(sources, approved)
                    world.save(state.with_name("answered"))
        elif trial:
            questions = first["questions"]
            if len(questions) == 1 and questions[0].get("trial") and "use" in questions[0].get("options", {}):
                try:
                    second = world.answer_working_files(sources, first["request_id"], "use")
                except ValueError:
                    result["accepted"] = dict(status="refused")
                else:
                    result["accepted"] = record(sources, second)
        elif result["groups"]:
            choice = first["scope_options"]["groups"][0]["choice"]
            try:
                second = world.answer_working_files(sources, first["request_id"], choice)
            except ValueError as exc:
                result["approved"] = dict(status="refused", reason=str(exc))
            else:
                result["approved"] = record(sources, second)
        return result


def isolated(state, method, sources, **kwargs):
    # Fresh process per request. Give the child only its examples or page.
    code = (f"from {__spec__.name} import request;import sys,json,pathlib;"
            "print(json.dumps(request(pathlib.Path(sys.argv[1]), **json.load(sys.stdin))))")
    message = json.dumps(dict(method=method, sources=sources, **kwargs))
    try:
        reply = subprocess.run([sys.executable, "-c", code, state], input=message.encode(),
                               stdout=subprocess.PIPE, timeout=60, check=True)
    except subprocess.TimeoutExpired:
        return dict(status="timeout")
    return json.loads(reply.stdout)


def exercise(item, method):
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "lesson"
        example_record = isolated(state, method, item["after"], before=item["before"])
        replies = []
        if lessons := example_record.get("lessons"):
            for page in pages(item["inputs"]):
                replies.append(isolated(state, method, page, lessons=lessons))
        return dict(teaching=example_record, pages=replies)


METHODS = ("lines", "auto", "within")


def carry_once(item, initial):
    """One fixed teacher response per group, with no access to grading keys."""
    index = next((i for i, r in enumerate(initial["pages"]) if r.get("questions")), None)
    if index is None:
        return dict(outcome="no_question")
    inputs = list(pages(item["inputs"]))
    require(len(inputs) == len(initial["pages"]), "changed pages")
    with tempfile.TemporaryDirectory() as temp:
        state = Path(temp) / "lesson"
        taught = isolated(state, "auto", item["after"], before=item["before"])
        require(taught == initial["teaching"], "changed teaching response")
        options = dict(lessons=taught["lessons"])
        result = isolated(state, "auto", inputs[index], **options, carry=True)
        answer = result.pop("carried", None)
        original = {k: v for k, v in initial["pages"][index].items() if k != "approved"}
        require(result == original, "changed unanswered page")
        if answer is None:
            return dict(outcome="no_offer")
        if answer["status"] == "refused":
            return dict(outcome="refused")
        saved = state.with_name("answered")
        replies = [answer if j == index else isolated(saved, "auto", page, **options)
                   for j, page in enumerate(inputs)]
        return dict(outcome="answered", index=index, pages=replies)


def score_answer(before, wanted, other, baseline, response, detail):
    """Separate the answered page from all pages read after the restart."""
    original, _ = predictions("auto", baseline, False)
    outcome = response["outcome"]
    replies = response if outcome == "answered" else baseline
    result, _ = predictions("auto", replies, False)
    total = score(before, result, wanted, other)
    total[outcome] += 1
    if outcome == "answered":
        question = set(replies["pages"][response["index"]]["after"])
        for group, paths in (("answered_page", question), ("fresh_pages", before.keys() - question)):
            bucket = detail[group]
            bucket.update(inputs=len(paths), goals=len(paths & wanted.keys()))
            def restrict(items, names=paths):
                return {p: items[p] for p in names & items.keys()}

            for label, predictions_by_path in (("before", original), ("after", result)):
                measured = score(restrict(before), restrict(predictions_by_path), restrict(wanted), paths & other)
                for key in ("exact", "wrong", "other", "unchanged"):
                    if measured[key]:
                        bucket[f"{label}_{key}"] += measured[key]
    return total


def submit(folder, output, *, answer=None):
    output.mkdir(mode=0o700)
    tasks = read(folder / "inputs.json")
    reports = {}
    extra = {}
    if answer is not None:
        original = read(answer / "seal.json")
        require(digest(tasks) == original["inputs"] and original["reports"].keys() == tasks.keys()
                and "initial" not in original, "wrong initial run")
        extra["initial"] = digest(original)
    for i, (name, expected) in enumerate(tasks.items()):
        raw = (folder / name).read_bytes()
        require(sha(raw) == expected, "changed input")
        item = json.loads(raw)
        row = {}
        if answer is not None:
            raw = (answer / name).read_bytes()
            require(sha(raw) == original["reports"][name], "changed initial prediction")
            row = json.loads(raw)
            if "exclude" not in item:
                row["carry"] = carry_once(item, row["auto"])
        elif "exclude" not in item:
            row["text"] = literal(item)
            for method in METHODS:
                row[method] = exercise(item, method)
        reports[name] = write(output / name, row)
        print(f"{i+1}/{len(tasks)}", flush=True)
    print(write(output / "seal.json", dict(inputs=digest(tasks), reports=reports, **extra)))


def score(before, result, wanted, other):
    """A touched goal may still be the wrong change. Charge every extra file."""
    require(result.keys() <= before.keys() and wanted.keys() <= before.keys()
            and not wanted.keys() & other and other <= before.keys(), "invalid path inventory")
    touched = {p for p, value in result.items() if before[p] != value}
    exact = sum(result.get(p) == value for p, value in wanted.items())
    hits = len(touched & wanted.keys())
    return Counter(located=hits, exact=exact, wrong=hits - exact, missed=len(wanted) - hits,
                   other=len(touched & other), unchanged=len(touched - wanted.keys() - other),
                   complete=int(exact == len(wanted) == len(touched)))


def predictions(method, replies, approve):
    if method == "text":
        return replies.get("after", {}), Counter()
    answers, counts = {}, Counter()
    for reply in replies["pages"]:
        counts["requests"] += 1
        counts["questions"] += reply.get("questions", 0)
        counts["groups_offered"] += reply.get("groups", 0)
        counts["windows"] += reply.get("windows", 0)
        if approve and "approved" in reply:
            reply = reply["approved"]
            counts["answers"] += 1
        counts["page_" + reply["status"]] += 1
        page = reply.get("after", {})
        require(not page.keys() & answers.keys(), "overlapping pages")
        answers.update(page)
    return answers, counts


def grade(siblings, folder, output, part):
    keys, tasks, seal = read(folder / "keys.json"), read(folder / "inputs.json"), read(output / "seal.json")
    require(digest(tasks) == seal["inputs"] and keys.keys() == tasks.keys() == seal["reports"].keys(), "wrong seal")
    totals, teaching, methods = Counter(), defaultdict(Counter), defaultdict(Counter)
    projects = defaultdict(lambda: defaultdict(Counter))
    markers = defaultdict(lambda: defaultdict(Counter))
    detail = defaultdict(Counter)
    scores = {}
    for name, key in keys.items():
        if key["part"] != part:
            continue
        project = key["project"]
        require(name == digest([project, key["id"], key["demos"]]), "wrong key")
        raw, prediction = (folder / name).read_bytes(), (output / name).read_bytes()
        require(sha(raw) == tasks[name] and sha(prediction) == seal["reports"][name], "changed bytes")
        item, replies = json.loads(raw), json.loads(prediction)
        totals.update(groups=1, prior=int(key["prior"]))
        if reason := item.get("exclude"):
            require(not replies, "proposal for an excluded group")
            totals.update({reason: 1, "excluded_edits": len(key["goals"]), "excluded_inputs": len(key["inputs"])})
            continue
        require(sorted(item["inputs"]) == key["inputs"], "wrong input paths")
        before = {p: sha(t.encode()) for p, t in item["inputs"].items()}
        wanted = {p: sha(version(siblings / project, key["id"], p).encode()) for p in key["goals"]}
        require(all(before[p] != h for p, h in wanted.items()), "no edit to reproduce")
        other = set(key["other"])
        row = Counter(included=1, goals=len(wanted), other_inputs=len(other),
                      unchanged_inputs=len(before) - len(other) - len(wanted))
        totals.update(row)
        projects[project]["tasks"].update(row)
        # A diagnostic introduced after inspecting the earlier split.
        # Never use the marker to choose demonstrations, inputs or edits.
        header = item["before"][key["demos"][0]][:512].lower()
        marked = any(word in header for word in ("generated by", "auto-generated", "do not edit"))
        bucket = markers["marked" if marked else "unmarked"]
        bucket["tasks"].update(row)
        scores[name] = {}
        for method in ("text", *METHODS):
            reply = replies[method]
            source = reply if method == "text" else reply["teaching"]
            teaching[method][source.get("pattern", source["status"])] += 1
            for approve in ([False] if method == "text" else [False, True]):
                label = method + ("+first" if approve else "")
                answers, counts = predictions(method, reply, approve)
                s = score(before, answers, wanted, other)
                methods[label].update(counts)
                methods[label].update(s)
                projects[project][label].update(s)
                bucket[label].update(s)
                scores[name][label] = s
        if "initial" in seal:
            s = score_answer(before, wanted, other, replies["auto"], replies["carry"], detail)
            methods["auto+carry"].update(s)
            projects[project]["auto+carry"].update(s)
            bucket["auto+carry"].update(s)
            scores[name]["auto+carry"] = s
    extra = dict(initial=seal["initial"], transfer=detail) if "initial" in seal else {}
    return dict(part=part, **extra, keys=digest(keys), inputs=digest(tasks), predictions=digest(seal), scores=digest(scores),
                totals=totals, teaching=teaching, methods=methods, projects=projects, markers=markers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("siblings", type=Path)
    prep.add_argument("folder", type=Path)
    run = sub.add_parser("submit")
    run.add_argument("folder", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("--answer", type=Path, help="give one carry answer to a sealed run")
    check = sub.add_parser("grade")
    check.add_argument("siblings", type=Path)
    check.add_argument("folder", type=Path)
    check.add_argument("output", type=Path)
    check.add_argument("part", choices=["earlier", "later"])
    check.add_argument("report", type=Path)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.siblings, args.folder)
    elif args.action == "submit":
        submit(args.folder, args.output, answer=args.answer)
    else:
        print(write(args.report, grade(args.siblings, args.folder, args.output, args.part)))


if __name__ == "__main__":
    main()
