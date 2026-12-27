"""Measure full-file observation and verify a saved SDK proposal in a new process."""
import argparse
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

from domains import repository_coding as coding
from domains.repository_checks import RUNNER, SUITE_RUNNER, corpus_id, sha, suite_checks, unittest_checks
from ..repair.fixtures import write
from ..run import require
from . import grade, supervision, updates
from .inputs import digest, git, methods, version


# A parent inside the same bubblewrap namespace can account for the guest
# even when the kernel ends its run. The outer bwrap process cannot.
TIMER = """
import json, resource, subprocess, sys
status = subprocess.call(sys.argv[1:])
usage = resource.getrusage(resource.RUSAGE_CHILDREN)
print(json.dumps([status, usage.ru_utime + usage.ru_stime]), file=sys.stderr)
"""


def profile(observer, trace, names):
    """Use the real command with a timing parent only for the separate cost comparison."""
    sample = {}

    def timed(command, revision):
        require(revision is None, "profile only the original")
        start = command.index("/usr/bin/python3")
        instrumented = command[:start] + ["/usr/bin/python3", "-IBS", "-c", TIMER] + command[start:]
        when = time.monotonic()
        proc = subprocess.run(instrumented, capture_output=True, stdin=subprocess.DEVNULL, timeout=8, check=True)
        sample["wall_ms"] = round(1000 * (time.monotonic() - when))
        status, cpu = json.loads(proc.stderr.splitlines()[-1])
        sample["cpu_ms"] = round(1000 * cpu)
        if status == -signal.SIGXCPU:
            sample["status"] = "SIGXCPU"
        else:
            require(status == 0, "guest did not run")
            data = json.loads(proc.stdout)
            require(sorted(data["passed"] + data["failed"]) == sorted(names)
                    and data["failed"] == supervision.PUBLIC[:1], "changed measured outcomes")
            sample["status"] = "complete"
            sample["traced"] = len({t["check"] for t in data["traces"] if t["path"] not in observer.extra})
        return {"invalid": "separate measurement"}

    with patch.object(observer, "guest", timed):
        observer.measure(trace=trace)
    return sample


def compare(files, tests, names):
    with unittest_checks(files, names, test_files=tests, python_root="python") as named, \
            suite_checks(files, tests, python_root="python") as modules:
        modes = [("named", named, False), ("named_trace", named, True),
                 ("modules", modules, False), ("modules_trace", modules, True)]
        results = {label: [] for label, _, _ in modes}
        for i in range(3):
            for label, checks, trace in modes[i:] + modes[:i]:
                row = profile(checks, trace, names)
                results[label].append(row)
                print(label, row, flush=True)
        return dict(samples=results, named_sha256=named.suite_sha256, modules_sha256=modules.suite_sha256)


def cli(repo, tests, flag, *args):
    paths = [arg for path in tests for arg in (flag, str(path))]
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo), "--python-root",
               "python", *paths, *args]
    run = subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=300)
    return json.loads(run.stdout)


def exercise(repo, spec, files, tests, names, ticket, folder, suite):
    saved, answer_file, verified = (folder / k for k in ("saved", "proposal.json", "verified"))
    answer = cli(repo, tests, "--repair-suite", "--ticket", ticket, "--revision", spec["parent"],
                 "--repair", "--trial-budget", str(supervision.LIMIT), "--json", "--save-session", str(saved))
    pre = sha(saved.read_bytes())
    revision = grade.patch(files, answer)
    path, = spec["source"]
    require(answer["commit"] == spec["parent"] and answer["corpus_sha256"] == corpus_id(files)
            and revision["path"] == path and revision["updated"] == version(repo, spec["id"], path),
            "production bytes did not match")
    trials = [node["attrs"] for node in answer["native_graph"]["nodes"] if node["type"] == "CodeRepairObservation"]
    require(len(trials) == 1 + answer["trials"] and all(
        int(t["passed"]) + int(t["failed"]) == len(names) and t["suite_sha256"] == suite for t in trials),
        "incomplete or changed trial suite")
    write(answer_file, answer)
    report = cli(repo, tests, "--verify-suite", "--load-session", str(saved), "--record-checks",
                 str(answer["request_id"]), "--proposal-json", str(answer_file), "--save-session", str(verified))
    require(report["commit"] == spec["parent"] and verified.is_file() and sha(saved.read_bytes()) == pre,
            "verification lost the original")
    parent, candidate = (report["observations"][k] for k in ("parent", "candidate"))
    require(sorted(parent["passed"] + parent["failed"]) == sorted(names)
            and parent["failed"] == supervision.PUBLIC[:1] and sorted(candidate["passed"]) == sorted(names)
            and not candidate["failed"] and report["status"] == "improved", "unexpected verification")
    return dict(patch_sha256=sha(answer["patch"].encode()), production_sha256=revision["after"],
                production_matches=True, public_checks=answer["public_checks"], trials=answer["trials"],
                runs=[{k: t[k] for k in ("phase", "status", "passed", "failed")} for t in trials],
                verification=dict(suite_sha256=parent["suite_sha256"], fixed=report["fixed"],
                                  preserved=report["preserved"], regressed=report["regressed"], unseen=0))


def collect(repo, output):
    require(not output.exists(), "use a new file")
    spec = json.loads(supervision.REVIEW.read_bytes())["selected"]["ozma-sdk"]
    require(git(repo, "rev-parse", spec["id"] + "^").strip() == spec["parent"], "unexpected parent")
    ticket = updates.subject(repo, spec["id"])
    files = updates.snapshot(repo, spec)
    binary = sha(coding._ENGINE.read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tests = supervision.sdk_files(repo, spec, folder)
        names = [m for f in tests for m in methods(f.name, f.read_text(encoding="utf-8"))]
        require(len(names) == 22, "unexpected upstream inventory")
        cost = compare(files, tests, names)
        result = exercise(repo, spec, files, tests, names, ticket, folder, cost["modules_sha256"])
        require(sha(coding._ENGINE.read_bytes()) == binary, "changed editor")
        return write(output, dict(
            schema="ocelot.transfer.modules.v1", engine_sha256=binary, parent=spec["parent"], revision=spec["id"],
            guest_python=subprocess.check_output(["/usr/bin/python3", "-IBS", "-V"], text=True).strip(),
            observers={f.name: sha(f.read_bytes()) for f in (RUNNER, SUITE_RUNNER)},
            ticket_sha256=sha(ticket.encode()), ticket_bytes=len(ticket.encode()), budget=supervision.LIMIT,
            corpus_sha256=corpus_id(files), files=len(files), methods=len(names), methods_sha256=digest(names),
            supplied=[dict(name=f.name, sha256=sha(f.read_bytes())) for f in tests], cost=cost, result=result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(collect(args.sdk, args.output))
