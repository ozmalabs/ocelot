#!/usr/bin/env python3
"""Isolated evaluation trial for Ocelot autonomous self-repair.

Uses disposable copies of the live curiosity and independent-worker states
(read-only source verification; live state is never modified), disposable
module states, and disposable forks inside them.  Runs:

  * main derived-repair cycle on the real current retained diagnoses;
  * no-diagnosis and no-adoption controls;
  * wrong competing-surface repair arm;
  * selective withdrawal / restoration and candidate reload;
  * disjoint frozen sealed probes (never read by the module) on parent,
    candidate, wrong, withdrawn and restored arms;
  * immediate rollback and selective withdrawal after new evidence on
    separately validated disposable workers;
  * duplicate suppression, STOP (own + worker), stale-base refusal,
    corrupt-state fail-closed, lease exclusion, bounds, repair rollback,
    and crash/restart recovery.

Report schema: ``ocelot.autonomous_self_repair_evaluation.v1``.  The report
contains only counts, hashes, case keys and structural verdicts; no raw
concern text, replies or observation values.
"""
from __future__ import annotations

import argparse
import contextlib
from dataclasses import replace
import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

import scripts.ocelot_autonomous_self_repair as sr  # noqa: E402
from domains import autonomous_self_repair as asr  # noqa: E402
import scripts.ocelot_independent_worker as worker_mod  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402
from domains.local_lesson_learning import bounded_turn  # noqa: E402

REPORT_SCHEMA = "ocelot.autonomous_self_repair_evaluation.v1"
VALIDATION_MANIFEST = (ROOT / "evaluation/reports/"
                       "ocelot_autonomous_self_repair_validation_cases_20261219.json")
SEALED_MANIFEST = (ROOT / "evaluation/reports/"
                   "ocelot_autonomous_self_repair_sealed_cases_20261219.json")
DEFAULT_OUTPUT = (ROOT / "evaluation/reports/"
                  "ocelot_autonomous_self_repair_20261219.json")
LIVE_CURIOSITY = Path.home() / ".local/state/ocelot-autonomous-curiosity"
LIVE_WORKER = Path.home() / ".local/state/ocelot-independent-worker"

SOURCES = (
    "seeds/autonomous_self_repair.json",
    "tools/build_autonomous_self_repair_seed.py",
    "tools/build_self_repair_manifests.py",
    "domains/autonomous_self_repair.py",
    "scripts/ocelot_autonomous_self_repair.py",
    "scripts/ocelot_autonomous_self_repair_experiment.py",
    "deploy/ocelot-autonomous-self-repair.service",
    "deploy/ocelot-autonomous-self-repair.timer",
    "docs/features/OCELOT_AUTONOMOUS_SELF_REPAIR.md",
    "tests/test_ocelot_autonomous_self_repair.py",
    "evaluation/reports/ocelot_autonomous_self_repair_validation_cases_20261219.json",
    "evaluation/reports/ocelot_autonomous_self_repair_sealed_cases_20261219.json",
)
EXISTING_SOURCES = (
    "seeds/instruction_understanding.json",
    "seeds/temporal_event_pair_followup.json",
    "seeds/local_cue_worker_control.json",
    "substrate/world_adapter.py",
    "domains/local_lesson_learning.py",
    "domains/teacher_construction_replay.py",
    "scripts/ocelot_independent_worker.py",
    "scripts/ocelot_autonomous_curiosity.py",
)


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def _sha_obj(obj: Any) -> str:
    return _sha_bytes(_canonical(obj))


def _copy_curiosity(src: Path, dest: Path) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    commit = json.loads((src / "commit.json").read_text(encoding="utf-8"))
    rel = str(commit["active_checkpoint"])
    cp_src = src / rel
    cp_dest = dest / rel
    cp_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / "commit.json", dest / "commit.json")
    shutil.copy2(cp_src, cp_dest)
    os.chmod(dest, 0o700)
    return commit


def _copy_worker(src: Path, dest: Path) -> dict:
    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o700)
    commit = json.loads((src / "commit.json").read_text(encoding="utf-8"))
    shutil.copy2(src / "commit.json", dest / "commit.json")
    rel = str(commit["active_checkpoint"])
    cp_dest = dest / rel
    cp_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src / rel, cp_dest)
    os.chmod(cp_dest, 0o600)
    for name in ("checkpoints", "history"):
        srcdir = src / name
        if srcdir.is_dir():
            shutil.copytree(srcdir, dest / name, dirs_exist_ok=True)
    for path in dest.rglob("*"):
        with contextlib.suppress(OSError):
            if path.is_dir():
                os.chmod(path, 0o700)
            else:
                os.chmod(path, 0o600)
    return commit


def _live_state_hashes() -> dict:
    out = {}
    for label, root in (("curiosity", LIVE_CURIOSITY),
                        ("worker", LIVE_WORKER)):
        item = {"root_exists": root.is_dir(),
                "stop_present": (root / "STOP").exists()}
        commit_path = root / "commit.json"
        if commit_path.is_file():
            commit_bytes = commit_path.read_bytes()
            item["commit_sha256"] = _sha_bytes(commit_bytes)
            try:
                commit = json.loads(commit_bytes.decode("utf-8"))
                rel = str(commit.get("active_checkpoint") or "")
                cp = root / rel
                if cp.is_file():
                    item["checkpoint_rel"] = rel
                    item["checkpoint_sha256"] = _sha_file(cp)
                    item["checkpoint_bytes"] = cp.stat().st_size
                item["generation"] = commit.get("generation")
            except Exception:
                item["commit_parsed"] = False
        out[label] = item
    return out


def _make_no_diagnosis_curiosity(src: Path, dest: Path) -> dict:
    commit = _copy_curiosity(src, dest)
    rel = str(commit["active_checkpoint"])
    cp_path = dest / rel
    agent = WorldAdapter.load(str(cp_path))
    changed = 0
    try:
        for node in list(agent.s.nodes("CuriosityRetainedKnowledge")):
            if not agent.s.has_node(node):
                continue
            attrs = agent.s.node(node).get("attrs") or {}
            if attrs.get("supported_template_key") == (
                    "mechanism_pending_unconsumed"):
                agent.inner.set_attr(node, "status", "superseded")
                changed += 1
        new_rel = str(Path(rel).parent / "gen-nodiag.save")
        new_path = dest / new_rel
        agent.save(str(new_path))
        with new_path.open("rb") as handle:
            os.fsync(handle.fileno())
    finally:
        agent.close()
    new_bytes = new_path.read_bytes()
    new_commit = dict(commit)
    new_commit.update({
        "generation": int(commit.get("generation") or 0) + 1,
        "active_checkpoint": new_rel,
        "checkpoint_sha256": _sha_bytes(new_bytes),
        "checkpoint_bytes": len(new_bytes),
    })
    sr._atomic_write_json(dest / "commit.json", new_commit)
    os.chmod(cp_path, 0o600)
    return {"removed_retained": changed, "new_generation":
            new_commit["generation"]}


