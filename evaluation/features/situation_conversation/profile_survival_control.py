#!/usr/bin/env python3
"""Profile/rule survival and ordinary reply-release control.

Loads the frozen checkpoint on disposable copies, confirms that every active
parent rule survives seed reconciliation (new situation rules only added), and
releases two ordinary conversational turns through the daemon boundary.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
for _p in (str(ROOT / "runners" / "dsl" / "python"), str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evaluation.features.situation_conversation import runner  # noqa: E402
from substrate.seed_loader import manifest_for  # noqa: E402

SESSION = "situation-v1:profile_survival_control"


def _active_rule_names(adapter) -> set[str]:
    return {
        str(r.get("name"))
        for r in adapter.inner.export_rules()
        if r.get("active") and r.get("name")
    }


def run(output: Path, timeout: float = 20.0) -> dict:
    from substrate.world_adapter import WorldAdapter

    original_connect = runner._deny_inet_connect()
    runner._deny_external_transports()
    started = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(prefix="jbw-profile-control-") as tmp:
            scratch = Path(tmp)
            parent_copy = scratch / "parent.save"
            shutil.copyfile(runner.CHECKPOINT, parent_copy)
            parent = WorldAdapter.load(str(parent_copy))
            try:
                parent_rules = _active_rule_names(parent)
            finally:
                close = getattr(parent, "close", None)
                if callable(close):
                    close()
            ckpt_dir = runner._prepare_ckpt(scratch / "run")
            harness = runner.DaemonHarness(scratch / "run", ckpt_dir)
            try:
                current_rules = _active_rule_names(harness.adapter)
                missing = sorted(parent_rules - current_rules)
                situation_rules = sorted(
                    name for name in current_rules if name.startswith("sc_"))
                harness.begin_session(SESSION)
                greeting = harness.turn("Hello there.", SESSION, timeout=timeout)
                thanks = harness.turn("Thank you.", SESSION, timeout=timeout)
                # Compare with the same runtime after targeted withdrawal of
                # the new situation rules so a pre-existing reply failure is
                # not misattributed to this change.
                live = list(harness.adapter.inner.export_rules())
                for index, rule in enumerate(live):
                    if (rule.get("active")
                            and str(rule.get("name") or "").startswith("sc_")):
                        harness.adapter.inner.remove_rule(index)
                no_seed_session = SESSION + ":no_situation_seed"
                harness.begin_session(no_seed_session)
                no_seed_greeting = harness.turn(
                    "Hello there.", no_seed_session, timeout=timeout)
                no_seed_thanks = harness.turn(
                    "Thank you.", no_seed_session, timeout=timeout)
            finally:
                harness.close()
        expected_situation_rule_count = len(
            manifest_for("situation_conversation").get("rules", []))
        greeting_reply = str(greeting.get("reply") or "")
        thanks_reply = str(thanks.get("reply") or "")
        no_seed_replies = {
            "greeting": str(no_seed_greeting.get("reply") or ""),
            "thanks": str(no_seed_thanks.get("reply") or ""),
        }
        def _released(text: str) -> bool:
            return bool(text.strip()) and not text.strip().startswith("ERROR:")
        ordinary_ok = _released(greeting_reply) and _released(thanks_reply)
        ordinary_no_regression = all(
            _released(current) or not _released(baseline)
            for current, baseline in (
                (greeting_reply, no_seed_replies["greeting"]),
                (thanks_reply, no_seed_replies["thanks"]),
            )
        )
        pre_existing_errors = sorted(
            name for name, current, baseline in (
                ("greeting", greeting_reply, no_seed_replies["greeting"]),
                ("thanks", thanks_reply, no_seed_replies["thanks"]),
            )
            if not _released(current) and not _released(baseline)
        )
        report = {
            "schema": "jabberwock_situation_profile_survival_control.v1",
            "generated_at": "2026-12-19",
            "checkpoint_sha256": runner._sha(runner.CHECKPOINT),
            "parent_active_rules": len(parent_rules),
            "current_active_rules": len(current_rules),
            "missing_parent_rules": missing,
            "missing_parent_rule_count": len(missing),
            "situation_rule_count": len(situation_rules),
            "expected_situation_rule_count": expected_situation_rule_count,
            "situation_rule_names": situation_rules,
            "ordinary_turns": {
                "greeting": {
                    "prompt": "Hello there.",
                    "reply": greeting.get("reply"),
                    "outcome": greeting.get("outcome"),
                    "timeout": greeting.get("timeout"),
                },
                "thanks": {
                    "prompt": "Thank you.",
                    "reply": thanks.get("reply"),
                    "outcome": thanks.get("outcome"),
                    "timeout": thanks.get("timeout"),
                },
            },
            "no_situation_seed_turns": {
                "greeting": {
                    "prompt": "Hello there.",
                    "reply": no_seed_greeting.get("reply"),
                    "outcome": no_seed_greeting.get("outcome"),
                    "timeout": no_seed_greeting.get("timeout"),
                },
                "thanks": {
                    "prompt": "Thank you.",
                    "reply": no_seed_thanks.get("reply"),
                    "outcome": no_seed_thanks.get("outcome"),
                    "timeout": no_seed_thanks.get("timeout"),
                },
            },
            "ordinary_reply_release": ordinary_ok,
            "ordinary_reply_no_regression": ordinary_no_regression,
            "pre_existing_error_surfaces": pre_existing_errors,
            "passed": (
                not missing
                and len(situation_rules) == expected_situation_rule_count
                and _released(greeting_reply)
                and ordinary_no_regression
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
        "parent_rules": report["parent_active_rules"],
        "current_rules": report["current_active_rules"],
        "missing_parent_rule_count": report["missing_parent_rule_count"],
        "situation_rule_count": report["situation_rule_count"],
        "ordinary_reply_release": report["ordinary_reply_release"],
        "ordinary_reply_no_regression": report["ordinary_reply_no_regression"],
        "pre_existing_error_surfaces": report["pre_existing_error_surfaces"],
        "greeting_reply": report["ordinary_turns"]["greeting"]["reply"],
        "thanks_reply": report["ordinary_turns"]["thanks"]["reply"],
        "passed": report["passed"],
        "elapsed_seconds": report["elapsed_seconds"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
