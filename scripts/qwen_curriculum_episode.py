"""Negotiate, teach, independently score, and persist one curriculum lesson."""
import argparse
import hashlib
from math import factorial
from itertools import permutations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from domains import prog_synthesis
from domains.qwen_teacher import CALL_JOURNAL_ENV, QwenTeacher
from scripts.qwen_curriculum import STAGES, learner_offer, negotiate, stage_for_ordinal
from scripts.qwen_offline_worker import deny_network
from scripts.qwen_program_episode import evaluate, synthesize
from substrate.world_adapter import WorldAdapter


MAX_ROLE_BINDING_CANDIDATES = 120


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def held_out(stage):
    stage_info = stage_for_id(stage)
    if stage_info["base_stage"] == "stock_at_or_below_reorder_point":
        values = [(4, 5, True), (5, 5, True), (6, 5, False), (0, 0, True), (-2, 0, True)]
    elif stage_info["base_stage"] == "renamed_reorder_boundary_transfer":
        values = [(4, 5, True), (5, 5, True), (6, 5, False), (0, 0, True), (12, 9, False)]
    else:
        values = [(4, 5, False), (5, 5, False), (6, 5, True), (0, 0, False), (12, 9, True)]
    names = tuple(stage_info["input_names"])
    return [({names[0]: left, names[1]: right}, expected)
            for left, right, expected in values]


def stage_for_id(stage_id):
    base_id, cycle_text = stage_id.rsplit("#", 1)
    stage_index = next(index for index, item in enumerate(STAGES)
                       if item["stage"] == base_id)
    return stage_for_ordinal(int(cycle_text) * len(STAGES) + stage_index)


def record(adapter, kind, attrs):
    node = adapter.s.add_node(kind, attrs)
    adapter.inner.add_edge_unchecked(adapter.agent,
                                     "has_qwen_curriculum_record" if kind == "QwenCurriculumRecord"
                                     else "has_qwen_curriculum_attempt", node)
    return node


def retain_countered_teacher_claims(adapter, lesson, transcript):
    """Keep independently countered teacher claims with their evidence."""
    reviews = []
    for index, exchange in enumerate(transcript):
        decision = exchange.get("ocelot_decision", {})
        if decision.get("decision") != "counter":
            continue
        proposal = exchange.get("qwen_proposal", {})
        correction = next((later for later in transcript[index + 1:]
                           if later.get("ocelot_decision", {}).get("decision") == "accept"),
                          None)
        review = adapter.s.add_node("QwenTeacherClaimReview", {
            "status": "countered",
            "teacher_source": proposal.get("teacher_source"),
            "teacher_source_trust": proposal.get("teacher_source_trust"),
            "claim_kind": "curriculum_proposal",
            "claimed_proposal": json.dumps(proposal, sort_keys=True),
            "independent_review_method": "ocelot_curriculum_oracle",
            "review_decision": decision["decision"],
            "review_reason": decision.get("reason"),
            "counterexamples": json.dumps(
                decision.get("incorrect_rows", []), sort_keys=True),
            "countered_round": exchange.get("round"),
            "corrected_by_round": correction.get("round") if correction else None,
            "corrected_proposal": json.dumps(
                correction.get("qwen_proposal"), sort_keys=True) if correction else None,
            "correction_accepted": correction is not None,
        })
        adapter.inner.add_edge_unchecked(
            adapter.agent, "has_qwen_teacher_claim_review", review)
        adapter.inner.add_edge_unchecked(lesson, "has_teacher_claim_review", review)
        reviews.append(review)
    return reviews


def write_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as output:
        json.dump(value, output, indent=2, ensure_ascii=False)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())
    temporary.replace(path)


def evaluate_checkpoint(checkpoint, stage_id, goal_id):
    stage = stage_for_id(stage_id)
    adapter = WorldAdapter.load(checkpoint)
    goals = [goal for goal in adapter.s.nodes("Goal") if goal.value == goal_id]
    if len(goals) != 1:
        raise ValueError("Candidate checkpoint does not contain the expected program goal")
    result = prog_synthesis.read_goal(adapter.s, goals[0])
    score = evaluate(adapter.s, result, held_out(stage_id))
    return {"stage": stage_id, "goal": goal_id, "score": score,
            "passed": score["passed"] == score["total"]}


