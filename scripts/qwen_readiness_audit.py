"""Audit a completed supervised Qwen readiness trial from its saved receipts."""
import argparse
import json
from pathlib import Path

from scripts.qwen_relation_batch import ARTIFACT_LIMIT, digest, model_calls
from scripts.qwen_slot_budget import SLOT_COST


ARMS = ("practice", "fixed", "adaptive")


def read(path):
    return json.loads(path.read_text())


def audit_arm(path, summary, variant, arm):
    manifest = read(path / "run.json")
    if (
        manifest["variant"] != variant or not manifest["mixed"]
        or manifest["adaptive"] != (arm == "adaptive")
        or manifest["practice"] != (arm == "practice")
        or bool(manifest["model_shards"]) != (arm != "practice")
    ):
        raise ValueError(f"Unexpected trial configuration in {path}")
    parent = None
    seen_programs = set()
    seen_sensors = set()
    expected_retention = {
        "retained": {"activated": True, "teacher_requests": 0},
        "withdrawn": {"activated": False, "teacher_requests": 1},
        "unseen": {"activated": False, "teacher_requests": 1},
    }
    for index, family in enumerate(summary["episodes"]):
        directory = path / f"episode-{index:03d}"
        receipt = read(directory / "receipt.json")
        result = receipt["result"]
        actual_family = "programming" if "goal" in result else "language"
        if (
            receipt["status"] != "completed" or actual_family != family
            or receipt["parent_sha256"] != parent
            or receipt["sha256"] != digest(directory / "episode.graph")
        ):
            raise ValueError(f"Invalid slot or checkpoint lineage in {directory}")
        if actual_family == "programming":
            seen_programs.add(str(result["goal"]))
        if actual_family == "language":
            sensor = result["observation"]["object"]
            if any(relation["object"] == sensor and relation["status"] == "adopted"
                   for relation in result["restored_relations"]):
                seen_sensors.add(sensor)
        language_scores = result.get("language_retention", {})
        if language_scores.keys() != seen_sensors or any(
            score != expected_retention for score in language_scores.values()
        ):
            raise ValueError(f"Incorrect or incomplete language replay in {directory}")
        scores = result.get("program_retention", {})
        if scores.keys() != seen_programs or any(
            score["total"] < 1 or score["passed"] != score["total"]
            for score in scores.values()
        ):
            raise ValueError(f"Incorrect or incomplete programming replay in {directory}")
        parent = receipt["sha256"]
    if parent is None or parent != summary["checkpoint_sha256"]:
        raise ValueError(f"Final checkpoint mismatch in {path}")
    return manifest


