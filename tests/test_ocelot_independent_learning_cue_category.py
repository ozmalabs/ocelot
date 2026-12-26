"""Cue-category rung: frozen diagnostic, outcome acquisition and transfer."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "seeds/local_cue_category_learning.json"
BUILDER = ROOT / "tools/build_local_cue_category_seed.py"
MODULE = ROOT / "domains/local_cue_category_learning.py"
MANIFEST = (ROOT / "evaluation/reports/"
            "ocelot_independent_learning_cue_category_cases_v1_20261219.json")
DIAG_MANIFEST = (ROOT / "evaluation/reports/"
                 "ocelot_independent_learning_cue_category_diagnostic_cases_v1_20261219.json")
DIAG_REPORT = (ROOT / "evaluation/reports/"
               "ocelot_independent_learning_cue_category_diagnostic_v1_20261219.json")
REPORT = (ROOT / "evaluation/reports/"
          "ocelot_independent_learning_cue_category_acquisition_v1_20261219.json")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_cue_category_seed_is_graph_data_and_has_no_lexical_list():
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    names = {rule["name"] for rule in seed["rules"]}
    assert {
        "lcc_mint_gap_for_unbound_source",
        "lcc_link_observed_outcome_to_source",
        "lcc_propose_cue_category_from_outcomes",
        "lcc_record_cue_category_replay_passed",
        "lcc_record_cue_category_replay_failed",
        "lcc_adopt_cue_category_binding_after_replay",
        "lcc_induce_cue_category_from_structure",
        "lcc_materialize_proposition_from_structure_link",
        "lcc_materialize_proposition_from_outcome_binding",
        "lcc_materialize_qualified_proposition_from_binding",
        "lcc_answer_cue_role_query",
        "lcc_clarify_ambiguous_cue_query",
        "lcc_clarify_qualified_cue_query",
    } <= names
    productions = {row["edge_type"] for row in seed["productions"]}
    assert {
        "has_local_cue_policy", "has_cue_role_category",
        "has_local_cue_statement", "has_local_cue_source",
        "has_attribution_cue", "scopes_over", "has_local_cue_outcome",
        "has_local_cue_observed_role", "from_outcome",
        "derived_from_first_observation",
        "derived_from_second_observation", "tests_construction_proposal",
        "has_construction_witness", "validated_by",
        "holds_learned_instruction_construction",
        "produced_by_binding", "produced_by_structure_link",
        "has_relation_proposition", "answers_proposition",
    } <= productions
    # No lexical cue-to-role mapping or sealed lexical cues in the seed.
    raw = SEED.read_text(encoding="utf-8").lower()
    for cue in ("assert", "suspect", "indicates", "reveals",
                "describes", "proves", "implies", "shows",
                "says", "writes", "believes", "thinks"):
        assert cue not in raw
    roles = {node["attrs"].get("name") for node in seed["nodes"]
             if node["type"] == "CueRoleCategory"}
    assert roles == {"reporter", "holder"}
    assert BUILDER.exists() and MODULE.exists()


def test_frozen_manifest_holdout_and_disjointness():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["schema"] == (
        "ocelot_independent_learning_cue_category_cases.v1")
    assert manifest["frozen_before_acquisition"] is True
    assert manifest["frozen_before_runtime_edit"] is False
    assert "Frozen before the final acquisition trial run" in manifest[
        "freeze_clarification"]
    families = manifest["lexical_families"]
    known = set(families["known_role_cues"])
    outcome = set(families["outcome_observation_cues"])
    zval = set(families["zero_shot_validation_cues"])
    sealed_zero = set(families["sealed_zero_shot_cues"])
    assert known.isdisjoint(outcome)
    assert outcome.isdisjoint(sealed_zero)
    assert zval.isdisjoint(sealed_zero)
    assert known.isdisjoint(sealed_zero)
    outcome_statements = " ".join(
        str(ep.get("statement") or "")
        + " " + " ".join(ep.get("statements") or [])
        for ep in manifest["outcome_episodes"]).lower()
    validation_statements = " ".join(
        " ".join(item.get("text") or ""
                 for item in (case.get("statements") or []))
        for case in manifest["validation_cases"]).lower()
    for cue in sealed_zero:
        assert cue not in outcome_statements
        assert cue not in validation_statements
    sealed_zero_cases = [
        case for case in manifest["sealed_cases"]
        if str(case.get("set") or "").startswith("zero_shot")]
    assert sealed_zero_cases
    for case in sealed_zero_cases:
        target = str(case.get("target_cue") or "")
        # Modal controls use the base form ("indicate") of an inflected
        # sealed cue ("indicates"); both stay in the held-out lexical family.
        assert target in sealed_zero or (target + "s") in sealed_zero
        for item in case.get("statements") or []:
            text = str(item.get("text") or "").lower()
            assert not any(f" {cue} " in f" {text} " for cue in outcome)
    sealed_outcome_cases = [
        case for case in manifest["sealed_cases"]
        if str(case.get("set") or "").startswith("outcome_")]
    assert sealed_outcome_cases
    for case in sealed_outcome_cases:
        if case.get("case_id") == "oc_unobserved_cue_absent":
            # Matched negative: an unobserved cue must not be acquired.
            assert case.get("target_cue") == "suggest"
        else:
            assert case.get("target_cue") in outcome
        for item in case.get("statements") or []:
            text = str(item.get("text") or "").lower()
            assert not any(f" {cue} " in f" {text} " for cue in sealed_zero)
    # Paired role reversals use the same cue with opposite identifying roles.
    zero_ids = {case["case_id"]: case for case in sealed_zero_cases}
    assert zero_ids["zs_indicates_reporter"]["role"] == "reporter"
    assert zero_ids["zs_reversed_indicates_holder"]["role"] == "belief_holder"
    assert zero_ids["zs_reveals_holder"]["role"] == "belief_holder"
    assert zero_ids["zs_reversed_reveals_reporter"]["role"] == "reporter"
    assert any(case["case_id"] == "zs_conflicting_context" for case in
               sealed_zero_cases)
    # Outcome episodes have independent observable events and no corrections.
    episodes = manifest["outcome_episodes"]
    assert len(episodes) == 4
    assert len({ep["outcome"]["event_id"] for ep in episodes}) == 4
    assert len({ep["outcome"]["actor_surface"] for ep in episodes}) == 4
    assert all("correction" not in json.dumps(ep).lower()
               for ep in episodes)


def test_frozen_diagnostic_exposes_prior_learner_limits():
    manifest = json.loads(DIAG_MANIFEST.read_text(encoding="utf-8"))
    report = json.loads(DIAG_REPORT.read_text(encoding="utf-8"))
    assert manifest["frozen_before_diagnostic_run"] is True
    assert report["schema"] == (
        "ocelot_independent_learning_cue_category_diagnostic.v1")
    assert report["manifest"]["sha256"] == _sha(DIAG_MANIFEST)
    assert report["teacher_disconnected"] is True
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0
    diagnostic = report["diagnostic"]
    assert diagnostic["prior_learner_unchanged_by_rung"] is True
    assert diagnostic["prior_binding_count"] == 4
    assert diagnostic["prior_replay_cue_passed"] is True
    assert diagnostic["prior_replay_position_rejected"] is True
    assert diagnostic["known_cue_controls_answered"] == 2
    # Context answers came from the known-cue statement, not the unseen cue.
    assert diagnostic["unseen_cue_context_answered"] == 2
    assert diagnostic["unseen_cue_context_answered_via_target_statement"] == 0
    assert diagnostic[
        "unseen_cue_context_answered_via_known_context_only"] == 2
    assert diagnostic["paired_reversal_answered"] == 0
    assert diagnostic["outcome_statement_answered"] == 0
    assert diagnostic["outcome_projection_available"] is False
    assert "no observed-outcome projection" in diagnostic[
        "first_missing_join"]


def test_cue_category_acquisition_report_and_hashes():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    assert report["schema"] == (
        "ocelot_independent_learning_cue_category_acquisition.v1")
    assert report["teacher_disconnected"] is True
    assert report["qwen_teacher_calls"] == 0
    assert report["model_calls"] == 0
    assert report["blocked_python_io"] == []
    assert report["cost"]["qwen_tokens"] == 0
    assert report["cost"]["qwen_teacher_calls"] == 0
    assert report["cost"]["model_calls"] == 0
    assert report["cost"]["blocked_python_io_attempts"] == 0
    assert report["cost"]["human_interventions"] == 0
    assert report["manifest"]["sha256"] == _sha(MANIFEST)
    assert report["manifest"]["base_role_manifest_sha256"] == _sha(
        ROOT / "evaluation/reports/"
        "ocelot_independent_learning_role_cases_v2_20261218.json")
    assert report["manifest"]["frozen_before_acquisition"] is True
    for name, digest in report["sources"].items():
        assert _sha(ROOT / name) == digest, name
    diag = json.loads(DIAG_REPORT.read_text(encoding="utf-8"))
    assert report["diagnostic_reference"]["manifest_sha256"] == _sha(
        DIAG_MANIFEST)
    assert report["diagnostic_reference"]["diagnostic"][
        "unseen_cue_context_answered_via_target_statement"] == 0
    assert diag["diagnostic"]["outcome_projection_available"] is False


def test_learned_zero_shot_and_outcome_acquisition_are_separated_numerically():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    synth = report["result"]
    assert synth["failures_and_limits"] == []
    assert synth["learned_all_sealed"] == [34, 34]
    assert synth["learned_zero_validation"] == [3, 3]
    assert synth["zero_shot_sealed_positive"] == [10, 10]
    assert synth["zero_shot_sealed_controls"] == [8, 8]
    assert synth["outcome_grounded_sealed_positive"] == [7, 7]
    assert synth["outcome_grounded_sealed_controls"] == [9, 9]
    # Zero-shot works with no outcome teaching; outcome cases stay unanswered.
    assert synth["zero_shot_only_zero_shot_positive"] == [10, 10]
    assert synth["zero_shot_only_outcome_positive"] == [0, 3]
    assert synth["zero_shot_only_validation"] == [3, 3]
    # Frozen parent answers no positive case; controls still abstain.
    assert synth["frozen_parent_all_positive"] == [0, 17]
    bindings = {
        (row["binding_cue_surface"], row["relation_role"], row["status"])
        for row in synth["outcome_bindings"]}
    assert bindings == {
        ("assert", "reporter", "adopted"),
        ("suspect", "belief_holder", "adopted")}
    observed = {
        (row["cue_surface_lower"], row["relation_role"],
         row["source_surface_lower"], row["outcome_kind"])
        for row in synth["observed_roles"]}
    assert observed == {
        ("assert", "reporter", "guards", "public_delivery"),
        ("assert", "reporter", "doctors", "public_delivery"),
        ("suspect", "belief_holder", "artists", "belief_probe_reply"),
        ("suspect", "belief_holder", "teachers", "belief_probe_reply")}
    assert {row["status"] for row in synth["proposals"]} == {"adopted"}
    assert len(synth["proposals"]) == 2
    assert len(synth["lessons"]) == 2
    learned_replay = report["arms"]["learned"]["cue_replay"]
    assert [(item["binding_cue_surface"], item["relation_role"],
             item["outcome"], item["passed_cases"], item["total_cases"])
            for item in learned_replay] == [
        ("assert", "reporter", "passed", 6, 6),
        ("suspect", "belief_holder", "passed", 6, 6)]
    assert synth["role_regression"] == {
        "passed": 21, "total": 21, "failed_case_ids": []}


def test_qualifiers_scope_negation_and_ambiguity_are_preserved():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    rows = {row["case_id"]: row for row in report["arms"]["learned"]["rows"]}
    for case_id in ("oc_qualified_negative", "oc_qualified_modal",
                    "oc_qualified_qualifier"):
        row = rows[case_id]
        assert row["passed"] is True
        assert row["plain_proposition_count"] == 0
        assert row["qualified_proposition_count"] == 1
        assert row["source_flags_preserved"] is True
        assert row["factual_promotion"] is False
        assert "qualified" in str(row["released_reply"]).lower()
        qualified = [prop for prop in row["propositions"]
                     if prop["epistemic_status"]
                     == "attributed_qualified_unverified"]
        assert len(qualified) == 1
    by_id = {case_id: rows[case_id] for case_id in (
        "oc_qualified_negative", "oc_qualified_modal",
        "oc_qualified_qualifier")}
    assert any(p["cue_polarity"] == "negative" for p in by_id[
        "oc_qualified_negative"]["propositions"])
    assert any(p["cue_modality_surface"] == "might" for p in by_id[
        "oc_qualified_modal"]["propositions"])
    assert any(p["cue_qualifier_surface"] == "never" for p in by_id[
        "oc_qualified_qualifier"]["propositions"])
    claim_neg = rows["os_assert_claim_negative"]
    assert claim_neg["passed"] is True
    assert any(p["claim_polarity"] == "negative"
               and p["epistemic_status"] == "attributed_not_verified"
               for p in claim_neg["propositions"])
    nested = rows["os_nested_holder"]
    assert nested["passed"] is True
    assert any(p["scope_depth"] == 1 and p["relation_role"] == "belief_holder"
               for p in nested["propositions"])
    zero_neg = rows["zs_negated_claim_reporter"]
    assert zero_neg["passed"] is True
    assert any(p["claim_polarity"] == "negative"
               for p in zero_neg["propositions"])
    for case_id in ("zs_no_context_absent", "zs_conflicting_context",
                    "zs_source_mismatch", "zs_claim_mismatch",
                    "zs_session_mismatch", "oc_session_isolation"):
        assert rows[case_id]["passed"] is True, case_id
        assert rows[case_id]["answered"] is False
    ambiguous = rows["oc_ambiguous"]
    assert ambiguous["passed"] is True
    assert ambiguous["answered"] is False
    assert "?" in str(ambiguous["released_reply"])
    assert rows["oc_unobserved_cue_absent"]["passed"] is True
    assert rows["zs_qualified_never"]["passed"] is True
    assert rows["zs_qualified_modal_will"]["passed"] is True
    assert rows["zs_qualified_never"]["source_flags_preserved"] is True


def test_controls_withdrawal_restoration_reload_and_repeat():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    arms = report["arms"]
    obs = arms["observations_without_replay"]
    assert obs["post_replay_summary"]["counts"]["cue_observed_roles"] == 4
    assert obs["post_replay_summary"]["counts"]["cue_proposals"] == 2
    assert obs["post_replay_summary"]["counts"]["cue_lessons"] == 2
    assert obs["post_replay_summary"]["counts"]["cue_bindings"] == 0
    assert obs["by_set"]["outcome_grounded"]["passed"] == 0
    transcript = arms["outcome_transcript_only"]
    assert transcript["post_replay_summary"]["counts"]["cue_outcomes"] == 0
    assert transcript["post_replay_summary"]["counts"]["cue_statements"] == 0
    assert transcript["post_replay_summary"]["counts"]["cue_bindings"] == 0
    assert transcript["by_set"]["outcome_grounded"]["passed"] == 0
    missing = arms["outcome_missing_evidence"]
    assert missing["post_replay_summary"]["counts"]["cue_observed_roles"] == 0
    assert missing["post_replay_summary"]["counts"]["cue_proposals"] == 0
    assert missing["by_set"]["outcome_grounded"]["passed"] == 0
    shuffled = arms["outcome_shuffled"]
    assert shuffled["post_replay_summary"]["counts"]["cue_proposals"] == 2
    assert shuffled["post_replay_summary"]["counts"]["cue_bindings"] == 0
    assert [(item["binding_cue_surface"], item["relation_role"],
             item["outcome"])
            for item in shuffled["cue_replay"]] == [
        ("suspect", "reporter", "failed"),
        ("assert", "belief_holder", "failed")]
    assert shuffled["by_set"]["outcome_grounded"]["passed"] == 0
    conflicting = arms["outcome_conflicting"]
    assert conflicting["post_replay_summary"]["counts"]["cue_observed_roles"] == 2
    assert conflicting["post_replay_summary"]["counts"]["cue_proposals"] == 0
    assert conflicting["post_replay_summary"]["counts"]["cue_bindings"] == 0
    assert conflicting["by_set"]["outcome_grounded"]["passed"] == 0

    learned = arms["learned"]
    wd = learned["withdrawal_outcome_bindings"]
    assert wd["both_withdrawn"]["answered_positive_count"] == 0
    assert wd["assert_withdrawn"]["by_set"]["outcome_grounded"]["passed"] == 3
    assert set(wd["assert_withdrawn"]["failed_case_ids"]) == {
        "os_assert_reporter", "os_assert_reporter_rope",
        "os_assert_claim_negative", "os_nested_reporter"}
    assert wd["suspect_withdrawn"]["by_set"]["outcome_grounded"]["passed"] == 4
    assert set(wd["suspect_withdrawn"]["failed_case_ids"]) == {
        "os_suspect_holder", "os_suspect_holder_rope", "os_nested_holder"}
    cw = learned["causal_withdrawal_zero_shot"]
    assert cw["all_role_cues_withdrawn"]["zero_shot_positive_passed"] == {
        "passed": 0, "passed_case_ids": [], "total": 10}
    assert cw["all_role_cues_withdrawn"]["outcome_positive_passed"] == {
        "passed": 2, "total": 2}
    assert cw["says_withdrawn"]["zero_shot_positive_passed"]["passed"] == 6
    assert cw["believes_withdrawn"]["zero_shot_positive_passed"]["passed"] == 6
    assert cw["says_withdrawn"]["outcome_positive_passed"] == {
        "passed": 2, "total": 2}
    checkpoint = learned["withdrawal_and_restoration_checkpoints"]
    assert checkpoint["withdrawn_save"]["changed"] == 6
    assert checkpoint["withdrawn_by_set"]["zero_shot"]["answered"] == 0
    assert checkpoint["withdrawn_by_set"]["outcome_grounded"]["answered"] == 0
    assert checkpoint["restored_passed"] == 21
    assert checkpoint["restored_total"] == 21
    assert checkpoint["restored_by_set"]["zero_shot"]["answered"] == 10
    assert checkpoint["restored_by_set"]["outcome_grounded"]["answered"] == 7
    repeat = learned["repeat_suppression"]["new_counts"]
    for key in ("cue_outcomes", "cue_observed_roles", "cue_proposals",
                "cue_lessons", "cue_bindings", "cue_gaps"):
        assert repeat[key] == 0, key
    # Statements/sources still record the repeated turns; this residual is
    # reported rather than hidden (durable intake dedup is a missing piece).
    assert repeat["cue_statements"] == 4
    assert repeat["cue_sources"] == 4
    assert repeat["teacher_requests"] == 0
    assert repeat["host_actions"] == 0
    assert repeat["role_bindings"] == 0
    for row in learned["rows"]:
        assert row["rules_before_reload"] == row["rules_after_reload"]
        assert row["lesson_delta"] == 0
        assert row["proposal_delta"] == 0
        assert row["outcome_delta"] == 0
        assert row["teacher_request_delta"] == 0
        assert row["host_action_delta"] == 0
        assert row["factual_promotion"] is False


def test_missing_pieces_and_engineered_scaffolding_are_recorded():
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    synth = report["result"]
    engineered = synth["engineered_support"]
    assert "mechanical projection" in engineered["description"]
    assert "No corrective labels" in engineered[
        "external_label_or_teacher_usage"]
    assert "no stored cue binding" in engineered[
        "zero_shot_vs_outcome_grounded"]
    pieces = {row["piece"]: row["detail"]
              for row in synth["missing_pieces_for_unattended_worker"]}
    assert set(pieces) == {
        "durable evidence intake", "graph-owned replay", "restart safety",
        "rollback", "autonomous gap pursuit"}
    assert "append-only" in pieces["durable evidence intake"]
    assert "host-side" in pieces["graph-owned replay"]
    assert "lease" in pieces["restart safety"]
    assert "not transitively retracted" in pieces["rollback"]
    assert "LocalCueGap" in pieces["autonomous gap pursuit"]
