"""Cross-check the published evidence without a dataset, Django or the SDK."""
from collections import Counter
import json

import pytest

from evaluation.repository_coding.repair import countercheck, sdk_replay, seal, select_cases
from evaluation.repository_coding.repair.development import REPORTS, SAMPLES, verify_controls
from evaluation.repository_coding.repair.select_cases import sha

FIRST = REPORTS / "ocelot_repair_20261227"
NEXT = REPORTS / "ocelot_repair_followup_20261227"


def read(folder, name):
    return json.loads((folder / name).read_bytes())


def digest(folder, name):
    return sha((folder / name).read_bytes())


def test_selection_and_editor_lineage():
    prior = []
    for folder, offset in ((FIRST, 0), (NEXT, 10)):
        manifest = read(folder, "selection.json")
        assert manifest.get("offset", 0) == offset
        assert manifest["dataset_sha256"] == select_cases.DATASET
        assert manifest["project"] == select_cases.PROJECT
        assert manifest["order"] == select_cases.ORDER
        rows = manifest["screening"]
        ids = [r["id"] for r in rows]
        assert ids == sorted(set(ids), key=lambda k: sha((manifest["order"] + k).encode()))
        assert [r["id"] for r in rows if r["reason"] == "previous_cohort"] == prior
        selected = [r["id"] for r in rows if r["reason"] == "selected"]
        assert len(selected) == 10 and selected == [c["id"] for c in manifest["cases"]]
        prior.extend(selected)
    assert len(set(prior)) == 20
    first = read(FIRST, "ticket.json")["config"]
    followup = read(NEXT, "ticket.json")["config"]
    assert first["original_revision"] == followup["original_revision"] == seal.BASELINE
    assert first["original_sha256"] == followup["original_sha256"]
    assert first["editor_sha256"] == followup["previous_sha256"]
    assert followup["editor_sha256"] == read(FIRST, "development.json")["config"]["editor_sha256"]
    assert read(FIRST, "replay.json")["config"]["editor_sha256"] == read(NEXT, "replay.json")["config"]["editor_sha256"]


def controls(row):
    def valid(outcome, key):
        return (outcome["status"] == "measured" and not outcome["skipped"]
                and outcome["preserved"] == row["pass_to_pass"] and not outcome["regressed"]
                and outcome[key] == row["fail_to_pass"]
                and outcome["methods_sha256"] == row["parent"]["methods_sha256"])

    ok = valid(row["parent"], "reproduced") and valid(row["reference"], "fixed")
    assert row["controls_valid"] == ok
    for result in row["runs"].values():
        if result["status"] == "proposed":
            assert result["all_checks"] == (ok and valid(result["outcome"], "fixed"))
        else:
            assert "all_checks" not in result and "outcome" not in result
    return ok


@pytest.mark.parametrize("folder,valid,proposed,trials,regressions", [
    (FIRST, 7, 2, 719, 5), (NEXT, 8, 4, 885, 23),
])
def test_sealed_answers_and_falsified_successes(folder, valid, proposed, trials, regressions):
    inputs = read(folder, "selection.json")["cases"]
    tickets = read(folder, "ticket.json")
    assisted = read(folder, "assisted.json")
    for field in ("editor_sha256", "editor_revision", "inputs_sha256"):
        assert tickets["config"][field] == assisted["config"][field]
    for report in (tickets, assisted):
        assert report["config"]["inputs_sha256"] == seal.hashed(inputs)
        assert [r["input"] for r in report["cases"]] == inputs
        assert (report["config"]["seconds"], report["config"]["trial_budget"]) == (600, 256)
    assert assisted["config"]["first_seal_sha256"] == digest(folder, "ticket.json")
    for name in {"grade.json", SAMPLES[folder.name][0]}:
        grading = read(folder, name)
        assert grading["first_seal_sha256"] == digest(folder, "ticket.json")
        assert grading["assisted_seal_sha256"] == digest(folder, "assisted.json")
        for before, after, grade in zip(tickets["cases"], assisted["cases"], grading["cases"], strict=True):
            assert before["corpus_sha256"] == after["corpus_sha256"]
            assert grade["id"] == before["input"]["id"]
            assert {m: a["status"] for m, a in grade["runs"].items()} == {
                m: a["status"] for m, a in {**before["results"], **after["results"]}.items()
            }
            assert all(r["status"] in {"needs_clarification", "input_limit"} for r in before["results"].values())
    rows = read(folder, SAMPLES[folder.name][0])["cases"]
    assert sum(map(controls, rows)) == valid
    runs = [r["runs"]["assisted"] for r in rows]
    assert sum(r["status"] == "proposed" for r in runs) == proposed
    assert sum(r.get("outcome", {}).get("regressed", 0) for r in runs) == regressions
    assert sum(r["results"]["assisted"].get("trials", 0) for r in assisted["cases"]) == trials
    index, = [i for i, r in enumerate(runs) if r.get("all_checks")]
    extra = read(folder, "counterexample.json")
    assert extra["case"] == rows[index]["id"]
    assert extra["patch_sha256"] == assisted["cases"][index]["results"]["assisted"]["patch_sha256"]
    _, source, names = countercheck.control(extra["case"])
    assert sha(source.encode()) == extra["extra_sha256"]
    assert extra["checks"] == {
        "parent": {"failed": names[1:], "passed": names[:1]},
        "first_assisted": {"failed": names[:1], "passed": names[1:]},
        "reference": {"failed": [], "passed": names},
    }


