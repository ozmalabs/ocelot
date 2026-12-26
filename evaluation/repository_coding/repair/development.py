"""Replay either exposed sample against the unchanged control inventory."""
from concurrent.futures import ThreadPoolExecutor
from copy import copy
import json
from pathlib import Path

from domains.repository_checks import corpus_id

from . import countercheck
from .fixtures import checkout, public, sources, write
from .grade import grade_case
from .seal import BUDGET, TIMEOUT, attempt, pinned, reproduction, summarize
from .select_cases import sha

REPORTS = Path(__file__).resolve().parents[2] / "reports"
SAMPLES = {
    "ocelot_repair_20261227": ("regrade.json", countercheck.ISSUE),
    "ocelot_repair_followup_20261227": ("grade.json", countercheck.COMBINE),
}


def exposed(folder):
    inputs = list(public(folder))
    for group, (grade, extra) in SAMPLES.items():
        root = REPORTS / group
        if [row for row, _ in inputs] == json.loads((root / "selection.json").read_bytes())["cases"]:
            return inputs, (root / grade).read_bytes(), extra
    raise ValueError("development replay requires an exposed sample")


def verify_controls(before, after):
    for name in ("id", "fail_to_pass", "pass_to_pass", "controls_valid", "suite_sha256", "parent", "reference"):
        if before[name] != after[name]:
            raise ValueError(f"{after['id']} changed {name} in the development run")


def replay(args):
    inputs, history, extra = exposed(args.public)
    lookup = pinned(args.parquet, [r for r, _ in inputs])
    controls = {r["id"]: r for r in json.loads(history)["cases"]}
    config = dict(mode="exposed_development", editor_revision=args.revision,
                  editor_sha256=sha(args.editor.read_bytes()), seconds=TIMEOUT, trial_budget=BUDGET,
                  control_record_sha256=sha(history), extra_sha256=sha(countercheck.control(extra)[1].encode()))
    output = args.output
    scratch = output.with_name(output.name + ".private")
    scratch.mkdir(exist_ok=False, parents=True)
    workspace = copy(args)
    workspace.output = scratch

    def check(pair):
        row, issue = pair
        identity = row["id"]
        files = sources(args.repo, row["base"])
        case = lookup[identity]
        digest = corpus_id(files)
        ticket = {"ticket": attempt(args.editor, issue, files)}
        with reproduction(workspace, files, row, case) as suite:
            assisted = {"assisted": attempt(args.editor, issue, files, checks=suite)}
        record = grade_case(args, row, case, dict(corpus_sha256=digest, runs=ticket),
                            dict(corpus_sha256=digest, runs=assisted), scratch)
        verify_controls(controls[identity], record)
        submitted = {**ticket, **assisted}
        record["corpus_sha256"] = digest
        record["public_suite_sha256"] = suite.suite_sha256
        record["attempts"] = {k: summarize(v) for k, v in submitted.items()}
        record["answers_sha256"] = write(scratch / f"{identity}.answers.json", submitted)
        if identity == extra:
            revisions = {k: v["answer"]["revisions"][0] for k, v in submitted.items()
                         if v["answer"]["status"] == "proposed"}
            with checkout(args.repo, row["base"], scratch) as tree:
                record["extra"] = countercheck.exercise(files, case, tree, args.python, args.deps, revisions)
        print("Replayed", identity, flush=True)
        return record

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(check, inputs))
    if sha(args.editor.read_bytes()) != config["editor_sha256"]:
        raise ValueError("editor changed during replay")
    write(output, {"config": config, "cases": results})
