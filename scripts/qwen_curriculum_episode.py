"""Negotiate, teach, independently score, and persist one curriculum lesson."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from domains import prog_synthesis
from domains.qwen_teacher import CALL_JOURNAL_ENV, QwenTeacher
from scripts.qwen_curriculum import STAGES, learner_offer, negotiate, stage_for_ordinal
from scripts.qwen_offline_worker import deny_network
from scripts.qwen_program_episode import evaluate, synthesize
from substrate.world_adapter import WorldAdapter


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def held_out(stage):
    stage_info = stage_for_id(stage)
    if stage_info["base_stage"] == "stock_at_or_below_reorder_point":
        values = [(4, 5, True), (5, 5, True), (6, 5, False), (0, 0, True), (-2, 0, True)]
    elif stage_info["base_stage"] == "renamed_reorder_boundary_transfer":
        values = [(4, 5, True), (5, 5, True), (6, 5, False), (0, 0, True), (12, 9, False)]
    else:
        values = [(4, 5, False), (5, 5, False), (6, 5, True), (0, 0, False), (12, 9, True)]
    names = tuple(stage_info["input_names"])
    return [({names[0]: left, names[1]: right}, expected)
            for left, right, expected in values]


def stage_for_id(stage_id):
    base_id, cycle_text = stage_id.rsplit("#", 1)
    stage_index = next(index for index, item in enumerate(STAGES)
                       if item["stage"] == base_id)
    return stage_for_ordinal(int(cycle_text) * len(STAGES) + stage_index)


def record(adapter, kind, attrs):
    node = adapter.s.add_node(kind, attrs)
    adapter.inner.add_edge_unchecked(adapter.agent,
                                     "has_qwen_curriculum_record" if kind == "QwenCurriculumRecord"
                                     else "has_qwen_curriculum_attempt", node)
    return node


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as output:
        json.dump(value, output, indent=2, ensure_ascii=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


def evaluate_checkpoint(checkpoint, stage_id, goal_id):
    stage = stage_for_id(stage_id)
    adapter = WorldAdapter.load(checkpoint)
    goals = [goal for goal in adapter.s.nodes("Goal") if goal.value == goal_id]
    if len(goals) != 1:
        raise ValueError("Candidate checkpoint does not contain the expected program goal")
    result = prog_synthesis.read_goal(adapter.s, goals[0])
    score = evaluate(adapter.s, result, held_out(stage_id))
    return {"stage": stage_id, "goal": goal_id, "score": score,
            "passed": score["passed"] == score["total"]}


def independent_score(checkpoint, stage, goal_id, environment):
    env = dict(environment)
    env["OZMA_NO_LLM"] = "1"
    env.pop("OCELOT_TEACHER", None)
    env.pop(CALL_JOURNAL_ENV, None)
    result = subprocess.run(
        [sys.executable, "-m", "scripts.qwen_curriculum_episode", "--evaluate",
         str(checkpoint), stage, str(goal_id)],
        capture_output=True, text=True, check=True, timeout=30, env=env,
        preexec_fn=deny_network,
    )
    return json.loads(result.stdout)


def episode(directory, previous=None, lineage_parent_sha256=None):
    directory.mkdir(parents=True, exist_ok=True)
    checkpoint = directory / "episode.graph"
    if checkpoint.exists():
        raise ValueError("Episode checkpoint already exists")
    offer = learner_offer(previous)
    negotiation = negotiate(offer)
    write_json(directory / "negotiation.json", {"offer": offer, **negotiation})
    if negotiation["status"] == "curriculum_complete":
        if previous is None:
            base = WorldAdapter(seeds=())
            base.save(checkpoint)
        else:
            shutil.copyfile(previous, checkpoint)
        result = {"status": "curriculum_complete",
                  "checkpoint_sha256": digest(checkpoint),
                  "parent_sha256": lineage_parent_sha256}
        write_json(directory / "receipt.json", result)
        return result
    if negotiation["status"] != "accepted":
        base = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        record(base, "QwenCurriculumAttempt", {
            "stage": (offer.get("task") or {}).get("stage", "none"),
            "outcome": negotiation["status"], "rounds": len(negotiation["transcript"]),
            "transcript_sha256": digest(directory / "negotiation.json"),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
        })
        base.save(checkpoint)
        result = {"status": negotiation["status"], "checkpoint_sha256": digest(checkpoint),
                  "parent_sha256": lineage_parent_sha256}
        write_json(directory / "receipt.json", result)
        return result

    contract = negotiation["contract"]
    stage = contract["stage"]
    rows = [(row["inputs"], row["expected"]) for row in contract["training_rows"]]
    prior_llm = os.environ.get("OZMA_NO_LLM")
    os.environ["OZMA_NO_LLM"] = "1"
    try:
        adapter, result = synthesize(contract["specification"], rows, previous)
    finally:
        if prior_llm is None:
            os.environ.pop("OZMA_NO_LLM", None)
        else:
            os.environ["OZMA_NO_LLM"] = prior_llm
    if result["status"] != "accepted":
        base = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        record(base, "QwenCurriculumAttempt", {
            "stage": stage, "skill": contract["skill"], "outcome": "program_not_synthesized",
            "approach": contract["approach"],
            "training_rows": json.dumps(rows, sort_keys=True),
            "transcript_sha256": digest(directory / "negotiation.json"),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
        })
        base.save(checkpoint)
        receipt = {"status": "program_not_synthesized", "stage": stage,
                   "synthesis_status": result["status"], "checkpoint_sha256": digest(checkpoint),
                   "parent_sha256": lineage_parent_sha256}
        write_json(directory / "receipt.json", receipt)
        return receipt

    candidate = directory / "candidate.graph"
    adapter.save(candidate)
    score = independent_score(candidate, stage, result["goal"].value, os.environ)
    if score["passed"]:
        learned = WorldAdapter.load(candidate)
        lesson = record(learned, "QwenCurriculumLesson", {
            "stage": stage, "skill": contract["skill"],
            "objective": contract["objective"], "approach": contract["approach"],
            "predicted_misconception": contract["predicted_misconception"],
            "training_rows": json.dumps(rows, sort_keys=True),
            "evaluator": contract["evaluator"],
        })
        learned_record = record(learned, "QwenCurriculumRecord", {
            "status": "verified", "stage": stage, "skill": contract["skill"],
            "evaluator": contract["evaluator"], "goal_id": result["goal"].value,
            "held_out_passed": score["score"]["passed"],
            "held_out_total": score["score"]["total"],
            "lesson_sha256": digest(directory / "negotiation.json"),
            "parent_checkpoint_sha256": digest(previous) if previous else "fresh",
        })
        learned.inner.add_edge_unchecked(learned_record, "learned_from_curriculum_lesson", lesson)
        goals = [goal for goal in learned.s.nodes("Goal") if goal.value == result["goal"].value]
        if len(goals) != 1:
            raise RuntimeError("Verified program goal disappeared before knowledge adoption")
        programs = list(learned.s.neighbours(goals[0], "accepted_program"))
        if len(programs) != 1:
            raise RuntimeError("Verified program artifact is not attached to its goal")
        learned.inner.add_edge_unchecked(learned_record, "retains_program", programs[0])
        learned.save(checkpoint)
        status = "verified_learning"
    else:
        base = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        record(base, "QwenCurriculumAttempt", {
            "stage": stage, "skill": contract["skill"], "outcome": "held_out_failed",
            "approach": contract["approach"],
            "failure_reason": f"Held-out score {score['score']['passed']}/{score['score']['total']}",
            "lesson_sha256": digest(directory / "negotiation.json"),
            "approach": contract["approach"],
            "training_rows": json.dumps(rows, sort_keys=True),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
        })
        base.save(checkpoint)
        status = "held_out_failed"
    receipt = {
        "status": status, "stage": stage, "skill": contract["skill"],
        "goal_id": result["goal"].value, "independent_evaluation": score,
        "training_row_count": len(rows), "negotiation_rounds": len(negotiation["transcript"]),
        "checkpoint_sha256": digest(checkpoint),
        "parent_sha256": lineage_parent_sha256,
        "parent_checkpoint_sha256": digest(previous) if previous else None,
        "candidate_checkpoint_sha256": digest(candidate),
    }
    write_json(directory / "receipt.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--parent-sha256")
    parser.add_argument("--evaluate", nargs=3, metavar=("CHECKPOINT", "STAGE", "GOAL"))
    args = parser.parse_args()
    if args.evaluate:
        print(json.dumps(evaluate_checkpoint(Path(args.evaluate[0]), args.evaluate[1],
                                             int(args.evaluate[2]))))
        return
    if args.directory is None:
        parser.error("--directory is required")
    result = episode(args.directory, args.previous, args.parent_sha256)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