@pytest.mark.parametrize("folder,name,trials,ticket,assisted", [
    (FIRST, "development.json", 29, (5, 5, 5, 150), (9, 7, 7, 195)),
    (FIRST, "replay.json", 33, (5, 5, 5, 150), (9, 7, 7, 195)),
    (NEXT, "replay.json", 45, (3, 3, 4, 331), (6, 6, 11, 599)),
])
def test_exposed_replays_use_the_same_controls(folder, name, trials, ticket, assisted):
    report = read(folder, name)
    grade, issue = SAMPLES[folder.name]
    counter = read(folder, "counterexample.json")
    config = report["config"]
    assert config["mode"] == "exposed_development"
    assert config["control_record_sha256"] == digest(folder, grade)
    assert config["extra_sha256"] == counter["extra_sha256"]
    assert (config["seconds"], config["trial_budget"]) == (600, 256)
    counts = {"ticket": Counter(), "assisted": Counter()}
    original = read(folder, "assisted.json")["cases"]
    for first, prior, row in zip(original, read(folder, grade)["cases"], report["cases"], strict=True):
        verify_controls(prior, row)
        controls(row)
        assert first["corpus_sha256"] == row["corpus_sha256"]
        if folder == NEXT:
            assert row["public_suite_sha256"] == first["suite_sha256"]
        else:
            # The first public observer predates the subtest correction.
            previous = read(FIRST, "development.json")["cases"]
            same, = [r for r in previous if r["id"] == row["id"]]
            assert row["public_suite_sha256"] == same["public_suite_sha256"]
            for mode in counts:
                assert row["attempts"][mode]["patch_sha256"] == same["attempts"][mode]["patch_sha256"]
        assert ("extra" in row) == (row["id"] == issue)
        if "extra" in row:
            for key in ("parent", "reference"):
                assert row["extra"][key] == counter["checks"][key]
        for mode, count in counts.items():
            run = row["runs"][mode]
            attempt = row["attempts"][mode]
            assert run["status"] == attempt["status"]
            count["trials"] += attempt.get("trials", 0)
            if run["status"] != "proposed":
                continue
            count["proposals"] += 1
            if mode == "assisted":
                assert attempt["public_checks"] == "improved_twice"
            assert run["outcome"]["regressed"] == 0
            if "extra" in row:
                assert row["extra"][mode] == counter["checks"]["reference"]
            if run["all_checks"]:
                assert run["agreement"] in {"identical", "same_syntax"}
                count["accepted"] += 1
                count.update({k: run["outcome"][k] for k in ("fixed", "preserved")})
    assert counts["ticket"]["trials"] == 0 and counts["assisted"]["trials"] == trials
    for mode, expected in (("ticket", ticket), ("assisted", assisted)):
        assert tuple(counts[mode][k] for k in ("proposals", "accepted", "fixed", "preserved")) == expected


def test_compatibility_rechecks_do_not_replace_first_measurements():
    report = read(NEXT, "compatibility.json")
    assert report["first_seal_sha256"] == digest(NEXT, "ticket.json")
    assert report["assisted_seal_sha256"] == digest(NEXT, "assisted.json")
    invalid = {r["id"] for r in read(NEXT, "grade.json")["cases"] if not r["controls_valid"]}
    assert set(report["cases"]) == invalid
    late = report["cases"]["django__django-11133"]["original_labels"]
    assert controls(late) and late["runs"]["assisted"]["outcome"]["regressed"] == 14
    early = report["cases"]["django__django-7530"]
    assert not controls(early["original_labels"]) and early["original_labels"]["parent"]["fixed"] == 1
    assert controls(early["supplementary_only"])


def test_sdk_subjects_and_guided_plan_are_separate():
    subjects = read(FIRST, "sdk.json")
    grade = read(FIRST, "sdk-grade.json")
    assert grade["sdk_seal_sha256"] == digest(FIRST, "sdk.json")
    assert len(grade["cases"]) == 13
    parent = seal.SDK_START
    for record, result in zip(subjects["cases"], grade["cases"], strict=True):
        assert record["input"]["base"] == parent
        assert record["input"]["id"] == result["id"]
        parent = result["id"]
        for mode in ("original", "ticket"):
            assert record["results"][mode]["status"] == result[mode]["status"] == "needs_clarification"
    assert parent == seal.SDK_TIP
    for mode in ("original", "ticket"):
        assert sorted(r[mode]["rank"] for r in grade["cases"] if r["eligible"]) == [1, 1, 5, 6]
    plan = read(FIRST, "sdk-guided.json")
    assert plan["plan_sha256"] == sha(sdk_replay.PLAN.read_bytes())
    assert plan["examples"] == 4 and len(plan["revisions"]) == 2
    assert plan["second"] == "already_satisfied"
    assert len(plan["withheld"]) == 4 and all(plan["withheld"].values())
    checks = plan["checks"]
    for prefix in ("", "renamed_"):
        start = checks[prefix + "parent"]
        assert len(start["failed"]) == 1 and len(start["passed"]) == 9
        assert checks[prefix + "proposal"] == checks["reference"] == {
            "failed": [], "passed": sorted(start["passed"] + start["failed"]),
        }
