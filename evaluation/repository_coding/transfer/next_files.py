"""Continue the ordered sibling sample. Report familiar paths and other files separately."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from . import record_checks, sibling_history as history, sibling_runs as runs
from .inputs import digest, git

BASE = "b8b6038f7560d034ddc9273f0f7149d1004b8a3c"
PREVIOUS = history.ROOT / "evaluation/reports/ocelot_transfer_20261227/history/selection.json"
CONDITIONS = ("subject", "files", "records")
LIMITS = {"same": 3, "other": 4}
# The path inventory was visible when setting the scope. No issue text,
# expected production code, test selection or outcome is used to rank rows.
SCOPE = {
    "ozagia": {"src/ozagia/" + name + ".py" for name in (
        "core/instruction_map", "core/outcomes/state", "core/outcomes/store", "core/outcomes/worker",
        "eval/agent", "harness/terminal_logo", "index/tag_languages", "intent/structural",
        "integrations/outcomes/dev_manager", "integrations/outcomes/evidence_import", "outcomes_cli",
    )},
    "ozmaos": {"scripts/" + name + ".py" for name in (
        "validate-qemu-3b-joined-settings-report", "validate-qemu-cgroup-v2-report",
        "validate-windows-native-report", "validate-windows-service-scm-report",
    )},
}


def previous():
    require(sha(PREVIOUS.read_bytes()) == record_checks.SELECTION, "old selection changed")
    return json.loads(PREVIOUS.read_bytes())["projects"]


def order(row):
    return sha((history.ORDER + row["id"]).encode())


def classify(row, earlier):
    return "same" if any(c["source"] == row["source"] for c in earlier) else "other"


def admit(repo, rows, earlier):
    accepted, counts, attempted = [], Counter(), Counter()
    occupied = set()
    for row in rows:
        group = classify(row, earlier)
        if counts[group] == LIMITS[group]:
            attempted["after_cap"] += 1
            continue
        if group == "other" and row["source"] in occupied:
            attempted["duplicate_path"] += 1
            continue
        try:
            result = history.qualify(repo, row)
        except (ValueError, SyntaxError, subprocess.SubprocessError, OSError) as exc:
            if "install pytest" in str(exc) or "bubblewrap" in str(exc):
                raise
            result = "unavailable"
        if isinstance(result, str):
            attempted[result] += 1
        else:
            accepted.append(dict(**result, group=group))
            occupied.add(row["source"])
            counts[group] += 1
    return dict(eligible=len(rows), candidates_sha256=digest(rows), dispositions=dict(attempted),
                counts=dict(counts), cases=accepted)


def select(siblings, output):
    require(not output.exists(), "choose a fresh output file")
    prior = history.prior(BASE)
    previous_projects = previous()
    projects = {}
    for name, scope in SCOPE.items():
        repo = siblings / name
        tip = history.TIPS[name]
        previous_cases = previous_projects[name]["cases"]
        require(len(previous_cases) == 3, "the earlier study did not stop at the cap")
        cutoff = max(map(order, previous_cases))
        excluded = {r for r in git(repo, "rev-list", tip).splitlines() if r.startswith("39310776")}
        candidates, _ = history.inventory(repo, name, prior | excluded, allowed=scope)
        rows = [r for r in candidates if order(r) > cutoff]
        result = admit(repo, rows, previous_cases)
        projects[name] = dict(tip=tip, offset=cutoff, scope=sorted(scope), **result)
        print(name, len(rows), result["counts"], result["dispositions"], flush=True)
    return write(output, dict(schema="ocelot.next_files.selection.v1", editor=BASE, order=history.ORDER,
                              prior_sha256=digest(sorted(prior)), previous=record_checks.SELECTION,
                              limits=LIMITS, projects=projects))


def cases(selection):
    data = json.loads(selection.read_bytes())
    old = previous()
    require(data["schema"] == "ocelot.next_files.selection.v1" and data["editor"] == BASE
            and data["previous"] == record_checks.SELECTION and data["order"] == history.ORDER
            and data["limits"] == LIMITS and set(data["projects"]) == set(SCOPE), "unexpected selection")
    seen = set()
    for name, entry in data["projects"].items():
        earlier = old[name]["cases"]
        cutoff = max(map(order, earlier))
        cohort = entry["cases"]
        require(entry["tip"] == history.TIPS[name] and entry["offset"] == cutoff
                and entry["scope"] == sorted(SCOPE[name]) and sorted(cohort, key=order) == cohort
                and entry["eligible"] == len(cohort) + sum(entry["dispositions"].values()),
                "changed inputs or counts")
        counts = Counter(r["group"] for r in cohort)
        require(dict(counts) == entry["counts"] and all(counts[k] <= v for k, v in LIMITS.items()),
                "wrong group sizes")
        occupied = set()
        for row in cohort:
            group = classify(row, earlier)
            require(row["project"] == name and row["id"] not in seen and order(row) > cutoff
                    and row["source"] in SCOPE[name] and row["group"] == group
                    and (group == "same" or row["source"] not in occupied), "unexpected task")
            seen.add(row["id"])
            occupied.add(row["source"])
            yield row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["select", "submit", "grade"])
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--editor", type=Path)
    parser.add_argument("--submission", type=Path)
    args = parser.parse_args()
    if args.command == "select":
        return select(args.siblings, args.output)
    require(args.selection is not None and list(cases(args.selection)), "provide a nonempty selection")
    if args.command == "submit":
        require(args.editor is not None, "provide the frozen editor")
        return runs.submit(args.siblings, args.selection, args.editor, args.output,
                           cohort=cases, conditions=CONDITIONS)
    require(args.submission is not None, "provide the sealed submission")
    return runs.score(args.siblings, args.selection, args.submission, args.output,
                      cohort=cases, conditions=CONDITIONS)


if __name__ == "__main__":
    print(main())
