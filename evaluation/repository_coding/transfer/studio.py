"""Exercise a supervised cross-file UI change on a local Studio history."""
import argparse
import json
from pathlib import Path
import re
import tempfile

from domains.repository_checks import sha
from domains.repository_snapshot import read_commit
from ..repair.fixtures import apply, write
from ..run import environment, execute, require, unpack
from .inputs import git, version

PLAN = Path(__file__).with_name("studio-scenes.json")
PARENT = "834a5dec65bb94c05a197bf9c1f703c9d37eac40"
REVISION = "805e3949e3739e7e486c21e04e598c496faf96ae"
PAGE = "graph/studio/index.html"
HANDLER = "graph/studio/studio.mjs"
BROWSER = "graph/tests/browser.mjs"


def browser(tree, env, *, expect_failure=False):
    code, log = execute(tree / "graph", env, ["node", "tests/browser.mjs"], allow_failure=True)
    if expect_failure:
        require(code and "AssertionError" in log and "Scene added" in log, log[-900:])
        return {"parent_rejects_missing_feedback": True}
    return browser_outcomes(code, log)


def browser_outcomes(code, log):
    outcomes = {
        "desktop": "passed at 1440px",
        "mobile": "passed at 390px",
        "separate_display": "Independent display received pixels and cleared on revoke",
        "multiple_workers": "256 fixture workers, synchronized update and invalidation passed",
        "subscription": "Live subscription, comparison and source loss passed",
    }
    require(not code and all(s in log for s in outcomes.values()), log[-1400:])
    return dict.fromkeys(outcomes, True)


def unit_checks(root, env):
    paths = sorted(str(p.relative_to(root / "graph")) for p in (root / "graph/tests").glob("*.test.mjs"))
    require(paths, "no Studio test files")
    _, summary = execute(root / "graph", env, ["node", "--test", "--test-concurrency=2", *paths])
    result = {}
    for field in ("pass", "fail", "skipped"):
        value = re.search(rf"(?:#|ℹ) {field} (\d+)", summary)
        require(value, summary[-600:])
        result["unit_" + field] = int(value.group(1))
    require(result["unit_pass"] and not result["unit_fail"], "unit tests failed")
    return result


def checks(repo, patch, updated):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = environment(root)
        unpack(repo, root, PARENT, ["graph"])
        unpack(repo, root, REVISION, [BROWSER])
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
        result = browser(root, env, expect_failure=True)
        print("Parent rejected", flush=True)
        unified = re.sub(r"^--- a/(graph/studio/\S+)\n\+\+\+ b/\1$",
                         r"diff --git a/\1 b/\1\n\g<0>", patch, flags=re.M)
        apply(root, unified, "graph")
        for name, text in updated.items():
            require((root / name).read_bytes() == text.encode(), "applied patch differs from proposal")
        require((root / BROWSER).read_bytes() == version(repo, REVISION, BROWSER).encode(), "test changed")
        result["proposal"] = browser(root, env)
        print("Proposal passed", flush=True)
        result.update(unit_checks(root, env))
        unpack(repo, root, REVISION, [PAGE, HANDLER])
        result["reference"] = browser(root, env)
        return result


def propose(repo):
    from domains import repository_coding as coding

    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "changed parent")
    files = read_commit(repo, PARENT, include_html=True)[1]
    instructions = coding.plan_text(json.loads(PLAN.read_bytes()))
    subject = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    answer = coding.discover(subject, files, instructions=instructions)
    require(answer["status"] == "proposed", str(answer.get("reason")))
    updated = {r["path"]: r["updated"] for r in answer["revisions"]}
    require(len(answer["revisions"]) == 2 and set(updated) == {PAGE, HANDLER}, "wrong scope")
    require(all(text == version(repo, REVISION, path) for path, text in updated.items()),
            "the supplied production instructions do not reproduce these two files")
    return files, instructions, subject, answer, updated


def replay(repo):
    from domains import repository_coding as coding

    files, instructions, subject, answer, updated = propose(repo)
    again = coding.propose("In matching file\n" + instructions, updated)
    require(again["status"] == "already_satisfied" and not again["patch"], str(again.get("reason")))
    pair = {k: files[k] for k in updated}
    inputs = {
        "missing_page": {HANDLER: files[HANDLER]},
        "missing_callback": {PAGE: files[PAGE]},
        "extra_button": {**pair, PAGE: pair[PAGE] + '<button id="saveScene">Other</button>'},
        "occupied_help": {**pair, PAGE: pair[PAGE] + '<div id="sceneHelp">Other</div>'},
        "changed_feedback": {**pair, HANDLER: pair[HANDLER].replace("camera before saving.", "camera.")},
        "other_page": {**pair, "example.html": pair[PAGE]},
    }
    negatives = {}
    for name, changed in inputs.items():
        result = coding.discover(subject, changed, instructions=instructions)
        negatives[name] = result["status"] == "needs_clarification" and not result["patch"] and not result["revisions"]
    require(all(negatives.values()), str(negatives))
    return dict(schema="ocelot.transfer.studio.v1", parent=PARENT, reference=REVISION, snapshots=len(files),
                engine_sha256=sha(coding._ENGINE.read_bytes()), plan_sha256=sha(PLAN.read_bytes()),
                instructions_bytes=len(instructions.encode()), patch_sha256=sha(answer["patch"].encode()),
                exact_production_files=sorted(updated), second=again["status"], refused=negatives,
                results=checks(repo, answer["patch"], updated))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.repo)))


if __name__ == "__main__":
    main()
