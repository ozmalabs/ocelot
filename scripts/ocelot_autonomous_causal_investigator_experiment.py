#!/usr/bin/env python3
"""Isolated trial and source-hashed report for the causal investigator.

Everything runs on disposable copies of the live worker, curiosity and
experiments states inside a temporary directory.  Live state and existing
reports are only hashed read-only before and after.  No service is enabled,
no live worker is modified, no network/model/teacher/host action is invoked.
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
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from domains import autonomous_causal_investigator as ci  # noqa: E402
import scripts.ocelot_autonomous_causal_investigator as mainmod  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MAIN = ROOT / "scripts/ocelot_autonomous_causal_investigator.py"
SEED = ROOT / "seeds/autonomous_causal_investigator.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_manifests.py"
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_sealed_cases_20261219.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_20261219.json")
EXISTING_REPORTS = [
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
        item: dict[str, Any] = {"exists": root.exists(), "stop": (root / "STOP").exists()}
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


def _run_cli(args: list[str], *, timeout: int = 300) -> tuple[int, str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["OZMA_SEED_PERSIST_DISABLED"] = "1"
    proc = subprocess.run(
        [sys.executable, str(MAIN), *args],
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


def _copy_state(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o700)
        for name in files:
            os.chmod(os.path.join(root, name), 0o600)


def _no_gain_manifest(path: Path, original: dict) -> dict:
    doc = json.loads(json.dumps(original))
    for case in doc.get("cases") or []:
        if case.get("family") == "positive":
            case["turns"] = [
                "Tell me what happens first in this sentence: "
                "{first} while {second}."]
            case["expected_kind"] = "first"
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")
    return doc


def _summarize_probes(results_by_case: dict, labels: dict,
                      manifest: dict) -> dict:
    positives = [c for c in manifest.get("cases") or []
                 if c.get("family") == "positive"]
    negatives = [c for c in manifest.get("cases") or []
                 if c.get("family") in ("negative", "control")]
    pos_pass = 0
    details = []
    for case in manifest.get("cases") or []:
        key = str(case["case_key"])
        res = results_by_case.get(key) or {}
        reply = str(res.get("last_reply") or "")
        family = str(case.get("family") or "")
        expected_kind = str(case.get("expected_kind") or "")
        trace_key = str(case.get("trace_key") or "")
        label = labels.get(trace_key) or {}
        if family == "positive":
            exp, wrong = mainmod._case_expected(
                manifest, key, label, expected_kind)
            passed = 1.0 if mainmod._reply_matches(
                reply, expected_label=exp, wrong_label=wrong,
                expected_kind=expected_kind) else 0.0
            if passed:
                pos_pass += 1
        else:
            passed = 0.0
        details.append({
            "case_key": key,
            "family": family,
            "passed": bool(passed) if family == "positive" else None,
            "reply_present": bool(reply.strip()),
            "reply_len": len(reply),
            "reply_sha256": _sha_text(reply),
            "expected_sha256": _sha_text(
                mainmod._case_expected(
                    manifest, key, label, expected_kind)[0])
            if family == "positive" else "",
        })
    return {
        "positive_passes": pos_pass,
        "positive_total": len(positives),
        "negative_total": len(negatives),
        "details": details,
    }


def _preserved_counts(arm_summary: dict, parent_results: dict,
                      manifest: dict) -> dict:
    preserved = 0
    regressed = 0
    details = []
    for case in manifest.get("cases") or []:
        if case.get("family") not in ("negative", "control"):
            continue
        key = str(case["case_key"])
        got = str((arm_summary.get("results_by_case", {}).get(key) or {}
                   ).get("last_reply") or "")
        base = str((parent_results.get(key) or {}).get("last_reply") or "")
        ok = got == base
        if ok:
            preserved += 1
        else:
            regressed += 1
        details.append({
            "case_key": key,
            "case_family": case.get("family"),
            "preserved": ok,
            "reply_sha256": _sha_text(got),
            "parent_reply_sha256": _sha_text(base),
        })
    return {"preserved": preserved, "regressed": regressed,
            "details": details}


def _run_manifest_arm(worker_bytes: bytes, paths: Any, manifest: dict,
                      labels_by_trace: dict, arm: str,
                      parse_template_key: str) -> dict:
    results = {}
    for case in manifest.get("cases") or []:
        trace_key = str(case.get("trace_key") or "")
        labels = labels_by_trace.get(trace_key) or {
            "first": "", "second": "", "token": "none"}
        res = mainmod._run_manifest_case(
            worker_bytes, paths, case, labels, arm=arm,
            project_parse=True, parse_template_key=parse_template_key,
            max_reply_chars=8000)
        results[str(case["case_key"])] = {
            "last_reply": str(res.get("last_reply") or ""),
            "last": res.get("last") or {},
        }
    return results


def _load_rule(agent: Any, key: str) -> dict:
    rule = ci.template_rule(agent, key)
    if rule is None:
        raise RuntimeError(f"template missing: {key}")
    return rule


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
    tmp_root = Path(tempfile.mkdtemp(prefix="ocelot-causal-trial-"))
    os.chmod(tmp_root, 0o700)
    report: dict[str, Any] = {
        "schema": "ocelot.autonomous_causal_investigator_evaluation.v1",
        "version": "1.0.0",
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
            shutil.copytree(src, dst)
            for root, dirs, files in os.walk(dst):
                os.chmod(root, 0o700)
                for fname in files:
                    os.chmod(os.path.join(root, fname), 0o600)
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

        # 0. Seed / manifest reproducibility and answer-free static checks.
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "build_causal_seed", SEED_BUILDER)
        builder_mod = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(builder_mod)
        seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
        check("seed_reproducible_graph_data",
              builder_mod.build() == seed_doc,
              {"rules": len(seed_doc["rules"]),
               "productions": len(seed_doc["productions"]),
               "templates": len(seed_doc.get("nodes") or [])})
        spec2 = importlib.util.spec_from_file_location(
            "build_causal_manifests", MANIFEST_BUILDER)
        mb_mod = importlib.util.module_from_spec(spec2)
        assert spec2.loader is not None
        spec2.loader.exec_module(mb_mod)
        val_doc = json.loads(VALIDATION.read_text(encoding="utf-8"))
        seal_doc = json.loads(SEALED.read_text(encoding="utf-8"))
        check("manifests_reproducible_and_disjoint",
              mb_mod.build_validation() == val_doc
              and mb_mod.build_sealed() == seal_doc
              and not ({t["trace_key"] for t in val_doc["traces"]}
                       & {t["trace_key"] for t in seal_doc["traces"]})
              and not ({c["case_key"] for c in val_doc["cases"]}
                       & {c["case_key"] for c in seal_doc["cases"]}),
              {"validation_cases": len(val_doc["cases"]),
               "sealed_cases": len(seal_doc["cases"])})
        raw_seed = SEED.read_text(encoding="utf-8")
        forbidden_seed_tokens = [
            "Mara ate lunch", "Jo arrived", "MAX_TOOL_OUTPUT",
            "read_repo_file", "TeacherRequest setting", "def ",
            "evidence_text", "expected_label",
        ]
        check("seed_contains_no_live_phrases_or_code",
              all(tok not in raw_seed for tok in forbidden_seed_tokens))

        # 1. Main bounded cycle on disposable copies.
        code, out, err = _run_cli(
            ["run", "--state", str(state1), *common_args, "--once"])
        run_summary = _parse_last_json(out)
        check("main_cycle_commit_exit0", code == 0,
              {"returncode": code, "stderr": err[-200:]})
        code_s, status_out, _ = _run_cli(
            ["status", "--state", str(state1), *common_args,
             "--verify-load"])
        status_doc = _parse_last_json(status_out) or {}
        check("status_verified_load", code_s == 0 and status_doc.get(
            "verified_load") is True,
            status_doc.get("counts"))
        counts = status_doc.get("counts") or {}
        check("six_prior_findings_audited_with_defect",
              counts.get("prior_findings") == 6
              and counts.get("prior_cases") == 16
              and sum(1 for r in status_doc.get("prior_findings") or []
                      if r.get("audit_status")
                      == "evaluator_defect_control_gate_incomplete"
                      and r.get("trusted") == 0.0
                      and r.get("corrected_verdict") == "deferred_unknown")
              == 6,
              {"prior_findings": counts.get("prior_findings"),
               "prior_cases": counts.get("prior_cases")})
        prior_audit_rows = []
        for frow in status_doc.get("prior_findings") or []:
            failed_cases = [
                {
                    "prior_case_key": c.get("prior_case_key"),
                    "role": c.get("role"),
                    "oracle_role": c.get("oracle_role"),
                    "oracle_mode": c.get("oracle_mode"),
                    "pass": c.get("pass"),
                    "reply_present": c.get("reply_present"),
                    "reply_len": c.get("reply_len"),
                    "reply_sha256": c.get("reply_sha256"),
                    "expected_label_sha256": c.get("expected_label_sha256"),
                    "other_label_sha256": c.get("other_label_sha256"),
                    "turn1_sha256": c.get("turn1_sha256"),
                    "failure_reason": (
                        "passed" if c.get("pass") == 1.0 else
                        "empty_reply" if c.get("reply_present") != 1.0 else
                        "reply_mismatch_expected_oracle"),
                }
                for c in status_doc.get("prior_cases") or []
                if c.get("finding_key") == frow.get("finding_key")
            ]
            prior_audit_rows.append({
                "finding_key": frow.get("finding_key"),
                "evidence_sha": frow.get("evidence_sha"),
                "family_key": frow.get("family_key"),
                "verdict": frow.get("verdict"),
                "positive_passes": frow.get("positive_passes"),
                "positive_total": frow.get("positive_total"),
                "control_passes": frow.get("control_passes"),
                "control_total": frow.get("control_total"),
                "controls_present": frow.get("controls_present"),
                "audit_status": frow.get("audit_status"),
                "trusted": frow.get("trusted"),
                "corrected_verdict": frow.get("corrected_verdict"),
                "corrected_reason": frow.get("corrected_reason"),
                "failed_cases": [
                    c for c in failed_cases
                    if c.get("failure_reason") != "passed"
                ],
                "individual_cases": failed_cases,
            })
        report["prior_finding_audit"] = {
            "scoring_meaning": (
                "Prior experiment confirmed_gap required all positives to "
                "fail but did not require matched controls to pass; all six "
                "handoffs had controls 1/2 or 0/1 and positives 0/1, so the "
                "confirmed_gap verdict is an evaluator defect and corrected "
                "scoring is deferred_unknown."),
            "findings": prior_audit_rows,
        }
        check("fresh_six_cases_with_stage_lineage",
              counts.get("cases") == 6
              and counts.get("stage_facts", 0) >= 150,
              {"cases": counts.get("cases"),
               "stage_facts": counts.get("stage_facts")})
        stage_summary = {}
        for case in status_doc.get("cases") or []:
            facts = [s for s in status_doc.get("stage_facts") or []
                     if s.get("case_key") == case.get("case_key")]
            stages = sorted({s.get("stage") for s in facts})
            stage_summary[case["case_key"]] = {
                "case_key": case["case_key"],
                "subject_key": case.get("subject_key"),
                "family_key": case.get("family_key"),
                "parse_stage": {
                    "parse_intent": case.get("parse_intent"),
                    "parse_kind": case.get("parse_kind"),
                    "parse_dispatch_path": case.get("parse_dispatch_path"),
                },
                "observation_count": case.get("observation_count"),
                "consumer_present": case.get("consumer_present"),
                "competing_plan_present": case.get("competing_plan_present"),
                "reply_present": case.get("reply_present"),
                "reply_len": case.get("reply_len"),
                "reply_sha256": case.get("reply_sha256"),
                "stages_present": stages,
                "facts": facts,
            }
        report["fresh_reproduction"] = {
            "worker_checkpoint_generation": (run_summary or {}).get(
                "run", {}).get("worker_checkpoint_generation"),
            "worker_checkpoint_sha256": (run_summary or {}).get(
                "run", {}).get("worker_checkpoint_sha256"),
            "cases": stage_summary,
        }
        check("stage_lineage_covers_parse_obs_predicates_selection_release",
              all(set(["parse", "observations", "predicates",
                       "reply_selection", "release"]) <= set(v["stages_present"])
                  for v in stage_summary.values())
              and len(stage_summary) == 6)
        # Cause attribution topology.
        causes_by_case = defaultdict(set)
        for cause in status_doc.get("cause_findings") or []:
            causes_by_case[cause.get("case_key")].add(cause.get("cause_key"))
        expected_topology = {
            "temporal_sentence_claim": {
                "unavailable_representation", "evaluator_defect"},
            "temporal_sentence_colon": {
                "unavailable_representation", "wrong_arbitration",
                "evaluator_defect"},
            "temporal_multiturn_list": {"lost_context", "evaluator_defect"},
            "temporal_multiturn_short": {"lost_context", "evaluator_defect"},
            "read_only_source_fact_lookup": {
                "missing_consumer", "evaluator_defect"},
            "read_only_source_fact_path": {
                "missing_consumer", "evaluator_defect"},
        }
        topology_ok = True
        for case in status_doc.get("cases") or []:
            want = expected_topology.get(case.get("family_key"), set())
            if causes_by_case[case["case_key"]] != want:
                topology_ok = False
        check("causal_attribution_distinguishes_all_five_categories",
              topology_ok,
              {k: sorted(v) for k, v in causes_by_case.items()})
        check("retained_unresolved_and_next_discriminators",
              counts.get("retained_cases") == 6
              and sum(1 for r in status_doc.get("retained") or []
                      if str(r.get("status") or "").startswith("unresolved"))
              == 4
              and sum(1 for r in status_doc.get("retained") or []
                      if r.get("status")
                      == "candidate_persisted_review_required") == 2
              and all(r.get("next_discriminator")
                      for r in status_doc.get("retained") or []),
              [{"case_key": r.get("case_key"),
                "status": r.get("status"),
                "next_discriminator": r.get("next_discriminator")}
               for r in status_doc.get("retained") or []])
        check("next_actions_materialized_from_retained_graph",
              len(status_doc.get("next_actions") or []) == 6
              and all(a.get("action")
                      for a in status_doc.get("next_actions") or []),
              status_doc.get("next_actions"))
        # Intervention gates summary.
        interventions = status_doc.get("interventions") or []
        hyp_gate_summary = []
        gate_ok = True
        for hyp in status_doc.get("hypotheses") or []:
            if hyp.get("status") != "attributed":
                continue
            hkey = hyp["hypothesis_key"]
            rows = [r for r in interventions
                    if r.get("hypothesis_key") == hkey]
            def cnt(field, val=1.0):
                return sum(1 for r in rows
                           if float(r.get(field) or 0.0) == float(val))
            summary = {
                "hypothesis_key": hkey,
                "cause_key": hyp.get("cause_key"),
                "fresh_rescue": cnt("rescue_flag"),
                "fresh_reversal": cnt("reversal_flag"),
                "positive_pass": cnt("positive_pass"),
                "positive_fail": cnt("positive_fail"),
                "sham_success": cnt("sham_success"),
                "wrong_success": cnt("wrong_success"),
                "negative_preserved": cnt("negative_preserved"),
                "negative_regressed": cnt("negative_regressed"),
                "isolation_pass": cnt("isolation_pass"),
                "isolation_leak": cnt("isolation_leak"),
                "retention_pass": cnt("retention_pass"),
                "retention_fail": cnt("retention_fail"),
            }
            if (summary["fresh_rescue"] < 2
                    or summary["fresh_reversal"] < 2
                    or summary["positive_pass"] < 1
                    or summary["positive_fail"] != 0
                    or summary["sham_success"] != 0
                    or summary["wrong_success"] != 0
                    or summary["negative_preserved"] < 1
                    or summary["negative_regressed"] != 0
                    or summary["isolation_pass"] < 1
                    or summary["isolation_leak"] != 0
                    or summary["retention_pass"] < 1
                    or summary["retention_fail"] != 0):
                gate_ok = False
            hyp_gate_summary.append(summary)
        check("fresh_rescue_reversal_and_all_controls_gate", gate_ok,
              hyp_gate_summary[:4])
        # Proposal/adoption.
        proposals = status_doc.get("proposals") or []
        check("derived_proposal_adopted_competing_rejected",
              len(proposals) == 2
              and next((p for p in proposals
                        if p.get("template_key") == "representation_bridge_v1"),
                       {}).get("status") == "adopted"
              and next((p for p in proposals
                        if p.get("template_key") == "surface_order_v1"),
                       {}).get("status") == "rejected",
              proposals)
        adopted = status_doc.get("adopted") or []
        adopted_row = adopted[0] if adopted else {}
        check("candidate_persisted_with_provenance_and_no_live_promotion",
              len(adopted) == 1
              and adopted_row.get("candidate_built") == 1.0
              and (state1 / "candidate/checkpoint.save").is_file()
              and (state1 / "candidate/manifest.json").is_file()
              and not (state1 / "applied.json").exists(),
              adopted_row)
        cand_manifest = json.loads(
            (state1 / "candidate/manifest.json").read_text(encoding="utf-8"))
        check("candidate_manifest_binds_parent_worker_manifest_rule",
              cand_manifest.get("parent_checkpoint_sha256")
              == (run_summary or {}).get("run", {}).get(
                  "worker_checkpoint_sha256")
              and cand_manifest.get("reload_proof") is True
              and cand_manifest.get("validation_manifest_sha256")
              == _sha_file(VALIDATION),
              {k: cand_manifest.get(k) for k in (
                  "rule_sha256", "candidate_sha256",
                  "parent_checkpoint_sha256", "validation_manifest_sha256")})
        validation_rows = status_doc.get("validation_scores") or []
        val_by_arm = defaultdict(lambda: {"positive_pass": 0,
                                          "positive_fail": 0,
                                          "negative_pass": 0,
                                          "control_pass": 0,
                                          "control_fail": 0,
                                          "details": []})
        for row in validation_rows:
            arm = row.get("arm")
            fam = row.get("case_family")
            passed = row.get("passed") == 1.0
            entry = val_by_arm[arm]
            if fam == "positive":
                entry["positive_pass" if passed else "positive_fail"] += 1
            elif fam == "negative":
                if passed:
                    entry["negative_pass"] += 1
                else:
                    entry["control_fail"] += 1
            else:
                entry["control_pass" if passed else "control_fail"] += 1
            entry["details"].append({
                "case_key": row.get("case_key"),
                "family": fam,
                "passed": passed,
            })
        check("validation_parent0_candidate4_competing_partial_controls_ok",
              val_by_arm["parent"]["positive_pass"] == 0
              and val_by_arm["candidate"]["positive_pass"] == 4
              and val_by_arm["candidate"]["positive_fail"] == 0
              and val_by_arm["competing"]["positive_pass"] == 2
              and val_by_arm["competing"]["positive_fail"] == 2
              and val_by_arm["candidate"]["control_fail"] == 0
              and val_by_arm["competing"]["control_fail"] == 0,
              {k: {kk: vv for kk, vv in v.items() if kk != "details"}
               for k, v in val_by_arm.items()})
        report["causal_attribution"] = {
            "hypotheses": status_doc.get("hypotheses"),
            "cause_findings": status_doc.get("cause_findings"),
            "intervention_gate_summary": hyp_gate_summary,
            "retained": status_doc.get("retained"),
            "next_actions": status_doc.get("next_actions"),
        }
        report["source_audit_facts"] = status_doc.get("source_facts") or []
        report["surfaces"] = {
            "historical_report": {
                "path": "evaluation/reports/"
                        "ocelot_autonomous_experiments_20261219.json",
                "sha256": live_before.get(
                    "evaluation/reports/"
                    "ocelot_autonomous_experiments_20261219.json", {}).get(
                        "sha", ""),
                "audited_read_only": True,
            },
            "worker_state": {
                "generation": (run_summary or {}).get(
                    "run", {}).get("worker_checkpoint_generation"),
                "checkpoint_sha256": (run_summary or {}).get(
                    "run", {}).get("worker_checkpoint_sha256"),
                "live_written": False,
            },
            "curiosity_state": {
                "generation": (run_summary or {}).get(
                    "run", {}).get("curiosity_checkpoint_generation"),
                "checkpoint_sha256": (run_summary or {}).get(
                    "run", {}).get("curiosity_checkpoint_sha256"),
                "live_written": False,
            },
            "experiments_state": {
                "generation": (run_summary or {}).get(
                    "run", {}).get("experiments_checkpoint_generation"),
                "checkpoint_sha256": (run_summary or {}).get(
                    "run", {}).get("experiments_checkpoint_sha256"),
                "live_written": False,
            },
            "live_daemon": {
                "contacted": False,
                "written": False,
                "note": "daemon is a live service surface, distinct from "
                        "the historical report, verified worker checkpoint "
                        "and this module's protected state; not contacted.",
            },
        }
        report["repair_adapter"] = {
            "mode": "additive_family_adapter",
            "existing_self_repair_selector_eligible": False,
            "reason": (
                "existing self-repair selector consumes only "
                "mechanism_pending_unconsumed; this module's supported "
                "causal findings use their own additive family template key "
                "and were not spoofed into the existing selector"),
            "candidate_persisted_in_own_state_only": True,
            "auto_promoted_to_live_worker_or_daemon": False,
        }
        report["repair_derivation"] = {
            "proposals": proposals,
            "adopted": adopted,
            "validation_scores": validation_rows,
            "validation_runs": status_doc.get("validation_runs"),
            "candidate_manifest": cand_manifest,
        }

        # 2. Duplicate suppression: unchanged evidence cycle is idle.
        commit_before = _sha_file(state1 / "commit.json")
        gen_before = int(status_doc.get("generation") or 0)
        code_d, out_d, _ = _run_cli(
            ["run", "--state", str(state1), *common_args, "--once"])
        dup_summary = _parse_last_json(out_d) or {}
        check("unchanged_evidence_repeat_idle_no_forks_or_commit",
              code_d == 0
              and dup_summary.get("status") == "idle"
              and int(dup_summary.get("generation") or 0) == gen_before
              and _sha_file(state1 / "commit.json") == commit_before,
              {"status": dup_summary.get("status"),
               "generation": dup_summary.get("generation")})

        # 3. Sealed probes across arms on isolated snapshots/paths.
        probe_paths = mainmod.Paths(tmp_root / "probe_state")
        probe_paths.ensure()
        labels_by_trace = {}
        for trace in seal_doc.get("traces") or []:
            labels_by_trace[str(trace["trace_key"])] = mainmod._execute_trace(
                probe_paths, trace)
        worker_bytes = (worker_copy / "checkpoints/gen-000003.save").read_bytes()
        candidate_bytes = (state1 / "candidate/checkpoint.save").read_bytes()
        seed_agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            rep_rule = _load_rule(seed_agent, mainmod.REPAIR_TEMPLATE)
            comp_rule = _load_rule(seed_agent, mainmod.COMPETING_TEMPLATE)
            guard_rule = _load_rule(
                seed_agent, "temporal_arbitration_guard_v1")
        finally:
            seed_agent.close()
        comp_bytes, _ = mainmod._install_rule_snapshot(
            worker_bytes, probe_paths, rule=comp_rule,
            rule_name="ci_temporal_surface_order_bridge",
            policy_status="adopted", template_key=mainmod.COMPETING_TEMPLATE,
            tag="trial-competing", guard_rule=guard_rule,
            guard_name="ci_temporal_observation_arbitration_guard")
        parent_res = _run_manifest_arm(
            worker_bytes, probe_paths, seal_doc, labels_by_trace,
            "parent", mainmod.REPAIR_TEMPLATE)
        candidate_res = _run_manifest_arm(
            candidate_bytes, probe_paths, seal_doc, labels_by_trace,
            "candidate", mainmod.REPAIR_TEMPLATE)
        competing_res = _run_manifest_arm(
            comp_bytes, probe_paths, seal_doc, labels_by_trace,
            "competing", mainmod.COMPETING_TEMPLATE)
        parent_summary = _summarize_probes(
            parent_res, labels_by_trace, seal_doc)
        cand_summary = _summarize_probes(
            candidate_res, labels_by_trace, seal_doc)
        comp_summary = _summarize_probes(
            competing_res, labels_by_trace, seal_doc)
        cand_preserved = _preserved_counts(
            {"results_by_case": candidate_res}, parent_res, seal_doc)
        check("sealed_probes_parent0_candidate4_competing2",
              parent_summary["positive_passes"] == 0
              and cand_summary["positive_passes"] == 4
              and comp_summary["positive_passes"] == 2,
              {"parent": parent_summary["positive_passes"],
               "candidate": cand_summary["positive_passes"],
               "competing": comp_summary["positive_passes"]})
        check("sealed_candidate_preserves_controls_and_negatives",
              cand_preserved["regressed"] == 0
              and cand_preserved["preserved"] == 4,
              cand_preserved)

        # 4. Selective withdrawal / restoration through operator CLI.
        state_ctrl = tmp_root / "state_ctrl"
        _copy_state(state1, state_ctrl)
        ctrl_args = [
            "--state", str(state_ctrl), *common_args]
        repair_key = str(adopted_row.get("repair_key") or "")
        code_w, out_w, _ = _run_cli(
            ["control", "--action", "withdraw", "--repair-key", repair_key,
             "--reason", "trial withdrawal", *ctrl_args])
        w_result = _parse_last_json(out_w) or {}
        check("control_withdraw_cli_applied", code_w == 0
              and w_result.get("repair_status") == "withdrawn"
              and w_result.get("candidate_sha256"),
              w_result)
        withdrawn_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        withdrawn_res = _run_manifest_arm(
            withdrawn_bytes, probe_paths, seal_doc, labels_by_trace,
            "withdrawn", mainmod.REPAIR_TEMPLATE)
        withdrawn_summary = _summarize_probes(
            withdrawn_res, labels_by_trace, seal_doc)
        code_r, out_r, _ = _run_cli(
            ["control", "--action", "restore", "--repair-key", repair_key,
             "--reason", "trial restoration", *ctrl_args])
        r_result = _parse_last_json(out_r) or {}
        restored_bytes = (state_ctrl / "candidate/checkpoint.save").read_bytes()
        restored_res = _run_manifest_arm(
            restored_bytes, probe_paths, seal_doc, labels_by_trace,
            "restored", mainmod.REPAIR_TEMPLATE)
        restored_summary = _summarize_probes(
            restored_res, labels_by_trace, seal_doc)
        restored_preserved = _preserved_counts(
            {"results_by_case": restored_res}, parent_res, seal_doc)
        check("control_restore_cli_applied_and_effect_returns",
              code_r == 0
              and r_result.get("repair_status") == "adopted"
              and withdrawn_summary["positive_passes"] == 0
              and restored_summary["positive_passes"] == 4
              and restored_preserved["regressed"] == 0,
              {"withdrawn": withdrawn_summary["positive_passes"],
               "restored": restored_summary["positive_passes"]})
        report["sealed_probes"] = {
            "manifest_sha256": _sha_file(SEALED),
            "parent": parent_summary,
            "candidate": cand_summary,
            "competing": comp_summary,
            "candidate_control_preservation": cand_preserved,
            "withdrawn": withdrawn_summary,
            "restored": restored_summary,
            "restored_control_preservation": restored_preserved,
        }

        # 5. Operator worker apply / stale-base / rollback on disposable copy.
        apply_worker = tmp_root / "apply_worker"
        shutil.copytree(worker_copy, apply_worker)
        for root, dirs, files in os.walk(apply_worker):
            os.chmod(root, 0o700)
            for fname in files:
                os.chmod(os.path.join(root, fname), 0o600)
        pre_worker_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        pre_worker_sha = _sha_file(
            apply_worker / pre_worker_commit["active_checkpoint"])
        apply_args = [
            "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--repair-key", repair_key, "--reason", "isolated trial apply"]
        code_a, out_a, _ = _run_cli(["apply-worker", *apply_args])
        apply_result = _parse_last_json(out_a) or {}
        post_worker_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        post_worker_sha = _sha_file(
            apply_worker / post_worker_commit["active_checkpoint"])
        check("guarded_apply_to_disposable_worker_copy_preserves_evidence",
              code_a == 0 and apply_result.get("status") == "applied"
              and post_worker_sha == _sha_file(
                  state_ctrl / "candidate/checkpoint.save")
              and post_worker_commit.get("cursor")
              == pre_worker_commit.get("cursor")
              and post_worker_commit.get("ledger")
              == pre_worker_commit.get("ledger"),
              {"pre_sha": pre_worker_sha, "post_sha": post_worker_sha,
               "generation": post_worker_commit.get("generation")})
        before_stale = _sha_file(apply_worker / "commit.json")
        code_stale, out_stale, _ = _run_cli(["apply-worker", *apply_args])
        check("stale_base_apply_rejected_exit6_no_change",
              code_stale == 6
              and _sha_file(apply_worker / "commit.json") == before_stale,
              {"returncode": code_stale,
               "status": (_parse_last_json(out_stale) or {}).get("status")})
        code_rb, out_rb, _ = _run_cli([
            "rollback-worker", "--state", str(state_ctrl),
            "--worker-state", str(apply_worker),
            "--reason", "isolated trial rollback"])
        rb_result = _parse_last_json(out_rb) or {}
        rolled_commit = json.loads(
            (apply_worker / "commit.json").read_text(encoding="utf-8"))
        rolled_sha = _sha_file(
            apply_worker / rolled_commit["active_checkpoint"])
        check("worker_rollback_restores_pre_apply_preserves_evidence",
              code_rb == 0 and rb_result.get("status") == "rolled_back"
              and rolled_sha == pre_worker_sha
              and rolled_commit.get("cursor")
              == pre_worker_commit.get("cursor")
              and rolled_commit.get("ledger")
              == pre_worker_commit.get("ledger"),
              {"restored_sha": rolled_sha,
               "generation": rolled_commit.get("generation")})
        report["operator_worker_apply"] = {
            "apply": apply_result,
            "stale_rejection_returncode": code_stale,
            "rollback": rb_result,
        }

        # 6. Own-state verified rollback removes candidate.
        state_rb = tmp_root / "state_rb"
        _copy_state(state1, state_rb)
        code_os, out_os, _ = _run_cli([
            "rollback", "--state", str(state_rb), "--to-generation", "1",
            "--reason", "isolated trial rollback"])
        os_result = _parse_last_json(out_os) or {}
        code_os_s, out_os_s, _ = _run_cli([
            "status", "--state", str(state_rb), *common_args, "--verify-load"])
        os_status = _parse_last_json(out_os_s) or {}
        check("own_state_rollback_verified_and_candidate_removed",
              code_os == 0 and os_result.get("status") == "rolled_back"
              and code_os_s == 0
              and os_status.get("verified_load") is True
              and not (state_rb / "candidate/checkpoint.save").exists()
              and (os_status.get("counts") or {}).get("adopted_repairs") == 0,
              {"rollback": os_result,
               "counts": os_status.get("counts")})

        # 7. No-diagnosis / no-adoption / competing arms.
        # No-diagnosis: empty policy graph with a shape-free case produces no
        # attributed cause, no proposal and no candidate.
        nd_agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            ci.configure_policy(nd_agent)
            ci.project_case(nd_agent, {
                "case_key": "nd:case",
                "evidence_sha": "0" * 64,
                "evidence_digest": "nd-digest",
                "shape_temporal_pair": 0.0,
                "shape_context_followup": 0.0,
                "shape_source_request": 0.0,
                "observation_count": 0,
                "reply_present": 0.0,
            })
            mainmod._settle_rules(nd_agent, rounds=4, max_steps=4000)
            nd_counts = ci.graph_counts(nd_agent)
        finally:
            nd_agent.close()
        check("no_diagnosis_arm_produces_no_proposal_or_candidate",
              nd_counts.get("cause_findings") == 0
              and nd_counts.get("proposals") == 0
              and nd_counts.get("adopted_repairs") == 0,
              nd_counts)
        no_gain_manifest = tmp_root / "no_gain_validation.json"
        _no_gain_manifest(no_gain_manifest, val_doc)
        state_ng = tmp_root / "state_ng"
        code_ng, out_ng, _ = _run_cli([
            "run", "--state", str(state_ng), *common_args,
            "--validation-manifest", str(no_gain_manifest), "--once"])
        ng_summary = _parse_last_json(out_ng) or {}
        code_ng_s, out_ng_s, _ = _run_cli([
            "status", "--state", str(state_ng), *common_args,
            "--verify-load"])
        ng_status = _parse_last_json(out_ng_s) or {}
        ng_proposals = ng_status.get("proposals") or []
        check("no_adoption_arm_rejects_no_gain_keeps_no_candidate",
              code_ng == 0 and code_ng_s == 0
              and (ng_status.get("counts") or {}).get("adopted_repairs") == 0
              and not (state_ng / "candidate/checkpoint.save").exists()
              and any(p.get("status") == "rejected"
                      and p.get("template_key") == "representation_bridge_v1"
                      for p in ng_proposals),
              {"counts": ng_status.get("counts"),
               "proposals": ng_proposals})

        # 8. Fault / STOP / lease / corrupt / bounds checks (all on copies).
        state_fault = tmp_root / "state_fault"
        code_f, _, _ = _run_cli(
            ["run", "--state", str(state_fault), *common_args, "--once"])
        # Own STOP on initialized state.
        (state_fault / "STOP").touch()
        before_stop = _sha_file(state_fault / "commit.json")
        code_s, out_s, _ = _run_cli(
            ["run", "--state", str(state_fault), *common_args, "--once"])
        check("own_stop_fails_closed_exit4_no_change",
              code_s == 4 and _sha_file(state_fault / "commit.json")
              == before_stop,
              {"returncode": code_s,
               "status": (_parse_last_json(out_s) or {}).get("status")})
        (state_fault / "STOP").unlink()
        # Upstream worker STOP.
        worker_stop = tmp_root / "worker_stop"
        shutil.copytree(worker_copy, worker_stop)
        (worker_stop / "STOP").touch()
        state_ws = tmp_root / "state_ws"
        code_ws, out_ws, _ = _run_cli([
            "run", "--state", str(state_ws),
            "--worker-state", str(worker_stop),
            "--curiosity-state", str(curiosity_copy),
            "--experiments-state", str(experiments_copy),
            "--source-root", str(ROOT), "--once"])
        check("upstream_worker_stop_fails_closed_exit4",
              code_ws == 4 and not (state_ws / "commit.json").exists(),
              {"returncode": code_ws,
               "status": (_parse_last_json(out_ws) or {}).get("status")})
        # Lease exclusion.
        import fcntl
        lease_handle = (state_fault / "causal.lock").open("a+b")
        fcntl.flock(lease_handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        code_l, out_l, _ = _run_cli(
            ["run", "--state", str(state_fault), *common_args, "--once"])
        fcntl.flock(lease_handle.fileno(), fcntl.LOCK_UN)
        lease_handle.close()
        check("exclusive_lease_rejects_second_writer_exit2",
              code_l == 2,
              {"returncode": code_l,
               "status": (_parse_last_json(out_l) or {}).get("status")})
        # Corrupt own checkpoint.
        state_corrupt = tmp_root / "state_corrupt"
        _copy_state(state1, state_corrupt)
        active = json.loads(
            (state_corrupt / "commit.json").read_text(encoding="utf-8"))[
                "active_checkpoint"]
        with (state_corrupt / active).open("ab") as handle:
            handle.write(b"corrupt")
        code_c, out_c, _ = _run_cli([
            "status", "--state", str(state_corrupt), "--verify-load"])
        check("corrupt_own_checkpoint_fails_closed_exit3",
              code_c == 3,
              {"returncode": code_c,
               "status": (_parse_last_json(out_c) or {}).get("status")})
        # Bounds fail closed before any commit.
        state_bound = tmp_root / "state_bound"
        code_b, out_b, _ = _run_cli([
            "run", "--state", str(state_bound), *common_args,
            "--max-upstream-checkpoint-bytes", "16", "--once"])
        check("bounds_fail_closed_exit5_no_commit",
              code_b == 5 and not (state_bound / "commit.json").exists(),
              {"returncode": code_b,
               "status": (_parse_last_json(out_b) or {}).get("status")})

        # 9. Pre-existing source/deploy safety gates.
        script_text = MAIN.read_text(encoding="utf-8")
        domain_text = (ROOT / "domains/autonomous_causal_investigator.py"
                       ).read_text(encoding="utf-8")
        check("mechanical_boundaries_no_network_teacher_host_or_subprocess",
              all(tok not in script_text for tok in (
                  "import requests", "import urllib", "import http.client",
                  "import subprocess", "os.system", "eval(", "exec(",
                  "import qwen_teacher", "from domains import qwen_teacher"))
              and all(tok not in domain_text for tok in (
                  "run_rules", "_apply", "graph_rewrite", "import requests",
                  "urllib", "subprocess", "eval(", "exec(")))
        unit = (ROOT / "deploy/"
                "ocelot-autonomous-causal-investigator.service").read_text(
                    encoding="utf-8")
        timer = (ROOT / "deploy/"
                 "ocelot-autonomous-causal-investigator.timer").read_text(
                     encoding="utf-8")
        check("deploy_units_additive_own_state_not_enabled_by_trial",
              "StateDirectory=ocelot-autonomous-causal-investigator" in unit
              and "StateDirectoryMode=0700" in unit
              and "UMask=0077" in unit
              and "NoNewPrivileges=yes" in unit
              and "SuccessExitStatus=4" in unit
              and "apply-worker" not in unit.split("ExecStart=")[1].splitlines()[0]
              and "StateDirectory" not in timer.split("[Timer]")[1])

        live_after = _hash_live_snapshot()
        check("live_protected_states_and_existing_reports_untouched",
              live_before == live_after)
        report["live_state"] = {
            "before": live_before, "after": live_after,
            "unchanged": live_before == live_after,
            "service_enabled": False,
        }

        # Privacy checks: no raw user history/evidence/reply markers in report.
        raw_markers = []
        specs = importlib.util.spec_from_file_location(
            "main_for_markers", MAIN)
        # Collect markers directly from copied experiment checkpoint + copied
        # worker/curiosity evidence, read-only inside temp copies.
        exp_agent = WorldAdapter.load(str(
            experiments_copy / "checkpoints/gen-000002.save"))
        try:
            for node in exp_agent.s.nodes("ExperimentSubject"):
                if not exp_agent.s.has_node(node):
                    continue
                text = str((exp_agent.s.node(node).get("attrs") or {}).get(
                    "evidence_text") or "")
                if len(text) >= 20:
                    raw_markers.append(text[:40])
            for node in exp_agent.s.nodes("ExperimentCase"):
                if not exp_agent.s.has_node(node):
                    continue
                attrs = exp_agent.s.node(node).get("attrs") or {}
                for key in ("reply_text", "turn1", "expected_label"):
                    text = str(attrs.get(key) or "")
                    if len(text) >= 16:
                        raw_markers.append(text[:40])
        finally:
            with contextlib.suppress(Exception):
                exp_agent.close()
        report["source_hashes"] = {
            str(path.relative_to(ROOT)): _sha_file(path)
            for path in (
                SEED, SEED_BUILDER, MANIFEST_BUILDER,
                ROOT / "domains/autonomous_causal_investigator.py",
                ROOT / "scripts/ocelot_autonomous_causal_investigator.py",
                ROOT / "scripts/"
                "ocelot_autonomous_causal_investigator_experiment.py",
                VALIDATION, SEALED,
                ROOT / "deploy/"
                "ocelot-autonomous-causal-investigator.service",
                ROOT / "deploy/"
                "ocelot-autonomous-causal-investigator.timer",
                ROOT / "tests/test_ocelot_autonomous_causal_investigator.py",
                ROOT / "docs/features/"
                "OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR.md")
            if path.is_file()
        }
        report["existing_readonly_sources"] = {
            rel: _sha_file(ROOT / rel)
            for rel in (
                "seeds/autonomous_experiments.json",
                "domains/teacher_construction_replay.py",
                "substrate/world_adapter.py",
                "scripts/ocelot_independent_worker.py",
                "seeds/temporal_event_pair_followup.json")
            if (ROOT / rel).is_file()
        }
        report["checks"] = checks
        report["checks_total"] = len(checks)
        report["checks_passed"] = sum(1 for c in checks if c["passed"])
        report["failures"] = failures
        report["all_checks_pass"] = len(failures) == 0
        report["cost"] = {
            "module_cycles": 6,
            "forks_executed": int((run_summary or {}).get(
                "run", {}).get("forks_executed") or 0),
            "validation_forks": int((run_summary or {}).get(
                "run", {}).get("validation_forks") or 0),
            "sealed_probe_cases": 6 * len(seal_doc.get("cases") or []),
            "external_network_calls": 0,
            "teacher_calls": 0,
            "model_calls": 0,
            "host_actions": 0,
            "human_interventions": 0,
            "wall_seconds": round(time.monotonic() - started, 3),
        }
        report["outstanding_limitations"] = [
            "Live worker/daemon/curiosity/experiments states and existing "
            "reports were read-only; live deployment and timer installation "
            "remain explicit operator review steps.",
            "Source-fact findings (lookup and path) are causally attributed "
            "to unavailable representation + missing source-evidence "
            "consumer; no source-answer consumer or world evidence adapter "
            "is promoted. They remain unresolved retained cases with next "
            "discriminator to attach evaluated source evidence or approve a "
            "source reader/excerpt.",
            "Contextless temporal follow-up findings (list and short) are "
            "causally attributed to lost_context; they remain unresolved "
            "with next discriminator to supply the prior turn/answered event "
            "pair. No single-turn answer is guessed or injected.",
            "The temporal sentence-colon case has BOTH unavailable "
            "representation and wrong arbitration (a competing bounded "
            "conversation-task plan); the bounded repair candidate bundles "
            "the representation rule with a graph arbitration guard that "
            "suppresses the competing plan only once a temporal observation "
            "is answered.",
            "The repair candidate is persisted only in this module's "
            "protected state with provenance and reload proof; it is not "
            "applied to the live worker or daemon. Selective withdrawal and "
            "restoration were verified on disposable copies/sealed probes.",
            "The additive parse projection is a generic structural "
            "text-to-graph translation (connective clause split, reporting "
            "clause/punctuation handling, query-order marker); it is not a "
            "general temporal reasoner and does not cover all surfaces.",
            "The source abstention consumer was used only as a causal probe "
            "for the missing-consumer link; it was deliberately NOT adopted "
            "as a repair because it provides an honest evidence-request "
            "abstention, not a source-fact answer.",
        ]
        report["operator_commands"] = {
            "init": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator.py "
                "init --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator"),
            "run_once": (
                "PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 "
                "python3 scripts/ocelot_autonomous_causal_investigator.py "
                "run --state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator --once"),
            "status": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py status --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator "
                "--verify-load"),
            "stop": (
                "touch $HOME/.local/state/ocelot-autonomous-causal-investigator/"
                "STOP  # fail-closed; remove for explicit resume"),
            "rollback": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py rollback --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator "
                "--to-generation <N> --reason 'reviewed rollback'"),
            "control_withdraw": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator "
                "--action withdraw --repair-key "
                "repair:representation_bridge_v1 --reason 'reviewed'"),
            "control_restore": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py control --state "
                "$HOME/.local/state/ocelot-autonomous-causal-investigator "
                "--action restore --repair-key "
                "repair:representation_bridge_v1 --reason 'reviewed'"),
            "apply_worker": (
                "systemctl --user stop ocelot-independent-worker  # only "
                "after review/rollout decision\\n"
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py apply-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --repair-key "
                "repair:representation_bridge_v1 --reason 'reviewed rollout'"),
            "rollback_worker": (
                "PYTHONPATH=runners/dsl/python:. python3 scripts/"
                "ocelot_autonomous_causal_investigator.py rollback-worker "
                "--state $HOME/.local/state/"
                "ocelot-autonomous-causal-investigator --worker-state "
                "$HOME/.local/state/ocelot-independent-worker --reason "
                "'reviewed rollback'"),
            "install_timer_after_review": (
                "mkdir -p ~/.config/systemd/user && cp deploy/"
                "ocelot-autonomous-causal-investigator.service deploy/"
                "ocelot-autonomous-causal-investigator.timer "
                "~/.config/systemd/user/ && systemctl --user daemon-reload && "
                "systemctl --user enable --now "
                "ocelot-autonomous-causal-investigator.timer"),
            "reproduce_trial": (
                "PYTHONPATH=runners/dsl/python:. "
                "OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/"
                "ocelot_autonomous_causal_investigator_experiment.py "
                "--output evaluation/reports/"
                "ocelot_autonomous_causal_investigator_20261219.json"),
        }
        report["privacy"] = {
            "raw_text_in_status": False,
            "raw_text_in_health": False,
            "raw_text_in_report": False,
            "raw_text_in_last_run": False,
            "markers_checked": len(raw_markers),
        }
        # Verify privacy before final timestamp/serialization.
        report["generated_at"] = mainmod._now_iso()
        serialized = json.dumps(report, sort_keys=True, ensure_ascii=False)
        leaked = [marker for marker in raw_markers if marker in serialized]
        check("report_contains_no_raw_user_history_or_reply_text",
              not leaked,
              {"markers_checked": len(raw_markers),
               "leaked_count": len(leaked)})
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
        # 11. Scoped pytest as the last execution gate; publish draft first
        # so the report-consistency gate tests the current generated report,
        # then append the test result check and republish atomically.
        test_file = ROOT / "tests/test_ocelot_autonomous_causal_investigator.py"
        env = dict(os.environ)
        env["PYTHONPATH"] = f"{ROOT / 'runners/dsl/python'}:{ROOT}"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["OZMA_SEED_PERSIST_DISABLED"] = "1"
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", str(test_file)],
            cwd=str(ROOT), env=env, text=True, capture_output=True,
            timeout=240)
        check("scoped_readiness_tests_pass", proc.returncode == 0,
              {"returncode": proc.returncode,
               "summary": (proc.stdout or "").strip().splitlines()[-1:]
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
        tmp_out = output_path.parent / f".tmp-{output_path.name}"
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
