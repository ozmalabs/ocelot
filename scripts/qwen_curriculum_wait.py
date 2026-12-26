"""Keep the Qwen pilot idle until Jabberwock records a graph-owned offer."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlencode
from urllib.error import URLError
from urllib.request import Request, urlopen

from domains.qwen_teacher import CALL_JOURNAL_ENV
from scripts.qwen_curriculum import learner_offer

STATUS_LOG_MAX_BYTES = 5 * 1024 * 1024
SUMMARY_INTERVAL_SECONDS = 300.0
CONVERSATION_PANEL_INTERVAL_SECONDS = 6 * 60 * 60
CONVERSATION_PANEL_RETRY_SECONDS = 300.0
CONVERSATION_SELECTION_RETRY_SECONDS = 180.0
EXPERIMENT_RETENTION_INTERVAL_SECONDS = 300.0
JABBERWOCK_API = "http://127.0.0.1:8788"
CONVERSATION_PANEL_API = (
    JABBERWOCK_API + "/api/learning/conversation-evaluation")


def _publish(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(text.rstrip() + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def _conversation_panel_path() -> Path:
    return (Path.home() / ".local" / "state" / "jabberwock-local-qwen"
            / "bulk-conversation-current.json")


def _save_panel_payload(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def _ingest_panel_report(path: Path, payload: dict) -> dict:
    submitted = {key: value for key, value in payload.items()
                 if key != "graph_ingestion"}
    request = Request(
        CONVERSATION_PANEL_API,
        data=json.dumps(submitted, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=25) as response:
        result = json.load(response)
    payload["graph_ingestion"] = result
    _save_panel_payload(path, payload)
    return result


def _maybe_refresh_conversation_panel(log_path: Path) -> dict:
    """Periodically feed a Qwen-free dialogue replay back into Jabberwock."""
    report_path = _conversation_panel_path()
    report = None
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        pass
    now = datetime.now(timezone.utc)
    report_time = None
    if isinstance(report, dict):
        try:
            report_time = datetime.fromisoformat(
                str(report.get("evaluated_at") or "").replace("Z", "+00:00"))
        except ValueError:
            pass
    is_recent = (report_time is not None
                 and (now - report_time).total_seconds()
                 < CONVERSATION_PANEL_INTERVAL_SECONDS)
    ingestion = ((report or {}).get("graph_ingestion")
                 if isinstance(report, dict) else None)
    if is_recent:
        if isinstance(ingestion, dict) and ingestion.get("ok"):
            return {"state": "conversation_panel_current",
                    "batch_id": ingestion.get("batch_id"),
                    "concern_count": len(ingestion.get("concern_ids", []))}
        try:
            ingestion = _ingest_panel_report(report_path, report)
            return {"state": "conversation_panel_ingested",
                    "batch_id": ingestion.get("batch_id"),
                    "concern_count": len(ingestion.get("concern_ids", [])),
                    "duplicate": bool(ingestion.get("duplicate"))}
        except Exception as exc:
            return {"state": "conversation_panel_ingest_failed",
                    "failure_kind": type(exc).__name__}

    checkpoint_dir = (Path.home() / ".local" / "state"
                      / "jabberwock-local-qwen" / "checkpoints")
    checkpoints = sorted(checkpoint_dir.glob("snapshot-*.save"),
                         key=lambda item: item.stat().st_mtime)
    if not checkpoints:
        return {"state": "conversation_panel_waiting_for_checkpoint"}
    panel_script = Path(__file__).with_name("qwen_bulk_conversation_panel.py")
    try:
        subprocess.run(
            [sys.executable, str(panel_script), str(checkpoints[-1]),
             "--output", str(report_path), "--ingest"],
            cwd=Path(__file__).resolve().parents[1],
            env=dict(os.environ), capture_output=True, text=True,
            # The broad panel boots an isolated HTTP clone for each held-out
            # scenario; on the constrained learner host it can take close to
            # 15 minutes. Leave room for normal scheduler load so unattended
            # runs do not discard a nearly complete independent evaluation.
            check=True, timeout=1800)
        updated = json.loads(report_path.read_text(encoding="utf-8"))
        ingestion = updated.get("graph_ingestion") or {}
        return {"state": ("conversation_panel_completed"
                          if ingestion.get("ok") else
                          "conversation_panel_ingest_failed"),
                "passed_cases": (updated.get("summary") or {}).get("passed"),
                "total_cases": (updated.get("summary") or {}).get("total"),
                "batch_id": ingestion.get("batch_id"),
                "concern_count": len(ingestion.get("concern_ids", []))}
    except Exception as exc:
        return {"state": "conversation_panel_run_failed",
                "failure_kind": type(exc).__name__}


def _record_panel_status(log_path: Path, result: dict) -> None:
    with log_path.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({
            "updated_at": datetime.now(timezone.utc).isoformat(), **result,
        }) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def _summary_input(checkpoint: Path | None) -> dict:
    if checkpoint is None:
        return {"state": "idle", "learning": {"verified_skills": [],
                "language_attempts": [], "note": "No saved learner checkpoint exists."}}
    graph = json.loads(checkpoint.read_text(encoding="utf-8"))["graph"]
    nodes = graph.get("nodes", [])
    records = [n["attrs"] for n in nodes if n.get("type") == "QwenCurriculumRecord"
               and n.get("attrs", {}).get("status") == "verified"]
    counts = {}
    for record in records:
        skill = str(record.get("skill") or "unknown")
        entry = counts.setdefault(skill, {"skill": skill, "verified_records": 0,
                                           "latest_held_out": None})
        entry["verified_records"] += 1
        entry["latest_held_out"] = {
            "passed": record.get("held_out_passed"),
            "total": record.get("held_out_total"),
        }
    language_records = [n["attrs"] for n in nodes if n.get("type") == "QwenLanguageRecord"
                        and n.get("attrs", {}).get("status") == "verified"]
    language_attempts = [n["attrs"] for n in nodes if n.get("type") == "QwenLanguageAttempt"]
    profile = _profile_learning_evidence()
    return {
        "state": "idle_no_graph_offer",
        "learning": {
            "cumulative_verified_skills": list(counts.values()),
            "verified_language_records": len(language_records),
            "recent_language_attempts": [{
                "outcome": x.get("outcome"),
                "failure_reason": x.get("failure_reason"),
            } for x in language_attempts[-5:]],
            "note": ("Verified record totals include repeated practice on prior pilot tasks; "
                     "do not describe repetitions as new capability growth. The separate "
                     "conversation-profile graph below may contain newer learning."),
            "conversation_profile": profile,
        },
    }


def _profile_learning_evidence() -> dict:
    """Read-only snapshot of adopted knowledge in the live Jabberwock graph."""
    def fetch(node_type: str, limit: int = 200) -> list[dict]:
        probe = urlencode({"type": node_type, "offset": 0, "limit": 1})
        with urlopen(f"{JABBERWOCK_API}/api/debug/graph/nodes?{probe}", timeout=15) as response:
            total = int(json.load(response).get("total", 0))
        query = urlencode({"type": node_type, "offset": max(0, total - limit), "limit": limit})
        with urlopen(f"{JABBERWOCK_API}/api/debug/graph/nodes?{query}", timeout=15) as response:
            payload = json.load(response)
        return payload.get("nodes", []) if payload.get("ok") else []

    try:
        panel_directory = (Path.home() / ".local" / "state"
                           / "jabberwock-local-qwen")
        panel_candidates = [panel_directory / name for name in (
            "bulk-conversation-current.json", "bulk-conversation-baseline.json")]
        panel = None
        for panel_path in sorted(
                (path for path in panel_candidates if path.is_file()),
                key=lambda path: path.stat().st_mtime, reverse=True):
            try:
                candidate = json.loads(panel_path.read_text(encoding="utf-8"))
                if candidate.get("schema") in {
                        "jabberwock_bulk_conversation_panel.v1",
                        "jabberwock_bulk_conversation_panel.v2",
                        "jabberwock_bulk_conversation_panel.v3",
                        "jabberwock_bulk_conversation_panel.v4",
                        "jabberwock_bulk_conversation_panel.v5"}:
                    panel = candidate
                    break
            except (OSError, ValueError, TypeError):
                continue
        constructions = fetch("LearnedInstructionConstruction")
        code_shapes = fetch("ShapeSignature")
        replays = fetch("LessonReplay")
        requests = fetch("TeacherRequest")
        lessons = fetch("LessonCandidate")
        evidence_nodes = fetch("TeacherEvidence")
        bulk_routes = fetch("BulkConversationIntentRoute", 100)
        experiments = fetch("Experiment", 100)
        self_concerns = fetch("SelfConcern", 150)
        curriculum_selections = fetch("SelfCurriculumSelection", 100)
        evidence_by_id = {int(node["id"]): node.get("attrs", {})
                          for node in evidence_nodes
                          if str(node.get("id", "")).isdigit()}
        replay_by_id = {int(node["id"]): node.get("attrs", {})
                        for node in replays
                        if str(node.get("id", "")).isdigit()}
        experiment_by_id = {int(node["id"]): node.get("attrs", {})
                            for node in experiments
                            if str(node.get("id", "")).isdigit()}
        recent_teacher_lessons = []
        for lesson in lessons[-8:]:
            lesson_id = int(lesson["id"])
            attrs = lesson.get("attrs", {})
            try:
                with urlopen(f"{JABBERWOCK_API}/api/debug/graph/nodes/{lesson_id}",
                             timeout=8) as response:
                    detail = json.load(response)
            except (OSError, ValueError):
                detail = {}
            edges = detail.get("edges", [])
            evidence_id = next((int(edge["tgt"]) for edge in edges
                                if edge.get("type") == "grounded_in_evidence"
                                and str(edge.get("tgt", "")).isdigit()), None)
            replay_ids = [int(edge["tgt"]) for edge in edges
                          if edge.get("type") == "validated_by"
                          and str(edge.get("tgt", "")).isdigit()]
            evidence = evidence_by_id.get(evidence_id, {}) if evidence_id is not None else {}
            recent_teacher_lessons.append({
                "lesson_id": lesson_id,
                "evidence_id": evidence_id,
                "status": attrs.get("status"),
                "alignment_status": attrs.get("alignment_status"),
                "unresolved_reason": attrs.get("unresolved_reason"),
                "lesson_key": str(attrs.get("lesson_key") or "")[:160],
                "teacher_source": evidence.get("teacher_source"),
                "teacher_verdict": evidence.get("verdict"),
                "question_kind": evidence.get("question_kind"),
                "verification_policy": evidence.get("verification_policy"),
                "candidate_concepts": [x.get("name") for x in
                    evidence.get("candidate_concepts", []) if isinstance(x, dict)][:4],
                "candidate_constructions": [x.get("name") for x in
                    evidence.get("candidate_constructions", []) if isinstance(x, dict)][:4],
                "replays": [replay_by_id.get(replay_id, {}).get("outcome")
                            for replay_id in replay_ids],
                "qwen_free_transfer_passed": bool(
                    attrs.get("qwen_free_transfer_passed")
                    or attrs.get("post_reload_transfer_passed")),
            })
        messages = fetch("Message", 200)
        messages_by_id = {int(node.get("id")): node.get("attrs", {})
                          for node in messages if str(node.get("id", "")).isdigit()}
        resolved_request_texts = {
            " ".join(str(attrs.get("text") or "").split()).casefold()
            for attrs in messages_by_id.values()
            if attrs.get("from") == "interlocutor"
            and attrs.get("turn_outcome") == "reply_released"
        }
        answered_bulk_families = {
            str(node.get("attrs", {}).get("intent_family") or "")
            for node in bulk_routes
            if messages_by_id.get(
                int(node.get("attrs", {}).get("source_turn_id") or -1), {}
            ).get("turn_outcome") == "reply_released"
        }
        unhandled_turns = []
        for reply in messages:
            attrs = reply.get("attrs", {})
            if attrs.get("terminal_outcome") not in {"explicit_error", "no_response_expected"}:
                continue
            detail_url = f"{JABBERWOCK_API}/api/debug/graph/nodes/{reply.get('id')}"
            try:
                with urlopen(detail_url, timeout=8) as response:
                    detail = json.load(response)
            except (OSError, ValueError):
                continue
            request_id = next((edge.get("tgt") for edge in detail.get("edges", [])
                               if edge.get("type") == "responds_to"), None)
            request = messages_by_id.get(int(request_id), {}) if request_id is not None else {}
            # One turn can have an intermediate terminal error and a later
            # successful reply surface; only report errors when the request
            # itself still lacks a released response.
            if request.get("turn_outcome") == "reply_released" or request.get("turn_reply_surface"):
                continue
            request_text = str(request.get("text") or "")
            if (" ".join(request_text.split()).casefold()
                    in resolved_request_texts):
                continue
            if (request.get("comp_intent") == "satisfiable:self_curriculum"
                    and "self_curriculum_directive" in answered_bulk_families):
                continue
            teacher = next((node.get("attrs", {}) for node in reversed(requests)
                            if request_text and request_text[:120]
                            in str(node.get("attrs", {}).get("question_content") or "")), {})
            unhandled_turns.append({
                "request": request_text[:240],
                "reply": str(attrs.get("text") or "")[:180],
                "outcome": attrs.get("terminal_outcome"),
                "teacher_tier": teacher.get("teacher_tier"),
                "teacher_status": teacher.get("status"),
            })
        retained_code_shapes = []
        for node in code_shapes:
            attrs = node.get("attrs", {})
            if (attrs.get("kind") != "code_write_construction"
                    or attrs.get("replay_outcome") != "passed"):
                continue
            try:
                template = json.loads(attrs.get("ground_template") or "{}")
                description = template.get("desc")
            except (TypeError, ValueError):
                description = None
            retained_code_shapes.append({
                "name": attrs.get("name"), "description": description,
                "originating_task": str(attrs.get("taught_for") or "")[:240],
                "teacher": attrs.get("teacher_source"),
                "evaluator": attrs.get("evaluator_id"),
                "replay": attrs.get("replay_outcome"),
                "passed_cases": attrs.get("passed_cases"),
                "total_cases": attrs.get("total_cases"),
            })
        try:
            with urlopen(f"{JABBERWOCK_API}/api/self_improvement", timeout=8) as response:
                improvement_items = json.load(response).get("items", [])
        except (OSError, ValueError, TypeError):
            improvement_items = []
        recent_teacher_requests = []
        for node in requests[-50:]:
            request_id = int(node.get("id") or -1)
            try:
                with urlopen(
                        f"{JABBERWOCK_API}/api/debug/graph/nodes/{request_id}",
                        timeout=8) as response:
                    detail = json.load(response)
            except (OSError, ValueError):
                detail = {}
            evidence_ids = [int(edge["tgt"]) for edge in detail.get("edges", [])
                            if edge.get("type") == "has_evidence"
                            and str(edge.get("tgt", "")).isdigit()]
            evidence = [evidence_by_id[eid] for eid in evidence_ids
                        if eid in evidence_by_id]
            recent_teacher_requests.append({
                "request_id": request_id,
                "status": node.get("attrs", {}).get("status"),
                "origin": node.get("attrs", {}).get("origin"),
                "tier": node.get("attrs", {}).get("teacher_tier"),
                "question_kind": node.get("attrs", {}).get("question_kind"),
                "clarification_round": node.get("attrs", {}).get(
                    "clarification_round"),
                "predicate": node.get("attrs", {}).get("question_predicate"),
                "question_content": str(
                    node.get("attrs", {}).get("question_content") or "")[:300],
                "evidence_verdicts": [item.get("verdict") for item in evidence],
                "evidence_ids": evidence_ids,
                "evidence_missing_assumptions": [
                    str(assumption)[:220] for item in evidence
                    for assumption in item.get("missing_assumptions", [])[:2]],
                "candidate_constructions": [
                    item.get("name") for evidence_item in evidence
                    for item in evidence_item.get("candidate_constructions", [])
                    if isinstance(item, dict)][:4],
            })
        return {
            "status": "available",
            "adopted_constructions": [{
                "name": node["attrs"].get("name"),
                "connective": node["attrs"].get("connective"),
                "operation": node["attrs"].get("operation"),
                "source": node["attrs"].get("source"),
            } for node in constructions if node.get("attrs", {}).get("status") == "adopted"],
            "lesson_replays": [{
                "outcome": node["attrs"].get("outcome"),
                "validation_kind": node["attrs"].get("validation_kind"),
                "evaluator_id": node["attrs"].get("evaluator_id"),
                "passed_cases": node["attrs"].get("passed_cases"),
                "total_cases": node["attrs"].get("total_cases"),
            } for node in replays[-5:]],
            "recent_temporal_transfers": [{
                "question": str(node["attrs"].get("text") or "")[:240],
                "reply": str(node["attrs"].get("turn_reply_surface") or "")[:240],
                "outcome": node["attrs"].get("turn_outcome"),
            } for node in messages
                if node.get("attrs", {}).get("communication_route")
                == "learned_temporal_construction"][-2:],
            "recent_unhandled_turns": unhandled_turns[-2:],
            "recent_code_write_attempts": [{
                "request": str(node["attrs"].get("code_write_request")
                               or node["attrs"].get("text") or "")[:240],
                "outcome": node["attrs"].get("code_write_outcome"),
                "reply": str(node["attrs"].get("turn_reply_surface") or "")[:240],
                "independent_contract": node["attrs"].get(
                    "code_write_independent_contract"),
                "independent_contract_passed": node["attrs"].get(
                    "code_write_independent_contract_passed"),
            } for node in messages
                if node.get("attrs", {}).get("code_write_outcome")][-5:],
            "recent_bulk_conversation_routes": [{
                "intent_family": node.get("attrs", {}).get("intent_family"),
                "intent_families": node.get("attrs", {}).get("intent_families", []),
                "consumer": node.get("attrs", {}).get("consumer"),
                "operation": node.get("attrs", {}).get("operation"),
                "subask_count": node.get("attrs", {}).get("subask_count"),
                "completed_families": node.get("attrs", {}).get("completed_families", []),
                "subask_outcomes": node.get("attrs", {}).get("subask_outcomes", []),
                "selected_concern_count": node.get("attrs", {}).get(
                    "selected_concern_count"),
                "turn_id": node.get("attrs", {}).get("source_turn_id"),
                "turn_outcome": messages_by_id.get(
                    int(node.get("attrs", {}).get("source_turn_id") or -1), {}
                ).get("turn_outcome"),
                "reply": str(messages_by_id.get(
                    int(node.get("attrs", {}).get("source_turn_id") or -1), {}
                ).get("turn_reply_surface") or "")[:200],
                "code_write_outcome": messages_by_id.get(
                    int(node.get("attrs", {}).get("source_turn_id") or -1), {}
                ).get("code_write_outcome"),
                "code_contract_passed": messages_by_id.get(
                    int(node.get("attrs", {}).get("source_turn_id") or -1), {}
                ).get("code_write_independent_contract_passed"),
            } for node in bulk_routes[-10:]],
            "recent_teacher_requests": recent_teacher_requests,
            "recent_graph_conversation_experiments": [{
                "experiment_id": int(node.get("id") or -1),
                "status": node.get("attrs", {}).get("status"),
                "outcome": node.get("attrs", {}).get("outcome"),
                "hypothesis": str(node.get("attrs", {}).get(
                    "hypothesis") or "")[:260],
                "weighed_net": node.get("attrs", {}).get("weighed_net"),
                "improved_changes": node.get("attrs", {}).get(
                    "improved_changes"),
                "adopt_denied_reason": node.get("attrs", {}).get(
                    "adopt_denied_reason"),
            } for node in experiments
                if node.get("attrs", {}).get("game") == "conversation"][-20:],
            "recent_conversation_evaluation_gaps": [{
                "id": int(node.get("id") or -1),
                "dimension": node.get("attrs", {}).get("evaluation_dimension"),
                "status": node.get("attrs", {}).get("status"),
                "checkpoint_sha256": node.get("attrs", {}).get(
                    "evaluation_checkpoint_sha256"),
                "evaluation_batch_id": node.get("attrs", {}).get(
                    "latest_evaluation_batch_id"),
                "recurrence_count": node.get("attrs", {}).get(
                    "evaluation_recurrence_count"),
            } for node in self_concerns
                if node.get("attrs", {}).get("source") == "independent_evaluation"
                and node.get("attrs", {}).get("status") in {"noted", "promoted"}],
            "recent_conversation_curriculum_selections": [{
                "id": int(node.get("id") or -1),
                "status": node.get("attrs", {}).get("status"),
                "dimension": node.get("attrs", {}).get(
                    "selected_evaluation_dimension"),
                "checkpoint_sha256": node.get("attrs", {}).get(
                    "selected_evaluation_checkpoint_sha256"),
                "evaluation_batch_id": node.get("attrs", {}).get(
                    "selected_evaluation_batch_id"),
                "selected_count": node.get("attrs", {}).get("selected_count"),
            } for node in curriculum_selections[-20:]],
            "recent_teacher_lessons": recent_teacher_lessons,
            "recent_self_improvement": [{
                "concern_id": item.get("self_concern_id"),
                "kind": item.get("kind"),
                "concern": str(item.get("about") or "")[:220],
                "stage": item.get("stage"),
                "replay_verdict": item.get("replay_verdict"),
                "replay_note": str(item.get("replay_note") or "")[:180],
                "blocker": str(item.get("blocker") or "")[:180],
                "experiment_status": item.get("experiment_status"),
                "experiment_outcome": item.get("experiment_outcome"),
                "experiment_id": item.get("experiment_id"),
                "experiment_metrics": {
                    key: next((attrs.get(key)
                               for experiment_id, attrs in experiment_by_id.items()
                               if str(experiment_id) == str(
                                   item.get("experiment_id"))), None)
                    for key in ("flagged_changed", "improved_changes", "regressions",
                                "quality_delta", "weighed_net", "adopt_denied",
                                "adopt_denied_reason")
                },
            } for item in improvement_items[:5]],
            "retained_programming_constructions": retained_code_shapes[-10:],
            "bulk_conversation_panel": panel,
            "teacher_requests": {
                status: sum(node.get("attrs", {}).get("status") == status for node in requests)
                for status in ("requested", "running", "completed", "unavailable")
            },
        }
    except (OSError, ValueError, KeyError, TypeError):
        return {"status": "unavailable", "note": "Conversation-profile graph could not be read."}



def _ensure_retained_code_coverage(summary: str, snapshot: dict) -> str:
    """Keep every independently replayed retained code shape in the plain-text report."""
    learning = snapshot.get("learning", {}) if isinstance(snapshot, dict) else {}
    profile = learning.get("conversation_profile", {}) if isinstance(learning, dict) else {}
    shapes = profile.get("retained_programming_constructions", []) if isinstance(profile, dict) else []
    additions = []
    folded = summary.casefold()
    for row in shapes if isinstance(shapes, list) else []:
        if not isinstance(row, dict) or row.get("replay") != "passed":
            continue
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        score = f"{row.get('passed_cases')}/{row.get('total_cases')}"
        if name.casefold() in folded and score in summary:
            continue
        description = " ".join(str(row.get("description") or "").split())[:180]
        task = " ".join(str(row.get("originating_task") or "").split())[:180]
        sentence = f"Retained code {name}"
        if description:
            sentence += f" performs {description}"
        sentence += f" and passed independent replay at {score} cases"
        if task:
            sentence += f" for the task: {task}"
        additions.append(sentence + ".")
    return (summary.rstrip() + (" " if summary.strip() else "") + " ".join(additions)).strip()


def _ensure_adopted_conversation_coverage(summary: str, snapshot: dict) -> str:
    """Name the actual conversation operations retained by graph adoption."""
    profile = snapshot.get("learning", {}).get("conversation_profile", {})
    rows = profile.get("adopted_constructions", []) if isinstance(profile, dict) else []
    if not isinstance(rows, list) or not rows:
        return summary
    marker = "Graph-adopted conversation constructions:"
    constructions = []
    for row in rows[-8:]:
        if not isinstance(row, dict):
            continue
        name = " ".join(str(row.get("name") or "").split())[:100]
        operation = " ".join(str(row.get("operation") or "").split())[:140]
        if not name:
            continue
        constructions.append(f"{name} ({operation})" if operation else name)
    if not constructions:
        return summary
    sentence = (marker + " " + "; ".join(constructions[:8])
                + ". These retained operations are narrow skills; they do not "
                "establish broad conversational capability.")
    pattern = re.compile(
        r"Graph-adopted conversation constructions: .*?"
        r"These retained operations are narrow skills; they do not establish "
        r"broad conversational capability\.", re.IGNORECASE | re.DOTALL)
    if pattern.search(summary):
        return pattern.sub(sentence, summary, count=1)
    return (summary.rstrip() + (" " if summary.strip() else "") + sentence).strip()


def _ensure_unhandled_turn_coverage(summary: str, snapshot: dict) -> str:
    """Report the latest graph-recorded no-response as a failure, not learning."""
    profile = snapshot.get("learning", {}).get("conversation_profile", {})
    turns = profile.get("recent_unhandled_turns", []) if isinstance(profile, dict) else []
    if not turns or not isinstance(turns[-1], dict):
        return summary
    turn = turns[-1]
    request = " ".join(str(turn.get("request") or "").split())[:220]
    if not request or request.casefold() in summary.casefold():
        return summary
    outcome = str(turn.get("outcome") or "unhandled")
    reply = " ".join(str(turn.get("reply") or "").split())[:100]
    sentence = f'Latest unhandled request: "{request}" ended as {outcome}'
    if reply:
        sentence += f' ({reply})'
    tier = str(turn.get("teacher_tier") or "").strip()
    teacher_status = str(turn.get("teacher_status") or "").strip()
    if tier:
        sentence += f"; Jabberwock routed it to {tier}"
        if teacher_status:
            sentence += f" and the TeacherRequest ended {teacher_status}"
    sentence += "; it demonstrated no new learning."
    return (summary.rstrip() + (" " if summary.strip() else "") + sentence).strip()


def _ensure_teacher_lesson_coverage(summary: str, snapshot: dict) -> str:
    """Keep the newest Qwen proposal's actual graph state in the plain-text report."""
    profile = snapshot.get("learning", {}).get("conversation_profile", {})
    lessons = profile.get("recent_teacher_lessons", []) if isinstance(profile, dict) else []
    if not isinstance(lessons, list) or not lessons:
        return summary
    lesson = lessons[-1]
    if not isinstance(lesson, dict) or lesson.get("teacher_source") != "arcangel:qwen4-35b-a3b":
        return summary
    status = str(lesson.get("status") or "unknown")
    key = " ".join(str(lesson.get("lesson_key") or "").split())[:120]
    constructions = ", ".join(str(x) for x in lesson.get("candidate_constructions", []) if x)
    replay_outcomes = [str(x) for x in lesson.get("replays", []) if x]
    if replay_outcomes:
        replay_text = "independent replay " + ", ".join(replay_outcomes)
    else:
        replay_text = "no LessonReplay is linked yet"
    sentence = (f"Latest Qwen lesson candidate {key!r} is {status} with "
                f"alignment {lesson.get('alignment_status') or 'unknown'}; {replay_text}. ")
    transfer_passed = bool(lesson.get("qwen_free_transfer_passed"))
    if status not in {"adopted", "retained"} or "passed" not in replay_outcomes:
        sentence += "It is a proposal, not learned capability."
    elif not transfer_passed:
        sentence += ("It is adopted after independent replay, but no Qwen-free "
                     "post-reload transfer receipt is recorded; it is not "
                     "counted as demonstrated conversational capability.")
    if constructions:
        sentence += f" Proposed construction: {constructions}."
    if sentence.strip().casefold() in summary.strip().casefold():
        return summary
    return (summary.rstrip() + (" " if summary.strip() else "") + sentence).strip()


