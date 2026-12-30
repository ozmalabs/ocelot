"""Replay two substitutions with and without parent counts. Never execute sibling code."""
import argparse
from collections import Counter
from contextlib import closing
from itertools import combinations, combinations_with_replacement
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from domains import code_practice as code
from substrate.world_adapter import WorldAdapter

from . import binding_transfer as study, method_history, substitution_history as one, syntax_units, working_files
from .forward_history import read
from .mixed_history import HUNK, OPTIONS, TIPS
from .repair.fixtures import write
from .run import require
from .transfer import sibling_history as history
from .transfer.inputs import digest, git


BASE = "645b1747"
SUFFIX = {"python": ".py", "javascript": ".js"}


def match(before, after, language):
    edits = one.changes(before, after, language)
    if not edits:
        return
    words = sorted({triple for triple, _, _ in edits})
    if len(words) != 2 or len({s for triple in words for s in triple[1:]}) != 4:
        return
    contexts = [Counter(parent for triple, _, parent in edits if triple == word) for word in words]
    return words, contexts


def changed_lines(before, after, language, hunks):
    # Git counts lines by LF. Require equal bytes between all named
    # leaves so a coincidental alignment cannot include another edit.
    def rows(source):
        raw, leaves = tokens(language, source)
        starts = [0] + [m.end() for m in re.finditer(b"\n", raw)] + [len(raw)]
        index = {}
        for leaf in leaves:
            if leaf.start_point[0] == leaf.end_point[0]:
                index.setdefault(leaf.start_point[0], []).append(leaf)
        return raw, starts, index

    a, left, aa = rows(before)
    b, right, bb = rows(after)
    for x, n, y, m in hunks:
        if n != m:
            continue
        for i, j in zip(range(x - 1, x - 1 + n), range(y - 1, y - 1 + m), strict=True):
            pairs = []
            old, new = aa.get(i, []), bb.get(j, [])
            if len(old) != len(new):
                continue
            u, v = left[i], right[j]
            for first, second in zip(old, new, strict=True):
                if first.type != second.type or a[u:first.start_byte] != b[v:second.start_byte]:
                    break
                u, v = first.end_byte, second.end_byte
                if first.text != second.text:
                    triple = (first.type, first.text.decode(), second.text.decode())
                    if any(not re.fullmatch(r"\w+(?:\.\w+)*", w) or len(w.encode()) > 128 for w in triple[1:]):
                        break
                    pairs.append((triple, second.start_byte, v))
            else:
                if pairs and a[u:left[i+1]] == b[v:right[j+1]]:
                    yield pairs


def partial(repo, entry, before, after, language):
    patch = git(repo, "diff", *OPTIONS, "--no-color", "--diff-algorithm=myers", "--no-indent-heuristic",
                "--unified=0", "--inter-hunk-context=0", entry["parent"], entry["id"], "--", entry["path"])
    hunks = [(int(x), int(n or 1), int(y), int(m or 1)) for x, n, y, m in HUNK.findall(patch)]
    lines = list(changed_lines(before, after, language, hunks))
    changes = [row for line in lines for row in line]
    options = dict.fromkeys(t for t, _, _ in changes)
    chosen = next(((a, b) for a, b in combinations(options, 2) if len({*a[1:], *b[1:]}) == 4), None)
    if not chosen:
        return
    work = after.encode()
    for triple, start, stop in reversed(changes):
        if triple in chosen:
            work = work[:start] + triple[1].encode() + work[stop:]
    if work == before.encode():
        return
    touched = sum(any(t in chosen for t, _, _ in line) for line in lines)
    entire = sum(all(t in chosen for t, _, _ in line) for line in lines)
    scope = dict(removed=sum(h[1] for h in hunks), added=sum(h[3] for h in hunks),
                 lines_in_task=touched, fully_withheld_lines=entire)
    return work.decode(), scope


