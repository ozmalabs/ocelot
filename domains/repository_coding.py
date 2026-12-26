"""I/O for Ocelot's source-bound coding faculty. The native graph owns the plan."""

from __future__ import annotations

import json
import subprocess
from collections.abc import Mapping
from pathlib import Path

_CRATE = Path(__file__).resolve().parents[1] / "runners" / "coding"
_ENGINE = _CRATE / "target" / "debug" / "ocelot-code"


def propose(instructions: str, sources: Mapping[str, str]) -> dict:
    """Hand explicit UTF-8 snapshots to the local runner. Never execute the source."""
    if not isinstance(instructions, str) or not isinstance(sources, Mapping) or not all(
            isinstance(path, str) and isinstance(source, str) for path, source in sources.items()):
        raise TypeError("expected an instruction string and a mapping of paths to source text")
    if not _ENGINE.is_file():
        raise FileNotFoundError(
            "Build Ocelot's coding engine with "
            "cargo build --locked --manifest-path runners/coding/Cargo.toml"
        )
    payload = json.dumps({
        "instructions": instructions,
        "sources": [{"path": key, "text": value} for key, value in sources.items()],
    }, ensure_ascii=False).encode()
    try:
        proc = subprocess.run([str(_ENGINE)], input=payload, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("local coding engine exceeded 60 seconds") from exc
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors="replace")[:500])
    result = json.loads(proc.stdout)
    if result["engine"] != "ocelot:code/1":
        raise ValueError("unrecognized coding engine")
    return result


def read_lessons(world, ids):
    """Read explicit world-local handles, following just their provenance edges."""
    ids = tuple(ids)
    if not ids:
        return []
    if (len(ids) > 64 or not all(type(i) is int and 0 <= i < 2**32 for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("supply distinct integer lesson IDs from this world")
    from substrate_rs import NodeID

    graph = world.inner
    found = []
    for key in ids:
        lesson = NodeID(key)
        if not world.s.has_node(lesson) or world.s.node(lesson)["type"] != "CodeDemonstration":
            raise ValueError(f"unknown code demonstration {key} in this world")
        origins = list(graph.in_neighbours(lesson, "demonstrates"))
        released = list(graph.neighbours(lesson, "demonstrated_in"))
        if (len(origins) != 1 or len(released) != 1
                or not graph.has_edge(world.agent, "considered_code_change", origins[0])
                or released != list(graph.neighbours(origins[0], "proposes"))
                or world.s.node(released[0])["type"] != "CodeProposal"):
            raise ValueError(f"unverified code demonstration {key}")
        declaration = world.s.node(lesson)["attrs"].get("example")
        instructions = world.s.node(origins[0])["attrs"].get("instructions", "")
        if (not isinstance(declaration, str) or len(declaration.splitlines()) != 1
                or not declaration.strip() or declaration.split(maxsplit=1)[0].lower() != "teach"
                or declaration not in {line.strip() for line in instructions.splitlines()}):
            raise ValueError(f"unverified code demonstration {key}")
        found.append((lesson, declaration))
    return found


def attach(world, result: dict, instructions: str, lessons=()) -> dict:
    """Import the runner's evidence. Reuse a cited declaration by reference."""
    graph = result["native_graph"]
    known = {text: lesson for lesson, text in lessons}
    nodes = {}
    reused = set()
    for node in graph["nodes"]:
        key, kind, attrs = node["id"], node["type"], node["attrs"]
        if kind == "CodeDemonstration" and attrs["example"] in known:
            reused.add(key)
            nodes[key] = known[attrs["example"]]
        else:
            if kind == "CodeChangeRequest":
                attrs = {**attrs, "instructions": instructions}
            nodes[key] = world.s.add_node(kind, attrs)

    demonstrated = []
    for edge in graph["edges"]:
        a, rel, b = edge["src"], edge["type"], edge["tgt"]
        if rel == "demonstrated_in":
            demonstrated.append(int(nodes[a].value))
            if a in reused:
                continue  # Keep the unique originating proposal.
        if rel == "demonstrates" and b in reused:
            rel = "uses_demonstration"
        world.inner.add_edge_unchecked(nodes[a], rel, nodes[b])
    request, = (nodes[n["id"]] for n in graph["nodes"] if n["type"] == "CodeChangeRequest")
    world.inner.add_edge_unchecked(world.agent, "considered_code_change", request)
    return {"request_id": int(request.value), "lesson_ids": demonstrated}