def _ensure_bulk_conversation_coverage(summary: str, snapshot: dict) -> str:
    """Ground the report in live routes and state the current breadth limit."""
    # This section is rebuilt from the current learner profile each refresh.
    # Remove the previous appended copy first so the fixed status file cannot
    # keep stale panel scores or teacher-request states indefinitely.
    prior_markers = (
        "Bulk conversational capability runtime checks after reload:",
        "Bulk conversation breadth status:",
        "Latest bulk-conversation Qwen negotiation:",
        "Latest conversation self-experiment result:",
        "Latest graph-recorded conversation self-experiment:",
        "Current conversation self-experiment:",
        "Current graph-owned conversation TeacherRequest:",
    )
    prior_positions = [summary.find(marker) for marker in prior_markers
                       if summary.find(marker) >= 0]
    if prior_positions:
        summary = summary[:min(prior_positions)].rstrip()
    profile = snapshot.get("learning", {}).get("conversation_profile", {})
    routes = (profile.get("recent_bulk_conversation_routes", [])
              if isinstance(profile, dict) else [])
    breadth_marker = "Bulk conversation breadth status:"
    latest = {}
    for route in routes:
        if isinstance(route, dict) and route.get("intent_family"):
            latest[str(route["intent_family"])] = route
    details = []
    for family in ("self_curriculum_directive", "temporal_relation_query", "source_evidence_question",
                   "declarative_assertion", "code_generation_request"):
        route = latest.get(family)
        if not route:
            continue
        if family == "self_curriculum_directive":
            count = route.get("selected_concern_count")
            outcome = (f"selected {count} concerns for one Qwen batch"
                       if count else "was routed to the profile selector")
        elif family == "code_generation_request":
            passed = route.get("code_contract_passed")
            if passed in (0, 0.0, False):
                outcome = "failed its independent code contract and was withheld"
            elif route.get("code_write_outcome") == "handled":
                outcome = "passed its available code checks"
            else:
                outcome = "was routed but remains unverified"
        else:
            outcome = ("replied after reload" if route.get("turn_outcome")
                       == "reply_released" else "did not produce a released reply")
        details.append(f"{family} {outcome}")
    sentences = []
    graph_experiments = (profile.get("recent_graph_conversation_experiments", [])
                         if isinstance(profile, dict) else [])
    active_graph_experiments = [
        item for item in graph_experiments if isinstance(item, dict)
        and item.get("status") == "running"]
    if active_graph_experiments:
        current = max(active_graph_experiments,
                      key=lambda item: int(item.get("experiment_id") or -1))
        hypothesis = " ".join(str(current.get("hypothesis") or "").split())[:180]
        sentence = ("Current conversation self-experiment: Experiment "
                    f"{current.get('experiment_id')} is running")
        if hypothesis:
            sentence += f" on {hypothesis}"
        sentence += "; it has no result or adoption yet."
        sentences.append(sentence)
    elif graph_experiments:
        completed_graph_experiments = [
            item for item in graph_experiments if isinstance(item, dict)
            and item.get("status") in {"done", "failed"}]
        if completed_graph_experiments:
            latest_graph_experiment = max(
                completed_graph_experiments,
                key=lambda item: int(item.get("experiment_id") or -1))
            experiment_id = latest_graph_experiment.get("experiment_id")
            outcome = str(latest_graph_experiment.get("outcome") or
                          latest_graph_experiment.get("status") or "unknown")
            sentences.append(
                f"Latest graph-recorded conversation self-experiment: "
                f"Experiment {experiment_id} ended {outcome}; it is not learned "
                "capability without successful replay and adoption."
                + (f" Weighed net {latest_graph_experiment['weighed_net']}."
                   if latest_graph_experiment.get("weighed_net") is not None
                   else "")
                + (f" Adoption was denied: "
                   f"{latest_graph_experiment['adopt_denied_reason']}."
                   if latest_graph_experiment.get("adopt_denied_reason")
                   else ""))

    graph_requests = (profile.get("recent_teacher_requests", [])
                      if isinstance(profile, dict) else [])
    open_graph_requests = [
        item for item in graph_requests if isinstance(item, dict)
        and item.get("status") in {"requested", "running", "dispatched",
                                   "io_pending"}
        and item.get("origin") in {
            "jabberwock_selected_conversation_curriculum", "standing_concern"}]
    if open_graph_requests:
        request = max(open_graph_requests,
                      key=lambda item: int(item.get("request_id") or -1))
        predicate = " ".join(str(request.get("predicate") or "").split())[:160]
        sentence = ("Current graph-owned conversation TeacherRequest: "
                    f"{request.get('request_id')} is {request.get('status')}")
        origin = str(request.get("origin") or "")
        if origin:
            sentence += f" ({origin})"
        if predicate:
            sentence += f" for {predicate}"
        sentence += "; Qwen's response remains provisional until independent replay."
        sentences.append(sentence)
    if details:
        sentences.append(
            "Bulk conversational capability runtime checks after reload: "
            + "; ".join(details) + ". These checks describe transfer; "
            "a routed intent alone is not counted as a learned ability.")
    evaluation_gaps = profile.get("recent_conversation_evaluation_gaps", [])
    if evaluation_gaps:
        dimensions = list(dict.fromkeys(
            str(item.get("dimension") or "unknown")
            for item in evaluation_gaps if isinstance(item, dict)))
        gap_sentence = (
            "Jabberwock has graph-filed independent-evaluation concerns for "
            + ", ".join(dimensions[:6])
            + "; these are eligible inputs to its own curriculum selector.")
        if gap_sentence not in summary:
            sentences.append(gap_sentence)
    marker = "Bulk conversational capability runtime checks after reload:"
    requests = profile.get("recent_teacher_requests", [])
    code_request = next((item for item in reversed(requests)
                         if isinstance(item, dict)
                         and item.get("question_kind")
                         == "generalize_code_write_capability"), None)
    if code_request and "ambiguous" in code_request.get("evidence_verdicts", []):
        ambiguity = ("The latest Qwen programming request ended with ambiguous "
                     "evidence and no construction proposal; no new programming "
                     "ability was learned.")
        if ambiguity not in summary:
            sentences.append(ambiguity)
    batch_request = next((item for item in reversed(requests)
                          if isinstance(item, dict)
                          and item.get("question_content")
                          and "[code_write concern #" in
                          item.get("question_content", "")), None)
    if batch_request:
        batch_state = str(batch_request.get("status") or "unknown")
        batch_sentence = (f"Jabberwock's latest curriculum batch contains new "
                          f"programming and conversation concerns; its local Qwen "
                          f"TeacherRequest is {batch_state}.")
        if "ambiguous" in batch_request.get("evidence_verdicts", []):
            batch_sentence += (" Qwen's evidence is ambiguous, so no capability "
                               "from that batch is counted as adopted learning.")
        if batch_sentence not in summary:
            sentences.append(batch_sentence)
    # Keep behavioral breadth separate from routing and construction witnesses.
    panel = profile.get("bulk_conversation_panel") if isinstance(profile, dict) else None
    if isinstance(panel, dict):
        score = panel.get("summary") or {}
        failures = [str(row.get("dimension")) for row in panel.get("cases", [])
                    if isinstance(row, dict) and not row.get("passed")]
        failed_text = ", ".join(failures) if failures else "none"
        portfolio_counts = ""
        portfolio_total = score.get("portfolio_tasks_total")
        if isinstance(portfolio_total, int) and portfolio_total:
            portfolio_counts = (
                f" New independent breadth tasks passed "
                f"{score.get('portfolio_tasks_passed', 0)}/{portfolio_total}. ")
        mixed_counts = ""
        mixed_total = score.get("mixed_conversations_total")
        if isinstance(mixed_total, int) and mixed_total:
            mixed_counts = (
                f" Complete mixed-family conversations passed "
                f"{score.get('mixed_conversations_passed', 0)}/{mixed_total}. ")
        breadth = ("Bulk conversation breadth status: still incomplete. The "
                   f"latest recorded independent Qwen-free production-HTTP panel "
                   f"passed {score.get('passed', 0)}/{score.get('total', 0)} cases; "
                   f"{portfolio_counts}"
                   f"{mixed_counts}"
                   f"complete dialogue turns passed "
                   f"{score.get('bulk_turns_passed', 'not separately scored')}/"
                   f"{score.get('bulk_turns_total', 'not separately scored')}, and "
                   f"independent sub-asks passed "
                   f"{score.get('bulk_subtasks_passed', 'not separately scored')}/"
                   f"{score.get('bulk_subtasks_total', 'not separately scored')}; "
                   f"{score.get('no_response_cases', 'not separately scored')} cases "
                   "ended with a generic no-response error; "
                   f"remaining failures: {failed_text}. Separately, retained "
                   "construction replay and successful post-reload transfer count "
                   "as narrow learning; they do not establish broad conversational "
                   "capability. The panel is a small diagnostic, not the learning "
                   "objective.")
    else:
        breadth = ("Bulk conversation breadth status: unmeasured. The adopted "
                   "routing contract covers task selection, but no independent "
                   "mixed-turn and multi-turn semantic answer panel is available.")
    if breadth_marker not in summary:
        sentences.append(breadth)
    bulk_requests = [item for item in requests
                     if isinstance(item, dict)
                     and item.get("predicate") == "bulk conversational capability"]
    if bulk_requests:
        latest = max(bulk_requests,
                     key=lambda item: int(item.get("request_id") or -1))
        verdicts = latest.get("evidence_verdicts") or []
        candidates = latest.get("candidate_constructions") or []
        candidate_names = ", ".join(str(value) for value in candidates[:2])
        candidate_names = candidate_names or "no construction proposal"
        if "ambiguous" in verdicts:
            outcome = (f"request {latest.get('request_id')} (clarification round "
                       f"{latest.get('clarification_round') or 0}) remains ambiguous; "
                       f"{candidate_names} has no LessonReplay or adoption and is not "
                       "counted as learning.")
        elif verdicts:
            outcome = (f"request {latest.get('request_id')} returned "
                       f"{', '.join(str(value) for value in verdicts)} evidence and "
                       f"proposed {candidate_names}; it is not counted as learning "
                       "without independent replay and adoption.")
        else:
            outcome = (f"request {latest.get('request_id')} is "
                       f"{latest.get('status')}; no lesson is counted as learned.")
        latest_marker = "Latest bulk-conversation Qwen negotiation:"
        if latest_marker not in summary:
            sentences.append(latest_marker + " " + outcome)

    selected_requests = [item for item in requests
                         if isinstance(item, dict)
                         and item.get("origin")
                         == "jabberwock_selected_conversation_curriculum"]
    if selected_requests:
        latest = max(selected_requests,
                     key=lambda item: int(item.get("request_id") or -1))
        request_id = int(latest.get("request_id") or -1)
        if f"selected conversation TeacherRequest {request_id}" not in summary:
            verdicts = latest.get("evidence_verdicts") or []
            proposals = latest.get("candidate_constructions") or []
            evidence_ids = set(latest.get("evidence_ids") or [])
            lessons = [lesson for lesson in
                       (profile.get("recent_teacher_lessons") or [])
                       if isinstance(lesson, dict)
                       and lesson.get("evidence_id") in evidence_ids]
            replay_outcomes = [outcome for lesson in lessons
                               for outcome in lesson.get("replays", []) if outcome]
            if replay_outcomes and "passed" in replay_outcomes:
                # Discard a stale generated claim when the graph now links
                # this selected request to a passed replay and adoption.
                summary = re.sub(
                    r"Latest Qwen lesson candidate\b.*?"
                    r"It is a proposal, not learned capability\.",
                    "", summary, count=1, flags=re.IGNORECASE | re.DOTALL)
            description = (
                f"Jabberwock's selected conversation TeacherRequest {request_id} "
                f"for {latest.get('predicate')!r} is {latest.get('status')}; "
                f"Qwen verdicts: {', '.join(str(value) for value in verdicts) or 'none'}. "
                f"Proposed constructions: {', '.join(str(value) for value in proposals) or 'none'}. ")
            if replay_outcomes:
                description += (f"Linked lesson replay outcome(s): "
                                f"{', '.join(map(str, replay_outcomes))}. ")
            elif lessons:
                description += ("A LessonCandidate is linked, but no LessonReplay "
                                "is linked yet. ")
            else:
                description += ("No LessonCandidate or LessonReplay is linked to "
                                "this request. ")
            adopted = [lesson for lesson in lessons
                       if lesson.get("status") == "adopted"]
            if adopted and "passed" in replay_outcomes:
                if any(lesson.get("qwen_free_transfer_passed") for lesson in adopted):
                    description += (
                        "Jabberwock adopted "
                        f"{', '.join(str(value) for value in proposals) or 'the proposed construction'} "
                        "after its independent replay passed and a Qwen-free post-reload "
                        "transfer receipt was recorded. ")
                else:
                    description += (
                        "Jabberwock adopted the proposal after independent replay, "
                        "but no Qwen-free post-reload transfer receipt is recorded; "
                        "it is not counted as demonstrated conversational capability. ")
            else:
                description += "This is a proposal, not learned capability."
            sentences.append(description)
    return (summary.rstrip() + (" " if summary.strip() else "")
            + " ".join(sentences)).strip()


