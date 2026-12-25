#!/usr/bin/env python3
"""Qwen-free post-reload evaluation of natural orchard paraphrase acquisition.

Replays the frozen observed orchard dialogue and fresh-domain cases through the
normal conversation entrypoint on isolated checkpoint copies, saves/reloads,
disconnects Qwen, and scores matched trained/no-teaching/withdrawn/restored/
transcript-only arms with selective-withdrawal diagnostics.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

TRAINED = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-trained.save"
BASE = ROOT / "evaluation/reports/qwen_persistent_reported_scope_trained_20261217.save"
MANIFEST = ROOT / "data/curricula/qwen_persistent_orchard_paraphrase_v1.json"
INTERRUPTION = "The paintbrushes are stored in the shed."
NEW_CONSTRUCTIONS = {"POSSESSIVE_CERTAINTY", "PRONOUN_INHERITED_REPORT"}
QUOTE_CONSTRUCTION = "QUOTED_SAME_SPEAKER_REPAIR"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normal(text: str) -> str:
    value = str(text or "").replace("’", "'").replace("‘", "'").casefold()
    value = re.sub(r"\b(thinks?|believes?|doubts?|denies)\s+that\b", r"\1", value)
    return " ".join(value.split())


def _content(agent, proposition, *edges):
    for edge in ("attitude_content", "reports_content", "frames_content"):
        children = list(agent.inner.neighbours(proposition, edge))
        if children:
            return str(agent.s.node(children[-1])["attrs"].get(
                "content_surface") or "")
    return str(agent.s.node(proposition)["attrs"].get("content_surface") or "")


def _message(agent, text):
    return next((m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == text), None)


def _configure(agent, mode: str):
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    commitments = [node for node in agent.s.nodes(
        "LearnedPropositionCommitmentConstruction")]
    quotes = [node for node in agent.s.nodes("LearnedQuotedRepairConstruction")
              if agent.s.node(node)["attrs"].get("construction_key")
              == QUOTE_CONSTRUCTION]
    def withdraw(keys):
        for node in commitments:
            if agent.s.node(node)["attrs"].get("construction_key") in keys:
                agent.s.set_attr(node, "status", "withdrawn")
    if mode == "withdrawn":
        withdraw(NEW_CONSTRUCTIONS)
        for node in quotes:
            agent.s.set_attr(node, "status", "withdrawn")
    elif mode == "withdrawn_possessive":
        withdraw({"POSSESSIVE_CERTAINTY"})
    elif mode == "withdrawn_pronoun":
        withdraw({"PRONOUN_INHERITED_REPORT"})
    elif mode == "withdrawn_quoted_repair":
        for node in quotes:
            agent.s.set_attr(node, "status", "withdrawn")
    elif mode == "restored":
        if (len([n for n in commitments if agent.s.node(n)["attrs"].get(
                "construction_key") in NEW_CONSTRUCTIONS]) < 2
                or not quotes):
            raise AssertionError("restoration arm lacks acquired constructions")
        for node in commitments:
            if agent.s.node(node)["attrs"].get("construction_key") in NEW_CONSTRUCTIONS:
                agent.s.set_attr(node, "status", "retained")
        for node in quotes:
            agent.s.set_attr(node, "status", "retained")


def _snapshot(agent, session_id: str):
    propositions = [node for node in agent.s.nodes("Proposition")
                    if agent.s.node(node)["attrs"].get("session_id") == session_id]
    rows = []
    for node in propositions:
        attrs = agent.s.node(node)["attrs"]
        reports_content = list(agent.inner.neighbours(node, "reports_content"))
        rows.append({
            "id": int(node.value),
            "predicate": attrs.get("predicate"),
            "holder": attrs.get("holder"),
            "commitment": attrs.get("commitment"),
            "frame_kind": attrs.get("frame_kind"),
            "content_surface": attrs.get("content_surface"),
            "content": _content(agent, node),
            "source_binding": attrs.get("source_binding"),
            "epistemic_status": attrs.get("epistemic_status"),
            "source_message_id": attrs.get("source_message_id"),
            "source_message_ids": sorted({int(m.value) for m in agent.inner.neighbours(
                node, "supported_by_source_message")}),
        })
    attitudes = [row for row in rows
                 if str(row.get("predicate") or "").startswith("attitude:")]
    reports = [row for row in rows if row.get("predicate") == "reported_speech"]
    corrections = []
    for node in agent.s.nodes("PropositionCommitmentCorrection"):
        attrs = agent.s.node(node)["attrs"]
        if attrs.get("session_id") != session_id or attrs.get("status") != "applied":
            continue
        corrections.append({
            "id": int(node.value), **attrs,
            "target_message_ids": sorted({int(m.value) for m in agent.inner.neighbours(
                node, "corrects_message")}),
            "recorded_by_message_ids": sorted({int(m.value) for m in agent.inner.neighbours(
                node, "recorded_by_message")}),
        })
    return {"propositions": rows, "attitudes": attitudes, "reports": reports,
            "corrections": corrections}


def _query(agent, text, speaker):
    answer = agent.converse(text, speaker=speaker)
    message = _message(agent, text)
    attrs = agent.s.node(message)["attrs"] if message else {}
    plan_id = attrs.get("persistent_conversation_answer_plan_id")
    plans = [p for p in agent.s.nodes("PersistentConversationAnswerPlan")
             if plan_id is not None and int(p.value) == int(plan_id)]
    plan = plans[0] if len(plans) == 1 else None
    evidence_ids = set()
    if plan is not None:
        for prop in agent.inner.neighbours(
                plan, "based_on_persistent_proposition"):
            evidence_ids.update(int(m.value) for m in agent.inner.neighbours(
                prop, "supported_by_source_message"))
            evidence_ids.update(int(m.value) for m in agent.inner.neighbours(
                prop, "corrects_message"))
    return {
        "query": text,
        "answer": answer,
        "route": attrs.get("communication_route"),
        "plan_id": int(plan.value) if plan is not None else None,
        "basis": agent.s.node(plan)["attrs"].get("basis") if plan else None,
        "evidence_source_message_ids": sorted(evidence_ids),
    }


def _replay(agent, turns, session_id, speaker_prefix, scratch_tag, mode,
            scratch: Path):
    begin_session(agent, session_id)
    turn_rows = []
    scenario_message_ids = set()
    for index, turn in enumerate(turns, 1):
        if isinstance(turn, dict):
            text = str(turn.get("text") or "")
            speaker = str(turn.get("speaker") or f"{speaker_prefix}-{index}")
        else:
            text = str(turn)
            speaker = f"{speaker_prefix}-{index}"
        # A multi-turn case needs a stable speaker identity across turns.
        if isinstance(turn, dict):
            speaker = f"{speaker_prefix}:{speaker}"
        else:
            speaker = speaker_prefix
        reply = agent.converse(text, speaker=speaker)
        message = _message(agent, text)
        message_id = int(message.value) if message else None
        if message_id is not None:
            scenario_message_ids.add(message_id)
        attrs = agent.s.node(message)["attrs"] if message else {}
        turn_rows.append({
            "turn": index, "speaker": speaker, "utterance": text,
            "reply": reply, "message_id": message_id,
            "route": attrs.get("communication_route"),
            "persistent_proposition_count": len(list(agent.inner.neighbours(
                message, "contributes_persistent_proposition"))) if message else 0,
        })
    agent.converse(INTERRUPTION, speaker="Neighbor")
    rules_before = len(agent.inner.export_rules())
    save_path = scratch / f"{scratch_tag}.save"
    agent.save(save_path)
    resumed = WorldAdapter.load(save_path)
    _configure(resumed, "restored" if mode in {"restored"} else (
        "full" if mode in {"full", "transcript_only"} else
        "no_teaching" if mode == "no_teaching" else
        "withdrawn") if mode not in {
            "withdrawn_possessive", "withdrawn_pronoun",
            "withdrawn_quoted_repair"} else mode)
    if mode == "transcript_only":
        _configure(resumed, "full")
    begin_session(resumed, session_id)
    rules_after = len(resumed.inner.export_rules())
    if mode == "transcript_only":
        for proposition in list(resumed.s.nodes("Proposition")):
            if resumed.s.node(proposition)["attrs"].get("session_id") == session_id:
                resumed.s.remove_node(proposition)
        for correction in list(resumed.s.nodes("PropositionCommitmentCorrection")):
            if resumed.s.node(correction)["attrs"].get("session_id") == session_id:
                resumed.s.remove_node(correction)
    messages_after = {int(m.value) for m in resumed.s.nodes("Message")}
    snapshot = _snapshot(resumed, session_id)
    return resumed, {
        "turns": turn_rows,
        "scenario_message_ids": sorted(scenario_message_ids),
        "rules_before_save": rules_before,
        "rules_after_reload": rules_after,
        "full_rule_reload": rules_before == rules_after,
        "raw_messages_survive": scenario_message_ids <= messages_after,
        "snapshot": snapshot,
    }


def _has_attitude(snapshot, expected):
    return any(str(row.get("holder") or "").casefold()
               == str(expected["holder"]).casefold()
               and str(row.get("commitment") or "").casefold()
               == str(expected["commitment"]).casefold()
               and _normal(expected["content_contains"]) in _normal(row.get("content"))
               for row in snapshot["attitudes"])


def _has_report(snapshot, expected):
    for row in snapshot["reports"]:
        if (str(row.get("holder") or "").casefold()
                != str(expected["holder"]).casefold()):
            continue
        if _normal(expected["content_contains"]) not in _normal(row.get("content")):
            continue
        if (expected.get("source_binding")
                and row.get("source_binding") != expected["source_binding"]):
            continue
        return True
    return False


def _source_linked(snapshot, holder, content_contains, scenario_ids):
    for row in snapshot["propositions"]:
        if (str(row.get("holder") or "").casefold() != holder.casefold()):
            continue
        if _normal(content_contains) not in _normal(row.get("content")):
            continue
        if row.get("source_message_ids") and set(
                row["source_message_ids"]).intersection(scenario_ids):
            return True
    return False


def _observed_arm(arm, checkpoint, mode, manifest, scratch):
    transcript_path = ROOT / manifest["observed_dialogue"]["transcript"]
    if sha(transcript_path) != manifest["observed_dialogue"]["transcript_sha256"]:
        raise AssertionError("frozen observed transcript hash mismatch")
    transcript = json.loads(transcript_path.read_text())
    turns = [row["qwen_utterance"] for row in transcript["turns"]]
    agent = WorldAdapter.load(checkpoint)
    _configure(agent, mode)
    session_id = f"orchard-observed:{arm}"
    resumed, replay = _replay(
        agent, turns, session_id, f"ObservedReplay:{arm}", f"observed-{arm}",
        mode, scratch)
    scenario = set(replay["scenario_message_ids"])
    turn_ids = {row["turn"]: row["message_id"] for row in replay["turns"]}
    spec = manifest["observed_dialogue"]
    queries = [_query(resumed, q["text"], f"IndependentEvaluator:{arm}")
               for q in spec["queries"]]
    query_pass = {}
    for q_spec, result in zip(spec["queries"], queries):
        contains = all(_normal(needle) in _normal(result["answer"])
                       for needle in q_spec["contains"])
        linked = bool(result["evidence_source_message_ids"])
        if mode == "transcript_only":
            query_pass[q_spec["id"]] = (
                result["route"] != "persistent_conversation_graph"
                and result["plan_id"] is None
                and not contains)
        elif arm in {"trained", "restored", "withdrawn_possessive",
                     "withdrawn_pronoun", "withdrawn_quoted_repair"}:
            # Selective-withdrawal arms are scored on the relevant answer below.
            query_pass[q_spec["id"]] = (
                result["route"] == "persistent_conversation_graph"
                and contains and linked
                and set(result["evidence_source_message_ids"]) <= scenario)
        else:
            # Negative controls must not release the acquired target answer
            # through the persistent route. A pre-existing explicit report
            # (holder "she") may still answer the report-source question
            # without the acquired Tessa binding.
            query_pass[q_spec["id"]] = not (
                contains and result["route"] == "persistent_conversation_graph")
    snapshot = replay["snapshot"]
    attitude_spec = spec["turn1_attitude"]
    report_spec = spec["turn1_report"]
    correction_spec = spec["turn6_correction"]
    has_belief = _has_attitude(snapshot, attitude_spec)
    has_report = _has_report(snapshot, report_spec)
    belief_linked = _source_linked(
        snapshot, attitude_spec["holder"], attitude_spec["content_contains"],
        scenario)
    report_linked = _source_linked(
        snapshot, report_spec["holder"], report_spec["content_contains"],
        scenario)
    corrections = snapshot["corrections"]
    correction = corrections[0] if len(corrections) == 1 else None
    correction_ok = bool(
        correction is not None
        and correction.get("correction_alignment") == correction_spec["alignment"]
        and turn_ids.get(correction_spec["target_turn"]) in
            correction.get("target_message_ids", [])
        and turn_ids.get(correction_spec["source_turn"]) in
            correction.get("recorded_by_message_ids", [])
        and correction.get("source_message_id") == turn_ids.get(
            correction_spec["source_turn"])
        and _normal(correction_spec["prior_contains"]) in _normal(
            correction.get("superseded_proposition"))
        and _normal(correction_spec["revised_contains"]) in _normal(
            correction.get("corrected_proposition"))
        and correction.get("prior_evidence_retained") is True)
    no_world_fact = all(
        row.get("epistemic_status") != "independently_verified"
        for row in snapshot["propositions"])
    full_like = mode in {"full", "restored"}
    checks = {
        "full_rule_reload": replay["full_rule_reload"],
        "eight_turns_replayed": len(replay["turns"]) == len(turns) == 8,
        "raw_messages_survive": replay["raw_messages_survive"],
        "no_independent_world_fact": no_world_fact,
    }
    if mode == "transcript_only":
        checks.update({
            "target_propositions_masked": len(snapshot["propositions"]) == 0,
            "corrections_masked": len(snapshot["corrections"]) == 0,
            "queries_abstain_from_retained_evidence": all(query_pass.values()),
        })
    elif full_like:
        turn1_reply = str(replay["turns"][0]["reply"] or "")
        turn6_reply = str(replay["turns"][5]["reply"] or "")
        checks.update({
            "possessive_belief_retained": has_belief,
            "possessive_belief_source_linked": belief_linked,
            "pronoun_report_retained": has_report,
            "pronoun_report_source_linked": report_linked,
            "unique_quoted_repair_applied": correction_ok,
            "turn1_attributed_reading_not_pretty_alias": (
                "tessa" in turn1_reply.casefold()
                and "pretty" not in turn1_reply.casefold()),
            "turn6_quoted_repair_acknowledged": (
                "linked your correction" in turn6_reply.casefold()
                or "recorded the revised" in turn6_reply.casefold()),
            "queries_answer_from_linked_evidence": all(query_pass.values()),
        })
    elif mode == "no_teaching" or mode == "withdrawn":
        checks.update({
            "no_acquired_possessive_belief": not has_belief,
            "no_acquired_pronoun_report": not has_report,
            "no_acquired_quoted_repair": len(corrections) == 0,
            "queries_do_not_claim_acquired_answers": all(query_pass.values()),
        })
    elif mode == "withdrawn_possessive":
        checks.update({
            "possessive_account_withdrawn": not has_belief,
            "quoted_repair_preserved": correction_ok,
            "attitude_query_withheld": not query_pass["tessa_attitude"],
            "report_query_withheld": not query_pass["tessa_report"],
            "quote_queries_preserved": (query_pass["quoted_revision"]
                                        and query_pass["quoted_history"]),
        })
    elif mode == "withdrawn_pronoun":
        checks.update({
            "possessive_belief_preserved": has_belief and belief_linked,
            "pronoun_report_withdrawn": not has_report,
            "quoted_repair_preserved": correction_ok,
            "attitude_query_preserved": query_pass["tessa_attitude"],
            "report_query_withheld": not query_pass["tessa_report"],
            "quote_queries_preserved": (query_pass["quoted_revision"]
                                        and query_pass["quoted_history"]),
        })
    elif mode == "withdrawn_quoted_repair":
        checks.update({
            "possessive_belief_preserved": has_belief and belief_linked,
            "pronoun_report_preserved": has_report and report_linked,
            "quoted_repair_withdrawn": len(corrections) == 0,
            "retained_queries_preserved": (query_pass["tessa_attitude"]
                                           and query_pass["tessa_report"]),
            "quote_queries_withheld": (not query_pass["quoted_revision"]
                                       and not query_pass["quoted_history"]),
        })
    return {
        "arm": arm, "mode": mode, "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha(checkpoint), "qwen_disconnected": True,
        "session_id": session_id,
        "turn_message_ids": {str(key): value for key, value in turn_ids.items()},
        "turns_replayed": replay["turns"],
        "rules_before_save": replay["rules_before_save"],
        "rules_after_reload": replay["rules_after_reload"],
        "snapshot": snapshot,
        "queries": queries,
        "query_checks": query_pass,
        "checks": checks,
        "passed": all(checks.values()),
    }


def _fresh_case(arm, checkpoint, mode, case, scratch, index):
    agent = WorldAdapter.load(checkpoint)
    _configure(agent, mode)
    session_id = f"orchard-fresh:{arm}:{case['id']}"
    speaker_prefix = f"Fresh:{arm}:{case['id']}"
    resumed, replay = _replay(
        agent, case["turns"], session_id, speaker_prefix,
        f"fresh-{arm}-{index}", mode, scratch)
    scenario = set(replay["scenario_message_ids"])
    turn_ids = {row["turn"]: row["message_id"] for row in replay["turns"]}
    snapshot = replay["snapshot"]
    queries = [_query(resumed, q["text"],
                      f"IndependentEvaluator:{arm}:{case['id']}")
               for q in case.get("queries", [])]
    full_like = mode in {"full", "restored"}
    is_transcript = mode == "transcript_only"
    is_old_control = case["id"] == "fresh_explicit_old_operation_control"
    is_plain = case["id"] == "fresh_plain_assertion_control"
    checks = {
        "full_rule_reload": replay["full_rule_reload"],
        "raw_messages_survive": replay["raw_messages_survive"],
    }
    expected_attitudes = case.get("expected_attitudes", [])
    expected_reports = case.get("expected_reports", [])
    if is_transcript:
        checks["target_propositions_masked"] = (
            len(snapshot["propositions"]) == 0
            and len(snapshot["corrections"]) == 0)
        for q_spec, result in zip(case.get("queries", []), queries):
            if not any(_normal(needle) in _normal(result["answer"])
                       for needle in q_spec["contains"]):
                checks[f"query_{q_spec['id']}_abstains"] = (
                    result["route"] != "persistent_conversation_graph")
        if case.get("expected_correction") is None:
            checks["no_quoted_correction"] = len(snapshot["corrections"]) == 0
        passed = all(checks.values())
        return _fresh_row(arm, case, mode, checkpoint, replay, snapshot,
                          queries, checks, passed)
    if full_like:
        for expected in expected_attitudes:
            checks[f"attitude_{expected['holder']}"] = (
                _has_attitude(snapshot, expected)
                and _source_linked(snapshot, expected["holder"],
                                   expected["content_contains"], scenario))
        for expected in expected_reports:
            checks[f"report_{expected['holder']}_{expected.get('source_binding', '')}"] = (
                _has_report(snapshot, expected)
                and _source_linked(snapshot, expected["holder"],
                                   expected["content_contains"], scenario))
        if case.get("expect_no_attitudes"):
            checks["no_attitudes"] = len(snapshot["attitudes"]) == 0
        if case.get("expect_no_reports"):
            checks["no_reports"] = len(snapshot["reports"]) == 0
        expected_correction = case.get("expected_correction")
        if expected_correction:
            matches = snapshot["corrections"]
            correction = matches[0] if len(matches) == 1 else None
            checks["unique_quoted_repair"] = bool(
                correction
                and correction.get("correction_alignment")
                == expected_correction["alignment"]
                and turn_ids.get(expected_correction["target_turn"]) in
                    correction.get("target_message_ids", [])
                and turn_ids.get(expected_correction["source_turn"]) in
                    correction.get("recorded_by_message_ids", [])
                and _normal(expected_correction["prior_contains"]) in _normal(
                    correction.get("superseded_proposition"))
                and _normal(expected_correction["revised_contains"]) in _normal(
                    correction.get("corrected_proposition"))
                and correction.get("prior_evidence_retained") is True)
        elif case.get("expect_abstain_correction"):
            checks["quoted_repair_abstains"] = len(snapshot["corrections"]) == 0
        for q_spec, result in zip(case.get("queries", []), queries):
            contains = all(_normal(needle) in _normal(result["answer"])
                           for needle in q_spec["contains"])
            checks[f"query_{q_spec['id']}"] = bool(
                contains
                and result["route"] == "persistent_conversation_graph"
                and result["evidence_source_message_ids"]
                and set(result["evidence_source_message_ids"]) <= scenario)
    elif is_old_control:
        for expected in expected_reports:
            checks[f"old_report_{expected['holder']}"] = (
                _has_report(snapshot, expected)
                and _source_linked(snapshot, expected["holder"],
                                   expected["content_contains"], scenario))
        for q_spec, result in zip(case.get("queries", []), queries):
            contains = all(_normal(needle) in _normal(result["answer"])
                           for needle in q_spec["contains"])
            checks[f"query_{q_spec['id']}"] = bool(
                contains and result["route"] == "persistent_conversation_graph"
                and result["evidence_source_message_ids"]
                and set(result["evidence_source_message_ids"]) <= scenario)
    elif is_plain:
        checks["no_attitudes"] = len(snapshot["attitudes"]) == 0
        checks["no_reports"] = len(snapshot["reports"]) == 0
    else:
        # No-teaching or withdrawn arms must not produce newly acquired forms.
        for expected in expected_attitudes:
            checks[f"no_acquired_attitude_{expected['holder']}"] = not _has_attitude(
                snapshot, expected)
        for expected in expected_reports:
            if expected.get("source_binding") in {
                    "pronoun_inherits_previous_clause_subject",
                    "possessive_contraction_subject"}:
                checks[f"no_acquired_report_{expected['holder']}"] = not _has_report(
                    snapshot, expected)
        expected_correction = case.get("expected_correction")
        if expected_correction:
            checks["no_acquired_quoted_repair"] = len(snapshot["corrections"]) == 0
        elif case.get("expect_abstain_correction"):
            checks["quoted_repair_abstains"] = len(snapshot["corrections"]) == 0
        for q_spec, result in zip(case.get("queries", []), queries):
            contains = all(_normal(needle) in _normal(result["answer"])
                           for needle in q_spec["contains"])
            if case["id"] in {
                    "fresh_greenhouse_possessive_pronoun",
                    "fresh_observatory_possessive_pronoun",
                    "fresh_quoted_repair_unique"}:
                checks[f"query_{q_spec['id']}_withheld"] = not (
                    contains and result["route"]
                    == "persistent_conversation_graph")
    passed = all(checks.values())
    return _fresh_row(arm, case, mode, checkpoint, replay, snapshot,
                      queries, checks, passed)


def _fresh_row(arm, case, mode, checkpoint, replay, snapshot, queries,
               checks, passed):
    return {
        "arm": arm, "case_id": case["id"], "split": case["split"],
        "domain": case.get("domain"), "mode": mode,
        "checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
        "qwen_disconnected": True,
        "turn_message_ids": {str(row["turn"]): row["message_id"]
                             for row in replay["turns"]},
        "turns_replayed": replay["turns"],
        "rules_before_save": replay["rules_before_save"],
        "rules_after_reload": replay["rules_after_reload"],
        "snapshot": snapshot, "queries": queries, "checks": checks,
        "passed": passed,
    }


def _observed_task(args):
    arm, checkpoint, mode, manifest = args
    with tempfile.TemporaryDirectory(prefix="qwen-orchard-observed-") as tmp:
        return _observed_arm(arm, Path(checkpoint), mode, manifest, Path(tmp))


def _fresh_task(args):
    arm, checkpoint, mode, case, index = args
    with tempfile.TemporaryDirectory(prefix="qwen-orchard-fresh-") as tmp:
        return _fresh_case(arm, Path(checkpoint), mode, case, Path(tmp), index)


def run(output: Path, trained: Path = TRAINED, base: Path = BASE,
        manifest_path: Path = MANIFEST, workers: int | None = None) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    observed_arms = [
        ("trained", trained, "full"),
        ("no_teaching", base, "no_teaching"),
        ("withdrawn", trained, "withdrawn"),
        ("restored", trained, "restored"),
        ("transcript_only", trained, "transcript_only"),
        ("withdrawn_possessive", trained, "withdrawn_possessive"),
        ("withdrawn_pronoun", trained, "withdrawn_pronoun"),
        ("withdrawn_quoted_repair", trained, "withdrawn_quoted_repair"),
    ]
    fresh_arms = [
        ("trained", trained, "full"),
        ("no_teaching", base, "no_teaching"),
        ("withdrawn", trained, "withdrawn"),
        ("restored", trained, "restored"),
        ("transcript_only", trained, "transcript_only"),
    ]
    observed_tasks = [(arm, str(checkpoint), mode, manifest)
                      for arm, checkpoint, mode in observed_arms]
    fresh_tasks = []
    index = 0
    for arm, checkpoint, mode in fresh_arms:
        for case in manifest["fresh_cases"]:
            index += 1
            fresh_tasks.append((arm, str(checkpoint), mode, case, index))
    if workers is None:
        workers = int(os.environ.get("OCELOT_MIGRATION_WORKERS", "1") or 1)
    if workers > 1 and (len(observed_tasks) + len(fresh_tasks)) > 1:
        with concurrent.futures.ProcessPoolExecutor(
                max_workers=min(workers, len(observed_tasks) + len(fresh_tasks)),
                max_tasks_per_child=1
        ) as executor:
            observed_futures = [executor.submit(_observed_task, task)
                                for task in observed_tasks]
            fresh_futures = [executor.submit(_fresh_task, task)
                             for task in fresh_tasks]
            observed = [future.result() for future in observed_futures]
            fresh = [future.result() for future in fresh_futures]
    else:
        with tempfile.TemporaryDirectory(prefix="qwen-orchard-paraphrase-") as tmp:
            scratch = Path(tmp)
            observed = [
                _observed_arm(arm, checkpoint, mode, manifest, scratch)
                for arm, checkpoint, mode in observed_arms]
            fresh = []
            index = 0
            for arm, checkpoint, mode in fresh_arms:
                for case in manifest["fresh_cases"]:
                    index += 1
                    fresh.append(_fresh_case(
                        arm, checkpoint, mode, case, scratch, index))
    observed_scores = {
        row["arm"]: {"passed": int(row["passed"]), "total": 1}
        for row in observed}
    fresh_scores = {}
    for arm, _, _ in fresh_arms:
        rows = [row for row in fresh if row["arm"] == arm]
        fresh_scores[arm] = {
            "passed": sum(1 for row in rows if row["passed"]),
            "total": len(rows)}
    report = {
        "schema": "qwen_persistent_orchard_paraphrase_eval.v1",
        "status": "completed",
        "qwen_connected": False,
        "qwen_calls_during_eval": 0,
        "manifest": str(manifest_path.relative_to(ROOT)),
        "manifest_sha256": sha(manifest_path),
        "inputs": {
            "trained": {"path": str(trained.relative_to(ROOT)),
                        "sha256": sha(trained)},
            "base": {"path": str(base.relative_to(ROOT)), "sha256": sha(base)},
        },
        "implementation_hashes": {
            "domains/persistent_conversation.py": sha(
                ROOT / "domains/persistent_conversation.py"),
            "domains/dialogue_relation_learning.py": sha(
                ROOT / "domains/dialogue_relation_learning.py"),
            "domains/proposition_commitment_constructions.py": sha(
                ROOT / "domains/proposition_commitment_constructions.py"),
        },
        "wall_seconds": round(time.monotonic() - started, 3),
        "observed_results": observed,
        "observed_scores": observed_scores,
        "fresh_results": fresh,
        "fresh_scores": fresh_scores,
        "interpretation_limit": (
            "This is an isolated targeted acquisition evaluation. Observed "
            "orchard dialogue is development evidence; fresh cases cover two "
            "new domains for possessive certainty plus pronoun source binding "
            "and three quoted-repair cases including ambiguity and different-"
            "speaker abstention. It does not establish broad conversational "
            "transfer or general query understanding."),
        "rerun_command": (
            "PYTHONPATH=./runners/dsl/python:. python "
            "scripts/qwen_persistent_orchard_paraphrase_eval.py --output "
            "/tmp/qwen-orchard-paraphrase-eval.json"),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trained", type=Path, default=TRAINED)
    parser.add_argument("--base", type=Path, default=BASE)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.trained, args.base,
                         args.manifest, workers=args.workers),
                     ensure_ascii=False))