def prepare(folder, siblings, *, first=None):
    folder.mkdir(mode=0o700)
    for part in ("inputs", "counts", "targets"):
        (folder / part).mkdir()
    earlier, seen, entries, counts = history.prior(BASE), set(), {}, {}
    excluded = manifest(first)["cases"] if first else {}
    for project, tip in sorted(TIPS.items()):
        stats = counts[project] = Counter()
        repo = siblings / project
        for entry in syntax_units.inventory(repo, tip, "history"):
            revision, path = entry["id"], entry["path"]
            language = code.LANGUAGE[Path(path).suffix]
            if revision in entries or revision in excluded or language not in SUFFIX:
                continue
            try:
                before = method_history.blob(repo, entry["parent"], path)
                after = method_history.blob(repo, revision, path)
                scope = {}
                if first:
                    result = partial(repo, entry, before, after, language)
                    if not result:
                        stats["other"] += 1
                        continue
                    before, scope = result
                selected = match(before, after, language) if before.count("\n") == after.count("\n") else None
            except (ValueError, RecursionError):
                stats["unavailable"] += 1
                continue
            if not selected:
                stats["other"] += 1
                continue
            versions = {study.sha(text.encode()) for text in (before, after)}
            if versions & seen:
                stats["duplicate"] += 1
                continue
            seen.update(versions)
            exposure = "prior" if revision in earlier else "unlisted"
            stats[exposure] += 1
            words, contexts = selected
            parts = dict(inputs=dict(path=path, working=before, words=words), counts=contexts, targets=after)
            entries[revision] = dict(project=project, language=language, exposure=exposure,
                                     **scope, **{k: digest(v) for k, v in parts.items()})
            for k, v in parts.items():
                write(folder / k / revision, v)
        print(project, stats, flush=True)
    print(write(folder / "selection.json", dict(base=BASE, tips=TIPS, counts=counts, cases=entries)))


def words_for(operations):
    steps = [one.instruction(*triple) for triple in operations]
    return steps, " and ".join(steps)


def demo(kind, i):
    tokens = ("vein", "dawn", "maple", "moss", "root", "stone", "lake", "brook")
    if kind in ("integer", "number", "float"):
        tokens = tuple(str(n) + (".25" if kind == "float" else "") for n in range(121, 129))
    return kind, tokens[i], tokens[i + 1]


def rehearse(agent, language, kinds, i, routine):
    operations = [demo(k, i * 4 + 2 * step) for step, k in enumerate(kinds)]
    steps, phrase = words_for(operations)
    line = "{} = {}\n" if language == "python" else "const {} = {};\n"

    def example(index):
        return "".join(line.format(name, one.UNITS[language][op[0]].format(op[index]))
                       for name, op in zip(("x", "y"), operations, strict=True))

    target = study.sha(example(2).encode())
    trace = []

    def check(path, source):
        pin = study.sha(source.encode())
        trace.append(pin)
        ok = pin == target
        return dict(sources={path: pin}, suite_sha256=target,
                    passed=["requested"] if ok else [], failed=[] if ok else ["requested"])

    answer = agent.preview_edit_sequence("demo" + SUFFIX[language], example(1), steps, checker=check, together=True)
    require(answer["patch"] and trace[-1] == target, f"unsolved example {language}/{kinds}")
    cue = agent.teach_edit_sequence(answer["request_id"], phrase, routine_id=routine)
    return cue["routine_id"], dict(learned=cue["pattern"], measured=len(trace))


def teach(folder):
    one.teach(folder, SUFFIX)
    costs = {}
    for language in SUFFIX:
        rehearsals = {}
        with closing(WorldAdapter.load(folder / language)) as agent:
            for kinds in combinations_with_replacement(sorted(one.UNITS[language]), 2):
                routine, log = None, []
                for i in range(2):
                    routine, row = rehearse(agent, language, kinds, i, routine)
                    log.append(row)
                rehearsals["+".join(kinds)] = log
            agent.save(folder / (language + ".trained"))
        costs[language] = rehearsals
    return costs


def tokens(language, text):
    raw, node = code._tree(text, language, "measurement")
    return raw, list(one.leaves(node, language))