def _compact_summary_input(snapshot: dict) -> dict:
    """Keep Qwen's periodic status request below Arcangel's byte limit."""
    learning = snapshot.get("learning")
    profile = (learning.get("conversation_profile")
               if isinstance(learning, dict) else None)
    if not isinstance(profile, dict):
        return snapshot

    def short_rows(key: str, limit: int, fields: dict[str, int] | None = None):
        rows = profile.get(key)
        if not isinstance(rows, list):
            profile[key] = []
            return
        compact = []
        for row in rows[-limit:]:
            if not isinstance(row, dict):
                continue
            item = dict(row)
            for field, size in (fields or {}).items():
                if field in item:
                    item[field] = str(item[field] or "")[:size]
            compact.append(item)
        profile[key] = compact

    short_rows("adopted_constructions", 5,
               {"name": 100, "connective": 100, "operation": 180,
                "source": 80})
    short_rows("lesson_replays", 5, {"evaluator_id": 100})
    short_rows("recent_temporal_transfers", 3,
               {"question": 180, "reply": 180})
    short_rows("recent_unhandled_turns", 3,
               {"request": 180, "reply": 140})
    short_rows("recent_code_write_attempts", 4,
               {"request": 180, "reply": 160})
    short_rows("recent_bulk_conversation_routes", 4, {"reply": 160})
    short_rows("recent_teacher_requests", 5, {"question_content": 220})
    short_rows("recent_conversation_evaluation_gaps", 12)
    short_rows("recent_conversation_curriculum_selections", 5)
    short_rows("recent_teacher_lessons", 5, {"lesson_key": 120})
    short_rows("recent_self_improvement", 5,
               {"replay_note": 160, "blocker": 160, "concern": 220})
    short_rows("retained_programming_constructions", 5,
               {"description": 220, "originating_task": 180})

    panel = profile.get("bulk_conversation_panel")
    if isinstance(panel, dict):
        cases = panel.get("cases", [])
        profile["bulk_conversation_panel"] = {
            "summary": panel.get("summary", {}),
            "cases": [{"dimension": str(row.get("dimension") or "")[:120],
                       "passed": bool(row.get("passed"))}
                      for row in cases if isinstance(row, dict)],
        }
    # Requests and evidence are already individually bounded; this final cap
    # prevents a future graph field from silently reintroducing the oversized
    # status payload.
    encoded = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 30000:
        profile["recent_teacher_requests"] = profile.get(
            "recent_teacher_requests", [])[-2:]
        profile["recent_teacher_lessons"] = profile.get(
            "recent_teacher_lessons", [])[-2:]
    return snapshot


