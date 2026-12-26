"""Recompute the claims in the dated reports without any sibling checkout."""
from collections import Counter
import json
from pathlib import Path

from evaluation.repository_coding import synthesis

ROOT = Path(__file__).resolve().parents[1]


def report(name):
    path = ROOT / "evaluation" / "reports" / f"ocelot_coding_{name}_20261226.json"
    return json.loads(path.read_bytes())


def check_transition(parent, amended, comparison):
    fixed, preserved = set(parent["failed"]), set(parent["passed"])
    assert fixed and fixed.isdisjoint(preserved)
    assert sorted(fixed | preserved) == sorted(amended["passed"])
    assert not amended["failed"]
    assert comparison["status"] == "improved"
    assert sorted(fixed) == sorted(comparison["fixed"])
    assert comparison["preserved"] == len(preserved)
    assert not comparison["regressed"] and not comparison["still_failing"]
    return len(fixed), len(preserved)


def test_single_file_replays_distinguish_changes_and_preservation():
    rows = report("ability")["cases"]
    assert len({row["repo"] for row in rows}) == 5
    assert len({row["commit"] for row in rows}) == 10
    assert sum(row["production_match"] for row in rows) == 6
    outcomes = Counter()
    counts = []
    for row in rows:
        assert row["idempotent"]
        assert row["file_match"] == (row["output_sha256"] == row["target_sha256"])
        assert row["original_sha256"] != row["output_sha256"]
        assert row["comparison"]["patch_sha256"] == row["patch_sha256"]
        counts.append(check_transition(row["control"], row["edited"], row["comparison"]))
        assert [w["omitted_instruction"] for w in row["withdrawals"]] == list(
            range(1, len(row["instructions"]) + 1))
        for control in row["withdrawals"]:
            outcomes[control["status"]] += 1
            if control["status"] == "distinguished":
                assert control["failed"] and set(control["failed"]) <= set(row["edited"]["passed"])
                assert len(control["failed"]) + control["passed_count"] == len(row["edited"]["passed"])
            else:
                assert control["reason"] and "failed" not in control
    assert tuple(map(sum, zip(*counts))) == (24, 59)
    assert outcomes == {"distinguished": 15, "unmeasured": 1}


def test_three_file_proposal_predates_stronger_instruction():
    row = report("office")
    assert row["first"]["sources"] == row["first_proposal"]
    parent, first = row["parent_control"], row["first"]
    assert len(row["withdrawals"]) == 3
    for trial in (first, row["explicit"]):
        assert parent["suite_sha256"] == trial["suite_sha256"]
        assert check_transition(parent, trial, trial["comparison"]) == (3, 2)
    failures = []
    for path, trial in row["withdrawals"].items():
        assert trial["sources"] == {**first["sources"], path: parent["sources"][path]}
        assert trial["suite_sha256"] == first["suite_sha256"]
        assert sorted(trial["failed"] + trial["passed"]) == sorted(first["passed"])
        failures.extend(trial["failed"])
    assert sorted(failures) == sorted(parent["failed"])


def test_synthesis_compares_identical_inputs_and_separates_test_split():
    paired = report("synthesis")
    before, after = paired["before"], paired["after"]
    assert synthesis.compare(before, after) == paired
    for name in before["fixtures"]:
        synthesis.fixture(ROOT, name)
        assert before["fixtures"][name] == synthesis.FIXTURES[name][1]
    splits = after["mbpp_splits"]
    assert sorted(t for ids in splits.values() for t in ids) == sorted(after["mbpp"])
    assert len(after["training_exemplars"]) == 90
    assert set(after["training_exemplars"]) <= set(splits["train"])
    for key, prior, current, total in (("program", 83, 91, 125), ("python", 46, 91, 125),
                                        ("mbpp_test", 87, 89, 257)):
        summary = paired["summary"][key]
        assert summary["preserved"] == summary["before"]["passed"] == prior
        assert summary["after"]["passed"] == current
        assert sum(summary["after"].values()) == total
        assert not summary["lost"]
    assert all((after["python"][key] == "passed") == (status == "passed")
               for key, status in after["program"].items())
