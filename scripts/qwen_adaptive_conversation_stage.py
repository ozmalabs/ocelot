#!/usr/bin/env python3
"""Isolated adaptive Qwen dialogue and Qwen-free transfer stage.

The deterministic mixed-fact order gate runs before any model generation.
Ten-exchange episodes share a hard cap of thirty total generations including
retries. Production services/checkpoints are never read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "runners/dsl/python"), str(ROOT)]

from domains.qwen_teacher import MODEL, QwenTeacher, call_usage  # noqa: E402
from scripts.qwen_semantic_acquisition_experiment import (  # noqa: E402
    COUNTERBALANCED, TRAIN, _attrs, _boot, _idle, _nodes, _summary, _teach,
)
from substrate.world_adapter import WorldAdapter  # noqa: E402

GENERATION_BUDGET = 10
EXCHANGES_PER_EPISODE = 10
MIXED_FACTS = ("Zeta holds seven guests.", "Zeta has three doors.")
MIXED_QUERY = "What is Zeta's glim?"
INITIAL_PARTNER_CONTEXT = (
    "You're planning a small overnight trip with Jabberwock. You have notes "
    "from the group: Kora sleeps four guests, Mira sleeps six guests, and "
    "Pavo sleeps three guests. In this group, people casually use the word "
    "'glim' for how many guests a place can sleep. Discuss the notes naturally "
    "over several turns, one useful detail at a time, and adapt to the partner's "
    "actual replies. Do not lecture, repeat one sentence template, or mention "
    "tests. At some point someone offers a possibly mistaken claim that Kora "
    "sleeps nine; stay open about whether it is reliable."
)


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _response_outcome(reply: str, summary: dict) -> str:
    """Classify answers, useful clarification, and generation errors separately."""
    if summary.get("answer_plans"):
        return "answer"
    if summary.get("clarifications"):
        return "useful_clarification"
    if reply.startswith("ERROR:"):
        return "error"
    return "other_nonanswer"


def _reply_surface_outcome(reply: str) -> str:
    if str(reply).startswith("ERROR:"):
        return "error"
    if "grounded meaning" in str(reply).casefold() and "?" in str(reply):
        return "useful_clarification"
    return "other_nonanswer"


def _matched_mixed_order_matrix() -> list[dict]:
    """Check both facts in both orders under both trained meanings."""
    cases = []
    arms = (
        ("capacity", TRAIN, "7 guests.", "capacity:guest"),
        ("count", COUNTERBALANCED, "3 doors.", "count:door"),
    )
    with tempfile.TemporaryDirectory(prefix="ocelot-mixed-order-") as temp:
        root = Path(temp)
        for arm_name, training, expected, relation in arms:
            base = _boot(scheduler=True, learner=True)
            _teach(base, training)
            replays = _idle(base, epochs=16)
            checkpoint = root / f"{arm_name}.save"
            base.save(checkpoint)
            for order_name, facts in (
                ("guests_then_doors", MIXED_FACTS),
                ("doors_then_guests", tuple(reversed(MIXED_FACTS))),
            ):
                clone = WorldAdapter.load(checkpoint)
                inputs = []
                for fact in facts:
                    inputs.append({"input": fact,
                                   "reply": clone.converse(fact, speaker="Evaluator")})
                reply = clone.converse(
                    MIXED_QUERY, speech_act="question", speaker="Evaluator")
                query = next(n for n in _nodes(clone, "Message")
                             if _attrs(clone, n).get("text") == MIXED_QUERY)
                plan_ids = list(clone.inner.neighbours(
                    query, "has_dialogue_relation_answer"))
                plans = []
                for plan in plan_ids:
                    evidence = list(clone.inner.neighbours(
                        plan, "based_on_relation_evidence"))
                    mappings = list(clone.inner.neighbours(
                        plan, "uses_relation_mapping"))
                    plans.append({
                        "attrs": _attrs(clone, plan),
                        "evidence": [_attrs(clone, e) for e in evidence],
                        "mapping": _attrs(clone, mappings[0]) if len(mappings) == 1 else None,
                    })
                cases.append({
                    "trained_meaning": arm_name,
                    "trained_relation": relation,
                    "fact_order": order_name,
                    "facts": list(facts),
                    "fact_replies": inputs,
                    "query": MIXED_QUERY,
                    "expected_reply": expected,
                    "reply": reply,
                    "selected_plans": plans,
                    "recall_receipts": len(_nodes(clone, "ConversationRecallReceipt")),
                    "replay_count": len(replays),
                    "qwen_calls": 0,
                })
    return cases


def _partner_turn(teacher: QwenTeacher, journal: Path, history: list[dict],
                  turn_number: int) -> tuple[str, dict]:
    teacher.call_journal_path = str(journal)
    initial = (
        "Open the trip-planning conversation with one natural sentence. "
        "Naturally mention the group's word for sleeping capacity and one "
        "example from the notes."
        if turn_number == 1 else
        "Continue the ongoing conversation with one new natural utterance that "
        "responds to Jabberwock's most recent reply."
    )
    messages = [
        {"role": "system", "content": (
            "You are a person in an ordinary collaborative conversation with "
            "Jabberwock. Speak naturally in one complete sentence of at most "
            "35 words. Adapt to the actual last reply, ask questions or disagree "
        "when useful, and do not mention tests or hidden criteria. Answer "
        "Jabberwock's latest question directly before changing topics. If it "
        "asks for another example, use a different item from the notes, or "
        "say clearly that the notes do not support one. Separate what the "
        "group explicitly says from your own guess. Never stop mid-sentence.")},
        {"role": "user", "content": INITIAL_PARTNER_CONTEXT + "\n\n" + initial},
    ]
    messages.extend(history)
    prompt_hash = _digest(json.dumps(messages, ensure_ascii=False, sort_keys=True))
    response = teacher._complete({
        "model": MODEL, "messages": messages,
        "temperature": 0.55, "max_tokens": 192,
    })
    choices = response.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        raise RuntimeError("Qwen returned no completion choice")
    choice = choices[0]
    utterance = str((choice.get("message") or {}).get("content") or "").strip()
    metadata = {
        "model": MODEL,
        "usage": call_usage(response),
        "finish_reason": choice.get("finish_reason"),
        "prompt_sha256": prompt_hash,
        "generation_count": 1,
    }
    if not utterance:
        raise RuntimeError("Qwen returned an empty partner utterance")
    if choice.get("finish_reason") != "stop":
        raise RuntimeError(
            f"Qwen utterance incomplete ({choice.get('finish_reason')})")
    return utterance, metadata


def _run_episode(*, trial: str, agent, teacher, call_dir: Path,
                 generation_counter: list[int], checkpoint: Path | None = None) -> dict:
    history: list[dict] = []
    dialogue = []
    successful_exchanges = 0
    while (successful_exchanges < EXCHANGES_PER_EPISODE
           and generation_counter[0] < GENERATION_BUDGET):
        turn = successful_exchanges + 1
        generation_counter[0] += 1
        journal = call_dir / f"{trial}-slot-{generation_counter[0]:02d}.jsonl"
        try:
            partner_text, call = _partner_turn(teacher, journal, history, turn)
            learner_reply = agent.converse(partner_text, speaker="Qwen")
            dialogue.append({
                "exchange": turn,
                "partner_utterance": partner_text,
                "qwen_call": call,
                "jabberwock_reply": learner_reply,
            })
            history.extend([
                {"role": "assistant", "content": partner_text},
                {"role": "user", "content": learner_reply},
            ])
            successful_exchanges += 1
            if checkpoint is not None:
                checkpoint.write_text(json.dumps({
                    "trial": trial,
                    "requested_exchanges": EXCHANGES_PER_EPISODE,
                    "completed_exchanges": successful_exchanges,
                    "dialogue": dialogue,
                }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        except Exception as exc:
            dialogue.append({
                "exchange": turn,
                "failure": f"{type(exc).__name__}: {str(exc)[:300]}",
                "qwen_call": {"generation_count": 1, "usage": {}},
            })
            # Continue adaptively after a transport/generation failure with the
            # preceding successful dialogue context; the global cap is 30.
    return {
        "trial": trial,
        "requested_exchanges": EXCHANGES_PER_EPISODE,
        "completed_exchanges": successful_exchanges,
        "attempt_rows": len(dialogue),
        "dialogue": dialogue,
    }


def _replay_previous_attempt(previous: dict, output: Path) -> dict:
    previous_episode = previous.get("adaptive_episode") or {}
    utterances = [row["partner_utterance"]
                  for row in previous_episode.get("dialogue", [])
                  if "partner_utterance" in row]
    agent = _boot(scheduler=True, learner=True)
    dialogue = []
    for utterance in utterances:
        dialogue.append({
            "partner_utterance": utterance,
            "repaired_learner_reply": agent.converse(
                utterance, speaker="Qwen"),
        })
    replay = _idle(agent, epochs=64)
    summary = _summary(agent)
    path = output.parent / f"{output.stem}-prior-replay.save"
    agent.save(path)
    restored = WorldAdapter.load(path)
    for fact in MIXED_FACTS:
        restored.converse(fact, speaker="HeldOutEvaluator")
    reply = restored.converse(
        MIXED_QUERY, speech_act="question", speaker="HeldOutEvaluator")
    controls, heldout = _evaluate_saved_learner(
        path, output.parent, summary, replay, previous_episode)
    result = {
        "source_attempt_calls": previous.get("model_calls", 0),
        "recorded_partner_utterances_replayed": len(dialogue),
        "dialogue": dialogue,
        "selected_replays": replay,
        "training_summary": summary,
        "post_reload_mixed_facts": list(MIXED_FACTS),
        "post_reload_query": MIXED_QUERY,
        "post_reload_reply": reply,
        "post_reload_summary": _summary(restored),
        "matched_controls": controls,
        "held_out_evaluation": heldout,
        "verdict": heldout["verdict"],
        "new_qwen_generations": 0,
    }
    path.unlink(missing_ok=True)
    return result


def run(output: Path, prior_report: Path | None = None,
        replay_only: bool = False) -> dict:
    started = time.monotonic()
    output.parent.mkdir(parents=True, exist_ok=True)
    mixed = _matched_mixed_order_matrix()
    matrix_pass = all(row["reply"] == row["expected_reply"]
                      and len(row["selected_plans"]) == 1
                      and row["selected_plans"][0]["mapping"]["relation_key"]
                      == row["trained_relation"]
                      for row in mixed)
    report = {
        "schema": "qwen_adaptive_conversation_stage.v1",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "model": MODEL,
        "model_calls": 0,
        "qwen_connected": False,
        "generation_budget": GENERATION_BUDGET,
        "parser_sha256": _digest((ROOT / "domains/dialogue_relation_learning.py").read_text()),
        "matched_mixed_fact_order": {"passed": matrix_pass, "cases": mixed},
        "adaptive_episode": None,
        "prior_attempt": None,
        "parser_repair_replay": None,
        "controls": {},
        "held_out_evaluation": {},
        "parser_vs_acquisition": {},
        "cost": {},
    }
    if not matrix_pass:
        report["stop_reason"] = (
            "mixed-fact order invariance failed; did not spend Qwen generations")
        report["cost"] = {"wall_seconds": round(time.monotonic() - started, 3),
                          "qwen_generations": 0}
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                          encoding="utf-8")
        return report

    prior = None
    prior_calls = 0
    prior_cost = {}
    if prior_report is not None:
        prior = json.loads(prior_report.read_text(encoding="utf-8"))
        prior_calls = int(prior.get("model_calls") or 0)
        prior_cost = prior.get("cost") or {}
        report["prior_attempt"] = {
            "report_path": str(prior_report),
            "model_calls": prior_calls,
            "cost": prior_cost,
            "adaptive_episode": prior.get("adaptive_episode"),
            "parser_vs_acquisition": prior.get("parser_vs_acquisition"),
        }
        report["parser_repair_replay"] = _replay_previous_attempt(prior, output)
        if replay_only:
            report["adaptive_episode"] = None
            report["parser_vs_acquisition"] = {
                "source_report_replayed": str(prior_report),
                "parser_is_author_supplied": True,
                "qwen_free_replay": True,
                "claim": "This mode replays recorded Qwen utterances locally; it makes no model calls.",
            }
            report["model_calls"] = prior_calls
            report["qwen_connected"] = False
            report["cost"] = {
                "wall_seconds": round(time.monotonic() - started, 3),
                "new_qwen_generations": 0,
                "prior_qwen_generations": prior_calls,
                "total_qwen_generations_including_prior": prior_calls,
                "prior_prompt_tokens": int(prior_cost.get("qwen_prompt_tokens") or 0),
                "prior_completion_tokens": int(prior_cost.get("qwen_completion_tokens") or 0),
                "qwen_connected": False,
            }
            report["verdict"] = report["parser_repair_replay"]["verdict"]
            report["finished_at"] = datetime.now(timezone.utc).isoformat()
            report["rerun"] = (
                "python scripts/qwen_adaptive_conversation_stage.py --output "
                f"{output} --prior-report {prior_report} --replay-only")
            output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                              encoding="utf-8")
            return report

    teacher = QwenTeacher()
    teacher.verify_model()
    learner = _boot(scheduler=True, learner=True)
    generation_counter = [prior_calls]
    call_dir = output.parent / f"{output.stem}-calls-{int(time.time())}"
    call_dir.mkdir(parents=True, exist_ok=True)
    episode = _run_episode(
        trial="adaptive_primary", agent=learner, teacher=teacher,
        call_dir=call_dir, generation_counter=generation_counter,
        checkpoint=output.with_suffix(".transcript.json"))
    episode["reply_outcomes"] = [
        {"exchange": row.get("exchange"),
         "category": _reply_surface_outcome(row.get("jabberwock_reply", ""))}
        for row in episode["dialogue"] if "jabberwock_reply" in row]
    episode["reply_outcome_counts"] = {
        category: sum(item["category"] == category
                      for item in episode["reply_outcomes"])
        for category in ("useful_clarification", "error", "other_nonanswer")
    }
    report["adaptive_episode"] = episode
    replay = _idle(learner, epochs=64)
    train_summary = _summary(learner)
    checkpoint = output.parent / f"{output.stem}-learner.save"
    learner.save(checkpoint)

    report["parser_vs_acquisition"] = {
        "parser_is_author_supplied": True,
        "parser_module": "domains/dialogue_relation_learning.py",
        "qwen_utterance_count": episode["completed_exchanges"],
        "utterance_parse_coverage": [
            {"exchange": row.get("exchange"),
             "partner_utterance": row.get("partner_utterance"),
             "parsed_relation_evidence": any(
                 evidence.get("source_message_id") == int(message.value)
                 for message in learner.s.nodes("Message")
                 if learner.s.node(message)["attrs"].get("text")
                 == row.get("partner_utterance")
                 for evidence in train_summary["evidence"])}
            for row in episode["dialogue"] if "partner_utterance" in row],
        "parsed_evidence_count": len(train_summary["evidence"]),
        "replay_count": len(replay),
        "mapping_count": len(train_summary["mappings"]),
        "mapping_sources": train_summary["mappings"],
        "claim": "Qwen generated partner language; the explicit local parser projected only recognized clauses. Native replay rules and held-out behavior, not parser matches, determine acquisition below.",
    }

    report["controls"], report["held_out_evaluation"] = _evaluate_saved_learner(
        checkpoint, output.parent, train_summary, replay, episode)
    mapping_source_ids = {
        source["attrs"].get("source_message_id")
        for mapping in train_summary["mappings"]
        for source in mapping.get("supporting_evidence", [])
        if source["attrs"].get("source_message_id") is not None}
    replay_source_ids = {
        source_id for row in replay for source_id in row.get("source_message_ids", [])}
    heldout_pass = report["held_out_evaluation"].get("verdict") == "retained_transfer_pass"
    same_input_controls = report["held_out_evaluation"].get(
        "withdrawal_and_restoration_same_input", {})
    withdrawal_pass = (
        same_input_controls.get("identical_inputs") is True
        and same_input_controls.get("withdrawn", {}).get("outcome")
        in {"useful_clarification", "error"}
        and not same_input_controls.get("withdrawn", {}).get("selected_plans")
        and same_input_controls.get("restored", {}).get("reply")
        == expected if (expected := report["held_out_evaluation"].get(
            "expected_mixed_fact_answer")) else False)
    controls_pass = (
        report["controls"].get("no_teaching", {}).get("outcome")
        in {"useful_clarification", "error"}
        and not report["controls"].get("no_teaching", {}).get("selected_plans")
        and report["controls"].get("consolidation_disabled", {})
        .get("held_out", {}).get("outcome") in {"useful_clarification", "error"}
        and not report["controls"].get("consolidation_disabled", {})
        .get("held_out", {}).get("selected_plans"))
    all_sources_replayed = bool(mapping_source_ids) and mapping_source_ids <= replay_source_ids
    report["verdict"] = (
        "passed" if episode["completed_exchanges"] == EXCHANGES_PER_EPISODE
        and len(mapping_source_ids) >= 2
        and all_sources_replayed
        and heldout_pass and withdrawal_pass and controls_pass
        else "incomplete_or_failed")
    report["acquisition_audit"] = {
        "distinct_mapping_source_messages": sorted(mapping_source_ids),
        "replayed_source_messages": sorted(replay_source_ids),
        "all_mapping_sources_replayed": all_sources_replayed,
        "targeted_withdrawal_restoration_pass": withdrawal_pass,
        "matched_controls_pass": controls_pass,
    }
    report["model_calls"] = generation_counter[0]
    report["qwen_connected"] = True
    report["cost"] = _cost(
        dialogue=episode, total_calls=generation_counter[0], started=started,
        prior_cost=prior_cost, prior_calls=prior_calls,
        isolated_graphs=22 if prior is not None else 21)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    report["rerun"] = (
        "python scripts/qwen_adaptive_conversation_stage.py --output "
        f"{output}"
        + (f" --prior-report {prior_report}" if prior_report else ""))
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return report


def _evaluate_saved_learner(checkpoint: Path, root: Path,
                            train_summary: dict, replay: list[dict],
                            episode: dict):
    mappings = train_summary.get("mappings") or []
    mapping_attrs = mappings[0]["attrs"] if len(mappings) == 1 else {}
    alias = str(mapping_attrs.get("alias") or "glim")
    relation = str(mapping_attrs.get("relation_key") or "")
    expected = "7 guests." if relation == "capacity:guest" else (
        "3 doors." if relation == "count:door" else None)
    recorded_partner_turns = [row["partner_utterance"]
                              for row in episode["dialogue"]
                              if "partner_utterance" in row]

    def probe_order(source: Path, *, order: tuple[str, ...],
                    query: str = MIXED_QUERY, withdrawn: bool = False):
        clone = WorldAdapter.load(source)
        if withdrawn:
            for mapping in _nodes(clone, "GroundedDialogueRelationMapping"):
                clone.s.set_attr(mapping, "status", "withdrawn")
        for fact in order:
            clone.converse(fact, speaker="HeldOutEvaluator")
        answer = clone.converse(
            query, speech_act="question", speaker="HeldOutEvaluator")
        query_node = next((n for n in _nodes(clone, "Message")
                           if _attrs(clone, n).get("text") == query), None)
        plans = (list(clone.inner.neighbours(
            query_node, "has_dialogue_relation_answer"))
                 if query_node is not None else [])
        return {
            "inputs": [*order, query],
            "reply": answer,
            "outcome": _response_outcome(answer, _summary(clone)),
            "selected_plans": [_attrs(clone, p) for p in plans],
            "graph": _summary(clone),
        }

    no_teaching_path = root / f"{checkpoint.stem}-no-teaching.save"
    no_teaching = _boot(scheduler=True, learner=True)
    no_teaching.save(no_teaching_path)
    no_teaching_probe = probe_order(
        no_teaching_path, order=MIXED_FACTS,
        query=f"What is Zeta's {alias}?")
    no_teaching_path.unlink(missing_ok=True)

    disabled = _boot(scheduler=False, learner=True)
    replay_rows = []
    for row in episode["dialogue"]:
        if "partner_utterance" not in row:
            continue
        replay_rows.append({
            "partner_utterance": row["partner_utterance"],
            "original_adaptive_reply": row["jabberwock_reply"],
            "control_reply": disabled.converse(
                row["partner_utterance"], speaker="Qwen"),
        })
    disabled_replays = _idle(disabled, epochs=16)
    disabled_path = root / f"{checkpoint.stem}-consolidation-disabled.save"
    disabled.save(disabled_path)
    disabled_probe = probe_order(
        disabled_path, order=MIXED_FACTS,
        query=f"What is Zeta's {alias}?")
    disabled_path.unlink(missing_ok=True)

    heldout = {
        "training_relation": relation or None,
        "training_alias": alias,
        "expected_mixed_fact_answer": expected,
        "matrix": [],
        "paraphrases": [],
        "delayed_after_unrelated_turns": None,
        "unknown_alias_negative_control": None,
        "misleading_correction": None,
        "withdrawal_and_restoration_same_input": None,
        "qwen_free": True,
    }
    eval_queries = (
        MIXED_QUERY.replace("glim", alias),
        f"What's Zeta's {alias} again?",
        f"What does Zeta's {alias} mean?",
        f"After all that, what is Zeta's {alias} again?",
    )
    mixed_order_results = []
    for order_name, order in (
        ("guests_then_doors", MIXED_FACTS),
        ("doors_then_guests", tuple(reversed(MIXED_FACTS))),
    ):
        result = probe_order(checkpoint, order=order,
                             query=f"What is Zeta's {alias}?")
        result["order_name"] = order_name
        result["expected"] = expected
        mixed_order_results.append(result)
    heldout["matrix"] = mixed_order_results

    for query in eval_queries[1:]:
        result = probe_order(
            checkpoint, order=("Zeta holds seven guests.",), query=query)
        heldout["paraphrases"].append({"query": query, **result})

    delayed = WorldAdapter.load(checkpoint)
    delayed.converse("Zeta holds seven guests.", speaker="HeldOutEvaluator")
    unrelated = ["The trail is muddy after the rain.",
                 "We should bring a paper map."]
    unrelated_replies = [delayed.converse(
        text, speaker="HeldOutEvaluator") for text in unrelated]
    delayed_query = f"After all that, what is Zeta's {alias} again?"
    delayed_reply = delayed.converse(
        delayed_query, speech_act="question", speaker="HeldOutEvaluator")
    heldout["delayed_after_unrelated_turns"] = {
        "unrelated_turns": unrelated,
        "unrelated_replies": unrelated_replies,
        "query": delayed_query,
        "reply": delayed_reply,
        "graph": _summary(delayed),
    }

    unknown = probe_order(
        checkpoint, order=("Zeta holds seven guests.",),
        query=f"What is Zeta's {alias}unseen?")
    heldout["unknown_alias_negative_control"] = unknown

    correction = WorldAdapter.load(checkpoint)
    correction.converse("Zeta holds seven guests; that is its " + alias + ".",
                        speaker="HeldOutEvaluator")
    correction.converse(
        "Correction: Zeta holds nine guests; that is its " + alias + ".",
        speaker="HeldOutEvaluator")
    correction_query = f"What is Zeta's {alias}?"
    correction_reply = correction.converse(
        correction_query, speech_act="question", speaker="HeldOutEvaluator")
    heldout["misleading_correction"] = {
        "query": correction_query,
        "reply": correction_reply,
        "graph": _summary(correction),
    }

    withdrawal_order = MIXED_FACTS
    withdrawn = probe_order(
        checkpoint, order=withdrawal_order,
        query=f"What is Zeta's {alias}?", withdrawn=True)
    restored = probe_order(
        checkpoint, order=withdrawal_order,
        query=f"What is Zeta's {alias}?")
    heldout["withdrawal_and_restoration_same_input"] = {
        "withdrawn": withdrawn,
        "restored": restored,
        "identical_inputs": withdrawn["inputs"] == restored["inputs"],
    }

    order_success = expected is not None and all(
        row["reply"] == expected and len(row["selected_plans"]) == 1
        for row in mixed_order_results)
    paraphrase_success = expected is not None and all(
        row["reply"] == expected
        for row in heldout["paraphrases"])
    delayed_success = (expected is not None
                       and delayed_reply == expected)
    negative_alias_success = (
        unknown["outcome"] in {"useful_clarification", "error"}
        and not unknown["selected_plans"])
    correction_evidence = heldout["misleading_correction"]["graph"]["evidence"]
    correction_success = (
        _response_outcome(correction_reply, _summary(correction))
        in {"useful_clarification", "error"}
        and all(row["status"] == "disputed" for row in correction_evidence
                if row["entity_key"] == "zeta"))
    withdrawal_success = (
        heldout["withdrawal_and_restoration_same_input"]["identical_inputs"]
        and withdrawn["outcome"] in {"useful_clarification", "error"}
        and restored["reply"] == expected)
    heldout["checks"] = {
        "mixed_fact_order_follows_trained_meaning": order_success,
        "paraphrase_queries_transfer": paraphrase_success,
        "delayed_named_reference_after_unrelated_turns": delayed_success,
        "unknown_alias_rejected": negative_alias_success,
        "misleading_correction_remains_disputed": correction_success,
        "same_input_withdrawal_and_restoration": withdrawal_success,
    }
    outcome_probes = [*mixed_order_results, *heldout["paraphrases"],
                      unknown, withdrawn, restored]
    heldout["response_outcome_counts"] = {
        outcome: sum(1 for row in outcome_probes
                     if row.get("outcome") == outcome)
        for outcome in ("answer", "useful_clarification", "error", "other_nonanswer")
    }
    heldout["verdict"] = (
        "retained_transfer_pass" if all(heldout["checks"].values())
        else "partial_transfer_with_failed_checks")
    controls = {
        "no_teaching": no_teaching_probe,
        "consolidation_disabled": {
            "recorded_dialogue_replay": replay_rows,
            "disabled_scheduler_replays": disabled_replays,
            "held_out": disabled_probe,
        },
    }
    return controls, heldout


def _cost(*, dialogue: dict, total_calls: int, started: float,
          prior_cost: dict | None = None, prior_calls: int = 0,
          isolated_graphs: int = 21) -> dict:
    prior_cost = prior_cost or {}
    usage = [row.get("qwen_call", {}).get("usage", {})
             for row in dialogue.get("dialogue", [])]
    return {
        "wall_seconds": round(time.monotonic() - started, 3),
        "qwen_generations": total_calls,
        "qwen_prompt_tokens": int(prior_cost.get("qwen_prompt_tokens") or 0) + sum(
            row.get("prompt_tokens", 0) for row in usage),
        "qwen_completion_tokens": int(prior_cost.get("qwen_completion_tokens") or 0) + sum(
            row.get("completion_tokens", 0) for row in usage),
        "prior_qwen_generations": prior_calls,
        "total_qwen_generations_including_prior": total_calls,
        "prior_wall_seconds": float(prior_cost.get("wall_seconds") or 0.0),
        "qwen_connected": True,
        "isolated_graphs": isolated_graphs,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--prior-report", type=Path)
    parser.add_argument("--replay-only", action="store_true",
                        help="Replay a prior Qwen transcript locally without model calls")
    args = parser.parse_args()
    print(json.dumps(run(args.output, args.prior_report, args.replay_only),
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
