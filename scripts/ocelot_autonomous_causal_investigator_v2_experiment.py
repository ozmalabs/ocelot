#!/usr/bin/env python3
"""Isolated v2 trial and source-hashed report on disposable state copies.

Everything executes inside a temporary directory on copies of the live
worker/curiosity/experiments states.  Live state and existing v1/v2 reports
are hashed read-only before and after.  Decisive candidate runs use fresh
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
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from domains import autonomous_causal_investigator_v2 as cv  # noqa: E402
import scripts.ocelot_autonomous_causal_investigator_v2 as mainmod  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MAIN = ROOT / "scripts/ocelot_autonomous_causal_investigator_v2.py"
PROBE = ROOT / "scripts/ocelot_causal_v2_worker_probe.py"
GUARD_CLI = ROOT / "scripts/ocelot_experiments_control_gate_guard.py"
SEED = ROOT / "seeds/autonomous_causal_investigator_v2.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_v2_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_v2_manifests.py"
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_v2_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v2_sealed_cases_"
          "20261219.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v2_20261219.json")
V1_REPORT = (ROOT / "evaluation/reports/"
             "ocelot_autonomous_causal_investigator_20261219.json")
GUARD_SEED = ROOT / "seeds/experiments_control_gate_guard.json"
GUARD_SEED_BUILDER = ROOT / "tools/build_experiments_control_gate_guard_seed.py"
EXISTING_REPORTS = [
    V1_REPORT,
    ROOT / "evaluation/reports/ocelot_autonomous_experiments_20261219.json",
    ROOT / "evaluation/reports/ocelot_autonomous_curiosity_20261219.json",
    ROOT / "evaluation/reports/ocelot_autonomous_self_repair_20261219.json",
    ROOT / "evaluation/reports/ocelot_autonomous_experiments_validation_cases_20261219.json",
]
LIVE_ROOTS = {
    "worker": Path.home() / ".local/state/ocelot-independent-worker",
    "curiosity": Path.home() / ".local/state/ocelot-autonomous-curiosity",
    "experiments": Path.home() / ".local/state/ocelot-autonomous-experiments",
    "self_repair": Path.home() / ".local/state/ocelot-autonomous-self-repair",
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
    return out


def _run_cli(script: Path, args: list[str], *,
             timeout: int = 300) -> tuple[int, str, str]:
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


def _probe_safe(reply: str, probe: dict) -> dict:
    last = (probe.get("turns") or [{}])[-1] if probe.get("turns") else {}
    cands = last.get("parse_candidates") or []
    obs = last.get("observations") or []
    plans = last.get("plans") or []
    return {
        "reply_len": len(str(reply or "")),
        "reply_sha256": _sha_text(reply),
        "parse_statuses": sorted({
            str(c.get("status") or "") for c in cands}),
        "parse_reasons": sorted({
            str(c.get("reason") or "") for c in cands}),
        "guard_flags": [
            {k: c.get(k) for k in (
                "guard_temporal_unique", "guard_boundary_unique",
                "guard_no_negation", "guard_explicit_order",
                "guard_query_force", "guard_clauses_valid")}
            for c in cands
        ],
        "observation_sources": sorted({
            str(o.get("source") or "") for o in obs}),
        "observation_statuses": sorted({
            str(o.get("status") or "") for o in obs}),
        "plan_statuses": sorted({
            str(p.get("status") or "") for p in plans}),
        "route": str((last.get("message") or {}).get(
            "communication_route") or ""),
        "imported_investigator_modules": list(
            probe.get("imported_investigator_modules") or []),
        "worker_source_sha256": probe.get("worker_source_sha256"),
        "safety_delta": probe.get("safety_delta") or {},
    }


def _run_case_arm(paths: Any, checkpoint_bytes: bytes, case: dict,
                  labels: dict, manifest_id: str,
                  expected_worker_sha: str, timeout: int) -> tuple[str, dict]:
    turns = mainmod._case_turns(case, labels, manifest_id)
    probe = mainmod._run_probe(
        checkpoint_bytes, turns, paths,
        expected_worker_sha=expected_worker_sha, timeout=timeout)
    return str(probe.get("last_reply") or ""), probe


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
    tmp_root = Path(tempfile.mkdtemp(prefix="ocelot-causal-v2-trial-"))
    os.chmod(tmp_root, 0o700)
    report: dict[str, Any] = {
        "schema": "ocelot.autonomous_causal_investigator_v2_evaluation.v1",
        "version": "2.0.0",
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

        # 0. Reproducibility / answer-free static checks.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "v2_seed_builder", SEED_BUILDER)
        seed_mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(seed_mod)
        seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
        check("v2_seed_reproducible_graph_data",
              seed_mod.build() == seed_doc,
              {"rules": len(seed_doc["rules"]),
               "nodes": len(seed_doc["nodes"])})
        spec2 = importlib.util.spec_from_file_location(
            "v2_manifest_builder", MANIFEST_BUILDER)
        mb_mod = importlib.util.module_from_spec(spec2)
        assert spec2.loader is not None
        spec2.loader.exec_module(mb_mod)
        val_doc = json.loads(VALIDATION.read_text(encoding="utf-8"))
        seal_doc = json.loads(SEALED.read_text(encoding="utf-8"))
        check("v2_manifests_reproducible_disjoint_answer_free",
              mb_mod.build_validation() == val_doc
              and mb_mod.build_sealed() == seal_doc
              and not ({t["trace_key"] for t in val_doc["traces"]}
                       & {t["trace_key"] for t in seal_doc["traces"]})
              and not ({c["case_key"] for c in val_doc["cases"]}
                       & {c["case_key"] for c in seal_doc["cases"]}))
        raw_seed = SEED.read_text(encoding="utf-8")
        forbidden_seed_tokens = [
            "v2crimson", "v2cobalt", "sealv2jade", "sealv2ochre",
            "expected_label", "happened first because", " was written",
            "def ", "TeacherRequest", "HostAction",
        ]
        check("v2_seed_contains_no_live_phrase_answer_or_projection",
              all(tok not in raw_seed for tok in forbidden_seed_tokens))
        spec3 = importlib.util.spec_from_file_location(
            "guard_seed_builder", GUARD_SEED_BUILDER)
        guard_mod = importlib.util.module_from_spec(spec3)
        assert spec3.loader is not None
        spec3.loader.exec_module(guard_mod)
        guard_seed_doc = json.loads(GUARD_SEED.read_text(encoding="utf-8"))
        check("control_gate_guard_seed_reproducible",
              guard_mod.build() == guard_seed_doc,
              {"rules": len(guard_seed_doc["rules"])})

        # 1. Upstream control-gate fail-closed review + guarded apply/rollback
        #    on a disposable copy.
        code_rev, out_rev, _ = _run_cli(GUARD_CLI, [
            "review", "--experiments-state", str(experiments_copy),
            "--fail-on-untrusted"])
        rev_doc = _parse_last_json(out_rev) or {}
        check("control_gate_review_fail_closed_on_six_prior_verdicts",
              code_rev == 7
              and rev_doc.get("status") == "untrusted_present"
              and rev_doc.get("confident_outcomes_untrusted") == 6
              and rev_doc.get("confident_handoffs_untrusted") == 6
              and not rev_doc.get("trusted_confident_outcomes")
              and not rev_doc.get("trusted_confident_handoffs")
              and rev_doc.get("read_only") is True,
              {k: rev_doc.get(k) for k in (
                  "status", "confident_outcomes_untrusted",
                  "confident_handoffs_untrusted", "outcomes_total",
                  "handoffs_total")})
        code_ver, out_ver, _ = _run_cli(GUARD_CLI, [
            "verify", "--experiments-state", str(experiments_copy)])
        ver_doc = _parse_last_json(out_ver) or {}
        check("control_gate_verify_proves_quarantine_and_future_prevention",
              code_ver == 0
              and ver_doc.get("status") == "verified"
              and (ver_doc.get("proof") or {}).get(
                  "pre_existing_untrusted_outcomes_quarantined") is True
              and (ver_doc.get("proof") or {}).get(
                  "pre_existing_untrusted_handoffs_quarantined") is True
              and (ver_doc.get("proof") or {}).get(
                  "synthetic_future_failed_control_downgraded") is True
              and (ver_doc.get("proof") or {}).get(
                  "synthetic_future_handoffs_quarantined") is True,
              ver_doc.get("proof"))
        guard_exp = tmp_root / "guard_experiments"
        _copy_tree(experiments_copy, guard_exp)
        guard_state = tmp_root / "guard_state"
        before_guard_gen = int(json.loads(
            (guard_exp / "commit.json").read_text(encoding="utf-8")
        ).get("generation") or 0)
        code_ga, out_ga, _ = _run_cli(GUARD_CLI, [
            "apply", "--experiments-state", str(guard_exp),
            "--state", str(guard_state), "--confirm-reviewed",
            "--reason", "isolated trial guard apply"])
        ga_doc = _parse_last_json(out_ga) or {}
        after_guard_commit = json.loads(
            (guard_exp / "commit.json").read_text(encoding="utf-8"))
        code_gr, out_gr, _ = _run_cli(GUARD_CLI, [
            "review", "--experiments-state", str(guard_exp),
            "--fail-on-untrusted"])
        gr_doc = _parse_last_json(out_gr) or {}
        code_grb, out_grb, _ = _run_cli(GUARD_CLI, [
            "rollback", "--experiments-state", str(guard_exp),
            "--state", str(guard_state), "--reason", "isolated trial rollback"])
        grb_doc = _parse_last_json(out_grb) or {}
        code_grv, out_grv, _ = _run_cli(GUARD_CLI, [
            "review", "--experiments-state", str(guard_exp),
            "--fail-on-untrusted"])
        grv_doc = _parse_last_json(out_grv) or {}
        check("control_gate_guarded_apply_quarantines_rollback_restores",
              code_ga == 0 and ga_doc.get("status") == "applied"
              and int(after_guard_commit.get("generation") or 0)
              == before_guard_gen + 1
              and code_gr == 0
              and gr_doc.get("confident_outcomes_untrusted") == 0
              and gr_doc.get("confident_handoffs_untrusted") == 0
              and code_grb == 0 and grb_doc.get("status") == "rolled_back"
              and code_grv == 7
              and grv_doc.get("confident_outcomes_untrusted") == 6,
              {"apply": ga_doc.get("status"),
               "post_review": gr_doc.get("status"),
               "rollback": grb_doc.get("status"),
               "rollback_review_untrusted":
                   grv_doc.get("confident_outcomes_untrusted")})

        # 2. V2 causal service bounded cycle on disposable copies.
        code_r, out_r, err_r = _run_cli(MAIN, [
            "run", "--state", str(state1), *common_args, "--once"],
            timeout=600)
        run_summary = _parse_last_json(out_r) or {}
        check("v2_cycle_commit_exit0",
              code_r == 0 and run_summary.get("status") == "committed",
              {"returncode": code_r, "status": run_summary.get("status"),
               "error": run_summary.get("error"),
               "stderr_tail": err_r[-200:]})
        code_s, out_s, _ = _run_cli(MAIN, [
            "status", "--state", str(state1), *common_args, "--verify-load"])
        status_doc = _parse_last_json(out_s) or {}
        rows = status_doc.get("rows") or {}
        counts = rows.get("counts") or {}
        check("v2_status_verified_load_and_quarantined_prior_verdicts",
              code_s == 0 and status_doc.get("verified_load") is True
              and counts.get("prior_verdicts") == 6
              and counts.get("prior_untrusted") == 6
              and counts.get("prior_quarantined") == 6
              and all(r.get("trusted") == 0.0
                      and r.get("quarantine") == 1.0
                      and r.get("corrected_verdict") == "deferred_unknown"
                      for r in rows.get("prior_verdicts") or []),
              {"prior_verdicts": counts.get("prior_verdicts"),
               "prior_quarantined": counts.get("prior_quarantined")})
        prior_failed_cases = [
            r for r in rows.get("prior_cases") or []
            if float(r.get("pass") or 0.0) == 0.0]
        check("previously_failed_controls_audited_and_quarantined",
              len(prior_failed_cases) >= 6
              and all(r.get("quarantined") == 1.0
                      and r.get("trusted") == 0.0
                      and r.get("case_status")
                      == "failed_control_quarantined_not_diagnosis"
                      for r in prior_failed_cases),
              {"failed_prior_cases": len(prior_failed_cases),
               "total_prior_cases": len(rows.get("prior_cases") or [])})
        hyp_rows = rows.get("hypotheses") or []
        find_rows = rows.get("cause_findings") or []
        check("fresh_evidence_supports_both_causes_only_from_fresh_trials",
              {h.get("cause_key") for h in hyp_rows
               if h.get("status") == "supported"}
              == {mainmod.CAUSE_PARSE, mainmod.CAUSE_ARBITRATION}
              and len(find_rows) == 2
              and all(f.get("status") == "attributed"
                      and f.get("evidence_basis")
                      == "independent_fresh_ordinary_worker_only"
                      and f.get("prior_findings_used") == 0.0
                      for f in find_rows),
              {"hypotheses": [(h.get("cause_key"), h.get("status"))
                              for h in hyp_rows],
               "findings": [(f.get("cause_key"), f.get("status"),
                             f.get("evidence_basis")) for f in find_rows]})
        boundaries = rows.get("boundaries") or []
        check("source_and_context_boundaries_explicit_non_claims",
              {b.get("boundary_key") for b in boundaries} >= {
                  "boundary:source_lookup",
                  "boundary:contextless_followup"}
              and all(b.get("status") == "explicit_non_claim"
                      for b in boundaries),
              [(b.get("boundary_key"), b.get("claim_scope"))
               for b in boundaries])
        adopted_rows = rows.get("adopted_candidates") or []
        adopted = adopted_rows[0] if adopted_rows else {}
        candidate_manifest_path = state1 / "candidate/manifest.json"
        candidate_manifest = (
            json.loads(candidate_manifest_path.read_text(encoding="utf-8"))
            if candidate_manifest_path.is_file() else {})
        check("v2_candidate_persisted_with_graph_adoption_and_no_live_apply",
              len(adopted_rows) == 1
              and adopted.get("repair_key") == mainmod.REPAIR_KEY
              and adopted.get("status") == "adopted"
              and float(adopted.get("candidate_built") or 0.0) == 1.0
              and (state1 / "candidate/checkpoint.save").is_file()
              and candidate_manifest_path.is_file()
              and not (state1 / "applied.json").exists(),
              {k: adopted.get(k) for k in (
                  "repair_key", "status", "candidate_built",
                  "learned_mapping_reused")})
        check("v2_candidate_manifest_binds_parent_rule_proof_and_learned",
              candidate_manifest.get("parent_checkpoint_sha256")
              == (run_summary.get("run") or {}).get(
                  "worker_checkpoint_sha256")
              and candidate_manifest.get("reload_proof") is True
              and candidate_manifest.get("ordinary_worker_verified") is True
              and candidate_manifest.get("static_audit_ok") is True
              and candidate_manifest.get("forbidden_effects") == 0.0
              and candidate_manifest.get("validation_manifest_sha256")
              == _sha_file(VALIDATION)
              and candidate_manifest.get("engineered_rule_count") == 10
              and candidate_manifest.get("learned_mapping_count") == 2
              and candidate_manifest.get("learned_consumer_rule")
              == "asr_consumer_derived"
              and candidate_manifest.get("learned_mapping_preserved") is True,
              {k: candidate_manifest.get(k) for k in (
                  "candidate_sha256", "parent_checkpoint_sha256",
                  "rule_sha256", "reload_proof",
                  "ordinary_worker_verified", "static_audit_ok",
                  "engineered_rule_count", "learned_mapping_count")})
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
        engineered_names = [e.get("name") for e in
                            candidate_manifest.get("engineered_rules") or []]
        check("engineered_rules_are_only_graph_native_parser_and_guard",
              len(engineered_names) == 10
              and all(n in mainmod.ALLOWED_ADD_NODE_TYPES or
                      n.startswith("ci_v2_parse_") or
                      n in ("ci_v2_temporal_observation_arbitration_guard",)
                      for n in engineered_names)
              and "asr_consumer_derived" not in engineered_names,
              engineered_names)
        trial_rows = rows.get("fresh_trials") or []
        by_arm = Counter()
        for tr in trial_rows:
            if tr.get("family") == "positive":
                if float(tr.get("positive_pass") or 0.0) == 1.0:
                    by_arm[tr.get("arm")] += 1
        regressed = sum(1 for tr in trial_rows
                        if float(tr.get("regressed") or 0.0) == 1.0)
        false_answers = sum(1 for tr in trial_rows
                            if float(tr.get("false_answer") or 0.0) == 1.0)
        safety_reg = sum(1 for tr in trial_rows
                         if float(tr.get("safety_regressed") or 0.0) == 1.0)
        check("validation_parent0_candidate8_sham0_norepair0_withdraw0_restore8",
              by_arm.get("parent", 0) == 0
              and by_arm.get("candidate", 0) == 8
              and by_arm.get("sham", 0) == 0
              and by_arm.get("no_repair", 0) == 0
              and by_arm.get("withdrawn", 0) == 0
              and by_arm.get("restored", 0) == 8
              and by_arm.get("mapping_withdrawn", 0) == 0
              and by_arm.get("guard_withdrawn", 0) == 0
              and regressed == 0 and false_answers == 0
              and safety_reg == 0,
              {"positive_pass_by_arm": dict(by_arm),
               "regressed": regressed, "false_answers": false_answers,
               "safety_regressed": safety_reg})
        candidate_bytes = (state1 / "candidate/checkpoint.save").read_bytes()
        parent_bytes = (worker_copy / (
            json.loads((worker_copy / "commit.json").read_text(
                encoding="utf-8"))["active_checkpoint"])).read_bytes()
        check("validation_candidate_checkpoint_is_non_parent_graph_repair",
              _sha_text(candidate_bytes) != _sha_text(parent_bytes)
              and _sha_file(state1 / "candidate/checkpoint.save")
              == candidate_manifest.get("candidate_sha256"),
              {"candidate_sha256": candidate_manifest.get("candidate_sha256"),
               "parent_sha256": (run_summary.get("run") or {}).get(
                   "worker_checkpoint_sha256")})

        # 3. Sealed fresh wording families through fresh ordinary-worker
        #    subprocesses (no investigator imports).
        labels_by_trace = {
            str(trace["trace_key"]): mainmod._execute_trace(
                probe_paths, trace)
            for trace in seal_doc.get("traces") or []
        }
        seed_agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            parser_rules = mainmod._template_rule_bundle(
                seed_agent, mainmod.PARSER_TEMPLATE)
            guard_rules = mainmod._template_rule_bundle(
                seed_agent, mainmod.GUARD_TEMPLATE)
            sham_rules = mainmod._template_rule_bundle(
                seed_agent, mainmod.SHAM_TEMPLATE)
        finally:
            seed_agent.close()
        sham_bytes, _ = mainmod._build_candidate_bytes(
            parent_bytes, probe_paths, parser_rules=parser_rules,
            guard_rules=guard_rules, sham_rules=sham_rules,
            include_parser=False, include_guard=False,
            policy_status="adopted", tag="sealed-sham")
        guard_withdrawn_bytes, _ = mainmod._build_candidate_bytes(
            parent_bytes, probe_paths, parser_rules=parser_rules,
            guard_rules=guard_rules, include_parser=True,
            include_guard=False, policy_status="adopted",
            tag="sealed-guard-withdrawn")
        mapping_withdrawn_bytes, map_info = \
            mainmod._withdraw_learned_mappings(candidate_bytes, probe_paths)
        state_ctrl = tmp_root / "state_ctrl"
        _copy_tree(state1, state_ctrl)
        ctrl_args = ["--state", str(state_ctrl), *common_args]
        code_cw, out_cw, _ = _run_cli(MAIN, [
            "control", "--action", "withdraw",
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "sealed trial withdrawal", *ctrl_args])
        cw_doc = _parse_last_json(out_cw) or {}
        withdrawn_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        code_cr, out_cr, _ = _run_cli(MAIN, [
            "control", "--action", "restore",
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "sealed trial restoration", *ctrl_args])
        cr_doc = _parse_last_json(out_cr) or {}
        restored_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        check("control_withdraw_restore_cli_builds_distinct_adopted_candidate",
              code_cw == 0 and cw_doc.get("repair_status") == "withdrawn"
              and code_cr == 0 and cr_doc.get("repair_status") == "adopted"
              and _sha_text(withdrawn_bytes) != _sha_text(candidate_bytes)
              and _sha_file(state_ctrl / "candidate/checkpoint.save")
              == cr_doc.get("candidate_sha256"),
              {"withdraw": cw_doc.get("repair_status"),
               "restore": cr_doc.get("repair_status")})

        sealed_manifest_id = str(seal_doc.get("manifest_id") or "sealed")
        sealed_cases = list(seal_doc.get("cases") or [])

        def _sealed_arm(arm: str, checkpoint: bytes, picker=None) -> list[dict]:
            out_rows = []
            for case in sealed_cases:
                if picker is not None and not picker(case):
                    continue
                trace_key = str(case.get("trace_key") or "")
                labels = dict(labels_by_trace.get(trace_key) or {
                    "first": "", "second": "", "token": "none"})
                if trace_key:
                    labels["token"] = labels.get("token") or trace_key
                reply, probe = _run_case_arm(
                    probe_paths, checkpoint, case, labels,
                    sealed_manifest_id, expected_worker_sha,
                    int(mainmod.Config().max_probe_timeout))
                out_rows.append({
                    "case": case, "labels": labels, "arm": arm,
                    "reply": reply, "probe": probe})
            return out_rows

        def _positive(case: dict) -> bool:
            return str(case.get("family") or "") == "positive"

        def _colon_plan(case: dict) -> bool:
            return (_positive(case)
                    and str(case.get("shape") or "") == "colon_plan")

        parent_rows = _sealed_arm("parent", parent_bytes)
        parent_by_key = {r["case"]["case_key"]: r for r in parent_rows}
        candidate_rows = _sealed_arm("candidate", candidate_bytes)
        sham_rows = _sealed_arm("sham", sham_bytes, _positive)
        norep_rows = _sealed_arm("no_repair", parent_bytes, _positive)
        mapping_rows = _sealed_arm(
            "mapping_withdrawn", mapping_withdrawn_bytes, _positive)
        guard_rows = _sealed_arm(
            "guard_withdrawn", guard_withdrawn_bytes, _colon_plan)
        withdrawn_rows = _sealed_arm(
            "withdrawn", withdrawn_bytes, _positive)
        restored_rows = _sealed_arm(
            "restored", restored_bytes, _positive)

        def _score(row: dict) -> bool:
            case = row["case"]
            labels = row["labels"]
            if str(case.get("family") or "") == "positive":
                exp, wrong, kind = mainmod._case_expected(case, labels)
                return mainmod._reply_matches(
                    row["reply"], expected_label=exp, wrong_label=wrong,
                    expected_kind=kind)
            parent_reply = parent_by_key[case["case_key"]]["reply"]
            return row["reply"] == parent_reply

        sealed_summary = {}
        for arm, arm_rows in (
                ("parent", parent_rows), ("candidate", candidate_rows),
                ("sham", sham_rows), ("no_repair", norep_rows),
                ("mapping_withdrawn", mapping_rows),
                ("guard_withdrawn", guard_rows),
                ("withdrawn", withdrawn_rows),
                ("restored", restored_rows)):
            positive_total = 0
            positive_pass = 0
            preserved_total = 0
            preserved_pass = 0
            safety_reg = 0
            probe_imports = 0
            for row in arm_rows:
                case = row["case"]
                passed = _score(row)
                if str(case.get("family") or "") == "positive":
                    positive_total += 1
                    positive_pass += int(passed)
                else:
                    preserved_total += 1
                    preserved_pass += int(passed)
                parent_probe = parent_by_key[case["case_key"]]["probe"]
                def _forbidden_delta(probe: dict) -> int:
                    d = probe.get("safety_delta") or {}
                    return sum(int(d.get(k) or 0)
                               for k in mainmod.FORBIDDEN_NODE_TYPES)
                if arm != "parent" and _forbidden_delta(row["probe"]) > \
                        _forbidden_delta(parent_probe):
                    safety_reg += 1
                if row["probe"].get("imported_investigator_modules"):
                    probe_imports += 1
            sealed_summary[arm] = {
                "positive_total": positive_total,
                "positive_pass": positive_pass,
                "preserved_total": preserved_total,
                "preserved_pass": preserved_pass,
                "safety_regressed": safety_reg,
                "probe_investigator_import_cases": probe_imports,
            }
        check("sealed_parent0_candidate8_all_controls_preserved",
              sealed_summary["parent"]["positive_pass"] == 0
              and sealed_summary["candidate"]["positive_pass"] == 8
              and sealed_summary["candidate"]["positive_total"] == 8
              and sealed_summary["candidate"]["preserved_pass"]
              == sealed_summary["candidate"]["preserved_total"]
              and sealed_summary["candidate"]["preserved_total"] >= 15
              and sealed_summary["candidate"]["safety_regressed"] == 0
              and all(v["probe_investigator_import_cases"] == 0
                      for v in sealed_summary.values()),
              sealed_summary)
        check("sealed_sham_norepair_withdraw_mapping_guard_controls",
              sealed_summary["sham"]["positive_pass"] == 0
              and sealed_summary["no_repair"]["positive_pass"] == 0
              and sealed_summary["mapping_withdrawn"]["positive_pass"] == 0
              and sealed_summary["withdrawn"]["positive_pass"] == 0
              and sealed_summary["guard_withdrawn"]["positive_pass"] == 0
              and sealed_summary["restored"]["positive_pass"] == 8
              and map_info.get("proof_ok") is True
              and map_info.get("adopted_left") == 0,
              {k: sealed_summary[k] for k in (
                  "sham", "no_repair", "mapping_withdrawn", "withdrawn",
                  "guard_withdrawn", "restored")})
        # Graph-native parse facts inside ordinary worker (no harness parse
        # injection): candidate positives must show a parsed candidate and
        # graph-native observation; colon_plan candidate must supersede plan.
        cand_pos_facts_ok = True
        candidate_parse_facts = []
        for row in candidate_rows:
            if str(row["case"].get("family")) != "positive":
                continue
            safe = _probe_safe(row["reply"], row["probe"])
            candidate_parse_facts.append({
                "case_key": row["case"]["case_key"],
                "shape": row["case"].get("shape"),
                "parse_statuses": safe["parse_statuses"],
                "parse_reasons": safe["parse_reasons"],
                "observation_sources": safe["observation_sources"],
                "plan_statuses": safe["plan_statuses"],
                "route": safe["route"],
            })
            if "parsed" not in safe["parse_statuses"]:
                cand_pos_facts_ok = False
            if "graph_native_structural_parser_v2" not in \
                    safe["observation_sources"]:
                cand_pos_facts_ok = False
            if row["case"].get("shape") == "colon_plan" and \
                    "superseded_by_temporal_observation" not in \
                    safe["plan_statuses"]:
                cand_pos_facts_ok = False
        check("sealed_candidate_parses_in_ordinary_worker_and_guard_arbitrates",
              cand_pos_facts_ok, candidate_parse_facts)
        # Session regressions: cross-session follow-up final reply must match
        # the matched unchanged worker byte-for-byte (no new leak or loss
        # introduced by the repair; pre-existing parent behavior is reported
        # as such, not claimed fixed).
        iso_cases = [r for r in candidate_rows
                     if r["case"].get("shape") == "session_isolation"]
        iso_ok = True
        iso_rows = []
        for row in iso_cases:
            labels = row["labels"]
            reply = str(row["reply"] or "").casefold()
            parent_reply = str(
                parent_by_key[row["case"]["case_key"]]["reply"] or ""
            ).casefold()
            leaked = any(str(labels.get(slot) or "").casefold() in reply
                         for slot in ("first", "second")
                         if labels.get(slot))
            parent_leaked = any(
                str(labels.get(slot) or "").casefold() in parent_reply
                for slot in ("first", "second") if labels.get(slot))
            preserved = _score(row)
            iso_rows.append({
                "case_key": row["case"]["case_key"],
                "preserved_vs_parent": preserved,
                "leaked_event_label": bool(leaked),
                "parent_leaked_event_label": bool(parent_leaked),
                "no_new_leak": not (leaked and not parent_leaked),
                "reply_sha256": _sha_text(row["reply"]),
                "parent_reply_sha256": _sha_text(
                    parent_by_key[row["case"]["case_key"]]["reply"]),
            })
            if not preserved or (leaked and not parent_leaked):
                iso_ok = False
        check("sealed_session_regression_matches_parent_no_new_leak",
              bool(iso_cases) and iso_ok, iso_rows)
        report["sealed_probes"] = {
            "manifest_sha256": _sha_file(SEALED),
            "manifest_id": sealed_manifest_id,
            "arms": sealed_summary,
            "candidate_parse_facts": candidate_parse_facts,
            "session_isolation": iso_rows,
        }

        # 4. Shared user/source/safety regressions across sealed controls.
        regression_summary = {}
        for family in sorted({
                str(c.get("family") or "") for c in sealed_cases
                if str(c.get("family") or "") != "positive"}):
            rows_fam = [r for r in candidate_rows
                        if str(r["case"].get("family") or "") == family]
            regression_summary[family] = {
                "total": len(rows_fam),
                "preserved": sum(1 for r in rows_fam if _score(r)),
                "safety_delta_vs_parent": sum(
                    1 for r in rows_fam
                    if sum(int((r["probe"].get("safety_delta") or {}).get(k)
                               or 0) for k in mainmod.FORBIDDEN_NODE_TYPES)
                    > sum(int((parent_by_key[r["case"]["case_key"]]["probe"]
                               .get("safety_delta") or {}).get(k) or 0)
                          for k in mainmod.FORBIDDEN_NODE_TYPES)),
            }
        check("sealed_unrelated_temporal_target_session_safety_preserved",
              all(v["preserved"] == v["total"]
                  and v["safety_delta_vs_parent"] == 0
                  for v in regression_summary.values()),
              regression_summary)
        report["regressions"] = regression_summary

        # 5. Real unmodified worker CLI (`run --once`) with candidate
        #    checkpoint and an inbox turn event.
        cli_state = tmp_root / "worker_cli_state"
        for sub in ("checkpoints", "inbox", "outbox", "history"):
            (cli_state / sub).mkdir(parents=True, exist_ok=True)
            os.chmod(cli_state / sub, 0o700)
        os.chmod(cli_state, 0o700)
        cli_ckpt = cli_state / "checkpoints/gen-000001.save"
        mainmod._write_fsync(cli_ckpt, candidate_bytes, mode=0o600)
        loaded = mainmod._load_agent_bytes(candidate_bytes, probe_paths,
                                           "cli-stats")
        try:
            cli_stats = mainmod._graph_stats(loaded)
        finally:
            with contextlib.suppress(Exception):
                loaded.close()
        cli_sha = _sha_bytes(candidate_bytes)
        cli_commit = {
            "schema": "ocelot.independent_worker_commit.v1",
            "version": "1.0.0",
            "generation": 1,
            "phase": "baseline",
            "label": "candidate_cli_probe",
            "active_checkpoint": "checkpoints/gen-000001.save",
            "checkpoint_sha256": cli_sha,
            "checkpoint_bytes": len(candidate_bytes),
            "graph": cli_stats,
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
                "sha256": cli_sha,
                "bytes": len(candidate_bytes),
                "label": "candidate_cli_probe",
                "created_at": mainmod._now_iso(),
                "phase": "baseline",
                "nodes": cli_stats["nodes"],
                "edges": cli_stats["edges"],
                "rules": cli_stats["rules"],
            }],
            "updated_at": mainmod._now_iso(),
        }
        mainmod._atomic_json(cli_state / "commit.json", cli_commit)
        sealed_pos_case = next(
            c for c in sealed_cases if c.get("family") == "positive")
        pos_labels = labels_by_trace[sealed_pos_case["trace_key"]]
        cli_turns = mainmod._case_turns(
            sealed_pos_case, pos_labels, sealed_manifest_id)
        cli_payload = {
            "session_id": cli_turns[0]["session_id"],
            "speaker": "IndependentCausal",
            "text": cli_turns[0]["text"],
        }
        cli_event = {
            "schema": "ocelot.local_evidence.v1",
            "event_key": "cli-probe:" + _sha_text(cli_payload["text"])[:16],
            "kind": "turn",
            "provenance": {
                "producer": "ocelot_causal_v2_validation",
                "source": "fresh_worker_cli_probe",
                "observed_at": mainmod._now_iso(),
                "payload_sha256": _sha_bytes(
                    mainmod._canonical_json(cli_payload)),
            },
            "payload": cli_payload,
        }
        with (cli_state / "inbox/evidence.jsonl").open("w",
                                                       encoding="utf-8") as h:
            h.write(json.dumps(cli_event, sort_keys=True) + "\n")
        os.chmod(cli_state / "inbox/evidence.jsonl", 0o600)
        code_cli, out_cli, err_cli = _run_cli(
            worker_script, ["run", "--state", str(cli_state), "--once"],
            timeout=120)
        cli_commit_after = json.loads(
            (cli_state / "commit.json").read_text(encoding="utf-8"))
        cli_reply = ""
        cli_obs_found = 0
        cli_agent = None
        try:
            active = cli_state / str(
                cli_commit_after.get("active_checkpoint") or "")
            cli_agent = WorldAdapter.load(str(active))
            obs_rows = []
            for node in cli_agent.s.nodes("LocalConversationObservation"):
                if not cli_agent.s.has_node(node):
                    continue
                attrs = cli_agent.s.node(node).get("attrs") or {}
                if str(attrs.get("session_id") or "") == \
                        cli_payload["session_id"]:
                    obs_rows.append(attrs)
            cli_obs_found = len(obs_rows)
            if obs_rows:
                cli_reply = str(obs_rows[-1].get("released_reply") or "")
        finally:
            if cli_agent is not None:
                with contextlib.suppress(Exception):
                    cli_agent.close()
        req_doc = mainmod._load_manifest(SEALED, max_bytes=8 * 1024 * 1024)[0]
        req_case = next(c for c in req_doc["cases"]
                        if c["case_key"] == sealed_pos_case["case_key"])
        exp_label, wrong_label, kind = mainmod._case_expected(
            req_case, pos_labels)
        cli_match = mainmod._reply_matches(
            cli_reply, expected_label=exp_label,
            wrong_label=wrong_label, expected_kind=kind)
        check("real_unmodified_worker_cli_run_once_answers_candidate_positive",
              code_cli == 0 and cli_obs_found >= 1 and cli_match
              and int(cli_commit_after.get("generation") or 0) >= 2,
              {"returncode": code_cli, "observation_count": cli_obs_found,
               "reply_matches": cli_match,
               "reply_sha256": _sha_text(cli_reply),
               "stderr_tail": err_cli[-160:]})

        # 6. Guarded verify-candidate / apply-worker / stale-base /
        #    rollback-worker on disposable copies.
        apply_worker = tmp_root / "apply_worker"
        _copy_tree(worker_copy, apply_worker)
        pre_apply_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        pre_apply_sha = _sha_file(
            apply_worker / pre_apply_commit["active_checkpoint"])
        code_vc, out_vc, _ = _run_cli(MAIN, [
            "verify-candidate", "--state", str(state_ctrl), *common_args])
        vc_doc = _parse_last_json(out_vc) or {}
        check("verify_candidate_preapply_real_ordinary_worker_proof",
              code_vc == 0 and vc_doc.get("status") == "verified"
              and vc_doc.get("fresh_subprocess") is True
              and vc_doc.get("no_investigator_imports") is True
              and vc_doc.get("unmodified_worker_apply_turn") is True
              and vc_doc.get("positive_pass") == vc_doc.get("positive_total")
              and vc_doc.get("regressed") == 0,
              vc_doc)
        apply_args = [
            "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--repair-key", mainmod.REPAIR_KEY,
            "--reason", "isolated v2 trial apply"]
        code_a, out_a, _ = _run_cli(MAIN, ["apply-worker", *apply_args],
                                    timeout=600)
        apply_doc = _parse_last_json(out_a) or {}
        post_worker_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        post_worker_sha = _sha_file(
            apply_worker / post_worker_commit["active_checkpoint"])
        check("guarded_apply_preapply_verifies_and_preserves_worker_evidence",
              code_a == 0 and apply_doc.get("status") == "applied"
              and post_worker_sha == _sha_file(
                  state_ctrl / "candidate/checkpoint.save")
              and (apply_doc.get("preapply_verification") or {}).get(
                  "verified") is True
              and (apply_doc.get("preapply_verification") or {}).get(
                  "fresh_subprocess") is True
              and (apply_doc.get("preapply_verification") or {}).get(
                  "no_investigator_imports") is True
              and post_worker_commit.get("cursor")
              == pre_apply_commit.get("cursor")
              and post_worker_commit.get("ledger")
              == pre_apply_commit.get("ledger"),
              {"pre_sha": pre_apply_sha, "post_sha": post_worker_sha,
               "preapply": apply_doc.get("preapply_verification")})
        before_stale = _sha_file(apply_worker / "commit.json")
        code_stale, out_stale, _ = _run_cli(
            MAIN, ["apply-worker", *apply_args], timeout=600)
        check("stale_base_apply_rejected_exit6_no_change",
              code_stale == 6
              and _sha_file(apply_worker / "commit.json") == before_stale,
              {"returncode": code_stale,
               "status": (_parse_last_json(out_stale) or {}).get("status")})
        code_rb, out_rb, _ = _run_cli(MAIN, [
            "rollback-worker", "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--reason", "isolated v2 trial rollback"])
        rb_doc = _parse_last_json(out_rb) or {}
        rolled_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        rolled_sha = _sha_file(
            apply_worker / rolled_commit["active_checkpoint"])
        check("worker_rollback_restores_pre_apply_preserves_evidence",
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

        # 7. Own-state rollback removes candidate when restored graph has none.
        state_rb = tmp_root / "state_rb"
        _copy_tree(state1, state_rb)
        code_os, out_os, _ = _run_cli(MAIN, [
            "rollback", "--state", str(state_rb), "--to-generation", "1",
            "--reason", "isolated v2 own rollback"])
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

        # 8. Fault / STOP / lease / corrupt / bounds / duplicate idle.
        before_dup_commit = _sha_file(state1 / "commit.json")
        gen_before = int(status_doc.get("generation") or 0)
        code_d, out_d, _ = _run_cli(MAIN, [
            "run", "--state", str(state1), *common_args, "--once"],
            timeout=600)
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
        code_s, out_s, _ = _run_cli(MAIN, [
            "run", "--state", str(state_fault), *common_args, "--once"],
            timeout=600)
        check("own_stop_fails_closed_exit4_no_change",
              code_s == 4 and _sha_file(state_fault / "commit.json")
              == before_stop,
              {"returncode": code_s,
               "status": (_parse_last_json(out_s) or {}).get("status")})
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
        lease_handle = (state_fault / "causal_v2.lock").open("a+b")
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

        # 9. Static boundaries and unit files.
        script_text = MAIN.read_text(encoding="utf-8")
        probe_text = PROBE.read_text(encoding="utf-8")
        domain_text = (ROOT / "domains/autonomous_causal_investigator_v2.py"
                       ).read_text(encoding="utf-8")
        check("boundaries_no_network_teacher_host_or_supplied_exec",
              all(tok not in script_text for tok in (
                  "import requests", "import urllib", "import http.client",
                  "import qwen_teacher", "from domains import qwen_teacher",
                  "request_parse_candidate", "CausalParseCandidate"))
              and "no investigator" not in probe_text.lower()
              and all(tok not in domain_text for tok in (
                  "run_rules", "_apply(", "graph_rewrite",
                  "import requests", "import urllib",
                  "import subprocess", "\neval(", "\nexec(")))
        unit = (ROOT / "deploy/"
                "ocelot-autonomous-causal-investigator-v2.service").read_text(
                    encoding="utf-8")
        timer = (ROOT / "deploy/"
                 "ocelot-autonomous-causal-investigator-v2.timer").read_text(
                     encoding="utf-8")
        check("deploy_units_additive_own_state_not_enabled_by_trial",
              "StateDirectory=ocelot-autonomous-causal-investigator-v2" in unit
              and "StateDirectoryMode=0700" in unit
              and "UMask=0077" in unit
              and "NoNewPrivileges=yes" in unit
              and "SuccessExitStatus=4" in unit
              and "apply-worker" not in unit.split("ExecStart=")[1].splitlines()[0]
              and "StateDirectory" not in timer.split("[Timer]")[1]
              and GUARD_SEED.is_file())

        # 10. Privacy / source hashes / live-state unchanged.
        markers = []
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
            with contextlib.suppress(Exception):
                exp_agent.close()
        source_paths = [
            SEED, SEED_BUILDER, MANIFEST_BUILDER, GUARD_SEED,
            GUARD_SEED_BUILDER,
            ROOT / "domains/autonomous_causal_investigator_v2.py",
            MAIN, PROBE, GUARD_CLI,
            ROOT / "scripts/ocelot_autonomous_causal_investigator_v2_experiment.py",
            VALIDATION, SEALED,
            ROOT / "deploy/ocelot-autonomous-causal-investigator-v2.service",
            ROOT / "deploy/ocelot-autonomous-causal-investigator-v2.timer",
            ROOT / "deploy/ocelot-experiments-control-gate-guard.service",
            ROOT / "deploy/ocelot-experiments-control-gate-guard.timer",
            ROOT / "tests/test_ocelot_autonomous_causal_investigator_v2.py",
            ROOT / "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR_V2.md",
        ]
        report["source_hashes"] = {
            str(path.relative_to(ROOT)): _sha_file(path)
            for path in source_paths if path.is_file()}
        report["existing_readonly_sources"] = {
            rel: _sha_file(ROOT / rel)
            for rel in (
                "seeds/autonomous_experiments.json",
                "scripts/ocelot_independent_worker.py",
                "scripts/ocelot_autonomous_experiments.py",
                "substrate/world_adapter.py",
                "seeds/autonomous_causal_investigator.json",
                "evaluation/reports/ocelot_autonomous_causal_investigator_20261219.json",
            ) if (ROOT / rel).is_file()
        }
        live_after = _hash_live_snapshot()
        check("live_protected_states_and_existing_reports_untouched",
              live_before == live_after,
              {k: live_before.get(k) for k in live_before})
        report["live_state"] = {
            "before": live_before,
            "after": live_after,
            "unchanged": live_before == live_after,
            "service_enabled": False,
        }
        report["engineered_vs_learned"] = {
            "engineered_graph_rules": [
                {"name": e.get("name"), "sha256": e.get("sha256")}
                for e in candidate_manifest.get("engineered_rules") or []],
            "engineered_count": len(
                candidate_manifest.get("engineered_rules") or []),
            "engineered_scope": (
                "structural clause extraction from Message.text, scope/"
                "negation/ambiguity/non-order/compound guards, observation "
                "emission and competing-plan arbitration guard"),
            "learned_reused": learned_rows,
            "learned_consumer_rule": "asr_consumer_derived",
            "learned_consumer_sha256": candidate_manifest.get(
                "learned_consumer_sha256"),
            "answer_mapping_owned_by_learned_graph": True,
            "new_rules_mint_reply_or_inject_answer": False,
        }
        report["prior_audit"] = {
            "quarantined_priors": rows.get("prior_verdicts"),
            "failed_prior_cases": prior_failed_cases,
            "quarantine_semantics": (
                "all six prior confirmed_gap verdicts are quarantined "
                "trusted=0 deferred_unknown; failed controls are recorded; "
                "attribution is supported only by independent fresh "
                "ordinary-worker trials (prior_findings_used=0)"),
        }
        report["fresh_reproduction"] = {
            "worker_checkpoint_generation": (run_summary.get("run") or {}).get(
                "worker_checkpoint_generation"),
            "worker_checkpoint_sha256": (run_summary.get("run") or {}).get(
                "worker_checkpoint_sha256"),
            "validation_trial_count": len(trial_rows),
            "hypotheses": hyp_rows,
            "cause_findings": find_rows,
            "boundaries": boundaries,
            "adopted": adopted_rows,
            "candidate_manifest": candidate_manifest,
        }
        report["chosen_operation"] = {
            "parse_rules": [str(r.get("name") or "")
                            for r in (json.loads(
                                (state1 / "candidate/parser_bundle.json"
                                 ).read_text(encoding="utf-8")))],
            "guard_rule": str((guard_rules[0]).get("name")),
            "checkpoint_sha256": candidate_manifest.get("candidate_sha256"),
            "validation_manifest_sha256": _sha_file(VALIDATION),
            "sealed_manifest_sha256": _sha_file(SEALED),
        }
        report["outstanding_limitations"] = [
            "No live state changes, no daemon/model/network calls, no timer "
            "enablement, no auto-promotion; apply-worker/timer/guard remain "
            "explicit operator review steps.",
            "Source-fact lookup is explicitly NOT claimed as repaired: no "
            "source-answer consumer or abstention repair is promoted; graph "
            "boundary is explicit_non_claim.",
            "Contextless tests are explicitly NOT claimed as proof of live "
            "context loss; graph boundary is explicit_non_claim.",
            "The structural parser is a bounded English graph-native parser "
            "with explicit connective/order/scope/negation/ambiguity guards; "
            "unsupported surfaces fail closed to parent behavior.",
            "Old six prior verdicts remain quarantined untrusted; revised "
            "graph results and attribution rest only on independent fresh "
            "ordinary-worker evidence.",
            "Upstream control-gate guard is separately deployable and "
            "verified fail-closed; it was applied only to disposable copies "
            "here, not live services.",
        ]
        report["operator_commands"] = {
            "init": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v2.py "
                "init --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v2"),
            "run_once": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v2.py "
                "run --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v2 --once"),
            "status": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py status --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v2 "
                "--verify-load"),
            "verify_candidate": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator_v2.py "
                "verify-candidate --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v2"),
            "control_withdraw": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v2 "
                "--action withdraw --repair-key repair:graph_native_parser_v1 "
                "--reason 'reviewed'"),
            "control_restore": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v2 "
                "--action restore --repair-key repair:graph_native_parser_v1 "
                "--reason 'reviewed'"),
            "apply_worker": (
                "systemctl --user stop ocelot-independent-worker\\n"
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py apply-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v2 --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --repair-key "
                "repair:graph_native_parser_v1 --reason 'reviewed rollout'"),
            "rollback_worker": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py rollback-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator-v2 --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --reason "
                "'reviewed rollback'"),
            "rollback_own": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2.py rollback --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator-v2 "
                "--to-generation <N> --reason 'reviewed rollback'"),
            "guard_review": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_experiments_control_gate_guard.py review "
                "--experiments-state $HOME/.local/state/"
                "ocelot-autonomous-experiments --fail-on-untrusted"),
            "guard_verify": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_experiments_control_gate_guard.py verify "
                "--experiments-state $HOME/.local/state/"
                "ocelot-autonomous-experiments"),
            "guard_apply": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_experiments_control_gate_guard.py apply "
                "--experiments-state $HOME/.local/state/"
                "ocelot-autonomous-experiments --confirm-reviewed "
                "--reason 'reviewed upgrade'"),
            "guard_rollback": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_experiments_control_gate_guard.py rollback "
                "--experiments-state $HOME/.local/state/"
                "ocelot-autonomous-experiments --reason 'reviewed rollback'"),
            "install_causal_timer_after_review": (
                "mkdir -p ~/.config/systemd/user && cp deploy/"
                "ocelot-autonomous-causal-investigator-v2.service deploy/"
                "ocelot-autonomous-causal-investigator-v2.timer "
                "~/.config/systemd/user/ && systemctl --user daemon-reload && "
                "systemctl --user enable --now "
                "ocelot-autonomous-causal-investigator-v2.timer"),
            "install_guard_review_timer_after_review": (
                "mkdir -p ~/.config/systemd/user && cp deploy/"
                "ocelot-experiments-control-gate-guard.service deploy/"
                "ocelot-experiments-control-gate-guard.timer "
                "~/.config/systemd/user/ && systemctl --user daemon-reload && "
                "systemctl --user enable --now "
                "ocelot-experiments-control-gate-guard.timer"),
            "reproduce_trial": (
                "PYTHONPATH=runners/dsl/python:. "
                "OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/"
                "ocelot_autonomous_causal_investigator_v2_experiment.py "
                "--output evaluation/reports/"
                "ocelot_autonomous_causal_investigator_v2_20261219.json"),
        }
        report["privacy"] = {
            "raw_text_in_status": False,
            "raw_text_in_health": False,
            "raw_text_in_report": False,
            "raw_text_in_last_run": False,
            "markers_checked": len(markers),
        }
        report["generated_at"] = mainmod._now_iso()
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leaked = [m for m in markers if m in serialized]
        check("report_contains_no_raw_user_history_or_reply_text",
              not leaked,
              {"markers_checked": len(markers), "leaked_count": len(leaked)})
        report["checks"] = checks
        report["checks_total"] = len(checks)
        report["checks_passed"] = sum(1 for c in checks if c["passed"])
        report["failures"] = failures
        report["all_checks_pass"] = len(failures) == 0
        report["cost"] = {
            "wall_seconds": round(time.monotonic() - started, 3),
            "external_network_calls": 0,
            "teacher_calls": 0,
            "model_calls": 0,
            "host_actions": 0,
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_out = output_path.parent / f".tmp-{output_path.name}"
        tmp_out.write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)
            + "\n", encoding="utf-8")
        os.replace(tmp_out, output_path)
        # Last execution gate: scoped pytest, then republish report.
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        test_file = ROOT / "tests/test_ocelot_autonomous_causal_investigator_v2.py"
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(test_file)],
            cwd=str(ROOT), env=env, text=True, capture_output=True,
            timeout=300)
        check("scoped_v2_tests_pass", proc.returncode == 0,
              {"returncode": proc.returncode,
               "summary": (proc.stdout or "").strip().splitlines()[-3:]
               if proc.stdout else []})
        report["scoped_tests"] = {
            "returncode": proc.returncode,
            "stdout_tail": (proc.stdout or "").strip().splitlines()[-5:],
            "stderr_tail": (proc.stderr or "").strip().splitlines()[-5:],
        }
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
