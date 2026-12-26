#!/usr/bin/env python3
"""Isolated phase-A verification on a copy of the frozen OMP checkpoint.

Copies the frozen checkpoint into a temporary directory, forces the local
teacher disconnected, installs the current local-lesson rules, and replays the
original 38638 request, the 39012 correction, Improve your reasoning, and the
bare-noun control through the bounded ingest/native-release path. The output
records the original node lineage and the newly released reply + actual
SelfConcern for each replay. Nothing is written to the source checkpoint or
the live daemon; network/subprocess attempts are denied by an audit hook.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

import substrate_rs as rs  # noqa: E402
from domains.comprehend_text import comprehend_text  # noqa: E402
from substrate.seed_loader import manifest_for  # noqa: E402
from substrate.world_adapter import WorldAdapter  # noqa: E402

BASE = ROOT / "evaluation/reports/qwen_persistent_post_wordplay_cycle_20261218.save"
EXPECTED_BASE_SHA = (
    "0fa4482098494d7572bf872d32ac2f554ad4450bf228eb2afa95e1c18d8fd2cd")
WATCH = ("TeacherRequest", "TeacherEvidence", "HostAction", "LessonCandidate",
         "LessonReplay", "LearnedInstructionConstruction", "SelfConcern")
HASH_FILES = (
    "domains/comprehend_text.py",
    "domains/conversation_action.py",
    "domains/local_lesson_learning.py",
    "substrate/world_adapter.py",
    "seeds/local_lesson_learning.json",
    "seeds/conversation_self_concern.json",
    "runners/dsl/python/substrate_rs/_native.abi3.so",
)


def _sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ("" if value is None else str(value))


def _node(agent: Any, nid: int) -> dict:
    node = agent.s.node(rs.NodeID(int(nid)))
    return {"id": int(nid), "type": node.get("type"), "attrs": dict(node["attrs"])}


def _lineage(agent: Any, nid: int) -> dict:
    node = agent.s.node(rs.NodeID(int(nid)))
    attrs = node["attrs"]
    out = {
        "id": int(nid),
        "type": node.get("type"),
        "text": _text(attrs.get("text")),
        "comp_dispatch_path": attrs.get("comp_dispatch_path"),
        "comp_intent": attrs.get("comp_intent"),
        "comp_predicate": attrs.get("comp_predicate"),
        "comp_content": _text(attrs.get("comp_content")),
    }
    interpretation_id = attrs.get("communication_interpretation_id")
    if interpretation_id is not None:
        try:
            iid = int(getattr(interpretation_id, "value", interpretation_id))
            inode = agent.s.node(rs.NodeID(iid))
            ia = inode["attrs"]
            out["interpretation"] = {
                "id": iid,
                "type": inode.get("type"),
                "dispatch_path": ia.get("dispatch_path"),
                "intent": ia.get("intent"),
                "kind": ia.get("kind"),
                "kind_conflict": ia.get("kind_conflict"),
            }
        except Exception:
            pass
    concerns = []
    for edge in agent.s.incident_edges(rs.NodeID(int(nid))):
        src = int(getattr(edge["src"], "value", edge["src"]))
        tgt = int(getattr(edge["tgt"], "value", edge["tgt"]))
        if edge["type"] != "about_message":
            continue
        other = src if tgt == int(nid) else tgt
        onode = agent.s.node(rs.NodeID(other))
        if onode.get("type") in {"SelfConcern", "StandingConcern"}:
            oa = onode["attrs"]
            concerns.append({
                "id": other, "type": onode.get("type"),
                "source": oa.get("source"), "kind": oa.get("kind"),
                "status": oa.get("status"), "content": _text(oa.get("content")),
            })
    out["about_message_concerns"] = concerns
    return out


def _snapshot_ids(agent: Any, kinds) -> dict[str, set[int]]:
    out = {}
    for kind in kinds:
        try:
            out[kind] = {
                int(getattr(node, "value", node))
                for node in agent.s.nodes(kind) if agent.s.has_node(node)}
        except Exception:
            out[kind] = set()
    return out


def replay(agent: Any, text: str) -> dict:
    before = _snapshot_ids(agent, WATCH)
    comp = comprehend_text(agent, text)
    language = (comp.dispatch or {}).get("language_evidence") or {}
    prediction = {
        "intent": comp.intent,
        "path": (comp.dispatch or {}).get("path"),
        "target": (comp.dispatch or {}).get("target"),
        "object": (comp.dispatch or {}).get("object"),
        "predicate": (comp.dispatch or {}).get("predicate"),
        "referent_status": language.get("referent_status"),
        "repair_evidence": language.get("repair_evidence"),
        "action_target_alternatives": language.get("action_target_alternatives"),
        "action_target_candidates": language.get("action_target_candidates"),
    }
    mid = agent.ingest_turn(text, speaker="user")
    reply = None
    for _ in range(20):
        agent.tick(max_steps=200)
        agent.comprehend()
        agent.settle_post_comprehension_authority([mid.value])
        reply = agent.release_graph_selected_response(mid)
        if reply:
            break
    after = _snapshot_ids(agent, WATCH)
    attrs = agent.s.node(mid)["attrs"]
    new_self_concerns = []
    for node in agent.inner.in_neighbours(mid, "about_message"):
        if not agent.s.has_node(node):
            continue
        if agent.s.node(node).get("type") != "SelfConcern":
            continue
        if int(node.value) in before["SelfConcern"]:
            continue
        ca = agent.s.node(node)["attrs"]
        new_self_concerns.append({
            "id": int(node.value),
            "source": ca.get("source"),
            "kind": ca.get("kind"),
            "status": ca.get("status"),
            "content": _text(ca.get("content")),
        })
    deltas = {
        kind: sorted(int(node.value) for node in agent.s.nodes(kind)
                     if agent.s.has_node(node) and int(node.value) not in before[kind])
        for kind in WATCH
    }
    return {
        "text": text,
        "mid": int(mid.value),
        "prediction": prediction,
        "message": {
            "comp_dispatch_path": attrs.get("comp_dispatch_path"),
            "comp_intent": attrs.get("comp_intent"),
            "comp_predicate": attrs.get("comp_predicate"),
            "comp_content": _text(attrs.get("comp_content")),
            "comp_object_surface": _text(attrs.get("comp_object_surface")),
            "comp_referent_status": attrs.get("comp_referent_status"),
            "comp_repair_evidence": attrs.get("comp_repair_evidence"),
            "comp_action_target_candidates_json": attrs.get(
                "comp_action_target_candidates_json"),
        },
        "released": reply,
        "new_self_concerns": new_self_concerns,
        "deltas": deltas,
    }


def run(output: Path, *, blocked_io: list[str] | None = None) -> dict:
    started = time.monotonic()
    base_sha = _sha(BASE)
    if base_sha != EXPECTED_BASE_SHA:
        raise ValueError("frozen checkpoint digest changed")
    with tempfile.TemporaryDirectory(prefix="ocelot-phase-a-") as tmp:
        copy_path = Path(tmp) / "isolated-checkpoint.save"
        shutil.copy2(BASE, copy_path)
        agent = WorldAdapter.load(str(copy_path))
        try:
            agent.inner.set_attr(agent.agent, "local_qwen_teacher_enabled", 0)
            agent.inner.load_seed_manifest(
                manifest_for("local_lesson_learning"), agent.agent)
            lineage = {
                "38638": _lineage(agent, 38638),
                "39012": _lineage(agent, 39012),
            }
            original_texts = {
                "38638": _text(agent.s.node(rs.NodeID(38638))["attrs"].get("text")),
                "39012": _text(agent.s.node(rs.NodeID(39012))["attrs"].get("text")),
            }
            cases = {
                "original_38638_request": replay(agent, original_texts["38638"]),
                "correction_39012": replay(agent, original_texts["39012"]),
                "improve_your_reasoning": replay(agent, "Improve your reasoning."),
                "bare_noun_reasoning": replay(agent, "Improve reasoning."),
            }
            rules = {
                "total": len(agent.inner.export_rules()),
                "local_rules": sorted(
                    rule["name"] for rule in agent.inner.export_rules()
                    if str(rule.get("name") or "").startswith("ll_")
                    or rule.get("name") == "clarify_ambiguous_self_improvement_target"),
            }
        finally:
            agent.close()
    report = {
        "schema": "ocelot_phase_a_verify.v1",
        "checkpoint": str(BASE.relative_to(ROOT)),
        "checkpoint_sha256": base_sha,
        "isolated_copy": True,
        "teacher_disconnected": True,
        "qwen_teacher_calls": 0,
        "model_calls": 0,
        "blocked_python_io": list(blocked_io or []),
        "sources": {name: _sha(ROOT / name) for name in HASH_FILES},
        "original_lineage": lineage,
        "rules": rules,
        "cases": cases,
        "checks": {
            "38638_distinct_from_39012": (
                cases["original_38638_request"]["prediction"]["path"] == "satisfiable"
                and cases["original_38638_request"]["prediction"]["target"]
                == "self_curriculum"
                and cases["correction_39012"]["prediction"]["path"] == "instruction"
            ),
            "39012_target_not_pronoun": (
                cases["correction_39012"]["message"]["comp_content"]
                == "instruction understanding"
                and "'instruction understanding'" in (
                    cases["correction_39012"]["released"] or "")
                and "'your'" not in (
                    cases["correction_39012"]["released"] or "")
            ),
            "39012_actual_self_concern": (
                [c["content"] for c in cases["correction_39012"]["new_self_concerns"]]
                == ["instruction understanding"]
            ),
            "possessive_reply_and_concern": (
                cases["improve_your_reasoning"]["message"]["comp_content"] == "reasoning"
                and [c["content"] for c in cases["improve_your_reasoning"]["new_self_concerns"]]
                == ["reasoning"]
                and "'reasoning'" in (cases["improve_your_reasoning"]["released"] or "")
            ),
            "bare_noun_preserved": (
                cases["bare_noun_reasoning"]["message"]["comp_content"] == "reasoning"
                and [c["content"] for c in cases["bare_noun_reasoning"]["new_self_concerns"]]
                == ["reasoning"]
            ),
            "no_new_teacher_or_host_records": all(
                not case["deltas"]["TeacherRequest"]
                and not case["deltas"]["TeacherEvidence"]
                and not case["deltas"]["HostAction"]
                for case in cases.values()
            ),
            "candidates_preserved": (
                "your" in (cases["improve_your_reasoning"]["message"]
                           ["comp_action_target_candidates_json"] or "")
                and "reasoning" in (cases["improve_your_reasoning"]["message"]
                                    ["comp_action_target_candidates_json"] or "")
            ),
        },
        "cost": {
            "wall_seconds": round(time.monotonic() - started, 3),
            "qwen_tokens": 0,
            "model_calls": 0,
            "blocked_python_io_attempts": len(blocked_io or []),
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    attempts: list[str] = []

    def deny(event: str, _args: Any) -> None:
        if event in {"socket.connect", "socket.sendto", "subprocess.Popen",
                     "os.system"}:
            attempts.append(event)
            raise PermissionError(event)

    sys.addaudithook(deny)
    report = run(args.output, blocked_io=attempts)
    print(json.dumps({
        "output": str(args.output),
        "checks": report["checks"],
        "cost": report["cost"],
        "blocked_python_io": report["blocked_python_io"],
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
