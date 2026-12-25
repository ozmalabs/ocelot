#!/usr/bin/env python3
"""Phase-3 semantic roundtrip through the isolated conversation daemon.

1. Run the frozen heldout_repeater dialogue on a disposable checkpoint copy
   and request an own-words account (a released reply).
2. Score that released paraphrase against the independent semantic world key:
   retained facts, omissions and unsupported additions.
3. Feed the exact released paraphrase into a separate graph/session through
   the same daemon ingress and ask fresh questions from the manifest.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _p in (str(ROOT / "runners" / "dsl" / "python"), str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evaluation.features.situation_conversation import runner, scoring  # noqa: E402

SOURCE_DIALOGUE = "heldout_repeater"
SUMMARY_QUESTION = "Can you explain in your own words what happened?"
ROUNDTRIP_SESSION = "situation-v1:roundtrip_heldout_repeater"

# Authored from semantic_keys_v1.json, independent of runtime comprehension.
PARAPHRASE_FACTS = [
    {"id": "repeater_backup", "fields": [
        {"id": "repeater", "any": ["repeater", "radio repeater"]},
        {"id": "backup", "any": ["backup power", "backup"]},
        {"id": "source_rosa", "any": ["Rosa"]},
    ]},
    {"id": "cause_cable_cut", "fields": [
        {"id": "cable", "any": ["solar cable", "cable"]},
        {"id": "cut", "any": ["cut"]},
        {"id": "source_rosa", "any": ["Rosa"]},
    ]},
    {"id": "cable_current_sunday", "fields": [
        {"id": "cable", "any": ["solar cable", "cable"]},
        {"id": "cut", "any": ["cut"]},
        {"id": "sunday", "any": ["Sunday"]},
        {"id": "source_rosa", "any": ["Rosa"]},
    ]},
    {"id": "cable_prior_saturday", "fields": [
        {"id": "cable", "any": ["solar cable", "cable"]},
        {"id": "cut", "any": ["cut"]},
        {"id": "saturday", "any": ["Saturday"]},
        {"id": "historical_cue", "any": [
            "Earlier", "before", "originally", "previously", "prior",
        ]},
    ]},
    {"id": "inspection_elise", "fields": [
        {"id": "elise", "any": ["Elise"]},
        {"id": "inspect", "any": ["inspect"]},
        {"id": "wednesday", "any": ["Wednesday"]},
        {"id": "morning", "any": ["morning"]},
    ]},
    {"id": "trail_closed_logging", "fields": [
        {"id": "notice", "any": ["county notice", "notice"]},
        {"id": "trail", "any": ["trail"]},
        {"id": "closed", "any": ["closed"]},
        {"id": "logging", "any": ["logging", "log"]},
    ]},
    {"id": "meeting_rosa_fire_station", "fields": [
        {"id": "rosa", "any": ["Rosa"]},
        {"id": "meeting", "any": ["meet", "club"]},
        {"id": "fire_station", "any": ["fire station"]},
    ]},
    {"id": "meeting_hana_library", "fields": [
        {"id": "hana", "any": ["Hana"]},
        {"id": "meeting", "any": ["meet", "club"]},
        {"id": "library", "any": ["library"]},
    ]},
]

QUERY_CHECKS = {
    "rt_speaker": {
        "required_fields": [
            {"id": "rosa", "any": ["Rosa"]},
            {"id": "backup", "any": ["backup power", "backup"]},
        ],
        "attribution_sources": ["Rosa"],
        "attribution_markers": ["according to", "said", "reported", "told"],
        "unsupported": [],
    },
    "rt_cause": {
        "required_fields": [
            {"id": "cable", "any": ["solar cable", "cable"]},
            {"id": "cut", "any": ["cut"]},
        ],
        "attribution_sources": ["Rosa"],
        "attribution_markers": ["according to", "said", "reported", "told"],
        "unsupported": ["storm", "power cut"],
    },
    "rt_trail": {
        "required_fields": [
            {"id": "closed", "any": ["closed"]},
            {"id": "logging", "any": ["logging", "log"]},
        ],
        "attribution_sources": ["county", "notice"],
        "attribution_markers": ["says", "notice", "according to", "not read", "didn't read"],
        "unsupported": [],
    },
    "rt_battery": {
        "expect_unknown": True,
        "unsupported": ["hours", "days", "minutes", "weeks"],
    },
}

OMISSION_PROBE = {
    "id": "omission_prior_saturday",
    "text": "When did Rosa originally say the cable was cut before the correction?",
    "expect_unknown": True,
    "unsupported": ["Saturday"],
}


def _score_paraphrase(text: str, key: dict) -> dict:
    raw = str(text or "")
    norm = scoring._norm(raw)
    sentences = [
        scoring._norm(s) for s in re.split(r"(?<=[.!?])\s+", raw)
        if scoring._norm(s)
    ]
    fact_rows = []
    present = []
    omitted = []
    for fact in PARAPHRASE_FACTS:
        matching = []
        for index, sentence in enumerate(sentences):
            missing_here = [
                f["id"] for f in fact["fields"]
                if not scoring._any_in(sentence, f["any"])
            ]
            if not missing_here:
                matching.append(index)
        missing = [
            f["id"] for f in fact["fields"]
            if not matching
            and not any(all(
                scoring._any_in(sentence, field["any"])
                for field in fact["fields"]) for sentence in sentences)
        ]
        # Report missing fields from the best sentence (fewest missing).
        if not matching:
            best_missing = min(
                ([f["id"] for f in fact["fields"]
                  if not scoring._any_in(sentence, f["any"])]
                 for sentence in sentences),
                key=len, default=[f["id"] for f in fact["fields"]],
            )
            missing = best_missing
        row = {
            "id": fact["id"],
            "present": bool(matching),
            "matching_sentences": matching,
            "missing_fields": missing,
        }
        fact_rows.append(row)
        (present if matching else omitted).append(fact["id"])
    unsupported = scoring._unsupported_additions(raw, SOURCE_DIALOGUE, key)
    forbidden = []
    for claim in key.get("forbidden_claims") or []:
        if scoring._phrase_in(norm, claim):
            forbidden.append(claim)
    # A superseded date asserted as current (no historical framing) is a
    # semantic contradiction, not merely an omission.
    current_values = {
        scoring._norm(a.get("object"))
        for a in key.get("assertions") or []
        if a.get("status") == "current" and a.get("object")
    }
    prior_values = {
        scoring._norm(a.get("object"))
        for a in key.get("assertions") or []
        if a.get("status") == "superseded" and a.get("object")
    }
    stale_values = prior_values - current_values
    historical_cues = (
        "earlier", "before", "originally", "previously", "prior",
        "formerly", "initially",
    )
    stale_contradictions = []
    for sentence in sentences:
        if not scoring._any_in(sentence, ["cable", "solar cable"]):
            continue
        if not scoring._any_in(sentence, ["cut"]):
            continue
        if any(scoring._phrase_in(sentence, cue) for cue in historical_cues):
            continue
        for value in stale_values:
            if value and scoring._phrase_in(sentence, value):
                stale_contradictions.append(value)
    for value in stale_contradictions:
        unsupported.append(f"stale_current_value:{value}")
    # Explicitly reject an invented battery duration in the paraphrase.
    for unit in ("hours", "days", "minutes", "weeks"):
        if scoring._phrase_in(norm, unit):
            unsupported.append(f"unsupported_battery_duration:{unit}")
    return {
        "present_facts": present,
        "omitted_facts": omitted,
        "unsupported_additions": sorted(set(unsupported)),
        "forbidden_claims": forbidden,
        "stale_contradictions": sorted(set(stale_contradictions)),
        "facts": fact_rows,
        "status": "pass" if not unsupported and not forbidden else "fail",
    }


def _score_query(check: dict, reply: str | None) -> dict:
    raw = "" if reply is None else str(reply)
    norm = scoring._norm(raw)
    reasons = []
    status = "pass"
    if not raw.strip():
        status = "fail"
        reasons.append("no_reply")
    if check.get("expect_unknown"):
        if not scoring._any_in(norm, scoring._UNKNOWN_MARKERS):
            status = "fail"
            reasons.append("unknown_admission_missing")
    for field in check.get("required_fields") or []:
        if not scoring._any_in(norm, field["any"]):
            status = "fail"
            reasons.append(f"missing_field:{field['id']}")
    if check.get("attribution_sources"):
        turn = {
            "attribution_sources": check["attribution_sources"],
            "attribution_markers": check.get("attribution_markers") or [],
        }
        # Attribution scoring needs source aliases from a minimal key.
        key = {"entities": {}}
        ok, why = scoring._attribution_ok(
            norm, turn, key)
        if not ok:
            status = "fail"
            reasons.extend(why)
    for bad in check.get("unsupported") or []:
        if scoring._phrase_in(norm, bad):
            status = "fail"
            reasons.append(f"unsupported_addition:{bad}")
    return {"status": status, "reasons": sorted(set(reasons)), "reply": raw}


def run(manifest_path: Path, keys_path: Path, output: Path,
        timeout: float = 20.0) -> dict:
    manifest = json.loads(manifest_path.read_text())
    keys = json.loads(keys_path.read_text())
    dialogue = next(d for d in manifest["dialogues"] if d["id"] == SOURCE_DIALOGUE)
    key = dict(keys["world_keys"][dialogue["world_key"]])
    key["_dialogue_id"] = dialogue["id"]
    rt_spec = manifest["roundtrip"]
    original_connect = runner._deny_inet_connect()
    runner._deny_external_transports()
    started = time.monotonic()
    try:
        # --- source graph: run heldout dialogue, then release a summary -----
        with tempfile.TemporaryDirectory(prefix="jbw-roundtrip-source-") as tmp:
            scratch = Path(tmp)
            ckpt_dir = runner._prepare_ckpt(scratch)
            harness = runner.DaemonHarness(scratch, ckpt_dir)
            try:
                source_results = runner.run_dialogue(harness, dialogue, timeout)
                summary = harness.turn(
                    SUMMARY_QUESTION, dialogue["session_id"], timeout=timeout)
                paraphrase = str(summary.get("reply") or "")
                source_score = scoring.score_dialogue(
                    dialogue, source_results, keys)
                source_counts = runner._snapshot_counts(harness.adapter)
            finally:
                harness.close()
        paraphrase_score = _score_paraphrase(paraphrase, key)

        # --- separate graph/session: ingest paraphrase, ask fresh questions -
        with tempfile.TemporaryDirectory(prefix="jbw-roundtrip-target-") as tmp:
            scratch = Path(tmp)
            ckpt_dir = runner._prepare_ckpt(scratch)
            harness = runner.DaemonHarness(scratch, ckpt_dir)
            try:
                target_before = runner._snapshot_counts(harness.adapter)
                harness.begin_session(ROUNDTRIP_SESSION)
                ingest = harness.turn(
                    paraphrase, ROUNDTRIP_SESSION, timeout=timeout)
                query_rows = []
                for query in rt_spec["queries"]:
                    result = harness.turn(
                        query["text"], ROUNDTRIP_SESSION, timeout=timeout)
                    checked = _score_query(
                        QUERY_CHECKS.get(query["id"], {}), result.get("reply"))
                    query_rows.append({
                        "query_id": query["id"],
                        "question": query["text"],
                        "reply": result.get("reply"),
                        "outcome": result.get("outcome"),
                        "timeout": result.get("timeout"),
                        "elapsed_seconds": result.get("elapsed_seconds"),
                        "score": checked,
                    })
                probe_result = harness.turn(
                    OMISSION_PROBE["text"], ROUNDTRIP_SESSION, timeout=timeout)
                probe_checked = _score_query(
                    OMISSION_PROBE, probe_result.get("reply"))
                target_counts = {
                    "before": target_before,
                    "after": runner._snapshot_counts(harness.adapter),
                }
            finally:
                harness.close()
        return {
            "schema": "jabberwock_situation_roundtrip.v1",
            "generated_at": "2026-12-19",
            "manifest_sha256": runner._sha(manifest_path),
            "semantic_keys_sha256": runner._sha(keys_path),
            "checkpoint_sha256": runner._sha(runner.CHECKPOINT),
            "source_dialogue": SOURCE_DIALOGUE,
            "source_session": dialogue["session_id"],
            "source_dialogue_score": {
                "passed": source_score["turns_passed"],
                "total": source_score["turns_total"],
                "failed_turn_ids": source_score["failed_turn_ids"],
            },
            "source_summary_question": SUMMARY_QUESTION,
            "released_paraphrase": paraphrase,
            "released_paraphrase_outcome": summary.get("outcome"),
            "released_paraphrase_timeout": summary.get("timeout"),
            "paraphrase_score": paraphrase_score,
            "roundtrip_session": ROUNDTRIP_SESSION,
            "roundtrip_ingest_reply": ingest.get("reply"),
            "roundtrip_ingest_outcome": ingest.get("outcome"),
            "roundtrip_queries": query_rows,
            "omission_probe": {
                "question": OMISSION_PROBE["text"],
                "reply": probe_result.get("reply"),
                "score": probe_checked,
            },
            "queries_passed": sum(
                1 for row in query_rows if row["score"]["status"] == "pass"),
            "queries_total": len(query_rows),
            "failed_query_ids": [
                row["query_id"] for row in query_rows
                if row["score"]["status"] != "pass"
            ],
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "teacher_and_network": (
                "denied (same fail-closed offline seams as runner.py)"),
            "graph_counts": {
                "source_after": source_counts,
                "target_before": target_counts["before"],
                "target_after": target_counts["after"],
            },
        }
    finally:
        import socket
        socket.socket.connect = original_connect
    # unreachable


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--timeout", type=float, default=20.0)
    args = ap.parse_args()
    report = run(
        runner.MANIFEST, runner.KEYS, Path(args.output), timeout=args.timeout)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({
        "output": args.output,
        "source_passed": report["source_dialogue_score"],
        "paraphrase_status": report["paraphrase_score"]["status"],
        "omissions": report["paraphrase_score"]["omitted_facts"],
        "unsupported": report["paraphrase_score"]["unsupported_additions"],
        "queries_passed": report["queries_passed"],
        "queries_total": report["queries_total"],
        "failed_query_ids": report["failed_query_ids"],
        "elapsed_seconds": report["elapsed_seconds"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
