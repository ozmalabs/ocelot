import hashlib
import json
import shutil
from pathlib import Path

import substrate_rs as srs
from domains.conversation_action import select_curriculum_concerns
from domains.conversation_panel_ingest import ingest
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
LIVE_INGESTED = ROOT / "evaluation/reports/qwen_persistent_panel_ingested_20261218.save"
PRE_INGEST = ROOT / "evaluation/reports/qwen_persistent_pre_panel_ingest_20261218.save"
PANEL = ROOT / "evaluation/reports/qwen_persistent_post_cycle_panel_20261218.json"
TRIAGE = ROOT / "evaluation/reports/qwen_concern_triage_20261218.json"
REPORT = ROOT / "evaluation/reports/qwen_panel_ingest_live_20261218.json"
TASK_RULE = "graph_native_conversation_task_outcome"


def test_live_ingested_checkpoint_resolves_stale_independent_concerns_with_provenance():
    adapter = WorldAdapter.load(str(LIVE_INGESTED))
    rules = adapter.inner.export_rules()
    assert len(rules) == 1154
    assert any(rule.get("name") == TASK_RULE and rule.get("active", True)
               for rule in rules)
    for cid in (212647, 154416):
        attrs = adapter.s.node(srs.NodeID(cid))["attrs"]
        assert attrs["status"] == "resolved"
        assert attrs["resolution"] == "demonstrated_resolved_by_current_evaluation"
        evidence_id = int(attrs["resolution_evidence_id"])
        evidence = adapter.s.node(srs.NodeID(evidence_id))
        assert evidence["type"] == "ConcernResolutionEvidence"
        assert evidence["attrs"]["evaluation_checkpoint_sha256"] == (
            "d8ecfafcbf458b5ffe44e940333ac0f9ac8f5f3da6c480f2b7b620ecfd4313c4")
        assert attrs.get("content")
        # The raw concern is preserved, not deleted or rewritten.
        assert "Independent Qwen-free" in attrs["content"]
    report = json.loads(REPORT.read_text())
    assert report["rules"] == 1154
    assert report["task_rule_active"] is True
    assert report["stale_selected"] == []
    assert report["all_selected_in_178_remaining"] is True
    assert report["idempotent_duplicate_response"]["duplicate"] is True


def test_selector_skips_resolved_stale_concerns_and_picks_genuine_gap_from_178():
    adapter = WorldAdapter.load(str(LIVE_INGESTED))
    selected = select_curriculum_concerns(adapter)
    selected_ids = [int(node.value) for node, _attrs in selected]
    assert 212647 not in selected_ids
    assert 154416 not in selected_ids
    assert selected_ids[0] == 136018
    remaining = {row["self_concern_id"]
                 for row in json.loads(TRIAGE.read_text())["remaining"]}
    assert all(cid in remaining for cid in selected_ids)
    first = adapter.s.node(srs.NodeID(136018))["attrs"]
    assert first["source"] == "self_curriculum"
    assert first["kind"] == "reply_fix"
    assert first["status"] == "promoted"
    assert "self-curriculum" in first["content"]


def test_panel_ingest_is_idempotent_on_isolated_copy_and_preserves_rules(tmp_path):
    copy = tmp_path / "panel-ingest.save"
    shutil.copyfile(PRE_INGEST, copy)
    adapter = WorldAdapter.load(str(copy))
    before_rules = len(adapter.inner.export_rules())
    before_nodes = len(adapter.s.nodes())
    panel = json.loads(PANEL.read_text())
    first = ingest(adapter, panel)
    assert first["ok"] is True and first["duplicate"] is False
    after_first_nodes = len(adapter.s.nodes())
    after_first_evidence = len(adapter.s.nodes("ConcernResolutionEvidence"))
    second = ingest(adapter, panel)
    assert second["ok"] is True and second["duplicate"] is True
    assert len(adapter.s.nodes()) == after_first_nodes
    assert len(adapter.s.nodes("ConcernResolutionEvidence")) == after_first_evidence
    assert len(adapter.inner.export_rules()) == before_rules
    assert any(rule.get("name") == TASK_RULE
               for rule in adapter.inner.export_rules())
    assert len(adapter.s.nodes()) > before_nodes
    for cid in (212647, 154416):
        attrs = adapter.s.node(srs.NodeID(cid))["attrs"]
        assert attrs["status"] == "resolved"
        assert attrs.get("resolution_evidence_id") is not None


def test_continuation_manifest_freezes_genuine_target_backup_and_caps():
    manifest = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-continuation.json").read_text())
    assert manifest["status"] == "prepared"
    assert manifest["target_concern"]["concern_id"] == 136018
    assert manifest["target_concern"]["source"] == "self_curriculum"
    assert manifest["target_concern"]["kind"] == "reply_fix"
    assert manifest["target_concern"]["status"] == "promoted"
    assert 212647 not in manifest["target_concern"]["selected_concern_ids"]
    assert 154416 not in manifest["target_concern"]["selected_concern_ids"]
    caps = manifest["caps"]
    assert caps["max_teacher_requests"] == 12
    assert caps["max_wall_seconds"] == 7200
    assert caps["hard_supervisor_stop"] is True
    assert caps["no_bulk_runs"] is True
    assert caps["restore_stop_after_cycle"] is True
    assert manifest["driver"]["uses_stale_learner_graph"] is False
    backup = Path(manifest["rollback"]["backup_path"])
    assert backup.exists()
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == manifest["rollback"]["backup_sha256"]
    assert manifest["baseline"]["graph"]["rule_count"] == 1154
    assert manifest["baseline"]["task_rule_active"] is True
    assert manifest["baseline"]["unhandled_concerns"] == 178
