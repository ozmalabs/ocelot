"""Bounded multi-episode Qwen/Ocelot curriculum negotiation batch."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from domains.qwen_teacher import BASE_URL, CALL_JOURNAL_ENV, MODEL
from scripts.qwen_model_identity import fingerprint
from scripts.qwen_offline_worker import deny_network
from scripts.qwen_relation_batch import (
    ARTIFACT_LIMIT, WORKER_ADDRESS_SPACE, limit_worker, publish_receipt,
)
from scripts.qwen_checkpoint_store import promote as promote_checkpoint


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def discard_verified_intermediates(directory: Path) -> None:
    """Drop full admission/candidate copies after the episode is durable."""
    for name in ("admission.graph", "candidate.graph"):
        path = directory / name
        if path.is_file() and not path.is_symlink():
            path.unlink()


def worker(command, deadline, *, env, timeout=240, offline=False, **kwargs):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise subprocess.TimeoutExpired(command, 0)
    return subprocess.run(
        command, capture_output=True, text=True,
        timeout=min(remaining, timeout), env=env,
        preexec_fn=deny_network if offline else limit_worker, **kwargs,
    )


def bind_run(directory, deadline, initial_checkpoint, slot_offset):
    root = Path(__file__).resolve().parents[1]
    sources = (
        "scripts/qwen_curriculum_batch.py", "scripts/qwen_curriculum_episode.py",
        "scripts/qwen_curriculum.py", "scripts/qwen_curriculum_wait.py",
        "scripts/qwen_program_episode.py",
        "scripts/qwen_slot_budget.py", "scripts/qwen_model_identity.py",
        "scripts/qwen_offline_worker.py", "scripts/qwen_batch_status.py",
        "scripts/qwen_checkpoint_store.py", "scripts/qwen_artifact_retention.py",
        "scripts/qwen_language_episode.py", "domains/language_world.py",
        "substrate/world_adapter.py",
        "domains/qwen_teacher.py", "domains/prog_synthesis.py",
        "domains/teacher_dispatch.py", "seeds/program_synthesis.json",
        "seeds/program_synthesis_grounding.json",
        "seeds/affective_state_core.json", "seeds/generative_world_model.json",
        "seeds/default_mode_core.json", "seeds/thinking_budget.json",
        "runners/dsl/python/substrate_rs/_native.abi3.so",
    )
    manifest_path = directory / "run.json"
    saved = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
    model_identity = worker(
        [sys.executable, "-m", "scripts.qwen_model_identity"], deadline,
        env=os.environ.copy(), timeout=300,
        input=json.dumps(saved.get("model_shards") if saved else None), check=True,
    )
    manifest = {
        "model_alias": MODEL, "endpoint": BASE_URL,
        "model_shards": json.loads(model_identity.stdout),
        "initial_checkpoint_sha256": digest(initial_checkpoint) if initial_checkpoint else None,
        "slot_offset": slot_offset,
        "inputs": {name: digest(root / name) for name in sources},
    }
    if saved is not None:
        if saved != manifest:
            raise RuntimeError("Curriculum batch inputs or parent checkpoint changed")
    else:
        if any(directory.glob("episode-*")):
            raise RuntimeError("Cannot bind a curriculum batch with existing episodes")
        publish_receipt(manifest_path, manifest)
    return manifest["model_shards"]


def run(directory, *, episodes=4, seconds=1800, previous=None, slot_offset=0,
        report_status=True, state_directory=None):
    deadline = monotonic() + seconds
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "batch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reporter = None
        if report_status:
            reporter = subprocess.Popen(
                [sys.executable, "-m", "scripts.qwen_batch_status", str(directory),
                 "--episodes", str(episodes)], stdin=subprocess.PIPE, text=True,
                pass_fds=(lock.fileno(),), preexec_fn=limit_worker,
            )
        state = "failed"
        try:
            model_identity = bind_run(directory, deadline, previous, slot_offset)
            current = previous
            for index in range(episodes):
                if (directory / "STOP").exists():
                    state = "stopped"
                    break
                if monotonic() >= deadline:
                    state = "timed_out"
                    break
                trial = directory / f"episode-{index:03d}"
                trial.mkdir(exist_ok=True)
                if any(trial.iterdir()):
                    raise RuntimeError(f"Episode directory already contains data: {trial.name}")
                environment = {
                    **os.environ, "OCELOT_TEACHER": "arcangel",
                    "RAYON_NUM_THREADS": "1",
                    CALL_JOURNAL_ENV: str((trial / "model-calls.jsonl").resolve()),
                    "PYTHONPATH": os.pathsep.join(filter(None, [
                        str(Path(__file__).resolve().parents[1] / "runners/dsl/python"),
                        os.environ.get("PYTHONPATH"),
                    ])),
                }
                admission = trial / "admission.graph"
                command = [sys.executable, "-m", "scripts.qwen_slot_budget",
                           str(admission), str(slot_offset + index)]
                if current:
                    command.extend(["--previous", str(current.resolve())])
                funding = json.loads(worker(command, deadline, env=environment,
                                            timeout=30, check=True).stdout)
                worker(
                    [sys.executable, "-c",
                     "import json,sys; from scripts.qwen_model_identity import assert_loaded; assert_loaded(json.load(sys.stdin))"],
                    deadline, env=environment, timeout=10, input=json.dumps(model_identity),
                    check=True,
                )
                episode_command = [
                    sys.executable, "-m", "scripts.qwen_curriculum_episode",
                    "--directory", str(trial), "--previous", str(admission),
                ]
                if current is not None:
                    episode_command.extend(["--parent-sha256", digest(current)])
                worker(
                    episode_command,
                    deadline, env=environment, timeout=300, check=True,
                )
                receipt_path = trial / "receipt.json"
                receipt = json.loads(receipt_path.read_text())
                if receipt.get("checkpoint_sha256"):
                    checkpoint = trial / "episode.graph"
                    if digest(checkpoint) != receipt["checkpoint_sha256"]:
                        raise RuntimeError("Curriculum checkpoint digest mismatch")
                    receipt["parent_sha256"] = digest(current) if current else None
                    receipt["funding"] = funding
                    calls_path = trial / "model-calls.jsonl"
                    calls = [json.loads(line) for line in calls_path.read_text().splitlines()]
                    receipt["model_calls"] = sum(event["status"] == "dispatched" for event in calls)
                    receipt["status"] = receipt.get("status", "failed")
                    publish_receipt(receipt_path, receipt)
                    current = checkpoint
                    if state_directory is not None:
                        promote_checkpoint(state_directory, directory)
                    discard_verified_intermediates(trial)
                else:
                    raise RuntimeError("Curriculum episode returned no durable checkpoint")
                print(trial.name, receipt["status"], flush=True)
                if receipt["status"] == "curriculum_complete":
                    state = "curriculum_complete"
                    break
                if receipt["status"] not in {"verified_learning", "program_not_synthesized",
                                               "held_out_failed", "no_agreement"}:
                    state = "failed"
                    return 1
            else:
                state = "finished"
            # One separately measured English lesson per completed programming
            # batch. It shares the cumulative graph but has its own receipt and
            # record types, so language and programming evidence stay distinct.
            if state == "finished" and current is not None and not (directory / "STOP").exists():
                trial = directory / "language-000"
                trial.mkdir(exist_ok=True)
                environment = {
                    **os.environ, "OCELOT_TEACHER": "arcangel",
                    "RAYON_NUM_THREADS": "1",
                    CALL_JOURNAL_ENV: str((trial / "model-calls.jsonl").resolve()),
                    "PYTHONPATH": os.pathsep.join(filter(None, [
                        str(Path(__file__).resolve().parents[1] / "runners/dsl/python"),
                        os.environ.get("PYTHONPATH"),
                    ])),
                }
                admission = trial / "admission.graph"
                language_slot = slot_offset + episodes
                funding = json.loads(worker(
                    [sys.executable, "-m", "scripts.qwen_slot_budget", str(admission),
                     str(language_slot), "--previous", str(current.resolve())],
                    deadline, env=environment, timeout=30, check=True).stdout)
                worker(
                    [sys.executable, "-c",
                     "import json,sys; from scripts.qwen_model_identity import assert_loaded; assert_loaded(json.load(sys.stdin))"],
                    deadline, env=environment, timeout=10, input=json.dumps(model_identity), check=True,
                )
                try:
                    worker(
                        [sys.executable, "-m", "scripts.qwen_language_episode",
                         "--directory", str(trial), "--previous", str(admission)],
                        deadline, env=environment, timeout=300, check=True,
                    )
                except (subprocess.CalledProcessError, subprocess.SubprocessError) as exc:
                    calls_path = trial / "model-calls.jsonl"
                    calls = [json.loads(line) for line in calls_path.read_text().splitlines()] if calls_path.exists() else []
                    details = []
                    if getattr(exc, "stderr", None):
                        details.append("stderr=" + str(exc.stderr)[-1200:])
                    if getattr(exc, "stdout", None):
                        details.append("stdout=" + str(exc.stdout)[-1200:])
                    if not details:
                        details.append(str(exc)[-1200:])
                    receipt = {
                        "domain": "language", "status": "language_worker_failed",
                        "skill": "English temporal-order lexicon",
                        "reason": " | ".join(details),
                        "model_calls": sum(event.get("status") == "dispatched" for event in calls),
                    }
                    publish_receipt(trial / "receipt.json", receipt)
                    state = "language_failed"
                    print("language-000 language_worker_failed", flush=True)
                    # The failed language request is durable and isolated.
                    # Keep the last promoted programming checkpoint and let
                    # the supervisor continue; an optional lesson failure
                    # must not crash/restart the entire long-running service.
                    return 0
                receipt = json.loads((trial / "receipt.json").read_text())
                receipt["parent_sha256"] = digest(current)
                receipt["funding"] = funding
                calls = [json.loads(line) for line in (trial / "model-calls.jsonl").read_text().splitlines()]
                receipt["model_calls"] = sum(event["status"] == "dispatched" for event in calls)
                publish_receipt(trial / "receipt.json", receipt)
                current = trial / "episode.graph"
                if state_directory is not None:
                    promote_checkpoint(state_directory, directory)
                discard_verified_intermediates(trial)
                print("language-000", receipt["status"], flush=True)
            return 0
        finally:
            if reporter is not None:
                try:
                    reporter.communicate(state + "\n", timeout=20)
                except subprocess.TimeoutExpired:
                    reporter.kill()
                    reporter.communicate()
                if reporter.returncode:
                    print("Curriculum status reporter failed", file=sys.stderr)


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--state-directory", type=Path)
    parser.add_argument("--slot-offset", type=int, default=0)
    parser.add_argument("--episodes", type=int, choices=range(1, 21), default=4)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--no-report-status", action="store_true")
    args = parser.parse_args()
    if args.slot_offset < 0 or args.seconds < 1:
        parser.error("slot offset must be non-negative and seconds must be positive")
    if args.previous and not args.previous.is_file():
        parser.error("--previous must name an existing checkpoint")
    return run(args.directory, episodes=args.episodes, seconds=args.seconds,
               previous=args.previous, slot_offset=args.slot_offset,
               report_status=not args.no_report_status,
               state_directory=args.state_directory)


if __name__ == "__main__":
    raise SystemExit(main())
