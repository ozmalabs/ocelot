"""Transport tracked text from one local Git commit, independent of the index and worktree."""
from __future__ import annotations

import io
import os
from pathlib import Path
import re
import subprocess

MAX_BYTES = 4 * 1024**2
MAX_PRACTICE_FILES = 64
# 128 checks per file fit the 4096 coverage measurements of a lesson comparison.
MAX_COMPARISON_FILES = 32
# Historical readers and saved corpus IDs use this inventory. The
# interactive editor also requests HTML for page and handler changes.
SUFFIXES = (".py", ".rs", ".js", ".mjs", ".cjs", ".yml", ".yaml")
EDITOR_SUFFIXES = (*SUFFIXES, ".html")
PRACTICE_SUFFIXES = (*SUFFIXES, ".sh", ".bash", ".ts", ".mts", ".cts", ".tsx")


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


def tracked_paths(root: Path, pattern: str):
    """Expand one root-relative Git glob in index order, without reading file contents."""
    if (not re.fullmatch(r"[a-zA-Z0-9_./+?*-]{1,512}", pattern)
            or any(part.lower() in ("", ".", "..", ".git", ".ozagia") for part in pattern.split("/"))):
        raise ValueError("use a relative --tracked pattern such as 'src/*.py'")
    if _git(root, "rev-parse", "--show-prefix").strip():
        raise ValueError("use the root of a Git repository")
    listing = _git(root, "ls-files", "--stage", "-z", "--", ":(top,glob)" + pattern)
    paths = []
    for row in listing.split(b"\0"):
        if not row:
            continue
        meta, name = row.split(b"\t", 1)
        mode, _, stage = meta.split()
        if mode not in (b"100644", b"100755") or stage != b"0":
            raise ValueError("--tracked matched a link, submodule or unmerged path")
        paths.append(name.decode("utf-8"))
    if not 1 <= len(paths) <= MAX_PRACTICE_FILES:
        raise ValueError(f"--tracked matched {len(paths)} paths. Select 1 to {MAX_PRACTICE_FILES} files")
    return paths


def read_commit(root: Path, revision: str = "HEAD", files: list[str] | None = None, *, include_html=False,
                practice=False):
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
    if practice and requested is not None:
        suffixes = PRACTICE_SUFFIXES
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


def read_change(root: Path, revision: str, path: str):
    """Read an existing path in a commit and its single available parent."""
    commit, child, _ = read_commit(root, revision, [path], practice=True)
    # Resolve HEAD exactly once. Both reads use the immutable object IDs.
    row = _git(root, "rev-list", "--parents", "-n", "1", commit).decode("ascii").split()
    if len(row) != 2 or row[0] != commit:
        raise ValueError("choose a commit with a single available parent")
    parent, previous, _ = read_commit(root, row[1], [path], practice=True)
    return parent, commit, previous[path], child[path]
