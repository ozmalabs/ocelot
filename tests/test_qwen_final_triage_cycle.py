import json
from pathlib import Path

import substrate_rs as srs
from substrate.world_adapter import WorldAdapter
from scripts.jabberwock_daemon import list_self_improvement


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "evaluation/reports/qwen_concern_triage_20261218.json"
CHECKPOINT = ROOT / "evaluation/reports/qwen_persistent_concerns_triaged_20261218.save"
MANIFEST = ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218.json"
RULE = "graph_native_conversation_task_outcome"


def test_triage_report_resolves_555_unhandled_with_provenance_and_keeps_gaps():
    report = json.loads(REPORT.read_text())
    assert report["schema"] == "qwen_concern_triage.v1"
    assert report["status"] == "completed"
    assert report["open_reply_fix_unhandled_before"] == 555
    assert report["demonstrated_resolved_count"] == 377
    assert report["remaining_genuine_gap_count"] == 178
    assert report["rules_before"] == report["rules_after"] == 1151
    assert report["task_rule_present_before"] is True
    assert report["task_rule_present_after"] is True
    assert report["raw_concern_nodes_preserved"] is True
    assert report["resolved"] and report["remaining"]
    assert {row["classification_reason"] for row in report["resolved"]} >= {
        "self_concern_evaluation_dimension",
        "lesson_adoption_llm_dimension",
        "zero_no_response_cases",
        "all_cited_dimensions_passed",
    }
    # Every resolved row names an evaluator dimension that the frozen panel
    # passed, except the two explicitly evidenced availability/route cases.
    assert report["resolved_by_dimension"]
    assert report["remaining_by_kind"] == {
        "lesson_adoption": 168, "reply_fix": 10}


def test_triaged_checkpoint_reloads_with_task_rule_and_resolved_raw_records():
    report = json.loads(REPORT.read_text())
    adapter = WorldAdapter.load(str(CHECKPOINT))
    rules = adapter.inner.export_rules()
    assert any(rule.get("name") == RULE for rule in rules)
    assert len(rules) == 1151
    improvement = list_self_improvement(adapter)
    unhandled = [item for item in improvement["items"]
                 if item.get("stage") == "reply_fix_unhandled"]
    assert len(unhandled) == 178
    for row in report["resolved"][:40]:
        node = srs.NodeID(row["self_concern_id"])
        assert adapter.s.has_node(node)
        attrs = adapter.s.node(node)["attrs"]
        assert attrs.get("status") == "resolved"
        assert attrs.get("resolution") == (
            "demonstrated_resolved_by_current_evaluation")
        assert attrs.get("content")
        assert attrs.get("resolution_evidence_id") is not None
    for row in report["remaining"][:20]:
        attrs = adapter.s.node(srs.NodeID(row["self_concern_id"]))["attrs"]
        assert attrs.get("status") == "promoted"


def test_bounded_live_cycle_manifest_freezes_target_caps_and_stale_state():
    manifest = json.loads(MANIFEST.read_text())
    assert manifest["schema"] == "qwen_live_cycle_manifest.v1"
    assert manifest["status"] == "prepared"
    caps = manifest["caps"]
    assert caps["max_teacher_requests"] == 12
    assert caps["max_wall_seconds"] == 7200
    assert caps["max_qwen_call_dispatches"] == 12
    assert caps["hard_supervisor_stop"] is True
    assert caps["no_bulk_runs"] is True
    assert caps["restore_stop_after_cycle"] is True
    driver = manifest["driver"]
    assert driver["uses_stale_learner_graph"] is False
    assert driver["live_target_checkpoint_sha256"] != driver[
        "stale_learner_graph_sha256"]
    baseline = manifest["baseline"]
    assert baseline["service_state"] == "active"
    assert baseline["continuous_worker_state"] == "inactive"
    assert baseline["stop_marker_present"] is True
    assert baseline["graph"]["rule_count"] == 1151
    assert baseline["task_rule_active"] is True
    assert baseline["unhandled_concerns"] == 178
    rollback = manifest["rollback"]
    backup = Path(rollback["backup_path"])
    assert backup.exists()
    import hashlib
    assert hashlib.sha256(backup.read_bytes()).hexdigest() == rollback["backup_sha256"]