def independent_score(checkpoint, stage, goal_id, environment):
    env = dict(environment)
    env["OZMA_NO_LLM"] = "1"
    env.pop("OCELOT_TEACHER", None)
    env.pop(CALL_JOURNAL_ENV, None)
    result = subprocess.run(
        [sys.executable, "-m", "scripts.qwen_curriculum_episode", "--evaluate",
         str(checkpoint), stage, str(goal_id)],
        capture_output=True, text=True, check=True, timeout=30, env=env,
        preexec_fn=deny_network,
    )
    return json.loads(result.stdout)


def _rename_program_roles(value, role_bindings):
    """Mechanically rebind a retained program's named arguments.

    This is a candidate transducer, not a verdict: every rebased program still
    enters the ordinary native row evaluation and acceptance rules.
    """
    if isinstance(value, dict):
        result = {role_bindings.get(key, key): _rename_program_roles(item, role_bindings)
                  for key, item in value.items()}
        if (value.get("type") in {"Var", "ProgDefFnParam"}
                and value.get("name") in role_bindings):
            result["name"] = role_bindings[value["name"]]
        return result
    if isinstance(value, list):
        return [_rename_program_roles(item, role_bindings) for item in value]
    return value


def _normalize_boolean_complements(value):
    """Normalize boolean arithmetic negation and cancel double negation."""
    if isinstance(value, list):
        normalized = []
        removed = 0
        for item in value:
            item, count = _normalize_boolean_complements(item)
            normalized.append(item)
            removed += count
        return normalized, removed
    if not isinstance(value, dict):
        return value, 0
    normalized = {}
    removed = 0
    for key, item in value.items():
        item, count = _normalize_boolean_complements(item)
        normalized[key] = item
        removed += count
    left = normalized.get("a")
    right = normalized.get("b")
    if normalized.get("type") == "Not":
        argument = normalized.get("arg")
        if isinstance(argument, dict) and argument.get("type") == "Not":
            return argument.get("arg"), removed + 1
    if (normalized.get("type") == "Minus"
            and isinstance(left, dict) and left.get("type") == "Lit"
            and left.get("value") == 1
            and isinstance(right, dict)
            and right.get("type") in {"Gt", "Lt", "Eq", "Not"}):
        if right.get("type") == "Not":
            return right.get("arg"), removed + 1
        return {"type": "Not", "arg": right}, removed + 1
    return normalized, removed


def _complement_boolean_program(program, *, return_simplifications=False):
    """Complement a boolean result using typed negation and normalization."""
    result = json.loads(json.dumps(program))
    returns = []
    pending = [result]
    while pending:
        term = pending.pop()
        if isinstance(term, dict):
            if term.get("type") == "ProgReturn":
                returns.append(term)
            pending.extend(term.values())
        elif isinstance(term, list):
            pending.extend(term)
    if len(returns) != 1 or "value" not in returns[0]:
        raise ValueError("Boolean complement requires exactly one explicit return")
    value, removed_before = _normalize_boolean_complements(returns[0]["value"])
    complemented = {
        "type": "Minus", "a": {"type": "Lit", "value": 1},
        "b": value,
    }
    returns[0]["value"], removed_after = _normalize_boolean_complements(complemented)
    if return_simplifications:
        return result, removed_before + removed_after
    return result


def _declared_role_bindings(source_stage, target_stage):
    source_roles = source_stage["input_names"]
    target_roles = target_stage["input_names"]
    if (len(source_roles) != len(target_roles)
            or len(set(source_roles)) != len(source_roles)
            or len(set(target_roles)) != len(target_roles)
            or not all(isinstance(role, str) and role for role in source_roles + target_roles)):
        raise ValueError("Source and target tasks do not admit one-to-one role bindings")
    return dict(zip(source_roles, target_roles))


