"""Try the same requirements on each editor. The only production input is the parent."""
import argparse
import json
from pathlib import Path
from unittest.mock import patch

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from . import supervision, updates
from .inputs import git

REPORTS = supervision.REPORTS / "latest"
REVIEW_SHA = "465dafe3dc6589129fddeddd87741da0a32f272e76ab0428e7c4f78c5a2c7b4f"
PLANS = {"ozma-sdk": "sdk-limits.txt", "ozmastudio": "studio-owner.txt"}


def selection():
    raw = (REPORTS / "review.json").read_bytes()
    require(sha(raw) == REVIEW_SHA, "use the frozen selection")
    selected = json.loads(raw)["selected"]
    require(selected.keys() == PLANS.keys(), "changed selection")
    return selected


def inputs(siblings, project, row):
    repo = siblings / project
    require(git(repo, "rev-parse", row["id"] + "^").strip() == row["parent"], "wrong parent")
    files = updates.snapshot(repo, row)
    ticket = updates.subject(repo, row["id"])
    plan = Path(__file__).with_name(PLANS[project]).read_bytes()
    require(0 < len(plan) <= 1024, "guidance length")
    meta = dict(parent=row["parent"], revision=row["id"], files=len(files), corpus_sha256=corpus_id(files),
                ticket_bytes=len(ticket.encode()), ticket_sha256=sha(ticket.encode()),
                instruction_bytes=len(plan), instruction_sha256=sha(plan))
    return meta, ticket, files, plan.decode()


def collect(siblings, editor, output):
    private = output.with_suffix(".private")
    require(not output.exists(), "choose a fresh output")
    private.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary = sha(editor.read_bytes())
    results = {}
    for project, row in selection().items():
        meta, ticket, files, plan = inputs(siblings, project, row)
        with patch.object(coding, "_ENGINE", editor):
            reply = coding.discover(ticket, files, instructions=plan)
        require(reply["status"] in ("needs_clarification", "proposed")
                and reply["corpus_sha256"] == meta["corpus_sha256"] and reply["files"] == meta["files"],
                "unexpected response")
        if reply["status"] == "needs_clarification":
            require(not reply["patch"] and not reply["revisions"], "nonempty refusal")
        digest = write(private / (project + ".json"), reply)
        results[project] = dict(**meta, answer_sha256=digest, status=reply["status"], reason=reply["reason"],
                                patch_sha256=sha(reply["patch"].encode()) if reply["patch"] else None)
        print(project, reply["status"], reply["reason"])
    require(sha(editor.read_bytes()) == binary, "editor changed")
    return write(output, dict(schema="ocelot.transfer.guidance.v1", engine_sha256=binary,
                              review_sha256=REVIEW_SHA, results=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--editor", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.siblings, args.editor.resolve(strict=True), args.output))
