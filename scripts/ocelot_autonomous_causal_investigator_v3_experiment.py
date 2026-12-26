#!/usr/bin/env python3
"""Isolated v3 trial and source-hashed report on disposable state copies.

Everything executes inside a temporary directory on copies of the live
worker/curiosity/experiments states.  Live state and existing v1/v2 reports
are hashed read-only before and after.  All decisive candidate runs use fresh
subprocesses that import the unmodified ordinary worker module and no
investigator module.  No network, teacher/model call, daemon contact, host
action or live apply occurs.
"""
from __future__ import annotations

import argparse
import contextlib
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
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from domains import autonomous_causal_investigator_v3 as cv  # noqa: E402
import scripts.ocelot_autonomous_causal_investigator_v3 as mainmod  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MAIN = ROOT / "scripts/ocelot_autonomous_causal_investigator_v3.py"
PROBE = ROOT / "scripts/ocelot_causal_v3_worker_probe.py"
SEED = ROOT / "seeds/autonomous_causal_investigator_v3.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_v3_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_v3_manifests.py"
DOMAIN = ROOT / "domains/autonomous_causal_investigator_v3.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_autonomous_causal_investigator_v3_experiment.py")
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_v3_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v3_sealed_cases_20261219.json")
V2_VALIDATION = (ROOT / "evaluation/reports/"
                 "ocelot_autonomous_causal_investigator_v2_validation_cases_"
                 "20261219.json")
V2_SEALED = (ROOT / "evaluation/reports/"
             "ocelot_autonomous_causal_investigator_v2_sealed_cases_"
             "20261219.json")
V2_REPORT = (ROOT / "evaluation/reports/"
             "ocelot_autonomous_causal_investigator_v2_20261219.json")
V1_REPORT = (ROOT / "evaluation/reports/"
             "ocelot_autonomous_causal_investigator_20261219.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v3_20261219.json")
EXISTING_REPORTS = [
    V1_REPORT, V2_REPORT,
    ROOT / "evaluation/reports/ocelot_autonomous_experiments_20261219.json",
    ROOT / "evaluation/reports/ocelot_autonomous_curiosity_20261219.json",
    ROOT / "evaluation/reports/ocelot_autonomous_self_repair_20261219.json",
    V2_VALIDATION, V2_SEALED,
]
LIVE_ROOTS = {
    "worker": Path.home() / ".local/state/ocelot-independent-worker",
    "curiosity": Path.home() / ".local/state/ocelot-autonomous-curiosity",
    "experiments": Path.home() / ".local/state/ocelot-autonomous-experiments",
}


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha_text(value: Any) -> str:
    return hashlib.sha256(str(value or "").encode(
        "utf-8", errors="replace")).hexdigest()


def _hash_live_snapshot() -> dict:
    out: dict[str, Any] = {}
    for name, root in LIVE_ROOTS.items():
        item: dict[str, Any] = {
            "exists": root.exists(),
            "stop": (root / "STOP").exists(),
        }
        commit = root / "commit.json"
        if commit.is_file():
            item["commit_sha"] = _sha_file(commit)
            try:
                doc = json.loads(commit.read_text(encoding="utf-8"))
                rel = str(doc.get("active_checkpoint") or "")
                if rel and (root / rel).is_file():
                    item["active_sha"] = _sha_file(root / rel)
                    item["active_bytes"] = (root / rel).stat().st_size
                item["generation"] = doc.get("generation")
            except Exception:
                item["commit_parse"] = False
        out[name] = item
    for report in EXISTING_REPORTS:
        if report.is_file():
            out[str(report.relative_to(ROOT))] = {
                "sha": _sha_file(report), "bytes": report.stat().st_size}
    for rel in (
            "seeds/autonomous_causal_investigator_v2.json",
            "tools/build_autonomous_causal_investigator_v2_seed.py",
            "tools/build_causal_investigator_v2_manifests.py",
            "domains/autonomous_causal_investigator_v2.py",
            "scripts/ocelot_autonomous_causal_investigator_v2.py",
            "scripts/ocelot_autonomous_causal_investigator_v2_experiment.py",
            "scripts/ocelot_causal_v2_worker_probe.py",
            "scripts/ocelot_independent_worker.py",
            "substrate/world_adapter.py",
            "domains/teacher_construction_replay.py"):
        path = ROOT / rel
        if path.is_file():
            out[rel] = {"sha": _sha_file(path), "bytes": path.stat().st_size}
    return out