def role(node):
    return node.parent.type if node.parent else ""


def substitution(language, data, contexts):
    pairs = data["words"]
    raw, leaves = tokens(language, data["working"])
    replacements = {(k, a): (b, contexts[i] if contexts else None) for i, (k, a, b) in enumerate(pairs)}
    out = []
    cursor = 0
    for node in leaves:
        entry = replacements.get((node.type, node.text.decode()))
        if entry is None or (entry[1] is not None and role(node) not in entry[1]):
            continue
        out.extend([raw[cursor:node.start_byte], entry[0].encode()])
        cursor = node.end_byte
    return study.sha(b"".join(out + [raw[cursor:]]))


def whole_words(data):
    pairs = {a: b for _, a, b in data["words"]}
    pattern = r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(pairs, key=len, reverse=True))) + r")(?!\w)"
    return study.sha(re.sub(pattern, lambda m: pairs[m[0]], data["working"]).encode())


def suite(language, data, contexts):
    # These checks establish only occurrence counts. They never tell
    # the learner which specific occurrences the revision changed.
    rules = []
    for i, (kind, old, new) in enumerate(data["words"]):
        for parent, n in (sorted(contexts[i].items()) if contexts else [(None, 1)]):
            rules.append(((kind, old, parent), (kind, new, parent), n))

    def count(text):
        _, leaves = tokens(language, text)
        return Counter((node.type, node.text.decode(), role(node) if contexts else None) for node in leaves)

    before = count(data["working"])
    thresholds = [(a, before[a] - n, b, before[b] + n) for a, b, n in rules]
    identity = digest([language, thresholds])
    log = []

    def check(path, text):
        now = count(text)
        passed, failed = [], []
        for index, (a, maximum, b, minimum) in enumerate(thresholds):
            (passed if now[a] <= maximum and now[b] >= minimum else failed).append(f"check_{index}")
        report = dict(sources={path: study.sha(text.encode())}, suite_sha256=identity, passed=passed, failed=failed)
        log.append(report)
        return report

    return check, log


def try_edits(sessions, language, data, contexts, *, phrase, completed=None, target_sites=(), trace=False):
    observe, log = suite(language, data, contexts)
    latest = None

    def check(path, source):
        nonlocal latest
        latest = source
        return observe(path, source)

    steps, words = words_for(data["words"])
    path = data["path"]
    text = data["working"] if completed is None else completed
    pin = study.sha(text.encode())
    session = sessions / (language + ".trained" if phrase else language)
    with closing(WorldAdapter.load(session)) as agent:
        try:
            if phrase:
                result = agent.preview_working_edits(path, text, instruction=words, checker=check,
                                                     target_sites=target_sites)
            else:
                result = agent.preview_edit_sequence(path, text, steps, checker=check, together=True,
                                                     target_sites=target_sites)
        except ValueError as e:
            return dict(after=pin, status="refused", detail=digest(str(e)), runs=len(log), observations=digest(log))
    selected = pin
    if result["patch"]:
        selected = working_files.apply({path: text}, result)[path]
        working_files.confirmed(log, {path: selected})
    joint = result.get("joint", {})
    row = dict(after=selected, status=result["pattern"], runs=len(log), observations=digest(log),
               questions=len(joint.get("unchanged_outcomes", ())))
    if trace:
        row["question"] = joint.get("question")
        if result["pattern"] == "review_scope":
            prompts = [q for step in result.get("steps", ()) for q in step.get("questions", ())]
            reserved = [q for q in prompts if q.get("exception") == "reserved"]
            holds = [q for q in prompts if q.get("candidates")]
            if holds:
                row["review"] = [dict(q, reserved=reserved) if reserved else q for q in holds]
        if result["patch"]:
            edits = one.changes(text, latest, language)
            require(study.sha(latest.encode()) == selected and edits
                    and all(list(change) in data["words"] for change, _, _ in edits), "unexpected replacement")
            row["positions"] = [site for _, site, _ in edits]
            if target_sites:
                row["probes"] = digest(log[:-1])
    return row


