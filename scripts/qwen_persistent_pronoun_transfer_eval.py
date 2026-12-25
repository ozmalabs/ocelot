#!/usr/bin/env python3
"""Qwen-free post-reload test of attributed pronoun evidence in instructions."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from scripts.qwen_productive_grammar_experiment import _build_checkpoint  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402


CASES = (
    {"id": "heldout_first_person_she_report", "arm": "trained",
     "prior": [("I use she/her pronouns.", "Leah")],
     "query": "Give her the report.", "expected_referent": "Leah"},
    {"id": "heldout_first_person_they_report", "arm": "trained",
     "prior": [("I use they/them pronouns.", "Ravi")],
     "query": "Give them the report.", "expected_referent": "Ravi"},
    {"id": "no_pronoun_evidence", "arm": "trained",
     "prior": [("Leah said that Tomas doubts the ferry leaves at six.", "Leah")],
     "query": "Give her the report.", "expected_referent": None},
    {"id": "mismatched_pronoun_evidence", "arm": "trained",
     "prior": [("I use he/him pronouns.", "Tomas")],
     "query": "Give her the report.", "expected_referent": None},
    {"id": "correction_updates_current_pronouns", "arm": "trained",
     "prior": [("I use she/her pronouns.", "Leah"),
               ('Actually, when I said "I use she/her pronouns", I meant '
                "I use they/them pronouns.", "Leah")],
     "query": "Give them the report.", "expected_referent": "Leah",
     "expected_correction": True},
    {"id": "correction_withdraws_stale_pronouns", "arm": "trained",
     "prior": [("I use she/her pronouns.", "Leah"),
               ('Actually, when I said "I use she/her pronouns", I meant '
                "I use they/them pronouns.", "Leah")],
     "query": "Give her the report.", "expected_referent": None},
    {"id": "unmarked_conflicting_reports_abstain", "arm": "trained",
     "prior": [("I use she/her pronouns.", "Leah"),
               ("I use they/them pronouns.", "Leah")],
     "query": "Give her the report.", "expected_referent": None},
    {"id": "ambiguous_matching_people", "arm": "trained",
     "prior": [("I use she/her pronouns.", "Mira"),
               ("I use she/her pronouns.", "Leah")],
     "query": "Give her the report.", "expected_referent": None},
    {"id": "matched_no_teaching", "arm": "untrained",
     "prior": [("I use she/her pronouns.", "Leah")],
     "query": "Give her the report.", "expected_referent": "Leah"},
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _inbound(agent, text):
    return next((message for message in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(message)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(message)["attrs"].get("text") == text), None)


def _run_case(case, checkpoint):
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"pronoun-transfer:{case['id']}"
    begin_session(agent, session_id)
    transcript = []
    source_props = []
    for text, speaker in case["prior"]:
        reply = agent.converse(text, speaker=speaker)
        message = _inbound(agent, text)
        attrs = agent.s.node(message)["attrs"] if message else {}
        transcript.append({"speaker": speaker, "input": text, "reply": reply,
                           "message_id": int(message.value) if message else None,
                           "capture": attrs.get("persistent_proposition_capture"),
                           "capture_count": attrs.get("persistent_proposition_count")})
        source_props.extend(
            proposition for proposition in agent.s.nodes("Proposition")
            if agent.s.node(proposition)["attrs"].get("session_id") == session_id
            and agent.s.node(proposition)["attrs"].get("source_message_id")
            == (int(message.value) if message else -1))
    rules_before = len(agent.inner.export_rules())
    with tempfile.TemporaryDirectory(prefix="persistent-pronoun-transfer-") as temp:
        save = Path(temp) / "learner.save"
        agent.save(save)
        agent = WorldAdapter.load(save)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    rules_after = len(agent.inner.export_rules())
    reply = agent.converse(case["query"], speaker="IndependentEvaluator")
    message = _inbound(agent, case["query"])
    attrs = agent.s.node(message)["attrs"] if message else {}
    intent = str(attrs.get("comp_intent") or "")
    target = attrs.get("language_resolved_reference_target")
    linked_prop = attrs.get("persistent_reference_binding_proposition_id")
    linked_source = attrs.get("persistent_reference_binding_source_message_id")
    linked_correction = attrs.get(
        "persistent_reference_binding_correction_id")
    if linked_prop is not None:
        linked_prop = int(linked_prop)
    if linked_source is not None:
        linked_source = int(linked_source)
    if linked_correction is not None:
        linked_correction = int(linked_correction)
    if target is None and linked_prop is not None \
            and intent.startswith("do:") and intent.endswith(")"):
        target = intent.rsplit("(", 1)[-1][:-1]
    linked_source_text = None
    if linked_source is not None:
        source = next((node for node in agent.s.nodes("Message")
                       if int(node.value) == linked_source), None)
        if source is not None:
            linked_source_text = agent.s.node(source)["attrs"].get("text")

    expected = case["expected_referent"]
    reference_pass = (str(target or "").casefold() == expected.casefold()
                      and linked_prop is not None and linked_source is not None
                      and linked_source_text in {text for text, _ in case["prior"]}
                      and (not case.get("expected_correction")
                           or linked_correction is not None)) \
        if expected else (target is None and linked_prop is None
                          and linked_correction is None
                          and reply.startswith("Who do you mean"))
    action_completed = bool(attrs.get("instruction_execution_receipt_id"))
    quoted = reply.split('"', 2)
    resolved_surface = quoted[1] if len(quoted) == 3 else None
    goal_created = any(
        agent.s.node(goal)["attrs"].get("resolved_command") == resolved_surface
        for goal in agent.inner.neighbours(agent.agent, "has_goal")
        if agent.s.has_node(goal)
        and agent.s.node(goal)["attrs"].get("kind") == "instruction")
    transcript.append({"speaker": "IndependentEvaluator", "input": case["query"],
                       "reply": reply, "intent": attrs.get("comp_intent"),
                       "resolved_target": target,
                       "binding_proposition_id": linked_prop,
                       "binding_source_message_id": linked_source,
                       "binding_correction_id": linked_correction,
                       "binding_source_text": linked_source_text,
                       "route": attrs.get("communication_route")})
    return {
        "id": case["id"], "arm": case["arm"], "expected_referent": expected,
        "observed_referent": target, "reference_transfer_pass": reference_pass,
        "action_completed": action_completed, "reply": reply,
        "intent": intent, "route": attrs.get("communication_route"),
        "goal_created": goal_created,
        "prior_proposition_count": len(source_props),
        "prior_propositions": [dict(agent.s.node(p)["attrs"]) for p in source_props],
        "binding_proposition_id": linked_prop,
        "binding_source_message_id": linked_source,
        "binding_correction_id": linked_correction,
        "binding_source_text": linked_source_text,
        "transcript": transcript, "post_reload": True,
        "qwen_disabled": True, "rules_before_reload": rules_before,
        "rules_after_reload": rules_after, "reload_pass": rules_before == rules_after,
        "pass": reference_pass and rules_before == rules_after,
    }


def run(output: Path):
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="pronoun-transfer-checkpoints-") as temp:
        checkpoints = {}
        for arm in ("trained", "untrained"):
            checkpoints[arm] = Path(temp) / f"{arm}.save"
            _build_checkpoint(arm, checkpoints[arm])
        rows = [_run_case(case, checkpoints[case["arm"]]) for case in CASES]
    score = {arm: {"passed": sum(row["pass"] for row in rows
                                  if row["arm"] == arm),
                   "total": sum(row["arm"] == arm for row in rows)}
             for arm in ("trained", "untrained")}
    report = {
        "schema": "qwen_persistent_pronoun_transfer_eval.v1",
        "status": "completed", "qwen_calls": 0, "post_reload": True,
        "wall_seconds": round(time.monotonic() - started, 3),
        "source_code_sha256": _sha(ROOT / "domains/persistent_conversation.py"),
        "evaluator_sha256": _sha(Path(__file__)),
        "scores": score, "results": rows,
        "limitation": (
            "This tests source-linked referent selection from explicit dialogue "
            "pronoun reports, not delivery of the requested action. The available "
            "Give action still has no execution faculty; a grounded intent is not "
            "counted as an action completion. Trained/no-teaching parity measures "
            "whether this transfer is supplied by the new semantic consumer rather "
            "than acquired from Qwen."),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "scores": score,
                      "wall_seconds": report["wall_seconds"],
                      "action_completed": sum(row["action_completed"] for row in rows)},
                     indent=2))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    run(parser.parse_args().output)
