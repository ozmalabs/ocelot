import json
from pathlib import Path

import substrate_rs as srs
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
CYCLE = ROOT / "evaluation/reports/qwen_live_cycle_20261218-continuation.json"
MANIFEST = ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-continuation.json"
COST = ROOT / "evaluation/reports/qwen_continuation_cycle_20261218-cost.json"
PANEL_INGEST = ROOT / "evaluation/reports/qwen_panel_ingest_live_20261218.json"
TASK_RULE = "graph_native_conversation_task_outcome"


def test_continuation_cycle_reports_no_adoption_and_restores_stop():
    report = json.loads(CYCLE.read_text())
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["target_concern"]["concern_id"] == 136018
    assert report["target_concern_selected"] is True
    assert report["checks"] == {
        "target_concern_selected": True,
        "manifest_caps_respected": True,
        "stop_restored": True,
        "continuous_worker_inactive": True,
        "no_bulk_runs": True,
        "stale_learner_graph_unused": True,
    }
    assert len(report["teacher_requests"]) == 7
    assert {row["status"] for row in report["teacher_requests"]} == {"completed"}
    assert len(report["lessons"]) == 2
    assert {row["status"] for row in report["lessons"]} == {"staged"}
    assert {row["alignment_status"] for row in report["lessons"]} == {"aligned"}
    assert report["replays"] == []
    assert report["constructions"] == []
    assert report["stop_reason"] == "lesson_terminal_without_adoption"
    assert report["teacher_calls"]["dispatched"] == 29
    assert report["teacher_calls"]["received"] == 29
    assert report["wall_seconds"] < 7200
    assert report["save_reload"]["reloaded"] is True
    assert report["new_nodes"]["LessonReplay"] == []
    assert report["new_nodes"]["LearnedInstructionConstruction"] == []


def test_continuation_snapshot_has_blocked_proposals_and_preserves_task_rule():
    report = json.loads(CYCLE.read_text())
    snapshot = Path(report["save_reload"]["checkpoint_after_stop"])
    assert snapshot.exists()
    adapter = WorldAdapter.load(str(snapshot))
    rules = adapter.inner.export_rules()
    assert len(rules) == 1155
    assert any(rule.get("name") == TASK_RULE and rule.get("active", True)
               for rule in rules)
    # The graph-minted rule is retained alongside the task rule.
    assert any(rule.get("name") ==
               "comprehend_describe_directive_promoted_self_concern_214462"
               for rule in rules)
    for lesson in report["lessons"]:
        lesson_node = srs.NodeID(lesson["id"])
        assert adapter.s.has_node(lesson_node)
        assert adapter.s.node(lesson_node)["attrs"]["status"] == "staged"
        blockers = [node for node in adapter.inner.neighbours(
            lesson_node, "has_replay_blocker") if adapter.s.has_node(node)]
        assert len(blockers) == 1
        assert adapter.s.node(blockers[0])["type"] == (
            "IndependentConstructionReplayBlocker")
    # No pending HostAction and no LessonReplay was minted for these lessons.
    assert not adapter.s.nodes("HostAction")
    assert len(adapter.s.nodes("LessonReplay")) == 16
    assert all(adapter.s.node(node)["attrs"].get("status") != "pending"
               for node in adapter.s.nodes("TeacherRequest"))


def test_panel_resolution_removed_stale_concerns_before_cycle():
    ingest = json.loads(PANEL_INGEST.read_text())
    assert ingest["live_ingest_response"]["ok"] is True
    assert ingest["idempotent_duplicate_response"]["duplicate"] is True
    assert ingest["stale_selected"] == []
    assert ingest["rules"] == 1154
    assert ingest["task_rule_active"] is True
    assert [row["id"] for row in ingest["resolved_concerns"]] == [212647, 154416]
    assert all(row["status"] == "resolved" and row["evidence_id"] is not None
               for row in ingest["resolved_concerns"])
    assert ingest["selected_first_concern"]["id"] == 136018
    assert ingest["all_selected_in_178_remaining"] is True


def test_continuation_cost_report_is_honest_no_go_with_blocker():
    cost = json.loads(COST.read_text())
    assert cost["status"] == "no_go"
    assert cost["go_no_go"] == "NO-GO"
    assert cost["step2_live_cycle"]["replays"] == []
    assert cost["step2_live_cycle"]["constructions"] == []
    assert cost["step3_post_cycle_gates"]["performed"] is False
    assert cost["qwen_budget"]["isolated_new_qwen_calls"] == 0
    assert cost["qwen_budget"]["live_cycle_requests"] == 7
    assert cost["qwen_budget"]["live_cycle_model_call_dispatches"] == 29
    assert cost["qwen_budget"]["live_cycle_model_call_received"] == 29
    assert cost["final_live_state"]["stop_marker_present"] is True
    assert cost["final_live_state"]["continuous_worker_state"] == "inactive"
    assert cost["final_live_state"]["daemon_state"] == "active"
    assert "replay" in cost["blocker"]["smallest_reproducible"].lower()
    assert "no LessonReplay" in cost["blocker"]["smallest_reproducible"]
