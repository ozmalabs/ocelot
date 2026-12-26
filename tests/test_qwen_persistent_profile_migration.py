import json
from pathlib import Path

import pytest

from scripts import qwen_persistent_profile_migration as mig


def _node(nid, typ, attrs=None):
    return {"id": nid, "type": typ, "attrs": attrs or {}}


def _edge(src, typ, tgt, attrs=None):
    return {"src": src, "type": typ, "tgt": tgt, "attrs": attrs or {}}


def _base_live():
    return {
        "agent": 0,
        "rules": [
            {"name": "live_rule_a", "active": True, "body": {"x": 1}},
            {"name": "live_rule_b", "active": True, "body": {"x": 2}},
        ],
        "conversation_seed_profile_state": {
            "schema": "conversation_seed_profile_state.v1",
            "loaded_seed_ids": ["conversation", "intent"],
            "loaded_content_by_seed": {},
            "loaded_typed_content_by_seed": {},
            "loaded_content_keys": [],
            "known_unprovided_candidates": [],
            "provider_seed_ids_by_key": {},
            "graph_provider_seed_ids_by_ref": {},
            "selective_seed_ids": [],
            "incremental_content_loading": True,
            "content_prepass_manifest_digest": None,
            "seed_dir": "/tmp/seeds",
        },
        "graph": {
            "next_id": 10,
            "nodes": [
                _node(0, "Agent", {"name": "Jabberwock"}),
                _node(1, "Agent", {"name": "helper"}),
                _node(2, "LearnedInstructionConstruction",
                      {"construction_key": "LIVE_INSTR","status": "retained"}),
                _node(3, "SelfConcern", {"kind": "reply_quality","status": "noted"}),
                _node(4, "StandingConcern", {"kind": "reply_fix","status": "processed"}),
                _node(5, "Message", {"text": "live message"}),
            ],
            "edges": [
                _edge(0, "has_learned_instruction_construction", 2),
                _edge(0, "has_self_concern", 3),
            ],
        },
        "instances": [["WorldInstance", "w", 1]],
        "concepts": [["concept", 1]],
    }


def _base_trained():
    return {
        "agent": 0,
        "rules": [{"name": "minimal_rule", "active": True, "body": {}}],
        "graph": {
            "next_id": 100,
            "nodes": [
                _node(0, "Agent", {"name": "Jabberwock"}),
                _node(10, "DialogueRelationLearningPolicy",
                      {"name": "dialogue_relation_learning_v1", "enabled": 1.0}),
                _node(11, "LearnedPropositionCommitmentConstruction", {
                    "construction_key": "POSSESSIVE_CERTAINTY",
                    "prefix_tokens_json": "[\"mina's\",\"pretty\",\"sure\"]",
                    "suffix_tokens_json": "[]", "commitment": "belief",
                    "commitment_source_anchor": "possessive_participant",
                    "semantic_effect_json": "{}", "status": "retained"}),
                _node(12, "PropositionConstructionDemonstration", {
                    "construction_key": "POSSESSIVE_CERTAINTY",
                    "wrapped_utterance": "Mina's pretty sure P.",
                    "proposition": "P", "commitment": "belief",
                    "source_call_id": "teacher-1", "status": "contrastive_evidence"}),
                _node(13, "Message", {"text": "isolated training message"}),
            ],
            "edges": [
                _edge(0, "has_conversation_relation_policy", 10),
                _edge(0, "has_learned_proposition_commitment_construction", 11),
                _edge(0, "has_proposition_construction_demonstration", 12),
                _edge(11, "supported_by_contrastive_demonstration", 12),
                _edge(12, "grounded_in_ordinary_dialogue_message", 13),
            ],
        },
    }


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


def test_dry_run_apply_idempotency_and_preservation(tmp_path):
    live = _write(tmp_path / "live.save", _base_live())
    trained = _write(tmp_path / "trained.save", _base_trained())
    dry_report = tmp_path / "dry.json"
    dry_out = tmp_path / "dry-output.save"
    dry = mig.migrate(live, trained, dry_out, report_path=dry_report,
                      dry_run=True)
    assert dry["dry_run"] is True and dry["changed"] is True
    assert not dry_out.exists()
    assert dry["nodes_added"] == 3 and dry["edges_added"] == 4
    assert dry["dropped_external_edges"] == {
        "grounded_in_ordinary_dialogue_message": 1}
    assert dry["live_rules_preserved"] and dry["live_profile_preserved"]
    assert dry["live_learned_instruction_preserved"]
    assert dry["live_concerns_preserved"]
    assert dry["live_existing_graph_core_preserved"]

    out = tmp_path / "migrated.save"
    backup_dir = tmp_path / "backups"
    applied = mig.migrate(live, trained, out, backup_dir=backup_dir,
                          report_path=tmp_path / "apply.json")
    assert applied["nodes_added"] == 3 and applied["edges_added"] == 4
    assert applied["live_rules_preserved"]
    assert Path(applied["backup_path"]).exists()
    assert mig.sha_file(Path(applied["backup_path"])) == mig.sha_file(live)
    data = json.loads(out.read_text())
    rules_before = json.loads(live.read_text())["rules"]
    assert data["rules"] == rules_before
    assert len(data["rules"]) == 2  # minimal trained rules never copied
    types = {n["type"] for n in data["graph"]["nodes"]}
    assert "DialogueRelationLearningPolicy" in types
    assert "LearnedPropositionCommitmentConstruction" in types
    # External isolated message is not imported, and dropped edge is recorded.
    assert all(n.get("attrs", {}).get("text") != "isolated training message"
               for n in data["graph"]["nodes"])
    assert applied["dropped_external_edges_total"] == 1

    second = tmp_path / "idempotent.save"
    idem = mig.migrate(out, trained, second,
                       report_path=tmp_path / "idempotent.json")
    assert idem["changed"] is False
    assert idem["nodes_added"] == 0 and idem["edges_added"] == 0
    assert idem["nodes_skipped_existing"] == 3
    assert idem["edges_skipped_existing"] == 4
    assert idem["semantic_unchanged"] is True
    assert out.read_bytes() == second.read_bytes()