def test_live_cycle_report_records_honest_null_and_restores_stop():
    report = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_20261218.json").read_text())
    assert report["schema"] == "qwen_live_cycle.v1"
    assert report["status"] == "null_no_adoptable_lesson"
    assert report["honest_null"] is True
    assert report["pass"] is False
    assert set(report["checks"]) - {
        "lesson_candidate_created", "lesson_replay_created",
        "graph_adoption_observed"} == {
        key for key, value in report["checks"].items() if value}
    assert [row["id"] for row in report["teacher_requests"]] == [
        213990, 214020, 214037]
    assert [row["status"] for row in report["teacher_requests"]] == [
        "completed", "completed", "unavailable"]
    assert [row["verdict"] for row in report["teacher_evidence"]] == [
        "ambiguous", "ambiguous", "unavailable"]
    assert report["lessons"] == []
    assert report["replays"] == []
    assert report["constructions"] == []
    assert report["isolated_qwen_calls"] == 0
    assert report["teacher_calls"]["dispatched"] == 18
    assert report["teacher_calls"]["received"] == 16
    assert report["checks"]["stop_restored"] is True
    assert report["checks"]["continuous_worker_inactive"] is True
    assert report["checks"]["stale_learner_graph_unused"] is True
    assert report["wall_seconds_observed"] < 7200
    assert report["save_reload"]["reloaded"] is True
    assert report["save_reload"]["task_rule_active"] is True
    assert report["live_after_cycle"]["graph"]["rule_count"] == 1154
    assert report["live_after_cycle"]["graph"]["node_count"] == 214021
    assert report["driver"]["uses_stale_learner_graph"] is False
    # Proposal artifacts retain the two Qwen candidate patterns without any
    # LessonCandidate/adoption claim.
    assert len(report["teacher_proposals"]) == 2
    assert all(row["name"] == "conversation preference update"
               for row in report["teacher_proposals"])


def test_continuation_manifest_keeps_original_cycle_totals_and_caps():
    first = json.loads(MANIFEST.read_text())
    second = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-attempt2.json").read_text())
    aborted = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_attempt1_aborted_20261218.json").read_text())
    assert aborted["status"] == "aborted_supervisor_cap_bug"
    assert len(aborted["requests"]) == 3
    assert second["mode"] == "continuation"
    assert second["baseline"]["node_totals"] == first["baseline"]["node_totals"]
    assert second["caps"]["max_teacher_requests"] == 12
    assert second["caps"]["max_wall_seconds_total"] == 7200
    assert second["caps"]["max_wall_seconds"] < 7200
    assert second["caps"]["hard_supervisor_stop"] is True
    assert second["baseline"]["teacher_journal_state"] == first["baseline"]["teacher_journal_state"]


def test_live_cycle_blocker_is_stale_open_independent_concern():
    from domains.conversation_action import (
        concern_replayable_evidence, select_curriculum_concerns)
    adapter = WorldAdapter.load(str(ROOT / "evaluation/reports/qwen_persistent_post_cycle_reloaded_20261218.save"))
    selected = select_curriculum_concerns(adapter)
    # The evidence-bearing selector skips stale independent-evaluation concerns
    # that lack a replayable case and picks a concern whose evidence is complete.
    selected_ids = [int(node.value) for node, _attrs in selected]
    assert 154416 not in selected_ids
    assert selected_ids
    for node, attrs in selected:
        assert concern_replayable_evidence(adapter, node, attrs) is not None
    next_attrs = adapter.s.node(selected[0][0])["attrs"]
    assert next_attrs["status"] == "promoted"
    cycle_concern = adapter.s.node(srs.NodeID(212647))["attrs"]
    assert cycle_concern["status"] == "promoted"
    assert cycle_concern["source"] == "independent_evaluation"
    assert cycle_concern["evaluation_dimension"] == "conversation preference update"
    # The fresh frozen panel now passes every case; the stale open concerns are
    # therefore no longer reproducible failures, which Qwen's evidence correctly
    # flags as ambiguous rather than inventing an adoptable lesson.
    panel = json.loads((ROOT / "evaluation/reports/qwen_persistent_post_cycle_panel_20261218.json").read_text())
    assert panel["summary"]["passed"] == 95
    assert all(case["passed"] for case in panel["cases"])
    cycle = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_20261218.json").read_text())
    assert all(row["question_predicate"] == "conversation preference update"
               for row in cycle["teacher_requests"])
    assert [row["verdict"] for row in cycle["teacher_evidence"]] == [
        "ambiguous", "ambiguous", "unavailable"]
