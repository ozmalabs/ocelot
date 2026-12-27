"""Repeat two recorded requests on newer, known Ozma and SDK development cases.

Run with trusted sibling histories. The SDK tests run locally in a temporary
directory. The workflow is compared as data, without starting any CI jobs.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding import run
from evaluation.repository_coding.agent_discovery import verify_history
from evaluation.repository_coding.run import digest, git, require
from scripts.measure_ocelot_utilisation import native_identity

BASELINE = ROOT / "evaluation/ocelot_utilisation/transfer_baseline.json"
SUITE = "conformance/suites/python"
TESTS = [f"{SUITE}/test_ozmapack_{name}.py" for name in (
    "cache", "cache_traffic", "cache_ranges", "cache_projection", "cache_projection_large",
    "cache_peak", "layouts",
)]


def fingerprint(files):
    return digest(json.dumps(files, sort_keys=True, separators=(",", ":")).encode())


def workflow_checks(versions):
    """Check both ordered trigger lists and everything outside them."""
    import yaml

    def split(data):
        document = yaml.load(data, Loader=yaml.BaseLoader)
        groups = {event: document["on"][event].pop("paths") for event in ("push", "pull_request")}
        return document, groups

    preserved, before = split(versions["parent"])
    other, expected = split(versions["reference"])
    require(other == preserved and all(len(expected[k]) == len(before[k]) + 8 for k in before),
            "unexpected scope of the workflow change")
    suite = {"evaluator": digest(Path(__file__).read_bytes()),
             "parent": digest(versions["parent"]), "reference": digest(versions["reference"])}
    outcomes = {}
    for label, text in versions.items():
        settings, groups = split(text)
        checks = {f"{event} ordered paths": value == expected[event]
                  for event, value in groups.items()}
        checks["preserve other settings"] = settings == preserved
        outcomes[label] = {key: sorted(name for name, ok in checks.items() if ok == passed)
                           for key, passed in (("passed", True), ("failed", False))}
    require(versions["reference"] == versions["candidate"], "workflow bytes differ")
    return suite, outcomes


def sdk_checks(repo, record, versions, temp):
    root = temp / "work"
    root.mkdir()
    env = run.environment(temp)
    env["PYTHONPATH"] = str(root / "python")
    path = record["target"]
    run.unpack(repo, root, record["parent"], ["python/ozma_sdk"])
    run.unpack(repo, root, record["commit"], TESTS)
    suite = {name: digest((root / name).read_bytes()) for name in TESTS}
    outcomes = {}
    for label, text in versions.items():
        (root / path).write_bytes(text)
        outcomes[label] = run.check(
            {"case": "cache", "path": path, "tests": SUITE}, root, env,
            versions["parent"], versions["reference"])
        require((root / path).read_bytes() == text and
                all(digest((root / name).read_bytes()) == sha for name, sha in suite.items()),
                "source or tests changed during the run")
    require(len(outcomes["parent"]["failed"]) == 1 and
            outcomes["parent"]["failed"][0].endswith("::test_lifetime_peak"),
            "the parent must fail only the new peak test")
    return suite, outcomes


def attempt(siblings, record, temp):
    from substrate.world_adapter import WorldAdapter

    repo = siblings / record["repo"]
    path = record["target"]
    parent, sources, omitted = read_commit(repo, record["parent"], include_html=False)
    require(git(repo, "rev-parse", record["commit"] + "^").decode().strip() == parent and
            omitted == record["omitted"] and len(sources) == record["source_count"],
            "the corpus does not match the recorded parent")
    checkpoint = temp / "trial.save"
    with closing(WorldAdapter(seeds=())) as agent:
        first = agent.discover_code_change(record["task"], sources)
        require(first["status"] == "needs_clarification" and not first["patch"]
                and not first["revisions"], "review the subject-only outcome")
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        result = agent.clarify_code_change(first["request_id"], sources,
                                          instructions=record["instructions"])
        require(result["clarifies"] == first["request_id"], "lost the first request")
        require(first["corpus_sha256"] == result["corpus_sha256"] == record["corpus_sha256"],
                "search corpus changed")
        require(result["status"] == "proposed", result["reason"])
        revision, = result["revisions"]
        require(revision["path"] == path, "unexpected file")
        request = result["request_id"]
        # Only the evaluator reads the target commit's answer or checks.
        versions = {"parent": sources[path].encode(), "candidate": revision["updated"].encode(),
                    "reference": git(repo, "show", record["commit"] + ":" + path)}
        if record["repo"] == "ozma":
            suite, outcomes = workflow_checks(versions)
            evidence = {"CodeWorkflowPatternGroup": 4}
        else:
            suite, outcomes = sdk_checks(repo, record, versions, temp)
            evidence = {"CodeCounterMeasurement": 2, "CodeOptionalAccessor": 2}
        require(outcomes["candidate"] == outcomes["reference"] and
                outcomes["candidate"]["passed"] and not outcomes["candidate"]["failed"],
                "the candidate or historical implementation did not pass")
        hashes = {key: digest(text) for key, text in versions.items()}
        observed = {key: dict(outcomes[key], sources={path: hashes[key]},
                              suite_sha256=fingerprint(suite)) for key in ("parent", "candidate")}
        assessment = agent.record_code_checks(request, **observed)
        require(assessment["status"] == "improved" and not assessment["regressed"],
                "no demonstrated improvement")
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as agent:
        verify_history(agent, [first, result])
        for kind, expected in evidence.items():
            require(len(list(agent.s.nodes(kind))) == expected, f"missing {kind} on restart")
        restored = agent.record_code_checks(request, **observed)
        require(restored["comparison_id"] == assessment["comparison_id"], "lost assessment")
        repeated = agent.replay_code_change(request, {path: sources[path]})
        require(repeated["revisions"] == result["revisions"] and repeated["patch"] == result["patch"],
                "proposal changed on replay")
        again = agent.replay_code_change(request, {path: revision["updated"]})
        require(again["status"] == "already_satisfied" and not again["patch"], "second change")
        shadow = {path: sources[path], "second/" + path: sources[path]}
        tie = agent.discover_code_change(record["task"], shadow, instructions=record["instructions"])
        require(tie["status"] == "needs_clarification" and not tie["patch"] and
                "ambiguous" in tie["reason"], "did not refuse duplicate source")
    return {
        "repo": record["repo"], "commit": record["commit"], "source_count": len(sources),
        "target": path, "corpus_sha256": result["corpus_sha256"], "subject": first["status"],
        "subject_target_rank": next((n for n, lead in enumerate(first["leads"], 1)
                                     if lead["path"] == path), None),
        "guided": result["status"], "exact": versions["candidate"] == versions["reference"],
        "source_sha256": hashes, "patch_sha256": digest(result["patch"].encode()),
        "suite": suite, "suite_sha256": fingerprint(suite), "checks": outcomes,
        "fixed": assessment["fixed"], "preserved": assessment["preserved"],
        "evidence_nodes": evidence, "restored": True, "answer_restored": True, "idempotent": True,
        "duplicate_target": tie["status"],
    }


def measure(siblings):
    engine = native_identity()
    baseline = json.loads(BASELINE.read_bytes())
    cases = []
    for record in baseline["cases"]:
        with TemporaryDirectory(prefix="oc-transfer-") as directory:
            cases.append(attempt(siblings, record, Path(directory)))
    return {
        "schema": "ocelot.later_changes.v2",
        "scope": "Two development tasks selected after reading the historical diffs. "
                 "Guided inputs frozen before editor changes. The SDK measurement uses seven "
                 "test modules on the production file only. The Android checks compare YAML, "
                 "without running the workflow or emulator.",
        "baseline": str(BASELINE.relative_to(ROOT)), "baseline_sha256": digest(BASELINE.read_bytes()),
        "revision": git(ROOT, "rev-parse", "HEAD").decode().strip(),
        "tracked_changes": bool(git(ROOT, "status", "--porcelain", "--untracked-files=no")),
        "engine": engine, "editor_sha256": digest(coding._ENGINE.read_bytes()),
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report = measure(args.siblings.resolve())
    args.report.write_text(json.dumps(report, indent=2) + "\n")
    for row in report["cases"]:
        print(row["repo"], row["subject"], row["guided"], "fixed", len(row["fixed"]),
              "preserved", row["preserved"], "exact", row["exact"])
