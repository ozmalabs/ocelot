"""Unmatched staged lessons remain diagnosable without false replay claims."""

from domains.teacher_construction_replay import evaluate_pending
from substrate.world_adapter import WorldAdapter


def test_unmatched_staged_construction_gets_one_non_adoption_blocker():
    adapter = WorldAdapter(seeds=())
    evidence = adapter.s.add_node("TeacherEvidence", {
        "verification_policy": "independent_witness",
    })
    proposal = adapter.s.add_node("TeacherConstructionCandidate", {
        "status": "proposed",
        "name": "cross-family actionable request routing",
        "pattern": "An unsupported dispatch contract without a registered consumer.",
    })
    adapter.inner.add_edge_unchecked(evidence, "proposes_construction", proposal)
    lesson = adapter.s.add_node("LessonCandidate", {
        "status": "staged", "alignment_status": "aligned",
    })
    task = adapter.s.add_node("CognitiveTask", {
        "kind": "teacher_lesson_replay", "status": "awaiting_replay",
    })
    adapter.inner.add_edge_unchecked(lesson, "grounded_in_evidence", evidence)
    adapter.inner.add_edge_unchecked(lesson, "requires_replay", task)

    assert evaluate_pending(adapter) == 0
    blockers = list(adapter.inner.neighbours(proposal, "has_replay_blocker"))
    assert len(blockers) == 1
    blocker_attrs = adapter.s.node(blockers[0])["attrs"]
    assert blocker_attrs["status"] == "blocked"
    assert blocker_attrs["reason"] == "no_registered_independent_evaluator"
    assert blocker_attrs["adoption_allowed"] is False
    assert blockers[0] in adapter.inner.neighbours(lesson, "has_replay_blocker")
    assert adapter.s.node(lesson)["attrs"]["status"] == "staged"
    assert adapter.s.node(task)["attrs"]["status"] == "awaiting_replay"

    # The daemon calls the evaluator repeatedly; the same blockage must not
    # accumulate duplicate graph nodes or turn into a semantic failure.
    assert evaluate_pending(adapter) == 0
    assert len(list(adapter.inner.neighbours(
        proposal, "has_replay_blocker"))) == 1
    assert adapter.s.nodes("LessonReplay") == []
    adapter.close()
