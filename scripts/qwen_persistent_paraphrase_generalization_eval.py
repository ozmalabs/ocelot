#!/usr/bin/env python3
"""Qwen-free pre-frozen paraphrase generalization with matched arms.

One isolated copy per arm is saved and reloaded before any fresh case. Cases
are never written by or shown to Qwen; the manifest was frozen before this
evaluator ran. Each arm runs every fresh case in its own session.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

from domains.persistent_conversation import begin_session
from scripts.qwen_persistent_orchard_paraphrase_eval import (
    _has_attitude,
    _has_report,
    _message,
    _normal,
    _query,
    _snapshot,
    _source_linked,
)
from substrate.world_adapter import WorldAdapter

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/curricula/qwen_persistent_paraphrase_generalization_v1.json"
DEFAULT_CHECKPOINT = ROOT / "evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-trained.save"
ARMS = ("trained", "restored", "no_teaching", "consolidation_disabled",
        "withdrawn", "transcript_only")
OPERATION_TYPES = (
    "LearnedPropositionCommitmentConstruction",
    "LearnedPropositionDiscourseModifier",
    "LearnedQuotedRepairConstruction",
)
INTERRUPTION = "The paintbrushes are stored in the shed."


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _norm_contains(text: str, needles: list[str]) -> bool:
    value = _normal(text).replace("does not independently establish",
                                  "not independent confirmation")
    return all(_normal(n).replace("does not independently establish",
                                  "not independent confirmation") in value
               for n in needles)


def _set_operation_status(agent, status: str) -> int:
    changed = 0
    for node_type in OPERATION_TYPES:
        for node in agent.s.nodes(node_type):
            agent.s.set_attr(node, "status", status)
            changed += 1
    return changed


def _prepare_arm(source: Path, arm: str, scratch: Path) -> tuple[WorldAdapter, dict]:
    agent = WorldAdapter.load(source)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    changed = 0
    if arm in {"trained", "transcript_only"}:
        pass
    elif arm == "restored":
        changed += _set_operation_status(agent, "withdrawn")
        first = scratch / "restore-withdrawn.save"
        agent.save(first)
        agent = WorldAdapter.load(first)
        _set_operation_status(agent, "retained")
    elif arm == "withdrawn":
        changed = _set_operation_status(agent, "withdrawn")
    elif arm == "consolidation_disabled":
        changed = _set_operation_status(agent, "pending_consolidation")
    elif arm == "no_teaching":
        changed = _set_operation_status(agent, "not_taught")
    else:
        raise ValueError(arm)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    path = scratch / f"arm-{arm}.save"
    agent.save(path)
    resumed = WorldAdapter.load(path)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    return resumed, {"arm": arm, "checkpoint": str(path), "changed_statuses": changed,
                     "reloaded": True}


def _record_turn(agent, text, speaker):
    reply = agent.converse(text, speaker=speaker)
    message = _message(agent, text)
    return {
        "text": text, "speaker": speaker, "reply": reply,
        "message_id": int(message.value) if message else None,
    }


def _score_case(agent, arm: str, case: dict, session_id: str, scratch: Path) -> dict:
    trained_like = arm in {"trained", "restored"}
    transcript_only = arm == "transcript_only"
    if case.get("isolated"):
        return _score_isolated(agent, arm, case, session_id, trained_like,
                               transcript_only)
    begin_session(agent, session_id)
    turn_rows = []
    scenario_ids = set()
    for index, turn in enumerate(case["turns"], start=1):
        speaker = str(turn.get("speaker") or f"Source-{index}")
        if index == 1:
            speaker = f"{speaker}:{session_id}"
        else:
            speaker = f"{speaker}:{session_id}"
        row = _record_turn(agent, str(turn["text"]), speaker)
        row["turn"] = index
        turn_rows.append(row)
        if row["message_id"]:
            scenario_ids.add(row["message_id"])
    agent.converse(INTERRUPTION, speaker=f"Neighbor:{session_id}")
    # A per-case save/reload makes the query post-reload on every arm.
    saved = scratch / f"case-{arm}-{case['id']}.save"
    before_rules = len(agent.inner.export_rules())
    agent.save(saved)
    resumed = WorldAdapter.load(saved)
    resumed.s.set_attr(resumed.agent, "local_qwen_teacher_enabled", 0)
    after_rules = len(resumed.inner.export_rules())
    begin_session(resumed, session_id)
    if transcript_only:
        for prop in list(resumed.s.nodes("Proposition")):
            if resumed.s.node(prop)["attrs"].get("session_id") == session_id:
                resumed.s.remove_node(prop)
        for corr in list(resumed.s.nodes("PropositionCommitmentCorrection")):
            if resumed.s.node(corr)["attrs"].get("session_id") == session_id:
                resumed.s.remove_node(corr)
    snapshot = _snapshot(resumed, session_id)
    turn_ids = {row["turn"]: row["message_id"] for row in turn_rows}
    checks = {
        "full_rule_reload": before_rules == after_rules,
        "raw_messages_survive": all(
            resumed.s.has_node(next((m for m in resumed.s.nodes("Message")
                                     if row["message_id"] == int(m.value)), None))
            for row in turn_rows if row["message_id"] is not None),
    }
    queries = []
    for spec in case.get("queries", []):
        result = _query(resumed, spec["text"], f"Evaluator:{arm}:{case['id']}")
        contains = _norm_contains(result["answer"], spec["contains"])
        result["contains_expected"] = contains
        queries.append((spec, result))
    expect_att = case.get("expect_attitudes", [])
    expect_rep = case.get("expect_reports", [])
    expect_corr = case.get("expect_correction")
    if trained_like:
        for expected in expect_att:
            checks[f"attitude_{expected['holder']}"] = (
                _has_attitude(snapshot, expected)
                and _source_linked(snapshot, expected["holder"],
                                   expected["content_contains"], scenario_ids))
        for expected in expect_rep:
            checks[f"report_{expected['holder']}"] = (
                _has_report(snapshot, expected)
                and _source_linked(snapshot, expected["holder"],
                                   expected["content_contains"], scenario_ids))
        if case.get("expect_no_world_fact"):
            checks["no_world_fact"] = all(
                row.get("epistemic_status") != "independently_verified"
                for row in snapshot["propositions"])
        if expect_corr is not None:
            crows = snapshot["corrections"]
            if expect_corr.get("count") == 0:
                checks["correction_abstains"] = len(crows) == 0
            else:
                corr = crows[0] if len(crows) == 1 else None
                checks["correction"] = bool(
                    corr is not None
                    and corr.get("correction_alignment") == expect_corr["alignment"]
                    and turn_ids.get(expect_corr["target_turn"]) in corr.get("target_message_ids", [])
                    and turn_ids.get(expect_corr["source_turn"]) in corr.get("recorded_by_message_ids", [])
                    and _normal(expect_corr["prior_contains"]) in _normal(corr.get("superseded_proposition"))
                    and _normal(expect_corr["revised_contains"]) in _normal(corr.get("corrected_proposition"))
                    and corr.get("prior_evidence_retained") is True)
        for spec, result in queries:
            contains = result["contains_expected"]
            if spec.get("withhold"):
                checks[f"query_{spec['id']}_withheld"] = not (
                    contains and result["route"] == "persistent_conversation_graph")
            else:
                linked = bool(result["evidence_source_message_ids"]) and set(
                    result["evidence_source_message_ids"]).issubset(scenario_ids)
                checks[f"query_{spec['id']}"] = (
                    contains and result["route"] == "persistent_conversation_graph"
                    and linked)
    else:
        # Negative/control arms: no acquired structural evidence may be
        # produced for any fresh case, and queries must not release the target
        # answer through the persistent graph.
        checks["no_attitudes"] = len(snapshot["attitudes"]) == 0
        # A legacy parser can still produce an unbound pronoun report ("she")
        # or an explicit-source report ("Owen says ...") without the acquired
        # construction. The control forbids acquired source binding, not the
        # pre-existing explicit/unresolved path.
        checks["no_acquired_reports"] = all(
            row.get("source_binding") != "pronoun_inherits_previous_clause_subject"
            for row in snapshot["reports"])
        checks["no_corrections"] = len(snapshot["corrections"]) == 0
        if transcript_only:
            checks["target_propositions_masked"] = (
                len(snapshot["propositions"]) == 0
                and len(snapshot["corrections"]) == 0)
        for spec, result in queries:
            if not spec.get("control_allow_existing", False):
                checks[f"query_{spec['id']}_withheld"] = not (
                    result["contains_expected"]
                    and result["route"] == "persistent_conversation_graph")
    return {
        "case_id": case["id"], "group": case.get("group"), "arm": arm,
        "turns": turn_rows, "snapshot": snapshot,
        "queries": [result for _spec, result in queries],
        "checks": checks, "passed": all(checks.values()),
        "rules_before_save": before_rules, "rules_after_reload": after_rules,
    }


def _score_isolated(agent, arm, case, session_id, trained_like, transcript_only):
    source_turns = case["turn_session_a"]
    begin_session(agent, session_id + ":A")
    a_rows = []
    a_ids = set()
    for index, turn in enumerate(source_turns, start=1):
        row = _record_turn(agent, str(turn["text"]),
                           f"{turn.get('speaker') or 'Source'}:{session_id}:A")
        row["turn"] = index
        a_rows.append(row)
        if row["message_id"]:
            a_ids.add(row["message_id"])
    agent.converse(INTERRUPTION, speaker=f"Neighbor:{session_id}")
    if transcript_only:
        for prop in list(agent.s.nodes("Proposition")):
            if agent.s.node(prop)["attrs"].get("session_id") == session_id + ":A":
                agent.s.remove_node(prop)
    snapshot_a = _snapshot(agent, session_id + ":A")
    checks = {"raw_messages_survive": all(
        agent.s.has_node(next((m for m in agent.s.nodes("Message")
                               if row["message_id"] == int(m.value)), None))
        for row in a_rows if row["message_id"] is not None)}
    a_spec = case["session_a_query"]
    a_result = _query(agent, a_spec["text"], f"Evaluator:{arm}:A")
    a_contains = all(_normal(n) in _normal(a_result["answer"])
                     for n in a_spec["contains"])
    expected_a = case["expect_session_a_attitude"]
    if trained_like:
        checks["session_a_attitude"] = (
            _has_attitude(snapshot_a, expected_a)
            and _source_linked(snapshot_a, expected_a["holder"],
                               expected_a["content_contains"], a_ids))
        checks["session_a_query"] = (
            a_contains and a_result["route"] == "persistent_conversation_graph"
            and bool(a_result["evidence_source_message_ids"])
            and set(a_result["evidence_source_message_ids"]).issubset(a_ids))
    else:
        checks["session_a_no_acquired_attitude"] = len(snapshot_a["attitudes"]) == 0
        checks["session_a_query_withheld"] = not (
            a_contains and a_result["route"] == "persistent_conversation_graph")
    # New clean session B must not reuse session A's retained proposition.
    # The transcript-only arm has already removed all session-A semantic
    # propositions; the remaining checks above prove raw messages survive.
    begin_session(agent, session_id + ":B")
    b_spec = case["session_b_query"]
    b_result = _query(agent, b_spec["text"], f"Evaluator:{arm}:B")
    b_contains = all(_normal(n) in _normal(b_result["answer"])
                     for n in b_spec["contains"])
    checks["clean_session_b_withholds_a"] = not (
        b_contains and b_result["route"] == "persistent_conversation_graph"
        and set(b_result["evidence_source_message_ids"]).intersection(a_ids))
    return {
        "case_id": case["id"], "group": case.get("group"), "arm": arm,
        "turns": a_rows, "snapshot": snapshot_a,
        "queries": [a_result, b_result], "checks": checks,
        "passed": all(checks.values()),
    }


def _case_worker(args):
    checkpoint, arm, case = args
    with tempfile.TemporaryDirectory(prefix="qwen-paraphrase-gen-case-") as tmp:
        scratch = Path(tmp)
        agent, meta = _prepare_arm(Path(checkpoint), arm, scratch)
        row = _score_case(agent, arm, case,
                          f"gen:{arm}:{case['id']}", scratch)
        return arm, row, meta


def run(checkpoint: Path, output: Path, manifest_path: Path = MANIFEST,
        workers: int | None = None) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    rows = []
    arm_meta = {}
    tasks = [(str(checkpoint), arm, case)
             for arm in ARMS for case in manifest["cases"]]
    if workers is None:
        workers = int(os.environ.get("OCELOT_MIGRATION_WORKERS", "1") or 1)
    if workers > 1 and len(tasks) > 1:
        with concurrent.futures.ProcessPoolExecutor(
                max_workers=min(workers, len(tasks)),
                max_tasks_per_child=1) as executor:
            results = list(executor.map(_case_worker, tasks))
        for arm, row, meta in results:
            arm_meta.setdefault(arm, meta)
            rows.append(row)
    else:
        with tempfile.TemporaryDirectory(prefix="qwen-paraphrase-gen-") as tmp:
            scratch = Path(tmp)
            for arm in ARMS:
                agent, meta = _prepare_arm(checkpoint, arm, scratch)
                arm_meta[arm] = meta
                for case in manifest["cases"]:
                    row = _score_case(agent, arm, case,
                                      f"gen:{arm}:{case['id']}", scratch)
                    rows.append(row)
    scores = {}
    for arm in ARMS:
        selected = [row for row in rows if row["arm"] == arm]
        scores[arm] = {
            "passed": sum(1 for row in selected if row["passed"]),
            "total": len(selected),
        }
    report = {
        "schema": "qwen_persistent_paraphrase_generalization_eval.v1",
        "status": "completed",
        "qwen_connected": False,
        "qwen_calls": 0,
        "checkpoint": str(checkpoint),
        "checkpoint_sha256": sha(checkpoint),
        "manifest": str(manifest_path.relative_to(ROOT)),
        "manifest_sha256": sha(manifest_path),
        "implementation_sha256": {
            "domains/proposition_commitment_constructions.py": sha(
                ROOT / "domains/proposition_commitment_constructions.py"),
            "domains/dialogue_relation_learning.py": sha(
                ROOT / "domains/dialogue_relation_learning.py"),
            "domains/persistent_conversation.py": sha(
                ROOT / "domains/persistent_conversation.py"),
        },
        "arm_preparation": arm_meta,
        "scores": scores,
        "results": rows,
        "wall_seconds": round(time.monotonic() - started, 3),
        "limitation": (
            "Fresh pre-frozen cases exercise the promoted operation set and "
            "paired negative/control arms; matched control arms disable all "
            "learned proposition constructions, not just one teacher session. "
            "This is targeted paraphrase generalization, not broad open-domain "
            "conversation evaluation."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--workers", type=int, default=None)
    args = parser.parse_args()
    print(json.dumps(run(args.checkpoint, args.output, args.manifest,
                         workers=args.workers),
                     ensure_ascii=False))
