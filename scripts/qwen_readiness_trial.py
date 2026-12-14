"""Run a supervised fixed-versus-adaptive pilot with separate evaluation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from scripts.qwen_relation_batch import digest, publish_receipt, limit_offline_worker


def command(module, *args, environment, offline=False):
    return subprocess.run(
        [sys.executable, "-m", module, *map(str, args)],
        env=environment, capture_output=True, text=True, check=True, timeout=1900,
        preexec_fn=limit_offline_worker if offline else None,
    ).stdout


def run_arm(directory, episodes, arm, environment, variant):
    args = [directory, "--mixed", "--episodes", episodes, "--variant", variant]
    if arm == "adaptive":
        args.append("--adaptive")
    if arm == "practice":
        args.append("--practice")
    command("scripts.qwen_relation_batch", *args, environment=environment)
    receipts = []
    for index in range(episodes):
        slot = directory / f"episode-{index:03d}"
        receipt = json.loads((slot / "receipt.json").read_text())
        checkpoint = slot / "episode.graph"
        if receipt["status"] != "completed" or digest(checkpoint) != receipt["sha256"]:
            raise RuntimeError(f"Slot {slot} did not publish a verified checkpoint")
        receipts.append(receipt)
    offline = {**environment, "OZMA_NO_LLM": "1"}
    language = json.loads(command(
        "scripts.qwen_relation_probe", checkpoint, environment=offline, offline=True,
    ))
    transfer = json.loads(command(
        "scripts.qwen_program_transfer", checkpoint, "--variant", variant, environment=offline, offline=True,
    ))
    return {
        "checkpoint_sha256": digest(checkpoint),
        "episodes": [
            "programming" if "goal" in receipt["result"] else "language"
            for receipt in receipts
        ],
        "language_exact_scope": language,
        "program_transfer": transfer,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--episodes", type=int, choices=range(3, 6), default=3)
    parser.add_argument("--variant", type=int, choices=range(3), action="append")
    args = parser.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[1]
    environment = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [
        str(root / "runners/dsl/python"), os.environ.get("PYTHONPATH"),
    ]))}
    summary = {}
    variants = list(dict.fromkeys(args.variant or [0]))
    for variant in variants:
        results = {}
        summary[str(variant)] = results
        for arm in ("practice", "fixed", "adaptive"):
            variant_path = args.directory / f"variant-{variant}"
            results[arm] = run_arm(
                variant_path / arm, args.episodes, arm, environment, variant,
            )
            publish_receipt(args.directory / "comparison.json", summary)
            print(f"variant {variant} {arm} complete", flush=True)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
