"""Exercise batch recovery and stop controls without a model server."""
import json

import pytest

from scripts.qwen_relation_batch import run


def test_practice_recovery_preserves_verified_parent_and_honors_stop(tmp_path):
    assert run(tmp_path, 1, 30, mixed=True, practice=True) == 0
    first = tmp_path / "episode-000"
    first_receipt = json.loads((first / "receipt.json").read_text())
    assert first_receipt["status"] == "completed"

    interrupted = tmp_path / "episode-001"
    interrupted.mkdir()
    stop = tmp_path / "STOP"
    stop.touch()
    assert run(tmp_path, 3, 30, mixed=True, practice=True) == 0
    assert not (tmp_path / "episode-002").exists()
    stop.unlink()

    assert run(tmp_path, 3, 30, mixed=True, practice=True) == 0
    second_receipt = json.loads((interrupted / "receipt.json").read_text())
    third_receipt = json.loads((tmp_path / "episode-002" / "receipt.json").read_text())
    assert second_receipt["status"] == "interrupted"
    assert third_receipt["parent_sha256"] == first_receipt["sha256"]

    with (first / "episode.graph").open("ab") as checkpoint:
        checkpoint.write(b"corruption")
    with pytest.raises(RuntimeError, match="Checkpoint integrity failure"):
        run(tmp_path, 4, 30, mixed=True, practice=True)
    assert not (tmp_path / "episode-003").exists()


def test_surviving_episode_worker_holds_batch_lock(tmp_path):
    import fcntl
    import subprocess
    import sys
    from time import monotonic, sleep

    worker_code = """
from pathlib import Path
import sys
from time import monotonic, sleep
root = Path(sys.argv[1])
(root / "worker-alive").touch()
deadline = monotonic() + 10
while not (root / "release-worker").exists() and monotonic() < deadline:
    sleep(0.01)
"""
    batch_code = """
from pathlib import Path
import subprocess, sys
from scripts.qwen_relation_batch import run
real_run = subprocess.run
def substitute_worker(command, **kwargs):
    if command[2] == "scripts.qwen_relation_episode":
        command = [sys.executable, "-c", sys.argv[2], sys.argv[1]]
    return real_run(command, **kwargs)
subprocess.run = substitute_worker
run(Path(sys.argv[1]), 1, 30, practice=True)
"""
    parent = subprocess.Popen([sys.executable, "-c", batch_code, str(tmp_path), worker_code])
    try:
        deadline = monotonic() + 5
        while not (tmp_path / "worker-alive").exists():
            if parent.poll() is not None or monotonic() >= deadline:
                pytest.fail("Test worker did not start")
            sleep(0.01)
        parent.kill()
        parent.wait(timeout=5)
        with pytest.raises(BlockingIOError):
            run(tmp_path, 1, 30, practice=True)
    finally:
        (tmp_path / "release-worker").touch()
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=5)

    with (tmp_path / "lock").open("a") as lock:
        deadline = monotonic() + 5
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if monotonic() >= deadline:
                    pytest.fail("Worker did not release the batch lock")
                sleep(0.01)


def test_worker_inherits_resource_caps_and_obeys_batch_deadline(tmp_path):
    import subprocess
    import sys
    from time import monotonic

    from scripts.qwen_relation_batch import ARTIFACT_LIMIT, WORKER_ADDRESS_SPACE, run_worker

    with (tmp_path / "lock").open("a") as lock:
        command = [
            sys.executable, "-c",
            "import json, resource; print(json.dumps(["
            "resource.getrlimit(resource.RLIMIT_AS)[0],"
            "resource.getrlimit(resource.RLIMIT_FSIZE)[0]]))",
        ]
        worker = run_worker(command, monotonic() + 5, lock, check=True)
        memory, file_size = json.loads(worker.stdout)
        assert 0 < memory <= WORKER_ADDRESS_SPACE
        assert 0 < file_size <= ARTIFACT_LIMIT

        sleeper = [sys.executable, "-c", "import time; time.sleep(10)"]
        with pytest.raises(subprocess.TimeoutExpired):
            run_worker(sleeper, monotonic() + 0.1, lock)


def test_offline_evaluator_cannot_open_a_network_socket(tmp_path):
    import sys
    from time import monotonic

    from scripts.qwen_relation_batch import run_worker

    code = """
import errno, socket
for family in (socket.AF_INET, socket.AF_INET6, socket.AF_UNIX):
    try:
        socket.socket(family)
    except OSError as exc:
        assert exc.errno == errno.EPERM, exc
    else:
        raise AssertionError("offline evaluator opened a socket")
"""
    with (tmp_path / "lock").open("a") as lock:
        run_worker([sys.executable, "-c", code], monotonic() + 5, lock,
                   offline=True, check=True)


def test_batch_persists_one_graph_budget_debit_per_slot(tmp_path):
    assert run(tmp_path, 1, 30, mixed=True, practice=True) == 0
    assert run(tmp_path, 2, 30, mixed=True, practice=True) == 0
    first = json.loads((tmp_path / "episode-000" / "receipt.json").read_text())
    second_path = tmp_path / "episode-001"
    second = json.loads((second_path / "receipt.json").read_text())
    assert [r["funding"]["debited_epoch"] for r in (first, second)] == [0, 1]
    checkpoint = json.loads((second_path / "episode.graph").read_text())
    requests = [node["attrs"] for node in checkpoint["graph"]["nodes"]
                if node["type"] == "ThinkingBudgetRequest"]
    assert sorted(item["operation_id"] for item in requests) == ["qwen-slot:0", "qwen-slot:1"]


def test_status_monitor_appends_heartbeat_and_refreshes_qwen_file(monkeypatch, tmp_path):
    from io import StringIO
    from subprocess import CompletedProcess

    from scripts import qwen_batch_status as status

    times = iter((0, 301, 301))
    monkeypatch.setattr(status, "monotonic", lambda: next(times))
    notifications = iter(([], [True]))
    monkeypatch.setattr(status.select, "select", lambda *_: (next(notifications), [], []))
    monkeypatch.setattr(status.sys, "stdin", StringIO("finished\n"))
    prompts = []

    def summarize(command, *, input, **kwargs):
        prompts.append(json.loads(input))
        return CompletedProcess(command, 0, stdout=json.dumps("Checked the slot receipts."))

    monkeypatch.setattr(status.subprocess, "run", summarize)
    status.monitor(tmp_path, 3, True)

    records = [json.loads(line) for line in (tmp_path / "status.log").read_text().splitlines()]
    assert [record["state"] for record in records] == ["running", "running", "finished"]
    assert [prompt["state"] for prompt in prompts] == ["running", "finished"]
    report = json.loads((tmp_path / "qwen-status.json").read_text())
    assert report["state"] == "finished"
    assert report["summary_source"] == "qwen4"
    assert report["summary"] == "Checked the slot receipts."
    assert (tmp_path / "qwen-status.txt").read_text() == "Checked the slot receipts.\n"
