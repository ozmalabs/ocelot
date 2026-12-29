"""Freeze one editor's first answers. No editor gets the reference or private tests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
import json
from pathlib import Path
import re
import subprocess
import time

from domains import repository_coding
from domains.repository_checks import RUNNER, SUITE_RUNNER, CONDITION_RUNNER, sha
from domains.repository_pytest import ENTRY
from ..repair.fixtures import write
from ..run import require
from . import cases

SELECTION = "ae615c17de5792d7349ae45820d7076648b66e26a8e1ebc1c15cf126b146bdc7"
LARGE = "def0cfc62783af6df3e0eeaaa1c3a22d3e3f20faa44aa6b4408ad83e2a1613c0"
CROSS = "677addeb53594841d4d653e61c992eca25e186b544e8ba276ee759ce8e5f0cd3"
GENERAL = "1011fe8435c5c922e4fdfbefd885a1b2e68d5aa6f43a45f8efe67ebe3419e987"
COLLECTIONS = "46062f8b8c6b2bdfa302ee205e89666575599853a298d30caefc42a31606ab97"
CALIBRATION = "0b7ae43d515e19c74ee5373b3517489ee4562b7401c8f9dcfc877030cab02cf5"
BUDGET = 128
SECONDS = 300
MODES = {"baseline": ("ticket", "public"), "revised": ("ticket", "public", "conditions")}
STUDIES = {**MODES, "order": ("public", "failures_first"), "records": ("public", "records"),
           "assertions": ("public", "assertions")}


def selection(path, calibration):
    raw = path.read_bytes()
    digest = sha(raw)
    require(digest in ({CALIBRATION} if calibration else {SELECTION, LARGE, CROSS, GENERAL, COLLECTIONS}),
            "expected a frozen selection")
    return json.loads(raw), digest


def runtime():
    return {f.name: sha(f.read_bytes()) for f in (RUNNER, SUITE_RUNNER, ENTRY, CONDITION_RUNNER)}


def load(libraries, row):
    case = cases.load(libraries, row)
    require(all(row[k] == v for k, v in case.identity(row["public"]).items()), "case inputs changed")
    return case


def attempt(editor, case, public, mode):
    suite = None
    start = time.monotonic()
    try:
        if mode == "ticket":
            observer = nullcontext()
        elif mode in ("failures_first", "records", "assertions"):
            observer = case.observer(public, **{mode: True})
        else:
            observer = case.observer(public, conditions=mode == "conditions")
        with observer as checks:
            if checks:
                suite = checks.suite_sha256
            result = repository_coding._repair(editor, case.ticket, case.files, checks=checks,
                                               budget=BUDGET, timeout=SECONDS)
    except (TimeoutError, subprocess.TimeoutExpired):
        result = {"status": "timeout"}
    except (OSError, ValueError) as exc:
        result = {"status": "setup_or_editor_error", "error": str(exc)[:256]}
    elapsed = round(1000 * (time.monotonic() - start))
    if elapsed > SECONDS * 1000:
        result = {"status": "timeout"}
    return dict(milliseconds=elapsed, answer=result, suite_sha256=suite)


def confirmed_order(answer, suite):
    """The reordered parent and confirmation must refer to the released revision."""
    graph = answer["native_graph"]
    sample, = [n for n in graph["nodes"] if n["type"] == "CodeFailureOrder"]
    revision, = answer["revisions"]
    facts = sample["attrs"]
    require(answer["trials"] >= 3 and facts["status"] == "repeated"
            and facts["suite_sha256"] == suite and facts["parent_sha256"] == answer["corpus_sha256"]
            and re.fullmatch(r"[0-9a-f]{64}", facts["order_sha256"]), "missing repeat of the parent")
    checks = {n["id"] for n in graph["nodes"] if n["type"] == "CodeRepairObservation"
              and n["attrs"]["phase"] == "confirmation" and n["attrs"]["status"] == "improved"
              and n["attrs"]["suite_sha256"] == suite and n["attrs"]["sha256"] == revision["after"]}
    require(any(e["type"] == "repeats_order" and e["src"] in checks and e["tgt"] == sample["id"]
                for e in graph["edges"]), "missing confirmation in the second order")


def confirmed_assertions(answer, suite, digest):
    """A protocol change must exercise its example lines on the released overlay."""
    graph = answer["native_graph"]
    if not any(n["type"] == "CodeProtocolContract" for n in graph["nodes"]):
        return  # Ordinary repair can also run with this option.
    nodes = {n["id"]: n for n in graph["nodes"]}

    def targets(source, relation):
        return {e["tgt"] for e in graph["edges"] if e["src"] == source and e["type"] == relation}

    def unique(kind):
        ids = [i for i, n in nodes.items() if n["type"] == kind]
        require(len(ids) == 1, f"expected one {kind}")
        return ids[0]

    revision, = answer["revisions"]
    proof = unique("CodeProtocolContract")
    entry = unique("CodeProtocolExecution")
    proposal = unique("CodeProposal")
    require(nodes[proof]["attrs"]["assertions_sha256"] == digest and targets(entry, "implements_protocol") == {proof},
            "trial used different protocol examples")
    results = targets(proposal, "public_observation")
    require(len(results) == 2 and {nodes[i]["attrs"]["phase"] for i in results} == {"candidate", "confirmation"},
            "expected two protocol observations")
    for i in results:
        seen = nodes[i]["attrs"]
        require(nodes[i]["type"] == "CodeRepairObservation" and seen["status"] == "improved"
                and seen["suite_sha256"] == suite and seen["sha256"] == revision["after"],
                "wrong protocol observation")
    trial, = [i for i in results if nodes[i]["attrs"]["phase"] == "candidate"]
    examples = {i for i, n in nodes.items() if n["type"] == "CodeProtocolExample"}
    require(examples and targets(proof, "supported_by_assertion") == examples
            and targets(trial, "executes_method") == {entry} and targets(trial, "reaches_assertion") == examples
            and {nodes[i]["attrs"]["passed"] for i in examples} == {"true", "false"}
            and all(len(targets(i, "in_check")) == 1 for i in examples), "missing assertion coverage")


def check(record, row, mode, role):
    require(record["id"] == row["id"] and record["mode"] == mode and record["role"] == role,
            "unexpected submission")
    for k in ("corpus_sha256", "ticket_sha256", "public_sha256"):
        require(record[k] == row[k], "wrong input binding")
    answer = record["answer"]
    if answer["status"] in ("timeout", "setup_or_editor_error"):
        require(not answer.get("patch") and not answer.get("revisions"), "unexpected error output")
        return
    require(answer["engine"] == "ocelot:code/1" and answer["corpus_sha256"] == row["corpus_sha256"]
            and 0 <= answer["trials"] <= BUDGET and record["milliseconds"] <= SECONDS * 1000,
            "invalid response")
    goals = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeRepairGoal"]
    goal, = goals
    require(goal["suite_sha256"] == (record["suite_sha256"] or "")
            and (mode == "conditions") == (goal.get("conditions") == "observed"), "different observation channel")
    require((mode == "failures_first") == (goal.get("order") == "failures_first"), "different test order")
    for option in ("records", "assertions"):
        require(goal.get(option + "_sha256") == (row["public_sha256"] if mode == option else None),
                "examples must be exactly the reduced public test source")
    require((mode == "ticket") == (record["suite_sha256"] is None)
            and int(goal["budget"]) == (0 if mode == "ticket" else BUDGET), "wrong budget")
    if mode == "ticket":
        require(answer["trials"] == 0, "a ticket must not run checks")
    elif answer["status"] == "proposed":
        require(answer["trials"] >= 2 and answer["public_checks"] == "improved_twice",
                "missing confirmation")
        if mode == "failures_first":
            confirmed_order(answer, record["suite_sha256"])
        if mode == "assertions":
            confirmed_assertions(answer, record["suite_sha256"], row["public_sha256"])


def collect(libraries, path, calibration, editor, revision, role, output, jobs):
    require(re.fullmatch(r"[0-9a-f]{40}", revision) and (role != "baseline" or revision == cases.BASE),
            "specify the complete editor revision")
    data, key = selection(path, calibration)
    require(role != "order" or key in (GENERAL, CROSS, LARGE), "reordering requires batched pytest cases")
    digest = sha(editor.read_bytes())
    require(not output.exists(), "choose a new output file")
    directory = output.with_suffix(".private")
    directory.mkdir(mode=0o700)
    runners = runtime()

    def freeze(row):
        case = load(libraries, row)
        public = case.public(row["public"])
        attempts = {}
        for mode in STUDIES[role]:
            record = dict(id=row["id"], role=role, mode=mode,
                          **{k: row[k] for k in ("corpus_sha256", "ticket_sha256", "public_sha256")},
                          **attempt(editor, case, public, mode))
            check(record, row, mode, role)
            attempts[mode] = write(directory / f"{row['id']}.{mode}.json", record)
        return dict(id=row["id"], attempts=attempts)

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        submissions = list(pool.map(freeze, data["cases"]))
    require(sha(editor.read_bytes()) == digest and runners == runtime(), "editor or observer changed")
    return write(output, dict(schema="ocelot.behaviour.submissions.v1", selection_sha256=key,
                              revision=revision, role=role, editor_sha256=digest, runtime=runners,
                              budget=BUDGET, seconds=SECONDS, submissions=submissions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libraries", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--editor", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--role", choices=STUDIES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--jobs", type=int, choices=[1, 2, 3, 4], default=1)
    parser.add_argument("--calibration", action="store_true")
    args = parser.parse_args()
    print(collect(args.libraries, args.selection, args.calibration, args.editor.resolve(strict=True),
                  args.revision, args.role, args.output, args.jobs))


if __name__ == "__main__":
    main()
