#!/usr/bin/env python3
"""Targeted withdrawal / restoration control on a disposable daemon copy.

Removes the situation_conversation seed rules from the resumed graph, asks a
fact question that requires the shared situation model, then restores the seed
and asks again in the same session. The frozen checkpoint, live daemon and
project seeds are never modified.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _p in (str(ROOT / "runners" / "dsl" / "python"), str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evaluation.features.situation_conversation import runner  # noqa: E402

SESSION = "situation-v1:withdrawal_control"
ACCOUNT = (
    "The volunteer at Elm Street tool shed, Priya, told me the ladder loan is "
    "suspended because two rungs are cracked. She said the repair estimate is "
    "forty pounds. I haven't seen the ladder."
)
QUESTION = "What did Priya say the repair estimate is?"


def _remove_situation_rules(adapter) -> dict:
    live = list(adapter.inner.export_rules())
    removed = []
    for index, rule in enumerate(live):
        if (rule.get("active") and str(rule.get("name") or "").startswith("sc_")):
            if adapter.inner.remove_rule(index):
                removed.append(rule.get("name"))
    return {"removed": len(removed), "names": removed[:8]}


def _restore_situation_rules(adapter) -> int:
    from substrate.seed_loader import manifest_for
    before = {
        str(r.get("name"))
        for r in adapter.inner.export_rules()
        if r.get("active") and str(r.get("name") or "").startswith("sc_")
    }
    manifest = manifest_for("situation_conversation")
    adapter.inner.load_seed_manifest(manifest, adapter.agent)
    after = {
        str(r.get("name"))
        for r in adapter.inner.export_rules()
        if r.get("active") and str(r.get("name") or "").startswith("sc_")
    }
    return len(after - before)


def run(output: Path, timeout: float = 20.0) -> dict:
    original_connect = runner._deny_inet_connect()
    runner._deny_external_transports()
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="jbw-withdrawal-") as tmp:
            scratch = Path(tmp)
            ckpt_dir = runner._prepare_ckpt(scratch)
            harness = runner.DaemonHarness(scratch, ckpt_dir)
            try:
                withdrawn = _remove_situation_rules(harness.adapter)
                harness.begin_session(SESSION)
                account = harness.turn(ACCOUNT, SESSION, timeout=timeout)
                absent = harness.turn(QUESTION, SESSION, timeout=timeout)
                restored = _restore_situation_rules(harness.adapter)
                # Let the restored rules materialise the already-parsed account
                # before asking the same fact question in the same session.
                with harness.jd.AGENT_LOCK:
                    harness.adapter.inner.run_rules()
                harness.state.dirty.set()
                time.sleep(0.2)
                present = harness.turn(QUESTION, SESSION, timeout=timeout)
            finally:
                harness.close()
        absent_reply = str(absent.get("reply") or "")
        present_reply = str(present.get("reply") or "")
        keys = json.loads(runner.KEYS.read_text())
        key = dict(keys["world_keys"]["dev_tool_shed"])
        key["_dialogue_id"] = "dev_tool_shed"
        question_turn = {
            "id": "withdrawal_control_question",
            "expected_action": "answer",
            "text": QUESTION,
            "required_fields": [
                {"id": "forty_pounds", "any": ["forty", "40"]}
            ],
            "require_attribution": True,
            "attribution_sources": ["Priya"],
            "must_not_include": [],
        }
        withdrawn_score = runner.scoring.score_turn(
            question_turn, absent.get("reply"), key, [ACCOUNT])
        restored_score = runner.scoring.score_turn(
            question_turn, present.get("reply"), key, [ACCOUNT, QUESTION])
        report = {
            "schema": "jabberwock_situation_withdrawal_control.v1",
            "generated_at": "2026-12-19",
            "checkpoint_sha256": runner._sha(runner.CHECKPOINT),
            "session_id": SESSION,
            "withdrawn": withdrawn,
            "restored_rule_count": restored,
            "account_turn": {
                "prompt": ACCOUNT,
                "reply": account.get("reply"),
                "timeout": account.get("timeout"),
            },
            "withdrawn_question": {
                "prompt": QUESTION,
                "reply": absent.get("reply"),
                "outcome": absent.get("outcome"),
                "timeout": absent.get("timeout"),
                "answers_forty": "forty" in absent_reply.casefold(),
                "attributed_priya": "priya" in absent_reply.casefold(),
                "semantic_score": withdrawn_score,
            },
            "restored_question": {
                "prompt": QUESTION,
                "reply": present.get("reply"),
                "outcome": present.get("outcome"),
                "timeout": present.get("timeout"),
                "answers_forty": "forty" in present_reply.casefold(),
                "attributed_priya": "priya" in present_reply.casefold(),
                "semantic_score": restored_score,
            },
            "passed": (
                withdrawn["removed"] > 0
                and restored > 0
                and withdrawn_score["status"] != "pass"
                and restored_score["status"] == "pass"
            ),
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "teacher_and_network": "denied (runner fail-closed seams)",
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n")
        return report
    finally:
        import socket
        socket.socket.connect = original_connect


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--output", required=True)
    ap.add_argument("--timeout", type=float, default=20.0)
    args = ap.parse_args()
    report = run(Path(args.output), timeout=args.timeout)
    print(json.dumps({
        "output": args.output,
        "withdrawn_removed": report["withdrawn"]["removed"],
        "restored_rule_count": report["restored_rule_count"],
        "withdrawn_reply": report["withdrawn_question"]["reply"],
        "restored_reply": report["restored_question"]["reply"],
        "passed": report["passed"],
        "elapsed_seconds": report["elapsed_seconds"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
