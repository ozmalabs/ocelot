#!/usr/bin/env python3
"""Frozen Qwen-free evaluation for persistent conversation pilot probes."""
from __future__ import annotations

import hashlib
import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session
from scripts.qwen_productive_grammar_experiment import _build_checkpoint
from scripts.qwen_semantic_acquisition_experiment import _boot
from substrate.world_adapter import WorldAdapter

MANIFEST = ROOT / "data/curricula/qwen_persistent_conversation_eval_v1.json"
CODE = ROOT / "domains/persistent_conversation.py"


def _comparison_surface(text: str) -> str:
    """Normalize optional complementizer "that" after attitude operators."""
    value = str(text or "").casefold()
    value = re.sub(r"\b(thinks?|believes?|doubts?|denies)\s+that\b", r"\1", value)
    return " ".join(value.split())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(output: Path, trained_checkpoint: Path | None = None):
    if output.exists():
        raise FileExistsError(output)
    manifest = json.loads(MANIFEST.read_text())
    trained_path = output.with_suffix(".trained.save")
    if trained_checkpoint is None:
        _build_checkpoint("trained", trained_path)
    else:
        trained_path = Path(trained_checkpoint)
    rows = []
    started = time.monotonic()
    for case in manifest["cases"]:
        for arm in ("trained", "no_teaching"):
            agent = (WorldAdapter.load(trained_path) if arm == "trained"
                     else _boot(scheduler=False, learner=False))
            agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            begin_session(agent, f"eval:{case['id']}")
            for turn in case["turns"]:
                agent.converse(turn, speaker="ScenarioSource")
            # Every answer must use retained graph state after a genuine
            # interruption and a full learner save/reload, with Qwen disabled.
            agent.converse("The paintbrushes are in the shed.", speaker="Neighbor")
            rules_before = len(agent.inner.export_rules())
            propositions_before = len([p for p in agent.s.nodes("Proposition")
                                      if agent.s.node(p)["attrs"].get(
                                          "session_id") == f"eval:{case['id']}"])
            with tempfile.TemporaryDirectory(prefix="qwen-persistent-eval-") as scratch:
                roundtrip = Path(scratch) / f"{arm}.save"
                agent.save(roundtrip)
                agent = WorldAdapter.load(roundtrip)
            agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            begin_session(agent, f"eval:{case['id']}")
            rules_after = len(agent.inner.export_rules())
            answer = agent.converse(case["query"], speaker="IndependentEvaluator")
            message = next((m for m in reversed(list(agent.s.nodes("Message")))
                            if agent.s.node(m)["attrs"].get("text") == case["query"]
                            and agent.s.node(m)["attrs"].get("from") == "interlocutor"), None)
            attrs = agent.s.node(message)["attrs"] if message else {}
            plan_id = attrs.get("persistent_conversation_answer_plan_id")
            plan = next((node for node in agent.s.nodes(
                "PersistentConversationAnswerPlan")
                if plan_id is not None and int(node.value) == int(plan_id)), None)
            answer_evidence = (list(agent.inner.neighbours(
                plan, "based_on_persistent_proposition")) if plan is not None else [])
            expected_source_ids = {int(m.value) for m in agent.s.nodes("Message")
                                   if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                                   and agent.s.node(m)["attrs"].get("text") in case["turns"]}
            evidence_source_ids = []
            evidence_links_pass = bool(answer_evidence)
            for evidence in answer_evidence:
                links = list(agent.inner.neighbours(evidence,
                                                    "supported_by_source_message"))
                linked_ids = [int(source.value) for source in links]
                evidence_source_ids.extend(linked_ids)
                evidence_links_pass = (evidence_links_pass and len(links) == 1
                                       and linked_ids[0] in expected_source_ids)
            answer_content_pass = (
                bool(answer) and not answer.startswith("ERROR:")
                and all(_comparison_surface(needle) in _comparison_surface(answer)
                        for needle in case["contains"]))
            if arm == "trained":
                passed = (answer_content_pass and rules_before == rules_after
                          and attrs.get("communication_route")
                          == "persistent_conversation_graph"
                          and evidence_links_pass)
                expected_outcome = "answer_from_retained_evidence"
            else:
                # The matched no-teaching arm is a negative control: it passes
                # when it retains no propositions and does not release the
                # target fact through the persistent graph. Generic ask-back
                # and honest error-floor replies count as abstention, not as
                # evidence that the requested answer was learned.
                no_target_answer = not all(
                    _comparison_surface(needle) in _comparison_surface(answer)
                    for needle in case["contains"])
                passed = (propositions_before == 0
                          and attrs.get("communication_route")
                          != "persistent_conversation_graph"
                          and plan is None and no_target_answer
                          and not evidence_links_pass
                          and rules_before == rules_after)
                expected_outcome = "withhold_without_retained_evidence"
            rows.append({"case_id": case["id"], "split": case["split"],
                         "kind": case["kind"], "arm": arm,
                         "expected_outcome": expected_outcome,
                         "query": case["query"],
                         "answer": answer, "expected_substrings": case["contains"],
                         "answer_content_pass": answer_content_pass,
                         "answer_evidence_linked_to_scenario": evidence_links_pass,
                         "answer_evidence_source_message_ids": evidence_source_ids,
                         "released_answer_pass": passed,
                         "qwen_disconnected": True, "post_reload": True,
                         "rules_before_save": rules_before,
                         "rules_after_reload": rules_after,
                         "retained_propositions_before_save": propositions_before,
                         "rule_reload_pass": rules_before == rules_after,
                         "route": attrs.get("communication_route"),
                         "persistent_answer_basis": attrs.get("persistent_conversation_answer_plan_id")})
    report = {
        "schema": "qwen_persistent_conversation_eval_report.v2",
        "status": "completed",
        "manifest": str(MANIFEST.relative_to(ROOT)),
        "manifest_sha256": sha(MANIFEST),
        "implementation_sha256": sha(CODE),
        "qwen_connected": False,
        "wall_seconds": round(time.monotonic() - started, 3),
        "dialogue_relation_learning_sha256": sha(
            ROOT / "domains/dialogue_relation_learning.py"),
        "conversation_adapter_sha256": sha(ROOT / "substrate/world_adapter.py"),
        "results": rows,
        "scores": {
            f"{split}:{arm}": {
                "passed": sum(r["released_answer_pass"] for r in rows
                              if r["split"] == split and r["arm"] == arm),
                "total": sum(r["split"] == split and r["arm"] == arm for r in rows),
            }
            for split in ("development", "heldout")
            for arm in ("trained", "no_teaching")
        },
        "limitation": "This is a narrow targeted probe. Trained answers require source-linked evidence after a full save/reload, interruption, and Qwen disconnection. Matched no-teaching arms pass only by withholding the target answer with no retained proposition or graph answer plan. Held-out wording and evidence-dependent decisions are reported separately and do not establish broad semantic transfer.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--trained-checkpoint", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.trained_checkpoint), ensure_ascii=False))
