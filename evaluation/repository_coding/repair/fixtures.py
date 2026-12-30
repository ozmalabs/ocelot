"""Prepare pinned local Git objects. Only fetch() accesses the network."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

from domains.repository_snapshot import read_commit
from .select_cases import DATASET, ORDER, PROJECT, sha


def write(path, value):
    data = (json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode()
    with path.open("xb") as stream:
        stream.write(data)
    return sha(data)


def public(folder):
    manifest = json.loads((folder / "selection.json").read_bytes())
    if (manifest["dataset_sha256"], manifest["order"], manifest["project"]) != (DATASET, ORDER, PROJECT):
        raise ValueError("unexpected ticket manifest")
    cases = manifest["cases"]
    if len(cases) != 10 or len({r["id"] for r in cases}) != len(cases):
        raise ValueError("expected ten distinct cases")
    for row in cases:
        if (not re.fullmatch(r"django__django-[0-9]+", row["id"])
                or not re.fullmatch(r"[a-f0-9]{40}", row["base"])):
            raise ValueError("unexpected case identity")
        ticket = (folder / (row["id"] + ".txt")).read_bytes()
        if sha(ticket) != row["issue_sha256"]:
            raise ValueError("ticket bytes changed")
        yield row, ticket.decode()


def fetch(folder, repo):
    if not repo.exists():
        subprocess.run(["git", "init", "-q", "--bare", repo], check=True)
    for row, _ in public(folder):
        commit = row["base"]
        if not subprocess.run(["git", "-C", repo, "cat-file", "-e", commit + "^{commit}"],
                              stderr=subprocess.DEVNULL).returncode:
            continue
        subprocess.run(["git", "-C", repo, "fetch", "-q", "--depth=1", "--no-tags",
                        "https://github.com/django/django.git", f"{commit}:refs/bases/{commit}"],
                       timeout=240, check=True)


def sources(repo, base):
    revision, files, _ = read_commit(repo, base, include_html=False)
    if revision != base:
        raise ValueError("not the requested parent")
    # The public editor sees the implementation only, in both conditions.
    scoped = {k: v for k, v in files.items() if k.startswith("django/") and k.endswith(".py")}
    if not scoped:
        raise ValueError("missing implementation sources")
    return scoped


@contextmanager
def checkout(repo, base, work, *, roots=("django", "tests")):
    """No checkout filters, links, repository metadata, hooks or working tree."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        folder = Path(tmp).resolve()
        tree = folder / "tree"
        tree.mkdir()
        with tempfile.TemporaryFile(dir=folder) as stream:
            subprocess.run(["git", "--no-replace-objects", "-C", repo, "archive", "--format=tar",
                            base, "--", *roots], stdout=stream, check=True, timeout=90)
            stream.seek(0)
            with tarfile.open(fileobj=stream, mode="r|") as archive:
                for item in archive:
                    if item.isfile():
                        if item.name.split("/")[0] not in roots or ".." in Path(item.name).parts:
                            raise ValueError("unexpected archive path")
                        archive.extract(item, path=tree, filter="data")
        yield tree


def apply(tree, patch, prefix):
    paths = re.findall(r"^diff --git a/(\S+) b/(\S+)$", patch, re.M)
    if not paths or any(a != b or not a.startswith(prefix + "/") or ".." in Path(a).parts for a, b in paths):
        raise ValueError("patch does not stay within requested tree")
    if re.search(r"^(?:new file mode|old mode|new mode) (?!10064[04]$)", patch, re.M):
        raise ValueError("unsupported file mode")
    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", f"--include={prefix}/*", "-"],
                   cwd=tree, input=patch.encode(), capture_output=True, check=True, timeout=20,
                   env=dict(PATH=os.environ["PATH"], HOME=str(tree.parent), GIT_CONFIG_NOSYSTEM="1",
                            GIT_CEILING_DIRECTORIES=str(tree.parent)))


def apps(patch):
    names = sorted(set(re.findall(r"^diff --git a/tests/([A-Za-z_]\w*)/", patch, re.M)))
    if not names:
        raise ValueError("test patch lacks an application")
    return names
