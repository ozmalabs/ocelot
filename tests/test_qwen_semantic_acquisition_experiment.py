"""Control and provenance checks for the bounded semantic-acquisition pilot."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")
SPEC = importlib.util.spec_from_file_location(
    "qwen_semantic_acquisition_experiment",
    ROOT / "scripts/qwen_semantic_acquisition_experiment.py")
pilot = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(pilot)


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return pilot.run(tmp_path_factory.mktemp("semantic-acquisition") / "report.json")


def test_controls_separate_experience_from_consolidation(report):
    arms = report["arms"]
    assert arms["no_teaching"]["before_transfer"]["events"] == 0
    disabled = arms["consolidation_disabled"]["before_transfer"]
    assert disabled["events"] == 2
    assert disabled["mappings"] == []
    learned = arms["learned_capacity"]
    assert len(learned["selected_replays"]) > 0
    assert len(learned["before_transfer"]["mappings"]) == 1
    for name in ("no_teaching", "consolidation_disabled"):
        probe = arms[name]["after_reload_transfer"]["probes"][0]
        assert probe["outcome"] == "useful_clarification"
        assert probe["selected_plans"] == []


def test_mapping_is_reusable_and_counterbalanced_by_relation(report):
    learned = report["arms"]["learned_capacity"]
    counter = report["arms"]["counterbalanced_count"]
    mapping = learned["after_reload_transfer"]["graph"]["mappings"][0]
    count_mapping = counter["after_reload_transfer"]["graph"]["mappings"][0]
    assert mapping["attrs"]["alias"] == count_mapping["attrs"]["alias"] == "glim"
    assert mapping["attrs"]["relation_key"] == "capacity:guest"
    assert count_mapping["attrs"]["relation_key"] == "count:door"
    sources = mapping["supporting_evidence"]
    assert len(sources) == 2
    source_ids = {entry["attrs"]["source_message_id"] for entry in sources}
    assert len(source_ids) == 2
    assert len({entry["attrs"]["source_speaker"] for entry in sources}) == 2
    replayed_ids = {message_id for row in learned["selected_replays"]
                    for message_id in row["source_message_ids"]}
    assert source_ids <= replayed_ids


def test_misleading_correction_preserves_attribution_and_blocks_mapping(report):
    result = report["arms"]["misleading_correction"]
    arm = result["before_transfer"]
    disputed = [row for row in arm["evidence"] if row["entity_key"] == "kora"]
    assert [row["status"] for row in disputed] == ["disputed", "disputed"]
    assert all(row["claim_status"] ==
               "attributed_speech_not_verified_world_fact" for row in disputed)
    assert arm["mappings"] == []
    assert result["outcome"] == "useful_clarification"
    assert arm["answer_plans"] == []


def test_unseen_alias_transfer_is_provenance_grounded_and_qwen_free(report):
    for name in ("learned_capacity", "counterbalanced_count"):
        transfer = report["arms"][name]["after_reload_transfer"]
        assert transfer["qwen_connected"] is False
        assert transfer["model_calls"] == 0
        assert transfer["graph"]["recall_receipts"] == 0
        assert [probe["reply"] for probe in transfer["probes"]] == (
            ["7 guests.", "2 guests."] if name == "learned_capacity"
            else ["3 doors.", "8 doors."])
        plans = transfer["graph"]["answer_plans"]
        assert len(plans) == 2
        for plan in plans:
            assert len(plan["mappings"]) == 1
            assert plan["mappings"][0]["status"] == "supported"
            assert len(plan["evidence"]) == 1
            assert plan["evidence"][0]["attrs"]["evidence_kind"] == "quantity_fact"
            assert len(plan["evidence"][0]["source_messages"]) == 1
            assert plan["evidence"][0]["source_messages"][0]["text"].startswith(
                ("Zeta", "Nova"))
    control = report["arms"]["known_word_positive_control"]
    assert control["reply"] == "5 guests."
    assert len(control["graph"]["answer_plans"]) == 1
    assert report["cost"]["qwen_tokens"] == 0


def test_targeted_withdrawal_and_restoration_track_the_mapping(report):
    arm = report["arms"]["learned_capacity"]
    withdrawn = arm["targeted_withdrawal"]
    assert withdrawn["mapping_status"] == "withdrawn"
    assert withdrawn["outcome"] == "useful_clarification"
    assert withdrawn["answer_plans"] == 0
    assert arm["restoration"]["reply"] == "3 guests."
    assert arm["restoration"]["qwen_connected"] is False


def test_quantitative_composition_runs_only_after_direct_transfer(report):
    composition = report["arms"]["learned_capacity"]["quantitative_composition"]
    assert [case["reply"] for case in composition["cases"]] == [
        "Short by 1 guest.", "It fits exactly.",
        "There is room for 3 more guests."]
    assert composition["missing_quantity"]["reply"] != ""
    assert composition["graph"]["recall_receipts"] == 0
    plans = [plan for plan in composition["graph"]["answer_plans"]
             if plan["attrs"].get("answer_basis") == "composed_learned_capacity"]
    assert [plan["attrs"]["outcome"] for plan in plans] == [
        "shortage", "exact_fit", "spare_capacity"]
