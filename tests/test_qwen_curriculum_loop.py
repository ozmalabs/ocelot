"""Offline gates for negotiated Ocelot curriculum and retained learning."""
import hashlib
import json

import pytest

from scripts import qwen_curriculum, qwen_curriculum_episode
from scripts.qwen_checkpoint_store import promote


def proposal_for(offer, *, corrupt_boundary=False):
    task = offer["task"]
    left, right = task["boundary"]
    values = [(2, 5), (5, 5), (8, 5), (0, 0)]
    rows = []
    for index, (a, b) in enumerate(values):
        expected = a > b if task["base_stage"] == "strictly_above_limit" else a <= b
        if corrupt_boundary and index == 1:
            expected = not expected
        rows.append({"inputs": {left: a, right: b}, "expected": expected})
    skill = offer["needs"][0]["skill"]
    return {
        "skill": skill, "objective": task["objective"],
        "approach": "Contrast examples below, at, and above the decision boundary.",
        "training_rows": rows,
        "predicted_misconception": "Confusing strict and inclusive comparisons.",
        "evaluator": offer["evaluators"][skill],
    }


def _offer_checkpoint(path, previous, index):
    # The fixed pilot is idle without an explicit graph-authored need.
    from substrate.world_adapter import WorldAdapter
    agent = WorldAdapter.load(previous) if previous else WorldAdapter(seeds=())
    for node in agent.s.nodes('SelfConcern'):
        if agent.s.node(node)['attrs'].get('qwen_curriculum_offer'):
            agent.inner.set_attr(node, 'status', 'resolved')
    task = qwen_curriculum.stage_for_ordinal(index)
    agent.s.add_node('SelfConcern', {'status': 'noted', 'qwen_curriculum_offer': {
        'task': task, 'skill': task['skill'], 'evaluator': task['evaluator'],
        'reason': 'Check boundary transfer on an unseen argument pair.'}})
    agent.save(path)
    return path


def test_no_graph_offer_does_not_start_teaching():
    offer = qwen_curriculum.learner_offer(None)
    assert qwen_curriculum.negotiate(offer)['status'] == 'curriculum_complete'


def test_ocelot_counters_wrong_qwen_example_then_accepts_correction(tmp_path):
    offer = qwen_curriculum.learner_offer(_offer_checkpoint(tmp_path / 'start', None, 0))

    class RevisingTeacher:
        calls = 0

        def propose_curriculum(self, _offer, *, counteroffer=None):
            self.calls += 1
            return proposal_for(offer, corrupt_boundary=self.calls == 1)

    teacher = RevisingTeacher()
    result = qwen_curriculum.negotiate(offer, teacher)
    assert result["status"] == "accepted"
    assert teacher.calls == 2
    assert result["transcript"][0]["ocelot_decision"]["decision"] == "counter"
    assert result["transcript"][1]["ocelot_decision"]["decision"] == "accept"


def test_ambiguous_role_evidence_abstains():
    class ConstantProgramSubstrate:
        class Inner:
            @staticmethod
            def evaluate(_term, environment):
                return {"halted": True, "trap": None,
                        "result": environment["inputs"]["answer"]}
        _inner = Inner()

    with pytest.raises(ValueError, match="supports 2 unique role bindings"):
        qwen_curriculum_episode._infer_role_bindings(
            {"type": "Lit", "value": True}, ("first", "second"),
            ("left", "right"),
            [({"left": "same", "right": "same", "answer": True}, True)],
            ConstantProgramSubstrate())


def test_role_binding_search_abstains_above_candidate_limit():
    roles = tuple(f"role_{index}" for index in range(6))
    with pytest.raises(ValueError, match="720 mappings; limit is 120"):
        qwen_curriculum_episode._infer_role_bindings(
            {"type": "Lit", "value": True}, roles, roles,
            [({"answer": True}, True)], object())


