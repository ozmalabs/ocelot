"""I/O for Ocelot's source-bound coding faculty. The native graph owns the plan."""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import threading
from collections.abc import Mapping
from pathlib import Path

_CRATE = Path(__file__).resolve().parents[1] / "runners" / "coding"
_ENGINE = _CRATE / "target" / "debug" / "ocelot-code"


def plan_text(plan: dict) -> str:
    """Serialize a readable JSON plan for the same preview and reviewed adapters."""
    if not isinstance(plan, dict) or set(plan) != {"lessons", "steps"}:
        raise ValueError("provide a plan with lessons and steps")
    lessons, steps = plan["lessons"], plan["steps"]
    if not isinstance(lessons, dict) or not isinstance(steps, list) or not steps:
        raise ValueError("provide named lessons and a nonempty list of steps")
    lines = []
    for name, lesson in lessons.items():
        if not isinstance(name, str) or not name.isidentifier() or not isinstance(lesson, dict):
            raise ValueError("use an identifier and an object for each lesson")
        body = json.dumps(lesson, allow_nan=False, separators=(",", ":"), sort_keys=True)
        # Backticks delimit a single quoted argument in the native language.
        body = body.replace("`", r"\u0060")
        lines.append(f"Teach {name} block `{body}`.")
    for step in steps:
        if isinstance(step, dict) and set(step) in ({"regression", "in", "using"}, {"transition", "in", "using"}):
            kind = "regression" if "regression" in step else "transition"
            name, owner = step[kind], step["in"]
            if not all(isinstance(k, str) and k.isidentifier() for k in (name, owner)):
                raise ValueError(f"provide a {kind} method and class name")
            body = json.dumps(step["using"], allow_nan=False, separators=(",", ":"), sort_keys=True)
            lines.append(f"Add {kind} {name} in {owner} using `" + body.replace("`", r"\u0060") + "`.")
        elif isinstance(step, str) and step.strip() and len(step.splitlines()) == 1 and step == step.strip():
            lines.append(step)
        else:
            raise ValueError("provide a single-line step, regression or transition")
    return "\n".join(lines)


def _snapshots(sources):
    if not isinstance(sources, Mapping) or not all(
            isinstance(path, str) and isinstance(source, str) for path, source in sources.items()):
        raise TypeError("expected a mapping of paths to source text")
    return [{"path": key, "text": value} for key, value in sources.items()]


def propose(instructions: str, sources: Mapping[str, str]) -> dict:
    """Hand explicit UTF-8 snapshots to the local runner. Never execute the source."""
    if not isinstance(instructions, str):
        raise TypeError("expected an instruction string")
    return _run({"instructions": instructions, "sources": _snapshots(sources)})


def line_example(path: str, original: str, working: str, *, scope: str | None = None) -> dict:
    """Ask the native editor to extract one example from two versions of the same file."""
    if not all(isinstance(value, str) for value in (path, original, working)) or (
            scope is not None and not isinstance(scope, str)):
        raise TypeError("supply a path, source text and optional scope as strings")
    return _run({"original": {"path": path, "text": original},
                 "working": {"path": path, "text": working}, "scope": scope}, "--line-example")


def discover(ticket: str, sources: Mapping[str, str], *, instructions: str | None = None) -> dict:
    """Ask the native planner to find source bindings and preview a ticket."""
    if not isinstance(ticket, str) or (instructions is not None and not isinstance(instructions, str)):
        raise TypeError("expected a ticket and optional instructions as text")
    return _run({
        "ticket": ticket, "instructions": instructions,
        "sources": _snapshots(sources),
    }, "--discover")


def repair(ticket: str, sources: Mapping[str, str], *, checks=None, budget=32, timeout=600) -> dict:
    """Transport native repair probes to a caller-owned, trusted observer.

    With no observer the editor only reads text. A probe carries the parent
    corpus identity and at most one replacement file, always relative to the
    original. An observer must measure that snapshot and enforce its own
    execution limits. The native process selects each experiment.
    """
    return _repair(_ENGINE, ticket, sources, checks=checks, budget=budget, timeout=timeout)


