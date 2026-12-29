"""Compare public routes and exact bytes independently. Read reference files only after both seals."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import tempfile

from domains.repository_checks import sha
from ..repair.fixtures import apply, write
from ..run import require
from ..transfer.inputs import version
from . import cases, submit


def catalog(text):
    names = Counter()
    rest = []
    start = 0
    for group in cases.GROUP.finditer(text):
        rest.append(text[start:group.start()])
        names.update((group["prefix"], group["module"], name)
                     for name in re.findall(cases.LABEL, group["items"], re.ASCII))
        start = group.end()
        if text.startswith("\r\n", start):
            start += 2
        elif text.startswith("\n", start):
            start += 1
    rest.append(text[start:])
    return names, "".join(rest)


def score(before, expected, actual):
    wanted, background = catalog(expected)
    if actual is None:
        return dict(correct=False, identical=False, unrequested=0, changed_other=False)
    proposed, rest = catalog(actual)
    return dict(correct=proposed == wanted and rest == background, identical=actual == expected,
                unrequested=(proposed - wanted).total(), changed_other=rest != background,
                removed=(catalog(before)[0] - proposed).total(), output_sha256=sha(actual.encode()))


def append_import(case, path):
    """Simple baseline. Search public declarations in single files and append one line."""
    names = case["names"].removeprefix("Re-export ").removesuffix(".").split(", ")
    matches = []
    for provider, source in case["sources"].items():
        if provider == path:
            continue
        if all(re.search(rf"(?m)^pub\s+(?:struct|enum|fn|type|trait|const|static|union)\s+{item}\b", source)
               for item in names):
            module = Path(provider)
            matches.append(module.stem if module.name != "mod.rs" else module.parent.name)
    if len(matches) != 1:
        return None
    original = case["sources"][path]
    nl = "\r\n" if "\r\n" in original else "\n"
    return original + ("" if original.endswith(nl) else nl) + "pub use " + matches[0] + "::{" + ", ".join(names) + "};" + nl


def patch(files, answer):
    checked = set()
    edits = []
    for row in answer.get("revisions", []):
        path = row["path"]
        require(path in files and path not in checked and sha(files[path].encode()) == row["before"],
                "unexpected or repeated source")
        checked.add(path)
        if "updated" in row:
            edits.append(row)
        else:
            require(row["before"] == row["after"], "unreported edit in a checked dependency")
    if answer["status"] != "proposed":
        require(answer["status"] in ("error", "timeout", "needs_clarification", "already_satisfied")
                and not answer.get("patch") and not edits, "unexpected nonproposal")
        return None
    revision, = edits
    path, output = revision["path"], revision["updated"]
    text = answer["patch"]
    require(revision["before"] != revision["after"] == sha(output.encode())
            and text.startswith(f"--- a/{path}\n+++ b/{path}\n") and "\ndiff --git " not in text,
            "unexpected patch identity")
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(files[path].encode())
        apply(Path(folder), f"diff --git a/{path} b/{path}\n" + text, path.split("/")[0])
        require(target.read_bytes() == output.encode()
                and [f for f in Path(folder).rglob("*") if f.is_file()] == [target], "different applied patch")
    return revision


def measure(editor, row, case, released, mode, reference):
    ticket = case[mode]
    require(released["ticket_sha256"] == sha(ticket.encode()) and released["instruction_bytes"] == len(ticket.encode()),
            "instruction changed")
    answer = released["answer"]
    if answer["status"] not in ("error", "timeout"):
        require(answer["corpus_sha256"] == row["corpus_sha256"], "different discovery input")
    record = {k: v for k, v in released.items() if k != "answer"}
    record["status"] = answer["status"]
    edit = patch(case["sources"], answer)
    actual = None
    if edit:
        files = {**case["sources"], edit["path"]: edit["updated"]}
        repeat = submit.attempt(editor, files, ticket)["answer"]
        record.update(path=edit["path"], stable=repeat["status"] == "already_satisfied"
                      and patch(files, repeat) is None, patch_sha256=sha(answer["patch"].encode()))
        if edit["path"] == row["path"]:
            actual = edit["updated"]
    result = score(case["sources"][row["path"]], reference, actual)
    if edit and actual is None:
        result["changed_other"] = True
    return {**record, **result}


def submissions(path, selection, editor):
    sealed = json.loads(path.read_bytes())
    require(sealed["selection_sha256"] == submit.SELECTION and sealed["seconds"] == submit.SECONDS
            and sealed["schema"] == "ocelot.rust.exports.submissions.v1"
            and sealed["editor_sha256"] == sha(editor.read_bytes()), "changed editor, selection or timeout")
    items = []
    for (row, case), receipt in zip(submit.inputs(selection), sealed["receipts"], strict=True):
        raw = (path.with_suffix(".private") / (row["id"] + ".json")).read_bytes()
        require(sha(raw) == receipt["sha256"] and receipt["id"] == row["id"], "answer changed after submission")
        record = json.loads(raw)
        require(record["id"] == row["id"] and record["input_sha256"] == row["input_sha256"]
                and set(record["results"]) == set(submit.MODES), "response from another input")
        items.append(record["results"])
    return sealed, items


def summary(rows):
    totals = {}
    for mode in rows[0]["results"]:
        values = [row["results"][mode] for row in rows]
        totals[mode] = {k: sum(int(v.get(k, 0)) for v in values)
                        for k in ("correct", "identical", "unrequested", "removed", "changed_other", "stable",
                                  "instruction_bytes", "milliseconds")}
        totals[mode]["status"] = dict(Counter(v["status"] for v in values))
    return totals


def evaluate(args):
    engines = {"before": args.before_editor, "after": args.after_editor}
    before, left = submissions(args.before, args.selection, engines["before"])
    after, right = submissions(args.after, args.selection, engines["after"])
    require(before["revision"] == cases.BASE and before["editor_sha256"] != after["editor_sha256"],
            "expected the predeclared original and a different editor")
    cases_out = []
    for (row, case), first, second in zip(submit.inputs(args.selection), left, right, strict=True):
        path = row["path"]
        target = version(args.siblings / row["project"], row["id"], path)
        start = case["sources"][path]
        require(sha(target.encode()) == row["reference_sha256"] and cases.changes(start, target), "target changed")
        literal = append_import(case, path)
        results = {"append": dict(status="proposed" if literal else "withheld", **score(start, target, literal))}
        for name, answers in (("before", first), ("after", second)):
            for mode in submit.MODES:
                results[name + "_" + mode] = measure(engines[name], row, case, answers[mode], mode, target)
        cases_out.append(dict(row, files=len(case["sources"]), results=results))
    for engine, sealed in [(args.before_editor, before), (args.after_editor, after)]:
        require(sha(engine.read_bytes()) == sealed["editor_sha256"], "engine changed during replay")
    return dict(schema="ocelot.rust.exports.grade.v1", selection_sha256=submit.SELECTION,
                before=before, after=after, totals=summary(cases_out), cases=cases_out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("siblings", "selection", "before", "after", "before-editor", "after-editor", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    report = evaluate(args)
    print(write(args.output, report), report["totals"])