def test_successive_lessons_build_on_checkpoint_across_name_transfer(tmp_path, monkeypatch):
    class LocalTeacher:
        def propose_curriculum(self, offer, *, counteroffer=None):
            return proposal_for(offer)

    monkeypatch.setattr(
        qwen_curriculum_episode, "negotiate",
        lambda offer: qwen_curriculum.negotiate(offer, LocalTeacher()),
    )
    parent = None
    for index in range(4):
        directory = tmp_path / f"lesson-{index}"
        parent = _offer_checkpoint(tmp_path / f'offer-{index}', parent, index)
        receipt = qwen_curriculum_episode.episode(directory, parent)
        assert receipt["status"] == "verified_learning"
        assert receipt["independent_evaluation"]["score"] == {"passed": 5, "total": 5}
        parent = directory / "episode.graph"

    nodes = json.loads(parent.read_text())["graph"]["nodes"]
    records = [node["attrs"] for node in nodes if node["type"] == "QwenCurriculumRecord"]
    lessons = [node["attrs"] for node in nodes if node["type"] == "QwenCurriculumLesson"]
    assert [record["stage"] for record in records] == [
        "stock_at_or_below_reorder_point#0",
        "renamed_reorder_boundary_transfer#0",
        "strictly_above_limit#0",
        "stock_at_or_below_reorder_point#1",
    ]
    assert len(lessons) == 4
    assert "on_hand" in lessons[-1]["training_rows"]


