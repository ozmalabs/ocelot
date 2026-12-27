"""Collect first answers on the next SDK and Studio histories, without reading the fixes."""
import argparse
from collections import Counter
from pathlib import Path
import subprocess

from domains.repository_checks import corpus_id, sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..repair.seal import SKIP
from ..repair.select_cases import EXCLUDE
from ..run import require
from . import seal
from .inputs import git


REVISION = "11e3489a7ce84d6c78c4bc91e937c8406d61e218"
RANGES = {
    "ozma-sdk": (seal.SIBLINGS["ozma-sdk"][1], "1b7fbe3f85a761b1271b1e9d7bedf9be6e263891", 41),
    "ozmastudio": (seal.SIBLINGS["ozmastudio"][1], "d95aa38a6561f064ea1bacdba1b0de3108298541", 10),
}
THIRD_REVISION = "1bf45bf5422f27e6dd9ebf1d85bfb59b75e3867a"
THIRD = {
    "ozma-sdk": (RANGES["ozma-sdk"][1], "7421a91009919c402499ba5795c61c3f0daaf3fb", 40),
    "ozmastudio": (RANGES["ozmastudio"][1], "ad76155ce4cff44302fac5e2946ccce6b2e59b67", 1),
}


def history(root, ranges=RANGES):
    for project, (start, tip, _) in ranges.items():
        merges = git(root / project, "rev-list", "--merges", start + ".." + tip)
        require(not merges.strip(), "expected linear history")
    return list(seal.sibling_rows(root, ranges))


def subject(repo, revision):
    return git(repo, "log", "-1", "--format=%s", revision).strip()


def snapshot(repo, row):
    commit, files, _ = read_commit(repo, row["parent"], include_html=True)
    require(commit == row["parent"], "wrong parent revision")
    return files


def excluded(ticket):
    return bool(SKIP.search(ticket) or EXCLUDE.search(ticket))


def first_answer(root, row, editor):
    repo = root / row["project"]
    ticket = subject(repo, row["id"])
    meta = dict(row, ticket_sha256=sha(ticket.encode()))
    if excluded(ticket):
        return meta, dict(status="excluded")
    try:
        files = snapshot(repo, row)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        return meta, dict(status="unavailable_parent", error=str(exc)[:512])
    meta.update(files=len(files), corpus_sha256=corpus_id(files))
    attempt = seal.attempt(None, row, "ticket", editor, ticket, files, None)
    return meta, attempt["answer"]


def collect(root, editor, output, ranges=RANGES):
    rows = history(root, ranges)
    folder = output.with_suffix(".private")
    require(not output.exists(), "use a new output file")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary = sha(editor.read_bytes())
    records = []
    for row in rows:
        meta, answer = first_answer(root, row, editor)
        digest = write(folder / (row["id"] + ".json"), dict(inputs=meta, answer=answer))
        records.append(dict(meta, status=answer["status"], answer_sha256=digest))
    require(sha(editor.read_bytes()) == binary, "editor changed during collection")
    return write(output, dict(schema="ocelot.transfer.update_answers.v1", engine_sha256=binary,
                              seconds=seal.SECONDS, cases=records, totals=Counter(r["status"] for r in records)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--editor", type=Path, required=True,
                        help=f"trusted local build at {REVISION[:8]} or {THIRD_REVISION[:8]} for --third")
    parser.add_argument("--third", action="store_true", help="use the next 41 first-parent changes")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.siblings, args.editor.resolve(strict=True), args.output, THIRD if args.third else RANGES))


if __name__ == "__main__":
    main()
