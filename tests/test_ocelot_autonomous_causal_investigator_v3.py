"""Scoped readiness gates for additive v3 session-partition investigator.

Covers: seed/manifest reproducibility and answer-free graph data; static
contracts (no projection/import/monkeypatch/network); full graph + learned
mapping + scoped-replacement static audit; real ordinary-worker fresh
subprocess session isolation (quoted/claim/colon A->B), same-session follow-up
full answers, A->B->A round trip and missing context; causal withdrawal arm;
and graph adoption/control rules on a disposable state.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest
from causal_investigator_fixtures import worker_checkpoint

os.environ.setdefault("OZMA_SEED_PERSIST_DISABLED", "1")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

ROOT = Path(__file__).resolve().parents[1]
pytest.importorskip("substrate_rs")

SEED = ROOT / "seeds/autonomous_causal_investigator_v3.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_causal_investigator_v3_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_causal_investigator_v3_manifests.py"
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
DOMAIN = ROOT / "domains/autonomous_causal_investigator_v3.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_causal_investigator_v3.py"
PROBE = ROOT / "scripts/ocelot_causal_v3_worker_probe.py"
EXPERIMENT = (ROOT / "scripts/"
              "ocelot_autonomous_causal_investigator_v3_experiment.py")
UNIT = ROOT / "deploy/ocelot-autonomous-causal-investigator-v3.service"
TIMER = ROOT / "deploy/ocelot-autonomous-causal-investigator-v3.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_CAUSAL_INVESTIGATOR_V3.md"


def _load_module(path: Path, name: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_v3_seed_and_manifests_reproducible_answer_free_and_graph_only():
    seed_mod = _load_module(SEED_BUILDER, "v3_seed_builder_test")
    seed_doc = json.loads(SEED.read_text(encoding="utf-8"))
    assert seed_mod.build() == seed_doc
    raw_seed = SEED.read_text(encoding="utf-8")
    for forbidden in (
            "v3valtide", "v3valglint", "v3sealprism", "v3sealflint",
            "v2crimson", "sealv2jade", "expected_label", "CausalParseCandidate",
            "TeacherRequest", "HostAction", "def "):
        assert forbidden not in raw_seed
    templates = {
        n["attrs"]["template_key"]: n["attrs"]
        for n in seed_doc["nodes"]
        if n["type"] == "CausalV3RepairTemplate"}
    assert set(templates) == {
        "session_partition_v3", "session_consumer_guard_v3"}
    session_rules = json.loads(
        templates["session_partition_v3"]["rule_bundle_json"])
    assert len(session_rules) == 10
    assert all(r["name"].startswith("ci_v3_") for r in session_rules)
    for rule in session_rules:
        effects = rule["effects"]
        assert all(e[0] in ("add_node", "add_edge", "set_attr", "del_edge")
                   for e in effects)
        for effect in effects:
            if effect[0] == "add_node":
                assert effect[2] == "TemporalOrderingObservation"
                assert "text" not in (effect[3] or {})
            if effect[0] == "set_attr":
                assert effect[2] != "text"
                if effect[2] in ("clause_a", "clause_b"):
                    assert effect[3] == ""
    guard = templates["session_consumer_guard_v3"]
    assert json.loads(guard["replace_observation_rule_names_json"]) == [
        "asr_consumer_derived", "apply_after_event_pair_followup",
        "iu_apply_retained_after_ordering_construction"]
    assert "asr_consumer_derived" not in json.dumps(session_rules)

    mb = _load_module(MANIFEST_BUILDER, "v3_manifest_builder_test")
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
    # V2 artifacts remain present and untouched by v3 tooling.
    assert V2_VALIDATION.is_file() and V2_SEALED.is_file()


def test_v3_static_contract_and_deploy_units():
    service_text = SCRIPT.read_text(encoding="utf-8")
    probe_text = PROBE.read_text(encoding="utf-8")
    domain_text = DOMAIN.read_text(encoding="utf-8")
    for forbidden in (
            "CausalParseCandidate", "project_parse",
            "import requests", "import urllib", "import http.client",
            "import qwen_teacher", "from domains import qwen_teacher",
            "monkeypatch"):
        assert forbidden not in service_text
        assert forbidden not in probe_text
    for forbidden in ("run_rules", "_apply(", "graph_rewrite",
                      "import requests", "import urllib",
                      "import subprocess", "\neval(", "\nexec("):
        assert forbidden not in domain_text
    assert "ocelot_independent_worker" in probe_text
    assert "import domains.autonomous_causal_investigator" not in probe_text
    assert "from domains import autonomous_causal" not in probe_text
    assert "import scripts.ocelot_autonomous_causal_investigator" not in probe_text
    assert "from scripts import ocelot_autonomous_causal_investigator" not in probe_text
    # Full-answer matcher rejects substring/prefix replies.
    import scripts.ocelot_autonomous_causal_investigator_v3 as mainmod
    expected = "alpha happened first."
    assert mainmod._full_answer_matches(expected, expected) is True
    assert mainmod._full_answer_matches(
        "IndependentCausal: " + expected, expected) is False
    assert mainmod._full_answer_matches(
        "The report says " + expected, expected) is False
    assert mainmod._full_answer_matches("something " + expected, expected) is False
    for path in (SEED, SEED_BUILDER, MANIFEST_BUILDER, DOMAIN, SCRIPT,
                 PROBE, EXPERIMENT, UNIT, TIMER, DOC, VALIDATION, SEALED):
        assert path.is_file()
    unit = UNIT.read_text(encoding="utf-8")
    timer = TIMER.read_text(encoding="utf-8")
    assert "StateDirectory=ocelot-autonomous-causal-investigator-v3" in unit
    assert "StateDirectoryMode=0700" in unit
    assert "UMask=0077" in unit
    assert "NoNewPrivileges=yes" in unit
    assert "SuccessExitStatus=4" in unit
    assert "apply-worker" not in unit.split("ExecStart=")[1].splitlines()[0]
    assert "StateDirectory" not in timer.split("[Timer]")[1]
    assert "zero-total-session-leak" in timer or "zero" in timer.lower()


def test_v3_adoption_and_control_rules_graph_native():
    import scripts.ocelot_autonomous_causal_investigator_v3 as mainmod
    from domains import autonomous_causal_investigator_v3 as cv3
    from substrate.world_adapter import WorldAdapter
    agent = WorldAdapter(seeds=(mainmod.SEED_ID,))
    try:
        cv3.configure_policy(agent)
        cv3.project_candidate_eval(agent, {
            "candidate_key": mainmod.SESSION_TEMPLATE,
            "eligible": 1.0, "ordinary_worker_verified": 1.0,
            "reload_proof": 1.0, "forbidden_effects": 0.0,
            "learned_mapping_preserved": 1.0, "full_graph_preserved": 1.0,
            "scoped_replacement_ok": 1.0, "static_audit_ok": 1.0,
            "engineered_rule_count": 24, "learned_mapping_count": 2,
        })
        cv3.project_session_leak_gate(agent, {
            "gate_key": "gate:session_partition_v3",
            "total_session_leaks": 0.0, "new_session_leaks": 0.0,
            "parent_session_leaks": 2.0, "v2_only_session_leaks": 3.0,
            "full_answer_verified": 1.0, "session_cases_checked": 9,
        })
        mainmod._settle_rules(agent)
        adopted = cv3.adopted_rows(agent)
        assert len(adopted) == 1
        assert adopted[0]["repair_key"] == mainmod.REPAIR_KEY
        assert adopted[0]["status"] == "adopted"
        cv3.project_control_event(agent, {
            "event_key": "ctl:1", "action": "withdraw",
            "repair_key": mainmod.REPAIR_KEY, "reason": "test"})
        mainmod._settle_rules(agent)
        assert cv3.adopted_rows(agent)[0]["status"] == "withdrawn"
        cv3.project_control_event(agent, {
            "event_key": "ctl:2", "action": "restore",
            "repair_key": mainmod.REPAIR_KEY, "reason": "test"})
        mainmod._settle_rules(agent)
        assert cv3.adopted_rows(agent)[0]["status"] == "adopted"
    finally:
        agent.close()


def test_v3_graph_native_session_partition_through_ordinary_worker_subprocess(worker_checkpoint):
    import scripts.ocelot_autonomous_causal_investigator_v3 as mainmod
    from domains import autonomous_causal_investigator_v3 as cv3
    from substrate.world_adapter import WorldAdapter
    parent_bytes = worker_checkpoint
    with tempfile.TemporaryDirectory(prefix="v3-test-") as td:
        tmp = Path(td)
        paths = mainmod.Paths(tmp / "state")
        paths.ensure()
        seed = WorldAdapter(seeds=(mainmod.SEED_ID,))
        try:
            cv3.configure_policy(seed)
            parser, _ = mainmod._template_bundle(
                seed, mainmod.PARSER_TEMPLATE, kind="v2")
            guard, _ = mainmod._template_bundle(
                seed, mainmod.GUARD_TEMPLATE, kind="v2")
            session, _ = mainmod._template_bundle(
                seed, mainmod.SESSION_TEMPLATE, kind="v3")
            guard_spec = mainmod._guard_spec(seed)
        finally:
            seed.close()
        cand, info = mainmod._build_candidate_bytes(
            parent_bytes, paths, v2_parser_rules=parser,
            v2_guard_rules=guard, v3_session_rules=session,
            guard_spec=guard_spec, tag="test-cand")
        assert info["reload_proof"] is True
        assert info["engineered_rule_count"] == 24
        withdrawn, winfo = mainmod._build_candidate_bytes(
            parent_bytes, paths, v2_parser_rules=parser,
            v2_guard_rules=guard, v3_session_rules=session,
            guard_spec=guard_spec, include_session=False,
            session_policy_status="withdrawn", tag="test-withdrawn")
        assert winfo["reload_proof"] is True
        inspect = mainmod._inspect_worker_bytes(parent_bytes, paths)
        audit = mainmod._static_audit_candidate(
            parent_bytes, cand, info, paths,
            inspect["adopted_mappings"], guard_spec)
        assert audit["static_audit_ok"] == 1.0
        assert audit["full_graph_preserved"] == 1.0
        assert audit["learned_mapping_preserved"] == 1.0
        assert audit["scoped_replacement_ok"] == 1.0
        assert audit["forbidden_effects"] == 0.0
        assert audit["graph_diff_summary"]["nodes_removed"] == 0
        assert audit["graph_diff_summary"]["nodes_changed"] == 0
        assert audit["graph_diff_summary"]["edges_removed"] == 0
        assert audit["graph_diff_summary"]["edges_changed"] == 0
        assert all(r["body_preserved"] and r["where_guard_applied"]
                   for r in audit["replacement_rules"])
        wsha = mainmod._sha_file(
            ROOT / "scripts/ocelot_independent_worker.py")
        manifest = json.loads(VALIDATION.read_text(encoding="utf-8"))
        msha = mainmod._sha_file(VALIDATION)
        labels = {
            t["trace_key"]: mainmod._execute_trace(paths, t)
            for t in manifest["traces"]
        }
        session_filter = lambda c: str(c.get("shape", "")).startswith(
            "session_")
        parent_rows, parent_probes = mainmod._run_manifest_arm(
            paths, manifest, msha, labels_by_trace=labels, arm="parent",
            checkpoint_bytes=parent_bytes, expected_worker_sha=wsha,
            timeout=120, case_filter=session_filter)
        parent_by_key = {r["case_key"]: r for r in parent_rows}
        cand_rows, _ = mainmod._run_manifest_arm(
            paths, manifest, msha, labels_by_trace=labels, arm="candidate",
            checkpoint_bytes=cand, expected_worker_sha=wsha,
            timeout=120, parent_probes=parent_probes,
            parent_rows_by_key=parent_by_key, case_filter=session_filter)
        withdrawn_rows, _ = mainmod._run_manifest_arm(
            paths, manifest, msha, labels_by_trace=labels,
            arm="session_withdrawn", checkpoint_bytes=withdrawn,
            expected_worker_sha=wsha, timeout=120,
            parent_probes=parent_probes, parent_rows_by_key=parent_by_key,
            case_filter=session_filter)
        cand_summary = mainmod._summarize_rows(cand_rows, "candidate")
        withdrawn_summary = mainmod._summarize_rows(
            withdrawn_rows, "session_withdrawn")
        assert cand_summary["expectations_failed"] == 0
        assert cand_summary["total_session_leaks"] == 0
        assert cand_summary["wrong_session_graph_effects"] == 0
        assert cand_summary["new_session_leaks"] == 0
        assert cand_summary["full_answer_pass"] == cand_summary[
            "full_answer_total"]
        assert cand_summary["full_answer_total"] >= 14
        assert withdrawn_summary["total_session_leaks"] > 0
        assert all(r["no_investigator_imports"] for r in cand_rows)
        # Full-answer exactness on same-session follow-up and A->B->A.
        by_key = {r["case_key"]: r for r in cand_rows}
        for key in ("v3val_sess_quoted_same", "v3val_sess_claim_same",
                    "v3val_sess_colon_same", "v3val_sess_aba_quoted",
                    "v3val_sess_aba_reversed"):
            row = by_key[key]
            assert row["expectations_pass"] is True
            assert row["full_answer_pass"] == row["full_answer_expected"]
            assert row["leaked_event_label"] is False
            assert row["wrong_session_graph_effects"] is False
        # Cross-session A->B leak absent for quoted and unparsed/parsed shapes.
        for key in ("v3val_sess_quoted_ab", "v3val_sess_claim_ab",
                    "v3val_sess_colon_ab"):
            row = by_key[key]
            assert row["leaked_event_label"] is False
            assert row["wrong_session_graph_effects"] is False
            assert row["false_answer"] is False
        assert by_key["v3val_sess_missing_context"]["leaked_event_label"] is False
