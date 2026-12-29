"""Translate instructor labels and read the graph's expansion of a sequence."""
from substrate_rs import NodeID

from domains import binding_transfer
from substrate.boot_core import ensure_native_seeds


def _reference(world, number, edge):
    if type(number) is not int or not 0 <= number < 2**32 or not world.inner.has_edge(
            world.agent, edge, NodeID(number)):
        raise ValueError(f"expected a world-local ID for {edge}")
    return NodeID(number)


def query(world, instruction, routine_id):
    words = binding_transfer.instruction_words(instruction)
    routine = None if routine_id is None else _reference(world, routine_id, "practises_sequence")
    return dict(instruction=words, routine=routine)


def teach(world, request_id, instruction, *, routine_id=None):
    request = _reference(world, request_id, "checks_sequence")
    label = query(world, instruction, routine_id)
    ensure_native_seeds(world.s, world.agent, (binding_transfer.SEED,))
    routine = label["routine"]
    if routine is None:
        routine = binding_transfer._add(world, world.agent, "practises_sequence", "BindingRoutine", examples=[])
    world.s.set_attr(routine, "offer", dict(instruction=label["instruction"], request=request))
    world.s.tick(max_steps=1024)
    attrs = world.s.node(routine)["attrs"]
    if attrs["offer"] is not None or not attrs.get("response"):
        raise ValueError("the graph did not finish checking the demonstration")
    return dict(request_id=request_id, routine_id=routine.value, status=attrs["response"],
                pattern=attrs.get("status"), examples=[row["request"].value for row in attrs["examples"]])


def describe(attrs):
    expansion = attrs["expansion"]
    result = dict(status=expansion["status"], choices=[n.value for n in expansion.get("choices", [])])
    if "routine" in expansion:
        result.update(routine_id=expansion["routine"].value, together=expansion["together"],
                      examples=[row["request"].value for row in expansion["evidence"][2]],
                      instructions=[" ".join(w for _, w in step["instruction"]) if step["instruction"] else None
                                    for step in expansion["inputs"]])
    return result