def test_conflict_loud_does_not_write(tmp_path):
    live_data = _base_live()
    # Same natural identity as trained construction, divergent attrs/status.
    live_data["graph"]["nodes"].append(_node(
        6, "LearnedPropositionCommitmentConstruction", {
            "construction_key": "POSSESSIVE_CERTAINTY",
            "prefix_tokens_json": "[\"mina's\",\"pretty\",\"sure\"]",
            "suffix_tokens_json": "[]", "commitment": "belief",
            "commitment_source_anchor": "possessive_participant",
            "semantic_effect_json": "{}", "status": "withdrawn"}))
    live_data["graph"]["next_id"] = 7
    live = _write(tmp_path / "live-conflict.save", live_data)
    trained = _write(tmp_path / "trained.save", _base_trained())
    output = tmp_path / "should-not-exist.save"
    with pytest.raises(mig.MigrationConflict):
        mig.migrate(live, trained, output)
    assert not output.exists()


def test_duplicate_existing_identity_conflicts(tmp_path):
    live_data = _base_live()
    for nid in (6, 7):
        live_data["graph"]["nodes"].append(_node(
            nid, "DialogueRelationLearningPolicy",
            {"name": "dialogue_relation_learning_v1", "enabled": 1.0}))
    live_data["graph"]["next_id"] = 8
    live = _write(tmp_path / "live-dup.save", live_data)
    trained = _write(tmp_path / "trained.save", _base_trained())
    with pytest.raises(mig.MigrationConflict):
        mig.migrate(live, trained, tmp_path / "out.save")


def test_write_failure_leaves_backup_and_no_partial_output(tmp_path, monkeypatch):
    live = _write(tmp_path / "live.save", _base_live())
    trained = _write(tmp_path / "trained.save", _base_trained())
    output = tmp_path / "migrated.save"
    backup_dir = tmp_path / "backups"

    def fail_write(path, data):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(mig, "_write_json_atomic", fail_write)
    with pytest.raises(OSError):
        mig.migrate(live, trained, output, backup_dir=backup_dir)
    assert not output.exists()
    assert list(backup_dir.glob("*.save"))


def test_install_live_requires_stop_and_preserves_old_snapshots(tmp_path):
    live = _write(tmp_path / "checkpoints/snapshot-old.save", _base_live())
    migrated = _write(tmp_path / "migrated.save", _base_live())
    stop = tmp_path / "STOP"
    with pytest.raises(RuntimeError):
        mig.install_live(migrated, tmp_path / "checkpoints",
                         tmp_path / "backups", stop_marker=stop)
    stop.write_text("")
    result = mig.install_live(migrated, tmp_path / "checkpoints",
                              tmp_path / "backups", stop_marker=stop)
    assert live.exists()
    assert Path(result["installed_snapshot"]).exists()
    assert Path(result["backup_path"]).exists()
    assert mig.sha_file(Path(result["backup_path"])) == mig.sha_file(live)
    assert result["checkpoints_preserved"] == 2


