"""Single-concern curriculum targeting and strict bulk-capability replay."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from domains.conversation_action import (
    concern_replayable_evidence, select_curriculum_concerns, satisfiable_reply)
from domains.teacher_construction_replay import (
    CODE_CLAUSE_BOUNDARY_OPERATION,
    _code_request_clauses,
    _compile_bulk_conversation_candidate,
    _compile_code_clause_boundary_candidate,
    _evaluate_code_clause_boundary_cases,
    evaluate_pending,
)
from scripts import jabberwock_daemon as jd
from scripts.qwen_live_cycle_bounded import (
    request_single_target_check, target_concern_for_snapshot)
from scripts.qwen_retire_staged_lessons import (
    retire_failed_cycle_artifacts, retire_staged_lessons)
from scripts.qwen_guard_legacy_curriculum_rule import (
    retire_legacy_curriculum_rules)
from substrate.boot_all import load_all_seeds
from substrate.world_adapter import WorldAdapter
import substrate_rs as srs

ROOT = Path(__file__).resolve().parents[1]
CONTINUATION = ROOT / "evaluation/reports/qwen_live_cycle_20261218-continuation.json"


def _saved_patterns() -> list[dict]:
    report = json.loads(CONTINUATION.read_text())
    out = []
    for node in report["new_nodes"]["TeacherEvidence"]:
        for candidate in (node.get("attrs") or {}).get("candidate_constructions") or []:
            if "_code_request_clauses" in str(candidate.get("pattern") or ""):
                out.append(candidate)
    return out


def _attach_case_evidence(agent, concern, index, content):
    case_key = f"synthetic-evidence-{index}"
    interpretation = agent.s.add_node("CommunicationInterpretation", {
        "schema": "communication_interpretation.v1",
        "dispatch_path": "wordplay",
        "native_kind": "instruction",
        "kind_conflict": 1,
        "intent": "wordplay:recognize",
        "arbitration_basis": "declarative_force",
        "status": "selected",
    })
    case = agent.s.add_node("ConversationEvaluationCase", {
        "case_key": case_key,
        "dimension": "synthetic curriculum evidence",
        "prompt": f"Exact failed utterance {index}: {content}",
        "dispatch_trace": {"parse": {"comp_dispatch_path": "instruction",
                                     "comp_intent": "wordplay:recognize"},
                           "reply_from": "agent"},
        "failure": "misclassified_instruction",
        "passed": False,
        "reply": "wrong route",
        "communication_interpretation_id": {"__nid__": int(interpretation.value)},
    })
    agent.inner.add_edge_unchecked(case, "has_interpretation", interpretation)
    agent.s.set_attr(concern, "evaluation_case_key", case_key)
    agent.s.set_attr(concern, "evaluation_dispatch_trace",
                     agent.s.node(case)["attrs"]["dispatch_trace"])


def _adapter_with_concerns():
    agent = WorldAdapter(seeds=())
    assert not load_all_seeds(agent, seed_ids=["self_curriculum_teacher_dispatch"])["failed"]
    ids = []
    for index, (kind, content, priority) in enumerate((
            ("reply_fix", "Recognize a learning-target selection request rather than wordplay.", 90),
            ("reply_fix", "Preserve prior-turn fact context in a follow-up.", 80),
            ("self_improvement", "Improve mixed-turn subtask composition.", 70),
            ("reply_fix", "Clarify an unresolved pronoun source.", 60))):
        node = agent.s.add_node("SelfConcern", {
            "status": "noted", "source": "conversation", "kind": kind,
            "priority": priority, "content": content,
        })
        agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", node)
        _attach_case_evidence(agent, node, index, content)
        ids.append(int(node.value))
    return agent, ids


def test_curriculum_request_targets_exactly_one_concern_and_keeps_others_eligible():
    agent, ids = _adapter_with_concerns()
    result = satisfiable_reply(
        agent, SimpleNamespace(dispatch={"target": "self_curriculum"}),
        inbound=None)
    assert result["acted"] is True
    assert len(result["selected_concerns"]) == 1
    target = result["selected_concerns"][0]
    assert target in ids
    selection = agent.s.node(srs.NodeID(result["selection"]))["attrs"]
    assert selection["selected_count"] == 1
    assert selection["selected_concern_ids"] == [target]
    opened = agent.s.node(srs.NodeID(result["opened_concern"]))["attrs"]
    assert f"#{target}" in opened["content"]
    for other in ids:
        if other != target:
            assert f"#{other}" not in opened["content"]
    agent.tick()
    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 1
    attrs = agent.s.node(requests[0])["attrs"]
    assert attrs["question_predicate"] == "conversation reply-fix capability"
    assert f"concern #{target}" in attrs["question_content"]
    for other in ids:
        if other != target:
            assert f"concern #{other}" not in attrs["question_content"]
    # The untouched concerns remain eligible for the next cycle.
    remaining = select_curriculum_concerns(agent, limit=8)
    remaining_ids = [int(node.value) for node, _attrs in remaining]
    assert target not in remaining_ids
    assert set(ids) - {target} <= set(remaining_ids)
    agent.close()


def test_teacher_request_contract_emits_single_target_and_validated_shapes():
    agent, _ids = _adapter_with_concerns()
    result = satisfiable_reply(
        agent, SimpleNamespace(dispatch={"target": "self_curriculum"}),
        inbound=None)
    agent.tick()
    request = list(agent.s.nodes("TeacherRequest"))[0]
    jd._ground_conversation_teacher_request(agent, request)
    context = agent.s.node(request)["attrs"]["instruction_context"]
    assert "exact selected-construction name contract" in context
    assert "conversation reply-fix capability" in context
    assert "Accepted validated construction contracts" in context
    assert "bulk_conversational_capability_contract" in context
    assert "_code_request_clauses" in context
    assert "[.!?]" in context
    assert "self_curriculum_wordplay_boundary_contract" in context
    assert "qwen_self_curriculum_wordplay_boundary.v1" in context
    assert "negative contrast" in context
    agent.close()


def test_saved_staged_proposals_compile_only_under_strict_conservative_contract():
    patterns = _saved_patterns()
    assert len(patterns) >= 2
    for candidate in patterns:
        assert _compile_code_clause_boundary_candidate(candidate)
    base = dict(patterns[0])
    # Missing target / negative contrast / punctuation alternative / overbroad.
    for mutate in (
            lambda c: {**c, "pattern": c["pattern"].replace("_code_request_clauses", "a function")},
            lambda c: {**c, "pattern": c["pattern"].replace("Negative contrast", "Also")},
            lambda c: {**c, "pattern": c["pattern"].replace("[.!?]", "")},
            lambda c: {**c, "pattern": c["pattern"] + " Rewrite all functions."},
            lambda c: {**c, "pattern": "exec(open('x').read())"},
            lambda c: {**c, "pattern": ""}):
        assert not _compile_code_clause_boundary_candidate(mutate(base))
    # The original bulk-contract shape still requires its full five-family contract.
    assert not _compile_bulk_conversation_candidate(base)
    assert _compile_bulk_conversation_candidate({
        "name": "conversation reply-fix capability",
        "pattern": ("bulk_conversational_capability_contract classify preserve "
                    "graph-owned fallback self_curriculum_directive "
                    "temporal_relation_query code_generation_request "
                    "source_evidence_question declarative_assertion")})


def test_sentence_boundary_behavior_is_gated_by_adopted_construction():
    adapter = WorldAdapter(seeds=())
    text = ("Write identity(x) in Python so it returns x unchanged. "
            "Write double_value(y) in Python so it returns twice y.")
    assert len(_code_request_clauses(text, adapter)) == 1
    construction = adapter.s.add_node("LearnedInstructionConstruction", {
        "status": "adopted", "operation": CODE_CLAUSE_BOUNDARY_OPERATION,
        "name": "conversation reply-fix capability",
        "evaluator_id": "qwen_code_clause_boundary.v1",
    })
    adapter.inner.add_edge_unchecked(
        adapter.agent, "holds_learned_instruction_construction", construction)
    assert len(_code_request_clauses(text, adapter)) == 2
    adapter.inner.set_attr(construction, "status", "withdrawn")
    assert len(_code_request_clauses(text, adapter)) == 1
    adapter.close()


def test_code_clause_boundary_replay_passes_and_has_negative_controls():
    adapter = WorldAdapter(seeds=())
    results = _evaluate_code_clause_boundary_cases(adapter)
    assert all(row["passed"] for row in results)
    assert any(row["requires_extension"] for row in results)
    assert sum(row["expected_count"] == 0 for row in results) >= 2
    adapter.close()


def test_old_staged_candidates_are_superseded_and_cannot_poison_new_cycle():
    adapter = WorldAdapter(seeds=())
    evidence = adapter.s.add_node("TeacherEvidence", {
        "verification_policy": "independent_witness"})
    old_proposal = adapter.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "bulk conversational capability",
        "pattern": _saved_patterns()[0]["pattern"]})
    adapter.inner.add_edge_unchecked(evidence, "proposes_construction", old_proposal)
    old_lesson = adapter.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned", "lesson_key": "old"})
    adapter.inner.add_edge_unchecked(old_lesson, "grounded_in_evidence", evidence)
    adapter.inner.add_edge_unchecked(old_lesson, "tests_construction_proposal", old_proposal)
    blocker = adapter.s.add_node("IndependentConstructionReplayBlocker", {
        "status": "blocked", "reason": "no_registered_independent_evaluator"})
    adapter.inner.add_edge_unchecked(old_proposal, "has_replay_blocker", blocker)
    adapter.inner.add_edge_unchecked(old_lesson, "has_replay_blocker", blocker)

    result = retire_staged_lessons(adapter)
    assert result["retired_count"] == 1
    assert adapter.s.node(old_lesson)["attrs"]["status"] == "superseded"
    assert adapter.s.node(old_proposal)["attrs"]["status"] == "superseded"
    assert adapter.s.node(old_proposal)["attrs"]["pattern"] == _saved_patterns()[0]["pattern"]
    assert evaluate_pending(adapter) == 0
    assert not [n for n in adapter.s.nodes("IndependentConstructionReplayWitness")
                if adapter.s.has_node(n)]

    # A new proposal is assessed independently. Uncompiled prose remains
    # unverified even when a diagnostic for a related built-in passes.
    new_evidence = adapter.s.add_node("TeacherEvidence", {
        "verification_policy": "independent_witness"})
    new_proposal = adapter.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed", "name": "conversation reply-fix capability",
        "pattern": _saved_patterns()[1]["pattern"]})
    adapter.inner.add_edge_unchecked(new_evidence, "proposes_construction", new_proposal)
    new_lesson = adapter.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned", "lesson_key": "new"})
    adapter.inner.add_edge_unchecked(new_lesson, "grounded_in_evidence", new_evidence)
    adapter.inner.add_edge_unchecked(new_lesson, "tests_construction_proposal", new_proposal)
    assert evaluate_pending(adapter) == 0
    assert not adapter.inner.neighbours(new_proposal, "has_independent_witness")
    new_blocker, = adapter.inner.neighbours(new_proposal, "has_replay_blocker")
    assert new_blocker != blocker
    assert new_blocker in adapter.inner.neighbours(new_lesson, "has_replay_blocker")
    assert adapter.s.node(new_blocker)["attrs"]["adoption_allowed"] is False
    adapter.close()


def test_driver_manifest_selector_freezes_one_target(tmp_path):
    adapter, ids = _adapter_with_concerns()
    snapshot = tmp_path / "snapshot.save"
    adapter.save(str(snapshot))
    adapter.close()
    target = target_concern_for_snapshot(snapshot)
    assert target is not None
    assert len(target["selected_concern_ids"]) == 1
    assert target["concern_id"] in ids


def test_failed_bundle_selection_and_wrapper_do_not_recurse_or_bundle():
    agent = WorldAdapter(seeds=())
    original = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "[self_improvement concern #1] A genuine gap.",
        "selected_count": 1, "curriculum_teacher_request_minted": True})
    _attach_case_evidence(agent, original, 9, "A genuine gap.")
    wrapper = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "[reply_fix concern #2] bundle [self_improvement concern #1] gap",
        "selected_count": 8, "curriculum_teacher_request_minted": True})
    selection = agent.s.add_node("SelfCurriculumSelection", {
        "status": "selected", "operation": "select_curriculum_concern_from_reflective_learning_request",
        "selected_concern_ids": [int(original.value), int(wrapper.value)]})
    agent.inner.add_edge_unchecked(selection, "selected_concern", original)
    agent.inner.add_edge_unchecked(selection, "selected_concern", wrapper)
    # The wrapper is never eligible even before the failed selection is retired.
    eligible = [int(n.value) for n, _a in select_curriculum_concerns(agent, limit=8)]
    assert int(wrapper.value) not in eligible
    # Retiring the failed bundle selection makes the genuine original eligible.
    result = retire_failed_cycle_artifacts(
        agent, selection_ids=[int(selection.value)],
        concern_ids=[int(wrapper.value)])
    assert result["retired_artifact_count"] == 2
    selected = select_curriculum_concerns(agent, limit=1)
    assert [int(n.value) for n, _a in selected] == [int(original.value)]
    assert agent.s.node(wrapper)["attrs"]["status"] == "superseded"
    assert agent.s.node(original)["attrs"]["status"] == "promoted"
    assert agent.s.node(wrapper)["attrs"]["content"]
    agent.close()


def test_nested_source_concern_id_does_not_mark_single_target_as_bundle():
    target = {
        "concern_id": 136018,
        "content": "[self_improvement concern #39107] Improve instruction understanding.",
    }
    requests = [{
        "id": 214875,
        "attrs": {"question_content":
                  "[reply_fix concern #136018] " + target["content"]},
    }]
    rows = request_single_target_check(requests, target)
    assert rows[0]["mentioned_concern_ids_in_order"] == [136018, 39107]
    assert rows[0]["first_mentioned_concern_id"] == 136018
    assert rows[0]["contains_frozen_target_content"] is True


def test_single_concern_cycle_report_is_honest_null_with_evidence_blocker():
    manifest = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_manifest_20261218-single-concern.json").read_text())
    report = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_20261218-single-concern.json").read_text())
    target = manifest["target_concern"]
    assert target["concern_id"] == 136018
    assert target["selected_concern_ids"] == [136018]
    assert report["status"] == "null_no_adoptable_lesson"
    assert report["stop_reason"] == "request_terminal_no_lesson"
    assert report["stop_restored"] is True
    assert report["checks"]["target_concern_selected"] is True
    assert report["checks"]["single_concern_selection"] is True
    rows = request_single_target_check(report["teacher_requests"], target)
    assert rows and all(row["contains_frozen_target_content"] for row in rows)
    assert all(row["first_mentioned_concern_id"] == 136018 for row in rows)
    # The raw check false-negated because the frozen target's own content
    # contains its source concern id #39107; the derived check is authoritative.
    assert report["checks"]["requests_single_target"] is False
    assert report["lessons"] == [] and report["replays"] == [] and report["constructions"] == []
    evidence = report["new_nodes"]["TeacherEvidence"]
    assert evidence and all(node["attrs"].get("verdict") == "ambiguous" for node in evidence)
    assert all(not (node["attrs"].get("candidate_constructions") or [])
               for node in evidence)
    assert any(request["origin"] == "standing_concern"
               for request in report["teacher_requests"])
    assert report["teacher_calls"]["dispatched"] == 31
    assert report["teacher_calls"]["received"] == 31


def test_replayable_evidence_comes_from_original_turn_and_replay_witness():
    snapshot = ROOT / "evaluation/reports/qwen_persistent_post_cycle_reloaded_20261218.save"
    agent = WorldAdapter.load(str(snapshot))
    try:
        concern = srs.NodeID(136018)
        evidence = concern_replayable_evidence(
            agent, concern, agent.s.node(concern)["attrs"])
        assert evidence is not None and evidence["complete"] is True
        assert evidence["utterance"].startswith(
            "Improve your instruction understanding using the failed self-curriculum turn")
        assert evidence["utterance_source"]["node_id"] == 39012
        assert evidence["trace"]["comp_intent"] == "wordplay:recognize"
        assert evidence["trace"]["comp_dispatch_path"] == "instruction"
        interpretation = evidence["communication_interpretation"]
        assert interpretation["node_id"] == 39081
        assert interpretation["dispatch_path"] == "wordplay"
        assert interpretation["native_kind"] == "instruction"
        assert interpretation["kind_conflict"] == 1
        assert interpretation["intent"] == "wordplay:recognize"
        assert interpretation["arbitration_basis"] == "declarative_force"
        assert evidence["communication_interpretation_source"]["node_id"] == 39081
        evaluation = evidence["evaluation"]
        assert evaluation["kind"] == "independent_replay_evidence"
        assert any(row["outcome"] == "passed" and row["passed_cases"] == 14
                   for row in evaluation["replays"])
        assert any(row["node_id"] == 136169 and row["outcome"] == "passed"
                   for row in evaluation["witnesses"])
    finally:
        agent.close()


def test_teacher_request_carries_exact_evidence_and_missing_evidence_is_skipped():
    agent = WorldAdapter(seeds=())
    assert not load_all_seeds(agent, seed_ids=[
        "instruction_understanding", "self_curriculum_teacher_dispatch"])["failed"]
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 1)
    missing = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "conversation", "kind": "reply_fix",
        "priority": 99, "content": "No graph provenance at all."})
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", missing)
    with_evidence = agent.s.add_node("SelfConcern", {
        "status": "noted", "source": "conversation", "kind": "reply_fix",
        "priority": 10, "content": "Has exact graph provenance."})
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", with_evidence)
    _attach_case_evidence(agent, with_evidence, 0, "Has exact graph provenance.")
    selected = select_curriculum_concerns(agent, limit=1)
    assert [int(n.value) for n, _a in selected] == [int(with_evidence.value)]
    result = satisfiable_reply(
        agent, SimpleNamespace(dispatch={"target": "self_curriculum"}))
    assert result["selected_concerns"] == [int(with_evidence.value)]
    agent.tick()
    requests = list(agent.s.nodes("TeacherRequest"))
    assert len(requests) == 1
    request = requests[0]
    jd._ground_conversation_teacher_request(agent, request)
    attrs = agent.s.node(request)["attrs"]
    assert attrs["evidence_utterance"].startswith("Exact failed utterance 0:")
    assert attrs["evidence_trace"]["parse"]["comp_intent"] == "wordplay:recognize"
    assert attrs["evidence_evaluation"]["kind"] == "independent_evaluation_case"
    assert attrs["evidence_evaluation"]["failure"] == "misclassified_instruction"
    assert attrs["evidence_communication_interpretation"]["dispatch_path"] == "wordplay"
    assert attrs["evidence_communication_interpretation"]["native_kind"] == "instruction"
    assert attrs["evidence_communication_interpretation"]["kind_conflict"] == 1
    assert attrs["evidence_communication_interpretation"]["intent"] == "wordplay:recognize"
    assert attrs["evidence_communication_interpretation"]["arbitration_basis"] == "declarative_force"
    assert attrs["evidence_communication_interpretation_source"]["node_id"] == (
        attrs["evidence_communication_interpretation"]["node_id"])
    assert "CommunicationInterpretation provenance" in attrs["instruction_context"]
    assert "self_curriculum_wordplay_boundary_contract" in attrs["instruction_context"]
    assert "Attached replayable failed-turn evidence:" in attrs["instruction_context"]
    # Only a missing-evidence concern: selector returns nothing and the turn
    # does not mint a TeacherRequest or fabricate evidence.
    lonely = WorldAdapter(seeds=())
    assert not load_all_seeds(lonely, seed_ids=[
        "instruction_understanding", "self_curriculum_teacher_dispatch"])["failed"]
    lonely.inner.set_attr(lonely.agent, "local_qwen_teacher_enabled", 1)
    bare = lonely.s.add_node("SelfConcern", {
        "status": "noted", "source": "conversation", "kind": "reply_fix",
        "priority": 50, "content": "Only a summary, no recorded turn."})
    lonely.inner.add_edge_unchecked(lonely.agent, "has_self_concern", bare)
    assert select_curriculum_concerns(lonely, limit=1) == []
    none_result = satisfiable_reply(
        lonely, SimpleNamespace(dispatch={"target": "self_curriculum"}))
    assert none_result["acted"] is True
    assert not list(lonely.s.nodes("SelfCurriculumSelection"))
    lonely.tick()
    assert not list(lonely.s.nodes("TeacherRequest"))
    agent.close()
    lonely.close()


def test_legacy_duplicate_rule_retired_with_lineage_and_one_request_per_cycle():
    import shutil
    import tempfile
    source = ROOT / "evaluation/reports/qwen_persistent_pre_evidence_guard_20261218.save"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "guarded.save"
        shutil.copyfile(source, path)
        agent = WorldAdapter.load(str(path))
        try:
            result = retire_legacy_curriculum_rules(agent)
            assert len(result["retired"]) == 1
            retired = result["retired"][0]
            assert retired["rule_name"] == (
                "iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension")
            assert retired["inactive_after"] is True
            assert retired["raw_record_preserved"] is True
            assert result["active_legacy_rule_uids_after"] == []
            retirement = srs.NodeID(retired["retirement_node_id"])
            assert agent.s.node(retirement)["type"] == "RuleRetirement"
            assert agent.s.node(retirement)["attrs"]["raw_rule_record"]["name"] == (
                "iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension")
            # Make the failed single-concern cycle selection eligible again so
            # the graph-owned selector chooses the evidence-bearing concern.
            retire_failed_cycle_artifacts(
                agent, selection_ids=[214868], concern_ids=[214869])
            before = set(agent.s.nodes("TeacherRequest"))
            reply = satisfiable_reply(
                agent, SimpleNamespace(dispatch={"target": "self_curriculum"}))
            assert reply["selected_concerns"] == [136018]
            agent.tick()
            new_requests = [n for n in agent.s.nodes("TeacherRequest")
                            if n not in before]
            assert len(new_requests) == 1
            attrs = agent.s.node(new_requests[0])["attrs"]
            assert attrs["origin"] == "jabberwock_selected_conversation_curriculum"
            assert attrs["question_predicate"] == "conversation reply-fix capability"
            assert attrs["question_predicate"] != "bulk conversational capability"
            assert all(
                agent.s.node(r)["attrs"].get("origin") != "standing_concern"
                for r in new_requests)
        finally:
            agent.close()


def test_reply_fix_standing_rules_do_not_duplicate_curriculum_request():
    agent = WorldAdapter(seeds=())
    report = load_all_seeds(agent, seed_ids=["reply_fix_gap_resolve"])
    assert not report["failed"]
    agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 1)
    sc = agent.s.add_node("SelfConcern", {
        "status": "promoted", "source": "self_curriculum", "kind": "reply_fix",
        "content": "curriculum wrapper concern",
        "curriculum_teacher_request_minted": True,
    })
    standing = agent.s.add_node("StandingConcern", {
        "kind": "reply_fix", "about": "curriculum wrapper concern",
        "experiments_exhausted": True, "reply_fix_compose_ok": 0.0,
    })
    agent.inner.add_edge_unchecked(sc, "promoted_to", standing)
    agent.inner.add_edge_unchecked(agent.agent, "has_self_concern", sc)
    agent.tick()
    requests = list(agent.s.nodes("TeacherRequest"))
    assert all(
        agent.s.node(r)["attrs"].get("origin") != "standing_concern"
        for r in requests)
    agent.close()
