"""Run a bounded batch of local Qwen learning exercises."""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
import json
import os
import resource
from pathlib import Path
import shutil
import subprocess
import sys
from time import monotonic

from domains.qwen_teacher import BASE_URL, CALL_JOURNAL_ENV, MAX_CALLS_PER_SLOT, MODEL
from scripts.qwen_model_identity import assert_loaded
from scripts.qwen_offline_worker import deny_network
from scripts.qwen_slot_budget import BOOT as BUDGET_SEEDS


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def publish_receipt(path, receipt):
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as output:
        json.dump(receipt, output, indent=2)
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)
    descriptor = os.open(path.parent, os.O_DIRECTORY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def model_calls(trial):
    path = trial / "model-calls.jsonl"
    if not path.exists():
        return 0
    # A dispatch only reaches the transport after its complete line is synced.
    lines = path.read_bytes().splitlines(keepends=True)
    if lines and not lines[-1].endswith(b"\n"):
        lines.pop()
    events = [json.loads(line) for line in lines]
    calls = [event["call"] for event in events if event["status"] == "dispatched"]
    if len(calls) > MAX_CALLS_PER_SLOT or calls != list(range(1, len(calls) + 1)):
        raise ValueError(f"Invalid model-call journal in {trial}")
    return len(calls)


def training_outcome(result):
    if "attempts" in result:
        return {"family": "programming", "attempts": result["attempts"]}
    current_sensor = result["observation"]["object"]
    return {
        "family": "language",
        "exercise": result.get("exercise", "raise"),
        "adopted": any(
            relation["object"] == current_sensor and relation["status"] == "adopted"
            for relation in result["restored_relations"]
        ),
        "teacher_verdict": result["teacher_verdicts"][-1],
    }


ARTIFACT_LIMIT = 256 * 1024**2
WORKER_ADDRESS_SPACE = 2 * 1024**3


def limit_worker():
    for limit, ceiling in (
        (resource.RLIMIT_AS, WORKER_ADDRESS_SPACE),
        (resource.RLIMIT_FSIZE, ARTIFACT_LIMIT),
    ):
        _, inherited = resource.getrlimit(limit)
        cap = ceiling if inherited == resource.RLIM_INFINITY else min(ceiling, inherited)
        resource.setrlimit(limit, (cap, cap))


def limit_offline_worker():
    limit_worker()
    deny_network()


def run_worker(command, deadline, lock, *, timeout=90, offline=False, **kwargs):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise subprocess.TimeoutExpired(command, 0)
    return subprocess.run(
        command, capture_output=True, text=True, timeout=min(remaining, timeout),
        pass_fds=(lock.fileno(),),
        preexec_fn=limit_offline_worker if offline else limit_worker, **kwargs,
    )


def bind_run(directory, deadline, lock, *, adaptive, mixed, practice, variant, quantity,
             initial_checkpoint=None, slot_offset=0):
    root = Path(__file__).resolve().parents[1]
    files = (
        "scripts/qwen_relation_batch.py", "scripts/qwen_relation_episode.py",
        "scripts/qwen_program_episode.py", "scripts/qwen_model_identity.py",
        "scripts/qwen_quantity_transfer.py", "seeds/qwen_quantity_lesson.json",
        "scripts/qwen_relation_probe.py", "scripts/qwen_curriculum.py",
        "scripts/qwen_offline_worker.py", "scripts/qwen_slot_budget.py",
        "scripts/qwen_batch_status.py",
        *(f"seeds/{seed}.json" for seed in BUDGET_SEEDS),
        "domains/qwen_teacher.py",
        "domains/teacher_dispatch.py", "domains/prog_synthesis.py",
        "seeds/instruction_understanding.json", "seeds/program_synthesis.json",
        "runners/dsl/python/substrate_rs/_native.abi3.so",
    )
    path = directory / "run.json"
    saved = json.loads(path.read_text()) if path.exists() else None
    manifest = {
        "model_alias": MODEL if not practice else None,
        "endpoint": BASE_URL if not practice else None,
        "adaptive": adaptive, "mixed": mixed, "practice": practice, "variant": variant, "quantity": quantity,
        "initial_checkpoint_sha256": digest(initial_checkpoint) if initial_checkpoint else None,
        "slot_offset": slot_offset,
        "inputs": {name: digest(root / name) for name in files},
    }
    manifest["model_shards"] = None
    if not practice:
        preflight = run_worker(
            [sys.executable, "-m", "scripts.qwen_model_identity"], deadline, lock,
            timeout=300, input=json.dumps(saved.get("model_shards") if saved else None),
            check=True,
        )
        manifest["model_shards"] = json.loads(preflight.stdout)
    if saved is not None:
        if saved != manifest:
            raise RuntimeError("Run configuration or input changed")
    else:
        if any(directory.glob("episode-*")):
            raise RuntimeError("Run directory contains episodes without provenance")
        publish_receipt(path, manifest)
    return manifest["model_shards"]


def evaluate_offline(command, environment, deadline, lock):
    result = run_worker(
        command, deadline, lock, offline=True, env={**environment, "OZMA_NO_LLM": "1"},
    )
    if result.returncode not in (0, 1) or not result.stdout.strip():
        raise RuntimeError("Offline evaluator failed")
    return result.returncode == 0, json.loads(result.stdout)


@contextmanager
def report_batch(directory, episodes, lock, practice):
    command = [sys.executable, "-m", "scripts.qwen_batch_status", str(directory.resolve()),
               "--episodes", str(episodes)]
    if practice:
        command.append("--no-model")
    reporter = subprocess.Popen(
        command, stdin=subprocess.PIPE, text=True, pass_fds=(lock.fileno(),),
        preexec_fn=limit_worker,
    )
    status = {"state": "failed"}
    try:
        yield status
    finally:
        try:
            reporter.communicate(status["state"] + "\n", timeout=20)
        except subprocess.TimeoutExpired:
            reporter.kill()
            reporter.communicate()
            print("Batch status reporter exceeded its shutdown limit", file=sys.stderr)
        if reporter.returncode:
            print("Batch status reporter failed", file=sys.stderr)


def run(directory, episodes, seconds, *, adaptive=False, mixed=False, practice=False,
        variant=0, quantity=False, report_status=False, initial_checkpoint=None,
        slot_offset=0):
    deadline = monotonic() + seconds
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        reporter = report_batch(directory, episodes, lock, practice) if report_status else nullcontext({})
        with reporter as job_state:
            model = bind_run(
                directory, deadline, lock, adaptive=adaptive, mixed=mixed,
                practice=practice, variant=variant, quantity=quantity,
                initial_checkpoint=initial_checkpoint, slot_offset=slot_offset,
            )
            previous = initial_checkpoint
            history = []
            retained_sensors = []
            retained_programs = []
            for index in range(episodes):
                remaining = deadline - monotonic()
                if (directory / "STOP").exists():
                    job_state["state"] = "stopped"
                    break
                if remaining <= 0:
                    job_state["state"] = "timed_out"
                    break
                trial = directory / f"episode-{index:03d}"
                receipt_path = trial / "receipt.json"
                checkpoint = trial / "episode.graph"
                if trial.exists():
                    if not receipt_path.exists():
                        publish_receipt(receipt_path, {"status": "interrupted", "model_calls": model_calls(trial)})
                    receipt = json.loads(receipt_path.read_text())
                    if receipt.get("model_calls", 0) != model_calls(trial):
                        raise RuntimeError(f"Model call accounting mismatch in {trial}")
                    if receipt["status"] == "completed":
                        if digest(checkpoint) != receipt["sha256"]:
                            raise RuntimeError(f"Checkpoint integrity failure in {trial}")
                        expected_parent = digest(previous) if previous else None
                        if receipt.get("parent_sha256", expected_parent) != expected_parent:
                            raise RuntimeError(f"Checkpoint lineage failure in {trial}")
                        previous = checkpoint
                        if "goal" in receipt["result"]:
                            retained_programs.append(receipt["result"]["goal"])
                        outcome = training_outcome(receipt["result"])
                        history.append(outcome)
                        if outcome.get("adopted"):
                            retained_sensors.append(receipt["result"]["observation"]["object"])
                    continue
                used = sum(path.stat().st_size for path in directory.glob("episode-*/*")
                           if path.is_file())
                if used >= ARTIFACT_LIMIT:
                    raise RuntimeError("Batch artifact budget exhausted")
                if shutil.disk_usage(directory).free < ARTIFACT_LIMIT:
                    raise RuntimeError("Insufficient free space for a calibration checkpoint")
                if not practice:
                    assert_loaded(model)
                trial.mkdir()
                environment = {
                    **os.environ, "OCELOT_TEACHER": "arcangel",
                    CALL_JOURNAL_ENV: str((trial / "model-calls.jsonl").resolve()),
                }
                if practice:
                    environment["OZMA_NO_LLM"] = "1"
                bindings = Path(__file__).resolve().parents[1] / "runners/dsl/python"
                environment["PYTHONPATH"] = os.pathsep.join(
                    filter(None, [str(bindings), environment.get("PYTHONPATH")]),
                )
                admission = trial / "admission.graph"
                funding = None
                try:
                    admission_command = [
                        sys.executable, "-m", "scripts.qwen_slot_budget",
                        str(admission.resolve()), str(slot_offset + index),
                    ]
                    if previous is not None:
                        admission_command.extend(["--previous", str(previous.resolve())])
                    permit = run_worker(admission_command, deadline, lock, env=environment,
                                        offline=True, timeout=20, check=True)
                    funding = json.loads(permit.stdout)
                    programming = mixed and index % 2 == 1
                    if mixed and adaptive and index >= 2:
                        selection = run_worker(
                            [sys.executable, "-m", "scripts.qwen_curriculum", json.dumps(history)],
                            deadline, lock, env=environment, timeout=60, check=True,
                        )
                        family = json.loads(selection.stdout)["family"]
                        programming = family == "programming"
                    program_module = (
                        "scripts.qwen_quantity_transfer" if quantity else "scripts.qwen_program_episode"
                    )
                    module = program_module if programming else "scripts.qwen_relation_episode"
                    command = [sys.executable, "-m", module, "--checkpoint", str(checkpoint.resolve())]
                    if programming and quantity:
                        command.extend(["--variant", str(variant), "--trial", str(index)])
                        if adaptive:
                            command.append("--adaptive")
                    elif programming:
                        if not adaptive:
                            command.extend(["--fixed", "balanced"])
                    else:
                        command.extend(["--trial", str(index), "--variant", str(variant)])
                        if adaptive:
                            command.extend(["--training-summary", json.dumps(history)])
                    command.extend(["--previous", str(admission.resolve())])
                    result = run_worker(command, deadline, lock, env=environment, check=True)
                    if not practice:
                        assert_loaded(model)
                    summary = json.loads(result.stdout)
                    status = "completed"
                    sensors = list(retained_sensors)
                    programs = list(retained_programs)
                    if programming:
                        programs.append(summary["goal"])
                    else:
                        outcome = training_outcome(summary)
                        if not practice and outcome["teacher_verdict"] == "unavailable":
                            status = "teacher_unavailable"
                        if outcome["adopted"]:
                            sensors.append(summary["observation"]["object"])
                    if programs and status == "completed":
                        replay = [sys.executable, "-m", program_module,
                                  "--checkpoint", str(checkpoint.resolve())]
                        if quantity:
                            replay.extend(["--variant", str(variant)])
                        for goal in programs:
                            replay.extend(["--replay-goal", str(goal)])
                        passed, score = evaluate_offline(replay, environment, deadline, lock)
                        summary["program_retention"] = score["program_retention"]
                        if programming:
                            summary["held_out"] = score["program_retention"][str(summary["goal"])]
                        if not passed:
                            status = "evaluation_failed"
                    if sensors and status == "completed":
                        probe = [sys.executable, "-m", "scripts.qwen_relation_probe",
                                 str(checkpoint.resolve()), "--gate"]
                        for sensor in sensors:
                            probe.extend(["--sensor", sensor])
                        passed, summary["language_retention"] = evaluate_offline(
                            probe, environment, deadline, lock,
                        )
                        if not passed:
                            status = "evaluation_failed"
                    if used + checkpoint.stat().st_size > ARTIFACT_LIMIT:
                        checkpoint.unlink()
                        publish_receipt(receipt_path, {"status": "artifact_limit", "model_calls": model_calls(trial)})
                        return 1
                    with checkpoint.open("rb") as snapshot:
                        os.fsync(snapshot.fileno())
                    receipt = {
                        "status": status, "sha256": digest(checkpoint),
                        "result": summary,
                        "parent_sha256": digest(previous) if previous else None,
                    }
                except subprocess.TimeoutExpired:
                    receipt = {"status": "timed_out"}
                except subprocess.CalledProcessError as exc:
                    receipt = {"status": "failed", "exit_code": exc.returncode}
                except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError) as exc:
                    receipt = {"status": "failed", "error": type(exc).__name__}
                admission.unlink(missing_ok=True)
                receipt["funding"] = funding
                receipt["model_calls"] = model_calls(trial)
                publish_receipt(receipt_path, receipt)
                print(trial.name, receipt["status"], flush=True)
                if receipt["status"] != "completed":
                    return 1
                previous = checkpoint
                if programming:
                    retained_programs.append(summary["goal"])
                outcome = training_outcome(receipt["result"])
                history.append(outcome)
                if outcome.get("adopted"):
                    retained_sensors.append(receipt["result"]["observation"]["object"])

            else:
                job_state["state"] = "finished"

    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--episodes", type=int, choices=range(1, 21), default=1)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--adaptive", action="store_true")
    parser.add_argument("--mixed", action="store_true")
    parser.add_argument("--practice", action="store_true")
    parser.add_argument("--variant", type=int, choices=range(3), default=0)
    parser.add_argument("--quantity", action="store_true")
    parser.add_argument("--report-status", action="store_true")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--slot-offset", type=int, default=0)
    args = parser.parse_args()
    if args.quantity and (not args.mixed or args.practice):
        parser.error("--quantity requires a mixed teaching batch")
    if args.practice and args.adaptive:
        parser.error("--practice and --adaptive are mutually exclusive")
    if not 1 <= args.seconds <= 1800:
        parser.error("--seconds must be in the range 1–1800")
    if args.slot_offset < 0:
        parser.error("--slot-offset must be non-negative")
    if args.previous is not None and not args.previous.is_file():
        parser.error("--previous must name an existing checkpoint")
    return run(args.directory, args.episodes, args.seconds,
               adaptive=args.adaptive, mixed=args.mixed, practice=args.practice,
               variant=args.variant, quantity=args.quantity,
               report_status=args.report_status, initial_checkpoint=args.previous,
               slot_offset=args.slot_offset)


if __name__ == "__main__":
    raise SystemExit(main())
