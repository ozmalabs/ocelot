"""Scoped readiness gates for autonomous causal localisation and repair.

Covers deterministic seed/manifests, no live phrases/answer labels,
mechanical adapter/domain boundaries, deploy-unit isolation, privacy-safe
readbacks, graph-rule smoke for audit/hypothesis/attribution/retention and
report structural/source-hash gates without writing live state.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

SEED = ROOT / "seeds/autonomous_causal_investigator.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_manifests.py"
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_sealed_cases_20261219.json")
DOMAIN = ROOT / "domains/autonomous_causal_investigator.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_causal_investigator.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_autonomous_causal_investigator_experiment.py")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_20261219.json")
UNIT = ROOT / "deploy/ocelot-autonomous-causal-investigator.service"
TIMER = ROOT / "deploy/ocelot-autonomous-causal-investigator.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR.md"


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_seed_is_reproducible_structural_and_answer_free():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    builder = _load(SEED_BUILDER, "build_causal_seed_test")
    assert builder.build() == seed
    assert seed["id"] == "autonomous_causal_investigator"
    assert seed["version"] == "1.0.0"
    assert seed["depends_on"] == []
    names = {r["name"] for r in seed["rules"]}
    assert {
        "ci_audit_prior_control_failed",
        "ci_hypothesis_unavailable_representation",
        "ci_hypothesis_missing_consumer",
        "ci_hypothesis_lost_context",
        "ci_hypothesis_wrong_arbitration",
        "ci_hypothesis_evaluator_defect",
        "ci_hypothesis_supported_by_interventions",
        "ci_hypothesis_falsified_by_interventions",
        "ci_create_attributed_cause_finding",
        "ci_mark_repairable_representation_finding",
        "ci_retain_case",
        "ci_propose_representation_bridge",
        "ci_propose_competing_surface_order",
        "ci_adopt_derived_repair",
        "ci_reject_competing_proposal",
        "ci_reject_no_gain_proposal",
        "ci_withdraw_adopted_repair",
        "ci_restore_adopted_repair",
        "ci_retained_after_candidate_persisted",
        "ci_next_action_for_retained",
    } <= names
    raw = SEED.read_text(encoding="utf-8")
    for forbidden in (
            "Mara ate lunch", "Jo arrived", "MAX_TOOL_OUTPUT",
            "read_repo_file", "TeacherRequest setting", "def ",
            "evidence_text", "expected_label"):
        assert forbidden not in raw, forbidden
    edge_types = {p["edge_type"] for p in seed["productions"]}
    assert {
        "has_causal_policy", "has_causal_prior_finding",
        "has_causal_prior_case", "has_causal_source_fact",
        "has_causal_case", "has_causal_stage_fact",
        "has_causal_hypothesis", "has_causal_intervention",
        "has_causal_cause_finding", "has_causal_retained_case",
        "has_causal_repair_proposal", "has_causal_validation_result",
        "has_causal_validation_score", "has_causal_validation_run",
        "has_causal_adopted_repair", "has_causal_control_event",
        "has_causal_next_action", "has_causal_repair_template",
        "has_causal_run",
    } <= edge_types
    assert len(seed["productions"]) >= 20
    templates = {n["attrs"]["template_key"] for n in seed["nodes"]
                 if n["type"] == "CausalRepairTemplate"}
    assert {
        "representation_bridge_v1", "surface_order_v1",
        "source_abstention_v1", "temporal_arbitration_guard_v1",
    } <= templates


def test_manifests_reproducible_frozen_and_disjoint_no_answers():
    builder = _load(MANIFEST_BUILDER, "build_causal_manifests_test")
    val = json.loads(VALIDATION.read_text(encoding="utf-8"))
    seal = json.loads(SEALED.read_text(encoding="utf-8"))
    assert builder.build_validation() == val
    assert builder.build_sealed() == seal
    assert val["frozen_before_trial"] is True
    assert seal["frozen_before_trial"] is True
    assert not ({t["trace_key"] for t in val["traces"]}
                & {t["trace_key"] for t in seal["traces"]})
    assert not ({c["case_key"] for c in val["cases"]}
                & {c["case_key"] for c in seal["cases"]})
    for case in val["cases"] + seal["cases"]:
        assert "expected_surface" not in case
        assert "expected_phrase" not in case
        assert "answer" not in json.dumps(case).lower()
    raw = (VALIDATION.read_text(encoding="utf-8")
           + SEALED.read_text(encoding="utf-8"))
    for forbidden in ("Mara ate lunch", "Jo arrived", "MAX_TOOL_OUTPUT",
                      "read_repo_file"):
        assert forbidden not in raw


def test_domain_is_mechanical_and_script_has_no_network_or_live_apply_defaults():
    domain_text = DOMAIN.read_text(encoding="utf-8")
    for token in ("run_rules", "_apply", "graph_rewrite", "import requests",
                  "urllib", "subprocess", "qwen_teacher", "eval(", "exec("):
        assert token not in domain_text, token
    script_text = SCRIPT.read_text(encoding="utf-8")
    for token in ("import requests", "import urllib", "import http.client",
                  "import subprocess", "os.system", "eval(", "exec(",
                  "import qwen_teacher", "from domains import qwen_teacher"):
        assert token not in script_text, token
    exp_text = EXPERIMENT.read_text(encoding="utf-8")
    assert "apply-worker" in exp_text
    assert "live_state_touched" in exp_text
    # Service/timer run only the bounded `run` command; apply-worker is not
    # the timer path.
    unit_text = UNIT.read_text(encoding="utf-8")
    exec_line = unit_text.split("ExecStart=")[1].splitlines()[0]
    assert " run " in exec_line and "--once" in exec_line
    assert "apply-worker" not in exec_line
    assert "StateDirectory=ocelot-autonomous-causal-investigator" in unit_text
    assert "StateDirectoryMode=0700" in unit_text
    assert "UMask=0077" in unit_text
    assert "NoNewPrivileges=yes" in unit_text
    assert "SuccessExitStatus=4" in unit_text
    timer_text = TIMER.read_text(encoding="utf-8")
    assert "StateDirectory" not in timer_text.split("[Timer]")[1]
    doc_text = DOC.read_text(encoding="utf-8")
    for needle in (
            "scripts/ocelot_autonomous_causal_investigator.py init",
            "scripts/ocelot_autonomous_causal_investigator.py run",
            "scripts/ocelot_autonomous_causal_investigator.py status",
            "scripts/ocelot_autonomous_causal_investigator.py rollback",
            "scripts/ocelot_autonomous_causal_investigator.py control",
            "scripts/ocelot_autonomous_causal_investigator.py apply-worker",
            "scripts/ocelot_autonomous_causal_investigator_experiment.py",
            "ocelot-autonomous-causal-investigator.timer",
            "STOP", "Known limits"):
        assert needle in doc_text, needle


def test_mechanical_parser_and_shape_features_generic():
    import scripts.ocelot_autonomous_causal_investigator as mod
    c1 = mod.extract_temporal_pair(
        "The sentence says alpha wrote beta before gamma appended delta.")
    assert c1 and c1["connective"] == "before"
    assert c1["clause_a"] == "alpha wrote beta"
    assert c1["clause_b"] == "gamma appended delta"
    c2 = mod.extract_temporal_pair(
        'In "omega wrote sigma after tau appended rho", which event happened first?')
    assert c2 and c2["connective"] == "after"
    assert c2["clause_a"] == "omega wrote sigma"
    assert c2["clause_b"] == "tau appended rho"
    c3 = mod.extract_temporal_pair(
        "Tell me what happens first in this sentence: "
        "I saved the file before I closed the editor.")
    assert c3 and c3["connective"] == "before"
    assert c3["clause_a"] == "I saved the file"
    assert c3["clause_b"] == "I closed the editor"
    assert mod.extract_parse_candidate(
        "Which of those happened later?") is None
    assert mod.mechanical_shape(
        "Which happened first: alpha wrote beta or gamma appended delta? "
        "The sentence says alpha wrote beta before gamma appended delta.")[
        "shape_temporal_pair"] == 1.0


def test_graph_rule_smoke_audit_hypothesis_retention_and_no_diagnosis():
    os.environ["OZMA_SEED_PERSIST_DISABLED"] = "1"
    from substrate.world_adapter import WorldAdapter
    from domains import autonomous_causal_investigator as ci
    agent = WorldAdapter(seeds=("autonomous_causal_investigator",))
    try:
        ci.configure_policy(agent)
        # Prior finding with failed controls -> evaluator defect audit.
        ci.project_prior_finding(agent, {
            "finding_key": "prior:smoke",
            "subject_key": "subj:smoke",
            "evidence_sha": "a" * 64,
            "verdict": "confirmed_gap",
            "positive_passes": 0.0, "positive_total": 1.0,
            "control_passes": 1.0, "control_total": 2.0,
            "controls_present": 1.0,
        })
        # Case with a temporal pair but no observation -> competing
        # unavailable_representation and evaluator hypotheses.
        ci.project_case(agent, {
            "case_key": "case:smoke",
            "evidence_sha": "b" * 64,
            "evidence_text": "Which happened first: X before Y?",
            "shape_temporal_pair": 1.0,
            "shape_context_followup": 0.0,
            "shape_source_request": 0.0,
            "observation_count": 0,
            "reply_present": 1.0,
            "consumer_present": 1.0,
            "competing_plan_present": 1.0,
            "evidence_digest": "digest-smoke",
        })
        assert agent.inner.run_rules(max_steps=8000) >= 0
        rows = ci.prior_finding_rows(agent)
        assert rows and rows[0]["audit_status"] == (
            "evaluator_defect_control_gate_incomplete")
        assert rows[0]["trusted"] == 0.0
        assert rows[0]["corrected_verdict"] == "deferred_unknown"
        hyps = ci.hypothesis_rows(agent)
        causes = {h["cause_key"] for h in hyps}
        assert {"unavailable_representation", "wrong_arbitration",
                "evaluator_defect"} <= causes
        # No intervention evidence yet: no cause attributed / proposal.
        for _ in range(3):
            agent.inner.run_rules(max_steps=8000)
        assert ci.graph_counts(agent)["cause_findings"] == 0
        assert ci.graph_counts(agent)["proposals"] == 0
        retained = ci.retained_rows(agent)
        assert len(retained) == 1
        assert retained[0]["next_discriminator"] == (
            "validate_representation_bridge_candidate")
        # Shape-free case produces no capability hypothesis (no-diagnosis).
        nd = WorldAdapter(seeds=("autonomous_causal_investigator",))
        try:
            ci.configure_policy(nd)
            ci.project_case(nd, {
                "case_key": "case:nd", "evidence_sha": "c" * 64,
                "shape_temporal_pair": 0.0, "shape_context_followup": 0.0,
                "shape_source_request": 0.0, "observation_count": 0,
                "reply_present": 0.0, "competing_plan_present": 0.0,
                "evidence_digest": "nd",
            })
            for _ in range(3):
                nd.inner.run_rules(max_steps=4000)
            assert ci.graph_counts(nd)["cause_findings"] == 0
            assert ci.graph_counts(nd)["proposals"] == 0
            assert ci.graph_counts(nd)["adopted_repairs"] == 0
        finally:
            nd.close()
    finally:
        agent.close()


def test_existing_frozen_report_if_present_is_consistent_and_private():
    if not REPORT.is_file():
        pytest.skip("trial report not generated yet")
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot.autonomous_causal_investigator_evaluation.v1")
    assert report["all_checks_pass"] is True
    assert report["live_state_touched"] is False
    assert report["service_enabled"] is False
    assert report["live_state"]["unchanged"] is True
    assert report["live_state"]["before"] == report["live_state"]["after"]
    assert report["source_audit_facts"]
    assert report["repair_adapter"]["mode"] == "additive_family_adapter"
    assert report["surfaces"]["live_daemon"]["contacted"] is False
    assert report["prior_finding_audit"]["findings"]
    for f in report["prior_finding_audit"]["findings"]:
        assert f["audit_status"] == (
            "evaluator_defect_control_gate_incomplete")
        assert f["trusted"] == 0.0
        assert f["corrected_verdict"] == "deferred_unknown"
        assert f["control_passes"] < f["control_total"]
        assert f["positive_passes"] == 0.0
    assert report["fresh_reproduction"]["cases"]
    for k, v in report["sealed_probes"].items():
        if isinstance(v, dict) and "positive_passes" in v:
            assert v["positive_passes"] in {0, 2, 4}
    assert report["sealed_probes"]["parent"]["positive_passes"] == 0
    assert report["sealed_probes"]["candidate"]["positive_passes"] == 4
    assert report["sealed_probes"]["withdrawn"]["positive_passes"] == 0
    assert report["sealed_probes"]["restored"]["positive_passes"] == 4
    # Source hashes bind the report to this module's sources.
    for rel, digest in report["source_hashes"].items():
        path = ROOT / rel
        if path.is_file():
            assert _sha(path) == digest, rel
    text = REPORT.read_text(encoding="utf-8")
    for marker in ("Mara ate lunch", "Jo arrived", "MAX_TOOL_OUTPUT",
                   "read_repo_file"):
        assert marker not in text
