import json
from pathlib import Path

from scripts.qwen_persistent_thinks_transfer import complete_examples, run


def test_extracts_only_complete_contrastive_examples_from_partial_qwen_response():
    root = Path(__file__).resolve().parents[1]
    teacher, examples = complete_examples(
        root / "evaluation/reports/qwen_persistent_thinks_teacher_20261217.json")
    assert teacher["finish_reason"] == "length"
    assert len(examples) == 2
    assert {row["source"] for row in examples} == {"Nadia", "Omar"}
    assert {row["commitment"] for row in examples} == {"belief"}
    assert examples[0]["proposition"] != examples[1]["proposition"]


def test_qwen_taught_belief_transfers_and_preserves_opaque_nested_scope(
        tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    report_path = tmp_path / "transfer.json"
    checkpoint = tmp_path / "learner.save"
    source_retest = tmp_path / "source-retest.save"
    report = run(
        root / "evaluation/reports/qwen_persistent_thinks_teacher_20261217.json",
        root / "evaluation/reports/qwen_persistent_conversation_station_continuation_20261217.save",
        root / "data/curricula/qwen_persistent_thinks_transfer_v1.json",
        report_path, checkpoint, source_retest)

    assert json.loads(report_path.read_text()) == report
    assert report["passed"]
    assert report["qwen_connected_during_evaluation"] is False
    assert set(report["code_hashes"]) == {
        "persistent_conversation", "dialogue_relation_learning", "world_adapter"}
    assert report["control_scores"] == {"passed": 5, "total": 5}
    assert report["cross_dialogue_transfer"]["passed"]
    assert report["counterfactuals"] == {
        "no_teaching_has_match": False,
        "one_example_retained_forms": 0,
        "consolidation_disabled_has_match": False,
        "withdrawn_has_match": False,
        "restored_has_match": True,
    }

    retest = report["original_failure_retest"]
    assert retest["claim_survives_reload"]
    assert retest["capture_status"] == "partial_attributed_scope"
    assert retest["opaque_scope_retained_without_causal_edge"]
    assert retest["answer_evidence_is_source_linked"]
