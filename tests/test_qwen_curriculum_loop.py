"""Offline gates for negotiated Ocelot curriculum and retained learning."""
import hashlib
import json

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
