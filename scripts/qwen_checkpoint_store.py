"""Atomically promote the latest receipt-verified curriculum checkpoint."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys


VALID = {"verified_learning", "program_not_synthesized", "held_out_failed", "no_agreement"}
LANGUAGE_VALID = {"verified_language_learning", "language_held_out_failed", "language_no_agreement"}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fsync_directory(path):
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def verified_prefix(run, state):
    manifest = json.loads((run / "run.json").read_text())
    parent = manifest.get("initial_checkpoint_sha256")
    lineage_hashes = {parent}
    latest = None
    for episode in sorted(run.glob("episode-[0-9][0-9][0-9]")):
        receipt_path = episode / "receipt.json"
        checkpoint = episode / "episode.graph"
        if not receipt_path.is_file() or not checkpoint.is_file():
            break
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("status") not in VALID or receipt.get("parent_sha256") != parent:
            break
        expected = receipt.get("checkpoint_sha256")
        if not expected or digest(checkpoint) != expected:
            raise ValueError(f"Checkpoint digest mismatch in {episode.name}")
        journal = episode / "model-calls.jsonl"
        events = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
        dispatched = [event.get("call") for event in events if event.get("status") == "dispatched"]
        if len(dispatched) > 3 or dispatched != list(range(1, len(dispatched) + 1)):
            raise ValueError(f"Invalid Qwen call journal in {episode.name}")
        latest = checkpoint
        parent = expected
        lineage_hashes.add(parent)
    language = run / "language-000"
    receipt_path = language / "receipt.json"
    checkpoint = language / "episode.graph"
    if receipt_path.is_file() and checkpoint.is_file():
        receipt = json.loads(receipt_path.read_text())
        if receipt.get("status") in LANGUAGE_VALID and receipt.get("parent_sha256") == parent:
            expected = receipt.get("checkpoint_sha256")
            if not expected or digest(checkpoint) != expected:
                raise ValueError("Language checkpoint digest mismatch")
            journal = language / "model-calls.jsonl"
            events = [json.loads(line) for line in journal.read_text().splitlines()] if journal.exists() else []
            dispatched = [event.get("call") for event in events if event.get("status") == "dispatched"]
            if len(dispatched) > 3 or dispatched != list(range(1, len(dispatched) + 1)):
                raise ValueError("Invalid language Qwen call journal")
            latest = checkpoint
            lineage_hashes.add(expected)
    current = state / "learner.graph"
    if current.is_file() and digest(current) not in lineage_hashes:
        raise ValueError("Current learner checkpoint is outside this run's verified lineage")
    return latest


def atomic_copy(source, target):
    temporary = target.with_name(target.name + ".new")
    with source.open("rb") as incoming, temporary.open("wb") as outgoing:
        shutil.copyfileobj(incoming, outgoing, length=1024 * 1024)
        outgoing.flush()
        os.fsync(outgoing.fileno())
    os.replace(temporary, target)
    fsync_directory(target.parent)


def promote(state, run):
    state.mkdir(parents=True, exist_ok=True)
    latest = verified_prefix(run, state)
    if latest is None:
        return {"promoted": False, "reason": "no verified episode checkpoint"}
    current = state / "learner.graph"
    if current.is_file() and digest(current) == digest(latest):
        return {"promoted": False, "reason": "latest verified checkpoint is already current",
                "sha256": digest(current)}
    if current.exists():
        atomic_copy(current, state / "learner.previous.graph")
    atomic_copy(latest, current)
    return {"promoted": True, "source": latest.name, "sha256": digest(current)}


if __name__ == "__main__":
    state_dir, run_dir = map(Path, sys.argv[1:3])
    print(json.dumps(promote(state_dir, run_dir)))
