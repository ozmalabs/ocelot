"""Strict self-curriculum/wordplay boundary contract, replay, and gating."""
from __future__ import annotations

import json
from pathlib import Path

from domains.comprehend_text import comprehend_text
from domains.conversation_action import concern_replayable_evidence, select_curriculum_concerns
from domains.teacher_construction_replay import (
    SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID,
    SELF_CURRICULUM_WORDPLAY_BOUNDARY_MARKER,
    SELF_CURRICULUM_WORDPLAY_BOUNDARY_OPERATION,
    _compile_self_curriculum_wordplay_boundary_candidate,
    _evaluate_self_curriculum_cases,
    _evaluate_self_curriculum_wordplay_boundary_cases,
    _is_self_curriculum_wordplay_boundary_request,
    evaluate_pending,
)
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
FAILED_TURN = (
    "Improve your instruction understanding using the failed self-curriculum "
    "turn just recorded. The reusable need is to recognize a request to "
    "choose a learning target from unresolved concerns, not classify it as "
    "wordplay. Decide whether this is a useful concern to send through your "
    "existing learning and teacher path; do not claim it is fixed."
)
VALID_PATTERN = (
    f"{SELF_CURRICULUM_WORDPLAY_BOUNDARY_MARKER}: bounded self-curriculum/"
    "wordplay boundary. Exact failed self-curriculum turn from evidence "
    "CommunicationInterpretation node 39081 (dispatch_path=wordplay, "
    "native_kind=instruction, kind_conflict=1, intent=wordplay:recognize, "
    "arbitration_basis=declarative_force). Bounded graph consumer: "
    "comprehend_text._detect_satisfiable before wordplay interception. "
    "Learning-target selection language routes to satisfiable:self_curriculum "
    "rather than wordplay:recognize. Positive contrast: a learning target "
    "request with unresolved concerns routes to graph-owned curriculum "
    "selection. Negative contrast: genuine wordplay or coinage stays on the "
    "wordplay path. Independent replay evaluator: "
    f"{SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID}."
)
VALID_CANDIDATE = {"name": "conversation reply-fix capability",
                   "pattern": VALID_PATTERN}


def test_boundary_contract_compiler_accepts_only_strict_bounded_shape():
    assert _compile_self_curriculum_wordplay_boundary_candidate(VALID_CANDIDATE)
    mutations = (
        lambda c: {**c, "name": ""},
        lambda c: {**c, "pattern": c["pattern"].replace(
            SELF_CURRICULUM_WORDPLAY_BOUNDARY_MARKER, "generic")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "failed self-curriculum turn", "some turn")},
        lambda c: {**c, "pattern": c["pattern"].replace("39081", "unknown")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "comprehend_text._detect_satisfiable", "a helper")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "satisfiable:self_curriculum", "self_curriculum")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "Positive contrast", "Example")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "Negative contrast", "Also")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            "genuine wordplay", "wordplay")},
        lambda c: {**c, "pattern": c["pattern"].replace(
            SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID, "manual")},
        lambda c: {**c, "pattern": c["pattern"] + " Rewrite all requests."},
        lambda c: {**c, "pattern": "exec(open('x').read())"},
        lambda c: {**c, "pattern": ""},
    )
    for mutate in mutations:
        assert not _compile_self_curriculum_wordplay_boundary_candidate(
            mutate(VALID_CANDIDATE))


def test_boundary_evaluator_replays_positive_negative_contrasts_and_adds_missing_case():
    adapter = WorldAdapter(seeds=())
    try:
        rows = _evaluate_self_curriculum_wordplay_boundary_cases(adapter)
        assert len(rows) == 10
        assert all(row["passed"] for row in rows)
        assert any(row["sentence"] == FAILED_TURN for row in rows)
        assert any("frobulation" in row["sentence"] for row in rows)
        old_rows = _evaluate_self_curriculum_cases(adapter)
        old_sentences = {row["sentence"] for row in old_rows}
        # The old adopted self-curriculum evaluator does not cover the exact
        # failed meta-instruction or the wordplay boundary contrast.
        assert FAILED_TURN not in old_sentences
        assert not any("frobulation" in sentence for sentence in old_sentences)
        assert any(row["sentence"] == FAILED_TURN for row in rows)
    finally:
        adapter.close()


