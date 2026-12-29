"""Integer examples into the graph, function drafts out. No code execution."""
from __future__ import annotations

import json
import keyword
import re

from substrate.boot_core import load_seeds_into
from substrate_rs import NodeID

SEED = "function_practice"


def _identifier(name):
    if (not isinstance(name, str) or not re.fullmatch("[a-z][a-z0-9_]*", name)
            or keyword.iskeyword(name) or name in {"min", "max", "sum"}):
        raise ValueError("use lowercase Python identifiers other than min, max and sum")


def _observations(parameters, examples):
    if not isinstance(examples, (tuple, list)):
        raise ValueError("supply a sequence of examples")
    rows = list(examples)
    if not 1 <= len(rows) <= 128:
        raise ValueError("supply 1 to 128 examples per observation")
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {"inputs", "output"}
                or not isinstance(row["inputs"], dict) or set(row["inputs"]) != set(parameters)):
            raise ValueError("supply named inputs for every parameter and one output")
        if any(type(x) is not int or abs(x) > 2**31 - 1
               for x in [*row["inputs"].values(), row["output"]]):
            raise ValueError("supply integer inputs and outputs with magnitude below 2**31")
    return rows


def _readback(world, source, name, parameters):
    """Ingest the previous Python output as a native Term without running it."""
    from domains import ast_to_term
    from domains.code_writing import _rename_term_vars

    if not source:
        return {}
    ast_to_term.open_ast_productions(world.s)
    parsed = ast_to_term.ingest_ast(world.s, source, root_label="function_practice")
    emitter = ast_to_term.AstTermEmitter(world.s, held_leaves={}, module_root=parsed["root"],
                                         integer_extrema=True)
    try:
        tree = emitter.emit_function(parsed["func_roots"][name])
    except (KeyError, ast_to_term.EmitError) as exc:
        return {"read_error": str(exc)}
    # Positional binding keeps graph calls independent of the signature
    # used at the original site. Preserve the named term for the registry.
    positions = {p: f"__arg{i}" for i, p in enumerate(parameters)}
    body = _rename_term_vars(tree, positions)
    return {"read_source": source, "read_root": world.inner.add_term_subgraph(body),
            "expanded": json.dumps(tree, sort_keys=True, separators=(",", ":"))}


def _send(world, study, rows, **observed):
    trial = world.s.add_node("FunctionTrial", {"owner": world.agent, "new": rows,
                                              "phase": "supplied", "status": "pending", **observed})
    world.s.add_edge(study, "function_trial", trial)
    world.s.tick(max_steps=1024)
    output = world.s.node(trial)["attrs"]
    if output["phase"] != "written":
        raise RuntimeError("the function draft did not reach the code reader")
    observed = _readback(world, output["draft"], output["name"], output["parameters"])
    for key, value in observed.items():
        world.s.set_attr(trial, key, value)
    world.s.set_attr(trial, "phase", "read")
    world.s.tick(max_steps=1024)
    attrs = world.s.node(trial)["attrs"]
    if attrs["phase"] != "complete":
        raise RuntimeError("the graph did not finish checking the function")
    return {"lesson_ids": [study.value], "request_id": trial.value,
            **{k: attrs.get(k) for k in ("name", "parameters", "status", "search", "offered",
                                        "called", "reusable", "source", "verification", "validation",
                                        "read_error")}}


def learn(world, name, parameters, examples):
    """Start a named function from typed observations on this agent."""
    _identifier(name)
    if not isinstance(parameters, (list, tuple)) or not 1 <= len(parameters) <= 3:
        raise ValueError("supply one, two or three parameter names in order")
    for parameter in parameters:
        _identifier(parameter)
    if len(set(parameters)) != len(parameters):
        raise ValueError("use distinct parameter names")
    rows = _observations(parameters, examples)
    load_seeds_into(world.s, world.agent, (SEED,))
    study = world.s.add_node("FunctionPractice", {"owner": world.agent, "name": name,
                                                 "parameters": list(parameters)})
    world.s.add_edge(world.agent, "practises_function", study)
    return _send(world, study, rows)


def challenge(world, lesson_id, examples):
    """Present additional independently labelled inputs, including counterexamples."""
    if type(lesson_id) is not int or not 0 <= lesson_id < 2**32:
        raise ValueError("expected a world-local function practice ID")
    study = NodeID(lesson_id)
    if not world.inner.has_edge(world.agent, "practises_function", study):
        raise ValueError("unknown function practice in this agent")
    data = world.s.node(study)["attrs"]
    rows = _observations(data["parameters"], examples)
    load_seeds_into(world.s, world.agent, (SEED,))
    return _send(world, study, rows)