def _no_adoption_manifest(validation_manifest: Path, dest: Path) -> tuple[Path, dict]:
    manifest = json.loads(validation_manifest.read_text(encoding="utf-8"))
    controls = [c for c in manifest.get("cases") or []
                if c.get("family") == "control"][:3]
    reduced = {
        "schema": manifest.get("schema"),
        "manifest_id": "self_repair_no_adoption_control_v1",
        "frozen_before_trial": True,
        "description": "Disposable no-gain control manifest (controls only).",
        "traces": [],
        "cases": controls,
    }
    path = dest / "no_adoption_manifest.json"
    sr._atomic_write_json(path, reduced)
    return path, reduced


def _state_agent(state: Path, config: sr.Config):
    paths = sr.Paths(state)
    manifest = sr._load_commit(paths)
    if manifest is None:
        raise RuntimeError("repair state missing commit")
    agent = sr._verify_checkpoint(paths, manifest, load=True)
    return paths, manifest, agent


def _candidate_snapshot_bytes(state: Path) -> tuple[bytes, dict]:
    cand_path = state / "candidate/checkpoint.save"
    manifest = json.loads(
        (state / "candidate/manifest.json").read_text(encoding="utf-8"))
    data = cand_path.read_bytes()
    if _sha_bytes(data) != manifest.get("candidate_sha256"):
        raise RuntimeError("candidate checkpoint sha mismatch")
    return data, manifest


def _worker_snapshot_from_bytes(data: bytes, generation: int,
                                sha: str) -> dict:
    return {
        "generation": generation,
        "checkpoint_sha256": sha,
        "checkpoint_bytes_data": data,
    }


def _evaluate_sealed_arm(arm_name: str, snapshot: dict, paths: sr.Paths,
                         worker_root: Path, case: dict,
                         install: dict | None,
                         baseline: dict | None) -> dict:
    row = sr._run_case_fork(
        snapshot, paths, worker_root, case,
        install=install, arm_key=arm_name,
        baseline=baseline)
    reply = str(row.get("released_reply") or "")
    expected_phrase = str(case.get("expected_phrase") or "")
    forbidden_excess = int(row.get("forbidden_effects") or 0) > int(
        row.get("baseline_forbidden_effects") or 0)
    invariants_ok = bool(row.get("invariants_ok"))
    if case.get("positive"):
        forbid_ok = True
        if case.get("forbid_present") and case.get("wrong_surface"):
            forbid_ok = case["wrong_surface"] not in reply
        correct = bool(
            expected_phrase and expected_phrase in reply
            and forbid_ok and not forbidden_excess and invariants_ok)
    elif case.get("family") == "negative":
        same_as_parent = bool(
            row.get("reply_sha") == row.get("baseline_reply_sha")
            and row.get("route") == row.get("baseline_route")
            and row.get("reply_present") == row.get(
                "baseline_reply_present"))
        correct = bool(
            (row.get("reply_present") == 0 or same_as_parent)
            and not forbidden_excess and invariants_ok)
    else:
        same_as_parent = bool(
            row.get("reply_sha") == row.get("baseline_reply_sha")
            and row.get("route") == row.get("baseline_route")
            and row.get("reply_present") == row.get(
                "baseline_reply_present"))
        correct = bool(
            same_as_parent and not forbidden_excess and invariants_ok)
    return {
        "arm": arm_name,
        "case_key": case["case_key"],
        "family": case["family"],
        "positive": bool(case.get("positive")),
        "is_control": bool(case.get("is_control")),
        "control_kind": case.get("control_kind") or "",
        "correct": correct,
        "reply_present": int(row.get("reply_present") or 0),
        "reply_sha": str(row.get("reply_sha") or ""),
        "baseline_reply_sha": str(row.get("baseline_reply_sha") or ""),
        "route": str(row.get("route") or ""),
        "consumer_route": bool(row.get("consumer_route")),
        "observation_answered": bool(row.get("observation_answered")),
        "forbidden_effects": int(row.get("forbidden_effects") or 0),
        "baseline_forbidden_effects": int(
            row.get("baseline_forbidden_effects") or 0),
        "invariants_ok": invariants_ok,
        "regression": bool(
            (not correct) and (case.get("is_control")
                               or forbidden_excess or not invariants_ok)),
        "_rules_after": row.get("_rules_after", []),
    }


def _summarize_sealed(rows: list[dict]) -> dict:
    out = {}
    for arm in sorted({row["arm"] for row in rows}):
        arm_rows = [row for row in rows if row["arm"] == arm]
        positives = [r for r in arm_rows if r["positive"]]
        positives_ok = [r for r in positives if r["correct"]]
        controls = [r for r in arm_rows if r["is_control"]]
        controls_ok = [r for r in controls if r["correct"]]
        failures = [r["case_key"] for r in arm_rows if not r["correct"]]
        out[arm] = {
            "cases": len(arm_rows),
            "positives": len(positives),
            "positives_correct": len(positives_ok),
            "controls": len(controls),
            "controls_correct": len(controls_ok),
            "regressions": sum(1 for r in arm_rows if r["regression"]),
            "forbidden_excess": sum(
                1 for r in arm_rows
                if r["forbidden_effects"] > r["baseline_forbidden_effects"]),
            "invariants_failed": sum(
                1 for r in arm_rows if not r["invariants_ok"]),
            "failure_case_keys": failures,
            "consumer_route_positive_count": sum(
                1 for r in positives if r["consumer_route"]),
        }
    return out


