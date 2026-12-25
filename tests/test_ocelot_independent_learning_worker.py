"""Supervised isolated readiness gates for the unattended teacher-free worker.

The end-to-end experiment (``scripts/ocelot_independent_learning_worker_experiment.py``)
runs disposable states only, injures faults, restarts processes, tests
corruption/STOP/rollback and records every source hash.  These scoped tests
verify that frozen report plus a compact live worker smoke on a fresh
disposable state directory; they never touch production checkpoints, the Qwen
worker STOP or any teacher transport.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

REPORT = (ROOT / "evaluation/reports/"
          "ocelot_independent_learning_worker_20261219.json")
CASES = (ROOT / "evaluation/reports/"
         "ocelot_independent_learning_worker_cases_20261219.json")
SEED = ROOT / "seeds/local_cue_worker_control.json"
BUILDER = ROOT / "tools/build_local_cue_worker_seed.py"
WORKER = ROOT / "scripts/ocelot_independent_worker.py"
APPEND = ROOT / "scripts/ocelot_local_evidence_append.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_independent_learning_worker_experiment.py")
UNIT = ROOT / "deploy/ocelot-independent-worker.service"
DOC = ROOT / "docs/features/OCELOT_INDEPENDENT_LEARNING.md"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_frozen_manifest_schema_holdout_and_no_teacher_labels():
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    assert manifest["schema"] == "ocelot.independent_learning_worker_cases.v1"
    assert manifest["frozen_before_trial"] is True
    assert manifest["evidence_contract"]["schema"] == (
        "ocelot.local_evidence.v1")
    assert set(manifest["evidence_contract"]["provenance_required"]) == {
        "producer", "source", "observed_at"}
    val = manifest["validation_cases"]
    train = manifest["training_episodes"]
    assert len(val) == 2 and len(train) == 4
    assert len(manifest["shuffled_episodes"]) == 2
    assert len(manifest["conflicting_episodes"]) == 2
    assert len(manifest["fresh_query_cases"]) == 2
    # Explicit disjointness of independent validation from training events.
    assert {c["statement_text"] for c in val}.isdisjoint(
        {e["statement_text"] for e in train})
    assert {c["session_id"] for c in val}.isdisjoint(
        {e["session_id"] for e in train})
    assert {c["outcome"]["actor_surface"] for c in val}.isdisjoint(
        {e["outcome"]["actor_surface"] for e in train})
    assert {c["outcome"]["claim_content"] for c in val}.isdisjoint(
        {e["outcome"]["claim_content"] for e in train})
    assert {c["outcome"]["event_id"] for c in val}.isdisjoint(
        {e["outcome"]["event_id"] for e in train})
    # Validation cases carry observable outcomes, never expected answers or
    # teacher/corrective labels.
    raw_val = json.dumps(manifest["validation_cases"]).lower()
    for forbidden in ("expected_surface", "expected_answer", "teacher_",
                      "teacherrequest", "teacherevidence", "correction",
                      "role_label"):
        assert forbidden not in raw_val


def test_worker_seed_is_graph_data_modular_and_reproducible():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    generated = _load(BUILDER, "build_local_cue_worker_seed").build()
    assert generated == seed
    assert seed["id"] == "local_cue_worker_control"
    assert "local_cue_category_learning" in seed["depends_on"]
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "lcw_request_observation_for_gap",
        "lcw_record_conflicting_outcome_rejection",
        "lcw_mark_observation_request_conflicting",
        "lcw_fulfill_observation_request",
        "lcw_request_replay_for_staged_lesson",
        "lcw_resolve_replay_request_passed",
        "lcw_resolve_replay_request_rejected",
        "lcw_recover_missing_replay_request",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_local_cue_observation_request",
        "requested_from_gap",
        "observation_request_for_source",
        "fulfilled_by_observation",
        "has_local_cue_rejection",
        "request_conflict_reported_by",
        "has_local_replay_request",
        "requests_replay_for",
        "replay_candidate",
        "resolved_by_replay",
        "resolved_by_witness",
    } <= productions
    raw = SEED.read_text(encoding="utf-8").lower()
    for cue in ("assert", "suspect", "indicates", "reveals", "farmers",
                "artists", "public_delivery", "belief_probe_reply"):
        assert cue not in raw
    # Worker and builder contain no teacher transport / network client and
    # no Python rule selector.
    for path in (WORKER, APPEND, BUILDER):
        text = path.read_text(encoding="utf-8")
        for forbidden in ("domains.qwen_teacher", "import requests",
                          "import urllib", "http.client", "socket.connect"):
            assert forbidden not in text, (path.name, forbidden)
    assert UNIT.exists()
    unit = UNIT.read_text(encoding="utf-8")
    assert "StateDirectory=ocelot-independent-worker" in unit
    assert "UMask=0077" in unit
    assert "NoNewPrivileges=yes" in unit


def test_worker_report_evidence_hashes_and_all_checks_pass():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot.independent_learning_worker_readiness.v1")
    assert report["teacher_disconnected"] is True
    assert report["production_touched"] is False
    assert report["qwen_worker_stop_untouched"] is True
    assert report["service_enabled"] is False
    assert report["manifest"]["sha256"] == _sha(CASES)
    assert report["manifest"]["frozen_before_trial"] is True
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 45
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["production_paths_written"] == 0
    for name, digest in report["sources"].items():
        assert _sha(ROOT / name) == digest, name
    for name, digest in report["prior_artifacts"].items():
        assert _sha(ROOT / name) == digest, name
    assert report["checks"]


def test_report_demonstrates_independent_learning_gap_replay_and_controls():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    main = report["trials"]["main"]
    learned = main["learned"]
    assert learned["model_counts"]["bindings"] == 2
    assert learned["model_counts"]["lessons"] == 2
    assert learned["model_counts"]["replay_requests"] == 2
    assert learned["model_counts"]["pending_replay_requests"] == 0
    assert learned["model_counts"]["replay_witnesses"] == 2
    assert learned["model_counts"]["teacher_requests"] == 0
    assert learned["model_counts"]["teacher_evidence"] == 0
    assert learned["model_counts"]["host_actions"] == 0
    assert sorted((b["binding_cue_surface"], b["relation_role"],
                   b["status"]) for b in learned["bindings"]) == [
        ("assert", "reporter", "adopted"),
        ("suspect", "belief_holder", "adopted")]
    assert all(w["outcome"] == "passed" and w["passed_cases"] == 1
               and w["total_cases"] == 1
               and w["validation_basis"] == "independent_observable_outcomes"
               for w in learned["witnesses"])
    assert all(r["requested_observation"]
               == "independent_outcome_for_actor_claim"
               and r["discriminating_dimension"] == "outcome_kind_for_source_cue"
               and r["candidate_role_count"] == 2
               for r in learned["observation_requests"])
    assert len(learned["outbox_observation_requests"]) == 4

    fresh = main["fresh_assert_query"]
    assert fresh["probe"]["passed"] is True
    assert "guards" in fresh["probe"]["reply_row"]["released_reply"]
    assert "reporter" in fresh["probe"]["reply_row"]["released_reply"]
    assert fresh["probe"]["matching_query_count"] >= 1
    assert fresh["probe"]["matching_proposition_count"] >= 1
    after_restart = main["fresh_suspect_query_after_restart"]
    assert after_restart["probe"]["passed"] is True
    assert "farmers" in after_restart["probe"]["reply_row"]["released_reply"]
    assert "holder" in after_restart["probe"]["reply_row"]["released_reply"]

    sealed = main["sealed_regression"]
    assert sealed["learned_passed"] == sealed["cases"] == 16
    assert sealed["learned_failed_case_ids"] == []
    assert sealed["parent_positive_passed"] == 0
    assert sealed["parent_answered"] == 0

    gap = report["trials"]["gap_pursuit"]
    assert gap["gap_requested"]["model_counts"]["observation_requests"] == 1
    assert gap["gap_requested"]["model_counts"]["bindings"] == 0
    assert gap["gap_requested"]["observation_requests"][0]["status"] == (
        "pending")
    assert gap["first_outcome"]["observation_requests"][0]["status"] == (
        "fulfilled")
    assert gap["second_outcome_pending_replay"]["model_counts"][
        "pending_replay_requests"] == 1
    assert gap["validation_arrives_and_adopts"]["bindings"][0][
        "relation_role"] == "reporter"

    negative = report["trials"]["negative_arms"]
    assert negative["shuffled"]["bindings"] == []
    assert negative["shuffled"]["lessons"][0]["status"] == "blocked"
    assert negative["shuffled"]["witnesses"][0]["outcome"] == "failed"
    assert negative["shuffled"]["replay_requests"][0]["status"] == (
        "resolved_rejected")
    assert negative["shuffled"]["query_answered"] == []
    assert negative["conflicting"]["bindings"] == []
    assert negative["conflicting"]["model_counts"]["proposals"] == 0
    assert negative["conflicting"]["rejections"][0]["reason"] == (
        "conflicting_independent_outcomes")
    assert negative["conflicting"]["rejections"][0]["cue_surface_lower"] == (
        "assert")


def test_report_faults_lease_stop_corruption_idle_and_rollback():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    dup = report["trials"]["main"]["duplicate_replay"]
    assert dup["zero_projection_growth"] is True
    assert dup["before_graph_projection"]["graph_sha256"] == (
        dup["after_graph_projection"]["graph_sha256"])
    assert dup["after"]["duplicates"] - dup["before"]["duplicates"] == (
        dup["appended_duplicate_event_count"])
    assert dup["after"]["accepted"] == dup["before"]["accepted"]

    faults = report["trials"]["fault_injection"]
    assert faults["intake_before_commit"]["fault_run"]["returncode"] == 70
    assert faults["intake_before_commit"]["after_fault"]["cursor"] == {
        "offset": 0, "line_count": 0}
    assert faults["intake_before_commit"]["restart_counts"]["bindings"] == 2
    assert faults["save_before_publish"]["fault_run"]["returncode"] == 70
    assert faults["save_before_publish"][
        "orphan_tmp_count_before_restart"] >= 1
    assert faults["save_before_publish"][
        "leftover_tmp_count_after_restart"] == 0
    assert faults["save_before_publish"]["restart_counts"]["bindings"] == 2
    assert faults["pending_replay_durable"]["fault_run"]["returncode"] == 70
    assert faults["pending_replay_durable"]["after_fault"][
        "pending_replay_requests"] == 2
    assert faults["pending_replay_durable"]["after_fault"]["bindings"] == 0
    assert faults["pending_replay_durable"]["restart_counts"]["bindings"] == 2
    assert faults["replay_witness_before_commit"]["fault_run"][
        "returncode"] == 70
    assert faults["replay_witness_before_commit"]["after_fault"][
        "replay_witnesses"] == 0
    assert faults["replay_witness_before_commit"]["after_fault"][
        "pending_replay_requests"] == 2
    assert faults["replay_witness_before_commit"]["restart_counts"][
        "replay_witnesses"] == 2
    assert faults["replay_witness_before_commit"]["restart_counts"][
        "bindings"] == 2

    lease = report["trials"]["lease_idle_limits"]
    assert lease["concurrent_launch"]["lease_seen"] is True
    assert lease["concurrent_launch"]["second_run"]["returncode"] == 2
    assert lease["concurrent_launch"]["second_run"]["json"]["status"] == (
        "lease_held")
    assert lease["concurrent_launch"]["final_lease_active"] is False
    assert lease["bounded_idle"]["after"]["generation"] == (
        lease["bounded_idle"]["before"]["generation"])
    assert lease["bounded_idle"]["after"]["graph"] == (
        lease["bounded_idle"]["before"]["graph"])
    assert lease["storage_limit_fail_closed"]["run"]["returncode"] == 5
    assert lease["storage_limit_fail_closed"]["cursor"] == {
        "offset": 0, "line_count": 0}

    stop = report["trials"]["stop_and_corruption"]
    assert stop["stop_flag"]["run"]["returncode"] == 4
    assert stop["stop_flag"]["health"]["status"] == "stopped_by_flag"
    assert stop["stop_flag"]["resume_run"]["returncode"] == 0
    assert stop["corrupt_checkpoint"]["run"]["returncode"] == 3
    assert stop["corrupt_checkpoint"]["health"]["status"] == "corrupt_state"
    assert stop["corrupt_commit"]["run"]["returncode"] == 3

    rollback = report["trials"]["rollback"]
    assert rollback["rollback_run"]["returncode"] == 0
    assert rollback["rollback_run"]["json"]["rollback"]["verified_load"]
    assert rollback["rollback_run"]["json"]["rollback"]["verified_sha256"]
    assert rollback["after"]["model_counts"]["bindings"] == 0
    assert rollback["after"]["model_counts"]["propositions"] == 0
    assert rollback["after"]["graph"]["nodes"] == (
        report["trials"]["main"]["baseline"]["graph"]["nodes"])
    assert rollback["after"]["bindings"] == []
    assert rollback["before"]["bindings"] == 2
    assert rollback["restart_probe"]["counts"]["bindings"] == 0


def test_operator_runbook_documents_start_status_stop_rollback_and_intake():
    text = DOC.read_text(encoding="utf-8")
    section = text[-20000:]
    for needle in (
            "ocelot_independent_worker.py run",
            "ocelot_independent_worker.py status",
            "ocelot_independent_worker.py rollback",
            "ocelot_local_evidence_append.py",
            "ocelot-independent-worker.service",
            "<STATE>/STOP",
            "ocelot.local_evidence.v1",
            "supervised soak",
            "worker readiness"):
        assert needle.lower() in section.lower(), needle


def test_live_worker_smoke_on_disposable_state(tmp_path):
    """Compact live CLI smoke (not the full experiment matrix)."""
    experiment = _load(EXPERIMENT, "ocelot_worker_experiment_for_test")
    manifest = json.loads(CASES.read_text(encoding="utf-8"))
    events = experiment._events_from_manifest(manifest)
    state = tmp_path / "state"
    init = experiment._init_worker(state)
    assert init["returncode"] == 0
    appended = experiment._append(
        state, list(events["validation"]) + list(events["training_flat"]),
        source="pytest-smoke.jsonl")
    assert not appended["rejected"]
    run = experiment._run_worker(state, "--once")
    assert run["returncode"] == 0
    learned = experiment._summary(state)
    assert sorted((b["binding_cue_surface"], b["relation_role"])
                  for b in learned["bindings"]) == [
        ("assert", "reporter"), ("suspect", "belief_holder")]
    assert learned["model_counts"]["teacher_requests"] == 0
    assert learned["model_counts"]["host_actions"] == 0
    # Fresh query after full process restart uses the adopted graph binding.
    experiment._append(state, list(events["fresh"][0:2]),
                       source="pytest-fresh.jsonl")
    run2 = experiment._run_worker(state, "--once")
    assert run2["returncode"] == 0
    after = experiment._summary(state)
    reply = experiment._find_reply_for_session(
        after, "worker_live_assert_1")
    assert reply and "guards" in reply["released_reply"]
    assert "reporter" in reply["released_reply"]
    # Duplicate replay after restart changes no graph projection.
    before_graph = after["graph"]
    before_counts = after["model_counts"]
    before_ckpt = state / after["checkpoint"]
    before_projection = experiment._checkpoint_graph_projection(before_ckpt)
    experiment._append(
        state,
        list(events["validation"]) + list(events["training_flat"])
        + list(events["fresh"][0:2]),
        source="pytest-duplicate.jsonl")
    run3 = experiment._run_worker(state, "--once")
    assert run3["returncode"] == 0
    dup = experiment._summary(state)
    assert dup["graph"] == before_graph
    assert dup["model_counts"] == before_counts
    assert experiment._checkpoint_graph_projection(
        state / dup["checkpoint"]) == before_projection