def _infer_role_bindings(source_ir, source_roles, target_roles, target_rows, substrate,
                         *, allow_boolean_complement=False):
    """Infer a unique role map and supported result revision on target evidence.

    Target argument names only define the variables available to bind. Their
    meanings are selected by the observed input/output examples, not by their
    position in a stage declaration. Ambiguous or unsupported maps abstain.
    """
    if (len(source_roles) != len(target_roles) or not target_rows
            or len(set(source_roles)) != len(source_roles)
            or len(set(target_roles)) != len(target_roles)):
        raise ValueError("Role transfer needs distinct, equally sized roles and target evidence")
    operators = ("identity", "boolean_complement") if allow_boolean_complement else (
        "identity",
    )
    candidate_count = factorial(len(source_roles)) * len(operators)
    if candidate_count > MAX_ROLE_BINDING_CANDIDATES:
        raise ValueError(
            f"Role transfer needs {candidate_count} mappings; limit is "
            f"{MAX_ROLE_BINDING_CANDIDATES}, abstaining")
    matches = []
    for ordered_target_roles in permutations(target_roles):
        binding = dict(zip(source_roles, ordered_target_roles))
        for operator in operators:
            candidate_ir = _rename_program_roles(source_ir, binding)
            if operator == "boolean_complement":
                try:
                    candidate_ir = _complement_boolean_program(candidate_ir)
                except ValueError:
                    continue
            passed = True
            for inputs, expected in target_rows:
                try:
                    outcome = substrate._inner.evaluate(
                        {"type": "ProgEval", "prog": candidate_ir,
                         "env": {"type": "Var", "name": "inputs"},
                         "oracles": None, "fuel": 1000, "field": ""},
                        {"inputs": inputs})
                except Exception:
                    passed = False
                    break
                if (outcome.get("halted") is not True or outcome.get("trap") is not None
                        or outcome.get("result") != expected):
                    passed = False
                    break
            if passed:
                matches.append((binding, operator))
    if len(matches) != 1:
        raise ValueError(f"Target evidence supports {len(matches)} unique role bindings; abstaining")
    binding, operator = matches[0]
    return binding, operator, candidate_count


