"""Post-score development. Measure explicit scope and binding hints against each held-out hunk."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from evaluation.repository_coding.pilot.score_transfer import SEALED, sites, target
from evaluation.repository_coding.pilot.transfer import instructions
from evaluation.repository_coding.run import digest, git, require

EDITOR = "cf41eed61ccd0254a3e9242450ddecf34bb5b024"
# Exposed only in the named-function condition. An enclosing name is
# insufficient to disambiguate two occurrences inside that same function.
FUNCTIONS = {
    "05d83dcc": "reject_privileged_inherited_token_with_observer",
    "34e79b06": "reject_privileged_inherited_token",
    "380ff7d2": "rejection_is_secret_free_and_unconfirmed_control_is_unknown",
    "cf96ff30": "test_incremental_sync_uses_overlap_watermark_and_never_stales_absent_items",
    "9b26b362": "queue_source_pcm",
    "1cf45504": "test_query_type",
    "faf17212": "read_duty_percent",
    "e7cdf6ae": "_commands",
}


def attempt(path, text, command, expected):
    result = coding.propose(command, {path: text})
    row = {"status": result["status"], "reason": result.get("reason"),
           "last_step": command.splitlines()[-1], "instruction_bytes": len(command.encode()),
           "exact": False}
    if result["patch"]:
        revision, = result["revisions"]
        updated = revision["updated"]
        repeat = coding.propose(command, {path: updated})
        row.update(exact=updated.encode() == expected, output_sha256=digest(updated.encode()),
                   repeated=repeat["status"])
    return row, [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "BlockChoice"]


def trial(repo, trial):
    first, second, held = sites(repo, trial)
    file = held.path
    text = git(repo, "show", f"{trial['parent']}:{file}").decode()
    expected = target(repo, trial, held)
    prefix = trial["commit"][:8]
    command = instructions(first, second)
    base = command.removesuffix("Adapt edit.")
    named_step = f"Apply edit in {FUNCTIONS[prefix]}."
    row = {"repo": repo.name, "commit": trial["commit"], "target": held.key(),
           "input_sha256": digest(text.encode()), "expected_sha256": digest(expected)}
    row["unscoped"], offered = attempt(file, text, command, expected)
    row["named"], _ = attempt(file, text, base + named_step, expected)
    row["number_of_choices"] = len(offered)
    # Deliberately privileged intervention. An instructor points at the
    # original row. The editor supplied the textual operand selector.
    selected = [c for c in offered if int(c["line"]) == held.line]
    if len(selected) == 1:
        row["selected"], _ = attempt(file, text, base + selected[0]["instruction"], expected)
    if prefix == "9b26b362":
        # The hunk is a continuation of a condition. Give the older
        # expression operation an expression and declare both operands.
        pair = first.pair()
        old = pair["before"].removeprefix("|| ")
        new = pair["after"].removeprefix("|| ")
        quote = chr(96)
        cmd = (f"Teach edit from {quote}{old}{quote} to {quote}{new}{quote} "
               f"varying input and input_align.\n{named_step}")
        row["reframed"], _ = attempt(file, text, cmd, expected)
        row["reframed"]["instruction"] = cmd
    if file.endswith(".py"):
        try:
            compile(text, file, "exec", dont_inherit=True)
        except SyntaxError as exc:
            row["python_parent_error"] = {"kind": type(exc).__name__, "line": exc.lineno}
    return row


def run(siblings):
    for path in ("runners/coding", "domains/repository_coding.py"):
        require(not git(ROOT, "diff", EDITOR, "--", path), f"replay at {EDITOR}")
    batch = json.loads(SEALED.read_bytes())
    return {"schema": "ocelot.coding_transfer_hints.v1",
            "editor": EDITOR, "sealed_sha256": digest(SEALED.read_bytes()),
            "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "driver_sha256": digest(Path(__file__).read_bytes()),
            "scope": "Post-score repair. Supply a function, or select a suggested binding by "
                     "the known original line. Give one incomplete condition as an expression. "
                     "Success requires exact bytes outside and inside the target hunk.",
            "trials": [trial(siblings / name, item) for name, repo in batch["repositories"].items()
                       for item in repo["trials"]]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
