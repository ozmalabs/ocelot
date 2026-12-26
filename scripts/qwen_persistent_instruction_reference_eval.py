#!/usr/bin/env python3
"""Qwen-free evaluator for reference repair on imperative instructions.

This probes the ask-back consumer in disposable learners. It deliberately
separates unknown referents, a uniquely grounded antecedent, lexical unknowns,
and explicit names so that changing every ask-back into a reference question
cannot pass.
"""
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
from scripts.qwen_semantic_acquisition_experiment import _boot  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

CASES = [
    {"id": "live_unbound_him", "prior": [],
     "query": "Tell him we agree before the meeting.",
     "group": "unbound_reference", "expected": "inquire_reference",
     "referent": "him"},
    {"id": "heldout_unbound_her", "prior": [],
     "query": "Give her the report.",
     "group": "unbound_reference", "expected": "inquire_reference",
     "referent": "her"},
    {"id": "heldout_unbound_them", "prior": [],
     "query": "Tell them about the deadline.",
     "group": "unbound_reference", "expected": "inquire_reference",
     "referent": "them"},
    {"id": "ambiguous_antecedent_her", "prior": [
        "Mira and Leah are attending the planning meeting."],
     "query": "Give her the report.",
     "group": "antecedent_control", "expected": "inquire_reference",
     "referent": "her"},
    {"id": "unique_antecedent_her", "prior": [
        "Mira is attending the planning meeting."],
     "query": "Give her the report.",
     "group": "antecedent_control", "expected": "use_grounded_antecedent",
     "referent": "her", "name": "Mira"},
    {"id": "explicit_recipient_name", "prior": [],
     "query": "Give Mira the report.",
     "group": "negative_control", "expected": "no_reference_clarification",
     "referent": "Mira"},
    {"id": "lexical_unknown", "prior": [],
     "query": "What does glorp mean?",
     "group": "negative_control", "expected": "lexical_clarification",
     "referent": "glorp"},
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _last_inbound(agent, text):
    return next((m for m in reversed(list(agent.s.nodes("Message")))
                 if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                 and agent.s.node(m)["attrs"].get("text") == text), None)


def _classify(reply: str) -> str:
    value = str(reply or "").casefold()
    if ("which" in value or "who" in value) and "mean" in value:
        return "inquire_reference"
    if ("don't know" in value or "do not know" in value
            or "not familiar" in value or "what does it mean" in value):
        return "inquire_unknown"
    if "glorp" in value and ("mean" in value or "explain" in value):
        return "lexical_clarification"
    if "i'm checking whether" in value or "i understood that as an instruction" in value:
        return "instruction_gap"
    if not value or value == "i heard you.":
        return "acknowledgement"
    return "other"


def _pass(case, reply, kind):
    expected = case["expected"]
    if expected == "inquire_reference":
        return kind == expected and case["referent"].casefold() in reply.casefold()
    if expected == "use_grounded_antecedent":
        return kind not in {"inquire_reference", "inquire_unknown"} and \
            case["name"].casefold() in reply.casefold()
    if expected == "no_reference_clarification":
        return kind not in {"inquire_reference", "inquire_unknown"}
    return kind == expected


def run(output: Path):
    if output.exists():
        raise FileExistsError(output)
    started = time.monotonic()
    rows = []
    for case in CASES:
        agent = _boot(scheduler=True, learner=True)
        agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
        begin_session(agent, f"reference-eval:{case['id']}")
        transcript = []
        for prior in case["prior"]:
            reply = agent.converse(prior, speaker="ScenarioSource")
            transcript.append({"speaker": "ScenarioSource", "input": prior,
                               "reply": reply})
        rules_before = len(agent.inner.export_rules())
        with tempfile.TemporaryDirectory(prefix="instruction-reference-reload-") as d:
            save = Path(d) / "learner.save"
            agent.save(save)
            agent = WorldAdapter.load(save)
        agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
        begin_session(agent, f"reference-eval:{case['id']}")
        rules_after = len(agent.inner.export_rules())
        reply = agent.converse(case["query"], speaker="IndependentEvaluator")
        message = _last_inbound(agent, case["query"])
        attrs = agent.s.node(message)["attrs"] if message is not None else {}
        transcript.append({"speaker": "IndependentEvaluator",
                           "input": case["query"], "reply": reply})
        kind = _classify(reply)
        rows.append({
            "id": case["id"], "group": case["group"],
            "expected": case["expected"], "observed": kind,
            "reply": reply, "transcript": transcript,
            "input_message_id": int(message.value) if message else None,
            "route": attrs.get("communication_route"),
            "post_reload": True,
            "rules_before_reload": rules_before,
            "rules_after_reload": rules_after,
            "reload_pass": rules_before == rules_after,
            "comp_kind": attrs.get("comp_kind"),
            "comp_dispatch_path": attrs.get("comp_dispatch_path"),
            "comp_intent": attrs.get("comp_intent"),
            "comp_anaphor": attrs.get("comp_anaphor"),
            "pass": _pass(case, reply, kind),
        })
    scores = {group: {"passed": sum(r["pass"] for r in rows
                                    if r["group"] == group),
                      "total": sum(r["group"] == group for r in rows)}
              for group in sorted({r["group"] for r in rows})}
    report = {
        "schema": "qwen_persistent_instruction_reference_eval.v1",
        "status": "completed", "implementation_sha256": sha(
            ROOT / "domains/conversation_action.py"),
        "evaluator_sha256": sha(Path(__file__)),
        "qwen_calls": 0, "post_reload": True,
        "wall_seconds": round(time.monotonic() - started, 3),
        "results": rows, "scores": scores,
        "limitation": "This is an isolated consumer-boundary replay. It scores clarification act selection and simple antecedent controls; it does not claim learner acquisition or production adoption.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"report": str(output), "scores": scores,
                      "wall_seconds": report["wall_seconds"]}, indent=2))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output)
