"""Repeat the same supervised requests on the two selected parent snapshots."""
import argparse
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from domains.repository_checks import corpus_id, sha, unittest_checks
from ..repair.fixtures import write
from ..run import require
from . import updates
from .inputs import digest, git, version


PLAN = Path(__file__).with_name("studio-drag.json")
REPORTS = Path(__file__).resolve().parents[2] / "reports/ocelot_transfer_20261227"
REVIEW = REPORTS / "update-review.json"
PUBLIC = [
    "test_ozmapack_staging_divergence.Divergence.test_same_handle_same_head_serial_advance",
    "test_ozmapack_staging_maximum.MaximumStaging.test_empty_rotation_alone",
    "test_ozmapack_layouts.Layouts.test_empty_ranges_do_not_load_blocks",
]
LIMIT = 32


def instructions():
    from domains import repository_coding as coding

    return coding.plan_text(json.loads(PLAN.read_bytes()))


def sdk_files(repo, spec, folder):
    tests = []
    for name in PUBLIC:
        path = folder / (name.split(".")[0] + ".py")
        path.write_bytes(version(repo, spec["id"], "conformance/suites/python/" + path.name).encode())
        tests.append(path)
    return tests


def attempt(editor, root, project, spec):
    from domains import repository_coding as coding

    repo = root / project
    require(git(repo, "rev-parse", spec["id"] + "^").strip() == spec["parent"], "unexpected parent")
    files = updates.snapshot(repo, spec)
    ticket = updates.subject(repo, spec["id"])
    request = ticket
    row = dict(parent=spec["parent"], revision=spec["id"], files=len(files),
               corpus_sha256=corpus_id(files), ticket_sha256=sha(ticket.encode()))
    if project == "ozma-sdk":
        with tempfile.TemporaryDirectory() as tmp:
            tests = sdk_files(repo, spec, Path(tmp))
            with unittest_checks(files, PUBLIC, test_files=tests, python_root="python") as checks:
                row.update(budget=LIMIT, checked=PUBLIC, suite_sha256=checks.suite_sha256)
                answer = coding._repair(editor, ticket, files, checks=checks, budget=LIMIT, timeout=300)
    else:
        require(project == "ozmastudio", "unexpected project")
        plan = instructions()
        request += "\n" + plan
        row.update(instructions_bytes=len(plan.encode()), plan_sha256=sha(PLAN.read_bytes()))
        with patch.object(coding, "_ENGINE", editor):
            answer = coding.discover(ticket, files, instructions=plan)
    require(len(request.encode()) <= 1024, "instruction limit")
    require(answer["status"] in ("proposed", "needs_clarification"), "unexpected status")
    if answer["status"] != "proposed":
        require(not answer["patch"] and not answer["revisions"], "nonempty refusal")
    row.update(request_bytes=len(request.encode()), request_sha256=sha(request.encode()),
               answer_sha256=digest(answer), status=answer["status"], reason=answer.get("reason"),
               trials=answer.get("trials", 0), patch_sha256=sha(answer["patch"].encode()) if answer["patch"] else None)
    return row, answer, files


def collect(editor, root, output):
    selected = json.loads(REVIEW.read_bytes())["selected"]
    require(not output.exists(), "use a new output file")
    folder = output.with_suffix(".private")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    binary = sha(editor.read_bytes())
    results = {}
    for project, spec in selected.items():
        row, answer, _ = attempt(editor, root, project, spec)
        write(folder / (project + ".json"), answer)
        results[project] = row
        print(project, row["status"], row["reason"], row["trials"], flush=True)
    require(sha(editor.read_bytes()) == binary, "editor changed during the requests")
    return write(output, dict(schema="ocelot.transfer.supervision.v1", engine_sha256=binary,
                              review_sha256=sha(REVIEW.read_bytes()), results=results))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--editor", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.editor.resolve(strict=True), args.siblings, args.output))


if __name__ == "__main__":
    main()