def test_retained_procedure_candidate_enables_renamed_later_learning(tmp_path, monkeypatch):
    from substrate.world_adapter import WorldAdapter

    teacher_requests = []

    class LocalTeacher:
        def propose_curriculum(self, offer, *, counteroffer=None):
            teacher_requests.append(offer["needs"][0]["skill"])
            return proposal_for(offer)

    monkeypatch.setattr(
        qwen_curriculum_episode, "negotiate",
        lambda offer: qwen_curriculum.negotiate(offer, LocalTeacher()),
    )
    source_offer = _offer_checkpoint(tmp_path / "source-offer", None, 0)
    source_dir = tmp_path / "source"
    source_receipt = qwen_curriculum_episode.episode(source_dir, source_offer)
    assert source_receipt["status"] == "verified_learning"
    source_checkpoint = source_dir / "episode.graph"

    target_offer = _offer_checkpoint(tmp_path / "target-offer", source_checkpoint, 1)
    target_dir = tmp_path / "target"
    target_receipt = qwen_curriculum_episode.episode(
        target_dir, target_offer, reuse_source_stage_id=
        "stock_at_or_below_reorder_point#0", source_example_stage_id=
        "stock_at_or_below_reorder_point#0")
    assert target_receipt["status"] == "verified_learning"
    assert target_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert target_receipt["work"]["teacher_proposal_rounds"] == 1
    assert target_receipt["work"]["additional_source_example_rows"] == 4
    assert target_receipt["work"]["enumerator_candidates_tested"] == 0.0
    assert target_receipt["work"]["explicit_procedure_source_selection"] == 1

    learned = WorldAdapter.load(target_dir / "episode.graph")
    source_records = [record for record in learned.s.nodes("QwenCurriculumRecord")
                      if learned.s.node(record)["attrs"].get("stage") ==
                      "stock_at_or_below_reorder_point#0"]
    target_records = [record for record in learned.s.nodes("QwenCurriculumRecord")
                      if learned.s.node(record)["attrs"].get("stage") ==
                      "renamed_reorder_boundary_transfer#0"]
    assert len(source_records) == len(target_records) == 1
    source_programs = learned.inner.neighbours(source_records[0], "retains_program")
    assert len(source_programs) == 1
    source_candidates = learned.inner.neighbours(
        target_records[0], "learned_with_program_reuse_candidate")
    assert len(source_candidates) == 1
    candidate = source_candidates[0]
    attrs = learned.s.node(candidate)["attrs"]
    assert attrs["status"] == "native_accepted"
    assert attrs["source_stage_id"] == "stock_at_or_below_reorder_point#0"
    assert attrs["target_stage_id"] == "renamed_reorder_boundary_transfer#0"
    assert attrs["source_observation_count"] == 4
    assert attrs["role_binding_evidence"] == \
        "unique_native_execution_match_on_target_examples"
    assert attrs["role_binding_target_example_count"] == 4
    assert attrs["revision_operator"] == "identity"
    assert json.loads(attrs["role_bindings"]) == {
        "reorder_at": "minimum", "stock": "available"}
    assert learned.inner.neighbours(candidate, "derived_from_program") == source_programs
    assert len(learned.inner.neighbours(candidate, "uses_source_observation")) == 4

    # The target skill remains usable after checkpoint reload, without a
    # teacher or source transcript. The independent scorer executes the
    # retained target program over its held-out renamed arguments.
    replay = qwen_curriculum_episode.evaluate_checkpoint(
        target_dir / "episode.graph", "renamed_reorder_boundary_transfer#0",
        learned.s.node(target_records[0])["attrs"]["goal_id"])
    assert replay["score"] == {"passed": 5, "total": 5}
    source_replay = qwen_curriculum_episode.evaluate_checkpoint(
        target_dir / "episode.graph", "stock_at_or_below_reorder_point#0",
        learned.s.node(source_records[0])["attrs"]["goal_id"])
    assert source_replay["score"] == {"passed": 5, "total": 5}

    # Matched selective-withdrawal/examples-only arm: retain the source lesson
    # and its rows, but remove the accepted-program edges used to retrieve the
    # abstraction. Give the arm the same source examples and target teacher
    # proposal under the same engine and evaluator.
    withdrawn = WorldAdapter.load(source_checkpoint)
    withdrawn_source_record = next(record for record in
        withdrawn.s.nodes("QwenCurriculumRecord")
        if withdrawn.s.node(record)["attrs"].get("stage") ==
        "stock_at_or_below_reorder_point#0")
    withdrawn_program = withdrawn.inner.neighbours(
        withdrawn_source_record, "retains_program")[0]
    withdrawn.inner.remove_edge(
        withdrawn_source_record, "retains_program", withdrawn_program)
    source_goals = withdrawn.s.in_neighbours(withdrawn_program, "accepted_program")
    assert len(source_goals) == 1
    withdrawn.inner.remove_edge(source_goals[0], "accepted_program", withdrawn_program)
    withdrawn_checkpoint = tmp_path / "withdrawn.graph"
    withdrawn.save(withdrawn_checkpoint)
    examples_offer = _offer_checkpoint(
        tmp_path / "examples-offer", withdrawn_checkpoint, 1)
    examples_dir = tmp_path / "examples-only"
    examples_receipt = qwen_curriculum_episode.episode(
        examples_dir, examples_offer,
        source_example_stage_id="stock_at_or_below_reorder_point#0")
    assert examples_receipt["status"] == "verified_learning"
    assert examples_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert examples_receipt["work"]["teacher_proposal_rounds"] == 1
    assert examples_receipt["work"]["additional_source_example_rows"] == 4
    assert examples_receipt["work"]["explicit_procedure_source_selection"] == 0
    examples_learned = WorldAdapter.load(examples_dir / "episode.graph")
    examples_source_record = next(record for record in
        examples_learned.s.nodes("QwenCurriculumRecord")
        if examples_learned.s.node(record)["attrs"].get("stage") ==
        "stock_at_or_below_reorder_point#0")
    assert not examples_learned.inner.neighbours(
        examples_source_record, "retains_program")
    examples_source_replay = qwen_curriculum_episode.evaluate_checkpoint(
        examples_dir / "episode.graph", "stock_at_or_below_reorder_point#0",
        examples_learned.s.node(examples_source_record)["attrs"]["goal_id"])
    assert examples_source_replay["score"] == {"passed": 0, "total": 5}
    examples_target_record = next(record for record in
        examples_learned.s.nodes("QwenCurriculumRecord")
        if examples_learned.s.node(record)["attrs"].get("stage") ==
        "renamed_reorder_boundary_transfer#0")
    examples_target_lesson = examples_learned.inner.neighbours(
        examples_target_record, "learned_from_curriculum_lesson")[0]
    assert examples_learned.s.node(examples_target_lesson)["attrs"][
        "source_example_stage_id"] == "stock_at_or_below_reorder_point#0"

    # Fresh target control: same target teacher rows, without the source
    # procedure or source observations.
    fresh_offer = _offer_checkpoint(tmp_path / "fresh-offer", None, 1)
    fresh_dir = tmp_path / "fresh"
    fresh_receipt = qwen_curriculum_episode.episode(fresh_dir, fresh_offer)
    assert fresh_receipt["status"] == "verified_learning"
    assert fresh_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert fresh_receipt["work"]["teacher_proposal_rounds"] == 1
    assert fresh_receipt["work"]["additional_source_example_rows"] == 0
    assert fresh_receipt["work"]["explicit_procedure_source_selection"] == 0

    def enumerate_work(checkpoint, stage_id):
        graph = WorldAdapter.load(checkpoint)
        record = next(record for record in graph.s.nodes("QwenCurriculumRecord")
                      if graph.s.node(record)["attrs"].get("stage") == stage_id)
        goal_id = graph.s.node(record)["attrs"]["goal_id"]
        goal = next(goal for goal in graph.s.nodes("Goal") if goal.value == goal_id)
        return float(graph.s.node(goal)["attrs"].get("ps_enum_tested", 0.0))

    reuse_work = enumerate_work(target_dir / "episode.graph",
                                "renamed_reorder_boundary_transfer#0")
    examples_work = enumerate_work(examples_dir / "episode.graph",
                                   "renamed_reorder_boundary_transfer#0")
    fresh_work = enumerate_work(fresh_dir / "episode.graph",
                                "renamed_reorder_boundary_transfer#0")
    assert reuse_work == 0.0
    assert examples_work > 0.0
    assert fresh_work > 0.0
    assert target_receipt["work"]["enumerator_candidates_tested"] == reuse_work
    assert examples_receipt["work"]["enumerator_candidates_tested"] == examples_work
    assert fresh_receipt["work"]["enumerator_candidates_tested"] == fresh_work
    assert len(teacher_requests) == 4