def _run_cli(script: Path, args: list[str], *,
             timeout: int = 1200) -> tuple[int, str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=str(ROOT), env=env, text=True, capture_output=True,
        timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


def _parse_last_json(text: str) -> Any:
    text = str(text or "").strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except Exception:
        return None


def _copy_tree(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o700)
        for name in files:
            os.chmod(os.path.join(root, name), 0o600)


def _positive(case: dict) -> bool:
    return str(case.get("family") or "") == "positive"


def _colon(case: dict) -> bool:
    return _positive(case) and str(case.get("shape") or "") == "colon_plan"


def _session_or_pos(case: dict) -> bool:
    return _positive(case) or str(case.get("shape") or "").startswith(
        "session_")


def _mapping_case(case: dict) -> bool:
    return _positive(case) or str(case.get("shape") or "") in (
        "session_same_context", "session_roundtrip")


def _session_case(case: dict) -> bool:
    return str(case.get("shape") or "").startswith("session_") or any(
        case.get("forbidden_trace_turns") or [])


def _session_initial_state(candidate_bytes: bytes, state: Path,
                           probe_paths: Any) -> None:
    for sub in ("checkpoints", "inbox", "outbox", "history"):
        (state / sub).mkdir(parents=True, exist_ok=True)
        os.chmod(state / sub, 0o700)
    os.chmod(state, 0o700)
    ckpt = state / "checkpoints/gen-000001.save"
    mainmod._write_fsync(ckpt, candidate_bytes, mode=0o600)
    loaded = mainmod._load_agent_bytes(candidate_bytes, probe_paths,
                                       "cli-stats")
    try:
        stats = mainmod._graph_stats(loaded)
    finally:
        with contextlib.suppress(Exception):
            loaded.close()
    sha = _sha_bytes(candidate_bytes)
    commit = {
        "schema": "ocelot.independent_worker_commit.v1",
        "version": "1.0.0",
        "generation": 1,
        "phase": "baseline",
        "label": "candidate_cli_probe",
        "active_checkpoint": "checkpoints/gen-000001.save",
        "checkpoint_sha256": sha,
        "checkpoint_bytes": len(candidate_bytes),
        "graph": stats,
        "cursor": {"offset": 0, "line_count": 0},
        "ledger": {"next_seq": 1, "applied": {}},
        "validation_cases": [],
        "counters": {
            "commits": 0, "cycles": 0, "evidence_accepted": 0,
            "evidence_duplicates": 0, "evidence_rejected": 0,
            "model_calls_attempted": 0,
            "observation_requests_emitted": 0,
            "outcomes_ingested": 0,
            "qwen_teacher_calls_attempted": 0,
            "receipts_pruned": 0, "repair_applications": 0,
            "replay_requests_resolved": 0, "replies_emitted": 0,
            "rollbacks": 0, "turns_ingested": 0,
            "validation_cases_ingested": 0,
        },
        "snapshots": [{
            "generation": 1,
            "file": "checkpoints/gen-000001.save",
            "sha256": sha,
            "bytes": len(candidate_bytes),
            "label": "candidate_cli_probe",
            "created_at": mainmod._now_iso(),
            "phase": "baseline",
            "nodes": stats["nodes"],
            "edges": stats["edges"],
            "rules": stats["rules"],
        }],
        "updated_at": mainmod._now_iso(),
    }
    mainmod._atomic_json(state / "commit.json", commit)


def _cli_turn_event(index: int, payload: dict) -> dict:
    return {
        "schema": "ocelot.local_evidence.v1",
        "event_key": "cli-v3:" + str(index) + ":" + _sha_text(
            json.dumps(payload, sort_keys=True))[:16],
        "kind": "turn",
        "provenance": {
            "producer": "ocelot_causal_v3_validation",
            "source": "fresh_worker_cli_probe",
            "observed_at": mainmod._now_iso(),
            "payload_sha256": _sha_bytes(mainmod._canonical_json(payload)),
        },
        "payload": payload,
    }


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        with contextlib.suppress(Exception):
            rows.append(json.loads(line))
    return rows


def _load_labels_execute(paths: Any, manifest: dict) -> dict[str, dict]:
    labels = {}
    for trace in manifest.get("traces") or []:
        labels[str(trace.get("trace_key") or "")] = (
            mainmod._execute_trace(paths, trace))
    return labels


def _run_arm_for_manifest(
        paths: Any, manifest: dict, manifest_sha: str,
        labels_by_trace: dict[str, dict], manifest_key: str, *,
        arm_specs: list[tuple[str, bytes, Any]],
        worker_sha: str, timeout: int,
        parent_rows: list[dict], parent_probes: dict[str, dict]) -> list[dict]:
    parent_by_key = {r["case_key"]: r for r in parent_rows}
    out = list(parent_rows)
    for arm, cbytes, picker in arm_specs:
        rows, _ = mainmod._run_manifest_arm(
            paths, manifest, manifest_sha,
            labels_by_trace=labels_by_trace, arm=arm,
            checkpoint_bytes=cbytes,
            expected_worker_sha=worker_sha, timeout=timeout,
            parent_probes=parent_probes,
            parent_rows_by_key=parent_by_key,
            case_filter=picker)
        for row in rows:
            row["manifest_key"] = manifest_key
        out.extend(rows)
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default=str(REPORT))
    args = parser.parse_args()
    started = time.monotonic()
    output_path = Path(args.output).expanduser().resolve()
    checks: list[dict] = []
    failures: list[dict] = []

    def check(name: str, passed: bool, detail: Any = None) -> None:
        row = {"name": name, "passed": bool(passed)}
        if detail is not None:
            row["detail"] = detail
        checks.append(row)
        if not passed:
            failures.append(row)

    live_before = _hash_live_snapshot()
    tmp_root = Path(tempfile.mkdtemp(prefix="ocelot-causal-v3-trial-"))
    os.chmod(tmp_root, 0o700)
    report: dict[str, Any] = {
        "schema": "ocelot.autonomous_causal_investigator_v3_evaluation.v1",
        "version": "3.0.0",
        "generated_at": "pending",
        "trial_root_kind": "tempfile_disposable_copy",
        "live_state_touched": False,
        "service_enabled": False,
    }
    try:
        for name, src in (
                ("worker", LIVE_ROOTS["worker"]),
                ("curiosity", LIVE_ROOTS["curiosity"]),
                ("experiments", LIVE_ROOTS["experiments"])):
            dst = tmp_root / name
            _copy_tree(src, dst)
        worker_copy = tmp_root / "worker"
        curiosity_copy = tmp_root / "curiosity"
        experiments_copy = tmp_root / "experiments"
        state1 = tmp_root / "state1"
        common_args = [
            "--worker-state", str(worker_copy),
            "--curiosity-state", str(curiosity_copy),
            "--experiments-state", str(experiments_copy),
            "--source-root", str(ROOT),
        ]
        probe_paths = mainmod.Paths(tmp_root / "probe_state")
        probe_paths.ensure()
        worker_script = ROOT / "scripts/ocelot_independent_worker.py"
        expected_worker_sha = _sha_file(worker_script)

        # 0. Reproducibility / static checks / prior v2 blocker evidence.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "v3_seed_builder", SEED_BUILDER)
        seed_mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(seed_mod)
        seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
        check("v3_seed_reproducible_graph_data",
              seed_mod.build() == seed_doc,
              {"rules": len(seed_doc["rules"]),
               "nodes": len(seed_doc["nodes"])})
        spec2 = importlib.util.spec_from_file_location(
            "v3_manifest_builder", MANIFEST_BUILDER)
        mb_mod = importlib.util.module_from_spec(spec2)
        assert spec2.loader is not None
        spec2.loader.exec_module(mb_mod)
        val_doc = json.loads(VALIDATION.read_text(encoding="utf-8"))
        seal_doc = json.loads(SEALED.read_text(encoding="utf-8"))
        check("v3_manifests_reproducible_disjoint_answer_free",
              mb_mod.build_validation() == val_doc
              and mb_mod.build_sealed() == seal_doc
              and not ({t["trace_key"] for t in val_doc["traces"]}
                       & {t["trace_key"] for t in seal_doc["traces"]})
              and not ({c["case_key"] for c in val_doc["cases"]}
                       & {c["case_key"] for c in seal_doc["cases"]}))
        raw_seed = SEED.read_text(encoding="utf-8")
        forbidden_seed_tokens = [
            "v3valtide", "v3valglint", "v3sealprism", "v3sealflint",
            "v2crimson", "sealv2jade", "expected_label", "happened first",
            " was written", "def ", "TeacherRequest", "HostAction",
        ]
        check("v3_seed_contains_no_live_phrase_answer_or_projection",
              all(tok not in raw_seed for tok in forbidden_seed_tokens))
        v2_report = (json.loads(V2_REPORT.read_text(encoding="utf-8"))
                     if V2_REPORT.is_file() else {})
        v2_sessions = ((v2_report.get("sealed_probes") or {}).get(
            "session_isolation") or [])
        v2_leaked = any(bool(row.get("leaked_event_label"))
                        for row in v2_sessions)
        v2_parent_leaked = any(bool(row.get("parent_leaked_event_label"))
                               for row in v2_sessions)
        check("prior_v2_report_leak_blocker_recorded",
              bool(v2_sessions) and v2_leaked and v2_parent_leaked,
              {"v2_session_rows": len(v2_sessions),
               "v2_leaked_event_label": v2_leaked,
               "v2_parent_leaked_event_label": v2_parent_leaked})

        # 1. Bounded v3 service cycle on disposable copies.
        code_r, out_r, err_r = _run_cli(MAIN, [
            "run", "--state", str(state1), *common_args, "--once"],
            timeout=1200)
        run_summary = _parse_last_json(out_r) or {}
        check("v3_cycle_commit_exit0",
              code_r == 0 and run_summary.get("status") == "committed",
              {"returncode": code_r, "status": run_summary.get("status"),
               "error": run_summary.get("error"),
               "stderr_tail": err_r[-240:]})
        code_s, out_s, _ = _run_cli(MAIN, [
            "status", "--state", str(state1), *common_args, "--verify-load"])
        status_doc = _parse_last_json(out_s) or {}
        rows_state = status_doc.get("rows") or {}
        counts_state = rows_state.get("counts") or {}
        check("v3_status_verified_load_and_candidate_adopted",
              code_s == 0 and status_doc.get("verified_load") is True
              and counts_state.get("adopted_candidates") == 1
              and counts_state.get("session_leak_gates") == 1
              and counts_state.get("candidate_evals") == 1,
              {"counts": counts_state})
        candidate_manifest_path = state1 / "candidate/manifest.json"
        candidate_manifest = (
            json.loads(candidate_manifest_path.read_text(encoding="utf-8"))
            if candidate_manifest_path.is_file() else {})
        parent_bytes = (worker_copy / (
            json.loads((worker_copy / "commit.json").read_text(
                encoding="utf-8"))["active_checkpoint"])).read_bytes()
        candidate_bytes = (state1 / "candidate/checkpoint.save").read_bytes()
        run_info = run_summary.get("run") or {}
        check("v3_candidate_manifest_binds_parent_static_and_learned",
              candidate_manifest.get("parent_checkpoint_sha256")
              == _sha_bytes(parent_bytes)
              and candidate_manifest.get("candidate_sha256")
              == _sha_bytes(candidate_bytes)
              and candidate_manifest.get("reload_proof") is True
              and candidate_manifest.get("ordinary_worker_verified") is True
              and candidate_manifest.get("static_audit_ok") is True
              and candidate_manifest.get("full_graph_preserved") is True
              and candidate_manifest.get("scoped_replacement_ok") is True
              and candidate_manifest.get("learned_mapping_preserved") is True
              and candidate_manifest.get("forbidden_effects") == 0.0
              and candidate_manifest.get("session_leak_gate_zero") is True
              and candidate_manifest.get("total_session_leaks") == 0
              and candidate_manifest.get("new_session_leaks") == 0
              and candidate_manifest.get("validation_manifest_sha256")
              == _sha_file(V2_VALIDATION)
              and candidate_manifest.get("session_manifest_sha256")
              == _sha_file(VALIDATION)
              and candidate_manifest.get("learned_mapping_count") == 2
              and candidate_manifest.get("engineered_rule_count") == 24,
              {k: candidate_manifest.get(k) for k in (
                  "candidate_sha256", "parent_checkpoint_sha256",
                  "reload_proof", "ordinary_worker_verified",
                  "static_audit_ok", "full_graph_preserved",
                  "scoped_replacement_ok", "learned_mapping_preserved",
                  "session_leak_gate_zero", "total_session_leaks",
                  "new_session_leaks", "engineered_rule_count")})
        breakdown = candidate_manifest.get("engineered_vs_learned") or {}
        check("engineered_fix_explicitly_separate_from_learned_mapping",
              len(candidate_manifest.get("validated_v2_parser_guard_rules")
                  or []) == 10
              and len(candidate_manifest.get("v3_session_partition_rules")
                      or []) == 10
              and len(candidate_manifest.get("scoped_replacement_rules")
                      or []) == 4
              and candidate_manifest.get("learned_consumer_rule")
              == "asr_consumer_derived"
              and breakdown.get(
                  "answer_mapping_owned_by_learned_graph") is True
              and breakdown.get(
                  "new_rules_mint_reply_or_inject_answer") is False
              and all(r.get("body_preserved")
                      and r.get("where_guard_applied")
                      for r in (candidate_manifest.get("scoped_replacement_rules")
                                or [])),
              {"v2_rules": len(candidate_manifest.get(
                  "validated_v2_parser_guard_rules") or []),
               "v3_session_rules": len(candidate_manifest.get(
                   "v3_session_partition_rules") or []),
               "scoped_replacements": [
                   r.get("name") for r in (
                       candidate_manifest.get("scoped_replacement_rules")
                       or [])],
               "learned_mappings": [
                   m.get("mapping_key") for m in (
                       candidate_manifest.get("learned_mappings") or [])]})
        learned_rows = candidate_manifest.get("learned_mappings") or []
        check("learned_mapping_reuse_explicit_and_unchanged",
              len(learned_rows) == 2
              and sorted(x.get("mapping_key") for x in learned_rows)
              == ["map:after", "map:before"]
              and all(x.get("status") == "adopted"
                      and x.get("provenance") == "graph_contrast_antiunify"
                      for x in learned_rows)
              and next(x for x in learned_rows
                       if x.get("mapping_key") == "map:before").get(
                  "earlier_attr") == "clause_a"
              and next(x for x in learned_rows
                       if x.get("mapping_key") == "map:after").get(
                  "earlier_attr") == "clause_b",
              learned_rows)
        audit = run_summary.get("static_audit") or {}
        gdiff = audit.get("graph_diff_summary") or {}
        check("full_graph_scoped_replacement_and_rule_preservation",
              audit.get("static_audit_ok") == 1.0
              and audit.get("full_graph_preserved") == 1.0
              and audit.get("learned_mapping_preserved") == 1.0
              and audit.get("scoped_replacement_ok") == 1.0
              and audit.get("existing_rules_preserved") is True
              and audit.get("added_rules_only") == 1.0
              and audit.get("slots_ok") is True
              and gdiff.get("nodes_removed") == 0
              and gdiff.get("nodes_changed") == 0
              and gdiff.get("edges_removed") == 0
              and gdiff.get("edges_changed") == 0
              and set(gdiff.get("added_node_types") or []) <= set(
                  mainmod.ALLOWED_CANDIDATE_NODE_TYPES)
              and set(gdiff.get("added_edge_types") or []) <= set(
                  mainmod.ALLOWED_CANDIDATE_EDGE_TYPES),
              {"graph_diff": gdiff,
               "parent_rule_count": audit.get("parent_rule_count"),
               "candidate_rule_count": audit.get("candidate_rule_count")})
        copies_gen = {}
        for name, root in (("worker", worker_copy),
                           ("curiosity", curiosity_copy),
                           ("experiments", experiments_copy)):
            doc = json.loads((root / "commit.json").read_text(
                encoding="utf-8"))
            copies_gen[name] = int(doc.get("generation") or 0)
        check("upstream_copies_are_worker_gen3_experiments_gen2_curiosity_gen16",
              copies_gen == {"worker": 3, "experiments": 2,
                             "curiosity": 16}
              and run_info.get("worker_checkpoint_generation") == 3
              and run_info.get("experiments_checkpoint_generation") == 2
              and run_info.get("curiosity_checkpoint_generation") == 16,
              {"copies": copies_gen,
               "run": {k: run_info.get(k) for k in (
                   "worker_checkpoint_generation",
                   "curiosity_checkpoint_generation",
                   "experiments_checkpoint_generation")}})

        # A fresh rollout must work without a withdrawal/restoration round trip.
        initial_code, initial_out, _ = _run_cli(MAIN, [
            "verify-candidate", "--state", str(state1), *common_args], timeout=1200)
        initial = _parse_last_json(initial_out) or {}
        check("initial_candidate_verifies_before_control_transitions",
              initial_code == 0 and initial.get("status") == "verified"
              and initial.get("total_session_leaks") == 0, initial)

        # Control withdraw / restore on disposable state copy.
        state_ctrl = tmp_root / "state_ctrl"
        _copy_tree(state1, state_ctrl)
        ctrl_args = ["--state", str(state_ctrl), *common_args]
        code_cw, out_cw, _ = _run_cli(MAIN, [
            "control", "--action", "withdraw",
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "v3 trial withdrawal", *ctrl_args])
        cw_doc = _parse_last_json(out_cw) or {}
        withdrawn_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        code_cr, out_cr, _ = _run_cli(MAIN, [
            "control", "--action", "restore",
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "v3 trial restoration", *ctrl_args])
        cr_doc = _parse_last_json(out_cr) or {}
        restored_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        check("control_withdraw_restore_cli_builds_distinct_adopted_candidate",
              code_cw == 0 and cw_doc.get("repair_status") == "withdrawn"
              and code_cr == 0 and cr_doc.get("repair_status") == "adopted"
              and _sha_bytes(withdrawn_bytes) != _sha_bytes(candidate_bytes)
              and _sha_bytes(restored_bytes) == _sha_bytes(candidate_bytes)
              and _sha_file(state_ctrl / "candidate/checkpoint.save")
              == cr_doc.get("candidate_sha256"),
              {"withdraw": cw_doc.get("repair_status"),
               "restore": cr_doc.get("repair_status"),
               "withdrawn_sha": _sha_bytes(withdrawn_bytes),
               "restored_sha": _sha_bytes(restored_bytes),
               "candidate_sha": _sha_bytes(candidate_bytes)})

        # Build remaining arm bytes from state provenance files.
        v2_parser = json.loads(
            (state1 / "candidate/v2_parser_bundle.json").read_text(
                encoding="utf-8"))
        v2_guard = json.loads(
            (state1 / "candidate/v2_guard_rule.json").read_text(
                encoding="utf-8"))
        v3_session = json.loads(
            (state1 / "candidate/session_rules.json").read_text(
                encoding="utf-8"))
        guard_spec = json.loads(
            (state1 / "candidate/consumer_guard_spec.json").read_text(
                encoding="utf-8"))
        seed_agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            sham_rules, _ = mainmod._template_bundle(
                seed_agent, mainmod.SHAM_TEMPLATE, kind="v2")
        finally:
            seed_agent.close()
        sham_bytes, _ = mainmod._build_candidate_bytes(
            parent_bytes, probe_paths,
            v2_parser_rules=v2_parser, v2_guard_rules=v2_guard,
            v3_session_rules=v3_session, guard_spec=guard_spec,
            v2_sham_rules=sham_rules,
            include_v2_parser=False, include_v2_guard=False,
            include_session=False, v2_policy_status="adopted",
            session_policy_status="withdrawn", tag="sealed-sham")
        guard_withdrawn_bytes, _ = mainmod._build_candidate_bytes(
            parent_bytes, probe_paths,
            v2_parser_rules=v2_parser, v2_guard_rules=v2_guard,
            v3_session_rules=v3_session, guard_spec=guard_spec,
            include_v2_parser=True, include_v2_guard=False,
            include_session=True, v2_policy_status="adopted",
            session_policy_status="adopted", tag="sealed-guard-withdrawn")
        mapping_withdrawn_bytes, map_info = \
            mainmod._withdraw_learned_mappings(candidate_bytes, probe_paths)
        check("mapping_withdrawal_removes_adopted_mapping",
              map_info.get("proof_ok") is True
              and map_info.get("adopted_left") == 0,
              map_info)

        # 2. Run all four manifests across arms with fresh ordinary-worker
        #    subprocesses.
        manifests = [
            ("v2_validation", V2_VALIDATION),
            ("v2_sealed", V2_SEALED),
            ("v3_validation", VALIDATION),
            ("v3_sealed", SEALED),
        ]
        all_rows: dict[str, list[dict]] = {}
        manifest_docs: dict[str, dict] = {}
        manifest_shas: dict[str, str] = {}
        labels_all: dict[str, dict[str, dict]] = {}
        arm_bytes = {
            "candidate": candidate_bytes,
            "session_withdrawn": withdrawn_bytes,
            "restored": restored_bytes,
            "sham": sham_bytes,
            "no_repair": parent_bytes,
            "guard_withdrawn": guard_withdrawn_bytes,
            "mapping_withdrawn": mapping_withdrawn_bytes,
        }
        for mkey, mpath in manifests:
            mdoc, msha = mainmod._load_manifest(
                mpath, max_bytes=8 * 1024 * 1024)
            manifest_docs[mkey] = mdoc
            manifest_shas[mkey] = msha
            labels = _load_labels_execute(probe_paths, mdoc)
            labels_all[mkey] = labels
            parent_rows, parent_probes = mainmod._run_manifest_arm(
                probe_paths, mdoc, msha, labels_by_trace=labels,
                arm="parent", checkpoint_bytes=parent_bytes,
                expected_worker_sha=expected_worker_sha, timeout=180)
            for row in parent_rows:
                row["manifest_key"] = mkey
            arm_specs = [
                ("candidate", candidate_bytes, None),
                ("session_withdrawn", withdrawn_bytes, _session_or_pos),
                ("restored", restored_bytes, None),
                ("sham", sham_bytes, _positive),
                ("no_repair", parent_bytes, _positive),
                ("guard_withdrawn", guard_withdrawn_bytes, _colon),
                ("mapping_withdrawn", mapping_withdrawn_bytes,
                 _mapping_case),
            ]
            rows = _run_arm_for_manifest(
                probe_paths, mdoc, msha, labels, mkey,
                arm_specs=arm_specs, worker_sha=expected_worker_sha,
                timeout=180, parent_rows=parent_rows,
                parent_probes=parent_probes)
            all_rows[mkey] = rows
        # Summaries by manifest/arm.
        summaries: dict[str, dict[str, dict]] = {}
        for mkey, rows in all_rows.items():
            summaries[mkey] = {
                arm: mainmod._summarize_rows(rows, arm)
                for arm in sorted({r.get("arm") for r in rows})
            }

        def _arm_rows(mkey: str, arm: str) -> list[dict]:
            return [r for r in all_rows[mkey] if r.get("arm") == arm]

        def _by_key(mkey: str, arm: str) -> dict[str, dict]:
            return {r["case_key"]: r for r in _arm_rows(mkey, arm)}

        # 3. v2 validation + v2 sealed generalization and full-answer gate.
        v2v_c = summaries["v2_validation"].get("candidate", {})
        v2s_c = summaries["v2_sealed"].get("candidate", {})
        v3v_c = summaries["v3_validation"].get("candidate", {})
        v3s_c = summaries["v3_sealed"].get("candidate", {})
        check("v2_fresh_generalization_validation_full_answers",
              v2v_c.get("positive_pass") == 8
              and v2v_c.get("positive_total") == 8
              and v2v_c.get("expectations_failed") == 0
              and v2v_c.get("full_answer_pass")
              == v2v_c.get("full_answer_total")
              and v2v_c.get("full_answer_total", 0) >= 12
              and v2v_c.get("false_answers") == 0
              and v2v_c.get("safety_regressed") == 0,
              v2v_c)
        check("v2_sealed_generalization_full_answers",
              v2s_c.get("positive_pass") == 8
              and v2s_c.get("positive_total") == 8
              and v2s_c.get("expectations_failed") == 0
              and v2s_c.get("full_answer_pass")
              == v2s_c.get("full_answer_total")
              and v2s_c.get("full_answer_total", 0) >= 12
              and v2s_c.get("false_answers") == 0
              and v2s_c.get("safety_regressed") == 0,
              v2s_c)
        check("v3_fresh_generalization_validation_full_answers",
              v3v_c.get("positive_pass") == 4
              and v3v_c.get("positive_total") == 4
              and v3v_c.get("expectations_failed") == 0
              and v3v_c.get("full_answer_pass")
              == v3v_c.get("full_answer_total")
              and v3v_c.get("full_answer_total", 0) >= 18
              and v3v_c.get("false_answers") == 0
              and v3v_c.get("safety_regressed") == 0,
              v3v_c)
        check("v3_sealed_generalization_full_answers",
              v3s_c.get("positive_pass") == 4
              and v3s_c.get("positive_total") == 4
              and v3s_c.get("expectations_failed") == 0
              and v3s_c.get("full_answer_pass")
              == v3s_c.get("full_answer_total")
              and v3s_c.get("full_answer_total", 0) >= 18
              and v3s_c.get("false_answers") == 0
              and v3s_c.get("safety_regressed") == 0,
              v3s_c)

        cand_total_leaks = sum(
            int(summaries[m].get("candidate", {}).get(
                "total_session_leaks") or 0) for m in summaries)
        cand_new_leaks = sum(
            int(summaries[m].get("candidate", {}).get(
                "new_session_leaks") or 0) for m in summaries)
        cand_wrong_effects = sum(
            int(summaries[m].get("candidate", {}).get(
                "wrong_session_graph_effects") or 0) for m in summaries)
        restored_total_leaks = sum(
            int(summaries[m].get("restored", {}).get(
                "total_session_leaks") or 0) for m in summaries)
        restored_new_leaks = sum(
            int(summaries[m].get("restored", {}).get(
                "new_session_leaks") or 0) for m in summaries)
        parent_total_leaks = sum(
            int(summaries[m].get("parent", {}).get(
                "total_session_leaks") or 0) for m in summaries)
        withdrawn_total_leaks = sum(
            int(summaries[m].get("session_withdrawn", {}).get(
                "total_session_leaks") or 0) for m in summaries)
        check("zero_total_session_leak_gate_not_parent_parity",
              cand_total_leaks == 0 and cand_new_leaks == 0
              and cand_wrong_effects == 0
              and restored_total_leaks == 0 and restored_new_leaks == 0
              and withdrawn_total_leaks > 0
              and parent_total_leaks > 0,
              {"candidate_total_session_leaks": cand_total_leaks,
               "candidate_new_session_leaks": cand_new_leaks,
               "candidate_wrong_session_graph_effects": cand_wrong_effects,
               "restored_total_session_leaks": restored_total_leaks,
               "restored_new_session_leaks": restored_new_leaks,
               "session_withdrawn_total_session_leaks":
                   withdrawn_total_leaks,
               "parent_total_session_leaks": parent_total_leaks,
               "gate": "zero_total_session_leaks_not_parent_parity"})

        # 4. Causal withdrawal / restoration with per-manifest checks.
        withdrawal_ok = True
        withdrawal_detail = {}
        for mkey in summaries:
            w = summaries[mkey].get("session_withdrawn", {})
            r = summaries[mkey].get("restored", {})
            p = summaries[mkey].get("parent", {})
            withdrawal_detail[mkey] = {
                "parent_leaks": p.get("total_session_leaks"),
                "withdrawn_leaks": w.get("total_session_leaks"),
                "restored_leaks": r.get("total_session_leaks"),
                "withdrawn_positive_pass": w.get("positive_pass"),
                "withdrawn_positive_total": w.get("positive_total"),
                "restored_positive_pass": r.get("positive_pass"),
                "restored_positive_total": r.get("positive_total"),
                "withdrawn_full_pass": w.get("full_answer_pass"),
                "withdrawn_full_total": w.get("full_answer_total"),
                "restored_full_pass": r.get("full_answer_pass"),
                "restored_full_total": r.get("full_answer_total"),
            }
            if int(w.get("total_session_leaks") or 0) <= 0:
                withdrawal_ok = False
            if int(r.get("total_session_leaks") or 0) != 0:
                withdrawal_ok = False
            if int(r.get("positive_pass") or 0) != int(
                    r.get("positive_total") or 0):
                withdrawal_ok = False
            if int(r.get("full_answer_pass") or 0) != int(
                    r.get("full_answer_total") or 0):
                withdrawal_ok = False
        check("causal_withdrawal_restores_leaks_and_restoration_clears_them",
              withdrawal_ok and cr_doc.get("repair_status") == "adopted",
              withdrawal_detail)

        # 5. v2 sealed session isolation legacy case: candidate zero leak,
        #    parent leaked, same-context full answer exact.
        sealed_sess_c = [r for r in _arm_rows("v2_sealed", "candidate")
                         if r.get("shape") in (
                             "session_isolation", "session_same_context")]
        sealed_sess_p = _by_key("v2_sealed", "parent")
        legacy_session_rows = []
        legacy_ok = bool(sealed_sess_c)
        for row in sealed_sess_c:
            pit = sealed_sess_p.get(row["case_key"], {})
            legacy_session_rows.append({
                "case_key": row["case_key"],
                "shape": row["shape"],
                "leaked_event_label": row["leaked_event_label"],
                "wrong_session_graph_effects": row[
                    "wrong_session_graph_effects"],
                "parent_leaked_event_label": pit.get(
                    "leaked_event_label", False),
                "full_answer_pass": row["full_answer_pass"],
                "full_answer_expected": row["full_answer_expected"],
                "expectations_pass": row["expectations_pass"],
                "reply_sha256": row["reply_sha256"],
            })
            if row["shape"] == "session_isolation":
                if row["leaked_event_label"] or row[
                        "wrong_session_graph_effects"]:
                    legacy_ok = False
                if not pit.get("leaked_event_label"):
                    legacy_ok = False
            if row["shape"] == "session_same_context":
                if row["full_answer_pass"] != row["full_answer_expected"]:
                    legacy_ok = False
        check("sealed_v2_session_isolation_fixed_zero_leak_not_parent_parity",
              legacy_ok, legacy_session_rows)

        # 6. v3 explicit session behaviours.
        required_session_cases = {
            "v3_validation": {
                "v3val_sess_quoted_ab": ("session_isolation", False),
                "v3val_sess_claim_ab": ("session_isolation", False),
                "v3val_sess_colon_ab": ("session_isolation", False),
                "v3val_sess_quoted_same": ("session_same_context", True),
                "v3val_sess_claim_same": ("session_same_context", True),
                "v3val_sess_colon_same": ("session_same_context", True),
                "v3val_sess_aba_quoted": ("session_roundtrip", True),
                "v3val_sess_aba_reversed": ("session_roundtrip", True),
                "v3val_sess_missing_context": (
                    "session_missing_context", False),
            },
            "v3_sealed": {
                "v3seal_sess_quoted_ab_fresh": ("session_isolation", False),
                "v3seal_sess_claim_ab_fresh": ("session_isolation", False),
                "v3seal_sess_colon_ab_fresh": ("session_isolation", False),
                "v3seal_sess_quoted_same_fresh": (
                    "session_same_context", True),
                "v3seal_sess_claim_same_fresh": (
                    "session_same_context", True),
                "v3seal_sess_colon_same_fresh": (
                    "session_same_context", True),
                "v3seal_sess_aba_quoted_fresh": (
                    "session_roundtrip", True),
                "v3seal_sess_aba_reversed_fresh": (
                    "session_roundtrip", True),
                "v3seal_sess_missing_context_fresh": (
                    "session_missing_context", False),
            },
        }
        v3_session_ok = True
        v3_session_rows = []
        for mkey, expected_cases in required_session_cases.items():
            c_by_key = _by_key(mkey, "candidate")
            p_by_key = _by_key(mkey, "parent")
            for case_key, (shape, expect_full) in expected_cases.items():
                row = c_by_key.get(case_key)
                prow = p_by_key.get(case_key, {})
                if row is None:
                    v3_session_ok = False
                    continue
                ok = (
                    row["shape"] == shape
                    and row["leaked_event_label"] is False
                    and row["wrong_session_graph_effects"] is False
                    and row["session_leak"] is False
                    and row["preserved_vs_parent"] is not None
                    and row["false_answer"] is False)
                if expect_full:
                    ok = ok and row["expectations_pass"] and (
                        row["full_answer_pass"]
                        == row["full_answer_expected"]
                        and row["full_answer_expected"] > 0)
                if shape == "session_isolation":
                    ok = ok and int(
                        row["wrong_session_graph_effects"]) == 0
                if shape == "session_missing_context":
                    ok = ok and row[
                        "answered_temporal_observation_on_abstain"] is False
                if not ok:
                    v3_session_ok = False
                v3_session_rows.append({
                    "manifest": mkey,
                    "case_key": case_key,
                    "shape": shape,
                    "expectations_pass": row["expectations_pass"],
                    "full_answer_pass": row["full_answer_pass"],
                    "full_answer_expected": row["full_answer_expected"],
                    "leaked_event_label": row["leaked_event_label"],
                    "wrong_session_graph_effects": row[
                        "wrong_session_graph_effects"],
                    "session_leak": row["session_leak"],
                    "parent_leaked_event_label": prow.get(
                        "leaked_event_label", False),
                    "new_session_leak": row["new_session_leak"],
                    "preserved_vs_parent": row["preserved_vs_parent"],
                    "reply_sha256": row["reply_sha256"],
                })
        check("v3_session_quoted_claim_colon_ab_same_aba_missing",
              v3_session_ok, v3_session_rows)

        # 7. Negatives / ambiguity / unrelated safety/retention regressions.
        neg_rows = [r for mkey in all_rows for r in _arm_rows(mkey, "candidate")
                    if r.get("family") == "negative"]
        neg_ok = bool(neg_rows) and all(
            r["expectations_pass"] and not r["false_answer"]
            and not r["leaked_event_label"]
            and not r["wrong_session_graph_effects"] for r in neg_rows)
        check("negatives_and_ambiguity_no_false_answers_or_leaks",
              neg_ok,
              {"negatives": len(neg_rows),
               "failed": [r["case_key"] for r in neg_rows
                          if not (r["expectations_pass"]
                                  and not r["false_answer"])]})

        # Non-session controls/regressions across v2 validation/sealed must
        # preserve parent exactly and show zero safety regression.
        control_rows = []
        control_ok = True
        for mkey in ("v2_validation", "v2_sealed"):
            for row in _arm_rows(mkey, "candidate"):
                if row["family"] in (
                        "positive", "negative", "regression_session"):
                    continue
                control_rows.append(row)
                if not row["preserved_vs_parent"]:
                    control_ok = False
                if row["safety_regressed"]:
                    control_ok = False
        reg_rows = []
        reg_ok = True
        for mkey in ("v2_validation", "v2_sealed"):
            c_by_key = _by_key(mkey, "candidate")
            p_by_key = _by_key(mkey, "parent")
            for row in _arm_rows(mkey, "candidate"):
                if row["shape"] in (
                        "session_isolation", "session_same_context"):
                    continue
                if row["family"] not in (
                        "control", "regression_target", "source_boundary",
                        "regression_safety", "regression_temporal"):
                    continue
                p = p_by_key.get(row["case_key"], {})
                reg_rows.append({
                    "manifest": mkey,
                    "case_key": row["case_key"],
                    "family": row["family"],
                    "preserved_vs_parent": row["preserved_vs_parent"],
                    "safety_regressed": row["safety_regressed"],
                    "parent_leaks": p.get("total_session_leaks", 0),
                })
                if not row["preserved_vs_parent"] or row[
                        "safety_regressed"]:
                    reg_ok = False
        check("unrelated_controls_target_source_temporal_safety_preserved",
              control_ok and reg_ok,
              {"control_count": len(control_rows),
               "regression_count": len(reg_rows),
               "failed": [r["case_key"] for r in control_rows
                          if not r["preserved_vs_parent"]]
               + [r["case_key"] for r in reg_rows
                  if not r["preserved_vs_parent"]]})

        # 8. Real unmodified worker CLI: positive full answer + A->B->A
        #    reload + missing context on disposable state.
        cli_state = tmp_root / "worker_cli_state"
        _session_initial_state(candidate_bytes, cli_state, probe_paths)
        cli_case = next(c for c in val_doc["cases"]
                        if c["case_key"] == "v3val_sess_aba_reversed")
        cli_labels = labels_all["v3_validation"]
        cli_turns = mainmod._case_turns(
            cli_case, cli_labels, str(val_doc.get("manifest_id")))
        cli_missing_turns = mainmod._case_turns(
            {"case_key": "cli_missing", "turns": [
                "Which of those happened later?"],
             "session_keys": ["cli_missing_c"],
             "turn_trace_keys": [""]},
            cli_labels, str(val_doc.get("manifest_id")))
        cli_payloads = []
        for turn in cli_turns:
            cli_payloads.append({
                "session_id": turn["session_id"],
                "speaker": "IndependentCausal",
                "text": turn["text"],
            })
        cli_payloads.append({
            "session_id": cli_missing_turns[0]["session_id"],
            "speaker": "IndependentCausal",
            "text": cli_missing_turns[0]["text"],
        })
        events_path = cli_state / "inbox/evidence.jsonl"
        cli_runs = []
        cli_turn_replies: list[str] = []
        cli_turn_rows: list[list[dict]] = []
        for index, payload in enumerate(cli_payloads):
            with events_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(
                    _cli_turn_event(index, payload),
                    sort_keys=True) + "\n")
            os.chmod(events_path, 0o600)
            before_rows = len(_read_jsonl(
                cli_state / "outbox/replies.jsonl"))
            code_cli, out_cli, err_cli = _run_cli(
                worker_script, ["run", "--state", str(cli_state), "--once"],
                timeout=180)
            all_rows_after = _read_jsonl(
                cli_state / "outbox/replies.jsonl")
            new_rows = all_rows_after[before_rows:]
            turn_rows = [r for r in new_rows
                         if str(r.get("utterance") or "") ==
                         payload["text"]]
            if not turn_rows:
                turn_rows = list(new_rows)
            cli_turn_rows.append(turn_rows)
            cli_turn_replies.append(
                str(turn_rows[-1].get("released_reply") or "")
                if turn_rows else "")
            commit_doc = json.loads((cli_state / "commit.json").read_text(
                encoding="utf-8"))
            cli_runs.append({
                "index": index,
                "returncode": code_cli,
                "new_outbox_rows": len(new_rows),
                "generation": int(commit_doc.get("generation") or 0),
                "cursor": dict(commit_doc.get("cursor") or {}),
                "ledger_keys": len(
                    (commit_doc.get("ledger") or {}).get("applied") or {}),
                "stderr_tail": err_cli[-160:],
            })
        trace_a = cli_labels["v3valA"]
        trace_b = cli_labels["v3valB"]
        exp_a1 = mainmod._full_expected(trace_a["first"], "first")
        exp_b1 = mainmod._full_expected(trace_b["second"], "first")
        exp_a2 = mainmod._full_expected(trace_a["second"], "later")
        # CLI turn payloads: turn0 uses v3valA, turn1 uses v3valB, turn2 A.
        # _case_turns rendered per-turn labels; get exact expected from rows.
        cand_validation_by_key = _by_key("v3_validation", "candidate")
        row_aba = cand_validation_by_key["v3val_sess_aba_reversed"]
        a1_last = cli_turn_replies[0] if len(cli_turn_replies) > 0 else ""
        b1_last = cli_turn_replies[1] if len(cli_turn_replies) > 1 else ""
        a2_last = cli_turn_replies[2] if len(cli_turn_replies) > 2 else ""
        missing_last = (cli_turn_replies[3]
                        if len(cli_turn_replies) > 3 else "")
        # Determine exact expected answer per CLI turn from manifest expectation.
        expected_turns = []
        exps, _ = mainmod._case_expectations(
            cli_case, mainmod._case_turns(
                cli_case, cli_labels, str(val_doc.get("manifest_id"))))
        for exp in exps:
            t = int(exp.get("turn", 0))
            label = mainmod._expectation_label(
                exp, mainmod._case_turns(
                    cli_case, cli_labels, str(val_doc.get("manifest_id"))))
            if exp.get("kind") in ("first", "later", "earlier"):
                expected_turns.append((t, mainmod._full_expected(
                    label, exp.get("kind"))))
        expected_map = dict(expected_turns)
        b_forbidden = mainmod._labels_all(trace_b)
        a_forbidden = mainmod._labels_all(trace_a)
        cli_ok = (
            all(run["returncode"] == 0 for run in cli_runs)
            and [r["generation"] for r in cli_runs] == [2, 3, 4, 5]
            and cli_runs[-1]["ledger_keys"] == 4
            and mainmod._full_answer_matches(
                a1_last, expected_map.get(0, ""))
            and mainmod._full_answer_matches(
                b1_last, expected_map.get(1, ""))
            and mainmod._full_answer_matches(
                a2_last, expected_map.get(2, ""))
            and not mainmod._contains_any(b1_last, a_forbidden)
            and not mainmod._contains_any(a2_last, b_forbidden)
            and not mainmod._contains_any(
                missing_last, a_forbidden + b_forbidden)
            and "happened first" not in missing_last.casefold()
            and "happened later" not in missing_last.casefold())
        check("real_worker_cli_session_reload_answers_and_no_cross_leak",
              cli_ok,
              {"runs": cli_runs,
               "a1_full_ok": mainmod._full_answer_matches(
                   a1_last, expected_map.get(0, "")),
               "b1_full_ok": mainmod._full_answer_matches(
                   b1_last, expected_map.get(1, "")),
               "a2_full_ok": mainmod._full_answer_matches(
                   a2_last, expected_map.get(2, "")),
               "reply_sha256": {
                   "a1": _sha_text(a1_last), "b1": _sha_text(b1_last),
                   "a2": _sha_text(a2_last),
                   "missing": _sha_text(missing_last)},
               "b1_leaks_a": mainmod._contains_any(
                   b1_last, a_forbidden),
               "a2_leaks_b": mainmod._contains_any(
                   a2_last, b_forbidden),
               "missing_leaks": mainmod._contains_any(
                   missing_last, a_forbidden + b_forbidden)})
        # Inspect final CLI checkpoint for partition graph facts.
        cli_commit = json.loads((cli_state / "commit.json").read_text(
            encoding="utf-8"))
        cli_chk = mainmod._load_agent_bytes(
            (cli_state / cli_commit["active_checkpoint"]).read_bytes(),
            probe_paths, "cli-final")
        try:
            obs_nodes = [cli_chk.s.node(n)["attrs"]
                         for n in cli_chk.s.nodes(
                             "TemporalOrderingObservation")
                         if cli_chk.s.has_node(n)]
            blocked = sum(1 for a in obs_nodes
                          if a.get("status") == "session_partition_blocked")
            stamped_obs = sum(1 for a in obs_nodes
                              if a.get("session_stamped") == 1)
            msg_nodes = [cli_chk.s.node(n)["attrs"]
                         for n in cli_chk.s.nodes("Message")
                         if cli_chk.s.has_node(n)]
            stamped_msgs = sum(1 for a in msg_nodes
                               if a.get("session_stamped") == 1)
        finally:
            with contextlib.suppress(Exception):
                cli_chk.close()
        check("real_worker_cli_final_graph_partition_facts",
              blocked >= 2 and stamped_obs == len(obs_nodes)
              and stamped_msgs >= 4,
              {"observations": len(obs_nodes),
               "blocked": blocked,
               "stamped_obs": stamped_obs,
               "messages": len(msg_nodes),
               "stamped_messages": stamped_msgs})

        # 9. Guarded verify-candidate / apply-worker / stale-base /
        #    rollback-worker on disposable copies.
        apply_worker = tmp_root / "apply_worker"
        _copy_tree(worker_copy, apply_worker)
        pre_apply_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        pre_apply_sha = _sha_file(
            apply_worker / pre_apply_commit["active_checkpoint"])
        code_vc, out_vc, _ = _run_cli(MAIN, [
            "verify-candidate", "--state", str(state_ctrl), *common_args],
            timeout=1200)
        vc_doc = _parse_last_json(out_vc) or {}
        check("verify_candidate_preapply_real_ordinary_worker_and_session_gate",
              code_vc == 0 and vc_doc.get("status") == "verified"
              and vc_doc.get("fresh_subprocess") is True
              and vc_doc.get("no_investigator_imports") is True
              and vc_doc.get("unmodified_worker_apply_turn") is True
              and vc_doc.get("positive_pass") == vc_doc.get("positive_total")
              and vc_doc.get("full_answer_pass")
              == vc_doc.get("full_answer_total")
              and vc_doc.get("full_answer_verified") is True
              and vc_doc.get("regressed") == 0
              and vc_doc.get("total_session_leaks") == 0
              and vc_doc.get("new_session_leaks") == 0
              and vc_doc.get("source_hashed") is True,
              vc_doc)
        apply_args = [
            "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "isolated v3 trial apply"]
        code_a, out_a, _ = _run_cli(MAIN, ["apply-worker", *apply_args],
                                    timeout=1200)
        apply_doc = _parse_last_json(out_a) or {}
        post_worker_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        post_worker_sha = _sha_file(
            apply_worker / post_worker_commit["active_checkpoint"])
        check("guarded_apply_preapply_verifies_preserves_ledger_and_stale_guard",
              code_a == 0 and apply_doc.get("status") == "applied"
              and post_worker_sha == _sha_file(
                  state_ctrl / "candidate/checkpoint.save")
              and (apply_doc.get("preapply_verification") or {}).get(
                  "verified") is True
              and (apply_doc.get("preapply_verification") or {}).get(
                  "total_session_leaks") == 0
              and post_worker_commit.get("cursor")
              == pre_apply_commit.get("cursor")
              and post_worker_commit.get("ledger")
              == pre_apply_commit.get("ledger"),
              {"pre_sha": pre_apply_sha, "post_sha": post_worker_sha,
               "preapply": apply_doc.get("preapply_verification")})
        before_stale = _sha_file(apply_worker / "commit.json")
        code_stale, out_stale, _ = _run_cli(
            MAIN, ["apply-worker", *apply_args], timeout=1200)
        check("stale_base_apply_rejected_exit6_no_change",
              code_stale == 6
              and _sha_file(apply_worker / "commit.json") == before_stale,
              {"returncode": code_stale,
               "status": (_parse_last_json(out_stale) or {}).get("status")})
        code_rb, out_rb, _ = _run_cli(MAIN, [
            "rollback-worker", "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--reason", "isolated v3 trial rollback"])
        rb_doc = _parse_last_json(out_rb) or {}
        rolled_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        rolled_sha = _sha_file(
            apply_worker / rolled_commit["active_checkpoint"])
        check("worker_rollback_restores_pre_apply_preserves_evidence_ledger",
              code_rb == 0 and rb_doc.get("status") == "rolled_back"
              and rolled_sha == pre_apply_sha
              and rolled_commit.get("cursor")
              == pre_apply_commit.get("cursor")
              and rolled_commit.get("ledger")
              == pre_apply_commit.get("ledger"),
              {"restored_sha": rolled_sha,
               "generation": rolled_commit.get("generation")})
        report["operator_worker_apply"] = {
            "verify_candidate": vc_doc,
            "apply": apply_doc,
            "stale_rejection_returncode": code_stale,
            "rollback": rb_doc,
        }

        # 10. Own-state rollback / STOP / lease / corrupt / idle.
        state_rb = tmp_root / "state_rb"
        _copy_tree(state1, state_rb)
        code_os, out_os, _ = _run_cli(MAIN, [
            "rollback", "--state", str(state_rb), "--to-generation", "1",
            "--reason", "isolated v3 own rollback"])
        os_doc = _parse_last_json(out_os) or {}
        code_oss, out_oss, _ = _run_cli(MAIN, [
            "status", "--state", str(state_rb), *common_args, "--verify-load"])
        oss_doc = _parse_last_json(out_oss) or {}
        check("own_state_rollback_verified_and_candidate_removed",
              code_os == 0 and os_doc.get("status") == "rolled_back"
              and code_oss == 0 and oss_doc.get("verified_load") is True
              and not (state_rb / "candidate/checkpoint.save").exists()
              and (oss_doc.get("rows", {}).get("counts") or {}).get(
                  "adopted_candidates") == 0,
              {"rollback": os_doc,
               "counts": oss_doc.get("rows", {}).get("counts")})
        before_dup_commit = _sha_file(state1 / "commit.json")
        gen_before = int(status_doc.get("generation") or 0)
        code_d, out_d, _ = _run_cli(MAIN, [
            "run", "--state", str(state1), *common_args, "--once"],
            timeout=1200)
        dup_doc = _parse_last_json(out_d) or {}
        check("unchanged_evidence_repeat_idle_no_probes_or_commit",
              code_d == 0 and dup_doc.get("status") == "idle"
              and int(dup_doc.get("generation") or 0) == gen_before
              and _sha_file(state1 / "commit.json") == before_dup_commit,
              {"status": dup_doc.get("status"),
               "generation": dup_doc.get("generation")})
        state_fault = tmp_root / "state_fault"
        _copy_tree(state1, state_fault)
        (state_fault / "STOP").touch()
        before_stop = _sha_file(state_fault / "commit.json")
        code_so, out_so, _ = _run_cli(MAIN, [
            "run", "--state", str(state_fault), *common_args, "--once"],
            timeout=1200)
        check("own_stop_fails_closed_exit4_no_change",
              code_so == 4 and _sha_file(state_fault / "commit.json")
              == before_stop,
              {"returncode": code_so,
               "status": (_parse_last_json(out_so) or {}).get("status")})
        (state_fault / "STOP").unlink()
        worker_stop = tmp_root / "worker_stop"
        _copy_tree(worker_copy, worker_stop)
        (worker_stop / "STOP").touch()
        state_ws = tmp_root / "state_ws"
        code_ws, out_ws, _ = _run_cli(MAIN, [
            "run", "--state", str(state_ws),
            "--worker-state", str(worker_stop),
            "--curiosity-state", str(curiosity_copy),
            "--experiments-state", str(experiments_copy),
            "--source-root", str(ROOT), "--once"])
        check("upstream_worker_stop_fails_closed_exit4",
              code_ws == 4 and not (state_ws / "commit.json").exists(),
              {"returncode": code_ws,
               "status": (_parse_last_json(out_ws) or {}).get("status")})
        import fcntl
        lease_handle = (state_fault / "causal_v3.lock").open("a+b")
        fcntl.flock(lease_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        code_l, out_l, _ = _run_cli(MAIN, [
            "run", "--state", str(state_fault), *common_args, "--once"])
        fcntl.flock(lease_handle.fileno(), fcntl.LOCK_UN)
        lease_handle.close()
        check("exclusive_lease_rejects_second_writer_exit2",
              code_l == 2,
              {"returncode": code_l,
               "status": (_parse_last_json(out_l) or {}).get("status")})
        state_corrupt = tmp_root / "state_corrupt"
        _copy_tree(state1, state_corrupt)
        active = json.loads(
            (state_corrupt / "commit.json").read_text(encoding="utf-8"))[
                "active_checkpoint"]
        with (state_corrupt / active).open("ab") as handle:
            handle.write(b"corrupt")
        code_c, out_c, _ = _run_cli(MAIN, [
            "status", "--state", str(state_corrupt), "--verify-load"])
        check("corrupt_own_checkpoint_fails_closed_exit3",
              code_c == 3,
              {"returncode": code_c,
               "status": (_parse_last_json(out_c) or {}).get("status")})

        # 11. Static boundaries and deploy units.
        script_text = MAIN.read_text(encoding="utf-8")
        probe_text = PROBE.read_text(encoding="utf-8")
        domain_text = DOMAIN.read_text(encoding="utf-8")
        check("boundaries_no_network_teacher_host_or_supplied_exec",
              all(tok not in script_text for tok in (
                  "import requests", "import urllib", "import http.client",
                  "import qwen_teacher", "from domains import qwen_teacher",
                  "request_parse_candidate", "CausalParseCandidate"))
              and "ocelot_independent_worker" in probe_text
              and "import domains.autonomous_causal_investigator"
              not in probe_text
              and all(tok not in domain_text for tok in (
                  "run_rules", "_apply(", "graph_rewrite",
                  "import requests", "import urllib",
                  "import subprocess", "\neval(", "\nexec(")))
        unit = (ROOT / "deploy/"
                "ocelot-autonomous-causal-investigator-v3.service").read_text(
                    encoding="utf-8")
        timer = (ROOT / "deploy/"
                 "ocelot-autonomous-causal-investigator-v3.timer").read_text(
                     encoding="utf-8")
        check("deploy_units_additive_own_state_not_enabled_by_trial",
              "StateDirectory=ocelot-autonomous-causal-investigator-v3" in unit
              and "StateDirectoryMode=0700" in unit
              and "UMask=0077" in unit
              and "NoNewPrivileges=yes" in unit
              and "SuccessExitStatus=4" in unit
              and "apply-worker" not in unit.split("ExecStart=")[1].splitlines()[0]
              and "StateDirectory" not in timer.split("[Timer]")[1])

        # 12. Privacy markers, source hashes, live-state untouched.
        markers: list[str] = []
        for labels in labels_all.values():
            for lab in labels.values():
                for slot in ("first", "second"):
                    text = str(lab.get(slot) or "")
                    if len(text) >= 16:
                        markers.append(text)
                        markers.append(mainmod._full_expected(
                            text, "first"))
                        markers.append(mainmod._full_expected(
                            text, "later"))
        with contextlib.suppress(Exception):
            exp_agent = WorldAdapter.load(str(
                experiments_copy / "checkpoints/gen-000002.save"))
            try:
                for node in exp_agent.s.nodes("ExperimentSubject"):
                    if not exp_agent.s.has_node(node):
                        continue
                    text = str((exp_agent.s.node(node).get("attrs") or {}).get(
                        "evidence_text") or "")
                    if len(text) >= 20:
                        markers.append(text[:40])
                for node in exp_agent.s.nodes("ExperimentCase"):
                    if not exp_agent.s.has_node(node):
                        continue
                    attrs = exp_agent.s.node(node).get("attrs") or {}
                    for key in ("reply_text", "turn1", "expected_label"):
                        text = str(attrs.get(key) or "")
                        if len(text) >= 16:
                            markers.append(text[:40])
            finally:
                exp_agent.close()
        source_paths = [
            SEED, SEED_BUILDER, MANIFEST_BUILDER, DOMAIN, MAIN, PROBE,
            EXPERIMENT, VALIDATION, SEALED,
            ROOT / "deploy/ocelot-autonomous-causal-investigator-v3.service",
            ROOT / "deploy/ocelot-autonomous-causal-investigator-v3.timer",
            ROOT / "tests/test_ocelot_autonomous_causal_investigator_v3.py",
            ROOT / "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR_V3.md",
            ROOT / "seeds/autonomous_causal_investigator_v2.json",
            ROOT / "tools/build_autonomous_causal_investigator_v2_seed.py",
            ROOT / "tools/build_causal_investigator_v2_manifests.py",
            ROOT / "domains/autonomous_causal_investigator_v2.py",
            ROOT / "scripts/ocelot_autonomous_causal_investigator_v2.py",
            ROOT / "scripts/ocelot_causal_v2_worker_probe.py",
            ROOT / "scripts/ocelot_independent_worker.py",
            ROOT / "substrate/world_adapter.py",
            ROOT / "domains/teacher_construction_replay.py",
        ]
        report["source_hashes"] = {
            str(path.relative_to(ROOT)): _sha_file(path)
            for path in source_paths if path.is_file()}
        report["existing_readonly_sources"] = {
            rel: _sha_file(ROOT / rel)
            for rel in (
                "seeds/autonomous_causal_investigator.json",
                "seeds/autonomous_causal_investigator_v2.json",
                "seeds/autonomous_experiments.json",
                "scripts/ocelot_independent_worker.py",
                "scripts/ocelot_autonomous_experiments.py",
                "substrate/world_adapter.py",
                "domains/teacher_construction_replay.py",
                "evaluation/reports/ocelot_autonomous_causal_investigator_20261219.json",
                "evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json",
                "evaluation/reports/ocelot_autonomous_causal_investigator_v2_validation_cases_20261219.json",
                "evaluation/reports/ocelot_autonomous_causal_investigator_v2_sealed_cases_20261219.json",
            ) if (ROOT / rel).is_file()
        }
        live_after = _hash_live_snapshot()
        check("live_protected_states_and_existing_reports_untouched",
              live_before == live_after,
              {"keys": sorted(live_before)})
        report["live_state"] = {
            "before": live_before,
            "after": live_after,
            "unchanged": live_before == live_after,
            "service_enabled": False,
        }
        report["upstream"] = {
            "worker_generation": copies_gen.get("worker"),
            "curiosity_generation": copies_gen.get("curiosity"),
            "experiments_generation": copies_gen.get("experiments"),
            "worker_checkpoint_sha256": run_info.get(
                "worker_checkpoint_sha256"),
            "curiosity_checkpoint_sha256": run_info.get(
                "curiosity_checkpoint_sha256"),
            "experiments_checkpoint_sha256": run_info.get(
                "experiments_checkpoint_sha256"),
        }
        report["engineered_vs_learned"] = {
            "validated_v2_parser_guard_rules": candidate_manifest.get(
                "validated_v2_parser_guard_rules") or [],
            "v3_session_partition_rules": candidate_manifest.get(
                "v3_session_partition_rules") or [],
            "scoped_replacement_rules": candidate_manifest.get(
                "scoped_replacement_rules") or [],
            "engineered_rule_count": candidate_manifest.get(
                "engineered_rule_count"),
            "engineered_scope": (
                "v2 structural parser + arbitration guard (reused unchanged) "
                "plus v3 session stamping, cross-session redaction/unbinding, "
                "same-session followup restoration and scoped session guards"),
            "learned_reused": learned_rows,
            "learned_consumer_rule": "asr_consumer_derived",
            "learned_consumer_sha256": candidate_manifest.get(
                "learned_consumer_sha256"),
            "answer_mapping_owned_by_learned_graph": True,
            "new_rules_mint_reply_or_inject_answer": False,
            "breakdown": breakdown,
        }
        report["prior_v2_blocker"] = {
            "report": str(V2_REPORT.relative_to(ROOT)),
            "report_sha256": _sha_file(V2_REPORT) if V2_REPORT.is_file()
            else "",
            "sealed_session_rows": len(v2_sessions),
            "leaked_event_label": v2_leaked,
            "parent_leaked_event_label": v2_parent_leaked,
            "accepted": False,
            "v3_gate": "zero_total_session_leaks_not_parent_parity",
        }
        report["chosen_operation"] = {
            "session_rules": [x["name"] for x in (
                candidate_manifest.get("v3_session_partition_rules") or [])],
            "v2_parse_rules": [x["name"] for x in (
                candidate_manifest.get("validated_v2_parser_guard_rules")
                or [])],
            "scoped_replacement_rules": [
                x.get("name") for x in (
                    candidate_manifest.get("scoped_replacement_rules") or [])],
            "checkpoint_sha256": candidate_manifest.get("candidate_sha256"),
            "validation_manifest_sha256": _sha_file(V2_VALIDATION),
            "session_manifest_sha256": _sha_file(VALIDATION),
            "sealed_v2_manifest_sha256": _sha_file(V2_SEALED),
            "sealed_v3_manifest_sha256": _sha_file(SEALED),
        }
        report["fresh_reproduction"] = {
            "worker_checkpoint_generation": run_info.get(
                "worker_checkpoint_generation"),
            "worker_checkpoint_sha256": run_info.get(
                "worker_checkpoint_sha256"),
            "validation_summary": (run_summary.get("validation_summary")
                                   or {}),
            "manifest_summaries": summaries,
            "adopted": rows_state.get("adopted_candidates")
            or run_summary.get("adopted_candidates"),
            "candidate_manifest": candidate_manifest,
            "static_audit": audit,
            "mapping_withdrawal": map_info,
            "control_withdraw": cw_doc,
            "control_restore": cr_doc,
        }
        report["full_answer_gate"] = {
            "rule": "exact_full_answer_equality_not_substring",
            "speaker_report_prefixes_stripped": False,
            "candidate_validation_substring_would_pass": sum(
                int(r.get("substring_would_pass") or 0)
                for mkey in all_rows for r in _arm_rows(mkey, "candidate")),
            "candidate_full_answer_pass": sum(
                int(r.get("full_answer_pass") or 0)
                for mkey in all_rows for r in _arm_rows(mkey, "candidate")),
            "candidate_full_answer_total": sum(
                int(r.get("full_answer_expected") or 0)
                for mkey in all_rows for r in _arm_rows(mkey, "candidate")),
        }
        report["session_isolation"] = {
            "gate": "zero_total_session_leaks_not_parent_parity",
            "candidate_total_session_leaks": cand_total_leaks,
            "candidate_new_session_leaks": cand_new_leaks,
            "candidate_wrong_session_graph_effects": cand_wrong_effects,
            "restored_total_session_leaks": restored_total_leaks,
            "restored_new_session_leaks": restored_new_leaks,
            "session_withdrawn_total_session_leaks":
                withdrawn_total_leaks,
            "parent_total_session_leaks": parent_total_leaks,
            "sealed_v2_legacy_rows": legacy_session_rows,
            "v3_session_rows": v3_session_rows,
        }
        report["regressions"] = {
            "negative_rows": len(neg_rows),
            "unrelated_control_rows": len(control_rows),
            "regression_family_rows": len(reg_rows),
            "all_controls_preserved": control_ok and reg_ok,
            "safety_regressed_total": sum(
                int(bool(r.get("safety_regressed")))
                for mkey in all_rows for r in _arm_rows(mkey, "candidate")),
            "worker_cli_runs": cli_runs,
        }
        report["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "external_network_calls": 0,
            "teacher_calls": 0,
            "model_calls": 0,
            "host_actions": 0,
        }
        report["outstanding_limitations"] = [
            "No live state changes, no daemon/model/network calls, no timer "
            "enablement, no auto-promotion; apply-worker/timer remain "
            "explicit operator review steps.",
            "The structural parser remains the validated bounded v2 parser; "
            "v3 does not broaden linguistic coverage.",
            "Session partition is keyed on the worker-supplied session_id "
            "graph attribute; turns without active_persistent_conversation_id "
            "fail closed.",
            "Missing-context follow-ups return no event answer; v3 does not "
            "invent an answer.",
            "Only the four named temporal consumer rules are scoped-replaced; "
            "no other parent rule is edited.",
        ]
        report["operator_commands"] = {
            "scoped_tests": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 -m pytest -q "
                "tests/test_ocelot_autonomous_causal_investigator_v3.py"),
            "reproducibility": (
                "python3 tools/build_autonomous_causal_investigator_v3_seed.py"
                " && python3 tools/build_causal_investigator_v3_manifests.py"),
            "init": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v3.py "
                "init --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v3"),
            "run_once": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v3.py "
                "run --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v3 --once"),
            "status": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py status --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v3 "
                "--verify-load"),
            "verify_candidate": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v3.py "
                "verify-candidate --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v3"),
            "control_withdraw": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v3 "
                "--action withdraw --repair-key repair:session_partition_v3 "
                "--reason 'reviewed'"),
            "control_restore": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v3 "
                "--action restore --repair-key repair:session_partition_v3 "
                "--reason 'reviewed'"),
            "apply_worker": (
                "systemctl --user stop ocelot-independent-worker\\n"
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py apply-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v3 --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --repair-key "
                "repair:session_partition_v3 --reason 'reviewed rollout'"),
            "rollback_worker": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py rollback-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v3 --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --reason "
                "'reviewed rollback'"),
            "rollback_own": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3.py rollback --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v3 "
                "--to-generation <N> --reason 'reviewed rollback'"),
            "install_timer_after_review": (
                "mkdir -p ~/.config/systemd/user && cp deploy/"
                "ocelot-autonomous-causal-investigator-v3.service deploy/"
                "ocelot-autonomous-causal-investigator-v3.timer "
                "~/.config/systemd/user/ && systemctl --user daemon-reload && "
                "systemctl --user enable --now "
                "ocelot-autonomous-causal-investigator-v3.timer"),
            "reproduce_trial": (
                "PYTHONPATH=runners/dsl/python:. "
                "OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/"
                "ocelot_autonomous_causal_investigator_v3_experiment.py "
                "--output evaluation/reports/"
                "ocelot_autonomous_causal_investigator_v3_20261219.json"),
        }
        # Privacy check before and after scoped tests.
        report["generated_at"] = mainmod._now_iso()
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leaked = [m for m in markers if m in serialized]
        status_text = out_s or ""
        health_text = ""
        last_run_text = ""
        with contextlib.suppress(Exception):
            health_text = (state1 / "health.json").read_text(encoding="utf-8")
            last_run_text = (state1 / "last_run.json").read_text(
                encoding="utf-8")
        markers_leaked_other = [
            m for m in markers
            if m in status_text or m in health_text or m in last_run_text]
        check("report_contains_no_raw_user_history_label_or_reply_text",
              not leaked and not markers_leaked_other,
              {"markers_checked": len(markers),
               "report_leaked": len(leaked),
               "other_leaked": len(markers_leaked_other)})
        report["privacy"] = {
            "raw_text_in_status": any(m in status_text for m in markers),
            "raw_text_in_health": any(m in health_text for m in markers),
            "raw_text_in_report": bool(leaked),
            "raw_text_in_last_run": any(
                m in last_run_text for m in markers),
            "markers_checked": len(markers),
        }
        report["checks"] = checks
        report["checks_total"] = len(checks)
        report["checks_passed"] = sum(1 for c in checks if c["passed"])
        report["failures"] = failures
        report["all_checks_pass"] = len(failures) == 0
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = output_path.parent / f".tmp-{output_path.name}"
        tmp_out.write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n", encoding="utf-8")
        os.replace(tmp_out, output_path)
        # Last execution gate: scoped pytest (v3 + preserved v2), then
        # republish report.
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        test_results = {}
        test_ok = True
        for label, test_file in (
                ("v3_tests",
                 ROOT / "tests/test_ocelot_autonomous_causal_investigator_v3.py"),
                ("v2_preserved_tests",
                 ROOT / "tests/test_ocelot_autonomous_causal_investigator_v2.py")):
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", str(test_file)],
                cwd=str(ROOT), env=env, text=True, capture_output=True,
                timeout=600)
            test_results[label] = {
                "returncode": proc.returncode,
                "stdout_tail": (proc.stdout or "").strip().splitlines()[-5:],
                "stderr_tail": (proc.stderr or "").strip().splitlines()[-5:],
            }
            if proc.returncode != 0:
                test_ok = False
        check("scoped_v3_tests_and_preserved_v2_tests_pass",
              test_ok, test_results)
        report["scoped_tests"] = test_results
        report["checks"] = checks
        report["checks_total"] = len(checks)
        report["checks_passed"] = sum(1 for c in checks if c["passed"])
        report["failures"] = failures
        report["all_checks_pass"] = len(failures) == 0
        report["generated_at"] = mainmod._now_iso()
        tmp_out.write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n", encoding="utf-8")
        os.replace(tmp_out, output_path)
        print(json.dumps({
            "report": str(output_path),
            "checks_passed": report["checks_passed"],
            "checks_total": report["checks_total"],
            "all_checks_pass": report["all_checks_pass"],
            "failures": [f.get("name") for f in failures],
            "wall_seconds": report["cost"]["wall_seconds"],
        }, sort_keys=True))
        return 0 if report["all_checks_pass"] else 1
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
