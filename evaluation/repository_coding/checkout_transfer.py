"""Replay worked edits and transfer one import pattern to other source snapshots.

Read historical source with git. Only compile and compare the returned text.
None of the scripts on either side of the edit are imported or executed.
"""
from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import sys
import warnings

ROOT = Path(__file__).resolve().parents[2]
if not __package__:
    sys.path.insert(0, str(ROOT))

from domains.repository_coding import plan_text, propose
from evaluation.repository_coding.run import digest, git

BASE = "203f6dd80abe600e8b9787a82be317f3a5b25ecf"
FIX = "965d632a3383b1f139003a744549bce4059c1d48"
TEACHER = "scripts/enriched_hvpt_accept.py"


def source(revision, path):
    return git(ROOT, "show", f"{revision}:{path}").decode()


def demonstration(before, after):
    a, b = before.splitlines(), after.splitlines()
    edits = [(i, j, k, end) for kind, i, j, k, end in SequenceMatcher(
        None, a, b, autojunk=False).get_opcodes() if kind != "equal"]
    start, _, other, _ = edits[0]
    _, stop, _, last = edits[-1]
    # A blank line is not a teachable statement. Include the next common
    # statement for context when the change adds a trailing blank line.
    if not a[stop - 1] or not b[last - 1]:
        stop += 1
        last += 1
    return "\n".join(a[start:stop]), "\n".join(b[other:last])


def trial(path, original, before, after, expected):
    request = plan_text({
        "lessons": {"setup": {
            "language": "python", "scope": "top_level", "before": before, "after": after,
        }},
        "steps": ["Achieve setup."],
    })
    result = propose(request, {path: original})
    if result["status"] == "needs_clarification":
        if result["patch"] or result["revisions"]:
            raise ValueError("a refusal included an edit")
        return {"outcome": "refused", "reason": result["reason"]}
    if result["status"] != "proposed" or len(result["revisions"]) != 1:
        return {"outcome": "unexpected_status"}
    updated = result["revisions"][0]["updated"]
    if updated != expected:
        return {"outcome": "different_text"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        compile(updated, path, "exec", dont_inherit=True)
    repeated = propose(request, {path: updated})
    if repeated["status"] != "already_satisfied" or repeated["patch"]:
        return {"outcome": "repeat_failed"}
    return {"outcome": "exact", "sha256": digest(updated.encode())}


def summary(rows):
    return {
        "cases": len(rows),
        "outcomes": dict(Counter(r["outcome"] for r in rows.values())),
        "exceptions": {k: v for k, v in rows.items() if v["outcome"] != "exact"},
        "results_sha256": digest(json.dumps(rows, sort_keys=True).encode()),
    }


def run():
    examples = git(ROOT, "diff", "--name-only", "--diff-filter=M", BASE, FIX,
                   "--", "scripts/*.py").decode().splitlines()
    replay = {}
    for path in examples:
        original = source(BASE, path)
        revised = source(FIX, path)
        replay[path] = trial(path, original, *demonstration(original, revised), revised)

    # Two exact spellings of the same literal. The matcher keeps quote
    # tokens fixed. Do not read the other targets' changed files.
    before, after = demonstration(source(BASE, TEACHER), source(FIX, TEACHER))
    spellings = (before, before.replace("'", '"'))
    files = git(ROOT, "grep", "-l", "-F", "-e", spellings[0], "-e", spellings[1],
                BASE, "--", "scripts/*.py").decode().splitlines()
    paths = sorted(row.split(":", 1)[1] for row in files if not row.endswith(":" + TEACHER))
    direct, qualified = {}, {}
    # One revised instruction for the entire cohort. Keep the refusals
    # from the first instruction in the report.
    private = after.replace("import Path", "import Path as _CheckoutPath").replace(
        "Path(__file__)", "_CheckoutPath(__file__)").replace("root", "_checkout_root")
    for path in paths:
        original = source(BASE, path)
        if sum(original.count(s) for s in spellings) != 1:
            raise ValueError(f"expected one literal insertion in {path}")
        old = next(s for s in spellings if s in original)
        for group, replacement in ((direct, after), (qualified, private)):
            group[path] = trial(path, original, old, replacement, original.replace(old, replacement))
    return {
        "schema": "ocelot.coding.checkout_transfer.v1",
        "base": BASE, "worked_change": FIX, "teacher": TEACHER,
        "editor_tree": git(ROOT, "rev-parse", "HEAD:runners/coding").decode().strip(),
        "source_path_list_sha256": digest("\n".join(paths).encode()),
        "also_in_replay": sorted(set(paths) & set(replay)),
        "worked_replay": summary(replay),
        "same_lesson": summary(direct),
        "private_names_lesson": summary(qualified),
    }


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, sort_keys=True))