def test_native_learner_expands_boolean_procedure_for_changed_relation(
        tmp_path, monkeypatch):
    from substrate.world_adapter import WorldAdapter

    class LocalTeacher:
        def propose_curriculum(self, offer, *, counteroffer=None):
            return proposal_for(offer)

    monkeypatch.setattr(
        qwen_curriculum_episode, "negotiate",
        lambda offer: qwen_curriculum.negotiate(offer, LocalTeacher()),
    )
    source_offer = _offer_checkpoint(tmp_path / "source-offer", None, 0)
    source_dir = tmp_path / "source"
    source_receipt = qwen_curriculum_episode.episode(source_dir, source_offer)
    assert source_receipt["status"] == "verified_learning"
    source_checkpoint = source_dir / "episode.graph"

    target_offer = _offer_checkpoint(tmp_path / "changed-relation-offer",
                                     source_checkpoint, 2)
    target_dir = tmp_path / "changed-relation"
    receipt = qwen_curriculum_episode.episode(
        target_dir, target_offer,
        reuse_source_stage_id="stock_at_or_below_reorder_point#0")
    assert receipt["status"] == "verified_learning"
    assert receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}

    retained = WorldAdapter.load(target_dir / "episode.graph")
    candidates = [candidate for candidate in retained.s.nodes("ProgramReuseCandidate")
                  if retained.s.node(candidate)["attrs"].get("target_stage_id") ==
                  "strictly_above_limit#0"]
    assert len(candidates) == 1
    candidate_attrs = retained.s.node(candidates[0])["attrs"]
    assert candidate_attrs["status"] == "native_accepted"
    assert candidate_attrs["revision_operator"] == "boolean_complement"
    assert candidate_attrs["role_binding_candidate_count"] == 4
    assert json.loads(candidate_attrs["role_bindings"]) == {
        "reorder_at": "limit", "stock": "usage"}
    replay = qwen_curriculum_episode.evaluate_checkpoint(
        target_dir / "episode.graph", "strictly_above_limit#0",
        receipt["goal_id"])
    assert replay["score"] == {"passed": 5, "total": 5}
    source_record = next(record for record in retained.s.nodes("QwenCurriculumRecord")
                         if retained.s.node(record)["attrs"].get("stage") ==
                         "stock_at_or_below_reorder_point#0")
    source_programs = retained.inner.neighbours(source_record, "retains_program")
    assert len(source_programs) == 1
    assert candidate_attrs["source_program_id"] == str(source_programs[0])
    assert len(retained.inner.neighbours(candidates[0], "uses_source_observation")) == 4
    source_goal_id = retained.s.node(source_record)["attrs"]["goal_id"]
    assert qwen_curriculum_episode.evaluate_checkpoint(
        target_dir / "episode.graph", "stock_at_or_below_reorder_point#0",
        source_goal_id)["score"] == {"passed": 5, "total": 5}

    # Independent rediscovery sees the same later task and held-out cases.
    fresh_offer = _offer_checkpoint(tmp_path / "independent-offer", None, 2)
    fresh_dir = tmp_path / "independent"
    fresh_receipt = qwen_curriculum_episode.episode(fresh_dir, fresh_offer)
    assert fresh_receipt["status"] == "verified_learning"
    assert fresh_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert fresh_receipt["work"]["teacher_proposal_rounds"] == \
        receipt["work"]["teacher_proposal_rounds"]
    assert receipt["work"]["explicit_procedure_source_selection"] == 1
    assert fresh_receipt["work"]["explicit_procedure_source_selection"] == 0
    assert receipt["work"]["role_binding_candidates_tested"] == 4
    assert receipt["work"]["enumerator_candidates_tested"] == 0.0
    assert fresh_receipt["work"]["enumerator_candidates_tested"] > 0.0
    assert source_receipt["work"]["teacher_proposal_rounds"] == \
        receipt["work"]["teacher_proposal_rounds"]


