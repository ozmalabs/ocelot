"""Negotiate and retain one ordinary-English lexical lesson with Qwen."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

# Keep the native parser's lazily initialized Rayon pool within the per-worker
# process/thread budget, including the nested offline evaluator.
os.environ.setdefault("RAYON_NUM_THREADS", "1")

from domains.qwen_teacher import CALL_JOURNAL_ENV, QwenTeacher
from domains.language_world import LanguageWorld, teacher_stub
from scripts.qwen_offline_worker import deny_network
from substrate.world_adapter import WorldAdapter


OFFER = {
    "domain": "ordinary English semantics",
    "learner_state": "No verified English temporal-order vocabulary is recorded yet.",
    "objective": "Learn the meanings of before and after as temporal-order relations, and transfer them across sentence position and new event/time words.",
    "constraints": "Propose a compact reference-point rule and use only the two supplied training sentences. Do not describe subordinate clauses or main-clause event order in this first lexical lesson. Ocelot checks the semantic mapping against the scene times and may request one revision.",
}
HELD_OUT = [
    ("Before sunrise, Lena departed.", "earlier_than_reference"),
    ("After the concert, Ivo arrived.", "later_than_reference"),
    ("The parcel came before noon.", "earlier_than_reference"),
    ("We ate after the meeting.", "later_than_reference"),
    ("Before the storm, birds gathered.", "earlier_than_reference"),
    ("The train moved after midnight.", "later_than_reference"),
]
HELD_OUT_NEXT = [
    ("Before dawn, Kito slept.", "earlier_than_reference"),
    ("After the match, Dev returned.", "later_than_reference"),
    ("The owl called before sunrise.", "earlier_than_reference"),
    ("We met after the lecture.", "later_than_reference"),
    ("Before winter, the garden rested.", "earlier_than_reference"),
    ("The ferry left after breakfast.", "later_than_reference"),
]
TRAINING_SCENES = [
    {"sentence": "Nia left before dusk.", "event": "Nia left", "event_time": "08:00",
     "reference": "dusk", "reference_time": "19:00"},
    {"sentence": "Omar returned after breakfast.", "event": "Omar returned", "event_time": "10:00",
     "reference": "breakfast", "reference_time": "08:00"},
]


def held_out_for(cycle):
    return HELD_OUT if cycle % 2 == 0 else HELD_OUT_NEXT


def learner_offer(previous):
    offer = dict(OFFER)
    cycle = 0
    if previous is not None:
        adapter = WorldAdapter.load(previous)
        records = [adapter.s.node(node)["attrs"] for node in adapter.s.nodes("QwenLanguageRecord")
                   if adapter.s.node(node)["attrs"].get("domain") == "language"
                   and adapter.s.node(node)["attrs"].get("status") == "verified"]
        cycle = len(records)
        if records:
            latest = records[-1]
            offer["learner_state"] = (
                f"Ocelot retained the generalized before/after rule and independently "
                f"scored {latest.get('held_out_passed')}/{latest.get('held_out_total')} "
                f"on transfer cycle {latest.get('cycle', cycle - 1)}."
            )
            offer["objective"] = (
                "Build on the retained meanings of before and after; negotiate a short "
                "lesson and apply the rule to fresh ordinary sentences with changed "
                "event words and phrase positions."
            )
            offer["retained_rule"] = latest.get("rule") or (
                "before means earlier than a reference; after means later than a reference")
        else:
            attempts = [adapter.s.node(node)["attrs"] for node in adapter.s.nodes("QwenLanguageAttempt")
                        if adapter.s.node(node)["attrs"].get("domain") == "language"]
            if attempts:
                offer["learner_state"] = (
                    "Ocelot has no verified English before/after mapping. A prior Qwen "
                    "proposal reversed the reference and event roles, so it was not retained. "
                    "Teach only the reference-point relation."
                )
                offer["prior_failure"] = attempts[-1].get("failure_reason") or attempts[-1].get("outcome")
    offer["training_scenes"] = TRAINING_SCENES
    return offer, cycle


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def world(adapter):
    # Use the learner's retained substrate directly. WorldAdapter's
    # outbound-language producer intentionally owns a separate disposable
    # substrate, which cannot represent learned comprehension knowledge.
    return LanguageWorld(adapter.s._inner, [], teacher_stub, teacher_disabled=True)


def parse_order(adapter, sentence):
    parser = world(adapter)
    language, _key, shape = parser._identify(sentence, "en")
    return parser._parse_with_grounded(sentence, language, shape).get("temporal_order")


def evaluate(checkpoint, cycle=0):
    adapter = WorldAdapter.load(checkpoint)
    rows = [{"sentence": s, "expected": y, "actual": parse_order(adapter, s)}
            for s, y in held_out_for(cycle)]
    return {"domain": "language", "passed": sum(r["actual"] == r["expected"] for r in rows),
            "total": len(rows), "rows": rows,
            "success": all(r["actual"] == r["expected"] for r in rows)}


def offline_score(checkpoint, cycle, env):
    clean = dict(env)
    clean["OZMA_NO_LLM"] = "1"
    clean["RAYON_NUM_THREADS"] = "1"
    clean.pop("OCELOT_TEACHER", None)
    clean.pop(CALL_JOURNAL_ENV, None)
    result = subprocess.run(
        [sys.executable, "-m", "scripts.qwen_language_episode", "--evaluate", str(checkpoint),
         "--cycle", str(cycle)],
        capture_output=True, text=True, timeout=45, check=True, env=clean,
        preexec_fn=deny_network,
    )
    output = result.stdout.strip()
    try:
        score = json.loads(output)
    except json.JSONDecodeError:
        # Some native/runtime diagnostics may share captured stdout with the
        # evaluator's final JSON object. Recover only the known evaluator
        # schema; retain the raw bounded output in the error if no such object
        # exists, so infrastructure failure is distinguishable from a learner
        # miss.
        score = None
        decoder = json.JSONDecoder()
        for index, char in enumerate(output):
            if char != "{":
                continue
            try:
                candidate, _end = decoder.raw_decode(output[index:])
            except json.JSONDecodeError:
                continue
            if (isinstance(candidate, dict)
                    and candidate.get("domain") == "language"
                    and isinstance(candidate.get("passed"), int)
                    and isinstance(candidate.get("total"), int)
                    and isinstance(candidate.get("rows"), list)
                    and isinstance(candidate.get("success"), bool)):
                score = candidate
                break
        if score is None:
            raise RuntimeError(
                "Offline language evaluator returned no valid score object; "
                f"returncode={result.returncode}; stdout={result.stdout[-1200:]!r}; "
                f"stderr={result.stderr[-1200:]!r}"
            )
    if (not isinstance(score, dict) or score.get("domain") != "language"
            or not isinstance(score.get("passed"), int)
            or not isinstance(score.get("total"), int)
            or not isinstance(score.get("rows"), list)
            or not isinstance(score.get("success"), bool)):
        raise RuntimeError(f"Offline language evaluator returned an invalid score: {score!r}")
    return score


def response(teacher, offer, feedback=""):
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "rule": {"type": "string"},
            "before_relation": {"type": "string", "enum": ["earlier_than_reference", "later_than_reference"]},
            "after_relation": {"type": "string", "enum": ["earlier_than_reference", "later_than_reference"]},
            "examples": {"type": "array", "minItems": 2, "maxItems": 2,
                "items": {"type": "object", "additionalProperties": False,
                    "properties": {"sentence": {"type": "string", "enum": [row["sentence"] for row in TRAINING_SCENES]},
                                   "order": {"type": "string", "enum": ["before", "after"]}},
                    "required": ["sentence", "order"]}},
        },
        "required": ["rule", "before_relation", "after_relation", "examples"],
    }
    return teacher._lesson({"ocelot_offer": offer, "review_feedback": feedback}, schema,
        "Negotiate a useful English lesson with Ocelot. Select each word's semantic relation from the offered choices. Use both supplied training sentences exactly and label them. Explain only that before means the main event is earlier than its reference event or time, while after means the main event is later than its reference. Do not discuss subordinate clauses or main-clause event order. Ocelot independently checks your mapping and examples against the supplied event times.")


def episode(directory, previous=None):
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "receipt.json").exists():
        raise ValueError("Language episode already has a receipt")
    transcript = []
    offer, cycle = learner_offer(previous)
    teacher = QwenTeacher()
    feedback = ""
    accepted = None
    for _round in range(2):
        proposal = response(teacher, offer, feedback)
        transcript.append(proposal)
        rule_text = proposal.get("rule", "").lower()
        before_rule = re.search(r"\bbefore\b[^.;]{0,100}\bearlier\b", rule_text)
        after_rule = re.search(r"\bafter\b[^.;]{0,100}\blater\b", rule_text)
        valid = (proposal.get("before_relation") == "earlier_than_reference"
                 and proposal.get("after_relation") == "later_than_reference"
                 and before_rule is not None and after_rule is not None
                 and "reference" in rule_text
                 and not any(term in rule_text for term in
                             ("clause", "subordinate", "main clause")))
        example_rows = proposal.get("examples", [])
        valid = valid and len(example_rows) == 2
        if valid:
            seen = set()
            for row in example_rows:
                scene = next((item for item in TRAINING_SCENES
                              if item["sentence"] == row.get("sentence")), None)
                if scene is None:
                    valid = False
                    continue
                event_hour = int(scene["event_time"].split(":")[0])
                reference_hour = int(scene["reference_time"].split(":")[0])
                expected = "before" if event_hour < reference_hour else "after"
                if row.get("order") != expected:
                    valid = False
                seen.add(scene["sentence"])
            valid = valid and seen == {scene["sentence"] for scene in TRAINING_SCENES}
        if valid:
            accepted = proposal
            break
        feedback = ("Ocelot rejected this proposal against its independent scene-time check. Set before_relation to earlier_than_reference and after_relation to later_than_reference; explain the main event relative to its reference; use both exact supplied training sentences with their correct labels; omit subordinate-clause and main-clause event explanations. Revise once.")
    if accepted is None:
        adapter = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        attempt = adapter.s.add_node("QwenLanguageAttempt", {
            "domain": "language", "skill": "English temporal-order lexicon",
            "outcome": "no_agreement", "negotiation": json.dumps(transcript, ensure_ascii=False),
        })
        adapter.inner.add_edge_unchecked(adapter.agent, "has_qwen_language_attempt", attempt)
        checkpoint = directory / "episode.graph"
        adapter.save(checkpoint)
        receipt = {"domain": "language", "status": "language_no_agreement",
                   "skill": "English temporal-order lexicon", "checkpoint_sha256": sha(checkpoint),
                   "negotiation_rounds": len(transcript), "parent_sha256": sha(previous) if previous else None}
        (directory / "negotiation.json").write_text(json.dumps({"offer": offer, "transcript": transcript}, indent=2, ensure_ascii=False) + "\n")
        (directory / "receipt.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
        return receipt

    adapter = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
    parser = world(adapter)
    parser._add_lex_entry("en", "before", accepted["before_relation"], source="qwen_negotiated", semantic_role="temporal_order")
    parser._add_lex_entry("en", "after", accepted["after_relation"], source="qwen_negotiated", semantic_role="temporal_order")
    concepts = {"before": accepted["before_relation"], "after": accepted["after_relation"]}
    for row in accepted["examples"]:
        sentence, expected = row["sentence"], concepts[row["order"]]
        actual = parse_order(adapter, sentence)
        if actual != expected:
            raise RuntimeError(f"Ocelot rejected negotiated training example: {sentence}: {actual}")
    checkpoint = directory / "episode.graph"
    lesson = adapter.s.add_node("QwenLanguageLesson", {
        "domain": "language", "skill": "English temporal-order lexicon",
        "objective": offer["objective"], "rule": accepted["rule"],
        "before_meaning": accepted["before_relation"], "after_meaning": accepted["after_relation"],
        "training_sentences": json.dumps([(row["sentence"], row["order"]) for row in accepted["examples"]]),
        "negotiation": json.dumps(transcript, ensure_ascii=False),
    })
    adapter.inner.add_edge_unchecked(adapter.agent, "has_qwen_language_lesson", lesson)
    rule = adapter.s.add_node("QwenLanguageRule", {
        "domain": "language", "language": "en",
        "rule": "before means earlier than the reference event or time; after means later than the reference event or time",
        "before_concept": accepted["before_relation"],
        "after_concept": accepted["after_relation"],
        "source_lesson": "English temporal-order lexicon",
    })
    adapter.inner.add_edge_unchecked(lesson, "grounds_language_rule", rule)
    adapter.save(checkpoint)
    score = offline_score(checkpoint, cycle, os.environ)
    if score["success"]:
        retained = WorldAdapter.load(checkpoint)
        record = retained.s.add_node("QwenLanguageRecord", {
            "domain": "language", "status": "verified", "skill": "English temporal-order lexicon",
            "held_out_passed": score["passed"], "held_out_total": score["total"],
            "cycle": cycle, "rule": accepted["rule"],
            "lesson_rule": accepted["rule"], "evaluation": json.dumps(score),
        })
        retained.inner.add_edge_unchecked(retained.agent, "has_qwen_language_record", record)
        retained.save(checkpoint)
        status = "verified_language_learning"
    else:
        retained = WorldAdapter.load(checkpoint)
        attempt = retained.s.add_node("QwenLanguageAttempt", {
            "domain": "language", "skill": "English temporal-order lexicon",
            "outcome": "held_out_failed", "evaluation": json.dumps(score),
        })
        retained.inner.add_edge_unchecked(retained.agent, "has_qwen_language_attempt", attempt)
        retained.save(checkpoint)
        status = "language_held_out_failed"
    receipt = {"domain": "language", "status": status, "skill": "English temporal-order lexicon", "cycle": cycle,
               "retained_rule": accepted["rule"],
               "independent_evaluation": score, "negotiation_rounds": len(transcript),
               "checkpoint_sha256": sha(checkpoint),
               "parent_sha256": sha(previous) if previous else None}
    tmp = directory / "receipt.json.tmp"
    tmp.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n")
    os.replace(tmp, directory / "receipt.json")
    (directory / "negotiation.json").write_text(json.dumps({"offer": offer, "transcript": transcript}, indent=2, ensure_ascii=False) + "\n")
    return receipt


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--directory", type=Path)
    p.add_argument("--previous", type=Path)
    p.add_argument("--evaluate", type=Path)
    p.add_argument("--cycle", type=int, default=0)
    a = p.parse_args()
    if a.evaluate:
        print(json.dumps(evaluate(a.evaluate, a.cycle), ensure_ascii=False))
    elif a.directory:
        print(json.dumps(episode(a.directory, a.previous), ensure_ascii=False))
    else:
        p.error("--directory or --evaluate is required")


if __name__ == "__main__":
    main()
