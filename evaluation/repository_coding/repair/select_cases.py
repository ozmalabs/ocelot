"""Select a fixed issue set without disclosing solution locations to the editor."""

import argparse
import hashlib
import json
from pathlib import Path
import re


DATASET = "030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25"
PROJECT = "django/django"
ORDER = "ocelot-repair-1/"
EXCLUDE = re.compile(
    r"auth(entication|orization)?\b|password|sessions?\b|credential|secrets?\b|"
    r"\bcsrf|\bxss|injection|vulnerab|security|unsafe|malicious|exploit|attack|"
    r"\bcve\b|denial.of.service|\bcrypto|encrypt|decrypt|hashers?|signing|"
    r"\bsmtp|\bftp\b|connect to|\bldap|\boracle database|postgis|"
    r"\bgis\b|^django/contrib/(admin|postgres|redirects)/",
    re.IGNORECASE | re.MULTILINE,
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rows(parquet):
    import pyarrow.parquet as pq

    if sha(parquet.read_bytes()) != DATASET:
        raise ValueError("supply the pinned Verified test parquet")
    return pq.read_table(parquet, filters=[("repo", "=", PROJECT)]).to_pylist()


def exclusion(case):
    diff = case["patch"]
    if diff.count("diff --git ") != 1 or diff.count("\n@@ ") != 1:
        return "scope"
    files = re.findall(r"^\+\+\+ b/(django/[^\n]+\.py)$", diff, re.M)
    if len(files) != 1 or "/test" in files[0]:
        return "source"
    hunk = diff.split("\n@@ ", 1)[1].splitlines()[1:]
    lines = [[s[1:].strip() for s in hunk if s.startswith(op)] for op in ("-", "+")]
    if [len(group) for group in lines] != [1, 1]:
        return "line_count"
    if lines[0] == lines[1] or any(not s or s.startswith("#") for s in (*lines[0], *lines[1])):
        return "noncode"
    if EXCLUDE.search(files[0] + "\n" + case["problem_statement"]):
        return "excluded_domain"
    if not case["problem_statement"].strip() or len(case["problem_statement"].encode()) > 65536:
        return "ticket"
    if not case["FAIL_TO_PASS"] or not case["PASS_TO_PASS"] or not case["test_patch"]:
        return "no_controls"
    paths = re.findall(r"^diff --git a/([^\n ]+) b/([^\n ]+)$", case["test_patch"], re.M)
    if not paths or any(a != b or not a.startswith("tests/") or ".." in a.split("/") for a, b in paths):
        return "check_scope"
    return None


def select(data, count=10):
    ordered = sorted(data, key=lambda row: sha((ORDER + row["instance_id"]).encode()))
    selected, screening = [], []
    for case in ordered:
        reason = exclusion(case)
        screening.append({"id": case["instance_id"], "reason": reason or "selected"})
        if reason is None:
            selected.append(case)
            if len(selected) == count:
                break
    if len(selected) < count:
        raise ValueError("not enough eligible cases")
    return selected, screening


def cohort(data, offset=0):
    if offset not in {0, 10}:
        raise ValueError("only the initial and prespecified next ten are available")
    ordered, screening = select(data, offset + 10)
    prior = {row["instance_id"] for row in ordered[:offset]}
    for row in screening:
        if row["id"] in prior:
            row["reason"] = "previous_cohort"
    return ordered[offset:], screening


def prepare(parquet, directory, offset=0):
    chosen, screening = cohort(rows(parquet), offset)
    directory.mkdir(parents=True, exist_ok=False)
    public = []
    for row in chosen:
        identity = row["instance_id"]
        path = directory / (identity + ".txt")
        path.write_bytes(row["problem_statement"].encode())
        public.append({"id": identity, "base": row["base_commit"], "issue_sha256": sha(path.read_bytes())})
    manifest = dict(dataset_sha256=DATASET, order=ORDER, project=PROJECT,
                    cases=public, screening=screening)
    if offset:
        manifest["offset"] = offset
    (directory / "selection.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("parquet", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    prepare(args.parquet, args.output)
