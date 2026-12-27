"""Recheck all opened examples, then answer two saved questions from inspected references."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from . import supervision, worked, worked_grade as grade
from .inputs import digest, version

GRADES = {
    "development": "319cb29e5419b086198cb41bcf8e4d4240bfa442f2fa7f6322bf219fc48cee2c",
    "review": "6d9922f8ca8d115ae713328c9b3891994c496aa683a6b20cded302a13cb26bdb",
}
ANSWERS = {
    "0b8579ec95d71b4253c91c68c1d4792c359bf484": "In matching lists at 4 matches.",
    "fb7692a195fe04c00e2f74be8365dfae6ebb1878": "In functions matching missing.",
}


def clarify(repo, row, case, answer):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--json", "--root", str(repo),
               "--file", case["path"], "--revision", row["parent"]]
    prior = "In " + case["path"]
    example = worked.instruction(case)
    corpus = corpus_id({case["path"]: case["source"]})

    def invoke(status, *args):
        result = subprocess.run([*command, *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=90)
        require(result.returncode == status, "unexpected CLI exit")
        reply = json.loads(result.stdout)
        require(reply["commit"] == row["parent"] and reply["corpus_sha256"] == corpus, "wrong snapshot")
        return reply

    with tempfile.TemporaryDirectory() as scratch:
        original, updated = Path(scratch) / "first", Path(scratch) / "confirmed"
        first = invoke(2, "--ticket", "Repeat this example in the same file.", "--instruction", prior,
                       "--instruction", example, "--save-session", original)
        saved = original.read_bytes()
        suffix = answer[:-1].lower()
        require(first["status"] == "needs_clarification" and not first["patch"] and suffix in first["reason"],
                "expected a question about the edit scope")
        result = invoke(0, "--load-session", original, "--save-session", updated, "--prepend",
                        "--clarify", str(first["request_id"]), "--instruction", answer)
        plan = f"{prior}\n{example[:-1]} {suffix}."
        require(updated.is_file() and original.read_bytes() == saved and result["instructions"] == plan
                and result["clarifies"] == first["request_id"] != result["request_id"], "changed session or plan")
    revised = grade.applied(coding._ENGINE, case, result, plan=plan)
    require(revised and sha(revised.encode()) == row["reference_sha256"], "guided edit differs from Git")
    lines = [i for i, (a, b) in enumerate(zip(case["source"].split("\n"), revised.split("\n"), strict=True), 1)
             if a != b]
    return dict(answer=answer, answer_bytes=len(answer.encode()), example_bytes=len(example.encode()),
                lines=lines, production_sha256=row["reference_sha256"], patch_sha256=sha(result["patch"].encode()),
                corpus_sha256=corpus, second_pass="already_satisfied")


def recheck(selection, siblings, output):
    require(not output.exists(), "use a new output")
    binary = sha(coding._ENGINE.read_bytes())
    results, answers = {}, {}
    for part, checksum in GRADES.items():
        raw = (supervision.REPORTS / "worked" / f"{part}-grade.json").read_bytes()
        require(sha(raw) == checksum, "changed first grades")
        records, withdrawn = [], []
        for (project, row, case), old in zip(worked.inputs(selection, part), json.loads(raw)["cases"], strict=True):
            repo = siblings / project
            require(project == old["project"] and row["id"] == old["id"], "changed selection order")
            reply = worked.run(coding._ENGINE, case)
            require(reply["status"] in ("proposed", "needs_clarification"), "editor failed")
            revised = grade.applied(coding._ENGINE, case, reply)
            target = version(repo, row["id"], row["path"])
            require(sha(target.encode()) == row["reference_sha256"], "different reference")
            production = sha(revised.encode()) if revised is not None else None
            current = grade.compare(case, target, revised)
            if old["editor"]["grade"] == "wrong":
                require(revised is None, "wrong edit was not withdrawn")
                withdrawn.append(row["id"])
            else:
                require(current == old["editor"] and production == old["production_sha256"], "other edit changed")
            records.append(dict(id=row["id"], editor=current, production_sha256=production))
            if row["id"] in ANSWERS:
                require(revised is None, "scope should require confirmation")
                answers[row["id"]] = clarify(repo, row, case, ANSWERS[row["id"]])
        results[part] = dict(original_sha256=checksum, cases_sha256=digest(records),
                             withdrawn=withdrawn, totals=grade.totals(records, "editor"))
        print(part, results[part]["totals"])
    require(answers.keys() == ANSWERS.keys() and sha(coding._ENGINE.read_bytes()) == binary,
            "incomplete recheck or changed editor")
    return write(output, dict(schema="ocelot.transfer.worked_followup.v1", selection_sha256=worked.SELECTION,
                              engine_sha256=binary, replay=results, after_inspection=answers))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("selection", "siblings", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(recheck(args.selection, args.siblings, args.output))