def audit_current_batch(directory):
    manifest = read(directory / "run.json")
    repository = Path(__file__).resolve().parents[1]
    if not manifest["mixed"] or not manifest["quantity"] or manifest["practice"]:
        raise ValueError("Expected a mixed teaching batch with quantity lessons")
    for path, expected in manifest["inputs"].items():
        if digest(repository / path) != expected:
            raise ValueError(f"Current source differs from the batch input {path}")
    slots = sorted(directory.glob("episode-*"))
    receipts = [read(slot / "receipt.json") for slot in slots]
    if not receipts or len(receipts) > 20:
        raise ValueError("Missing or excessive slot count")
    summary = {
        "episodes": ["programming" if "goal" in receipt["result"] else "language" for receipt in receipts],
        "checkpoint_sha256": receipts[-1]["sha256"],
    }
    audit_arm(directory, summary, manifest["variant"], "adaptive" if manifest["adaptive"] else "fixed")
    calls = prompt_tokens = completion_tokens = 0
    expected_operations = set()
    graph_sizes = []
    for index, (slot, receipt) in enumerate(zip(slots, receipts)):
        operation = f"qwen-slot:{index}"
        funding = receipt["funding"]
        if (funding["operation_id"] != operation or funding["status"] != "approved"
                or funding["debited_epoch"] != index or funding["cost"] != SLOT_COST):
            raise ValueError(f"Missing native budget debit in {slot}")
        expected_operations.add(operation)
        checkpoint = read(slot / "episode.graph")["graph"]
        requests = [node["attrs"] for node in checkpoint["nodes"]
                    if node["type"] == "ThinkingBudgetRequest"
                    and node["attrs"].get("requester_kind") == "qwen_teaching_slot"]
        if (len(requests) != len(expected_operations)
                or {item["operation_id"] for item in requests} != expected_operations
                or funding not in requests):
            raise ValueError(f"Checkpoint does not preserve exactly one debit per slot in {slot}")
        graph_sizes.append(len(checkpoint["nodes"]))
        if receipt["model_calls"] != model_calls(slot):
            raise ValueError(f"Model debit mismatch in {slot}")
        calls += receipt["model_calls"]
        events = [json.loads(line) for line in (slot / "model-calls.jsonl").read_text().splitlines()]
        sent = [event["call"] for event in events if event["status"] == "dispatched"]
        finished = [event["call"] for event in events if event["status"] == "received"]
        if sent != finished or any(event.get("completion_tokens", 0) > 1024 for event in events):
            raise ValueError(f"Incomplete model accounting or token limit exceeded in {slot}")
        prompt_tokens += sum(event.get("prompt_tokens", 0) for event in events)
        completion_tokens += sum(event.get("completion_tokens", 0) for event in events)
    artifacts = sum(file.stat().st_size for slot in slots for file in slot.iterdir() if file.is_file())
    if calls > 60 or artifacts > ARTIFACT_LIMIT:
        raise ValueError("Batch exceeded its model-call or artifact budget")
    result = receipts[-1]["result"]
    if not result.get("language_retention") or not result.get("program_retention"):
        raise ValueError("The final checkpoint lacks evidence from both domains")
    return {
        "complete": True, "slots": len(slots), "final_checkpoint": receipts[-1]["sha256"],
        "graph_nodes_per_slot": graph_sizes, "artifact_bytes": artifacts,
        "model_calls": calls, "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
        "language_retention": result["language_retention"], "program_retention": result["program_retention"],
    }


def audit(directory, variants):
    comparison = read(directory / "comparison.json")
    assessments = {}
    for variant in variants:
        summaries = comparison.get(str(variant), {})
        missing = [arm for arm in ARMS if arm not in summaries]
        if missing:
            assessments[str(variant)] = {"missing_arms": missing}
            continue
        if len({len(summaries[arm]["episodes"]) for arm in ARMS}) != 1:
            raise ValueError(f"Unequal episode allocations for variant {variant}")
        manifests = {
            arm: audit_arm(directory / f"variant-{variant}" / arm, summaries[arm], variant, arm)
            for arm in ARMS
        }
        if any(manifests[arm]["inputs"] != manifests["fixed"]["inputs"] for arm in ARMS):
            raise ValueError(f"Source provenance differs between arms for variant {variant}")
        if manifests["fixed"]["model_shards"] != manifests["adaptive"]["model_shards"]:
            raise ValueError(f"Model provenance differs between arms for variant {variant}")

        language = {arm: summaries[arm]["language_exact_scope"]["retained"]["activated"]
                    for arm in ARMS}
        program = {arm: summaries[arm]["program_transfer"]["trained"]["held_out"]
                   for arm in ARMS}
        if len({score["total"] for score in program.values()}) != 1:
            raise ValueError(f"Probe counts differ between arms for variant {variant}")
        assessments[str(variant)] = {
            "language_reuse": language,
            "taught_language_advantage_over_practice": (
                language["fixed"] and language["adaptive"] and not language["practice"]
            ),
            "program_transfer": program,
            "adaptive_program_advantage_over_fixed": (
                program["adaptive"]["passed"] > program["fixed"]["passed"]
            ),
        }

    complete = all("missing_arms" not in item for item in assessments.values())
    return {
        "complete": complete,
        "variants": assessments,
        "adaptive_program_advantage_replicated": complete and all(
            item["adaptive_program_advantage_over_fixed"] for item in assessments.values()
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--variant", type=int, choices=range(3), action="append")
    parser.add_argument("--current-batch", action="store_true")
    args = parser.parse_args()
    report = (audit_current_batch(args.directory) if args.current_batch
              else audit(args.directory, args.variant or range(3)))
    print(json.dumps(report, indent=2))
    return int(not report["complete"])


if __name__ == "__main__":
    raise SystemExit(main())
