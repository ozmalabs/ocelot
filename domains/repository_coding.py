"""I/O for Ocelot's source-bound coding faculty. The native graph owns the plan."""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Mapping
from pathlib import Path

_CRATE = Path(__file__).resolve().parents[1] / "runners" / "coding"
_ENGINE = _CRATE / "target" / "debug" / "ocelot-code"


def plan_text(plan: dict) -> str:
    """Serialize a readable JSON plan for the same preview and reviewed adapters."""
    if not isinstance(plan, dict) or set(plan) != {"lessons", "steps"}:
        raise ValueError("provide a plan with lessons and steps")
    lessons, steps = plan["lessons"], plan["steps"]
    if (not isinstance(lessons, dict) or not isinstance(steps, list) or not steps
            or any(not isinstance(s, str) or not s.strip() or len(s.splitlines()) != 1
                   or s != s.strip() for s in steps)):
        raise ValueError("provide named lessons and a list of single-line steps")
    lines = []
    for name, lesson in lessons.items():
        if not isinstance(name, str) or not name.isidentifier() or not isinstance(lesson, dict):
            raise ValueError("use an identifier and an object for each lesson")
        body = json.dumps(lesson, allow_nan=False, separators=(",", ":"), sort_keys=True)
        # Backticks delimit a single quoted argument in the native language.
        body = body.replace("`", r"\u0060")
        lines.append(f"Teach {name} block `{body}`.")
    return "\n".join([*lines, *steps])


def propose(instructions: str, sources: Mapping[str, str]) -> dict:
    """Hand explicit UTF-8 snapshots to the local runner. Never execute the source."""
    if not isinstance(instructions, str) or not isinstance(sources, Mapping) or not all(
            isinstance(path, str) and isinstance(source, str) for path, source in sources.items()):
        raise TypeError("expected an instruction string and a mapping of paths to source text")
    return _run({
        "instructions": instructions,
        "sources": [{"path": key, "text": value} for key, value in sources.items()],
    })


def discover(ticket: str, sources: Mapping[str, str], *, instructions: str | None = None) -> dict:
    """Ask the native planner to find source bindings and preview a ticket."""
    return _run({
        "ticket": ticket, "instructions": instructions,
        "sources": [{"path": key, "text": value} for key, value in sources.items()],
    }, "--discover")


def _run(request, *args):
    if not _ENGINE.is_file():
        raise FileNotFoundError(
            "Build Ocelot's coding engine with "
            "cargo build --locked --manifest-path runners/coding/Cargo.toml"
        )
    payload = json.dumps(request, ensure_ascii=False, allow_nan=False).encode()
    try:
        proc = subprocess.run([str(_ENGINE), *args], input=payload, capture_output=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        raise TimeoutError("local coding engine exceeded 60 seconds") from exc
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors="replace")[:500])
    result = json.loads(proc.stdout)
    if result["engine"] != "ocelot:code/1":
        raise ValueError("unrecognized coding engine")
    return result


def _compare(digest, revisions, parent, candidate):
    return _run({
        "patch_sha256": digest,
        "revisions": [{k: row[k] for k in ("path", "before", "after")} for row in revisions],
        "parent": parent,
        "candidate": candidate,
    }, "--compare")


def compare(proposal: dict, parent: dict, candidate: dict) -> dict:
    """Compare reported checks against a proposal. This never runs a test."""
    return _compare(hashlib.sha256(proposal["patch"].encode()).hexdigest(),
                    proposal["revisions"], parent, candidate)


def record_checks(world, request_id: int, parent: dict, candidate: dict) -> dict:
    """Read the stored proposal pins and attach a comparison once per observation."""
    from substrate_rs import NodeID

    if type(request_id) is not int or not 0 <= request_id < 2**32:
        raise ValueError("expected a world-local request ID")
    request = NodeID(request_id)
    if (not world.s.has_node(request)
            or not world.inner.has_edge(world.agent, "considered_code_change", request)):
        raise ValueError("unknown coding request")
    proposals = list(world.inner.neighbours(request, "proposes"))
    if len(proposals) != 1:
        raise ValueError("this request has no unique proposal")
    proposal = proposals[0]
    revisions = [world.s.node(n)["attrs"] for n in world.inner.neighbours(proposal, "covers_revision")]
    result = _compare(world.s.node(proposal)["attrs"]["patch_sha256"],
                      revisions, parent, candidate)
    graph = result["native_graph"]
    root, = (n for n in graph["nodes"] if n["type"] == "CodeBehaviorComparison")
    key = root["attrs"]["comparison_sha256"]
    for existing in world.inner.neighbours(proposal, "assessed_by"):
        if world.s.node(existing)["attrs"].get("comparison_sha256") == key:
            return {**result, "comparison_id": int(existing.value)}
    nodes = {n["id"]: world.s.add_node(n["type"], n["attrs"]) for n in graph["nodes"]}
    for edge in graph["edges"]:
        world.inner.add_edge_unchecked(nodes[edge["src"]], edge["type"], nodes[edge["tgt"]])
    assessment = nodes[root["id"]]
    world.inner.add_edge_unchecked(proposal, "assessed_by", assessment)
    return {**result, "comparison_id": int(assessment.value)}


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
