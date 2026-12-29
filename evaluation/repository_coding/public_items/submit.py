"""Bind two forms of instruction to the same inputs. Save first proposals before grading."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time

from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from . import cases

SELECTION = "2fcc4a444dc4b840508c255e21306cc0afbb82da6adad16016f6b290255ab35b"
SECONDS = 30
MODES = ("subject", "names")


def inputs(selection):
    raw = selection.read_bytes()
    require(sha(raw) == SELECTION, "expected the unopened Rust selection")
    data = json.loads(raw)
    for row in data["cases"]:
        payload = (selection.with_suffix(".private") / (row["id"] + ".json")).read_bytes()
        require(sha(payload) == row["input_sha256"], "changed editor inputs")
        case = json.loads(payload)
        require(corpus_id(case["sources"]) == row["corpus_sha256"]
                and sha(case["sources"][row["path"]].encode()) == row["source_sha256"],
                "wrong starting snapshot")
        yield row, case


def attempt(editor, files, ticket):
    request = dict(ticket=ticket, sources=[dict(path=p, text=text) for p, text in sorted(files.items())])
    start = time.monotonic()
    try:
        proc = subprocess.run([editor, "--discover"], input=json.dumps(request).encode(), timeout=SECONDS,
                              capture_output=True, check=True)
        result = json.loads(proc.stdout)
        require(result["engine"] == "ocelot:code/1" and result["corpus_sha256"] == corpus_id(files)
                and result["status"] in ("needs_clarification", "proposed", "already_satisfied"),
                "wrong response or corpus")
    except subprocess.TimeoutExpired:
        result = dict(status="timeout")
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, RuntimeError):
        result = dict(status="error")
    return dict(milliseconds=round(1000 * (time.monotonic() - start)), answer=result,
                instruction_bytes=len(ticket.encode()), ticket_sha256=sha(ticket.encode()))


def collect(selection, editor, revision, output):
    require(re.fullmatch("[a-f0-9]{40}", revision), "full editor revision required")
    binary = sha(editor.read_bytes())
    private = output.with_suffix(".private")
    private.mkdir(mode=0o700, exist_ok=False)
    receipts = []
    for row, case in inputs(selection):
        records = {mode: attempt(editor, case["sources"], case[mode]) for mode in MODES}
        item = dict(id=row["id"], input_sha256=row["input_sha256"], results=records)
        receipts.append(dict(id=row["id"], sha256=write(private / (row["id"] + ".json"), item)))
    require(binary == sha(editor.read_bytes()), "editor changed between requests")
    return write(output, dict(schema="ocelot.rust.exports.submissions.v1", revision=revision, editor_sha256=binary,
                              selection_sha256=SELECTION, seconds=SECONDS, receipts=receipts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("selection", "editor", "revision", "output"):
        parser.add_argument("--" + arg, required=True, type=str if arg == "revision" else Path)
    args = parser.parse_args()
    print(collect(args.selection, args.editor, args.revision, args.output))
