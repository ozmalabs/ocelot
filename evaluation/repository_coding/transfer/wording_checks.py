"""Replay a supplied wording change and test each caller separately."""
import argparse
import json
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import boundary_checks, grade, method_checks, next_files, sibling_history as history, sibling_runs as runs
from .inputs import version

REVISION = "249180a552e47b3067cfd30db8fda94687b3a499"
PLAN = Path(__file__).with_name("outcome-help.json")
PLAN_SHA = "a4e7eff28177cd1e10bfe4958a9b4d3fd8783362f5f819fc5e975ec33a741d95"
EXTRA = "test_wording.py"
REVIEW = """import argparse
import pytest

from ozagia import outcomes_cli


def parsers():
    parent = argparse.ArgumentParser(prog="test")
    commands = parent.add_subparsers()
    outcomes_cli.add_parser(commands)
    return parent, commands.choices["outcomes"]


def test_listing():
    parent, _ = parsers()
    assert "inspect durable outcomes or submit a host-authorized effect" in " ".join(parent.format_help().split())


def test_subcommand():
    _, child = parsers()
    expected = ("Inspect the durable outcome journal. The explicit effect action "
                "submits one host-authorized file edit.")
    assert child.description == expected
    assert expected in " ".join(child.format_help().split())


def test_standalone(capsys):
    with pytest.raises(SystemExit) as stop:
        outcomes_cli.main(["--help"])
    assert stop.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert "Inspect durable outcomes or submit one explicit host-authorized effect." in text


def test_existing_commands():
    _, child = parsers()
    assert "{show,list,events,effect}" in child.format_usage()


def test_unchanged_action_line():
    _, child = parsers()
    assert "apply one exact edit through a host-issued capability" in " ".join(child.format_help().split())
"""
ROUTES = ("listing", "subcommand", "standalone")


def omissions(ticket, files, row, tests, mode, root, upstream, extra, plan):
    """Reissue a shorter request for each route. Never hand-edit the resulting diff."""
    variants = {}
    with history.observe(files, tests | {EXTRA: REVIEW}, mode, root) as checks:
        for index, name in enumerate(ROUTES, start=1):
            steps = [step for i, step in enumerate(plan["steps"]) if i != index]
            partial = coding.plan_text(dict(lessons={}, steps=steps))
            reply = coding.discover(ticket, files, instructions=partial)
            change = grade.patch(files, reply)
            require(change and change["path"] == row["source"] and change["after"] != row["reference_sha256"],
                    "omission must change the proposed diff")
            result = history.results(checks.measure(change))
            require(result.keys() == upstream.keys() | extra.keys(), "unexpected checks")
            missed = sorted(k for k in extra if not result[k])
            require(missed == [f"{EXTRA}::test_{name}"], "failed to isolate missing help surface")
            variants[name] = dict(upstream_passed=sum(result[k] for k in upstream), failed_extra=missed,
                                  production_sha256=change["after"], instruction_bytes=len(partial.encode()))
    return variants


def proof(reply, ticket, guidance):
    nodes = reply["native_graph"]["nodes"]
    search, = [n["attrs"] for n in nodes if n["type"] == "CodeRepositorySearch"]
    require(search["ticket"] == ticket and search["guidance"] == guidance
            and reply["instructions"] == guidance, "unexpected guidance")
    calls = [n["attrs"] for n in nodes if n["type"] == "CodeCallText"]
    require(len(calls) == 6, "expected three calls and three rechecks")
    routes = {}
    for name, before, after in zip(ROUTES, calls[:3], calls[3:], strict=True):
        require(all(before[k] == after[k] for k in ("callee", "function", "keyword", "requested_sha256"))
                and before["status"] == "replace" and after["status"] == "satisfied"
                and before["value_sha256"] != after["value_sha256"] == after["requested_sha256"],
                "literal binding changed")
        routes[name] = dict(before=before, after=after)
    return routes


def exercise(siblings, row, folder, plan):
    repo = siblings / row["project"]
    ticket, files, (_, tests, mode, root) = runs.load(siblings, row)
    guidance = coding.plan_text(plan)
    saved = folder / "original"
    reply = method_checks.cli(repo, "--revision", row["parent"], "--ticket", ticket, "--plan", str(PLAN),
                              "--save-session", str(saved), "--json")
    require(reply["commit"] == row["parent"] and reply["files"] == row["files"]
            and reply["corpus_sha256"] == row["corpus_sha256"], "corpus changed")
    revision = grade.patch(files, reply)
    require(revision and revision["path"] == row["source"] and revision["after"] == row["reference_sha256"]
            and revision["updated"] == version(repo, row["id"], row["source"]), "wrong production diff")
    evidence = proof(reply, ticket, guidance)
    again = coding.discover(ticket, files | {row["source"]: revision["updated"]}, instructions=guidance)
    require(again["status"] == "already_satisfied" and not again["patch"]
            and all(r["before"] == r["after"] for r in again["revisions"]), "second edit")
    initial = sha(saved.read_bytes())
    upstream, verified = method_checks.recheck(repo, row, folder, saved, reply)
    extra = method_checks.supplemental(folder, saved, row, files, tests, reply, upstream, EXTRA, REVIEW)
    require(initial == sha(saved.read_bytes()) and len(extra["parent"]) == 5
            and sum(extra["parent"].values()) == 2, "unexpected extra results")
    variants = omissions(ticket, files, row, tests, mode, root, upstream, extra["parent"], plan)
    added = [line[1:] for line in reply["patch"].splitlines(keepends=True)[2:] if line.startswith("+")]
    return dict(id=row["id"], parent=row["parent"], files=row["files"], corpus_sha256=row["corpus_sha256"],
                ticket_bytes=len(ticket.encode()), ticket_sha256=row["ticket_sha256"],
                instruction_bytes=len(guidance.encode()), instruction_sha256=sha(guidance.encode()),
                wording_bytes=sum(len(s.split('"')[1].encode()) for s in plan["steps"][1:]),
                added_bytes=len("".join(added).encode()), repeat=again["status"],
                production_sha256=revision["after"], patch_sha256=sha(reply["patch"].encode()),
                proof=evidence, verification=verified, extra=extra, omissions=variants)


def repeat(siblings, selection, output):
    require(not output.exists() and sha(selection.read_bytes()) == boundary_checks.SELECTION
            and sha(PLAN.read_bytes()) == PLAN_SHA, "use a fresh output and frozen inputs")
    binary = sha(coding._ENGINE.read_bytes())
    row, = [r for r in next_files.cases(selection) if r["id"] == REVISION]
    with tempfile.TemporaryDirectory() as tmp:
        result = exercise(siblings, row, Path(tmp), json.loads(PLAN.read_bytes()))
    require(sha(coding._ENGINE.read_bytes()) == binary, "engine changed")
    return write(output, dict(schema="ocelot.next_files.wording.v1", engine_sha256=binary, plan_sha256=PLAN_SHA,
                              selection_sha256=boundary_checks.SELECTION, inspected=True, **result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(repeat(args.siblings, args.selection, args.output))
