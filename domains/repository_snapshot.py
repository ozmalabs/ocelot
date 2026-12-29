"""Transport tracked text from one local Git commit, independent of the index and worktree."""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import subprocess

MAX_BYTES = 4 * 1024**2
# Historical readers and saved corpus IDs use this inventory. The
# interactive editor also requests HTML for page and handler changes.
SUFFIXES = (".py", ".rs", ".js", ".mjs", ".cjs", ".yml", ".yaml")
EDITOR_SUFFIXES = (*SUFFIXES, ".html")


def _git(root, *args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0")
    try:
        return subprocess.run(
            ["git", "--no-replace-objects", "-C", root, *args], env=env,
            input=data, capture_output=True, check=True, timeout=60,
        ).stdout
    except subprocess.CalledProcessError as exc:
        raise ValueError(exc.stderr.decode(errors="replace")[:500].strip()) from exc
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("local Git read exceeded 60 seconds") from exc


def check_creations(root: Path, result, *, commit=None):
    """Check missing output paths against the original tree, even outside --file."""
    rows = result.get("revisions", [])
    if not isinstance(rows, list) or len(rows) > 16:
        raise ValueError("expected up to 16 output revisions")
    for row in rows:
        if not isinstance(row, dict) or row.get("before") != "absent":
            continue
        name = row.get("path")
        if (not isinstance(name, str) or len(name) > 512 or not re.fullmatch(r"[a-zA-Z0-9_./+-]+\.py", name)
                or any(p.lower() in ("", ".", "..", ".git", ".ozagia") for p in name.split("/"))):
            raise ValueError("expected a relative Python module path")
        parent = Path(name).parent
        occupied = (name, name[:-3])
        if commit is not None:
            if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
                raise ValueError("expected a full Git commit for an output path")
            if parent.parts and not _git(root, "ls-tree", "-z", commit, "--",
                                        ":(literal)" + parent.as_posix()).startswith(b"040000 tree "):
                raise ValueError(f"expected an existing output directory for {name}")
            if _git(root, "ls-tree", "-z", commit, "--", *(":(literal)" + p for p in occupied)):
                raise ValueError(f"output path or package already exists at {commit}: {name}")
        else:
            folder = root.resolve() / parent
            if (folder.resolve(strict=True) != folder or not folder.is_dir()
                    or any(os.path.lexists(root / p) for p in occupied)):
                raise ValueError(f"expected an unoccupied output module in a regular directory: {name}")
    return result


def read_commit(root: Path, revision: str = "HEAD", files: list[str] | None = None, *, include_html=False):
    """Return the commit, eligible snapshots and counts of omitted sources."""
    if _git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("use the root of a Git repository")
    if not re.fullmatch(r"HEAD|[0-9a-fA-F]{7,64}", revision):
        raise ValueError("specify HEAD or a hexadecimal commit ID")
    commit = _git(root, "rev-parse", "--verify", "--end-of-options",
                  revision + "^{commit}").decode("ascii").strip()
    requested = None if files is None else set(files)
    if files is not None and (not files or len(requested) != len(files)):
        raise ValueError("supply distinct source files")
    entries = []
    size = 0
    suffixes = EDITOR_SUFFIXES if include_html else SUFFIXES
    omitted = {"path_or_mode": 0, "oversize": 0, "binary_or_encoding": 0}
    for row in _git(root, "ls-tree", "-rlz", commit).split(b"\0"):
        if not row:
            continue
        meta, raw_path = row.split(b"\t", 1)
        path = raw_path.decode(errors="replace")
        if requested is not None and path not in requested:
            continue
        if not (path.endswith(suffixes) or path.split("/")[-1] == "requirements.txt"):
            continue
        mode, kind, oid, length = meta.split()
        if (mode not in (b"100644", b"100755") or kind != b"blob"
                or not re.fullmatch(r"[a-zA-Z0-9_./+-]{1,512}", path)
                or any(p.lower() in ("", ".", "..", ".git", ".ozagia") for p in path.split("/"))):
            omitted["path_or_mode"] += 1
            continue
        if int(length) > MAX_BYTES:
            omitted["oversize"] += 1
            continue
        size += int(length)
        entries.append((path, oid, int(length)))
        if size > 128 * 1024**2 or len(entries) > 8192:
            raise ValueError("repository exceeds 8192 sources or 128 MiB. Narrow the scope with --file")
    if not entries:
        raise ValueError("no eligible sources at the requested commit")
    # Raw object IDs only. No checkout, smudge filters, text conversion or symlink following.
    batch = b"".join(oid + b"\n" for _, oid, _ in entries)
    blobs = io.BytesIO(_git(root, "cat-file", "--batch", data=batch))
    sources = {}
    for name, oid, length in entries:
        if blobs.readline().split() != [oid, b"blob", str(length).encode()]:
            raise ValueError(f"unexpected Git object for {name}")
        raw = blobs.read(length)
        if len(raw) != length or blobs.read(1) != b"\n":
            raise ValueError(f"truncated Git object for {name}")
        try:
            if b"\0" in raw:
                omitted["binary_or_encoding"] += 1
                continue
            sources[name] = raw.decode("utf-8")
        except UnicodeDecodeError:
            omitted["binary_or_encoding"] += 1
    if requested is not None and requested != sources.keys():
        raise ValueError(f"unavailable or ineligible files: {sorted(requested - sources.keys())}")
    if not sources:
        raise ValueError("no eligible text at the requested commit")
    return commit, sources, omitted