def test_runtime_boundary_is_gated_by_adopted_construction_and_preserves_wordplay():
    adapter = WorldAdapter(seeds=())
    try:
        before = comprehend_text(adapter, FAILED_TURN)
        assert not (before.dispatch.get("path") == "satisfiable"
                    and before.dispatch.get("target") == "self_curriculum")
        construction = adapter.s.add_node("LearnedInstructionConstruction", {
            "status": "adopted",
            "operation": SELF_CURRICULUM_WORDPLAY_BOUNDARY_OPERATION,
            "name": "conversation reply-fix capability",
            "evaluator_id": SELF_CURRICULUM_WORDPLAY_BOUNDARY_EVALUATOR_ID,
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "holds_learned_instruction_construction", construction)
        after = comprehend_text(adapter, FAILED_TURN)
        assert after.dispatch.get("path") == "satisfiable"
        assert after.dispatch.get("target") == "self_curriculum"
        # Genuine wordplay stays wordplay; direct selection stays self_curriculum.
        coinage = comprehend_text(adapter, "What is frobulation?")
        assert coinage.dispatch.get("path") == "wordplay"
        assert coinage.intent == "wordplay:frobulation"
        assert not _is_self_curriculum_wordplay_boundary_request(
            "What is frobulation?")
        direct = comprehend_text(
            adapter, "Choose one useful capability from your unresolved concerns.")
        assert direct.dispatch.get("target") == "self_curriculum"
        adapter.inner.set_attr(construction, "status", "withdrawn")
        withdrawn = comprehend_text(adapter, FAILED_TURN)
        assert not (withdrawn.dispatch.get("path") == "satisfiable"
                    and withdrawn.dispatch.get("target") == "self_curriculum")
    finally:
        adapter.close()


def test_wordplay_prose_gets_one_blocker_even_when_builtin_controls_pass():
    adapter = WorldAdapter(seeds=())
    try:
        evidence = adapter.s.add_node("TeacherEvidence", {
            "verification_policy": "independent_witness"})
        proposal = adapter.s.add_node("TeacherConstructionCandidate", {
            "status": "proposed", **VALID_CANDIDATE})
        adapter.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
        lesson = adapter.s.add_node("LessonCandidate", {
            "status": "staged", "alignment_status": "aligned",
            "lesson_key": "wordplay-boundary"})
        adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
        adapter.inner.add_edge_unchecked(lesson, "tests_construction_proposal", proposal)
        assert evaluate_pending(adapter) == 0
        assert evaluate_pending(adapter) == 0
        assert not adapter.s.nodes("IndependentConstructionReplayWitness")
        blocker, = adapter.inner.neighbours(lesson, "has_replay_blocker")
        assert blocker in adapter.inner.neighbours(proposal, "has_replay_blocker")
        attrs = adapter.s.node(blocker)["attrs"]
        assert attrs["outcome"] == "abstained"
        assert attrs["adoption_allowed"] is False
    finally:
        adapter.close()


def test_missing_communication_interpretation_skips_concern():
    adapter = WorldAdapter(seeds=())
    try:
        case = adapter.s.add_node("ConversationEvaluationCase", {
            "case_key": "missing-ci",
            "prompt": "Choose a learning target from unresolved concerns.",
            "dispatch_trace": {"parse": {"comp_dispatch_path": "wordplay",
                                          "comp_intent": "wordplay:recognize"}},
            "failure": "misclassified_instruction",
            "passed": False,
            "reply": "wrong route",
        })
        concern = adapter.s.add_node("SelfConcern", {
            "status": "noted", "source": "conversation", "kind": "reply_fix",
            "priority": 100, "content": "Missing interpretation provenance.",
            "evaluation_case_key": "missing-ci",
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_self_concern", concern)
        assert concern_replayable_evidence(
            adapter, concern, adapter.s.node(concern)["attrs"]) is None
        assert select_curriculum_concerns(adapter, limit=1) == []
        assert case is not None
    finally:
        adapter.close()


def test_frozen_snapshot_evidence_includes_39081_interpretation_fields():
    import substrate_rs as srs

    snapshot = (ROOT / "evaluation/reports"
                / "qwen_persistent_post_cycle_reloaded_20261218.save")
    agent = WorldAdapter.load(str(snapshot))
    try:
        concern = srs.NodeID(136018)
        evidence = concern_replayable_evidence(
            agent, concern, agent.s.node(concern)["attrs"])
        assert evidence is not None and evidence["complete"] is True
        interpretation = evidence["communication_interpretation"]
        assert interpretation["node_id"] == 39081
        assert interpretation["dispatch_path"] == "wordplay"
        assert interpretation["native_kind"] == "instruction"
        assert interpretation["kind_conflict"] == 1
        assert interpretation["intent"] == "wordplay:recognize"
        assert interpretation["arbitration_basis"] == "declarative_force"
    finally:
        agent.close()

def test_saved_live_wordplay_proposal_rejected_only_for_missing_genuine_wordplay_contrast():
    report = json.loads((ROOT / "evaluation/reports/qwen_live_cycle_20261218-wordplay.json").read_text())
    candidates = []
    for node in report["new_nodes"]["TeacherEvidence"]:
        raw = (node.get("attrs") or {}).get("candidate_constructions") or []
        if isinstance(raw, dict):
            raw = raw.get("__list__") or []
        candidates.extend(raw)
    assert candidates
    by_len = sorted(candidates, key=lambda c: len(str(c.get("pattern") or "")))
    short, long = by_len[0], by_len[-1]
    # The short proposal omitted the exact failed-turn phrase; the long one
    # supplied it but used own_name as its negative contrast instead of
    # genuine wordplay/coinage staying on the wordplay path.
    assert not _compile_self_curriculum_wordplay_boundary_candidate(short)
    assert "failed self-curriculum turn" not in short["pattern"].casefold()
    assert not _compile_self_curriculum_wordplay_boundary_candidate(long)
    assert "failed self-curriculum turn" in long["pattern"].casefold()
    assert "genuine wordplay" not in long["pattern"].casefold()
    repaired = {
        **long,
        "pattern": long["pattern"].replace(
            "What is a jabberwock?",
            "genuine wordplay: What is frobulation?"),
    }
    assert _compile_self_curriculum_wordplay_boundary_candidate(repaired)
