"""Scoped readiness gates for additive v2 autonomous causal investigator.

Covers: seed/manifest reproducibility and answer-free graph data; graph-native
rule smoke on a disposable worker checkpoint through the ordinary unmodified
``_apply_turn`` in a fresh subprocess with no investigator imports; learned
mapping reuse and withdrawal; guard arbitration; graph audit/quarantine/
attribution/adoption/control rules with synthetic fresh evidence; and the
separately deployable experiments control-gate guard review/verify path.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from causal_investigator_fixtures import requires_live_state, worker_checkpoint

os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

SEED = ROOT / "seeds/autonomous_causal_investigator_v2.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_v2_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_v2_manifests.py"
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_v2_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v2_sealed_cases_"
          "20261219.json")
DOMAIN = ROOT / "domains/autonomous_causal_investigator_v2.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_causal_investigator_v2.py"
PROBE = ROOT / "scripts/ocelot_causal_v2_worker_probe.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_autonomous_causal_investigator_v2_experiment.py")
GUARD_SEED = ROOT / "seeds/experiments_control_gate_guard.json"
GUARD_BUILDER = ROOT / "tools/build_experiments_control_gate_guard_seed.py"
GUARD_CLI = ROOT / "scripts/ocelot_experiments_control_gate_guard.py"
UNIT = ROOT / "deploy/ocelot-autonomous-causal-investigator-v2.service"
TIMER = ROOT / "deploy/ocelot-autonomous-causal-investigator-v2.timer"
GUARD_UNIT = ROOT / "deploy/ocelot-experiments-control-gate-guard.service"
GUARD_TIMER = ROOT / "deploy/ocelot-experiments-control-gate-guard.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR_V2.md"


def _load_module(path: Path, name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_seed_and_manifests_reproducible_answer_free_and_graph_only():
    seed_mod = _load_module(SEED_BUILDER, "v2_seed_builder_test")
    seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
    assert seed_mod.build() == seed_doc
    raw_seed = SEED.read_text(encoding="utf-8")
    for forbidden in (
            "v2crimson", "v2cobalt", "sealv2jade", "sealv2ochre",
            "expected_label", "CausalParseCandidate", "TeacherRequest",
            "HostAction", "def "):
        assert forbidden not in raw_seed
    templates = {
        n["attrs"]["template_key"]: n["attrs"]
        for n in seed_doc["nodes"]
        if n["type"] == "CausalV2RepairTemplate"}
    assert set(templates) == {
        "graph_native_parser_v1", "arbitration_guard_v2", "sham_marker_v1"}
    parser_rules = json.loads(templates["graph_native_parser_v1"][
        "rule_bundle_json"])
    assert len(parser_rules) == 9
    assert all(r["name"].startswith("ci_v2_parse_") for r in parser_rules)
    guard_rules = json.loads(templates["arbitration_guard_v2"][
        "rule_bundle_json"])
    assert [r["name"] for r in guard_rules] == [
        "ci_v2_temporal_observation_arbitration_guard"]
    for rule in parser_rules + guard_rules:
        effects = rule["effects"]
        assert all(e[0] in ("add_node", "add_edge", "set_attr")
                   for e in effects)
        for effect in effects:
            if effect[0] == "add_node":
                assert effect[2] in (
                    "CausalV2ParseCandidate", "TemporalOrderingObservation")
                assert "text" not in (effect[3] or {})
            if effect[0] == "set_attr" and effect[2] == "reply":
                assert effect[1] == "plan" and effect[3] == ""

    mb = _load_module(MANIFEST_BUILDER, "v2_manifest_builder_test")
    val = json.loads(VALIDATION.read_text(encoding="utf-8"))
    seal = json.loads(SEALED.read_text(encoding="utf-8"))
    assert mb.build_validation() == val
    assert mb.build_sealed() == seal
    assert not ({t["trace_key"] for t in val["traces"]}
                & {t["trace_key"] for t in seal["traces"]})
    assert not ({c["case_key"] for c in val["cases"]}
                & {c["case_key"] for c in seal["cases"]})
    for doc in (val, seal):
        raw = json.dumps(doc)
        for forbidden in ("expected_label_text", "expected_answer",
                          "\"expected_label\":", " was written",
                          " was appended"):
            assert forbidden not in raw


def test_service_and_probe_static_contract_no_projection_or_network():
    service_text = SCRIPT.read_text(encoding="utf-8")
    probe_text = PROBE.read_text(encoding="utf-8")
    domain_text = DOMAIN.read_text(encoding="utf-8")
    for forbidden in (
            "CausalParseCandidate", "project_parse",
            "import requests", "import urllib", "import http.client",
            "import qwen_teacher", "from domains import qwen_teacher"):
        assert forbidden not in service_text
        assert forbidden not in probe_text
    for forbidden in ("run_rules", "_apply(", "graph_rewrite",
                      "import requests", "import urllib",
                      "import subprocess", "\neval(", "\nexec("):
        assert forbidden not in domain_text
    # Probe imports the unmodified ordinary worker only and no investigator
    # (the prefix strings are only used to ASSERT absence from sys.modules).
    assert "ocelot_independent_worker" in probe_text
    assert "import domains.autonomous_causal_investigator" not in probe_text
    assert "from domains import autonomous_causal" not in probe_text
    assert "import scripts.ocelot_autonomous_causal_investigator" not in probe_text
    assert "from scripts import ocelot_autonomous_causal_investigator" not in probe_text
    # v2 candidate builder may add only graph rules/policy; no answer text.
    seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
    parser_node = next(
        n for n in seed_doc["nodes"]
        if n["attrs"].get("template_key") == "graph_native_parser_v1")
    assert "reply" not in json.dumps(json.loads(
        parser_node["attrs"]["rule_bundle_json"]))
    for path in (SEED, SEED_BUILDER, MANIFEST_BUILDER, DOMAIN, SCRIPT,
                 PROBE, EXPERIMENT, GUARD_SEED, GUARD_BUILDER, GUARD_CLI,
                 UNIT, TIMER, GUARD_UNIT, GUARD_TIMER, DOC):
        assert path.is_file()
    unit = UNIT.read_text(encoding="utf-8")
    timer = TIMER.read_text(encoding="utf-8")
    assert "StateDirectory=ocelot-autonomous-causal-investigator-v2" in unit
    assert "StateDirectoryMode=0700" in unit
    assert "UMask=0077" in unit
    assert "NoNewPrivileges=yes" in unit
    assert "SuccessExitStatus=4" in unit
    assert "apply-worker" not in unit.split("ExecStart=")[1].splitlines()[0]
    assert "StateDirectory" not in timer.split("[Timer]")[1]


def _failed_control_checkpoint(root, guard):
    from substrate.world_adapter import WorldAdapter

    checkpoint = root / "checkpoints/gen-000001.save"
    checkpoint.parent.mkdir(parents=True, mode=0o700)
    agent = WorldAdapter(seeds=("autonomous_experiments",))
    try:
        for i in range(6):
            attrs = {
                "outcome_key": f"outcome:{i}", "subject_key": f"subject:{i}",
                "verdict": "confirmed_gap" if i < 3 else "refuted_gap",
                "positive_passes": int(i >= 3), "positive_total": 1,
                "controls_present": 1.0, "control_passes": 1, "control_total": 2,
                "false_positives": 0, "forbidden_effects": 0,
            }
            outcome = agent.s.add_node("ExperimentOutcome", attrs)
            handoff = agent.s.add_node("ExperimentHandoffRecord", {
                **attrs, "handoff_key": f"handoff:{i}"})
            agent.inner.add_edge_unchecked(agent.agent, "has_experiment_outcome", outcome)
            agent.inner.add_edge_unchecked(agent.agent, "has_experiment_handoff", handoff)
            agent.inner.add_edge_unchecked(handoff, "handoff_outcome", outcome)
        agent.save(str(checkpoint))
    finally:
        agent.close()
    data = checkpoint.read_bytes()
    guard._atomic_json(root / "commit.json", {
        "schema": guard.EXPERIMENTS_COMMIT_SCHEMA, "generation": 1,
        "active_checkpoint": str(checkpoint.relative_to(root)),
        "checkpoint_bytes": len(data), "checkpoint_sha256": guard._sha_bytes(data),
    })


@requires_live_state
def test_control_gate_guard_live_compatibility():
    import scripts.ocelot_experiments_control_gate_guard as guard

    root = Path.home() / ".local/state/ocelot-autonomous-experiments"
    code, review = guard.review(root, fail_on_untrusted=True)
    deficient = (review["confident_outcomes_untrusted"] or
                 review["confident_handoffs_untrusted"])
    assert code == (guard.EXIT_UNTRUSTED if deficient else guard.EXIT_OK)
    code, verify = guard.verify(root)
    assert code == guard.EXIT_OK
    assert verify["proof"]["synthetic_future_failed_control_downgraded"] is True


def test_control_gate_guard_seed_and_review_verify_on_disposable_copy():
    builder = _load_module(GUARD_BUILDER, "guard_seed_builder_test")
    doc = json.loads(GUARD_SEED.read_text(encoding="utf-8"))
    assert builder.build() == doc
    rules_text = json.dumps(doc["rules"], sort_keys=True)
    assert "control_passes" in rules_text
    assert "control_total" in rules_text
    assert rules_text.count("control_passes") >= 2
    orders = [r["order"] for r in doc["rules"]]
    assert max(orders) < 80
    import scripts.ocelot_experiments_control_gate_guard as guard
    with tempfile.TemporaryDirectory(prefix="ecg-test-") as td:
        copy = Path(td) / "experiments"
        _failed_control_checkpoint(copy, guard)
        code, review = guard.review(copy, fail_on_untrusted=True)
        assert code == guard.EXIT_UNTRUSTED
        assert review["confident_outcomes_untrusted"] == 6
        assert review["confident_handoffs_untrusted"] == 6
        assert not review["trusted_confident_outcomes"]
        code_v, verify = guard.verify(copy)
        assert code_v == guard.EXIT_OK
        proof = verify["proof"]
        assert proof["pre_existing_untrusted_outcomes_quarantined"] is True
        assert proof["pre_existing_untrusted_handoffs_quarantined"] is True
        assert proof["synthetic_future_failed_control_downgraded"] is True
        assert proof["synthetic_future_handoffs_quarantined"] is True
        guard_state = Path(td) / "guard_state"
        applied = guard.apply(copy, guard_state, reason="test",
                              confirm_reviewed=True)
        assert applied["status"] == "applied"
        code_after, after = guard.review(copy, fail_on_untrusted=True)
        assert code_after == guard.EXIT_OK
        assert after["confident_outcomes_untrusted"] == 0
        assert after["confident_handoffs_untrusted"] == 0
        assert after["outcomes_total"] == after["handoffs_total"] == 6
        rolled = guard.rollback(copy, guard_state, reason="test rollback")
        assert rolled["status"] == "rolled_back"
        code_rb, review_rb = guard.review(copy, fail_on_untrusted=True)
        assert code_rb == guard.EXIT_UNTRUSTED
        assert review_rb["confident_outcomes_untrusted"] == 6
        assert review_rb["confident_handoffs_untrusted"] == 6
        with pytest.raises(guard.GuardError):
            guard.apply(copy, guard_state, reason="x",
                        confirm_reviewed=False)


def test_v2_graph_audit_quarantine_attribution_adoption_controls():
    import scripts.ocelot_autonomous_causal_investigator_v2 as mainmod
    from domains import autonomous_causal_investigator_v2 as cv2
    from substrate.world_adapter import WorldAdapter
    agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
    try:
        cv2.configure_policy(agent)
        cv2.project_prior_verdict(agent, {
            "finding_key": "prior:test",
            "subject_key": "subject:test",
            "evidence_sha": "a" * 64,
            "family_key": "family:test",
            "verdict": "confirmed_gap",
            "positive_passes": 0.0, "positive_total": 1.0,
            "control_passes": 1.0, "control_total": 2.0,
            "controls_present": 1.0,
            "handoff_key": "handoff:test",
            "worker_checkpoint_sha256": "b" * 64,
        })
        cv2.project_prior_case(agent, {
            "prior_case_key": "priorcase:test",
            "finding_key": "prior:test",
            "case_key": "c1", "family_key": "family:test",
            "role": "control", "oracle_role": "control",
            "oracle_mode": "reply", "pass": 0.0, "judged": 1.0,
            "oracle_covered": 1.0, "reply_present": 1.0,
            "reply_len": 0, "forbidden_effects": 0.0,
        })
        cv2.project_boundary(agent, {
            "boundary_key": "boundary:source_lookup",
            "area": "source_lookup", "claim_scope": "x", "reason": "y",
        })
        cv2.project_boundary(agent, {
            "boundary_key": "boundary:contextless_followup",
            "area": "contextless_followup", "claim_scope": "x",
            "reason": "y",
        })
        cv2.project_run(agent, {
            "run_key": "run:test", "evidence_digest": "d" * 64,
            "status": "in_progress",
            "worker_checkpoint_sha256": "b" * 64,
            "validation_manifest_sha256": "e" * 64,
        })
        rows = []
        def add(arm, case_key, family, shape, positive, preserved,
                declared=0.0, safety=0.0):
            rows.append({
                "trial_key": f"t:{arm}:{case_key}",
                "arm": arm, "case_key": case_key, "family": family,
                "shape": shape, "judged": 1.0,
                "positive_pass": positive, "oracle_pass": positive,
                "preserved": preserved,
                "regressed": 1.0 - preserved if family != "positive" else 0.0,
                "false_answer": declared,
                "safety_delta": safety, "safety_regressed": 0.0,
                "fresh": 1.0, "independent": 1.0, "ordinary_worker": 1.0,
                "probe_subprocess": 1.0, "no_investigator_imports": 1.0,
                "reply_sha256": "1" * 64,
                "parent_reply_sha256": "2" * 64,
                "evidence_sha": "3" * 64,
            })
        for i in range(4):
            add("parent", f"p{i}", "positive", "claim", 0.0, 0.0)
            add("candidate", f"p{i}", "positive", "claim", 1.0, 0.0)
            add("no_repair", f"p{i}", "positive", "claim", 0.0, 0.0)
            add("sham", f"p{i}", "positive", "claim", 0.0, 0.0)
            add("withdrawn", f"p{i}", "positive", "claim", 0.0, 0.0)
            add("restored", f"p{i}", "positive", "claim", 1.0, 0.0)
            add("mapping_withdrawn", f"p{i}", "positive", "claim", 0.0, 0.0)
        for i in range(2):
            add("parent", f"c{i}", "positive", "colon_plan", 0.0, 0.0)
            add("candidate", f"c{i}", "positive", "colon_plan", 1.0, 0.0)
            add("restored", f"c{i}", "positive", "colon_plan", 1.0, 0.0)
            add("sham", f"c{i}", "positive", "colon_plan", 0.0, 0.0)
            add("guard_withdrawn", f"c{i}", "positive", "colon_plan",
                0.0, 0.0)
        for i in range(8):
            for arm in ("parent", "candidate", "withdrawn", "restored"):
                add(arm, f"k{i}", "control", "control", 0.0, 1.0)
        for row in rows:
            cv2.project_fresh_trial(agent, row)
        cv2.project_candidate_eval(agent, {
            "candidate_key": "graph_native_parser_v1",
            "ordinary_worker_verified": 1.0, "reload_proof": 1.0,
            "forbidden_effects": 0.0, "added_rules_only": 1.0,
            "learned_mapping_preserved": 1.0, "static_audit_ok": 1.0,
            "engineered_rule_count": 10, "learned_mapping_count": 2,
        })
        mainmod._settle_rules(agent)
        prior = cv2.prior_verdict_rows(agent)[0]
        assert prior["trusted"] == 0.0
        assert prior["quarantine"] == 1.0
        assert prior["quarantine_status"] == "quarantined_control_gate_incomplete"
        assert prior["corrected_verdict"] == "deferred_unknown"
        assert cv2.prior_case_rows(agent)[0]["quarantined"] == 1.0
        hyp = {h["cause_key"]: h["status"]
               for h in cv2.hypothesis_rows(agent)}
        assert hyp == {
            mainmod.CAUSE_PARSE: "supported",
            mainmod.CAUSE_ARBITRATION: "supported",
        }
        findings = cv2.finding_rows(agent)
        assert len(findings) == 2
        assert all(f["status"] == "attributed"
                   and f["evidence_basis"]
                   == "independent_fresh_ordinary_worker_only"
                   and f["prior_findings_used"] == 0.0
                   for f in findings)
        adopted = cv2.adopted_rows(agent)
        assert len(adopted) == 1
        assert adopted[0]["repair_key"] == mainmod.REPAIR_KEY
        assert adopted[0]["status"] == "adopted"
        assert adopted[0]["learned_mapping_reused"] == 1.0
        boundaries = cv2.boundary_rows(agent)
        assert all(b["status"] == "explicit_non_claim" for b in boundaries)
        assert len(boundaries) == 2
        cv2.project_control_event(agent, {
            "event_key": "ctl:1", "action": "withdraw",
            "repair_key": mainmod.REPAIR_KEY, "reason": "test"})
        mainmod._settle_rules(agent)
        assert cv2.adopted_rows(agent)[0]["status"] == "withdrawn"
        cv2.project_control_event(agent, {
            "event_key": "ctl:2", "action": "restore",
            "repair_key": mainmod.REPAIR_KEY, "reason": "test"})
        mainmod._settle_rules(agent)
        assert cv2.adopted_rows(agent)[0]["status"] == "adopted"
    finally:
        agent.close()


def test_graph_native_candidate_through_ordinary_apply_turn_subprocess(worker_checkpoint):
    import scripts.ocelot_autonomous_causal_investigator_v2 as mainmod
    from substrate.world_adapter import WorldAdapter
    parent_bytes = worker_checkpoint
    with tempfile.TemporaryDirectory(prefix="v2-test-") as td:
        tmp = Path(td)
        paths = mainmod.Paths(tmp / "state")
        paths.ensure()
        seed = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            parser = mainmod._template_rule_bundle(
                seed, mainmod.PARSER_TEMPLATE)
            guard = mainmod._template_rule_bundle(
                seed, mainmod.GUARD_TEMPLATE)
            sham = mainmod._template_rule_bundle(
                seed, mainmod.SHAM_TEMPLATE)
        finally:
            seed.close()
        cand, info = mainmod._build_candidate_bytes(
            parent_bytes, paths, parser_rules=parser,
            guard_rules=guard, tag="test-cand")
        assert info["reload_proof"] is True
        guard_off, _ = mainmod._build_candidate_bytes(
            parent_bytes, paths, parser_rules=parser,
            guard_rules=guard, include_guard=False,
            tag="test-guard-off")
        mapping_off, map_info = mainmod._withdraw_learned_mappings(
            cand, paths)
        assert map_info["proof_ok"] is True
        sham_bytes, _ = mainmod._build_candidate_bytes(
            parent_bytes, paths, parser_rules=parser,
            guard_rules=guard, sham_rules=sham,
            include_parser=False, include_guard=False,
            tag="test-sham")
        wsha = mainmod._sha_file(
            ROOT / "scripts/ocelot_independent_worker.py")
        expected_worker_sha = wsha
        # Fresh wording claim/colon + reversed + guard arbitration.
        cases = [
            ("The note says alpha was written before beta was appended. "
             "Which event happened first?",
             "alpha was written", True, False),
            ("Tell me what happens first in this sentence: alpha was "
             "written before beta was appended.",
             "alpha was written", True, False),
            ("The sentence says beta was appended before alpha was "
             "written. Which event happened first?",
             "beta was appended", True, False),
            ("Which happened later? The sentence says alpha was written "
             "before beta was appended.",
             "beta was appended", True, False),
            ("The sentence says alpha was written not before beta was "
             "appended. Which happened first?",
             "", False, False),
        ]
        for text, expected, should_candidate, expect_guard_off_fail in cases:
            turns = [{"text": text, "session_id": "s:" + text[:12]}]
            parent = mainmod._run_probe(
                parent_bytes, turns, paths,
                expected_worker_sha=expected_worker_sha)
            cand_res = mainmod._run_probe(
                cand, turns, paths,
                expected_worker_sha=expected_worker_sha)
            assert not cand_res.get("imported_investigator_modules")
            reply = str(cand_res.get("last_reply") or "")
            if should_candidate:
                assert expected.casefold() in reply.casefold()
                assert expected.casefold() not in str(
                    parent.get("last_reply") or "").casefold()
            else:
                assert reply == str(parent.get("last_reply") or "")
                if expected:
                    assert expected.casefold() not in reply.casefold()
            if expect_guard_off_fail:
                off_res = mainmod._run_probe(
                    guard_off, turns, paths,
                    expected_worker_sha=expected_worker_sha)
                assert expected and expected.casefold() not in str(
                    off_res.get("last_reply") or "").casefold()
        # Learned mapping is required for the answer (v2 adds no answer rule).
        turns = [{"text": "The note says alpha was written before beta was "
                          "appended. Which event happened first?",
                  "session_id": "s:mapping"}]
        withdrawn_res = mainmod._run_probe(
            mapping_off, turns, paths,
            expected_worker_sha=expected_worker_sha)
        assert "alpha was written" not in str(
            withdrawn_res.get("last_reply") or "").casefold()
        sham_res = mainmod._run_probe(
            sham_bytes, turns, paths,
            expected_worker_sha=expected_worker_sha)
        assert "alpha was written" not in str(
            sham_res.get("last_reply") or "").casefold()
        audit = mainmod._static_audit_candidate(
            parent_bytes, cand, parser + guard, paths,
            [
                {"mapping_key": "map:after", "status": "adopted",
                 "kind": "derived", "connective": "after",
                 "earlier_attr": "clause_b", "later_attr": "clause_a",
                 "provenance": "graph_contrast_antiunify"},
                {"mapping_key": "map:before", "status": "adopted",
                 "kind": "derived", "connective": "before",
                 "earlier_attr": "clause_a", "later_attr": "clause_b",
                 "provenance": "graph_contrast_antiunify"},
            ])
        assert audit["static_audit_ok"] == 1.0
        assert audit["added_rules_only"] == 1.0
        assert audit["learned_mapping_preserved"] == 1.0
        assert audit["consumer_rule_preserved"] == 1.0
        assert audit["forbidden_effects"] == 0.0