def _synthesize_from_retained_program(specification, rows, previous,
                                      source_stage_id, target_stage_id,
                                      target_evidence_rows=None):
    """Offer one explicitly selected retained program to a new native goal.

    The source-stage choice is an experimental intervention supplied by the
    caller. The graph records its exact source and role mapping; native
    synthesis rules evaluate the candidate and decide whether it is accepted.
    """
    from domains import prog_synthesis

    adapter = WorldAdapter.load(previous)
    substrate, agent = adapter.s, adapter.agent
    source_stage = stage_for_id(source_stage_id)
    target_stage = stage_for_id(target_stage_id)
    source_records = [record for record in substrate.nodes("QwenCurriculumRecord")
                      if substrate.node(record)["attrs"].get("stage") == source_stage_id
                      and substrate.node(record)["attrs"].get("status") == "verified"]
    if len(source_records) != 1:
        raise ValueError("Reuse requires exactly one verified source lesson record")
    source_record = source_records[0]
    source_programs = substrate.neighbours(source_record, "retains_program")
    if len(source_programs) != 1:
        raise ValueError("Verified source lesson must retain exactly one program")
    source_program = source_programs[0]
    source_attrs = substrate.node(source_program)["attrs"]
    source_ir = json.loads(source_attrs["program"])
    source_goal_id = substrate.node(source_record)["attrs"].get("goal_id")
    source_goals = [goal for goal in substrate.nodes("Goal")
                    if goal.value == source_goal_id]
    if len(source_goals) != 1:
        raise ValueError("Source lesson must resolve to exactly one synthesis goal")
    source_messages = substrate.neighbours(source_goals[0], "about_message")
    if len(source_messages) != 1:
        raise ValueError("Source synthesis goal must link exactly one observed request")
    source_observations = substrate.neighbours(source_messages[0], "has_example")
    if not source_observations:
        raise ValueError("Source procedure has no retained training observations")
    source_lessons = substrate.neighbours(source_record, "learned_from_curriculum_lesson")
    if len(source_lessons) != 1:
        raise ValueError("Source procedure must resolve to exactly one retained lesson")
    source_training_rows = json.loads(
        substrate.node(source_lessons[0])["attrs"]["training_rows"])
    source_is_boolean = bool(source_training_rows) and all(
        type(row.get("expected") if isinstance(row, dict) else row[1]) is bool
        for row in source_training_rows)
    binding_rows = rows if target_evidence_rows is None else target_evidence_rows
    source_params = set()
    pending = [source_ir]
    while pending:
        term = pending.pop()
        if isinstance(term, dict):
            if term.get("type") == "ProgDefFnParam":
                source_params.add(term.get("name"))
            pending.extend(term.values())
        elif isinstance(term, list):
            pending.extend(term)
    if source_params != set(source_stage["input_names"]):
        raise ValueError("Retained program parameters do not match source task roles")
    prog_synthesis.ensure_program_synthesis(
        substrate, substrate._inner, agent, load_bigrams=False)
    message = prog_synthesis.ingest_spec(
        substrate, agent, specification, rows)
    # Let the native rules materialize and initialize the new Goal. The
    # experimental source candidate is attached only after that graph exists.
    substrate._inner.run_rules(400000)
    goals = substrate.in_neighbours(message, "about_message")
    if len(goals) != 1:
        raise RuntimeError("New synthesis request did not create exactly one goal")
    goal = goals[0]
    try:
        role_bindings, revision_operator, role_search_count = _infer_role_bindings(
            source_ir, source_stage["input_names"], target_stage["input_names"],
            binding_rows, substrate, allow_boolean_complement=source_is_boolean)
    except ValueError as error:
        candidate = substrate.add_node("ProgramReuseCandidate", {
            "candidate_id": f"reuse:{source_stage_id}->{target_stage_id}",
            "status": "target_role_binding_rejected",
            "source_stage_id": source_stage_id,
            "target_stage_id": target_stage_id,
            "source_program_id": str(source_program),
            "source_record_id": str(source_record),
            "source_goal_id": source_goal_id,
            "source_observation_count": len(source_observations),
            "role_bindings": "{}",
            "role_binding_evidence": "target_examples_not_uniquely_explained",
            "role_binding_target_example_count": len(binding_rows),
            "role_binding_candidate_count": factorial(len(source_stage["input_names"])) *
            (2 if source_is_boolean else 1),
            "rejection_reason": str(error),
            "selection_authority": "explicit_experimental_intervention",
            "verdict_authority": "target_evidence_role_binding_gate",
        })
        substrate.add_edge_unchecked(agent, "has_program_reuse_candidate", candidate)
        substrate.add_edge_unchecked(candidate, "derived_from_program", source_program)
        substrate.add_edge_unchecked(candidate, "uses_source_lesson_record", source_record)
        for observation in source_observations:
            substrate.add_edge_unchecked(candidate, "uses_source_observation", observation)
        substrate.add_edge_unchecked(candidate, "targets_goal", goal)
        substrate.add_edge_unchecked(goal, "has_program_reuse_candidate", candidate)
        return adapter, {
            "status": "rejected", "enumerate": {}, "attempts": 0.0,
            "counterexamples": [{"failure": str(error),
                                 "evidence": "target_role_binding"}],
        }, candidate
    candidate_ir = _rename_program_roles(source_ir, role_bindings)
    revision_simplification_count = 0
    if revision_operator == "boolean_complement":
        candidate_ir, revision_simplification_count = _complement_boolean_program(
            candidate_ir, return_simplifications=True)
    candidate = substrate.add_node("ProgramReuseCandidate", {
        "candidate_id": f"reuse:{source_stage_id}->{target_stage_id}",
        "status": "offered_to_native_evaluator",
        "source_stage_id": source_stage_id,
        "target_stage_id": target_stage_id,
        "source_program_id": str(source_program),
        "source_record_id": str(source_record),
        "source_goal_id": source_goal_id,
        "source_observation_count": len(source_observations),
        "role_bindings": json.dumps(role_bindings, sort_keys=True),
        "role_binding_evidence": "unique_native_execution_match_on_target_examples",
        "role_binding_target_example_count": len(binding_rows),
        "role_binding_candidate_count": role_search_count,
        "revision_operator": revision_operator,
        "revision_simplification_count": revision_simplification_count,
        "candidate_ir": json.dumps(candidate_ir, sort_keys=True),
        "selection_authority": "explicit_experimental_intervention",
        "verdict_authority": "native_program_synthesis_rules",
    })
    substrate.add_edge_unchecked(agent, "has_program_reuse_candidate", candidate)
    substrate.add_edge_unchecked(candidate, "derived_from_program", source_program)
    substrate.add_edge_unchecked(candidate, "uses_source_lesson_record", source_record)
    for observation in source_observations:
        substrate.add_edge_unchecked(candidate, "uses_source_observation", observation)
    substrate.add_edge_unchecked(candidate, "targets_goal", goal)
    substrate.add_edge_unchecked(goal, "has_program_reuse_candidate", candidate)
    for row in substrate.neighbours(message, "has_example"):
        substrate.add_edge_unchecked(candidate, "evaluated_against_example", row)

    # Enter the same reflected execution and native verdict path as generated
    # programs. This explicitly intervened treatment arm does not claim that
    # Jabberwock selected the source procedure autonomously.
    substrate.set_attr(goal, "ps_attempts", 1.0)
    substrate.set_attr(goal, "ps_ir", json.dumps(candidate_ir))
    substrate.set_attr(goal, "ps_ir_built", 1.0)
    substrate.set_attr(goal, "ps_procedure_reuse_candidate_id",
                       substrate.node(candidate)["attrs"]["candidate_id"])
    substrate.set_attr(goal, "status", "eval_pending")
    prog_synthesis.pump(substrate, agent)
    result = prog_synthesis.read_goal(substrate, goal)
    substrate.set_attr(candidate, "status", "native_accepted"
                       if result["status"] == "accepted" else "native_rejected")
    return adapter, result, candidate


