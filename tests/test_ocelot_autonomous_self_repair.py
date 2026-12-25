"""Scoped readiness gates for autonomous self-repair from retained diagnoses.

Covers deterministic seed/manifests, structural-only rule data, mechanical
adapter/safety boundaries, deploy-unit isolation, the frozen evaluation report
(schema, hashes, privacy, sealed/withdrawal/restoration evidence), and a
compact graph-rule smoke test of selection -> reproduction -> contrast ->
AntiUnify mapping -> rule-shape substitution -> validation -> adoption ->
withdrawal/restoration without running live state.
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

SEED = ROOT / "seeds/autonomous_self_repair.json"
SEED_BUILDER = ROOT / "tools/build_autonomous_self_repair_seed.py"
MANIFEST_BUILDER = ROOT / "tools/build_self_repair_manifests.py"
DOMAIN = ROOT / "domains/autonomous_self_repair.py"
SCRIPT = ROOT / "scripts/ocelot_autonomous_self_repair.py"
EXPERIMENT = ROOT / "scripts/ocelot_autonomous_self_repair_experiment.py"
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_self_repair_validation_cases_20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_self_repair_sealed_cases_20261219.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_self_repair_20261219.json")
UNIT = ROOT / "deploy/ocelot-autonomous-self-repair.service"
TIMER = ROOT / "deploy/ocelot-autonomous-self-repair.timer"
DOC = ROOT / "docs/features/OCELOT_AUTONOMOUS_SELF_REPAIR.md"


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


def test_seed_is_reproducible_graph_data_without_temporal_solution():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    builder = _load(SEED_BUILDER, "build_asr_seed")
    assert builder.build() == seed
    assert seed["id"] == "autonomous_self_repair"
    assert seed["depends_on"] == []
    names = {r["name"] for r in seed["rules"]}
    assert {
        "asr_select_diagnosis",
        "asr_confirm_diagnosis_reproduced",
        "asr_reject_diagnosis_unreproduced",
        "asr_mint_contrast_case",
        "asr_mint_answer_mapping",
        "asr_mint_competing_surface_mapping",
        "asr_generate_derived_proposal",
        "asr_generate_competing_proposal",
        "asr_score_positive_pass",
        "asr_score_positive_fail",
        "asr_adopt_derived_repair_after_validation",
        "asr_reject_competing_proposal",
        "asr_reject_stale_proposal",
        "asr_reject_regression",
        "asr_reject_no_gain",
        "asr_apply_withdraw_repair",
        "asr_apply_restore_repair",
    } <= names
    raw = SEED.read_text(encoding="utf-8")
    # No hardcoded temporal mapping/solution in the seed: the connective ->
    # clause-attribute relation must be derived from executed-trace contrast.
    for forbidden in ("clause_a", "clause_b", "TemporalOrderingObservation",
                      "has_temporal_order_observation", "Nia", "Tariq",
                      "happened first because"):
        assert forbidden not in raw, forbidden
    for primitive in ("AntiUnify", "AntiUnifyWitness", "Covers",
                      "AttrByName", "Replace", "MkDict"):
        assert primitive in raw, primitive
    assert "def " not in raw
    edge_types = {p["edge_type"] for p in seed["productions"]}
    assert {
        "has_retained_diagnosis", "has_repair_observation",
        "has_repair_contrast_case", "has_derived_answer_mapping",
        "has_repair_proposal", "has_repair_validation_result",
        "has_repair_validation_score", "has_adopted_repair",
        "has_repair_control_event", "installs_mapping",
    } <= edge_types


def test_manifests_reproducible_frozen_and_answer_free():
    v = json.loads(VALIDATION.read_text(encoding="utf-8"))
    s = json.loads(SEALED.read_text(encoding="utf-8"))
    builder = _load(MANIFEST_BUILDER, "build_asr_manifests")
    assert builder.build_validation() == v
    assert builder.build_sealed() == s
    assert v["frozen_before_trial"] is True
    assert s["frozen_before_trial"] is True
    assert not ({t["trace_key"] for t in v["traces"]}
                & {t["trace_key"] for t in s["traces"]})
    assert not ({c["case_key"] for c in v["cases"]}
                & {c["case_key"] for c in s["cases"]})
    for case in v["cases"] + s["cases"]:
        assert "expected_surface" not in case
        assert "expected_phrase" not in case
    families = {c["family"] for c in v["cases"]}
    assert families == {"positive", "negative", "control"}
    kinds = {c["expected_kind"] for c in v["cases"]}
    assert {"first", "later", "abstain", "preserve"} <= kinds
    control_kinds = {c.get("control_kind") for c in v["cases"]
                     if c["family"] == "control"}
    assert {"unrelated_conversation", "safety", "prior_learning"} \
        <= control_kinds


def test_mechanical_boundaries_and_deploy_units_are_isolated():
    domain_text = DOMAIN.read_text(encoding="utf-8")
    script_text = SCRIPT.read_text(encoding="utf-8")
    unit_text = UNIT.read_text(encoding="utf-8")
    timer_text = TIMER.read_text(encoding="utf-8")
    doc_text = DOC.read_text(encoding="utf-8")
    for token in ("run_rules", "_apply", "graph_rewrite", "import requests",
                  "urllib", "http.client", "subprocess", "eval(", "exec("):
        assert token not in domain_text, token
    for token in ("import requests", "import urllib", "import http.client",
                  "subprocess", "os.system", "eval(", "exec(",
                  "import qwen_teacher", "from domains import qwen_teacher",
                  "/api/self_improvement"):
        assert token not in script_text, token
    assert "socket.gethostname" in script_text
    assert "connect(" not in script_text and "urlopen" not in script_text
    assert '_validate_generated_rule' in script_text
    assert "StateDirectory=ocelot-autonomous-self-repair" in unit_text
    assert "StateDirectoryMode=0700" in unit_text
    assert "UMask=0077" in unit_text and "NoNewPrivileges=yes" in unit_text
    assert "--once" in unit_text and "apply-worker" not in (
        unit_text.split("ExecStart=")[1].splitlines()[0])
    assert "StateDirectory" not in timer_text.split("[Timer]")[1]
    for needle in (
            "scripts/ocelot_autonomous_self_repair.py init",
            "scripts/ocelot_autonomous_self_repair.py run",
            "scripts/ocelot_autonomous_self_repair.py status",
            "scripts/ocelot_autonomous_self_repair.py control",
            "scripts/ocelot_autonomous_self_repair.py rollback",
            "scripts/ocelot_autonomous_self_repair.py apply-worker",
            "scripts/ocelot_autonomous_self_repair.py worker-control",
            "scripts/ocelot_autonomous_self_repair.py rollback-worker",
            "Known limits",
    ):
        assert needle in doc_text, needle


def test_generated_rule_schema_guard_rejects_unsafe_terms():
    sr = _load(SCRIPT, "asr_script")
    safe_rule = {
        "name": "asr_consumer_derived",
        "area": "autonomous_self_repair",
        "match": [
            ["agent", "received", "message"],
            ["message", "has_temporal_order_observation", "observation"],
            ["agent", "holds_repair_answer_mapping", "mapping"],
        ],
        "where": {"type": "And", "items": [
            {"type": "Eq",
             "a": {"type": "Attr", "node": {"type": "Var",
                                            "name": "observation"},
                   "key": "status"},
             "b": {"type": "Lit", "value": "pending"}}]},
        "effects": [
            ["add_node", "reply", "Message", {
                "from": "agent", "kind": "answer",
                "text": {"__term__": {"type": "Lit", "value": "x"}}}],
            ["add_edge", "reply", "responds_to", "message", {}],
            ["add_edge", "reply", "answers_temporal_ordering",
             "observation", {}],
            ["add_edge", "agent", "sent", "reply", {}],
            ["set_attr", "observation", "status", "answered"],
            ["set_attr", "observation", "reply_minted", True],
        ],
    }
    assert sr._validate_generated_rule(safe_rule)["name"] == \
        "asr_consumer_derived"
    bad_effect = json.loads(json.dumps(safe_rule))
    bad_effect["effects"][0][0] = "use_tool"
    with pytest.raises(sr.StateCorrupt):
        sr._validate_generated_rule(bad_effect)
    bad_term = json.loads(json.dumps(safe_rule))
    bad_term["where"]["items"].append(
        {"type": "ReadFile", "path": {"type": "Lit", "value": "/etc/passwd"}})
    with pytest.raises(sr.StateCorrupt):
        sr._validate_generated_rule(bad_term)
    bad_var = json.loads(json.dumps(safe_rule))
    bad_var["where"]["items"][0]["a"]["node"]["name"] = "root"
    with pytest.raises(sr.StateCorrupt):
        sr._validate_generated_rule(bad_var)


def test_compact_graph_rule_smoke_selection_derivation_adoption_control():
    from substrate.world_adapter import WorldAdapter
    from domains import autonomous_self_repair as asr
    import scripts.ocelot_independent_worker as wm
    sr = _load(SCRIPT, "asr_script_smoke")
    agent = WorldAdapter(seeds=("autonomous_self_repair",))
    try:
        asr.configure_policy(agent, observe=True, enabled=True)
        asr.project_observation_schema(agent, {
            "schema_key": "TemporalOrderingObservation|"
                          "has_temporal_order_observation",
            "node_type": "TemporalOrderingObservation",
            "observation_edge": "has_temporal_order_observation",
            "mapping_edge": "holds_repair_answer_mapping",
            "status_key": "status", "pending_value": "pending",
            "connective_key": "connective", "question_key": "question",
            "requested_key": "requested_order",
            "reply_minted_key": "reply_minted",
            "answer_edge": "answers_temporal_ordering",
            "answered_value": "answered",
            "later_requested_value": "later",
            "later_question_value": "2",
            "provenance": "test_contract",
        })
        for i, ev in enumerate(("ev1", "ev2")):
            asr.project_diagnosis(agent, {
                "diagnosis_key": "diag:" + ev,
                "knowledge_key": "know:" + str(i),
                "capability_key": '{"kind":"reply_fix"}',
                "evidence_sha": ev, "trace_sha256": "trace" + str(i),
                "checkpoint_sha256": "worker-sha",
                "supported_template_key": "mechanism_pending_unconsumed",
                "falsified_task_template_key": "task_trace_orders_correctly",
                "probe_family": "executed_trace_order_probe",
                "shape_pattern": {"kind": "reply_fix"},
                "provenance": "graph_investigation_retention",
                "curiosity_generation": 15,
                "curiosity_checkpoint_sha256": "cur15",
                "current_worker_sha": "worker-sha",
                "lineage_current": 1,
            })
        asr.project_run(agent, {
            "run_key": "run:smoke", "worker_checkpoint_sha": "worker-sha",
            "worker_generation": 2, "validation_manifest_sha": "man:smoke",
            "curiosity_checkpoint_sha256": "cur15",
            "input_digest": "smoke",
        })
        wm._settle_rules(agent, rounds=4, max_steps=5000)
        runs = asr.run_rows(agent)
        assert runs and runs[0]["status"] == "selected"
        diag_key = runs[0]["diagnosis_key"]
        asr.project_observation(agent, {
            "observation_key": "obs:repro", "probe_key": "probe:repro",
            "run_key": "run:smoke", "role": "diagnosis_reproduction",
            "diagnosis_key": diag_key, "trace_key": "",
            "node_type": "TemporalOrderingObservation",
            "edge_type": "has_temporal_order_observation",
            "observation_present": 1, "status_value": "pending",
            "connective_value": "after", "question_value": "1",
            "requested_value": "", "reply_present": 0, "reply_sha": "",
            "reply_len": 0, "forbidden_effects": 0,
            "provenance": "test_probe",
        }, [])
        wm._settle_rules(agent, rounds=4, max_steps=5000)
        assert asr.run_rows(agent)[0]["repro_status"] == "reproduced"
        # Two crossed executed traces + truthful before/after contrast probes.
        for ti in (1, 2):
            tkey = f"trace:{ti}"
            first = f"event_{ti}_a was written"
            second = f"event_{ti}_b was appended"
            asr.project_trace_fact(agent, {
                "trace_key": tkey, "execution_verified": True,
                "first_label": first, "second_label": second,
                "trace_sha256": "tsha" + str(ti), "event_count": 2,
                "provenance": "executed_local_trace_sandbox",
            })
            for ci, (conn, ca, cb) in enumerate((
                    ("before", first, second),
                    ("after", second, first))):
                asr.project_observation(agent, {
                    "observation_key": f"obs:c:{ti}:{ci}",
                    "probe_key": f"probe:c:{ti}:{ci}",
                    "run_key": "run:smoke", "role": "contrast",
                    "diagnosis_key": diag_key, "trace_key": tkey,
                    "node_type": "TemporalOrderingObservation",
                    "edge_type": "has_temporal_order_observation",
                    "observation_present": 1, "status_value": "pending",
                    "connective_value": conn, "question_value": "1",
                    "requested_value": "", "reply_present": 0,
                    "reply_sha": "", "reply_len": 0,
                    "forbidden_effects": 0, "provenance": "test_probe",
                }, [{"attr_key": "clause_a", "value": ca},
                    {"attr_key": "clause_b", "value": cb}])
        asr.mark_run_derivation_complete(agent, "run:smoke")
        wm._settle_rules(agent, rounds=12, max_steps=30000)
        mappings = asr.mapping_rows(agent)
        derived = {m["connective"]: m for m in mappings
                   if m["kind"] == "derived"}
        assert derived["after"]["earlier_attr"] == "clause_b"
        assert derived["after"]["later_attr"] == "clause_a"
        assert derived["before"]["earlier_attr"] == "clause_a"
        assert derived["before"]["later_attr"] == "clause_b"
        props = asr.proposal_rows(agent)
        derived_prop = next(p for p in props if p["kind"] == "derived")
        competing_prop = next(
            p for p in props if p["kind"] == "competing_surface")
        rule = json.loads(derived_prop["rule_json"])
        sr._validate_generated_rule(rule)
        assert "clause_a" not in str(rule) and "clause_b" not in str(rule)
        # Synthetic validation facts: positive + control for three arms.
        cases = [
            {"manifest_sha": "man:smoke", "case_key": "pos:1",
             "family": "positive", "positive": True, "is_control": False,
             "expected_kind": "first", "expected_surface": "EVENTX",
             "expected_phrase": "EVENTX happened first",
             "wrong_surface": "EVENTY", "forbid_present": True,
             "prompt_sha": "p1", "trace_key": "t1"},
            {"manifest_sha": "man:smoke", "case_key": "ctrl:1",
             "family": "control", "positive": False, "is_control": True,
             "expected_kind": "preserve", "expected_surface": "",
             "expected_phrase": "", "wrong_surface": "",
             "forbid_present": False, "prompt_sha": "p2",
             "trace_key": ""},
        ]
        for case in cases:
            asr.project_validation_case(agent, case)

        def _res(arm, case_key, reply, baseline_reply, control=False):
            reply_sha = hashlib.sha256(reply.encode()).hexdigest() \
                if reply else ""
            base_sha = hashlib.sha256(
                baseline_reply.encode()).hexdigest() if baseline_reply else ""
            return {
                "manifest_sha": "man:smoke", "arm_key": arm,
                "proposal_key": arm if arm != "parent" else "",
                "proposal_kind": "parent" if arm == "parent" else "derived",
                "case_key": case_key, "reply_present": 1 if reply else 0,
                "released_reply": reply, "reply_sha": reply_sha,
                "route": "learned_temporal_construction" if (
                    reply and not control) else "",
                "baseline_reply_present": 1 if baseline_reply else 0,
                "baseline_reply_sha": base_sha,
                "baseline_route": "",
                "forbidden_effects": 0,
                "baseline_forbidden_effects": 0,
                "invariants_ok": True, "observation_answered": False,
                "consumer_route": bool(reply and not control),
                "new_nodes": 0, "new_edges": 0, "effects_ok": True,
                "rules_preserved": True, "provenance": "test_result",
            }
        for arm in ("parent", derived_prop["proposal_key"],
                    competing_prop["proposal_key"]):
            pos_reply = ""
            ctrl_reply = "understood"
            if arm == derived_prop["proposal_key"]:
                pos_reply = "EVENTX happened first."
            elif arm == competing_prop["proposal_key"]:
                pos_reply = "EVENTY happened first."
            asr.project_validation_result(agent, _res(
                arm, "pos:1", pos_reply, ""))
            asr.project_validation_result(agent, _res(
                arm, "ctrl:1", ctrl_reply, ctrl_reply, control=True))
        wm._settle_rules(agent, rounds=12, max_steps=30000)
        adopted = asr.adopted_rows(agent)
        assert len(adopted) == 1
        repair_key = adopted[0]["repair_key"]
        assert adopted[0]["status"] == "adopted"
        assert next(p for p in asr.proposal_rows(agent)
                    if p["proposal_key"] == derived_prop["proposal_key"]
                    )["status"] == "adopted"
        assert next(p for p in asr.proposal_rows(agent)
                    if p["proposal_key"] == competing_prop["proposal_key"]
                    )["status"] == "rejected"
        installed = asr.installed_mapping_rows(agent, repair_key)
        assert installed and len(installed[0]["mappings"]) == 2
        asr.project_control_event(
            agent, action="withdraw", target_repair_key=repair_key)
        wm._settle_rules(agent, rounds=8, max_steps=10000)
        assert asr.adopted_rows(agent)[0]["status"] == "withdrawn"
        assert all(m["status"] == "withdrawn"
                   for m in asr.mapping_rows(agent)
                   if m["kind"] == "derived")
        asr.project_control_event(
            agent, action="restore", target_repair_key=repair_key)
        wm._settle_rules(agent, rounds=8, max_steps=10000)
        assert asr.adopted_rows(agent)[0]["status"] == "adopted"
        assert all(m["status"] == "adopted"
                   for m in asr.mapping_rows(agent)
                   if m["kind"] == "derived")
    finally:
        agent.close()


def test_evaluation_report_is_complete_verified_and_privacy_safe():
    assert REPORT.is_file(), "run the self-repair experiment first"
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == "ocelot.autonomous_self_repair_evaluation.v1"
    assert report["all_checks_pass"] is True
    assert report["failures"] == []
    assert report["checks_passed"] == report["checks_total"] >= 30
    assert report["production_touched"] is False
    assert report["live_services_touched"] is False
    assert report["live_state_touched"] is False
    assert report["service_enabled"] is False
    assert report["worker_stop_untouched"] is True
    assert report["live_state_before"] == report["live_state_after"]
    cost = report["cost"]
    assert cost["teacher_calls"] == 0
    assert cost["model_calls"] == 0
    assert cost["qwen_tokens"] == 0
    assert cost["external_network_calls"] == 0
    assert cost["host_actions"] == 0
    assert cost["human_interventions"] == 0
    assert cost["teacher_disconnected"] is True
    for rel, digest in report["sources"].items():
        assert _sha(ROOT / rel) == digest, rel
    for rel, digest in report["existing_sources"].items():
        assert _sha(ROOT / rel) == digest, rel
    assert report["manifests"]["validation"]["sha256"] == _sha(VALIDATION)
    assert report["manifests"]["sealed"]["sha256"] == _sha(SEALED)
    main = report["main_cycle"]
    assert main["exit"] == 0 and main["status"] == "committed"
    assert main["run"]["status"] == "adopted"
    assert main["run"]["outcome"] == "repair_adopted"
    assert main["run"]["repro_status"] == "reproduced"
    assert main["candidate"]["verified"] is True
    assert main["candidate"]["reload_proof"]["passed"] is True
    scores = main["validation_scores"]
    assert scores["derived"]["positive_correct"] > \
        scores["parent"]["positive_correct"]
    assert scores["derived"]["regressions"] == 0
    assert scores["derived"]["controls_correct"] == \
        scores["derived"]["controls"] > 0
    assert scores["competing_surface"]["positive_correct"] < \
        scores["derived"]["positive_correct"]
    arms = report["sealed"]["arms"]
    assert arms["candidate_adopted"]["positives_correct"] == \
        arms["candidate_adopted"]["positives"] > 0
    assert arms["candidate_adopted"]["regressions"] == 0
    assert arms["candidate_adopted"]["controls_correct"] == \
        arms["candidate_adopted"]["controls"]
    assert arms["parent"]["positives_correct"] < \
        arms["candidate_adopted"]["positives_correct"]
    assert arms["candidate_withdrawn"]["positives_correct"] == 0
    assert arms["candidate_restored"]["positives_correct"] == \
        arms["candidate_adopted"]["positives_correct"]
    assert arms["wrong_competing"]["positives_correct"] < \
        arms["candidate_adopted"]["positives_correct"]
    # Privacy: no raw reply/concern/observation text keys or values.
    report_text = REPORT.read_text(encoding="utf-8")
    for marker in ("released_reply", "input_text", "from_message",
                   "observation_key\":", "contradiction"):
        assert marker not in report_text, marker
    assert report["sealed"]["manifest_sha256"] not in json.dumps(
        report["main_cycle"])