def test_frozen_spec_and_migration_report_are_consistent():
    root = Path(__file__).resolve().parents[1]
    spec = json.loads((root / "data/curricula/"
                       "qwen_persistent_profile_migration_spec_20261217.json").read_text())
    assert spec["schema"] == "qwen_persistent_profile_migration_spec.v1"
    live = spec["lineages"]["live_pre_promotion_backup"]
    trained = spec["lineages"]["trained_569"]
    booted = spec["lineages"]["strict_booted_614"]
    assert live["rules_total"] == 1145 and live["rules_active"] == 1075
    assert live["profile_state"]["loaded_seed_count"] == 138
    assert live["learned_instruction_constructions"]["count"] == 7
    assert live["concerns"]["self_concern"] == 915
    assert live["concerns"]["standing_concern"] == 708
    assert live["selected_type_counts"]["DialogueRelationLearningPolicy"] == 0
    assert trained["rules_total"] == 569
    assert trained["selected_type_counts"][
        "LearnedPropositionCommitmentConstruction"] == 28
    assert trained["selected_type_counts"][
        "LearnedQuotedRepairConstruction"] == 1
    assert booted["rules_total"] == 614
    assert spec["difference_analysis"]["planned_node_import_count"] == 107
    assert spec["difference_analysis"]["planned_edge_import_count"] == 180
    assert spec["difference_analysis"]["planned_dropped_external_edges"] == {
        "grounded_in_ordinary_dialogue_message": 74,
        "corrected_by_teacher_message": 1,
        "responds_to_dialogue_failure_message": 2,
    }
    report = json.loads((root / "evaluation/reports/"
                         "qwen_persistent_profile_migration_report_20261217.json"
                         ).read_text())
    assert report["status"] == "completed"
    assert report["nodes_added"] == 107 and report["edges_added"] == 180
    assert report["live_rules_preserved"] is True
    assert report["live_profile_preserved"] is True
    assert report["live_learned_instruction_preserved"] is True
    assert report["live_concerns_preserved"] is True
    assert report["live_existing_graph_core_preserved"] is True
    assert report["live_subsystem_after"][
        "LearnedPropositionCommitmentConstruction"] == 28
    assert report["live_subsystem_after"][
        "LearnedQuotedRepairConstruction"] == 1
    assert report["trained_rules_copied"] == 0
    booted_path = root / "evaluation/reports/qwen_persistent_profile_migrated_booted_20261217.save"
    if not booted_path.exists():
        pytest.skip("validated booted migration checkpoint not present")
    booted = json.loads(booted_path.read_text())
    assert len(booted["rules"]) == 1149
    assert len(booted["conversation_seed_profile_state"]["loaded_seed_ids"]) == 138
    counts = {}
    keys = {}
    for node in booted["graph"]["nodes"]:
        typ = node["type"]
        counts[typ] = counts.get(typ, 0) + 1
        attrs = node.get("attrs") or {}
        if typ in ("LearnedPropositionCommitmentConstruction",
                   "LearnedQuotedRepairConstruction"):
            key = attrs.get("construction_key")
            if key in ("POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT",
                       "QUOTED_SAME_SPEAKER_REPAIR"):
                keys[key] = (typ, attrs.get("status"))
    assert counts.get("LearnedPropositionCommitmentConstruction") == 28
    assert counts.get("LearnedQuotedRepairConstruction") == 1
    assert counts.get("QuotedRepairDemonstration") == 2
    assert counts.get("PropositionConstructionDemonstration") == 60
    assert counts.get("LearnedPropositionDiscourseModifier") == 3
    assert counts.get("DialogueRelationLearningPolicy") == 1
    assert counts.get("LearnedInstructionConstruction") == 7
    assert counts.get("SelfConcern") == 915
    assert counts.get("StandingConcern") == 708
    assert keys == {
        "POSSESSIVE_CERTAINTY": (
            "LearnedPropositionCommitmentConstruction", "retained"),
        "PRONOUN_INHERITED_REPORT": (
            "LearnedPropositionCommitmentConstruction", "retained"),
        "QUOTED_SAME_SPEAKER_REPAIR": (
            "LearnedQuotedRepairConstruction", "retained"),
    }


def test_final_migration_and_promotion_report_passes_every_gate():
    root = Path(__file__).resolve().parents[1]
    final = json.loads((root / "evaluation/reports/"
                        "qwen_persistent_profile_migration_final_20261217.json"
                        ).read_text())
    assert final["status"] == "passed"
    assert final["promotion_decision"] == "promoted"
    assert all(final["checks"].values())
    assert not final["failed_checks"]
    baseline = final["baseline_panel"]
    post = final["post_promotion_panel"]
    assert post["passed"] >= 50
    assert post["bulk_turns_passed"] >= 8
    assert post["bulk_subtasks_passed"] >= 32
    assert post["mixed_conversations_passed"] >= baseline[
        "mixed_conversations_passed"]
    assert post["no_response_cases"] <= baseline["no_response_cases"]
    state = final["promoted_live_state"]
    assert state["rules_total"] == 1149
    assert state["profile_loaded_seed_count"] == 138
    assert state["learned_instruction_constructions"] == 7
    assert state["self_concerns"] == 915
    assert state["standing_concerns"] == 708
    assert state["proposition_constructions"] == 28
    assert state["quoted_repair_constructions"] == 1
    assert state["dialogue_relation_learning_policy"] == 1
    assert not state["pending_teacher_requests"]
    assert final["teacher_journals_after_install"] == []
    assert final["isolated_validation"]["generalization"] == {
        arm: {"passed": 9, "total": 9} for arm in (
            "trained", "restored", "no_teaching", "consolidation_disabled",
            "withdrawn", "transcript_only")}