def test_expanded_retained_procedure_enables_a_third_later_learning_cycle(
        tmp_path, monkeypatch):
    """A learned revision must help acquire another skill after it is retained."""
    from substrate.world_adapter import WorldAdapter

    class LocalTeacher:
        def __init__(self):
            self.calls_by_stage = {}

        def propose_curriculum(self, offer, *, counteroffer=None):
            stage_id = offer["task"]["stage"]
            self.calls_by_stage[stage_id] = self.calls_by_stage.get(stage_id, 0) + 1
            mistaken = (stage_id == "stock_at_or_below_reorder_point#1"
                        and self.calls_by_stage[stage_id] == 1)
            proposal = proposal_for(offer, corrupt_boundary=mistaken)
            proposal.update({
                "teacher_source": "qwen4-35b-local",
                "teacher_source_trust": "trusted",
            })
            return proposal

    monkeypatch.setattr(
        qwen_curriculum_episode, "negotiate",
        lambda offer: qwen_curriculum.negotiate(offer, LocalTeacher()),
    )

    source_offer = _offer_checkpoint(tmp_path / "source-offer", None, 0)
    source_dir = tmp_path / "source"
    source_receipt = qwen_curriculum_episode.episode(source_dir, source_offer)
    assert source_receipt["status"] == "verified_learning"

    # First transfer revises the inclusive source procedure into a strict
    # comparator. This retained revision becomes the source of the third task.
    revision_offer = _offer_checkpoint(
        tmp_path / "revision-offer", source_dir / "episode.graph", 2)
    revision_dir = tmp_path / "revision"
    revision_receipt = qwen_curriculum_episode.episode(
        revision_dir, revision_offer,
        reuse_source_stage_id="stock_at_or_below_reorder_point#0")
    assert revision_receipt["status"] == "verified_learning"
    revision_graph = WorldAdapter.load(revision_dir / "episode.graph")
    revision_record = next(record for record in revision_graph.s.nodes(
        "QwenCurriculumRecord") if revision_graph.s.node(record)["attrs"].get(
            "stage") == "strictly_above_limit#0")
    revision_candidates = revision_graph.inner.neighbours(
        revision_record, "learned_with_program_reuse_candidate")
    assert len(revision_candidates) == 1
    assert revision_graph.s.node(revision_candidates[0])["attrs"][
        "revision_operator"] == "boolean_complement"

    revised_source_id = "strictly_above_limit#0"
    later_stage_id = "stock_at_or_below_reorder_point#1"
    later_offer = _offer_checkpoint(
        tmp_path / "later-offer", revision_dir / "episode.graph", 3)
    later_dir = tmp_path / "later"
    later_receipt = qwen_curriculum_episode.episode(
        later_dir, later_offer, reuse_source_stage_id=revised_source_id)
    assert later_receipt["status"] == "verified_learning"
    assert later_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert later_receipt["work"]["explicit_procedure_source_selection"] == 1
    assert later_receipt["work"]["role_binding_candidates_tested"] == 4
    assert later_receipt["work"]["enumerator_candidates_tested"] == 0.0
    assert later_receipt["work"]["revision_operator"] == "boolean_complement"
    assert later_receipt["work"]["revision_simplification_count"] == 1.0

    retained = WorldAdapter.load(later_dir / "episode.graph")
    source_record = next(record for record in retained.s.nodes("QwenCurriculumRecord")
                         if retained.s.node(record)["attrs"].get("stage") == revised_source_id)
    later_record = next(record for record in retained.s.nodes("QwenCurriculumRecord")
                        if retained.s.node(record)["attrs"].get("stage") == later_stage_id)
    source_programs = retained.inner.neighbours(source_record, "retains_program")
    later_programs = retained.inner.neighbours(later_record, "retains_program")
    reuse_candidates = retained.inner.neighbours(
        later_record, "learned_with_program_reuse_candidate")
    assert len(source_programs) == len(later_programs) == len(reuse_candidates) == 1
    assert retained.s.node(reuse_candidates[0])["attrs"]["status"] == "native_accepted"
    assert retained.s.node(reuse_candidates[0])["attrs"][
        "revision_operator"] == "boolean_complement"
    assert retained.s.node(reuse_candidates[0])["attrs"][
        "revision_simplification_count"] == 1
    assert retained.s.node(reuse_candidates[0])["attrs"]["source_program_id"] == \
        str(source_programs[0])
    assert len(retained.inner.neighbours(
        reuse_candidates[0], "uses_source_observation")) == 4

    lessons = retained.inner.neighbours(later_record, "learned_from_curriculum_lesson")
    assert len(lessons) == 1
    teacher_reviews = retained.inner.neighbours(lessons[0], "has_teacher_claim_review")
    assert len(teacher_reviews) == 1
    teacher_review = retained.s.node(teacher_reviews[0])["attrs"]
    assert teacher_review["teacher_source"] == "qwen4-35b-local"
    assert teacher_review["teacher_source_trust"] == "trusted"
    assert teacher_review["independent_review_method"] == "ocelot_curriculum_oracle"
    assert teacher_review["review_decision"] == "counter"
    assert "specific example labels" in teacher_review["review_reason"]
    assert teacher_review["countered_round"] == 1
    assert teacher_review["corrected_by_round"] == 2
    assert teacher_review["correction_accepted"] is True
    counterexamples = json.loads(teacher_review["counterexamples"])
    assert counterexamples == [{
        "row": 2, "inputs": {"on_hand": 5, "restock_level": 5},
        "proposed": False, "oracle": True,
    }]
    corrected = json.loads(teacher_review["corrected_proposal"])
    assert corrected["training_rows"][1]["expected"] is True

    # Both the revision that enabled this acquisition and the earlier skill
    # remain usable after reload, with the teacher and transcript unavailable.
    for stage_id in (revised_source_id, later_stage_id,
                     "stock_at_or_below_reorder_point#0"):
        record = next(record for record in retained.s.nodes("QwenCurriculumRecord")
                      if retained.s.node(record)["attrs"].get("stage") == stage_id)
        replay = qwen_curriculum_episode.evaluate_checkpoint(
            later_dir / "episode.graph", stage_id,
            retained.s.node(record)["attrs"]["goal_id"])
        assert replay["score"] == {"passed": 5, "total": 5}

    # Matched examples-only arm: retain the same source observations while
    # withdrawing only the revised source abstraction.
    examples_parent = WorldAdapter.load(revision_dir / "episode.graph")
    examples_source = next(record for record in examples_parent.s.nodes(
        "QwenCurriculumRecord") if examples_parent.s.node(record)["attrs"].get(
            "stage") == revised_source_id)
    examples_program = examples_parent.inner.neighbours(
        examples_source, "retains_program")[0]
    examples_parent.inner.remove_edge(
        examples_source, "retains_program", examples_program)
    examples_goals = examples_parent.s.in_neighbours(examples_program, "accepted_program")
    assert len(examples_goals) == 1
    examples_parent.inner.remove_edge(
        examples_goals[0], "accepted_program", examples_program)
    examples_checkpoint = tmp_path / "examples-parent.graph"
    examples_parent.save(examples_checkpoint)
    examples_offer = _offer_checkpoint(
        tmp_path / "examples-offer", examples_checkpoint, 3)
    examples_dir = tmp_path / "examples-only"
    examples_receipt = qwen_curriculum_episode.episode(
        examples_dir, examples_offer, source_example_stage_id=revised_source_id)
    # These source examples describe the strict relation and conflict with the
    # inclusive target. With no retained abstraction to revise, the bounded
    # native learner must expose the conflict and abstain.
    assert examples_receipt["status"] == "program_not_synthesized"
    assert examples_receipt["synthesis_status"] == "gapped"
    assert examples_receipt["work"]["explicit_procedure_source_selection"] == 0
    assert examples_receipt["work"]["additional_source_example_rows"] == 4
    assert examples_receipt["work"]["enumerator_candidates_tested"] == 200000.0
    examples_graph = WorldAdapter.load(examples_dir / "episode.graph")
    examples_source_record = next(record for record in examples_graph.s.nodes(
        "QwenCurriculumRecord") if examples_graph.s.node(record)["attrs"].get(
            "stage") == revised_source_id)
    assert not examples_graph.inner.neighbours(
        examples_source_record, "retains_program")
    examples_attempts = [attempt for attempt in examples_graph.s.nodes(
        "QwenCurriculumAttempt") if examples_graph.s.node(attempt)["attrs"].get(
            "outcome") == "program_not_synthesized"]
    assert len(examples_attempts) == 1
    failed_claim_reviews = examples_graph.inner.neighbours(
        examples_attempts[0], "has_teacher_claim_review")
    assert len(failed_claim_reviews) == 1
    assert examples_graph.s.node(failed_claim_reviews[0])["attrs"][
        "counterexamples"] == teacher_review["counterexamples"]

    # Fresh control gets the same later task and evaluator with no prior skill.
    fresh_offer = _offer_checkpoint(tmp_path / "fresh-offer", None, 3)
    fresh_dir = tmp_path / "fresh"
    fresh_receipt = qwen_curriculum_episode.episode(fresh_dir, fresh_offer)
    assert fresh_receipt["status"] == "verified_learning"
    assert fresh_receipt["independent_evaluation"]["score"] == {
        "passed": 5, "total": 5}
    assert fresh_receipt["work"]["explicit_procedure_source_selection"] == 0
    assert fresh_receipt["work"]["additional_source_example_rows"] == 0
    assert fresh_receipt["work"]["enumerator_candidates_tested"] > 0.0
    assert (later_receipt["work"]["teacher_proposal_rounds"] ==
            examples_receipt["work"]["teacher_proposal_rounds"] ==
            fresh_receipt["work"]["teacher_proposal_rounds"])


