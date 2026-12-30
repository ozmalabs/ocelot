"""Replay pinned, instructed edits in disposable snapshots of trusted local Git repositories.

The generator sees one parent file and the recorded instructions. Only the
evaluator reads the target revision, runs programs, or writes temporary files.
No repository is checked out or modified by this script.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import site
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.json")
sys.path.insert(0, str(ROOT))

# Only the parent checkouts supply runtime dependencies. The sibling history
# is pinned even if a checkout advances or contains other uncommitted work.
SUPPORT = {
    **{name: ["src", "tests/conftest.py", "tests/agent_harness.py", "pyproject.toml"]
       for name in ("ozagia-status", "ozagia-turns", "ozagia-budget")},
    "studio-export": ["graph"],
    "sdk-denial": ["python/ozma_sdk", "examples/delivery"],
    "os-details": ["scripts/appimage_pressure.py", "scripts/appimage_cgroup.py",
                   "scripts/appimage_cgroup_stats.py"],
    "ozma-picker": ["ozma-media-desktop", "ozma-media-intent/spec"],
    "ozma-reading": ["ozma-hardware", "Cargo.lock"],
}
SDK = "0a150e45bfaa6e22143c3b9c777c8b6b2311fba2"
TEST_MARK = b"#[cfg(test)]\nmod tests"
CRATE = ROOT / "runners" / "coding"


def require(value, message):
    if not value:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], timeout=90)


def unpack(repo, root, commit, files):
    data = git(repo, "archive", commit, "--", *files)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        archive.extractall(root, filter="data")


def execute(root, env, args, *, data=None, allow_failure=False):
    proc = subprocess.run(args, cwd=root, env=env, input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=240)
    log = proc.stdout.decode(errors="replace")
    if proc.returncode and not allow_failure:
        raise RuntimeError(f"{args[0]} exited {proc.returncode}\n{log[-1800:]}")
    return proc.returncode, log


def environment(temp):
    home = temp / "home"
    home.mkdir()
    return {
        **{k: v for k, v in os.environ.items() if k in (
            "PATH", "NODE_PATH", "LANG", "LC_ALL", "LD_LIBRARY_PATH", "OZMA_CHROMIUM",
            "RUSTUP_HOME", "CARGO_HOME", "PLAYWRIGHT_BROWSERS_PATH", "PYTHONUSERBASE")},
        "HOME": str(home), "TMPDIR": str(home), "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_STATE_HOME": str(home / "state"), "OZAGIA_EVAL_LIVE": "0",
        "OZMA_NO_LLM": "1", "OCELOT_TEST_LIVE_STATE": "0", "OZMA_SEED_PERSIST_DISABLED": "1",
        "OZMA_PICKER_XVFB": "1", "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUSERBASE": site.getuserbase(),
        "CARGO_HOME": os.environ.get("CARGO_HOME", str(Path.home() / ".cargo")),
        "RUSTUP_HOME": os.environ.get("RUSTUP_HOME", str(Path.home() / ".rustup")),
        "PLAYWRIGHT_BROWSERS_PATH": os.environ.get(
            "PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache/ms-playwright")),
    }


def prepare(case, siblings, root, parent, env):
    """Collect the acceptance checks only after source generation has finished."""
    repo, target = siblings / case["repo"], case["commit"]
    key, path = case["case"], case["path"]
    files = [*SUPPORT.get(key, []), path]
    unpack(repo, root, parent, files)
    if "tests" in case:
        unpack(repo, root, target, [case["tests"]])
    if key == "os-details":
        unpack(siblings / "ozma-sdk", root, SDK, ["python/ozma_sdk"])
    if key == "sdk-denial" and "OZMA_CHROMIUM" not in env:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as driver:
            env["OZMA_CHROMIUM"] = driver.chromium.executable_path
    if key == "studio-export":
        execute(root / "graph", env, ["tsc", "-p", "tsconfig.json"])
    if key == "ozma-reading":
        # Isolate the portable parser from the rest of the desktop workspace.
        manifest = git(repo, "show", f"{parent}:Cargo.toml").decode()
        dependencies = re.findall(r"^(?:anyhow|serde|serde_json|tracing)\s*=.*$", manifest, re.M)
        require(len(dependencies) == 4, "incomplete workspace dependency snapshot")
        (root / "Cargo.toml").write_text(
            '[workspace]\nmembers=["ozma-hardware"]\nresolver="2"\n[workspace.dependencies]\n'
            + "\n".join(dependencies) + "\n")
    env["PYTHONPATH"] = os.pathsep.join(str(root / directory) for directory in
                                        ("src", "python", "ozma-media-desktop"))
    return git(repo, "show", f"{target}:{path}")


def workflow_checks(path, parent):
    """A local acceptance specification for the commit without upstream tests."""
    import yaml
    old = yaml.load(parent, Loader=yaml.BaseLoader)
    new = yaml.load(path.read_bytes(), Loader=yaml.BaseLoader)
    watch = "tools/check_office_browser.py"
    rows = {}
    for event in ("push", "pull_request"):
        paths = new["on"][event]["paths"]
        rows[event] = paths.count(watch) == 1
        paths[:] = [item for item in paths if item != watch]
    rows["all_other_paths_and_jobs_preserved"] = old == new
    return rows


def check(case, root, env, parent, reference):
    key, path = case["case"], root / case["path"]
    if key == "sdk-workflow":
        rows = workflow_checks(path, parent)
    elif key == "studio-export":
        code, out = execute(root / "graph", env, ["node", case["tests"].removeprefix("graph/")],
                            allow_failure=True)
        require((not code and "passed at 1440px" in out and "passed at 390px" in out) or
                (code and "AssertionError" in out and "region names" in out), out[-1400:])
        rows = {"browser.mjs": code == 0}
    elif key == "ozma-reading":
        # The upstream unit tests share a file with production. Transplant
        # that module only, equally on both sides, then restore source bytes.
        raw = path.read_bytes()
        require(raw.count(TEST_MARK) == reference.count(TEST_MARK) == 1, "missing embedded tests")
        try:
            path.write_bytes(raw.split(TEST_MARK)[0] + TEST_MARK + reference.split(TEST_MARK)[1])
            code, out = execute(root, env, [
                "cargo", "test", "--offline", "-j1", "-p", "ozma-hardware", "--lib",
                "windows::tests::smart_json", "--", "--test-threads=1"], allow_failure=True)
        finally:
            path.write_bytes(raw)
        rows = {name: status == "ok" for name, status in
                re.findall(r"^test (\S+) \.\.\. (ok|FAILED)$", out, re.M)}
        require(len(rows) == 4 and bool(code) == (not all(rows.values())), out[-1400:])
    else:
        prefix = ["xvfb-run", "-a"] if key == "ozma-picker" else []
        xml = root.parent / "pytest.xml"
        xml.unlink(missing_ok=True)
        selector = case["tests"] + ("::" + case["test_name"] if "test_name" in case else "")
        code, out = execute(root, env, [*prefix, sys.executable, "-m", "pytest", "-q",
                            "--tb=short", "--junitxml", xml, selector], allow_failure=True)
        require(code in (0, 1) and xml.exists(), out[-1600:])
        tree = ElementTree.parse(xml)
        require(tree.find(".//error") is None and tree.find(".//skipped") is None, out[-1600:])
        rows = {}
        for item in tree.iter("testcase"):
            name = item.get("classname") + "::" + item.get("name")
            rows[name] = rows.get(name, True) and item.find("failure") is None
        require(rows and bool(code) == (not all(rows.values())), out[-1600:])
        if key == "os-details":
            _, help_text = execute(root, env, [sys.executable, path, root, "executions", "--help"])
            rows["executions --help includes --details"] = "--details" in help_text
    return {k: sorted(name for name in rows if rows[name] == expected)
            for k, expected in (("passed", True), ("failed", False))}


def apply_candidate(case, root, env, candidate):
    if case["case"] != "ozagia-status":
        diff = candidate["patch"].encode()
        execute(root, env, ["git", "apply", "--check", "-"], data=diff)
        execute(root, env, ["git", "apply", "-"], data=diff)
        return "git apply in temporary snapshot"
    # Exercise the actual dispatcher and check both pins plus the original
    # backup. Never substitute another writer if review or application fails.
    args = [sys.executable, ROOT / "scripts/ocelot_code.py", "--file", case["path"],
            "--instruction", "\n".join(case["instructions"]), "--json"]
    prepared = json.loads(execute(root, env, [*args, "--prepare"])[1])
    rev, = candidate["revisions"]
    require(prepared["new_sha256"] == rev["after"], "reviewed different output")
    write = json.loads(execute(root, env, [*args, "--apply", "--review", prepared["review"],
                                            "--base-sha256", rev["before"]])[1])
    require(write["applied"] and digest(Path(write["backup"]).read_bytes()) == rev["before"],
            "missing backup of original bytes")
    return "Ozagia reviewed edit with verified backup"


def generate(instructions, path, original):
    from domains.repository_coding import propose

    candidate = propose("\n".join(instructions), {path: original.decode()})
    require(candidate["status"] == "proposed", candidate["reason"] or candidate["status"])
    rev, = candidate["revisions"]
    require(rev["before"] == digest(original) and rev["path"] == path, "wrong source")
    require(rev["after"] == digest(rev["updated"].encode()), "wrong output")
    again = propose("\n".join(instructions), {path: rev["updated"]})
    require(again["status"] == "already_satisfied" and not again["patch"], "unstable instruction")
    return candidate


def withdrawals(case, raw):
    """Plan the controls before any reference code or acceptance test is read."""
    from domains.repository_coding import propose

    lines = case["instructions"]
    for i in range(len(lines)):
        reduced = lines[:i] + lines[i + 1:]
        if not reduced:
            yield i, None, None
            continue
        partial = propose("\n".join(reduced), {case["path"]: raw.decode()})
        yield i, {**case, "instructions": reduced}, partial


def measure_withdrawal(index, variant, partial, siblings, parent, raw, baseline, edited):
    """Report loss of an observed effect separately from a structural dependency."""
    row = {"omitted_instruction": index + 1}
    if variant is None or partial["status"] == "already_satisfied":
        observed = baseline
        row.update(output_sha256=digest(raw), application="parent")
    elif partial["status"] == "needs_clarification":
        return {**row, "status": "unmeasured", "reason": partial["reason"]}
    else:
        with TemporaryDirectory(prefix="ocelot-withdrawal-") as temporary:
            temp = Path(temporary)
            env = environment(temp)
            root = temp / "source"
            root.mkdir()
            target = root / variant["path"]
            reference = prepare(variant, siblings, root, parent, env)
            require(target.read_bytes() == raw, "withdrawal did not start on parent")
            method = apply_candidate(variant, root, env, partial)
            expected = partial["revisions"][0]["updated"].encode()
            require(target.read_bytes() == expected, "wrong withdrawal bytes")
            observed = check(variant, root, env, raw, reference)
            require(target.read_bytes() == expected, "a withdrawal test changed the proposal")
            row.update(output_sha256=digest(expected), application=method)
    require(sorted(observed["passed"] + observed["failed"]) == edited["passed"],
            "withdrawal test set differs")
    return {**row, "status": "distinguished" if observed["failed"] else "indistinguishable",
            "failed": observed["failed"], "passed_count": len(observed["passed"])}


def replay(case, siblings):
    from domains.repository_coding import compare

    repo, path = siblings / case["repo"], case["path"]
    parent = git(repo, "rev-parse", case["commit"] + "^").decode().strip()
    raw = git(repo, "show", f"{parent}:{path}")
    candidate = generate(case["instructions"], path, raw)
    controls = list(withdrawals(case, raw))
    if "alternative" in case:
        other = generate(case["alternative"], path, raw)
        require(other["patch"] == candidate["patch"], "demonstration diverged from direct instruction")
    with TemporaryDirectory(prefix="ocelot-code-") as temporary:
        temp = Path(temporary)
        env = environment(temp)
        root = temp / "source"
        root.mkdir()
        reference = prepare(case, siblings, root, parent, env)
        checks = ((root / case["tests"]).read_bytes() if "tests" in case
                  else reference.split(TEST_MARK)[1] if case["case"] == "ozma-reading"
                  else Path(__file__).read_bytes())
        suite = digest(json.dumps([
            case["case"], parent, digest(checks), case.get("test_name"), digest(Path(__file__).read_bytes())
        ]).encode())
        target = root / path
        require(target.read_bytes() == raw, "parent snapshot mismatch")
        baseline = check(case, root, env, raw, reference)
        require(baseline["failed"] and target.read_bytes() == raw, "ineffective or mutating control")
        method = apply_candidate(case, root, env, candidate)
        proposal = target.read_bytes()
        require(proposal == candidate["revisions"][0]["updated"].encode(), "wrong edit bytes")
        edited = check(case, root, env, raw, reference)
        require(target.read_bytes() == proposal, "acceptance checks changed proposed bytes")
        assessment = compare(
            candidate,
            {**baseline, "sources": {path: digest(raw)}, "suite_sha256": suite},
            {**edited, "sources": {path: digest(proposal)}, "suite_sha256": suite},
        )
        require(assessment["status"] == "improved",
                f"behavioral comparison: {assessment['status']}, failures: {edited['failed']}")
        root_node, = (n for n in assessment.pop("native_graph")["nodes"]
                      if n["type"] == "CodeBehaviorComparison")
        omitted = [measure_withdrawal(*control, siblings, parent, raw, baseline, edited)
                   for control in controls]
        return {
            **case, "parent": parent, "original_sha256": digest(raw), "output_sha256": digest(proposal),
            "target_sha256": digest(reference), "patch_sha256": digest(candidate["patch"].encode()),
            "engine": candidate["engine"], "application": method, "idempotent": True,
            "file_match": proposal == reference,
            "production_match": (proposal.split(TEST_MARK)[0] == reference.split(TEST_MARK)[0]
                                 if case["case"] == "ozma-reading" else proposal == reference),
            **({"alternative_patch_match": True} if "alternative" in case else {}),
            "control": baseline, "edited": edited, "withdrawals": omitted,
            "comparison": {**root_node["attrs"], **assessment},
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--case", action="append", help="replay just the named case (repeatable)")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    cases = json.loads(CASES.read_text())
    if args.case and not set(args.case) <= {c["case"] for c in cases}:
        parser.error("unknown case")
    execute(ROOT, os.environ, ["cargo", "build", "--locked", "--manifest-path", CRATE / "Cargo.toml"])
    results = []
    for case in cases:
        if args.case and case["case"] not in args.case:
            continue
        row = replay(case, args.siblings.resolve())
        results.append(row)
        print(row["case"], len(row["control"]["failed"]), "control failures,",
              len(row["edited"]["passed"]), "checks passed, exact production match",
              row["production_match"], flush=True)
    if args.report:
        paths = [CASES, Path(__file__), ROOT / "domains/repository_coding.py", ROOT / "scripts/ocelot_code.py",
                 CRATE / "Cargo.toml", CRATE / "Cargo.lock", *sorted((CRATE / "src").rglob("*.rs"))]
        evidence = ROOT / "runners/dsl/python/substrate_rs/_native.build.json"
        native = json.loads(evidence.read_text())
        require(all(digest((ROOT / p).read_bytes()) == h for p, h in native["files"].items()),
                "the shared substrate sources no longer match their build manifest")
        report = {
            "schema": "ocelot.repository_coding.v1",
            "scope": "Retrospective, explicitly instructed edits. Unless stated otherwise the "
                     "operator author saw the reference implementation. Only instructions and "
                     "the parent file enter generation. No model or live deployment.",
            "inputs": {str(p.resolve().relative_to(ROOT)): digest(p.read_bytes()) for p in paths},
            "substrate_source_fingerprint": native["source_fingerprint"],
            "rustc": execute(ROOT, os.environ, ["rustc", "--version"])[1].strip(),
            "withdrawal_method": "Omit each primary instruction independently, regenerate "
                                 "on the parent, and compare the same checks. A structural "
                                 "dependency can leave an effect unmeasured.",
            "os_details_sdk_fixture": SDK,
            "cases": results,
        }
        args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
