"""Check public items in an offline Cargo build and an independent rustc consumer.

Run only on reviewed commits. Build scripts and dependencies execute inside
a private guest. Cargo can change a disposable copy of the workspace lock
on the first build only. Subsequent checks must use that same lock.
"""
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile
import tempfile

from domains.repository_checks import sha
from ..run import require
from . import cases


def snapshot(repo, revision, dest, *paths):
    """Extract regular files from one Git tree without checkout hooks."""
    size = 0
    with tempfile.TemporaryFile(dir=dest) as stream:
        subprocess.run(["git", "--no-replace-objects", "-C", repo, "archive", "--format=tar", revision, "--", *paths],
                       stdout=stream, check=True, timeout=120)
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r|") as archive:
            for member in archive:
                if member.isfile():
                    size += member.size
                    if size > 512 << 20:
                        raise ValueError("workspace exceeds 512 MiB")
                    archive.extract(member, dest, filter="data")


def guest(root, cargo, lock, library, overlay):
    compiler = subprocess.check_output(["rustc", "--print", "sysroot"], text=True, timeout=10).strip()
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--dev", "/dev",
               "--proc", "/proc", "--tmpfs", "/tmp", "--ro-bind", "/usr", "/usr", "--ro-bind", compiler, "/compiler",
               "--ro-bind", root / "src", "/src", "--ro-bind", overlay, "/src/" + library,
               "--bind", root / "target", "/build", "--bind", root / "home", "/cargo",
               "--bind", root / "locked", "/src/" + lock, "--chdir", "/src"]
    for path in ("/bin", "/lib", "/lib64"):
        if Path(path).exists():
            command += ["--ro-bind", path, path]
    for name in ("index", "cache"):
        command += ["--ro-bind", cargo / "registry" / name, "/cargo/registry/" + name]
    for name, value in {"HOME": "/tmp", "CARGO_HOME": "/cargo", "PATH": "/compiler/bin:/usr/bin",
                        "CARGO_TARGET_DIR": "/build", "CARGO_BUILD_JOBS": "2", "CARGO_INCREMENTAL": "0",
                        "CARGO_PROFILE_DEV_DEBUG": "0", "LC_ALL": "C.UTF-8"}.items():
        command += ["--setenv", name, value]
    return command


def build(command, manifest, library, *, locked, target=None, no_default_features=False):
    args = ["cargo", "check", "--offline", "--lib", "--manifest-path", "/src/" + manifest, "--message-format=json"]
    if target:
        args.extend(["--target", target])
    if no_default_features:
        args.append("--no-default-features")
    run = subprocess.run([*command, *args, *(["--locked"] if locked else [])], stdin=subprocess.DEVNULL,
                         capture_output=True, timeout=240)
    records = [json.loads(line) for line in run.stdout.splitlines() if line.startswith(b"{")]
    if run.returncode:
        reason = sorted({(m.get("code") or {}).get("code", "other") for rec in records
                         if (m := rec.get("message", {})).get("level") == "error"})
        return None, dict(status="build_failed", codes=reason, log_sha256=sha(run.stdout + run.stderr))
    output = [rec for rec in records if rec.get("reason") == "compiler-artifact"]
    lib, = [rec for rec in output if rec["target"]["src_path"] == "/src/" + library]
    require(not lib["fresh"], "Cargo reused the previous version of the library")
    metadata, = [p for p in lib["filenames"] if p.endswith(".rmeta")]
    dirs = sorted({str(PurePosixPath(p).parent) for rec in output for p in rec["filenames"]
                   if p.endswith((".rmeta", ".rlib", ".so"))})
    require(all(path.startswith("/build/") and ".." not in PurePosixPath(path).parts for path in [metadata, *dirs]),
            "unexpected build path")
    flags = ["--extern=interface=" + metadata, *("-Ldependency=" + d for d in dirs)]
    if target:
        flags.extend(["--target", target])
    return flags, dict(status="checked", cargo_artifacts=len(output))


def consumer(command, flags, root, names):
    program = "use interface::{" + ", ".join(names) + "};\n"
    file = root / "check.rs"
    file.write_text(program)
    run = subprocess.run([*command, "--ro-bind", file, "/check.rs", "rustc", "--crate-type=lib", "--edition=2021",
                          "--emit=metadata", "--error-format=json", "--crate-name=consumer", "/check.rs",
                          "-o", "/tmp/consumer.rmeta", *flags], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    errors = sorted({(item.get("code") or {}).get("code", "other")
                     for line in run.stderr.splitlines() if line.startswith(b"{")
                     and (item := json.loads(line)).get("level") == "error" and item.get("spans")})
    status = ("passed" if not run.returncode else
              "unavailable" if errors and set(errors) <= {"E0432", "E0603"} else "compiler_error")
    return dict(status=status, codes=errors, client_sha256=sha(program.encode()))


def sdk_protocol(repo, revision, src):
    """Materialize just the schema tree used by the crate's build script."""
    link = cases.git(repo, "ls-tree", revision, "--", "sdk")
    match = re.fullmatch(r"160000 commit ([a-f0-9]{40})\tsdk\n", link)
    if not match:
        raise ValueError("expected an SDK gitlink")
    sdk = src / "sdk"
    sdk.mkdir()
    snapshot(repo.parent / "ozma-sdk", match[1], sdk, "spec/proto")
    return match[1]


def inspect(repo, row, variants, *, target=None, no_default_features=False, with_sdk_proto=False):
    """Reuse dependencies within a case only. Never reuse the measured crate itself."""
    path = row["path"]
    published = cases.version(repo, row["id"], path)
    before = cases.version(repo, row["parent"], path)
    module, added = cases.changes(before, published)
    prior, = [m for m in cases.GROUP.finditer(before) if m["module"] == module
              and all(name not in re.findall(cases.LABEL, m["items"]) for name in added)
              and m[0] not in published]
    old = re.findall(cases.LABEL, prior["items"])
    cargo = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo")).resolve()
    pkg = Path(path).parent.parent
    manifest = (pkg / "Cargo.toml").as_posix()
    results = {}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp).resolve()
        src = root / "src"
        for folder in (src, root / "home", root / "target"):
            folder.mkdir()
        snapshot(repo, row["id"], src)
        require((src / path).read_bytes() == published.encode(), "archive changed the library")
        sdk = sdk_protocol(repo, row["id"], src) if with_sdk_proto else None
        lock = next((str(folder / "Cargo.lock") for folder in [pkg, *pkg.parents]
                     if (src / folder / "Cargo.lock").is_file()), None)
        if not lock:
            return dict(status="no_lock")
        original = (src / lock).read_bytes()
        private = root / "locked"
        private.write_bytes(original)
        locked = None
        for name, content in {"published": published, "without": before, **variants}.items():
            overlay = root / "overlay.rs"
            overlay.write_bytes(content.encode())
            command = guest(root, cargo, lock, path, overlay)
            flags, record = build(command, manifest, path, locked=locked is not None,
                                  target=target, no_default_features=no_default_features)
            if locked is None:
                locked = sha(private.read_bytes())
            require(sha(private.read_bytes()) == locked, "different dependency lock for the same library")
            record["source_sha256"] = sha(content.encode())
            if flags:
                record["existing"] = consumer(command, flags, root, old)
                record["added"] = {item: consumer(command, flags, root, [item]) for item in added}
            results[name] = record
    return dict(status="observed", lock_before=sha(original), lock_used=locked, sdk=sdk, outcomes=results)
