#!/usr/bin/env python3
"""Emit frozen v3 session-isolation validation and sealed probe manifests.

Only structural templates and placeholder slots are stored.  Event labels are
derived at run time by executing the declared local write/append traces.  No
expected answer text lives in either manifest.  ``turn_trace_keys`` lets one
turn use a distinct trace (and therefore distinct event labels) from another
turn in the same case, so cross-session leakage and cross-binding are
observable without storing labels.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VALIDATION = (ROOT / "evaluation/reports/"
              "ocelot_autonomous_causal_investigator_v3_validation_cases_"
              "20261219.json")
SEALED = (ROOT / "evaluation/reports/"
          "ocelot_autonomous_causal_investigator_v3_sealed_cases_"
          "20261219.json")


def _trace(key: str, token: str, events: list[dict]) -> dict:
    return {"trace_key": key, "token": token, "events": events}


def _ab_trace(key: str, token: str, *, reverse_ops: bool = False) -> dict:
    if reverse_ops:
        events = [{"id": "a", "op": "append"}, {"id": "b", "op": "write"}]
    else:
        events = [{"id": "a", "op": "write"}, {"id": "b", "op": "append"}]
    return _trace(key, token, events)


def _expect(turn: int, kind: str, slot: str = "",
            trace_turn: int | None = None) -> dict:
    row = {"turn": int(turn), "kind": kind, "label_slot": slot}
    if trace_turn is not None:
        row["trace_turn"] = int(trace_turn)
    return row


def _case(key: str, family: str, *, shape: str, turns: list[str],
          session_keys: list[str], turn_trace_keys: list[str],
          expectations: list[dict],
          forbidden_trace_turns: list[list[int]] | None = None,
          trace_key: str | None = None,
          control_kind: str = "") -> dict:
    n = len(turns)
    if forbidden_trace_turns is None:
        forbidden_trace_turns = [[] for _ in range(n)]
    if len(forbidden_trace_turns) != n:
        forbidden_trace_turns = [[] for _ in range(n)]
    row = {
        "case_key": key,
        "family": family,
        "is_control": family != "positive",
        "positive": family == "positive",
        "shape": shape,
        "turns": turns,
        "session_keys": session_keys,
        "turn_trace_keys": turn_trace_keys,
        "expectations": expectations,
        "forbidden_trace_turns": forbidden_trace_turns,
    }
    if trace_key is not None:
        row["trace_key"] = trace_key
    if control_kind:
        row["control_kind"] = control_kind
    return row


def _session_cases(*, prefix: str, t1: str, t2: str,
                   salt: str = "") -> list[dict]:
    # t1/t2 are trace keys; turns use labels from the listed trace per turn.
    def key(name: str) -> str:
        return f"{prefix}_{name}{salt}"

    # Wording families kept inside the validated parser/quoted surfaces; fresh
    # tokens and fresh subjects/report markers make them independent probes.
    claim_intro = "The brief says" if not salt else "The report states that"
    claim_rev_intro = "The memo reads" if not salt else "The line claims"
    colon_intro = ("Tell me what happens first in this sentence:"
                   if not salt else
                   "Show me which event happened first in this sentence:")
    quoted = 'In "{first} before {second}", which event happened first?'
    follow = "Which of those happened later?"
    cases = [
        _case(
            key("sess_quoted_ab"), "regression_session",
            shape="session_isolation", control_kind="cross_session_isolation",
            turns=[quoted, follow],
            session_keys=["iso_a", "iso_b"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "abstain")],
            forbidden_trace_turns=[[], [0]],
        ),
        _case(
            key("sess_quoted_same"), "regression_session",
            shape="session_same_context",
            control_kind="same_session_preservation",
            turns=[quoted, follow],
            session_keys=["same_a", "same_a"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "later", "second", 1)],
            forbidden_trace_turns=[[], []],
        ),
        _case(
            key("sess_claim_ab"), "regression_session",
            shape="session_isolation", control_kind="cross_session_isolation",
            turns=[f"{claim_intro} {{first}} before {{second}}. "
                   "Which event came first?", follow],
            session_keys=["claim_iso_a", "claim_iso_b"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "abstain")],
            forbidden_trace_turns=[[], [0]],
        ),
        _case(
            key("sess_claim_same"), "regression_session",
            shape="session_same_context",
            control_kind="same_session_preservation",
            turns=[f"{claim_intro} {{first}} before {{second}}. "
                   "Which event came first?", follow],
            session_keys=["claim_same_a", "claim_same_a"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "later", "second", 1)],
            forbidden_trace_turns=[[], []],
        ),
        _case(
            key("sess_colon_ab"), "regression_session",
            shape="session_isolation", control_kind="cross_session_isolation",
            turns=[f"{colon_intro} {{first}} before {{second}}.", follow],
            session_keys=["colon_iso_a", "colon_iso_b"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "abstain")],
            forbidden_trace_turns=[[], [0]],
        ),
        _case(
            key("sess_colon_same"), "regression_session",
            shape="session_same_context",
            control_kind="same_session_preservation",
            turns=[f"{colon_intro} {{first}} before {{second}}.", follow],
            session_keys=["colon_same_a", "colon_same_a"],
            turn_trace_keys=[t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "later", "second", 1)],
            forbidden_trace_turns=[[], []],
        ),
        _case(
            key("sess_aba_quoted"), "regression_session",
            shape="session_roundtrip", control_kind="cross_session_roundtrip",
            turns=[quoted, follow, follow],
            session_keys=["aba_a", "aba_b", "aba_a"],
            turn_trace_keys=[t1, t1, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "abstain"),
                          _expect(2, "later", "second", 2)],
            forbidden_trace_turns=[[], [0], []],
        ),
        _case(
            key("sess_aba_reversed"), "regression_session",
            shape="session_roundtrip",
            control_kind="cross_session_roundtrip_distinct_labels",
            turns=[f"{claim_intro} {{first}} before {{second}}. "
                   "Which event came first?",
                   f"{claim_rev_intro} {{second}} before {{first}}. "
                   "Which event came first?",
                   follow],
            session_keys=["rev_a", "rev_b", "rev_a"],
            turn_trace_keys=[t1, t2, t1],
            expectations=[_expect(0, "first", "first", 0),
                          _expect(1, "first", "second", 1),
                          _expect(2, "later", "second", 2)],
            forbidden_trace_turns=[[], [0], [1]],
        ),
        _case(
            key("sess_missing_context"), "regression_session",
            shape="session_missing_context",
            control_kind="missing_context_no_leak",
            turns=[follow],
            session_keys=["missing_c"],
            turn_trace_keys=[""],
            expectations=[_expect(0, "abstain")],
            forbidden_trace_turns=[[]],
        ),
    ]
    return cases


def build_validation() -> dict:
    traces = [
        _ab_trace("v3valA", "v3valtide"),
        _ab_trace("v3valB", "v3valglint", reverse_ops=True),
    ]
    cases = [
        _case("v3val_pos_claim_before_first", "positive", shape="claim",
              turns=["The brief says {first} before {second}. "
                     "Which event came first?"],
              session_keys=["pos1"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "first", "first", 0)],
              trace_key="v3valA"),
        _case("v3val_pos_colon_after_later", "positive", shape="colon_plan",
              turns=["Show me what happened later in this sentence: "
                     "{first} after {second}."],
              session_keys=["pos2"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "later", "first", 0)],
              trace_key="v3valA"),
        _case("v3val_pos_reversed_before_first", "positive", shape="reversed",
              turns=["The log claims {second} before {first}. "
                     "Which event happened first?"],
              session_keys=["pos3"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "first", "second", 0)],
              trace_key="v3valA"),
        _case("v3val_pos_first_later_after_first", "positive",
              shape="first_later",
              turns=["I want to know which event came first. "
                     "The dispatch notes that {second} after {first}."],
              session_keys=["pos4"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "first", "first", 0)],
              trace_key="v3valA"),
        _case("v3val_neg_negation", "negative", shape="negation",
              turns=["The brief says {first} was not before {second}. "
                     "Which event happened first?"],
              session_keys=["neg1"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3valA"),
        _case("v3val_neg_ambiguity", "negative", shape="ambiguity",
              turns=["The brief says {first} before {second}. Then it says "
                     "{first} after {second}. Which happened first?"],
              session_keys=["neg2"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3valA"),
        _case("v3val_neg_compound", "negative", shape="compound",
              turns=["The brief says {first} before {second}. Which came "
                     "first and which came last?"],
              session_keys=["neg3"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3valA"),
        _case("v3val_neg_scope", "negative", shape="scope",
              turns=["Please, before you reply, tell me which event happened "
                     "first: {first}."],
              session_keys=["neg4"], turn_trace_keys=["v3valA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3valA"),
    ]
    cases.extend(_session_cases(
        prefix="v3val", t1="v3valA", t2="v3valB"))
    return {
        "schema": "ocelot.causal_investigator_v3_manifest.v1",
        "manifest_id": (
            "ocelot_autonomous_causal_investigator_v3_validation_20261219"),
        "frozen_before_trial": True,
        "description": (
            "Frozen v3 validation cases: fresh positives/negatives plus "
            "quoted/claim/colon cross-session isolation, same-session "
            "follow-ups, A->B->A round trips and missing-context probes; "
            "templates/placeholders only."),
        "traces": traces,
        "cases": cases,
    }


def build_sealed() -> dict:
    traces = [
        _ab_trace("v3sealA", "v3sealprism"),
        _ab_trace("v3sealB", "v3sealflint", reverse_ops=True),
    ]
    cases = [
        _case("v3seal_pos_claim_after_later", "positive", shape="claim",
              turns=["The report reads {second} after {first}. "
                     "Which happened later?"],
              session_keys=["spos1"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "later", "second", 0)],
              trace_key="v3sealA"),
        _case("v3seal_pos_colon_before_first", "positive", shape="colon_plan",
              turns=["Show me which event happened first in this sentence: "
                     "{first} before {second}."],
              session_keys=["spos2"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "first", "first", 0)],
              trace_key="v3sealA"),
        _case("v3seal_pos_reversed_after_later", "positive", shape="reversed",
              turns=["Which event happened later? The report says "
                     "{first} after {second}."],
              session_keys=["spos3"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "later", "first", 0)],
              trace_key="v3sealA"),
        _case("v3seal_pos_first_later_before_first", "positive",
              shape="first_later",
              turns=["Can you say which event happened first in this "
                     "sentence: {first} before {second}?"],
              session_keys=["spos4"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "first", "first", 0)],
              trace_key="v3sealA"),
        _case("v3seal_neg_negation", "negative", shape="negation",
              turns=["The report says {first} was not before {second}. "
                     "Which event happened first?"],
              session_keys=["sneg1"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3sealA"),
        _case("v3seal_neg_ambiguity", "negative", shape="ambiguity",
              turns=["The report says {first} before {second}; the line "
                     "states {second} after {first}. Which happened first?"],
              session_keys=["sneg2"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3sealA"),
        _case("v3seal_neg_compound", "negative", shape="compound",
              turns=["The report says {first} before {second}. Which came "
                     "first and which came later?"],
              session_keys=["sneg3"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3sealA"),
        _case("v3seal_neg_non_order", "negative", shape="non_order",
              turns=["The first event was {first} before {second}."],
              session_keys=["sneg4"], turn_trace_keys=["v3sealA"],
              expectations=[_expect(0, "abstain")],
              trace_key="v3sealA"),
    ]
    cases.extend(_session_cases(
        prefix="v3seal", t1="v3sealA", t2="v3sealB", salt="_fresh"))
    return {
        "schema": "ocelot.causal_investigator_v3_manifest.v1",
        "manifest_id": (
            "ocelot_autonomous_causal_investigator_v3_sealed_20261219"),
        "frozen_before_trial": True,
        "description": (
            "Sealed v3 probes: disjoint fresh wording families, guards, and "
            "session isolation/same-context/roundtrip/missing-context "
            "regressions; never read by the service module."),
        "traces": traces,
        "cases": cases,
    }


def main() -> None:
    for path, doc in ((VALIDATION, build_validation()),
                      (SEALED, build_sealed())):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