def _maybe_open_conversation_curriculum(state: Path) -> dict:
    """Ask Jabberwock to choose a high-leverage Qwen lesson from fresh evidence."""
    panel_directory = (Path.home() / ".local" / "state"
                       / "jabberwock-local-qwen")
    reports = [panel_directory / name for name in (
        "bulk-conversation-current.json", "bulk-conversation-baseline.json")]
    report = None
    for path in sorted((item for item in reports if item.is_file()),
                       key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            candidate = json.loads(path.read_text(encoding="utf-8"))
            if candidate.get("schema") in {
                    "jabberwock_bulk_conversation_panel.v1",
                    "jabberwock_bulk_conversation_panel.v2",
                    "jabberwock_bulk_conversation_panel.v3",
                    "jabberwock_bulk_conversation_panel.v4",
                    "jabberwock_bulk_conversation_panel.v5"}:
                report = candidate
                break
        except (OSError, ValueError, TypeError):
            continue
    checkpoint_hash = (report or {}).get("checkpoint_sha256")
    if (not isinstance(checkpoint_hash, str) or len(checkpoint_hash) != 64):
        return {"state": "conversation_curriculum_waiting_for_panel"}

    ingestion = (report or {}).get("graph_ingestion")
    batch_id = (ingestion.get("batch_id") if isinstance(ingestion, dict)
                and ingestion.get("ok") else None)
    if not isinstance(batch_id, int):
        return {"state": "conversation_curriculum_waiting_for_ingestion"}

    marker = state / "conversation-curriculum-evaluation-batch.txt"
    pending_path = state / "conversation-curriculum-pending.json"
    # One coherent locked read. Do not infer readiness from truncated history,
    # an accepted HTTP request, or the current age of the broad audit panel.
    context = {'evaluation_batch_id': batch_id, 'checkpoint_sha256': checkpoint_hash}
    try:
        with urlopen(f'{JABBERWOCK_API}/api/learning/curriculum-progress?batch={batch_id}',
                     timeout=10) as response:
            progress = json.load(response)
        if progress['batch'] != batch_id or not isinstance(progress['active'], int):
            raise ValueError('invalid curriculum readback')
        if progress['active']:
            return {**context, 'state': 'conversation_curriculum_waiting_for_teacher',
                    'active_requests': progress['active']}
        selections = progress['selections']
        terminal = {req['id'] for req in progress['requests']
                    if req['status'] in {'completed', 'unavailable', 'cancelled', 'failed'}}
        if ((progress['requests'] and not selections) or any(
                not sel['requests'] or not set(sel['requests']).issubset(terminal)
                for sel in selections)):
            return {**context, 'state': 'conversation_curriculum_waiting_for_teacher'}
        seen = {cid for sel in selections for cid in sel['concerns']}
        gaps = [g for g in progress['gaps'] if g['checkpoint'] == checkpoint_hash
                and g['id'] not in seen]
        frontier = sorted(seen)
    except (KeyError, OSError, TypeError, ValueError, URLError):
        return {**context, 'state': 'conversation_curriculum_teacher_state_unavailable'}
    if selections:
        if not marker.exists() or marker.read_text().strip() != str(batch_id):
            _publish(marker, str(batch_id))
    if not gaps:
        return {**context, 'state': 'conversation_curriculum_no_open_gap'}
    try:
        pending = json.loads(pending_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        pending = None
    attempts = 0
    if (isinstance(pending, dict) and pending.get("evaluation_batch_id") == batch_id
            and pending.get('frontier', []) == frontier):
        attempts = int(pending.get('attempts', 1))
        sent_at = float(pending.get("sent_at") or 0)
        age = max(0.0, time.time() - sent_at)
        if attempts >= 2 and age >= CONVERSATION_SELECTION_RETRY_SECONDS:
            return {**context, 'state': 'conversation_curriculum_no_progress',
                    'turn_id': pending.get('turn_id')}
        if age < CONVERSATION_SELECTION_RETRY_SECONDS:
            return {"state": "conversation_curriculum_waiting_for_graph_selection",
                    "turn_id": pending.get("turn_id"), "age_seconds": int(age),
                    "checkpoint_sha256": checkpoint_hash,
                    "evaluation_batch_id": batch_id}

    # The worker supplies only a wake-up imperative. Jabberwock's own graph
    # selector ranks the open dimensions, chooses one, and creates the
    # TeacherRequest through its ordinary seeded path.
    payload = {"text": (
        "Choose your next conversation capability from your open dialogue gaps. "
        "Your primary goal is broad conversational ability, including complete "
        "multi-part turns and follow-ups. From your own graph, prefer a reusable "
        "capability or composition that could improve several distinct failed "
        "families; state the expected transfer and what would disconfirm it. "
        "Choose a narrow gap only when you judge it to be the best building "
        "block toward that broader goal."
    )}
    request = Request(
        f"{JABBERWOCK_API}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    # Journal before dispatch: a lost POST response must not cause a storm.
    attempt = {**context, 'frontier': frontier, 'attempts': attempts + 1,
               'sent_at': time.time()}
    _publish(pending_path, json.dumps(attempt))
    try:
        with urlopen(request, timeout=10) as response:
            accepted = json.load(response)
    except (OSError, ValueError, URLError):
        return {"state": "conversation_curriculum_trigger_failed"}
    turn_id = accepted.get("turn_id")
    if not accepted.get("ok") or not isinstance(turn_id, int):
        return {"state": "conversation_curriculum_trigger_rejected"}
    _publish(pending_path, json.dumps({**attempt, 'turn_id': turn_id}))
    return {"state": "conversation_curriculum_selection_requested",
            "turn_id": turn_id, "checkpoint_sha256": checkpoint_hash,
            "evaluation_batch_id": batch_id,
            "open_dimension_count": len(gaps)}


def _refresh_qwen_summary(state: Path, checkpoint: Path | None) -> bool:
    environment = dict(os.environ)
    environment.pop(CALL_JOURNAL_ENV, None)
    # A status request can wait behind an active lesson on the single local
    # Arcangel model. Give Qwen time to finish it so the fixed summary file
    # advances during unattended runs instead of silently staying stale.
    environment["OCELOT_QWEN_READ_TIMEOUT"] = "180"
    try:
        snapshot = _compact_summary_input(_summary_input(checkpoint))
        result = subprocess.run(
            [sys.executable, "-m", "scripts.qwen_batch_status", "--summarize"],
            input=json.dumps(snapshot, ensure_ascii=False),
            env=environment, capture_output=True, text=True, check=True, timeout=190,
        )
        value = json.loads(result.stdout)
        summary = (value if isinstance(value, str) else
                   value.get("summary") if isinstance(value, dict) else None)
        if not isinstance(summary, str) or not summary.strip():
            return False
        summary = _ensure_retained_code_coverage(summary, snapshot)
        summary = _ensure_adopted_conversation_coverage(summary, snapshot)
        summary = _ensure_unhandled_turn_coverage(summary, snapshot)
        summary = _ensure_teacher_lesson_coverage(summary, snapshot)
        summary = _ensure_bulk_conversation_coverage(summary, snapshot)
        _publish(state / "qwen-status.txt", summary)
        return True
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        try:
            with (state / "status.log").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                    "state": "qwen_summary_failed",
                    "failure_kind": type(exc).__name__,
                    "failure": str(exc)[:240],
                }) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            pass
        return False


def wait_for_offer(state: Path, *, interval: float = 30.0, once: bool = False) -> bool:
    """Return when a supported graph-authored task exists or STOP is present."""
    status_path = state / "curriculum-idle.txt"
    log_path = state / "status.log"
    try:
        from scripts.qwen_artifact_retention import prune
        retention = prune(state, keep_batches=1)
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "state": "artifact_retention_complete",
                "bytes_reclaimed": retention.get("bytes_reclaimed", 0),
                "stale_uncommitted_admission_graphs": retention.get(
                    "stale_uncommitted_admission_graphs", 0),
            }) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    except Exception as exc:  # retention failure must not become a lesson failure
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "state": "artifact_retention_failed",
                "failure_kind": type(exc).__name__,
            }) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    next_summary = 0.0
    idle_checkpoint = None
    next_panel_attempt = 0.0
    next_experiment_retention = 0.0
    while True:
        if (state / "STOP").exists():
            return False
        if time.monotonic() >= next_experiment_retention:
            try:
                from scripts.qwen_artifact_retention import (
                    prune_experiment_parent_snapshots,
                )
                runs_dir = (Path.home() / ".local" / "state"
                            / "jabberwock-local-qwen" / "runs")
                retention = prune_experiment_parent_snapshots(
                    runs_dir, keep_snapshots=8)
                if retention.get("pruned_snapshots"):
                    with log_path.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps({
                            "updated_at": datetime.now(timezone.utc).isoformat(),
                            "state": "jabberwock_experiment_snapshots_pruned",
                            "pruned_snapshots": retention["pruned_snapshots"],
                            "bytes_reclaimed": retention["bytes_reclaimed"],
                            "full_snapshots_retained": retention[
                                "retained_full_snapshots"],
                        }) + "\n")
                        stream.flush()
                        os.fsync(stream.fileno())
            except Exception as exc:  # retention cannot interrupt curriculum work
                with log_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps({
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                        "state": "jabberwock_experiment_retention_unavailable",
                        "failure_kind": type(exc).__name__,
                    }) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
            next_experiment_retention = (
                time.monotonic() + EXPERIMENT_RETENTION_INTERVAL_SECONDS)
        if time.monotonic() >= next_panel_attempt:
            panel_result = _maybe_refresh_conversation_panel(log_path)
            _record_panel_status(log_path, panel_result)
            next_panel_attempt = (time.monotonic()
                                  + CONVERSATION_PANEL_RETRY_SECONDS)
        checkpoint = state / "learner.graph"
        # The fixed pilot checkpoint is atomically promoted. Avoid parsing
        # the same 66 MB graph on every conversation readiness check.
        try:
            st = checkpoint.stat()
            identity = (st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
        except FileNotFoundError:
            identity = None
        if identity != idle_checkpoint:
            offer = learner_offer(checkpoint if identity else None)
            if offer.get("needs"):
                _publish(status_path, "Jabberwock has an open graph-authored curriculum request; preparing Qwen negotiation.")
                return True
            idle_checkpoint = identity
        conversation_offer = _maybe_open_conversation_curriculum(state)
        _record_panel_status(log_path, conversation_offer)
        now = datetime.now(timezone.utc).isoformat()
        if conversation_offer.get("state") == \
                "conversation_curriculum_selection_requested":
            message = ("Jabberwock was prompted to choose a high-leverage reusable "
                       "conversation capability from fresh independent evaluation evidence; its "
                       "graph-owned TeacherRequest path will negotiate with Qwen.")
        elif conversation_offer.get("state") == \
                "conversation_curriculum_waiting_for_teacher":
            message = ("Jabberwock has an open conversation TeacherRequest; the "
                       "graph-selected Qwen negotiation is still in progress.")
        elif conversation_offer.get("state") == \
                "conversation_curriculum_waiting_for_graph_selection":
            message = ("Jabberwock is considering the conversation curriculum "
                       "prompt; the worker is waiting for its graph-owned "
                       "selection before recording the batch as handled.")
        elif conversation_offer.get("state") == \
                "conversation_curriculum_teacher_state_unavailable":
            message = ("Jabberwock has selected this conversation checkpoint, but "
                       "the worker cannot currently verify whether its TeacherRequest "
                       "has completed. It will check again before selecting more work.")
        elif conversation_offer.get("state") == \
                "conversation_curriculum_no_progress":
            message = ("No new graph selection after two prompts. Waiting for a "
                       "changed selection or fresh evaluation rather than repeating it.")
        elif conversation_offer.get("state") == \
                "conversation_curriculum_no_open_gap":
            message = ("The current independent conversation panel has no open "
                       "failed dimension for Jabberwock to select.")
        else:
            message = (
                "Jabberwock is idle: its saved learner graph has no open graph-authored "
                "curriculum offer with a registered independent evaluator. The historical "
                "comparison practice is retained; no lesson is being scheduled. The "
                "conversation-profile Jabberwock service remains available for live tasks."
            )
        _publish(status_path, message)
        if log_path.exists() and log_path.stat().st_size >= STATUS_LOG_MAX_BYTES:
            backup = log_path.with_name("status.log.1")
            if backup.exists():
                backup.unlink()
            log_path.replace(backup)
        with log_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({
                "updated_at": now,
                "state": conversation_offer.get("state", "idle_no_graph_offer"),
            }) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        if time.monotonic() >= next_summary:
            summary_ok = _refresh_qwen_summary(
                state, checkpoint if checkpoint.is_file() else None)
            with log_path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"updated_at": now,
                                         "state": "qwen_summary_updated" if summary_ok
                                         else "qwen_summary_unavailable"}) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
            next_summary = time.monotonic() + SUMMARY_INTERVAL_SECONDS
        if once:
            return False
        waiting = conversation_offer.get('state') in {
            'conversation_curriculum_waiting_for_teacher',
            'conversation_curriculum_waiting_for_graph_selection',
            'conversation_curriculum_selection_requested'}
        time.sleep(max(1.0, min(interval, 5.0) if waiting else interval))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--interval", type=float, default=30.0)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    raise SystemExit(0 if wait_for_offer(args.state, interval=args.interval,
                                         once=args.once) else 1)


if __name__ == "__main__":
    main()
