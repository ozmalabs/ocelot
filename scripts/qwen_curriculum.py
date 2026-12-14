"""Negotiate a practical programming lesson from Ocelot's retained state."""
import json
import sys
from pathlib import Path

from domains.qwen_teacher import QwenTeacher


MAX_ROUNDS = 2
STAGES = (
    {
        "stage": "stock_at_or_below_reorder_point",
        "skill": "programming.stock_reorder_boundary",
        "evaluator": "stock_reorder_boundary_v1",
        "objective": "Decide whether stock is at or below the reorder point.",
        "specification": (
            "write a function needs_restock that returns true when stock is less than "
            "or equal to reorder_at otherwise false"
        ),
        "input_names": ["stock", "reorder_at"],
        "boundary": ["stock", "reorder_at"],
    },
    {
        "stage": "renamed_reorder_boundary_transfer",
        "skill": "programming.reorder_boundary_transfer",
        "evaluator": "renamed_reorder_boundary_v1",
        "objective": "Transfer the inclusive reorder rule to a new function and argument vocabulary.",
        "specification": (
            "write a function should_reorder that returns true when available is less "
            "than or equal to minimum otherwise false"
        ),
        "input_names": ["available", "minimum"],
        "boundary": ["available", "minimum"],
    },
    {
        "stage": "strictly_above_limit",
        "skill": "programming.strict_limit_comparison",
        "evaluator": "strict_limit_comparison_v1",
        "objective": "Distinguish strictly above a limit from equal to the limit.",
        "specification": (
            "write a function exceeds_limit that returns true when usage is more than "
            "limit otherwise false"
        ),
        "input_names": ["usage", "limit"],
        "boundary": ["usage", "limit"],
    },
)
VARIANTS = (
    None,
    (("on_hand", "restock_level"), ("quantity", "threshold"),
     ("request_rate", "quota")),
    (("units_available", "reorder_trigger"), ("inventory", "minimum_units"),
     ("current_usage", "upper_limit")),
)


def stage_for_ordinal(ordinal):
    base_index = ordinal % len(STAGES)
    cycle = ordinal // len(STAGES)
    base = STAGES[base_index]
    names = base["input_names"] if cycle == 0 else VARIANTS[1 + (cycle - 1) % (len(VARIANTS) - 1)][base_index]
    left, right = names
    if base_index == 0:
        function = "needs_restock" if cycle == 0 else "should_place_restock_order"
        condition = f"{left} is less than or equal to {right}"
    elif base_index == 1:
        function = "should_reorder" if cycle == 0 else "is_restock_needed"
        condition = f"{left} is less than or equal to {right}"
    else:
        function = "exceeds_limit" if cycle == 0 else "is_usage_over_limit"
        condition = f"{left} is more than {right}"
    return {
        **base, "base_stage": base["stage"],
        "stage": f"{base['stage']}#{cycle}", "cycle": cycle,
        "input_names": list(names), "boundary": list(names),
        "specification": f"write a function {function} that returns true when {condition} otherwise false",
    }


def base_stage(stage_id):
    return stage_id.split("#", 1)[0]


def _nodes(checkpoint):
    if checkpoint is None:
        return []
    return json.loads(checkpoint.read_text())["graph"]["nodes"]


def _open_graph_offer(nodes):
    """Read a curriculum offer authored on an open learner graph node.

    The old verified-record ordinal is historical accounting, not a need
    signal. Only an existing graph-owned Goal, Concern, or TeacherRequest can
    admit new work, and it must carry an explicit offer using a registered
    independent evaluator.
    """
    allowed = {
        "Goal": {"active", "open", "pending", "unresolved"},
        "SelfConcern": {"noted", "promoted"},
        "StandingConcern": {"promoted", "active", "open"},
        "TeacherRequest": {"requested"},
    }
    by_skill = {stage["skill"]: stage for stage in STAGES}
    for node in nodes:
        kind = node.get("type")
        attrs = node.get("attrs", {})
        if kind not in allowed or attrs.get("status") not in allowed[kind]:
            continue
        raw = attrs.get("qwen_curriculum_offer")
        if not isinstance(raw, dict):
            continue
        skill = raw.get("skill")
        reason = raw.get("reason")
        task = raw.get("task")
        evaluator = raw.get("evaluator")
        stage = by_skill.get(skill)
        if (stage is None or evaluator != stage["evaluator"]
                or not isinstance(reason, str) or not reason.strip()
                or not isinstance(task, dict)):
            continue
        required = {"stage", "base_stage", "cycle", "objective", "specification",
                    "input_names", "boundary"}
        if not required.issubset(task) or task.get("base_stage") != stage["stage"]:
            continue
        # Native checkpoint JSON tags lists. Decode only the two declared
        # list fields, then validate them exactly as plain JSON offers.
        task = dict(task)
        for field in ("input_names", "boundary"):
            value = task[field]
            if isinstance(value, dict) and set(value) == {"__list__"}:
                task[field] = value["__list__"]
        if (not isinstance(task.get("input_names"), list)
                or len(task["input_names"]) != 2
                or not all(isinstance(name, str) and name for name in task["input_names"])
                or task.get("boundary") != task["input_names"]
                or not isinstance(task.get("specification"), str)
                or not task["specification"].strip()):
            continue
        return {"node": node, "skill": skill, "reason": reason.strip(),
                "task": task, "evaluator": evaluator}
    return None