def _repair(engine, ticket, sources, *, checks, budget, timeout, transfer=None):
    if not isinstance(ticket, str):
        raise TypeError("expected a ticket as text")
    request = {"ticket": ticket, "sources": _snapshots(sources)}
    if checks is not None:
        request["checks"] = {"suite_sha256": checks.suite_sha256, "budget": budget,
                             "protected": list(checks.protected)}
        if getattr(checks, "python_root", ".") != ".":
            request["checks"]["python_root"] = checks.python_root
        if getattr(checks, "screen", None):
            request["checks"]["screen"] = list(checks.screen)
        if getattr(checks, "examples", None) is not None:
            request["checks"]["examples"] = checks.examples
        if getattr(checks, "records", None) is not None:
            request["checks"]["records"] = _snapshots(checks.records)
        if getattr(checks, "assertions", None) is not None:
            request["checks"]["assertions"] = _snapshots(checks.assertions)
        if getattr(checks, "conditions", False):
            request["checks"]["conditions"] = checks.conditions
        if getattr(checks, "failures_first", False):
            request["checks"]["failures_first"] = checks.failures_first
        if getattr(checks, "routes", False):
            request["checks"]["routes"] = checks.routes
        if transfer is not None:
            request["checks"]["transfer"] = transfer
    elif transfer is not None:
        raise ValueError("repair transfer needs fresh checks")
    if not engine.is_file():
        raise FileNotFoundError("build runners/coding before requesting a repair")
    with tempfile.TemporaryFile() as errors, subprocess.Popen(
        [str(engine), "--repair"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
    ) as proc:
        timer = threading.Timer(timeout, proc.kill)
        timer.start()
        try:
            message = request
            while True:
                proc.stdin.write(json.dumps(message, ensure_ascii=False, allow_nan=False).encode() + b"\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    if proc.wait() < 0:
                        raise TimeoutError("native repair process stopped before returning a result")
                    errors.seek(0)
                    raise ValueError(errors.read(512).decode(errors="replace").strip() or "no repair result")
                reply = json.loads(line)
                if reply.get("engine") == "ocelot:code/1":
                    if proc.wait() != 0:
                        raise ValueError("native repair process failed")
                    return reply
                if checks is None or "token" not in reply:
                    raise ValueError("unexpected repair request")
                message = checks(reply)
        except BrokenPipeError as exc:
            if proc.wait() < 0:
                raise TimeoutError("native repair process stopped before returning a result") from exc
            errors.seek(0)
            raise ValueError(errors.read(512).decode(errors="replace") or "repair process closed early") from exc
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()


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


def _request(world, request_id: int):
    from substrate_rs import NodeID

    if type(request_id) is not int or not 0 <= request_id < 2**32:
        raise ValueError("expected a world-local request ID")
    request = NodeID(request_id)
    if (not world.s.has_node(request)
            or world.s.node(request)["type"] != "CodeChangeRequest"
            or not world.inner.has_edge(world.agent, "considered_code_change", request)):
        raise ValueError("unknown coding request")
    return request


def _request_proposal(world, request_id: int):
    request = _request(world, request_id)
    proposals = list(world.inner.neighbours(request, "proposes"))
    if len(proposals) != 1 or world.s.node(proposals[0])["type"] != "CodeProposal":
        raise ValueError("this request has no unique proposal")
    return request, proposals[0]


def repair_from(world, request_id, ticket, sources, *, checks, budget):
    """Transport one request's expression and linked comparisons to the native search."""
    request, proposal = _request_proposal(world, request_id)
    graph = world.inner
    proof = world.s.node(proposal)["attrs"]

    def unique(node, relation, kind):
        rows = list(graph.neighbours(node, relation))
        if (len(rows) != 1 or world.s.node(rows[0])["type"] != kind
                or list(graph.in_neighbours(rows[0], relation)) != [node]):
            raise ValueError(f"expected one {kind} bound to the earlier repair")
        return world.s.node(rows[0])["attrs"]

    pattern = unique(request, "illustrates", "CodeRepairPattern")
    unique(request, "diagnoses", "CodeRepairGoal")
    if (proof.get("structural_checks") != "satisfied"
            or pattern.get("patch_sha256") != proof.get("patch_sha256")
            or list(graph.in_neighbours(proposal, "proposes")) != [request]):
        raise ValueError("repair pattern differs from the saved proposal")
    receipts = []
    for record in graph.neighbours(proposal, "assessed_by"):
        comparison = world.s.node(record)
        attrs = comparison["attrs"]
        if (comparison["type"] != "CodeBehaviorComparison"
                or attrs.get("patch_sha256") != proof.get("patch_sha256")
                or list(graph.in_neighbours(record, "assessed_by")) != [proposal]):
            raise ValueError("comparison belongs to another proposal")
        before = unique(record, "before_change", "CodeCheckRun")
        after = unique(record, "after_change", "CodeCheckRun")
        conclusion = unique(record, "concludes", "CodeCheckOutcome")
        fixed = len(list(graph.neighbours(record, "fixes")))
        previous = before.get("passed")
        if (not isinstance(previous, str) or not previous.isdecimal() or len(previous) > 8
                or not before.get("count") or before["count"] != after.get("count")
                or conclusion.get("status") == "improved" and (
                    str(int(previous) + fixed) != after.get("passed") or after["passed"] != after["count"]
                    or list(graph.neighbours(record, "regresses")) or list(graph.neighbours(record, "still_fails")))):
            raise ValueError("inconsistent saved comparison")
        executed = list(graph.in_neighbours(record, "executed_verification"))
        if executed and executed != [request]:
            raise ValueError("verification belongs to a different request")
        receipts.append(dict(comparison_sha256=attrs.get("comparison_sha256"), executed=bool(executed),
                             status=conclusion.get("status"), preserved=int(previous), fixed=fixed))
    result = _repair(_ENGINE, ticket, sources, checks=checks, budget=budget, timeout=600,
                     transfer={**pattern, "request_id": request_id, "observations": receipts})
    return result, request


def reviewed_revisions(world, request_id, answer, sources):
    """Match the supplied bytes to the saved proposal before any test runs."""
    from .repository_checks import corpus_id, sha

    request, proposal = _request_proposal(world, request_id)
    searches = list(world.inner.neighbours(request, "investigates"))
    if len(searches) != 1 or world.s.node(searches[0])["type"] != "CodeRepositorySearch":
        raise ValueError("verification needs a repository ticket with a saved corpus")
    corpus = world.s.node(searches[0])["attrs"].get("corpus_sha256")
    if (not isinstance(answer, dict) or answer.get("status") != "proposed"
            or type(answer.get("request_id")) is not int or answer["request_id"] != request_id
            or answer.get("corpus_sha256") != corpus or corpus != corpus_id(sources)):
        raise ValueError("proposal, request or source snapshot differs from the saved search")
    patch = answer.get("patch")
    proof = world.s.node(proposal)["attrs"]
    if (not isinstance(patch, str) or not patch or sha(patch.encode()) != proof.get("patch_sha256")
            or proof.get("structural_checks") != "satisfied"):
        raise ValueError("patch does not match the saved proposal")
    pins = {}
    for node in world.inner.neighbours(proposal, "covers_revision"):
        binding = world.s.node(node)
        attrs = binding["attrs"]
        path = attrs.get("path")
        if (binding["type"] != "CodeRevision" or not isinstance(path, str) or path in pins
                or (sha(sources[path].encode()) if path in sources else "absent") != attrs.get("before")):
            raise ValueError("invalid saved revision")
        pins[path] = attrs
    rows = answer.get("revisions")
    if not isinstance(rows, list) or not 1 <= len(rows) <= 16 or len(rows) != len(pins):
        raise ValueError("expected all revisions of one saved change")
    updates = {}
    for row in rows:
        path = row.get("path") if isinstance(row, dict) else None
        pin = pins.pop(path, None) if isinstance(path, str) else None
        if pin is None or any(row.get(k) != pin.get(k) for k in ("before", "after")):
            raise ValueError("revision does not match the saved proposal")
        updated = row.get("updated", sources.get(path))
        if not isinstance(updated, str) or sha(updated.encode()) != pin.get("after"):
            raise ValueError("edited bytes differ from the saved proposal")
        updates[path] = updated
    if not any(sources.get(path) != text for path, text in updates.items()):
        raise ValueError("expected a nonempty proposal")
    return updates


def read_clarification(world, request_id: int):
    """Recover one unresolved repository search. A lead never selects a file."""
    request = _request(world, request_id)
    graph = world.inner
    searches = list(graph.neighbours(request, "investigates"))
    questions = list(graph.neighbours(request, "needs_clarification"))
    if (list(graph.neighbours(request, "proposes"))
            or len(searches) != 1 or len(questions) != 1
            or world.s.node(searches[0])["type"] != "CodeRepositorySearch"
            or world.s.node(questions[0])["type"] != "CodeClarification"
            or list(graph.in_neighbours(searches[0], "investigates")) != [request]
            or list(graph.in_neighbours(questions[0], "needs_clarification")) != [request]):
        raise ValueError("expected a repository search that needs clarification")
    attrs = world.s.node(searches[0])["attrs"]
    if not all(isinstance(attrs.get(key), str)
               for key in ("ticket", "guidance", "corpus_sha256")):
        raise ValueError("missing search evidence")
    return request, attrs


def _question_arguments(world, request, function):
    from .repository_checks import sha

    graph = world.inner
    ids = list(graph.neighbours(request, "asks_about"))
    if (len(ids) != 1 or world.s.node(ids[0])["type"] != "CodeBehaviorQuestion"
            or list(graph.in_neighbours(ids[0], "asks_about")) != [request]):
        raise ValueError("expected one saved question about a function input")
    question = world.s.node(ids[0])["attrs"]
    prior = question.get("args")
    if (question.get("function") != function or not isinstance(prior, str)
            or sha(prior.encode()) != question.get("args_sha256")):
        raise ValueError("invalid saved question for this function")
    return prior


def answer_example(world, request_id, inputs, expected):
    """Pair a caller's explicit label with the input chosen by the native editor."""
    request, _ = read_clarification(world, request_id)
    if not isinstance(inputs, dict) or not isinstance(inputs.get("examples"), list):
        raise ValueError("supply the original trusted examples")
    args = json.loads(_question_arguments(world, request, inputs.get("function")))
    return {**inputs, "examples": [*inputs["examples"], {"args": args, "expected": expected}]}


def check_repair_inputs(world, request, checks):
    """Bind a clarification to its saved import location and any labelled examples."""
    graph = world.inner
    contracts = list(graph.neighbours(request, "tests_behavior"))
    questions = list(graph.neighbours(request, "asks_about"))
    links = list(graph.neighbours(request, "asks_record_rule"))
    decisions = list(graph.neighbours(request, "asks_decision_rule"))
    batches = list(graph.neighbours(request, "asks_batch_rule"))
    goals = list(graph.neighbours(request, "diagnoses"))

    def bound(ids, kind, relation):
        if (len(ids) != 1 or world.s.node(ids[0])["type"] != kind
                or list(graph.in_neighbours(ids[0], relation)) != [request]):
            raise ValueError("invalid saved repair evidence")
        return world.s.node(ids[0])["attrs"]

    if goals or contracts or questions or links or decisions or batches:
        goal = bound(goals, "CodeRepairGoal", "diagnoses")
        if "assertions_sha256" in goal:
            from .repository_checks import corpus_id

            if (getattr(checks, "assertions", None) is None
                    or goal["assertions_sha256"] != corpus_id(checks.assertions)
                    or goal.get("suite_sha256") != checks.suite_sha256
                    or goal.get("python_root", ".") != checks.python_root):
                raise ValueError("keep the same assertion files, suite and import root for this repair")
        if "routes" in goal and (not getattr(checks, "routes", False)
                                 or goal.get("suite_sha256") != checks.suite_sha256
                                 or goal.get("python_root", ".") != checks.python_root):
            raise ValueError("keep the same route suite and Python import root for this repair")
        if ("python_root" in goal or contracts or questions or links or decisions or batches) and (
                goal.get("python_root", ".") != getattr(checks, "python_root", ".")):
            raise ValueError("keep the original Python import root for this repair")
        if links or decisions or batches:
            from .repository_checks import corpus_id

            if batches:
                bound(batches, "CodeBatchQuestion", "asks_batch_rule")
            if decisions:
                bound(decisions, "CodeDecisionQuestion", "asks_decision_rule")
            if links:
                bound(links, "CodeRecordQuestion", "asks_record_rule")
            if (getattr(checks, "records", None) is None or goal.get("records_sha256") != corpus_id(checks.records)
                    or goal.get("suite_sha256") != checks.suite_sha256):
                raise ValueError("keep the same trusted record files and suite for this question")
    if not contracts and not questions:
        return
    from .repository_checks import sha
    from .repository_examples import ExampleChecks, encoded

    if not isinstance(checks, ExampleChecks):
        raise ValueError("supply the original trusted examples with any new labels")
    contract = bound(contracts, "CodeBehaviorExamples", "tests_behavior")
    inputs = checks.contract
    labels = inputs["examples"]
    count = contract.get("count")
    if not isinstance(count, str) or not count.isdecimal() or len(count) > 2:
        raise ValueError("invalid saved label count")
    count = int(count)
    if (inputs["function"] != contract.get("function") or not 1 <= count <= len(labels)
            or sha(encoded(labels[:count])) != contract.get("known_sha256")):
        raise ValueError("keep the same function and original examples in order")
    if questions:
        prior = _question_arguments(world, request, inputs["function"])
        if not any(encoded(e["args"]) == prior.encode() for e in labels[count:]):
            raise ValueError("append an expected result for the saved question's argument list")


def prior_guidance(world, request, attrs):
    """Recover explicit instructions, keeping saved lessons in declaration order."""
    try:
        ids = json.loads(world.s.node(request)["attrs"].get("lesson_order", "[]"))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid prior lesson order") from exc
    if not isinstance(ids, list):
        raise ValueError("invalid prior lesson order")
    selected = read_lessons(world, ids)
    prefix = "".join(text + "\n" for _, text in selected)
    guidance = attrs["guidance"]
    if not guidance.startswith(prefix) or not guidance[len(prefix):].strip():
        raise ValueError("need prior explicit instructions to prepend to")
    return selected, guidance[len(prefix):]


def record_checks(world, request_id: int, parent: dict, candidate: dict) -> dict:
    """Read the stored proposal pins and attach a comparison once per observation."""
    _, proposal = _request_proposal(world, request_id)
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


def read_plan(world, request_id: int):
    """Resolve an explicit handle to the original, native-pinned instruction bytes."""
    graph = world.inner
    request, proposal = _request_proposal(world, request_id)
    proof = world.s.node(proposal)["attrs"]
    expected = proof.get("plan_sha256")
    if not expected:
        raise ValueError("no reusable whole plan on this request")
    # Replays refer directly to the original request. Never walk a chain
    # of arbitrary instructions or recover bindings from an earlier file.
    origins = list(graph.neighbours(request, "replays"))
    if origins:
        if len(origins) != 1:
            raise ValueError("ambiguous plan origin")
        request, proposal = _request_proposal(world, int(origins[0].value))
        if (world.s.node(proposal)["attrs"].get("plan_sha256") != expected
                or list(graph.neighbours(request, "replays"))):
            raise ValueError("unverified plan origin")
    attrs = world.s.node(request)["attrs"]
    text = attrs.get("instructions")
    used = [int(n.value) for n in graph.neighbours(request, "uses_demonstration")]
    local = [int(n.value) for n in graph.neighbours(request, "demonstrates")]
    try:
        ordered = json.loads(attrs.get("lesson_order", "[]"))
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid plan references") from exc
    if (not isinstance(text, str) or not isinstance(ordered, list)
            or not all(type(i) is int for i in ordered) or sorted(ordered) != sorted(used)
            or proof.get("plan_lessons") != str(len(local) + len(used))):
        raise ValueError("incomplete plan references")
    lessons = read_lessons(world, [*ordered, *local])
    # Inline lessons are already in the request text. Restore only the
    # declarations whose IDs were supplied separately to the initial call.
    full = "\n".join([*(line for _, line in lessons[:len(ordered)]), text])
    if hashlib.sha256(full.encode()).hexdigest() != expected:
        raise ValueError("changed plan instructions")
    return request, full, lessons


def attach(world, result: dict, instructions: str, lessons=(), *, origin=None) -> dict:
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
                if lessons and origin is None:
                    attrs["lesson_order"] = json.dumps([int(n.value) for n, _ in lessons])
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
    if origin is not None:
        world.inner.add_edge_unchecked(request, "replays", origin)
    return {"request_id": int(request.value), "lesson_ids": demonstrated}


def activity(world) -> dict:
    """Read native editing and observation records without exposing source text.

    Count outcomes per comparison, since one proposal can have observations
    from several suites. Only a comparison linked to its own proposal can
    contribute. Detached results and records belonging to other agents cannot.
    """
    sub = getattr(world, "s", world)
    owner = getattr(world, "agent", None)
    outcomes = dict.fromkeys(("improved", "preservation_only", "regressed", "incomplete"), 0)
    report = {"requests": 0, "searches": 0, "clarifications": 0, "replays": 0, "proposals": 0,
              "already_satisfied": 0, "without_reported_checks": 0,
              "reported_comparisons": outcomes}
    if owner is None:
        owners = [n for n in sub.nodes("Agent") if sub.neighbours(n, "considered_code_change")]
        if len(owners) != 1:
            return report
        owner, = owners

    def linked(node, relation, kind):
        return [n for n in sub.neighbours(node, relation) if sub.node(n)["type"] == kind]

    empty_patch = hashlib.sha256(b"").hexdigest()
    requests = set(linked(owner, "considered_code_change", "CodeChangeRequest"))
    report["requests"] = len(requests)
    for request in requests:
        searches = linked(request, "investigates", "CodeRepositorySearch")
        report["searches"] += int(len(searches) == 1)
        origins = linked(request, "replays", "CodeChangeRequest")
        report["replays"] += int(len(origins) == 1 and origins[0] in requests)
        proposals = linked(request, "proposes", "CodeProposal")
        if not proposals and linked(request, "needs_clarification", "CodeClarification"):
            report["clarifications"] += 1
        if len(proposals) != 1:
            continue
        proposal, = proposals
        attrs = sub.node(proposal)["attrs"]
        patch = attrs.get("patch_sha256")
        if not patch or attrs.get("structural_checks") != "satisfied":
            continue
        if patch == empty_patch:
            report["already_satisfied"] += 1
            continue
        report["proposals"] += 1
        seen = set()
        for comparison in linked(proposal, "assessed_by", "CodeBehaviorComparison"):
            evidence = sub.node(comparison)["attrs"]
            key = evidence.get("comparison_sha256")
            if (not key or key in seen or evidence.get("source") != "reported_observations"
                    or evidence.get("patch_sha256") != patch
                    or not evidence.get("suite_sha256")
                    or list(sub.in_neighbours(comparison, "assessed_by")) != [proposal]
                    or len(linked(comparison, "before_change", "CodeCheckRun")) != 1
                    or len(linked(comparison, "after_change", "CodeCheckRun")) != 1):
                continue
            conclusions = linked(comparison, "concludes", "CodeCheckOutcome")
            if len(conclusions) == 1:
                status = sub.node(conclusions[0])["attrs"].get("status")
                if status in outcomes:
                    outcomes[status] += 1
                    seen.add(key)
        if not seen:
            report["without_reported_checks"] += 1
    return report
