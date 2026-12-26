#!/usr/bin/env python3
"""Qwen-free graph and dialogue evaluation of coordinated report scope."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]
from domains.persistent_conversation import begin_session  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

MANIFEST = ROOT / "data/curricula/qwen_persistent_reported_scope_v3.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _content(agent, proposition, edge):
    children = list(agent.inner.neighbours(proposition, edge))
    if len(children) != 1:
        return ""
    return str(agent.s.node(children[0])["attrs"].get("content_surface") or "")


def _run_case(checkpoint: Path, case: dict, arm: str, case_index: int,
              scratch: Path) -> dict:
    agent = WorldAdapter.load(checkpoint)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    session_id = f"reported-scope:{arm}:{case['id']}"
    begin_session(agent, session_id)
    for turn in case["turns"]:
        agent.converse(turn, speaker="ScenarioSource")
    # A real interruption followed by complete rule and graph reload.
    agent.converse("The paintbrushes are stored in the shed.", speaker="Neighbor")
    save_path = scratch / f"{arm}.{case_index}.roundtrip.save"
    expected_rules = len(agent.inner.export_rules())
    agent.save(save_path)
    agent = WorldAdapter.load(save_path)
    agent.s.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
    begin_session(agent, session_id)
    propositions = [p for p in agent.s.nodes("Proposition")
                   if agent.s.node(p)["attrs"].get("session_id") == session_id]
    source_messages = {int(m.value) for m in agent.s.nodes("Message")
                       if agent.s.node(m)["attrs"].get("from") == "interlocutor"
                       and agent.s.node(m)["attrs"].get("text") in case["turns"]}
    reports = [p for p in propositions
               if agent.s.node(p)["attrs"].get("predicate") == "reported_speech"]
    attitudes = [p for p in propositions
                 if str(agent.s.node(p)["attrs"].get("predicate") or "")
                 .startswith("attitude:")]
    report_checks = []
    for expected in case["expected_reports"]:
        matches = [p for p in reports
                   if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                   == expected["source"].casefold()]
        content = _content(agent, matches[0], "reports_content") if len(matches) == 1 else ""
        source_links = (list(agent.inner.neighbours(matches[0],
                              "supported_by_source_message"))
                        if len(matches) == 1 else [])
        report_checks.append({
            "expected": expected,
            "matched_report_ids": [int(p.value) for p in matches],
            "content": content,
            "source_message_ids": [int(m.value) for m in source_links],
            "passed": len(matches) == 1 and
                      expected["content_contains"].casefold() in content.casefold() and
                      agent.s.node(matches[0])["attrs"].get("epistemic_status")
                      == "attributed_not_verified" and
                      len(source_links) == 1 and
                      int(source_links[0].value) in source_messages,
        })
    attitude_checks = []
    for expected in case["expected_attitudes"]:
        matches = [p for p in attitudes
                   if str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                   == expected["holder"].casefold()
                   and agent.s.node(p)["attrs"].get("commitment")
                   == expected["commitment"]]
        content = _content(agent, matches[0], "attitude_content") if len(matches) == 1 else ""
        source_links = (list(agent.inner.neighbours(matches[0],
                              "supported_by_source_message"))
                        if len(matches) == 1 else [])
        attitude_checks.append({
            "expected": expected,
            "matched_attitude_ids": [int(p.value) for p in matches],
            "content": content,
            "source_message_ids": [int(m.value) for m in source_links],
            "passed": len(matches) == 1 and
                      expected["content_contains"].casefold() in content.casefold()
                      and not any(term.casefold() in content.casefold()
                                  for term in expected.get("content_excludes", []))
                      and len(source_links) == 1
                      and int(source_links[0].value) in source_messages,
        })
    question = case.get("question")
    answer = agent.converse(question, speaker="IndependentEvaluator") if question else ""
    expected_answer = case.get("expected_answer_contains") or []
    answer_pass = (all(token.casefold() in answer.casefold() for token in expected_answer)
                   if expected_answer else not (answer.startswith("ERROR:") or
                       any(str(agent.s.node(p)["attrs"].get("holder") or "").casefold()
                           in answer.casefold() for p in reports)))
    false_fact_nodes = []
    for phrase in case.get("must_not_assert") or []:
        false_fact_nodes.extend(int(p.value) for p in propositions
            if phrase.casefold() in str(agent.s.node(p)["attrs"].get("content_surface")
                                        or "").casefold()
            and agent.s.node(p)["attrs"].get("epistemic_status")
            == "speaker_asserted_not_verified")
    return {
        "case_id": case["id"], "split": case["split"], "arm": arm,
        "turns": case["turns"], "post_reload": True,
        "rules_before_save": expected_rules,
        "rules_after_reload": len(agent.inner.export_rules()),
        "proposition_count": len(propositions),
        "reported_speech_nodes": [{"id": int(p.value),
            "source": agent.s.node(p)["attrs"].get("holder"),
            "content": _content(agent, p, "reports_content"),
            "epistemic_status": agent.s.node(p)["attrs"].get("epistemic_status")}
            for p in reports],
        "attitude_nodes": [{"id": int(p.value),
            "holder": agent.s.node(p)["attrs"].get("holder"),
            "commitment": agent.s.node(p)["attrs"].get("commitment"),
            "content": _content(agent, p, "attitude_content")}
            for p in attitudes],
        "report_checks": report_checks,
        "attitude_checks": attitude_checks,
        "query": question, "answer": answer, "answer_pass": answer_pass,
        "unsupported_assertion_nodes": false_fact_nodes,
        "passed": (all(row["passed"] for row in report_checks + attitude_checks)
                   and answer_pass and not false_fact_nodes
                   and expected_rules == len(agent.inner.export_rules())),
        "answer_route": next((agent.s.node(m)["attrs"].get("communication_route")
            for m in reversed(list(agent.s.nodes("Message")))
            if agent.s.node(m)["attrs"].get("text") == question), None) if question else None,
        "checkpoint": str(checkpoint), "checkpoint_sha256": sha(checkpoint),
    }


def run(checkpoints: dict[str, Path], output: Path,
        manifest_path: Path = MANIFEST) -> dict:
    if output.exists():
        raise FileExistsError(output)
    manifest_path = manifest_path.resolve()
    manifest = json.loads(manifest_path.read_text())
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="qwen-reported-scope-") as scratch_dir:
        scratch = Path(scratch_dir)
        results = [_run_case(path, case, arm, index, scratch)
                   for arm, path in checkpoints.items()
                   for index, case in enumerate(manifest["cases"])]
    scores = {}
    for split in ("development", "heldout"):
        for arm in checkpoints:
            rows = [r for r in results if r["split"] == split and r["arm"] == arm]
            scores[f"{split}:{arm}"] = {
                "passed": sum(row["passed"] for row in rows), "total": len(rows)}
    report = {
        "schema": "qwen_persistent_reported_scope_eval.v1",
        "status": "completed", "qwen_connected": False,
        "manifest": str(manifest_path.relative_to(ROOT)),
        "manifest_sha256": sha(manifest_path),
        "evaluator_sha256": sha(Path(__file__).resolve()),
        "input_checkpoints": {arm: {"path": str(path), "sha256": sha(path)}
                              for arm, path in checkpoints.items()},
        "wall_seconds": round(time.monotonic() - started, 3),
        "scores": scores, "results": results,
        "limitation": "This targeted probe does not measure full conversational competence. Graph checks establish source and scope only for the frozen scenarios; released answers still use Jabberwock's bounded query handlers.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--trained-checkpoint", type=Path, required=True)
    parser.add_argument("--no-teaching-checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run({"trained": args.trained_checkpoint,
                          "no_teaching": args.no_teaching_checkpoint}, args.output,
                         manifest_path=args.manifest),
                     ensure_ascii=False))
