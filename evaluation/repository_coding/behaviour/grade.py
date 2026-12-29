"""Verify both sets of first answers before grading on complete test files."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess

from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..repair.grade import rank
from ..run import require
from ..transfer.grade import agreement, outcome, patch
from . import cases, select, submit


# The original baseline manifest recorded this script even though neither
# of its two channels staged or executed it. Only accept the older manifest
# with a complete matching replay using the current observer inventory.
ORIGINAL_UNUSED = "1d703e870d567fa25cb72b5de6a61cb4752828d3d3b103282630f78346f37227"


def read(path, entry, row, mode, role):
    raw = (path.with_suffix(".private") / f"{row['id']}.{mode}.json").read_bytes()
    require(sha(raw) == entry["attempts"][mode], "a sealed answer changed")
    record = json.loads(raw)
    submit.check(record, row, mode, role)
    return record


def check_repeat(original, repeated):
    # Experiment::execute binds the trial to a fresh per-process run_id.
    # Check freshness independently. Keep each trial's order, context,
    # source digest, checks, outcome digest and all graph edges in equality.
    tokens = set()
    for record in (original, repeated):
        del record["milliseconds"]
        for node in record["answer"].get("native_graph", {}).get("nodes", []):
            if node["type"] == "CodeRepairObservation":
                trial = node["attrs"].pop("trial", "")
                require(re.fullmatch(r"[0-9a-f]{64}", trial) and trial not in tokens,
                        "missing or repeated trial ID")
                tokens.add(trial)
    require(original == repeated, "baseline answers differ")
    return len(tokens) // 2


def verify(path, rows, role, selection_sha256, *, repeat=None):
    raw = path.read_bytes()
    data = json.loads(raw)
    expected = submit.runtime()
    if repeat is not None:
        require(role == "baseline" and "conditions" not in submit.MODES[role], "only baseline has an unused script")
        expected[submit.CONDITION_RUNNER.name] = ORIGINAL_UNUSED
    require(data["schema"] == "ocelot.behaviour.submissions.v1" and data["role"] == role
            and data["runtime"] == expected and data["selection_sha256"] == selection_sha256
            and data["budget"] == submit.BUDGET and data["seconds"] == submit.SECONDS
            and re.fullmatch(r"[0-9a-f]{40}", data["revision"])
            and re.fullmatch(r"[0-9a-f]{64}", data["editor_sha256"])
            and (role != "baseline" or data["revision"] == cases.BASE), "wrong editor, inputs or trial limits")
    entries = data.pop("submissions")
    for row, entry in zip(rows, entries, strict=True):
        require(entry["id"] == row["id"] and set(entry["attempts"]) == set(submit.STUDIES[role]),
                "missing or mismatched submissions")
        for mode in submit.STUDIES[role]:
            read(path, entry, row, mode, role)
    if repeat is not None:
        replay, metadata = verify(repeat, rows, role, selection_sha256)
        require(metadata["editor_sha256"] == data["editor_sha256"], "different baseline binary")
        count = trials = 0
        for row, first, second in zip(rows, entries, replay, strict=True):
            for mode in submit.MODES[role]:
                original = read(path, first, row, mode, role)
                repeated = read(repeat, second, row, mode, role)
                trials += check_repeat(original, repeated)
                count += 1
        data["repeat"] = dict(submissions_sha256=metadata["submissions_sha256"], runtime=metadata["runtime"],
                              identical_except_time_and_trial_ids=count, repeated_observations=trials)
    return entries, dict(**data, submissions_sha256=sha(raw))


def suites(case, public, *, channels=submit.MODES):
    ids = {"ticket": None}
    requested = {mode for group in channels.values() for mode in group}
    for mode in sorted(requested - {"ticket"}):
        options = {} if mode == "public" else {mode: True}
        with case.observer(public, **options) as checks:
            ids[mode] = checks.suite_sha256
    for mode in requested & {"records", "assertions"}:
        require(ids[mode] == ids["public"], "the two modes must run exactly the same checks")
    return ids


def validate_ids(row, parent, target, *, dated=False):
    """Both full inventories must match the sealed outcomes, including every failure."""
    def matches(before, after):
        return (cases.digest(before) == row["parent_sha256"]
                and cases.digest(after) == row["reference_sha256"])

    require(parent.keys() == target.keys() and all(target.values())
            and cases.split(parent) == row["public"], "the original outcomes changed")
    if matches(parent, target):
        return {}
    # Two already-open development tasks include str(date.today()) in a
    # pytest parameter ID. Do not change the actual test input, any result
    # or the IDs used to score the candidate against this day's controls.
    require(dated and row["project"] == "pydash" and row["test"] == "tests/test_objects.py",
            "the original outcomes changed")
    found = [k for k in parent if re.fullmatch(r"test_objects\.py::test_to_string\[case[0-9]+-\d{4}-\d\d-\d\d\]", k)]
    require(len(found) == 1 and found[0] not in row["public"], "unexpected dated test selection")
    actual, = found
    prior = actual[:-11] + "2026-12-28]"
    require(prior not in parent, "dated test name collision")

    def relabel(outcomes):
        return {prior if k == actual else k: v for k, v in outcomes.items()}

    require(matches(relabel(parent), relabel(target)), "the original outcomes changed beyond a date in one ID")
    return {"dated_id": {"selection": prior, "replay": actual}}


def grade_case(libraries, row, files, entries, index, *, dated=False, channels=submit.MODES):
    case = submit.load(libraries, row)
    reference = cases.reference(libraries, row, case)
    require(reference is not None, "missing reference code")
    parent = case.check()
    target = case.check(reference)
    labels = validate_ids(row, parent, target, dated=dated)
    ids = suites(case, case.public(row["public"]), channels=channels)
    results = {}
    cache = {}
    for role, modes in channels.items():
        for mode in modes:
            record = read(files[role], entries[role][index], row, mode, role)
            answer = record["answer"]
            if answer["status"] not in ("timeout", "setup_or_editor_error"):
                require(record["suite_sha256"] == ids[mode], "wrong public suite")
            result = dict(status=answer["status"], milliseconds=record["milliseconds"],
                          trials=answer.get("trials"), rank=rank(answer, [row["module"]]))
            if mode == "failures_first":
                samples = [n["attrs"] for n in answer.get("native_graph", {}).get("nodes", [])
                           if n["type"] == "CodeFailureOrder"]
                require(len(samples) <= 1, "more than one reordered parent")
                if samples:
                    result.update(repeat=samples[0]["status"], additional_lines=int(samples[0]["additional_lines"]))
                    if "relocated_messages" in samples[0]:
                        result["relocated_messages"] = int(samples[0]["relocated_messages"])
            results[role + "_" + mode] = result
            revision = patch(case.files, answer)
            if not revision:
                if "budget exhausted" in str(answer.get("reason")):
                    result["exhausted"] = True
                continue
            path = revision["path"]
            after = {**case.files, path: revision["updated"]}
            same = path == row["module"]
            label = agreement({path: after[path]}, {path: reference[path]}) if same else "different"
            result.update(same_file=same, agreement=label, patch_sha256=sha(answer["patch"].encode()))
            key = corpus_id(after)
            if key not in cache:
                try:
                    measured = case.check(after)
                    cache[key] = measured if measured.keys() == parent.keys() else None
                except (ValueError, SyntaxError, OSError, subprocess.SubprocessError):
                    cache[key] = None
            observed = cache[key]
            if observed is None:
                result.update(invalid=True, accepted=False)
                continue
            counts = outcome(parent, observed, row["public"] if mode != "ticket" else [])
            result.update(**counts, accepted=counts["all_passed"] and label != "different")
    return dict(id=row["id"], project=row["project"], group=row["group"], parent=row["parent"],
                checks=len(parent), failed=len(parent)-sum(parent.values()), public=len(row["public"]),
                public_failed=len(row["public"])-sum(row["public"].values()), results=results, **labels)


def summarize(rows, channels=submit.MODES):
    summary = {}
    for group in cases.GROUPS:
        group_cases = [row for row in rows if row["group"] == group]
        totals = {}
        for role, modes in channels.items():
            for mode in modes:
                key = role + "_" + mode
                runs = [row["results"][key] for row in group_cases]
                totals[key] = dict(
                    count=len(runs), status=dict(Counter(r["status"] for r in runs)),
                    accepted=sum(r.get("accepted", False) for r in runs),
                    passing_alternative=sum(r.get("all_passed", False) and not r["accepted"] for r in runs),
                    invalid=sum(r.get("invalid", False) for r in runs),
                    failing_proposals=sum(r.get("all_passed") is False for r in runs),
                    losses=sum(r.get("regressed", 0) for r in runs),
                    exhausted=sum(r.get("exhausted", False) for r in runs),
                    milliseconds=sum(r["milliseconds"] for r in runs),
                    reported_trials=sum(r["trials"] or 0 for r in runs),
                    top_file=sum(r["rank"] == 1 for r in runs))
                if mode == "failures_first":
                    totals[key].update(repeat=dict(Counter(r.get("repeat", "absent") for r in runs)),
                                       coverage_gains=sum(r.get("additional_lines", 0) > 0 for r in runs),
                                       additional_lines=sum(r.get("additional_lines", 0) for r in runs))
                    if any("relocated_messages" in r for r in runs):
                        totals[key]["relocated_messages"] = sum(r.get("relocated_messages", 0) for r in runs)
        summary[group] = totals
    return summary


def grade(libraries, selection, calibration, files, *, dated=False):
    chosen, key = submit.selection(selection, calibration)
    require(not dated or key == submit.LARGE, "dated IDs only apply to the PyDash development replay")
    entries, metadata = {}, {}
    for role in submit.MODES:
        entries[role], metadata[role] = verify(files[role], chosen["cases"], role, key,
                                              repeat=files.get("repeat") if role == "baseline" else None)
    require(metadata["baseline"]["editor_sha256"] != metadata["revised"]["editor_sha256"], "same editors")
    rows = [grade_case(libraries, row, files, entries, i, dated=dated) for i, row in enumerate(chosen["cases"])]
    return dict(schema="ocelot.behaviour.results.v1", editors=metadata, calibration=calibration,
                projects=chosen["tips"], inventory=chosen["inventory"], setup=select.summary(chosen),
                cases=rows, totals=summarize(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["libraries", "selection", "baseline", "revised", "output"]:
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--calibration", action="store_true")
    parser.add_argument("--pydash-date-ids", action="store_true",
                        help="verify the dated PyDash parameter ID against both original outcome digests")
    parser.add_argument("--baseline-repeat", type=Path,
                        help="verify the initial baseline against a second run after the unused observer changed")
    args = parser.parse_args()
    report = grade(args.libraries, args.selection, args.calibration,
                   dict(baseline=args.baseline, revised=args.revised, repeat=args.baseline_repeat),
                   dated=args.pydash_date_ids)
    print(write(args.output, report), json.dumps(report["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
