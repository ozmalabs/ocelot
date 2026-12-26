"""Cross-check the published review records without booting external services."""
from collections import Counter
import hashlib
import json
from pathlib import Path

from scripts import measure_ocelot_utilisation as measure


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "evaluation" / "ocelot_utilisation"


def read(name):
    return json.loads((DATA / f"{name}.json").read_bytes())


def test_installs_have_receipts_and_agree_across_reader_order():
    report = read("measurement")
    assert not report["tracked_changes"]
    assert report["commit"] == read("verification")["source_commit"]
    rows = report["profiles"]
    assert set(rows) == set(measure.PROFILES)
    for row in rows.values():
        assert row["passed"] and row["failures"] == measure.failures(row) == []
        assert row["boot"]["installed"] == row["boot"]["selected"]
    for family, profiles in (("coding", measure.CODING), ("conversation", measure.CONVERSATION)):
        for field in ("manifest_set_sha256", "rule_names_sha256", "nodes", "edges"):
            assert len({rows[key]["boot"][field] for key in profiles}) == 1
        assert report[f"{family}_installations_agree"]
    for key in measure.CODING:
        exercise = rows[key]["activity"]
        assert exercise["area_round_trip"] and exercise["synthesis"] == "accepted"
        assert exercise["verified"] == exercise["held_out"] > 0
        assert "program_synthesis" in exercise["progressing_providers"]


def test_module_execution_has_matching_successful_runs_and_reconciled_totals():
    inventory = read("inventory")
    checked = read("verification")["python"]
    execution = inventory["execution"]
    calls = execution["called_in"]
    assert execution["entered"] == len(calls)
    missing = set(execution["without_observed_python_call"])
    assert missing.isdisjoint(calls)
    assert len(missing) + len(calls) == inventory["python"]["runtime_modules"]
    assert set(execution["successful_runs"]) == set(checked["runs"])
    assert checked["successful_runs"] == len(checked["runs"])
    assert checked["unique_passed"] == sum(r["first_counted"] for r in checked["runs"].values())
    counts = Counter(name for labels in calls.values() for name in labels)
    assert counts.keys() <= checked["runs"].keys()
    for name, row in execution["successful_runs"].items():
        result = checked["runs"][name]
        assert result["first_counted"] <= result.get("passed", 0)
        assert not result.get("failed") and row["entered"] == counts[name]
    assert sum(inventory["roles"].values()) == inventory["tracked_files"]
    assert sum(inventory["top_level"].values()) == inventory["tracked_files"]


def test_wide_regression_comparisons_keep_their_separate_input_conditions():
    record = read("verification")
    runs = record["historical_checks"]
    for first, last in (("synthesis-tracked", "synthesis-collections"),
                        ("synthesis-original", "synthesis-collections-legacy")):
        diff = runs["comparisons"][last]
        assert not diff["lost_passes"] and not diff["new_failures"]
        assert set(diff["recovered"]) == set(runs[first]["failures"]) - set(runs[last]["failures"])
        assert runs[first]["passed"] + len(diff["recovered"]) == runs[last]["passed"]
        assert runs[last]["failed"] == len(runs[last]["failures"]) > 0
    assert set(runs["pins-retained"]["failures"]) == (
        set(runs["md5-before"]["failures"]) | set(runs["worker-pin-baseline"]["failures"]))
    before, after = (record["planning_tick"][k] for k in ("original", "fast"))
    for field in ("native", "delta", "experiment"):
        assert before[field] == after[field]
    assert before["summaries"]["after"]["count"] == after["summaries"]["after"]["count"]
    assert before["summaries"]["after"]["indexed"] > after["summaries"]["after"]["indexed"]


def test_repository_replays_change_only_recorded_build_fields():
    checked = read("verification")
    merged = checked["merged_coding"]
    assert set(checked["coding_replays"]) == {"repository_search", "later_changes", "status_repair"}
    for name, row in checked["coding_replays"].items():
        baseline = (DATA / f"{name}.json").read_bytes()
        assert hashlib.sha256(baseline).hexdigest() == row["earlier_report_sha256"]
        candidate = json.loads(baseline)
        assert candidate["revision"] == row["original_revision"]
        assert set(row["changed_fields"]) == {"revision", "engine", "editor_sha256"}
        for key in row["changed_fields"]:
            assert candidate[key] != row[key]
            candidate[key] = row[key]
        assert candidate["revision"] == checked["source_commit"]
        assert candidate["engine"] == read("measurement")["engine"]
        replay = (json.dumps(candidate, indent=2) + "\n").encode()
        assert hashlib.sha256(replay).hexdigest() == row["replayed_sha256"]
        assert candidate["editor_sha256"] == merged["editor_sha256"]
        candidate["revision"] = merged["revision"]
        rerun = (json.dumps(candidate, indent=2) + "\n").encode()
        assert hashlib.sha256(rerun).hexdigest() == merged["repository_trials"][name]


def test_merged_editor_reproduces_pilot_cases_and_project_checks():
    pilot = read("verification")["merged_coding"]["pilot"]
    assert set(pilot) == {"replay", "remaining", "reuse", "goals", "guard_repair"}
    results = {}
    for name, row in pilot.items():
        reference = DATA.parent / "reports" / f"ocelot_coding_{name}_20261226.json"
        raw = reference.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == row["reference_sha256"]
        cases = json.loads(raw)["cases"]
        assert len(cases) == row["case_count"]
        if name == "remaining":
            for case in cases:
                for variant in ("supervised", "renamed"):
                    for run in ("parent", "checks"):
                        del case[variant][run]["elapsed_seconds"]
        canonical = json.dumps(cases, sort_keys=True, separators=(",", ":")).encode()
        assert hashlib.sha256(canonical).hexdigest() == row["cases_sha256"]
        results[name] = cases

    first = results["replay"]
    assert len(first) == 10 and all(row["ticket"] == "needs_clarification" for row in first)
    for variant in ("supervised", "renamed"):
        counts = {row["id"]: row[variant]["passed"] for row in first if variant in row}
        for row in results["remaining"]:
            assert row["id"] not in counts
            assert row[variant]["comparison"]["status"] == "improved"
            assert not row[variant]["checks"]["failed"]
            counts[row["id"]] = len(row[variant]["checks"]["passed"])
        assert set(counts) == set(results["reuse"]) == {row["id"] for row in first}
        assert sum(counts.values()) == 68
        for key, check in results["reuse"].items():
            assert check["fixed"] + check["preserved"] == counts[key]