def manifest(folder):
    result = json.loads((folder / "selection.json").read_bytes())
    require(result["base"] == BASE and result["tips"] == TIPS, "selection mismatch")
    return result


def predict(folder, guided):
    selection = manifest(folder)
    rows = {}
    with TemporaryDirectory() as tmp:
        sessions = Path(tmp)
        training = teach(sessions)
        for key, entry in selection["cases"].items():
            data = read(folder / "inputs", key, entry["inputs"])
            contexts = read(folder / "counts", key, entry["counts"]) if guided else None
            lang = entry["language"]
            rows[key] = dict(syntax=substitution(lang, data, contexts), text=whole_words(data),
                             steps=try_edits(sessions, lang, data, contexts, phrase=False),
                             phrase=try_edits(sessions, lang, data, contexts, phrase=True))
    report = dict(selection=digest(selection), training=training, cases=rows)
    print(write(folder / ("guided.json" if guided else "first.json"), report))


def result(old, target, attempted):
    return "exact" if attempted == target else "withheld" if attempted == old else "different"


def grade(folder):
    selection = manifest(folder)
    batches = {}
    for mode in ("first", "guided"):
        batch = json.loads((folder / (mode + ".json")).read_bytes())
        require(batch["selection"] == digest(selection) and set(batch["cases"]) == set(selection["cases"]),
                "responses refer to a different selection")
        batches[mode] = batch
    rows = {}
    with TemporaryDirectory() as tmp:
        sessions = Path(tmp)
        training = teach(sessions)
        require(all(batch["training"] == training for batch in batches.values()), "lessons changed")
        for key, entry in selection["cases"].items():
            data = read(folder / "inputs", key, entry["inputs"])
            contexts = read(folder / "counts", key, entry["counts"])
            target = read(folder / "targets", key, entry["targets"])
            lang = entry["language"]
            require(digest(match(data["working"], target, lang)) == digest([data["words"], contexts]),
                    "references changed")
            old, desired = [study.sha(text.encode()) for text in (data["working"], target)]
            row = rows[key] = dict(project=entry["project"], language=lang, exposure=entry["exposure"],
                                   sites=sum(sum(lines.values()) for lines in contexts),
                                   checks=sum(len(lines) for lines in contexts))
            if "added" in entry:
                row.update({k: entry[k] for k in ("added", "removed", "lines_in_task", "fully_withheld_lines")})
            completed = dict(data, working=target)
            for label, batch in batches.items():
                given = contexts if label == "guided" else None
                answers = batch["cases"][key]
                predictions = {"syntax": answers["syntax"]}
                repeats = {"syntax": substitution(lang, completed, given)}
                if not given:
                    predictions["text"] = answers["text"]
                    repeats["text"] = whole_words(completed)
                for method in ("steps", "phrase"):
                    predictions[method] = answers[method]["after"]
                    repeats[method] = try_edits(sessions, lang, data, given, phrase=method == "phrase",
                                                completed=target)["after"]
                row[label] = {
                    k: dict(outcome=result(old, desired, v), repeat=repeats[k] != desired,
                            **{s: answers[k][s] for s in ("status", "runs", "questions") if isinstance(answers[k], dict) and s in answers[k]})
                    for k, v in predictions.items()}
    print(write(folder / "grade.json", dict(base=BASE, selection=digest(selection), counts=selection["counts"],
                                             responses={k: digest(v) for k, v in batches.items()}, cases=rows)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exclude", type=Path, help="select partial files outside this whole-file selection")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--prepare", type=Path, metavar="SIBLINGS")
    action.add_argument("--predict", choices=["first", "guided"])
    action.add_argument("--grade", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.folder, args.prepare, first=args.exclude)
    elif args.exclude:
        parser.error("--exclude needs --prepare")
    elif args.predict:
        predict(args.folder, args.predict == "guided")
    else:
        grade(args.folder)


if __name__ == "__main__":
    main()
