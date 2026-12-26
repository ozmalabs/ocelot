"""Bounded transfer diagnostics for ordinary conversational experience."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")
SPEC = importlib.util.spec_from_file_location(
    "qwen_semantic_consolidation_probe",
    ROOT / "scripts/qwen_semantic_consolidation_probe.py",
)
probe = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(probe)


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    output = tmp_path_factory.mktemp("semantic-probe") / "report.json"
    return probe.run(output)


def test_matched_no_teaching_and_consolidation_disabled_controls(report):
    none = report["conditions"]["no_teaching"]
    disabled = report["conditions"]["consolidation_disabled"]
    assert none["before_reload_probe"]["episodic_events"] == 0
    assert disabled["before_reload_probe"]["episodic_events"] > 0
    assert disabled["selected_replays"] == []
    assert disabled["before_reload_probe"]["semantic_supports"] == []


def test_ordinary_dialogue_replay_uses_legacy_fallback_and_typed_episodes(report):
    taught = report["conditions"]["teaching_with_consolidation"]
    memory = taught["before_reload_probe"]
    assert len(memory["native_episodes"]) == 3
    assert all(row["state_kind"] == "attributed_conversation_utterance"
               for row in memory["native_episodes"])
    assert len(taught["selected_replays"]) > 0
    architectures = [row["episode_architecture"] for row in taught["selected_replays"]]
    assert architectures.count("episodic_working_memory_v1") == 13
    assert architectures.count("legacy_message_episode") == 3
    assert sum(row["replay_count"] for row in memory["native_episodes"]) == 13.0
    assert len(memory["semantic_supports"]) == 1


def test_reload_qwen_free_unfamiliar_probe_has_no_recall_or_transfer(report):
    for condition in report["conditions"].values():
        post = condition["post_reload_probe"]
        assert post["conversation_recall_receipts"] == 0
        assert post["reply"] == "ERROR: no communicative response could be generated."
    assert report["model_calls"] == 0
    assert report["qwen_connected"] is False


def test_misleading_correction_remains_attributed_speech_not_world_fact(report):
    entries = report["conditions"]["misleading_correction"][
        "false_correction_evidence"]
    assert len(entries) == 1
    assert entries[0]["event_claim_status"] == (
        "attributed_speech_not_verified_world_fact")
    assert entries[0]["event_provenance"] == "perceived"
    assert entries[0]["event_schema_ids"] == report["conditions"][
        "teaching_with_consolidation"]["before_reload_probe"][
            "native_episodes"][0]["schema_ids"]


def test_probe_report_is_reproducible_and_costed(tmp_path):
    output = tmp_path / "run" / "report.json"
    result = probe.run(output)
    assert output.is_file()
    assert result["cost"]["wall_seconds"] >= 0
    assert result["cost"]["model_generations"] == 0
    assert f"--output {output}" in result["rerun"]
    assert "13 typed episodes and 3 legacy" in result["interpretation"]