def test_checkpoint_store_recovers_a_valid_prefix_after_restart(tmp_path):
    state = tmp_path / "state"
    run = state / "runs" / "batch-a"
    run.mkdir(parents=True)
    (run / "run.json").write_text(json.dumps({"initial_checkpoint_sha256": None}))
    first = run / "episode-000"
    first.mkdir()
    first_bytes = b"first verified graph"
    (first / "episode.graph").write_bytes(first_bytes)
    first_sha = hashlib.sha256(first_bytes).hexdigest()
    (first / "receipt.json").write_text(json.dumps({
        "status": "verified_learning", "checkpoint_sha256": first_sha,
        "parent_sha256": None,
    }))
    second = run / "episode-001"
    second.mkdir()
    second_bytes = b"second verified graph"
    (second / "episode.graph").write_bytes(second_bytes)
    second_sha = hashlib.sha256(second_bytes).hexdigest()
    (second / "receipt.json").write_text(json.dumps({
        "status": "no_agreement", "checkpoint_sha256": second_sha,
        "parent_sha256": first_sha,
    }))

    state.mkdir(exist_ok=True)
    (state / "learner.graph").write_bytes(first_bytes)
    result = promote(state, run)

    assert result["promoted"] is True
    assert (state / "learner.graph").read_bytes() == second_bytes
    assert (state / "learner.previous.graph").read_bytes() == first_bytes
