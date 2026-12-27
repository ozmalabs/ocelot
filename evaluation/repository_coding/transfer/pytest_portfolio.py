"""Use Ozagia's original pytest file and recheck a saved proposal with separate graph cases."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..run import require
from . import grade, portfolio as case
from .inputs import git, methods, version


def cli(repo, *args):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--root", str(repo), "--python-root", "src", *args]
    proc = subprocess.run(command, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=300)
    return json.loads(proc.stdout)


def exercise(repo, output):
    require(not output.exists(), "use a fresh path")
    require(git(repo, "rev-parse", case.REVISION + "^").strip() == case.PARENT, "unexpected parent")
    binary = sha(coding._ENGINE.read_bytes())
    ticket = git(repo, "log", "-1", "--format=%s", case.REVISION).strip()
    _, files, _ = read_commit(repo, case.PARENT, include_html=True)
    plain = coding.repair(ticket, files)
    require(not grade.patch(files, plain), "ticket-only result changed")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        tests = folder / Path(case.TESTS).name
        tests.write_bytes(version(repo, case.REVISION, case.TESTS).encode())
        saved = folder / "proposed"
        response = cli(repo, "--ticket", ticket, "--revision", case.PARENT, "--repair", "--trial-budget",
                       str(case.BUDGET), "--repair-pytest", str(tests), "--json", "--save-session", str(saved))
        require(response["commit"] == case.PARENT and response["corpus_sha256"] == corpus_id(files),
                "wrong source inventory")
        change = grade.patch(files, response)
        require(change["path"] == case.TARGET and change["updated"] == version(repo, case.REVISION, case.TARGET),
                "production change did not match")
        proposal = folder / "answer.json"
        write(proposal, response)
        initial = sha(saved.read_bytes())

        def review(flag, path, label):
            target = folder / label
            report = cli(repo, "--load-session", str(saved), "--record-checks", str(response["request_id"]),
                         "--proposal-json", str(proposal), flag, str(path), "--save-session", str(target))
            require(initial == sha(saved.read_bytes()) and target.is_file(), "verification lost the original")
            before, after = (report["observations"][k] for k in ("parent", "candidate"))
            require(not after["failed"] and report["status"] == "improved"
                    and sorted(before["passed"] + before["failed"]) == sorted(after["passed"]),
                    "incomplete verification")
            return dict(suite_sha256=before["suite_sha256"], methods=len(after["passed"]),
                        fixed=report["fixed"], preserved=report["preserved"], regressed=report["regressed"])

        original = review("--verify-pytest", tests, "repeat")
        require(original["methods"] == 15 and original["fixed"] == [tests.name + "::" + case.UPSTREAM[-1]],
                "unexpected pytest result")
        # Keep only the two existing synthetic graph checks. None of the
        # wrappers for upstream functions is needed with the pytest runner.
        more = folder / "graph_checks.py"
        boundary = "\n    def " + case.UPSTREAM[0] + "("
        independent, _ = case.HARNESS.split(boundary, 1)
        more.write_text("from ozagia.core import portfolio\n" + independent)
        ids = methods(more.name, more.read_text())
        extra = review("--verify-suite", more, "extra")
        require(extra["methods"] == len(ids) == 2 and extra["fixed"] == ["graph_checks.Review.test_rings"],
                "unexpected extra controls")
        trials = [n["attrs"] for n in response["native_graph"]["nodes"] if n["type"] == "CodeRepairObservation"]
        require(len(trials) == response["trials"] + 1 and len({r["suite_sha256"] for r in trials}) == 1
                and all(int(r["passed"]) + int(r["failed"]) == 15 for r in trials), "incomplete search")
        require(sha(coding._ENGINE.read_bytes()) == binary, "changed editor")
        return write(output, dict(
            schema="ocelot.transfer.pytest_portfolio.v1", engine_sha256=binary, parent=case.PARENT,
            revision=case.REVISION, source=case.TARGET, tests=case.TESTS, test_sha256=sha(tests.read_bytes()),
            controls_sha256=sha(more.read_bytes()), ticket=ticket, files=len(files), corpus_sha256=corpus_id(files),
            ticket_only=plain["status"], public_checks=response["public_checks"], budget=case.BUDGET,
            suite_sha256=trials[0]["suite_sha256"], trials=response["trials"], matches=True,
            runs=[{k: t[k] for k in ("phase", "status", "passed", "failed")} for t in trials],
            patch_sha256=sha(response["patch"].encode()), production_sha256=change["after"],
            verification=original, extra=extra))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ozagia", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(exercise(args.ozagia, args.output))
