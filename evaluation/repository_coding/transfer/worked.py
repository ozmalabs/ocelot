"""Seal worked-line edits from private inputs, without opening Git or the target lines."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from .inputs import digest

SELECTION = "934d1fade4ce37274ab870dd2a4eddb7c53aaba2a2a3390c5fa14cf8d72a5183"
CONTROLS = "579ae0d01a8a8f7ae2c12e0dbc0e50a7e27fd99bccd5271d46df7c893bb1245c"
REVISION = "a908f3c0decb2372507b302c9423f404963bde50"
PARTS = ("development", "review")
SECONDS = 30


def inputs(selection, part):
    data = selection.read_bytes()
    expected = CONTROLS if part == "controls" else SELECTION
    require(sha(data) == expected and part in (*PARTS, "controls"), "use the frozen selection and a named partition")
    for project, results in json.loads(data)["projects"].items():
        for row in results[part]:
            raw = (selection.with_suffix(".private") / (row["id"] + ".json")).read_bytes()
            require(sha(raw) == row["input_sha256"], "changed example")
            case = json.loads(raw)
            require(set(case) == {"line", "old", "new", "path", "source"}
                    and row["path"] == case["path"] and row["source_sha256"] == sha(case["source"].encode())
                    and row["pair_sha256"] == digest([case["old"], case["new"]]), "unbound example")
            yield project, row, case


def instruction(case):
    return f'Repeat line {case["line"]} from `{case["old"]}` to `{case["new"]}`.'


def run(editor, case, *, plan=None):
    request = {"instructions": instruction(case) if plan is None else plan,
               "sources": [{"path": case["path"], "text": case["source"]}]}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            process = subprocess.run([editor], input=json.dumps(request, ensure_ascii=False).encode(),
                                     cwd=tmp, capture_output=True, timeout=SECONDS)
        except subprocess.TimeoutExpired:
            return {"status": "timeout"}
        if process.returncode:
            return {"status": "error", "exit_code": process.returncode, "stderr_sha256": sha(process.stderr)}
        answer = json.loads(process.stdout)
        require(answer["engine"] == "ocelot:code/1", "unrecognized editor")
        return answer


def submit(selection, part, editor, output):
    require(not output.exists(), "use a fresh output")
    binary = sha(editor.read_bytes())
    folder = output.with_suffix(".private")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = []
    for project, row, case in inputs(selection, part):
        result = run(editor, case)
        answer = write(folder / (row["id"] + ".json"), result)
        rows.append(dict(id=row["id"], input_sha256=row["input_sha256"], answer_sha256=answer,
                         status=result["status"], instruction_bytes=len(instruction(case).encode())))
    require(sha(editor.read_bytes()) == binary and rows, "empty sample or editor changed")
    totals = dict(Counter(r["status"] for r in rows))
    print(part, len(rows), totals)
    return write(output, dict(schema="ocelot.transfer.worked.v1", selection_sha256=SELECTION, part=part,
                              engine_sha256=binary, seconds=SECONDS, cases=rows, totals=totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--part", choices=PARTS, required=True)
    parser.add_argument("--editor", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(submit(args.selection, args.part, args.editor.resolve(strict=True), args.output))
