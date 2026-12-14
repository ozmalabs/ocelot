"""Fingerprint the shards held open by the local Arcangel service."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit

from domains.qwen_teacher import BASE_URL, QwenTeacher


def loaded_shards():
    pid = int(subprocess.check_output(
        ["systemctl", "--user", "show", "arcangel", "--property=MainPID", "--value"],
        text=True, timeout=5,
    ))
    if pid <= 0:
        raise RuntimeError("The Arcangel user service has no running process")
    process = Path("/proc") / str(pid)
    args = (process / "cmdline").read_bytes().decode().rstrip("\0").split("\0")
    port = urlsplit(BASE_URL).port
    if "--port" not in args or int(args[args.index("--port") + 1]) != port:
        raise RuntimeError("The Arcangel service does not declare the configured port")
    first = Path(args[args.index("--model") + 1]).resolve()
    match = re.fullmatch(r"(.+)-00001-of-(\d{5})\.gguf", first.name)
    if match:
        prefix, count = match.groups()
        expected = {
            first.with_name(f"{prefix}-{index:05d}-of-{count}.gguf")
            for index in range(1, int(count) + 1)
        }
    else:
        expected = {first}
    shards = {}
    for fd in (process / "fd").iterdir():
        try:
            target = fd.readlink()
        except FileNotFoundError:
            continue
        if target in expected:
            shards[target] = fd
    if shards.keys() != expected:
        raise RuntimeError("The Arcangel process does not hold every declared model shard open")
    return pid, sorted(shards.items())


def file_stamp(stat):
    return [stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]


def fingerprint(cached=None):
    QwenTeacher().verify_model()
    _, shards = loaded_shards()
    identity = {}
    for target, fd in shards:
        with fd.open("rb") as model:
            stamp = file_stamp(fd.stat())
            if stamp != file_stamp(target.stat()):
                raise RuntimeError(f"Loaded shard differs from the deployment file {target.name}")
            prior = (cached or {}).get(target.name, {})
            sha256 = (prior["sha256"] if prior.get("stamp") == stamp
                      else hashlib.file_digest(model, "sha256").hexdigest())
            if stamp != file_stamp(fd.stat()) or stamp != file_stamp(target.stat()):
                raise RuntimeError(f"Model shard changed during verification {target.name}")
        identity[target.name] = {"stamp": stamp, "sha256": sha256}
    return identity


def assert_loaded(identity):
    _, shards = loaded_shards()
    current = {target.name: file_stamp(fd.stat()) for target, fd in shards}
    if current != {name: item["stamp"] for name, item in identity.items()}:
        raise RuntimeError("The Arcangel model deployment changed during the run")


if __name__ == "__main__":
    print(json.dumps(fingerprint(json.load(sys.stdin))))