def _retained_example_rows(previous, source_stage_id, target_stage_id):
    """Expose the source lesson's same rows under the declared target roles."""
    source_stage = stage_for_id(source_stage_id)
    target_stage = stage_for_id(target_stage_id)
    adapter = WorldAdapter.load(previous)
    records = [record for record in adapter.s.nodes("QwenCurriculumRecord")
               if adapter.s.node(record)["attrs"].get("stage") == source_stage_id]
    if len(records) != 1:
        raise ValueError("Example control requires exactly one source lesson record")
    lessons = adapter.inner.neighbours(records[0], "learned_from_curriculum_lesson")
    if len(lessons) != 1:
        raise ValueError("Source record must link exactly one retained lesson")
    lesson_attrs = adapter.s.node(lessons[0])["attrs"]
    source_rows = json.loads(lesson_attrs["training_rows"])
    role_bindings = _declared_role_bindings(source_stage, target_stage)
    return [(_rename_program_roles(inputs, role_bindings), expected)
            for inputs, expected in source_rows]


def episode(directory, previous=None, lineage_parent_sha256=None, *,
            reuse_source_stage_id=None, source_example_stage_id=None):
    directory.mkdir(parents=True, exist_ok=True)
    checkpoint = directory / "episode.graph"
    if checkpoint.exists():
        raise ValueError("Episode checkpoint already exists")
    offer = learner_offer(previous)
    negotiation = negotiate(offer)
    write_json(directory / "negotiation.json", {"offer": offer, **negotiation})
    if negotiation["status"] == "curriculum_complete":
        if previous is None:
            base = WorldAdapter(seeds=())
            base.save(checkpoint)
        else:
            shutil.copyfile(previous, checkpoint)
        result = {"status": "curriculum_complete",
                  "checkpoint_sha256": digest(checkpoint),
                  "parent_sha256": lineage_parent_sha256}
        write_json(directory / "receipt.json", result)
        return result
    if negotiation["status"] != "accepted":
        base = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        attempt = record(base, "QwenCurriculumAttempt", {
            "stage": (offer.get("task") or {}).get("stage", "none"),
            "outcome": negotiation["status"], "rounds": len(negotiation["transcript"]),
            "transcript_sha256": digest(directory / "negotiation.json"),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
        })
        retain_countered_teacher_claims(base, attempt, negotiation["transcript"])
        base.save(checkpoint)
        result = {"status": negotiation["status"], "checkpoint_sha256": digest(checkpoint),
                  "parent_sha256": lineage_parent_sha256}
        write_json(directory / "receipt.json", result)
        return result

    contract = negotiation["contract"]
    stage = contract["stage"]
    rows = [(row["inputs"], row["expected"]) for row in contract["training_rows"]]
    if source_example_stage_id is not None:
        if previous is None:
            raise ValueError("Source examples require their retained checkpoint")
        rows.extend(_retained_example_rows(previous, source_example_stage_id, stage))
    prior_llm = os.environ.get("OZMA_NO_LLM")
    os.environ["OZMA_NO_LLM"] = "1"
    try:
        reuse_candidate = None
        if reuse_source_stage_id is None:
            adapter, result = synthesize(contract["specification"], rows, previous)
        else:
            if previous is None:
                raise ValueError("Procedure reuse requires a retained source checkpoint")
            adapter, result, reuse_candidate = _synthesize_from_retained_program(
                contract["specification"], rows, previous, reuse_source_stage_id,
                stage, [(row["inputs"], row["expected"])
                        for row in contract["training_rows"]])
    finally:
        if prior_llm is None:
            os.environ.pop("OZMA_NO_LLM", None)
        else:
            os.environ["OZMA_NO_LLM"] = prior_llm
    if result["status"] != "accepted":
        # Preserve graph-owned rejection evidence for an offered procedure;
        # reloading the parent here would erase the candidate, counterexamples
        # and decision provenance that explain why transfer was refused.
        base = (adapter if reuse_candidate is not None else
                WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous))
        attempt = record(base, "QwenCurriculumAttempt", {
            "stage": stage, "skill": contract["skill"],
            "outcome": "procedure_candidate_rejected"
            if reuse_candidate is not None else "program_not_synthesized",
            "approach": contract["approach"],
            "training_rows": json.dumps(rows, sort_keys=True),
            "transcript_sha256": digest(directory / "negotiation.json"),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
            "reuse_candidate_id": base.s.node(reuse_candidate)["attrs"].get(
                "candidate_id") if reuse_candidate is not None else None,
            "native_goal_status": result["status"]
            if reuse_candidate is not None else None,
            "native_counterexamples": json.dumps(result.get("counterexamples", []),
                                                  sort_keys=True)
            if reuse_candidate is not None else None,
        })
        retain_countered_teacher_claims(base, attempt, negotiation["transcript"])
        base.save(checkpoint)
        receipt = {"status": "procedure_candidate_rejected"
                   if reuse_candidate is not None else "program_not_synthesized",
                   "stage": stage,
                   "synthesis_status": result["status"], "checkpoint_sha256": digest(checkpoint),
                   "parent_sha256": lineage_parent_sha256,
                   "work": {
                       "teacher_proposal_rounds": len(negotiation["transcript"]),
                       "teacher_training_rows": len(contract["training_rows"]),
                       "additional_source_example_rows": len(rows) -
                       len(contract["training_rows"]),
                       "enumerator_candidates_tested": float(
                           result.get("enumerate", {}).get("tested") or 0.0),
                       "synthesis_attempts": float(result.get("attempts") or 0.0),
                       "explicit_procedure_source_selection": int(
                           reuse_source_stage_id is not None),
                       "explicit_source_example_selection": int(
                           source_example_stage_id is not None),
                       "role_binding_candidates_tested": float(
                           base.s.node(reuse_candidate)["attrs"].get(
                               "role_binding_candidate_count", 0.0)
                           if reuse_candidate is not None else 0.0),
                       "revision_operator": base.s.node(reuse_candidate)["attrs"].get(
                           "revision_operator") if reuse_candidate is not None else None,
                       "revision_simplification_count": float(
                           base.s.node(reuse_candidate)["attrs"].get(
                               "revision_simplification_count", 0.0)
                           if reuse_candidate is not None else 0.0),
                   }}
        write_json(directory / "receipt.json", receipt)
        return receipt

    candidate = directory / "candidate.graph"
    adapter.save(candidate)
    score = independent_score(candidate, stage, result["goal"].value, os.environ)
    if score["passed"]:
        learned = WorldAdapter.load(candidate)
        lesson = record(learned, "QwenCurriculumLesson", {
            "stage": stage, "skill": contract["skill"],
            "objective": contract["objective"], "approach": contract["approach"],
            "predicted_misconception": contract["predicted_misconception"],
            "training_rows": json.dumps(rows, sort_keys=True),
            "evaluator": contract["evaluator"],
            "learning_route": "retained_procedure_candidate"
            if reuse_candidate is not None else "ordinary_synthesis",
            "source_example_stage_id": source_example_stage_id,
        })
        retain_countered_teacher_claims(learned, lesson, negotiation["transcript"])
        learned_record = record(learned, "QwenCurriculumRecord", {
            "status": "verified", "stage": stage, "skill": contract["skill"],
            "evaluator": contract["evaluator"], "goal_id": result["goal"].value,
            "held_out_passed": score["score"]["passed"],
            "held_out_total": score["score"]["total"],
            "lesson_sha256": digest(directory / "negotiation.json"),
            "parent_checkpoint_sha256": digest(previous) if previous else "fresh",
        })
        learned.inner.add_edge_unchecked(learned_record, "learned_from_curriculum_lesson", lesson)
        if reuse_candidate is not None:
            candidates = [node for node in learned.s.nodes("ProgramReuseCandidate")
                          if learned.s.node(node)["attrs"].get("candidate_id") ==
                          adapter.s.node(reuse_candidate)["attrs"].get("candidate_id")]
            if len(candidates) != 1:
                raise RuntimeError("Accepted reuse candidate was not retained")
            learned.inner.add_edge_unchecked(
                learned_record, "learned_with_program_reuse_candidate", candidates[0])
        goals = [goal for goal in learned.s.nodes("Goal") if goal.value == result["goal"].value]
        if len(goals) != 1:
            raise RuntimeError("Verified program goal disappeared before knowledge adoption")
        programs = list(learned.s.neighbours(goals[0], "accepted_program"))
        if len(programs) != 1:
            raise RuntimeError("Verified program artifact is not attached to its goal")
        learned.inner.add_edge_unchecked(learned_record, "retains_program", programs[0])
        learned.save(checkpoint)
        status = "verified_learning"
    else:
        base = WorldAdapter(seeds=()) if previous is None else WorldAdapter.load(previous)
        attempt = record(base, "QwenCurriculumAttempt", {
            "stage": stage, "skill": contract["skill"], "outcome": "held_out_failed",
            "approach": contract["approach"],
            "failure_reason": f"Held-out score {score['score']['passed']}/{score['score']['total']}",
            "lesson_sha256": digest(directory / "negotiation.json"),
            "negotiation_transcript": json.dumps(negotiation["transcript"], ensure_ascii=False),
            "training_rows": json.dumps(rows, sort_keys=True),
        })
        retain_countered_teacher_claims(base, attempt, negotiation["transcript"])
        base.save(checkpoint)
        status = "held_out_failed"
    receipt = {
        "status": status, "stage": stage, "skill": contract["skill"],
        "goal_id": result["goal"].value, "independent_evaluation": score,
        "training_row_count": len(rows), "negotiation_rounds": len(negotiation["transcript"]),
        "checkpoint_sha256": digest(checkpoint),
        "parent_sha256": lineage_parent_sha256,
        "parent_checkpoint_sha256": digest(previous) if previous else None,
        "candidate_checkpoint_sha256": digest(candidate),
        "work": {
            "teacher_proposal_rounds": len(negotiation["transcript"]),
            "teacher_training_rows": len(contract["training_rows"]),
            "additional_source_example_rows": len(rows) -
            len(contract["training_rows"]),
            "enumerator_candidates_tested": float(
                result.get("enumerate", {}).get("tested") or 0.0),
            "synthesis_attempts": float(result.get("attempts") or 0.0),
            "explicit_procedure_source_selection": int(
                reuse_source_stage_id is not None),
            "explicit_source_example_selection": int(
                source_example_stage_id is not None),
            "role_binding_candidates_tested": float(
                adapter.s.node(reuse_candidate)["attrs"].get(
                    "role_binding_candidate_count", 0.0)
                if reuse_candidate is not None else 0.0),
            "revision_operator": adapter.s.node(reuse_candidate)["attrs"].get(
                "revision_operator") if reuse_candidate is not None else None,
            "revision_simplification_count": float(
                adapter.s.node(reuse_candidate)["attrs"].get(
                    "revision_simplification_count", 0.0)
                if reuse_candidate is not None else 0.0),
        },
    }
    write_json(directory / "receipt.json", receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--parent-sha256")
    parser.add_argument("--evaluate", nargs=3, metavar=("CHECKPOINT", "STAGE", "GOAL"))
    args = parser.parse_args()
    if args.evaluate:
        print(json.dumps(evaluate_checkpoint(Path(args.evaluate[0]), args.evaluate[1],
                                             int(args.evaluate[2]))))
        return
    if args.directory is None:
        parser.error("--directory is required")
    result = episode(args.directory, args.previous, args.parent_sha256)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
