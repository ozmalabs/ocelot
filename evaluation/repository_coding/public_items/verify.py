"""Exercise published, omitted and proposed re-exports using an external Rust client."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess

from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import version
from . import cases, client, grade, submit


def development(siblings, earlier, editor):
    rows = cases.load_earlier(earlier)
    for index in (5, 6, 7, 11, 12, 15, 16, 18):
        row = rows[index]
        repo = siblings / row["project"]
        path = row["path"]
        start = version(repo, row["parent"], path)
        target = version(repo, row["id"], path)
        require(sha(start.encode()) == row["source_sha256"] and sha(target.encode()) == row["reference_sha256"],
                "changed working file")
        if index == 18:
            require(grade.catalog(start) == grade.catalog(target), "formatting-only control changed")
            names = ["RecordingDesktopSink"]
        else:
            _, names = cases.changes(start, target)
        case = cases.inputs(repo, row, start, names, cases.members(repo, row["id"], path))
        record = submit.attempt(editor, case["sources"], case["names"])
        yield dict(row, corpus_sha256=corpus_id(case["sources"])), case, record


def frozen(selection, submissions, editor):
    _, records = grade.submissions(submissions, selection, editor)
    for (row, case), entry in zip(submit.inputs(selection), records, strict=True):
        yield row, case, entry["names"]


def compare(row, case, record, siblings, editor, **options):
    repo = siblings / row["project"]
    path = row["path"]
    target = version(repo, row["id"], path)
    start = case["sources"][path]
    require(sha(target.encode()) == row["reference_sha256"], "reference changed")
    result = grade.measure(editor, row, case, record, "names", target)
    label = dict(id=row["id"], project=row["project"], path=path, corpus_sha256=row["corpus_sha256"], result=result)
    if grade.catalog(start) == grade.catalog(target):
        return dict(label, control="wrapping")
    actual = grade.patch(case["sources"], record["answer"])
    variants = {}
    if actual and actual["path"] == path:
        variants["proposal"] = actual["updated"]
    simple = grade.append_import(case, path)
    if simple:
        variants["append"] = simple
    try:
        data = client.inspect(repo, row, variants, **options)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        data = dict(status="setup_error", reason=type(exc).__name__)
    return dict(label, builds=data)


def summary(rows):
    totals = Counter()
    for row in rows:
        if "control" in row:
            totals["controls"] += 1
            continue
        measured = row["builds"]
        totals[measured["status"]] += 1
        for key, effect in measured.get("outcomes", {}).items():
            totals[key + "_" + effect["status"]] += 1
            if "existing" in effect:
                totals[key + "_existing_" + effect["existing"]["status"]] += 1
                for item in effect["added"].values():
                    totals[key + "_new_" + item["status"]] += 1
        if measured.get("lock_before") != measured.get("lock_used"):
            totals["adjusted_locks"] += 1
    return dict(totals)


def run(args):
    binary = sha(args.editor.read_bytes())
    if args.earlier:
        require(not args.submissions, "run the development comparison separately")
        inputs = development(args.siblings, args.earlier, args.editor)
        key = cases.EARLIER
    else:
        require(args.submissions, "expected prior submissions")
        inputs = frozen(args.selection, args.submissions, args.editor)
        key = submit.SELECTION
    rows = []
    for row, case, record in inputs:
        if ((args.project and row["project"] != args.project)
                or (args.library and row["path"] != args.library)):
            continue
        rows.append(compare(row, case, record, args.siblings, args.editor,
                            target=args.target, no_default_features=args.no_default_features,
                            with_sdk_proto=args.with_sdk_proto))
        print(len(rows), row["project"], row["id"][:8], rows[-1]["result"]["status"],
              summary(rows[-1:]), flush=True)
    require(rows and sha(args.editor.read_bytes()) == binary, "empty run or editor changed while compiling consumers")
    return dict(schema="ocelot.rust.exports.consumer.v1", selection_sha256=key, editor_sha256=binary,
                target=args.target or "host", no_default_features=args.no_default_features,
                rustc=subprocess.check_output(["rustc", "--version"], text=True).strip(),
                cargo=subprocess.check_output(["cargo", "--version"], text=True).strip(),
                totals=summary(rows), cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", choices=cases.TIPS)
    parser.add_argument("--library", help="only this exact library path within the selected inputs")
    parser.add_argument("--target", choices=["x86_64-pc-windows-gnu"])
    parser.add_argument("--no-default-features", action="store_true")
    parser.add_argument("--with-sdk-proto", action="store_true",
                        help="read spec/proto at the recorded sdk submodule commit in the sibling ozma-sdk")
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--earlier", type=Path)
    which.add_argument("--selection", type=Path)
    parser.add_argument("--submissions", type=Path)
    for arg in ("siblings", "editor", "output"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    report = run(args)
    print(write(args.output, report), report["totals"])