def learner_offer(checkpoint):
    """Build an offer only when the learner graph contains an open need."""
    nodes = _nodes(checkpoint)
    selected = _open_graph_offer(nodes)
    if selected is None:
        return {
            "learner": "Jabberwock", "needs": [], "task": None,
            "retained_skills": [], "prior_lessons": [], "prior_attempts": [],
            "selection": "idle_no_graph_owned_curriculum_offer",
        }
    return {
        "learner": "Jabberwock",
        "needs": [{"skill": selected["skill"], "reason": selected["reason"],
                   "priority": 1, "source_node": selected["node"].get("id")}],
        "task": selected["task"],
        "evaluators": {selected["skill"]: selected["evaluator"]},
        "limits": {"negotiation_rounds": MAX_ROUNDS, "training_rows": 6},
    }


def _oracle(stage, row):
    values = row["inputs"]
    left, right = stage["boundary"]
    if stage.get("base_stage", base_stage(stage["stage"])) == "strictly_above_limit":
        return values[left] > values[right]
    return values[left] <= values[right]


def review(proposal, offer):
    """Ocelot independently checks need alignment, exercise rows and evaluator."""
    need = next((item for item in offer.get("needs", [])
                 if item.get("skill") == proposal["skill"]), None)
    if need is None:
        return None, {"decision": "counter", "reason": "That skill is outside Ocelot's current needs.",
                      "allowed_skills": [item["skill"] for item in offer.get("needs", [])]}
    task = offer["task"]
    base = next(item for item in STAGES if item["skill"] == proposal["skill"])
    stage = {**base, **task, "base_stage": task.get("base_stage", base["stage"])}
    expected_evaluator = offer["evaluators"].get(stage["skill"])
    if proposal["evaluator"] != expected_evaluator:
        return None, {"decision": "counter", "reason": "Use the evaluator Ocelot offered.",
                      "evaluator": expected_evaluator}
    rows = proposal["training_rows"]
    names = set(stage["input_names"])
    if len({json.dumps(row["inputs"], sort_keys=True) for row in rows}) < 3:
        return None, {"decision": "counter", "reason": "Provide at least three distinct examples."}
    incorrect = []
    for index, row in enumerate(rows, 1):
        if (set(row["inputs"]) != names or type(row["expected"]) is not bool
                or any(type(value) is not int for value in row["inputs"].values())):
            incorrect.append({"row": index, "problem": "malformed or unexpected input fields"})
        elif row["expected"] != _oracle(stage, row):
            incorrect.append({"row": index, "inputs": row["inputs"],
                              "proposed": row["expected"],
                              "oracle": _oracle(stage, row)})
    if incorrect:
        return None, {"decision": "counter",
                      "reason": "Correct these specific example labels using the oracle results.",
                      "incorrect_rows": incorrect}
    left, right = stage["boundary"]
    if not any(row["inputs"][left] == row["inputs"][right] for row in rows):
        return None, {"decision": "counter", "reason": "Include an equality case so Ocelot can learn the boundary."}
    if {row["expected"] for row in rows} != {True, False}:
        return None, {"decision": "counter", "reason": "Include examples with both true and false outcomes."}
    if not (any(row["inputs"][left] < row["inputs"][right] for row in rows)
            and any(row["inputs"][left] > row["inputs"][right] for row in rows)):
        return None, {"decision": "counter", "reason": "Include examples on both sides of the boundary."}
    contract = {
        "stage": stage["stage"], "skill": stage["skill"],
        "objective": proposal["objective"], "approach": proposal["approach"],
        "training_rows": rows,
        "predicted_misconception": proposal["predicted_misconception"],
        "evaluator": expected_evaluator,
        "specification": stage["specification"],
        "limits": offer.get("limits", {}),
    }
    return contract, {"decision": "accept", "reason": "Aligned with Ocelot's need; examples passed its oracle."}


def negotiate(offer, teacher=None):
    if not offer.get("needs") or not offer.get("task"):
        return {"status": "curriculum_complete", "contract": None, "transcript": []}
    teacher = teacher or QwenTeacher()
    transcript = []
    counteroffer = None
    for round_number in range(1, MAX_ROUNDS + 1):
        proposal = teacher.propose_curriculum(offer, counteroffer=counteroffer)
        contract, decision = review(proposal, offer)
        transcript.append({"round": round_number, "qwen_proposal": proposal,
                           "ocelot_decision": decision})
        if contract is not None:
            return {"status": "accepted", "contract": contract, "transcript": transcript}
        if decision["decision"] == "reject":
            break
        counteroffer = decision
    return {"status": "no_agreement", "contract": None, "transcript": transcript}


def main():
    exchange = json.load(sys.stdin)
    checkpoint = exchange.get("previous_checkpoint")
    offer = learner_offer(Path(checkpoint) if checkpoint else None)
    print(json.dumps({"offer": offer, "negotiation": negotiate(offer)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