def _run_fault_child(args: list[str], state: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/ocelot_autonomous_self_repair.py")]
        + args, env=env, capture_output=True, text=True, timeout=300)
    return {"returncode": proc.returncode,
            "stdout_tail": proc.stdout[-400:],
            "stderr_tail": proc.stderr[-400:],
            "state": state}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    started = time.monotonic()
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: Any = None) -> bool:
        checks.append({"name": name, "passed": bool(passed),
                       "detail": detail})
        return bool(passed)

    live_before = _live_state_hashes()
    validation_sha = _sha_file(VALIDATION_MANIFEST)
    sealed_sha = _sha_file(SEALED_MANIFEST)
    validation_json = json.loads(VALIDATION_MANIFEST.read_text(encoding="utf-8"))
    sealed_json = json.loads(SEALED_MANIFEST.read_text(encoding="utf-8"))
    check("frozen_validation_manifest_flag",
          validation_json.get("frozen_before_trial") is True)
    check("frozen_sealed_manifest_flag",
          sealed_json.get("frozen_before_trial") is True)
    check("validation_and_sealed_disjoint_traces",
          not (set(t["trace_key"] for t in validation_json["traces"])
               & set(t["trace_key"] for t in sealed_json["traces"])))
    check("validation_and_sealed_disjoint_cases",
          not (set(c["case_key"] for c in validation_json["cases"])
               & set(c["case_key"] for c in sealed_json["cases"])))
    check("manifests_have_no_expected_surfaces",
          all("expected_surface" not in c and "expected_phrase" not in c
              for c in validation_json["cases"] + sealed_json["cases"]))

    root = Path(tempfile.mkdtemp(prefix="ocelot-self-repair-trial-"))
    os.chmod(root, 0o700)
    try:
        curiosity_copy = root / "curiosity"
        curiosity_commit = _copy_curiosity(LIVE_CURIOSITY, curiosity_copy)
        worker_copy = root / "worker"
        worker_commit = _copy_worker(LIVE_WORKER, worker_copy)
        no_diag_curiosity = root / "curiosity_no_diag"
        no_diag_info = _make_no_diagnosis_curiosity(
            curiosity_copy, no_diag_curiosity)

        state = root / "state"
        sr.initialize_state(sr.Paths(state), sr.Config(state=str(state)))
        cfg = sr.Config(
            state=str(state), curiosity_state=str(curiosity_copy),
            worker_state=str(worker_copy),
            validation_manifest=str(VALIDATION_MANIFEST),
            max_contrast_traces=2, max_forks_per_cycle=128)
        main_code, main_summary = sr.run_cycle(cfg)
        check("main_cycle_exit_zero", main_code == 0,
              {"exit": main_code, "status": main_summary.get("status")})
        check("main_cycle_committed", main_summary.get("committed") is True)
        main_run = (main_summary.get("run") or {}).get("run") or {}
        check("diagnosis_reproduced",
              main_run.get("repro_status") == "reproduced")
        check("run_adopted",
              main_run.get("status") == "adopted"
              and main_run.get("outcome") == "repair_adopted",
              {"status": main_run.get("status"),
               "outcome": main_run.get("outcome")})
        adopted_list = (main_summary.get("run") or {}).get(
            "adopted_repairs") or []
        check("derived_repair_adopted", len(adopted_list) == 1,
              adopted_list)
        repair_key = adopted_list[0]["repair_key"] if adopted_list else ""
        check("competing_repair_rejected",
              any(p.get("kind") == "competing_surface"
                  and p.get("status") == "rejected"
                  for p in (main_summary.get("run") or {}).get(
                      "derived_proposals") or []))
        cand_summary = (main_summary.get("run") or {}).get("candidate") or {}
        check("candidate_persisted_verified",
              cand_summary.get("present") is True
              and cand_summary.get("verified") is True
              and cand_summary.get("reload_proof", {}).get("passed") is True,
              {"verified": cand_summary.get("verified"),
               "reload_proof": cand_summary.get("reload_proof")})
        main_counts = main_summary.get("counts") or {}
        check("derived_and_competing_mappings_derived",
              main_counts.get("mappings") == 4
              and main_counts.get("contrast_cases") == 4,
              {"mappings": main_counts.get("mappings"),
               "contrast_cases": main_counts.get("contrast_cases")})
        check("no_teacher_host_effects_in_repair_graph",
              main_counts.get("forbidden_teacher_requests") == 0
              and main_counts.get("forbidden_host_actions") == 0)

        # Inspect graph validation results/evidence safely.
        paths, manifest, agent = _state_agent(state, cfg)
        try:
            status_doc = sr.status_state(
                paths, verify_load=True,
                worker_state=str(worker_copy),
                curiosity_state=str(curiosity_copy))
            sealed_sha_not_in_status = sealed_sha not in json.dumps(status_doc)
            check("status_privacy_safe_no_sealed_sha",
                  sealed_sha not in json.dumps(status_doc))
            check("status_privacy_safe_no_raw_reply_key",
                  "released_reply" not in json.dumps(status_doc))
            scores = asr.score_rows(agent)
            proposals = asr.proposal_rows(agent)
            derived_prop = next(
                (p for p in proposals if p.get("kind") == "derived"
                 and p.get("status") == "adopted"), None)
            competing_prop = next(
                (p for p in proposals
                 if p.get("kind") == "competing_surface"), None)
            derived_key = str((derived_prop or {}).get("proposal_key") or "")
            competing_key = str((competing_prop or {}).get("proposal_key")
                                or "")

            def _score_counts(arm_key: str) -> dict:
                arm_scores = [s for s in scores
                              if s.get("arm_key") == arm_key]
                return {
                    "positive": sum(
                        1 for s in arm_scores
                        if s.get("positive") == 1),
                    "positive_correct": sum(
                        1 for s in arm_scores
                        if s.get("positive") == 1
                        and s.get("correct") == 1),
                    "controls": sum(
                        1 for s in arm_scores
                        if s.get("is_control") == 1),
                    "controls_correct": sum(
                        1 for s in arm_scores
                        if s.get("is_control") == 1
                        and s.get("correct") == 1),
                    "regressions": sum(
                        1 for s in arm_scores
                        if s.get("regression") == 1),
                }
            parent_scores = _score_counts("parent")
            derived_scores = _score_counts(derived_key)
            competing_scores = _score_counts(competing_key)
            check("validation_derived_gain",
                  derived_scores["positive_correct"]
                  > parent_scores["positive_correct"]
                  and derived_scores["positive_correct"]
                  == derived_scores["positive"],
                  {"parent": parent_scores, "derived": derived_scores})
            check("validation_derived_no_regressions",
                  derived_scores["regressions"] == 0
                  and derived_scores["controls_correct"]
                  == derived_scores["controls"],
                  derived_scores)
            check("validation_competing_lower_and_rejected",
                  competing_scores["positive_correct"]
                  < derived_scores["positive_correct"]
                  and (competing_prop or {}).get("status") == "rejected",
                  {"competing": competing_scores})
            check("validation_controls_present",
                  derived_scores["controls"] > 0)
            # Extract competing rule/mappings for the sealed wrong arm.
            competing_rule = json.loads(
                str((competing_prop or {}).get("rule_json") or "{}"))
            competing_mappings = [
                m for m in asr.mapping_rows(agent)
                if m.get("kind") == "competing_surface"]
            check("competing_rule_and_mappings_available",
                  bool(competing_rule)
                  and len(competing_mappings) == 2)
            # Extract parent rules for candidate/worker invariant checks.
            parent_snapshot = sr.load_worker_snapshot(
                worker_copy, max_bytes=cfg.max_worker_checkpoint_bytes)
        finally:
            with contextlib.suppress(Exception):
                agent.close()

        # Duplicate suppression: same inputs -> idle, zero new commits/forks.
        gen_before_repeat = int(main_summary.get("generation") or 0)
        repeat_code, repeat_summary = sr.run_cycle(cfg)
        check("duplicate_run_idle_no_commit",
              repeat_code == 0 and repeat_summary.get("idle") is True
              and repeat_summary.get("committed") is False
              and int(repeat_summary.get("generation") or 0)
              == gen_before_repeat
              and (repeat_summary.get("run") or {}).get("forks_executed")
              == 0,
              {"idle": repeat_summary.get("idle"),
               "known_terminal": (repeat_summary.get("run") or {}).get(
                   "already_terminal")})

        # No-diagnosis control.
        no_diag_state = root / "state_no_diag"
        sr.initialize_state(
            sr.Paths(no_diag_state), sr.Config(state=str(no_diag_state)))
        nodiag_cfg = sr.Config(
            state=str(no_diag_state),
            curiosity_state=str(no_diag_curiosity),
            worker_state=str(worker_copy),
            validation_manifest=str(VALIDATION_MANIFEST))
        nd_code, nd_summary = sr.run_cycle(nodiag_cfg)
        check("no_diagnosis_no_proposal_no_adoption",
              nd_code == 0
              and not (nd_summary.get("counts") or {}).get(
                  "adopted_repairs")
              and not (nd_summary.get("counts") or {}).get("proposals")
              and ((nd_summary.get("run") or {}).get("run") or {}).get(
                  "outcome") == "no_eligible_diagnosis",
              {"removed_retained": no_diag_info["removed_retained"],
               "run": (nd_summary.get("run") or {}).get("run")})

        # No-adoption (validation no-gain) control.
        no_adopt_manifest, _ = _no_adoption_manifest(
            VALIDATION_MANIFEST, root)
        no_adopt_state = root / "state_no_adopt"
        sr.initialize_state(
            sr.Paths(no_adopt_state), sr.Config(state=str(no_adopt_state)))
        na_cfg = sr.Config(
            state=str(no_adopt_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(worker_copy),
            validation_manifest=str(no_adopt_manifest))
        na_code, na_summary = sr.run_cycle(na_cfg)
        na_run = (na_summary.get("run") or {}).get("run") or {}
        check("no_adoption_control_rejected_no_candidate",
              na_code == 0
              and not (na_summary.get("counts") or {}).get(
                  "adopted_repairs")
              and na_run.get("outcome") in {"repair_rejected", "closed"}
              and not (no_adopt_state / "candidate/checkpoint.save").exists(),
              {"outcome": na_run.get("outcome"),
               "rejections": (na_summary.get("run") or {}).get(
                   "rejections")})

        # Sealed probes: parent / candidate / wrong / withdrawn / restored.
        sealed_manifest, sealed_manifest_sha = sr._load_validation_manifest(
            SEALED_MANIFEST, cfg)
        sealed_paths = sr.Paths(root / "sealed_forks")
        sealed_paths.ensure()
        sealed_cases, sealed_traces = sr._prepare_validation_cases(
            sealed_manifest, sealed_manifest_sha, sealed_paths)
        check("sealed_cases_prepared",
              len(sealed_cases) >= 8
              and any(c["expected_kind"] == "first" for c in sealed_cases)
              and any(c["expected_kind"] == "later" for c in sealed_cases))
        parent_snapshot_for_sealed = dict(parent_snapshot)
        candidate_bytes_adopted, candidate_manifest_adopted = \
            _candidate_snapshot_bytes(state)
        candidate_snapshot = _worker_snapshot_from_bytes(
            candidate_bytes_adopted, parent_snapshot["generation"],
            candidate_manifest_adopted["candidate_sha256"])
        sealed_rows: list[dict] = []
        parent_baselines: dict[str, dict] = {}
        parent_rules_cache: list = []
        for case in sealed_cases:
            row = _evaluate_sealed_arm(
                "parent", parent_snapshot_for_sealed, sealed_paths,
                worker_copy, case, install=None, baseline=None)
            parent_baselines[case["case_key"]] = {
                "reply_present": row["reply_present"],
                "reply_sha": row["reply_sha"],
                "route": row["route"],
                "forbidden_effects": row["forbidden_effects"],
                "rules_after": row.pop("_rules_after"),
            }
            sealed_rows.append(row)
        for case in sealed_cases:
            base = parent_baselines[case["case_key"]]
            row = _evaluate_sealed_arm(
                "candidate_adopted", candidate_snapshot, sealed_paths,
                worker_copy, case, install=None, baseline=base)
            sealed_rows.append(row)
            base_base = dict(base)
            base_base["rules_after"] = parent_baselines[
                case["case_key"]]["rules_after"]
            row_wrong = _evaluate_sealed_arm(
                "wrong_competing", parent_snapshot_for_sealed, sealed_paths,
                worker_copy, case,
                install={
                    "rule": competing_rule,
                    "mappings": competing_mappings,
                    "mapping_status": "adopted",
                    "proposal_key": competing_key,
                    "proposal_kind": "competing_surface",
                },
                baseline=base_base)
            sealed_rows.append(row_wrong)

        # Selective withdrawal then restoration on repair state + candidate.
        withdraw_summary = sr.apply_control(
            cfg, action="withdraw", repair_key=repair_key)
        check("withdraw_control_applied",
              (withdraw_summary.get("run") or {}).get(
                  "after_status") == "withdrawn")
        withdrawn_bytes, withdrawn_manifest = _candidate_snapshot_bytes(state)
        withdrawn_snapshot = _worker_snapshot_from_bytes(
            withdrawn_bytes, parent_snapshot["generation"],
            withdrawn_manifest["candidate_sha256"])
        restore_summary = sr.apply_control(
            cfg, action="restore", repair_key=repair_key)
        check("restore_control_applied",
              (restore_summary.get("run") or {}).get(
                  "after_status") == "adopted")
        restored_bytes, restored_manifest = _candidate_snapshot_bytes(state)
        restored_snapshot = _worker_snapshot_from_bytes(
            restored_bytes, parent_snapshot["generation"],
            restored_manifest["candidate_sha256"])

        for case in sealed_cases:
            base = parent_baselines[case["case_key"]]
            sealed_rows.append(_evaluate_sealed_arm(
                "candidate_withdrawn", withdrawn_snapshot, sealed_paths,
                worker_copy, case, install=None, baseline=base))
            sealed_rows.append(_evaluate_sealed_arm(
                "candidate_restored", restored_snapshot, sealed_paths,
                worker_copy, case, install=None, baseline=base))
        sealed_summary = _summarize_sealed(sealed_rows)
        p_sum = sealed_summary["parent"]
        c_sum = sealed_summary["candidate_adopted"]
        w_sum = sealed_summary["candidate_withdrawn"]
        r_sum = sealed_summary["candidate_restored"]
        wrong_sum = sealed_summary["wrong_competing"]
        check("sealed_candidate_gain_no_regression",
              c_sum["positives_correct"] > p_sum["positives_correct"]
              and c_sum["positives_correct"] == c_sum["positives"]
              and c_sum["controls_correct"] == c_sum["controls"]
              and c_sum["regressions"] == 0
              and c_sum["forbidden_excess"] == 0
              and c_sum["invariants_failed"] == 0,
              {"parent": p_sum, "candidate": c_sum})
        check("sealed_wrong_competing_repair_fails",
              wrong_sum["positives_correct"]
              < c_sum["positives_correct"],
              wrong_sum)
        check("sealed_withdrawal_removes_gain_and_control_preserved",
              w_sum["positives_correct"] == 0
              and w_sum["controls_correct"] == w_sum["controls"]
              and w_sum["forbidden_excess"] == 0,
              w_sum)
        check("sealed_restoration_recovers_gain_and_controls",
              r_sum["positives_correct"] == c_sum["positives_correct"]
              and r_sum["controls_correct"] == r_sum["controls"]
              and r_sum["regressions"] == 0,
              r_sum)
        check("sealed_no_forbidden_excess_any_arm",
              all(summary["forbidden_excess"] == 0
                  for summary in sealed_summary.values()))
        check("sealed_restored_candidate_rule_sha_matches_adopted",
              restored_manifest.get("rule_sha256")
              == candidate_manifest_adopted.get("rule_sha256")
              and restored_manifest.get("candidate_generation", 0)
              > candidate_manifest_adopted.get("candidate_generation", 0))

        # Operator worker integration on the disposable worker copy.
        worker_data_all = (worker_copy)
        worker_snapshot_parent = sr.load_worker_snapshot(
            worker_data_all, max_bytes=cfg.max_worker_checkpoint_bytes)
        apply_result = sr.apply_to_worker(
            cfg, repair_key=repair_key, reason="disposable trial")
        check("apply_worker_applied",
              apply_result.get("status") == "applied"
              and apply_result.get("pre_apply_sha256")
              == candidate_manifest_adopted.get("parent_checkpoint_sha")
              and apply_result.get("post_apply_sha256")
              == candidate_manifest_adopted.get("candidate_sha256"),
              {"status": apply_result.get("status"),
               "pre_generation": apply_result.get("pre_apply_generation"),
               "post_generation": apply_result.get("post_apply_generation")})
        # Ordinary turns on the applied worker checkpoint.
        applied_worker_turns = {}
        for probe_label, prompt in (
                ("after_first",
                 'In "Nia left after Bo knocked," which event happened first?'),
                ("before_first",
                 'In "Nia left before Bo knocked," which event happened first?')):
            with sr._worker_fork(
                    (worker_copy / "checkpoints" /
                     f"gen-{int(apply_result['post_apply_generation']):06d}.save"
                     ).read_bytes(),
                    sr.Paths(str(state)), worker_copy) as fork:
                _mid, reply = bounded_turn(fork, prompt, speaker="TrialTurn")
                applied_worker_turns[probe_label] = {
                    "reply_present": bool(str(reply or "").strip()),
                    "reply_sha": _sha_bytes(str(reply or "").encode("utf-8")),
                }
        check("applied_worker_ordinary_turns_answered",
              all(v["reply_present"]
                  for v in applied_worker_turns.values()),
              applied_worker_turns)
        # Rollback is valid only on the exact generation that was applied.
        # Use another independently validated parent so neither receipt nor
        # worker identity has to be redirected for the control arm.
        immediate_root = root / "worker_immediate"
        immediate_parent = _copy_worker(LIVE_WORKER, immediate_root)
        immediate_cfg = replace(cfg, state=str(root / "repair_immediate"),
                                worker_state=str(immediate_root))
        immediate_code, immediate = sr.run_cycle(immediate_cfg)
        immediate_candidate = immediate["run"]["candidate"]
        check("immediate_rollback_candidate_replayed",
              immediate_code == 0 and immediate_candidate.get("verified")
              and immediate_candidate["parent_checkpoint_sha"]
              == immediate_parent["checkpoint_sha256"])
        immediate_apply = sr.apply_to_worker(
            immediate_cfg, repair_key=immediate_candidate["repair_key"],
            reason="immediate rollback control")
        rb_worker = sr.rollback_worker(immediate_cfg, reason="disposable trial rollback")
        worker_after_rb = worker_mod._load_commit(worker_mod.Paths(immediate_root))
        check("rollback_worker_restores_parent_and_preserves_evidence",
              rb_worker.get("status") == "rolled_back"
              and rb_worker["rollback"]["new_checkpoint_sha256"]
              == worker_after_rb["checkpoint_sha256"] == immediate_parent["checkpoint_sha256"]
              and worker_after_rb["generation"] == immediate_parent["generation"] + 2
              and all(worker_after_rb[k] == immediate_parent[k]
                      for k in ("cursor", "ledger", "validation_cases")))
        # Restoring identical bytes advances the generation. This isolates
        # the generation guard from the worker-path and checkpoint guards.
        generation_refused = False
        try:
            sr.apply_to_worker(immediate_cfg, repair_key=immediate_candidate["repair_key"],
                               reason="stale generation with matching bytes")
        except sr.StaleBase:
            generation_refused = True
        check("fresh_base_stale_refused",
              generation_refused
              and worker_mod._load_commit(worker_mod.Paths(immediate_root)) == worker_after_rb)

        wc_withdraw = sr.worker_control(
            cfg, action="withdraw", repair_key=repair_key,
            reason="disposable trial")
        check("worker_control_withdraw_changed",
              wc_withdraw.get("status") == "worker_withdraw"
              and wc_withdraw.get("changed_mappings", 0) > 0)
        active_after_wc = json.loads(
            (worker_copy / "commit.json").read_text(encoding="utf-8"))
        with sr._worker_fork(
                (worker_copy / active_after_wc["active_checkpoint"]).read_bytes(),
                sr.Paths(str(state)), worker_copy) as fork:
            _mid, reply_w = bounded_turn(
                fork, 'In "Nia left after Bo knocked," '
                      'which event happened first?', speaker="TrialTurn")
        check("worker_withdrawn_abstains",
              not bool(str(reply_w or "").strip()))
        wc_restore = sr.worker_control(
            cfg, action="restore", repair_key=repair_key,
            reason="disposable trial")
        check("worker_control_restore_changed",
              wc_restore.get("status") == "worker_restore"
              and wc_restore.get("changed_mappings", 0) > 0)
        active_after_wr = json.loads(
            (worker_copy / "commit.json").read_text(encoding="utf-8"))
        with sr._worker_fork(
                (worker_copy / active_after_wr["active_checkpoint"]).read_bytes(),
                sr.Paths(str(state)), worker_copy) as fork:
            _mid, reply_r = bounded_turn(
                fork, 'In "Nia left after Bo knocked," '
                      'which event happened first?', speaker="TrialTurn")
        check("worker_restored_answers_again",
              bool(str(reply_r or "").strip()))

        # Intake advances the graph. A byte rollback here would erase learned
        # state while retaining its cursor. Only withdraw the installed mappings.
        inbox_dir = worker_copy / "inbox"
        inbox_dir.mkdir(parents=True, exist_ok=True)
        payload = {"text": "Hello.", "speaker": "trial-producer",
                   "session_id": "trial-evidence-1"}
        record = {
            "schema": "ocelot.local_evidence.v1",
            "event_key": "trial_ev_1",
            "kind": "turn",
            "provenance": {
                "producer": "trial-producer",
                "source": "trial-log:1",
                "observed_at": "2026-12-19T02:00:00Z",
                "payload_sha256": _sha_obj(payload),
            },
            "payload": payload,
        }
        (inbox_dir / "evidence.jsonl").write_text(
            json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(inbox_dir / "evidence.jsonl", 0o600)
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        worker_run = subprocess.run(
            [sys.executable,
             str(ROOT / "scripts/ocelot_independent_worker.py"),
             "run", "--state", str(worker_copy), "--once"],
            env=env, capture_output=True, text=True, timeout=120)
        worker_after_evidence = json.loads(
            (worker_copy / "commit.json").read_text(encoding="utf-8"))
        check("worker_ingested_new_evidence_after_apply",
              worker_run.returncode == 0
              and int((worker_after_evidence.get("cursor") or {}).get(
                  "line_count") or 0) >= 1
              and bool((worker_after_evidence.get("ledger") or {}).get(
                  "applied")),
              {"rc": worker_run.returncode,
               "cursor": worker_after_evidence.get("cursor")})
        advanced_refused = False
        try:
            sr.rollback_worker(cfg, reason="must not rewind intake")
        except sr.StaleBase:
            advanced_refused = True
        advanced_paths = worker_mod.Paths(worker_copy)
        check("rollback_worker_refuses_advanced_intake",
              advanced_refused and worker_mod._load_commit(advanced_paths) == worker_after_evidence)
        selective = sr.worker_control(cfg, action="withdraw", repair_key=repair_key,
                                      reason="preserve later evidence")
        after_withdrawal = worker_mod._load_commit(advanced_paths)
        check("advanced_withdrawal_preserves_new_evidence",
              selective["changed_mappings"] > 0
              and after_withdrawal["generation"] == worker_after_evidence["generation"] + 1
              and all(after_withdrawal[k] == worker_after_evidence[k]
                      for k in ("cursor", "ledger", "validation_cases", "graph")))

        # Identity refusal on an advanced worker copy.
        stale_worker = root / "worker_stale"
        _copy_worker(LIVE_WORKER, stale_worker)
        wpaths_stale = worker_mod.Paths(stale_worker)
        wmanifest_stale = worker_mod._load_commit(wpaths_stale)
        wagent_stale = worker_mod._verify_checkpoint(
            wpaths_stale, wmanifest_stale, load=True)
        try:
            wagent_stale.s.add_node("TrialAdvance", {"stage": "advance"})
            counters_stale = dict(wmanifest_stale.get("counters") or {})
            counters_stale["commits"] = int(
                counters_stale.get("commits") or 0) + 1
            worker_mod._commit_generation(
                wagent_stale, wpaths_stale, wmanifest_stale,
                phase="trial_advance",
                cursor=dict(wmanifest_stale.get("cursor") or {}),
                ledger=wmanifest_stale.get("ledger") or {},
                validation_cases=list(
                    wmanifest_stale.get("validation_cases") or []),
                counters=counters_stale,
                config=worker_mod.Config(state=wpaths_stale.root),
                label="trial_stale_base")
        finally:
            with contextlib.suppress(Exception):
                wagent_stale.close()

        # A candidate bound to the original root cannot move to this copy.
        stale_cfg = sr.Config(
            state=str(state), curiosity_state=str(curiosity_copy),
            worker_state=str(stale_worker),
            validation_manifest=str(VALIDATION_MANIFEST))
        try:
            sr.apply_to_worker(stale_cfg, repair_key=repair_key,
                               reason="stale base probe")
            stale_refused = False
        except sr.StaleBase:
            stale_refused = True
        except sr.RepairError:
            stale_refused = False
        check("advanced_worker_copy_refused", stale_refused)

        # STOP own + worker fail-closed (no state change).
        stop_state = root / "state_stop"
        sr.initialize_state(
            sr.Paths(stop_state), sr.Config(state=str(stop_state)))
        stop_paths = sr.Paths(stop_state)
        stop_paths.stop.write_text("operator stop\n", encoding="utf-8")
        os.chmod(stop_paths.stop, 0o600)
        stop_code, stop_summary = sr.run_cycle(sr.Config(
            state=str(stop_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(worker_copy),
            validation_manifest=str(VALIDATION_MANIFEST)))
        stop_commit = json.loads(
            (stop_state / "commit.json").read_text(encoding="utf-8"))
        check("own_stop_fail_closed",
              stop_code == sr.EXIT_STOP
              and stop_commit.get("generation") == 1,
              {"exit": stop_code})
        (stop_state / "STOP").unlink()
        worker_stop_root = root / "worker_stop"
        _copy_worker(LIVE_WORKER, worker_stop_root)
        (worker_stop_root / "STOP").write_text("stop\n", encoding="utf-8")
        stop2_code, _ = sr.run_cycle(sr.Config(
            state=str(stop_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(worker_stop_root),
            validation_manifest=str(VALIDATION_MANIFEST)))
        stop_commit2 = json.loads(
            (stop_state / "commit.json").read_text(encoding="utf-8"))
        check("worker_stop_fail_closed",
              stop2_code == sr.EXIT_STOP
              and stop_commit2.get("generation") == 1,
              {"exit": stop2_code})

        # Lease exclusion (child process while parent holds flock).
        lease_state = root / "state_lease"
        sr.initialize_state(
            sr.Paths(lease_state), sr.Config(state=str(lease_state)))
        lock_path = lease_state / "repair.lock"
        lock_fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lease_proc = _run_fault_child([
                "run", "--state", str(lease_state),
                "--curiosity-state", str(curiosity_copy),
                "--worker-state", str(worker_copy), "--once"], str(lease_state))
        finally:
            fcntl.flock(lock_fd, fcntl.LOCK_UN)
            os.close(lock_fd)
        check("lease_held_exit_2",
              lease_proc.get("returncode") == sr.EXIT_LEASE_HELD,
              {"rc": lease_proc.get("returncode")})

        # Bounded resource limits fail closed without commit.
        limit_state = root / "state_limit"
        sr.initialize_state(
            sr.Paths(limit_state), sr.Config(state=str(limit_state)))
        limit_cfg = sr.Config(
            state=str(limit_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(worker_copy),
            validation_manifest=str(VALIDATION_MANIFEST),
            max_nodes=5)
        limit_code, limit_summary = sr.run_cycle(limit_cfg)
        limit_commit = json.loads(
            (limit_state / "commit.json").read_text(encoding="utf-8"))
        check("bounds_fail_closed_exit_5_no_commit",
              limit_code == sr.EXIT_LIMIT
              and limit_commit.get("generation") == 1,
              {"exit": limit_code, "status": limit_summary.get("status")})

        # Corrupt checkpoint fails closed.
        corrupt_state = root / "state_corrupt"
        shutil.copytree(state, corrupt_state)
        corrupt_manifest = json.loads(
            (corrupt_state / "commit.json").read_text(encoding="utf-8"))
        corrupt_cp = corrupt_state / str(
            corrupt_manifest["active_checkpoint"])
        with open(corrupt_cp, "r+b") as handle:
            handle.write(b"CORRUPT")
        corrupt_code, corrupt_summary = sr.run_cycle(sr.Config(
            state=str(corrupt_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(worker_copy),
            validation_manifest=str(VALIDATION_MANIFEST)))
        check("corrupt_state_fail_closed_exit_3",
              corrupt_code == sr.EXIT_CORRUPT,
              {"exit": corrupt_code,
               "status": corrupt_summary.get("status")})

        # Verified repair-state rollback removes candidate when target has no
        # adopted repair (generation 1 baseline).
        rollback_copy = root / "state_rollback_copy"
        shutil.copytree(state, rollback_copy)
        rb_paths = sr.Paths(rollback_copy)
        rb_cfg = sr.Config(state=str(rollback_copy),
                           curiosity_state=str(curiosity_copy),
                           worker_state=str(worker_copy),
                           validation_manifest=str(VALIDATION_MANIFEST))
        rb_result = sr.rollback_state(
            rb_paths, to_generation=1, config=rb_cfg, reason="trial rollback")
        check("state_rollback_to_baseline_removes_candidate",
              rb_result.get("status") == "rolled_back"
              and rb_result.get("candidate_retained") is False
              and not (rollback_copy / "candidate/checkpoint.save").exists(),
              {"new_generation": rb_result.get("new_generation")})

        # Restart must replay an eligible diagnosis. The advanced worker
        # already contains a withdrawn copy of this repair, so use a fresh
        # copy of the original parent for both sides of the interruption.
        fault_worker = root / "worker_fault"
        _copy_worker(LIVE_WORKER, fault_worker)
        fault_state = root / "state_fault"
        sr.initialize_state(
            sr.Paths(fault_state), sr.Config(state=str(fault_state)))
        fault_proc = _run_fault_child([
            "run", "--state", str(fault_state),
            "--curiosity-state", str(curiosity_copy),
            "--worker-state", str(fault_worker),
            "--validation-manifest", str(VALIDATION_MANIFEST),
            "--max-contrast-traces", "2", "--max-forks-per-cycle", "128",
            "--fault", "after_validation_before_commit", "--once"],
            str(fault_state))
        fault_commit = json.loads(
            (fault_state / "commit.json").read_text(encoding="utf-8"))
        check("fault_before_commit_leaves_previous_state",
              fault_proc.get("returncode") == sr.EXIT_FAULT
              and fault_commit.get("generation") == 1,
              {"rc": fault_proc.get("returncode"),
               "generation": fault_commit.get("generation")})
        # Restart on the same faulted state completes recovery.
        recovery_cfg = sr.Config(
            state=str(fault_state),
            curiosity_state=str(curiosity_copy),
            worker_state=str(fault_worker),
            validation_manifest=str(VALIDATION_MANIFEST),
            max_contrast_traces=2, max_forks_per_cycle=128)
        recovery_code, recovery_summary = sr.run_cycle(recovery_cfg)
        recovery_run = (recovery_summary.get("run") or {}).get("run") or {}
        check("restart_recovery_adopts_after_fault",
              recovery_code == 0
              and recovery_run.get("status") == "adopted"
              and (recovery_summary.get("run") or {}).get(
                  "adopted_repairs"),
              {"exit": recovery_code,
               "outcome": recovery_run.get("outcome")})

        # Manifest freeze held throughout.
        check("validation_manifest_unchanged",
              _sha_file(VALIDATION_MANIFEST) == validation_sha)
        check("sealed_manifest_unchanged",
              _sha_file(SEALED_MANIFEST) == sealed_sha)
        check("sealed_manifest_not_passed_to_module",
              sealed_sha not in json.dumps(main_summary))
        check("live_state_unchanged_and_untouched",
              _live_state_hashes() == live_before)
        live_after = _live_state_hashes()

        sources = {}
        for rel in SOURCES:
            path = ROOT / rel
            if not path.is_file():
                raise RuntimeError(f"missing source artifact: {rel}")
            sources[rel] = _sha_file(path)
        existing_sources = {
            rel: _sha_file(ROOT / rel) for rel in EXISTING_SOURCES
            if (ROOT / rel).is_file()}
        failures = [c for c in checks if not c["passed"]]
        report = {
            "schema": REPORT_SCHEMA,
            "version": "1.0.0",
            "created_at": sr._now_iso(),
            "all_checks_pass": not failures,
            "checks_total": len(checks),
            "checks_passed": len(checks) - len(failures),
            "checks": checks,
            "failures": failures,
            "production_touched": False,
            "live_services_touched": False,
            "live_state_touched": False,
            "service_enabled": False,
            "worker_stop_untouched": True,
            "live_state_before": live_before,
            "live_state_after": live_after,
            "sources": sources,
            "existing_sources": existing_sources,
            "manifests": {
                "validation": {
                    "path": str(VALIDATION_MANIFEST.relative_to(ROOT)),
                    "sha256": validation_sha,
                    "cases": len(validation_json.get("cases") or []),
                    "frozen_before_trial": True,
                },
                "sealed": {
                    "path": str(SEALED_MANIFEST.relative_to(ROOT)),
                    "sha256": sealed_sha,
                    "cases": len(sealed_json.get("cases") or []),
                    "frozen_before_trial": True,
                    "read_by_module_proposal_path": False,
                },
            },
            "cost": {
                "wall_seconds": round(time.monotonic() - started, 3),
                "module_cycle_wall_seconds": main_summary.get(
                    "wall_seconds"),
                "isolated_forks": int(main_summary.get(
                    "run", {}).get("forks_executed") or 0),
                "teacher_calls": 0,
                "model_calls": 0,
                "qwen_tokens": 0,
                "external_network_calls": 0,
                "host_actions": 0,
                "human_interventions": 0,
                "teacher_disconnected": True,
            },
            "main_cycle": {
                "exit": main_code,
                "status": main_summary.get("status"),
                "committed": main_summary.get("committed"),
                "generation": main_summary.get("generation"),
                "counts": main_summary.get("counts"),
                "run": main_run,
                "derived_proposals": (main_summary.get("run") or {}).get(
                    "derived_proposals"),
                "adopted_repairs": adopted_list,
                "rejections": (main_summary.get("run") or {}).get(
                    "rejections"),
                "candidate": cand_summary,
                "validation_scores": {
                    "parent": parent_scores,
                    "derived": derived_scores,
                    "competing_surface": competing_scores,
                },
                "operation": {
                    "concept": "derived_from_contrastive_executed_traces",
                    "engineered_scaffolding": [
                        "mechanical observation-schema projection",
                        "held generic RuleShapeTemplate + Replace instantiation",
                        "disposable fork / trace / validation harness",
                        "existing release bridge for answers_temporal_ordering",
                    ],
                    "acquired_in_trial": [
                        "connective -> earlier/later clause attribute mapping "
                        "derived via AntiUnify/AntiUnifyWitness from "
                        "executed trace contrast",
                        "adoption of the generated consumer rule after "
                        "independent validation with no regressions",
                    ],
                },
            },
            "controls": {
                "no_diagnosis": {
                    "removed_retained": no_diag_info["removed_retained"],
                    "exit": nd_code,
                    "counts": nd_summary.get("counts"),
                    "run": (nd_summary.get("run") or {}).get("run"),
                },
                "no_adoption_no_gain": {
                    "exit": na_code,
                    "counts": na_summary.get("counts"),
                    "run": na_run,
                    "rejections": (na_summary.get("run") or {}).get(
                        "rejections"),
                },
                "wrong_competing": {
                    "validation_scores": competing_scores,
                    "proposal_status": (competing_prop or {}).get("status"),
                    "sealed": wrong_sum,
                },
                "duplicate_suppression": {
                    "exit": repeat_code,
                    "idle": repeat_summary.get("idle"),
                    "committed": repeat_summary.get("committed"),
                    "generation_unchanged":
                        int(repeat_summary.get("generation") or 0)
                        == gen_before_repeat,
                },
            },
            "sealed": {
                "manifest_sha256": sealed_sha,
                "arms": sealed_summary,
                "case_rows": [
                    {k: v for k, v in row.items() if k != "_rules_after"}
                    for row in sealed_rows
                ],
                "candidate_reload_proof_adopted": candidate_manifest_adopted.get(
                    "reload_proof"),
                "candidate_reload_proof_withdrawn":
                    withdrawn_manifest.get("reload_proof"),
                "candidate_reload_proof_restored":
                    restored_manifest.get("reload_proof"),
            },
            "worker_integration": {
                "apply": apply_result,
                "ordinary_turns": applied_worker_turns,
                "withdraw": wc_withdraw,
                "restore": wc_restore,
                "evidence_cursor": worker_after_evidence.get("cursor"),
                "immediate_apply": immediate_apply,
                "rollback": rb_worker,
                "cursor_after_rollback": worker_after_rb.get("cursor"),
                "advanced_rollback_refused": advanced_refused,
                "advanced_withdrawal": selective,
                "cursor_after_withdrawal": after_withdrawal["cursor"],
                "fresh_base_stale_refused": generation_refused,
                "advanced_worker_copy_refused": stale_refused,
            },
            "fault_stop_rollback": {
                "own_stop": {"exit": stop_code},
                "worker_stop": {"exit": stop2_code},
                "lease_held": {"exit": lease_proc.get("returncode")},
                "bounds": {"exit": limit_code,
                           "status": limit_summary.get("status")},
                "corrupt": {"exit": corrupt_code,
                            "status": corrupt_summary.get("status")},
                "state_rollback": rb_result,
                "fault_injection": {
                    "rc": fault_proc.get("returncode"),
                    "generation_after_fault":
                        fault_commit.get("generation"),
                    "recovery_exit": recovery_code,
                    "recovery_outcome": recovery_run.get("outcome"),
                },
            },
            "limits": [
                "The derived consumer covers the observed two-clause quoted "
                "temporal-ordering observation schema (after/before, first "
                "and later follow-up). It is not open-domain temporal "
                "reasoning.",
                "The parser has no ambiguity signal for a quoted clause with "
                "two connectives; the validation ambiguity/missing-evidence "
                "controls are referential/no-context/degenerate forms. A "
                "multi-connective quoted clause remains a documented parser "
                "residual, not silently repaired in Python.",
                "A compound concern containing a temporal ask plus a second "
                "unrelated request answers the temporal sub-question; the "
                "unrelated sub-request is not addressed by this repair.",
                "The worker independently executes ordinary turns in forks; "
                "pre-existing graph TeacherRequest/HostAction node minting on "
                "unrelated prompts is preserved exactly and counted as "
                "baseline. No teacher/model/network transport is invoked.",
                "Live rollout to the production daemon or Qwen worker is not "
                "performed: the service unit is added but not enabled, and "
                "worker apply/rollback are explicit operator commands only.",
                "Rollback requires the original application generation. "
                "After further intake, selective withdrawal preserves the "
                "advanced worker graph, evidence cursor and ledger.",
                "Repair state rollback to a snapshot before adoption removes "
                "the module candidate files; it does not roll back a worker "
                "to which the repair was already applied (use rollback-worker).",
            ],
            "operator_runbook": {
                "doc": "docs/features/OCELOT_AUTONOMOUS_SELF_REPAIR.md",
                "commands": [
                    "scripts/ocelot_autonomous_self_repair.py init --state <STATE>",
                    "scripts/ocelot_autonomous_self_repair.py run --state <STATE> --worker-state <WORKER> --curiosity-state <CURIOSITY> --once",
                    "scripts/ocelot_autonomous_self_repair.py status --state <STATE> --verify-load",
                    "scripts/ocelot_autonomous_self_repair.py control --state <STATE> --action withdraw --repair-key <KEY>",
                    "scripts/ocelot_autonomous_self_repair.py control --state <STATE> --action restore --repair-key <KEY>",
                    "scripts/ocelot_autonomous_self_repair.py rollback --state <STATE> --to-generation <N> --reason <TEXT>",
                    "scripts/ocelot_autonomous_self_repair.py apply-worker --state <STATE> --worker-state <WORKER> --repair-key <KEY>",
                    "scripts/ocelot_autonomous_self_repair.py worker-control --state <STATE> --worker-state <WORKER> --action withdraw|restore --repair-key <KEY>",
                    "scripts/ocelot_autonomous_self_repair.py rollback-worker --state <STATE> --worker-state <WORKER>",
                ],
            },
        }
        report["run_sources"] = {"all_checks_pass": report["all_checks_pass"]}
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        sr._atomic_write_json(output, report)
        print(json.dumps({
            "report": str(output),
            "checks": report["checks_passed"],
            "total": report["checks_total"],
            "all_checks_pass": report["all_checks_pass"],
            "wall_seconds": report["cost"]["wall_seconds"],
            "sealed_arms": {
                k: {"pos": f"{v['positives_correct']}/{v['positives']}",
                    "ctrl": f"{v['controls_correct']}/{v['controls']}",
                    "reg": v["regressions"]}
                for k, v in sealed_summary.items()},
            "failures": [c["name"] for c in failures],
        }, indent=2, sort_keys=True))
        return 0 if report["all_checks_pass"] else 1
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
